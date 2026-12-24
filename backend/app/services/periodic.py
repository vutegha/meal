"""Rapports périodiques et bailleur : agrégation des rapports d'activité, des indicateurs, du
budget, des retours communautaires et des leçons apprises sur une période."""

import asyncio
import zipfile
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from io import BytesIO
from typing import Any
from uuid import UUID

from sqlalchemy import cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.types import Date

from app.core.config import get_settings
from app.documents.render import Figure, RenderedDocument, Section
from app.documents.storage import get_storage
from app.i18n import tr
from app.llm.client import LLMError
from app.llm.prompts import periodic_report as prompt
from app.models import (
    ActivityExecution,
    ActivityRecording,
    Aggregation,
    BudgetLine,
    CollectionForm,
    Evidence,
    EvidenceKind,
    ExecutionLink,
    Expense,
    FeedbackEntry,
    FormSubmission,
    Job,
    Lesson,
    LogframeNode,
    NarrativeReport,
    PeriodicKind,
    PeriodicReport,
    PeriodicReportVersion,
    Project,
    ProjectTask,
    ReportStatus,
    TaskFile,
    User,
)
from app.schemas.accountability import PeriodicDraft
from app.schemas.execution import Participants
from app.schemas.project import NodeTree, PeriodTarget
from app.services import audit, meal_plan, templates
from app.services import feedback as fb
from app.services import projects as svc
from app.services import recordings as recordings_svc
from app.services.ai import call_structured
from app.services.report import COMPUTED as REPORT_COMPUTED
from app.services.report import MAX_FIGURES, STATUS_LABELS, _to_jpeg, check_refs
from app.services.tor import fmt, to_complete

PERIODIC_SECTIONS: list[tuple[str, str]] = [
    ("resume", "Résumé"),
    ("contexte", "Contexte et évolution de la situation"),
    ("progres", "Progrès vers les résultats"),
    ("activites", "Activités réalisées sur la période"),
    ("indicateurs", "Suivi des indicateurs"),
    ("budget", "Exécution budgétaire"),
    ("redevabilite", "Redevabilité : plaintes et retours"),
    ("difficultes", "Difficultés rencontrées et mesures prises"),
    ("lecons", "Leçons apprises"),
    ("perspectives", "Perspectives pour la période suivante"),
]
# Rapport mensuel : ce qui a été fait, les résultats atteints, la contribution aux indicateurs
# et les pièces justificatives du mois.
MONTHLY_SECTIONS: list[tuple[str, str]] = [
    ("resume", "Résumé du mois"),
    ("activites", "Ce qui a été fait : activités du mois"),
    ("resultats", "Résultats atteints"),
    ("indicateurs", "Contribution aux indicateurs"),
    ("budget", "Exécution budgétaire du mois"),
    ("redevabilite", "Redevabilité : plaintes et retours"),
    ("difficultes", "Difficultés rencontrées et mesures prises"),
    ("preuves", "Pièces justificatives"),
    ("perspectives", "Prévisions pour le mois suivant"),
]
COMPUTED = {"activites", "indicateurs", "budget", "preuves"}
MONTHS = {
    "fr": [
        "janvier", "février", "mars", "avril", "mai", "juin",
        "juillet", "août", "septembre", "octobre", "novembre", "décembre",
    ],
    "en": [
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    ],
}  # fmt: skip
EVIDENCE_LABELS = {
    EvidenceKind.REPORT: "Rapport",
    EvidenceKind.STUDY: "Rapport d'étude",
    EvidenceKind.MINUTES: "Procès-verbal",
    EvidenceKind.ATTENDANCE: "Liste de présence",
    EvidenceKind.PHOTO: "Photo",
    EvidenceKind.AUDIO: "Enregistrement audio",
    EvidenceKind.VIDEO: "Vidéo",
    EvidenceKind.OTHER: "Autre pièce",
}
# Archive des pièces justificatives : au-delà, les fichiers sont seulement listés.
MAX_ZIP_BYTES = 150 * 1024 * 1024
KIND_LABELS = {
    PeriodicKind.MONTHLY: "Rapport mensuel",
    PeriodicKind.QUARTERLY: "Rapport trimestriel",
    PeriodicKind.ANNUAL: "Rapport annuel",
    PeriodicKind.DONOR: "Rapport au bailleur",
}
MAX_SOURCE_CHARS = 8_000
FEEDBACK_LABELS = {
    "information": "demande d'information",
    "suggestion": "suggestion",
    "appreciation": "appréciation",
    "complaint": "plainte",
    "fraud": "fraude",
    "sexual_exploitation": "exploitation et abus sexuels",
    "safety": "sécurité",
    "other": "autre",
}


def day(value: date) -> str:
    return value.strftime("%d/%m/%Y")


def month_bounds(day_in_month: date) -> tuple[date, date]:
    start = day_in_month.replace(day=1)
    end = (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    return start, end


def previous_month(today: date) -> tuple[date, date]:
    return month_bounds(today.replace(day=1) - timedelta(days=1))


def month_name(value: date, language: str = "fr") -> str:
    names = MONTHS["en" if language == "en" else "fr"]
    return f"{names[value.month - 1]} {value.year}"


def sections_for(kind: PeriodicKind) -> list[tuple[str, str]]:
    return MONTHLY_SECTIONS if kind == PeriodicKind.MONTHLY else PERIODIC_SECTIONS


async def plan_for(
    session: AsyncSession, project: Project, kind: PeriodicKind, template_id: UUID | None
) -> templates.Plan:
    """Sections du rapport ; un rapport mensuel garde toujours ses pièces justificatives, même
    avec un modèle de l'organisation qui ne les prévoit pas."""
    plan = await templates.resolve(session, project, "periodic", sections_for(kind), template_id)
    if kind == PeriodicKind.MONTHLY and all(key != "preuves" for key, _, _ in plan.sections):
        plan.sections.append(("preuves", tr("Pièces justificatives", project.language), ""))
    return plan


def default_title(kind: PeriodicKind, start: date, end: date, language: str = "fr") -> str:
    if kind == PeriodicKind.MONTHLY and (start, end) == month_bounds(start):
        return tr("Rapport mensuel de {month}", language, month=month_name(start, language))
    return tr(
        "{kind} du {start} au {end}",
        language,
        kind=tr(KIND_LABELS[kind], language),
        start=day(start),
        end=day(end),
    )


async def get_periodic(
    session: AsyncSession, project: Project, report_id: UUID, *, for_update: bool = False
) -> PeriodicReport:
    """`for_update` : ligne verrouillée jusqu'à la fin de la transaction (changement de statut)."""
    query = select(PeriodicReport).where(
        PeriodicReport.id == report_id, PeriodicReport.project_id == project.id
    )
    report = await session.scalar(query.with_for_update() if for_update else query)
    if report is None:
        raise svc.not_found("Rapport")
    return report


def snapshot(
    session: AsyncSession, report: PeriodicReport, user_id: UUID | None, note: str
) -> None:
    session.add(
        PeriodicReportVersion(
            organization_id=report.organization_id,
            report_id=report.id,
            version=report.version,
            title=report.title,
            sections=report.sections,
            note=note,
            created_by=user_id,
        )
    )


# --- Données de la période ------------------------------------------------------------


async def executions_in(
    session: AsyncSession, project: Project, start: date, end: date
) -> list[ActivityExecution]:
    """Exécutions qui chevauchent la période."""
    rows = await session.scalars(
        select(ActivityExecution)
        .where(
            ActivityExecution.project_id == project.id,
            ActivityExecution.start_date <= end,
            func.coalesce(ActivityExecution.end_date, ActivityExecution.start_date) >= start,
        )
        .order_by(ActivityExecution.start_date, ActivityExecution.created_at)
    )
    return list(rows)


def activities_markdown(
    executions: list[ActivityExecution],
    nodes: dict[UUID, LogframeNode],
    reports: dict[UUID, NarrativeReport],
    language: str = "fr",
) -> str:
    if not executions:
        return tr(
            "[À compléter : aucune exécution d'activité n'a été saisie sur cette période.]",
            language,
        )
    rows = [
        tr("| Dates | Activité | Lieu | Femmes | Hommes | Enfants | Total | Rapport |", language),
        "|---|---|---|---|---|---|---|---|",
    ]
    total = Counter[str]()
    for execution in executions:
        p = Participants.model_validate(execution.participants)
        total.update(women=p.women, men=p.men, children=p.girls + p.boys, all=p.total)
        dates = day(execution.start_date)
        if execution.end_date and execution.end_date != execution.start_date:
            dates += f" – {day(execution.end_date)}"
        activity = nodes.get(execution.activity_id)
        label = f"{activity.code} {execution.title or activity.title}" if activity else "?"
        report = reports.get(execution.id)
        rows.append(
            f"| {dates} | {label.strip()} | {execution.location or '–'} | {p.women} | {p.men} "
            f"| {p.girls + p.boys} | {p.total} "
            f"| {tr(STATUS_LABELS[report.status] if report else 'aucun', language)} |"
        )
    executed = tr("{count} exécution(s)", language, count=len(executions))
    rows.append(
        f"| **Total** | {executed} | | {total['women']} | {total['men']} "
        f"| {total['children']} | **{total['all']}** | |"
    )
    return "\n".join(rows)


async def indicators_markdown(
    session: AsyncSession, project: Project, start: date, end: date
) -> str:
    lang = project.language
    indicators = await svc.list_indicators(session, project.id, with_values=True)
    if not indicators:
        return tr("[À compléter : aucun indicateur n'est défini pour ce projet.]", lang)
    rows = [
        tr(
            "| Code | Indicateur | Référence | Cible finale | Cible de la période "
            "| Sur la période | Écart | Cumul | Atteinte |",
            lang,
        ),
        "|---|---|---|---|---|---|---|---|---|",
    ]
    notes: list[str] = []

    def show(value: Decimal | None) -> str:
        return fmt(value, language=lang) if value is not None else "–"

    for indicator in indicators:
        in_period = [v for v in indicator.values if start <= v.period_end <= end]
        to_date = [v for v in indicator.values if v.period_end <= end]
        period_value, _ = svc.achievement(indicator, in_period)
        cumul, rate = svc.achievement(indicator, to_date)
        percent = f"{fmt(Decimal(str(rate)) * 100, 0, lang)} %" if rate is not None else "–"
        unit = indicator.unit or tr("unité ?", lang)
        due = [
            t
            for t in (PeriodTarget.model_validate(raw) for raw in indicator.period_targets or [])
            if start <= t.period_end <= end
        ]
        period_target: Decimal | None = None
        if due:
            period_target = (
                sum((t.target for t in due), Decimal(0))
                if indicator.aggregation == Aggregation.SUM
                else max(due, key=lambda t: t.period_end).target
            )
        gap = (
            period_value - period_target
            if period_value is not None and period_target is not None
            else None
        )
        rows.append(
            f"| {indicator.code or '–'} | {indicator.name} ({unit}) "
            f"| {show(indicator.baseline)} | {show(indicator.target)} | {show(period_target)} "
            f"| {show(period_value)} | {show(gap)} | {show(cumul)} | {percent} |"
        )
        parts: dict[str, list[str]] = {}
        for v in sorted(in_period, key=lambda v: v.period_end):
            if len(v.disaggregation) == 1:
                ((dimension, category),) = v.disaggregation.items()
                parts.setdefault(str(dimension), []).append(
                    f"{category} {fmt(v.value, language=lang)}"
                )
        if parts:
            detail = " ; ".join(f"{d} : {', '.join(items)}" for d, items in parts.items())
            notes.append(f"- {indicator.code or indicator.name} — {detail}")
    if notes:
        rows += ["", tr("Ventilation sur la période :", lang), *notes]
    return "\n".join(rows)


async def budget_markdown(session: AsyncSession, project: Project, start: date, end: date) -> str:
    lang = project.language
    lines = list(
        await session.scalars(select(BudgetLine).where(BudgetLine.project_id == project.id))
    )
    if not lines:
        return tr("[À compléter : aucun budget n'est saisi pour ce projet.]", lang)
    nodes = {n.id: n for n in await svc.list_nodes(session, project.id)}
    spent = await session.execute(
        select(
            Expense.budget_line_id,
            func.sum(Expense.amount).filter(Expense.spent_on >= start),
            func.sum(Expense.amount),
        )
        .where(Expense.budget_line_id.in_([line.id for line in lines]), Expense.spent_on <= end)
        .group_by(Expense.budget_line_id)
    )
    by_line = {
        line_id: (period or Decimal(0), cumul or Decimal(0)) for line_id, period, cumul in spent
    }
    planned: dict[UUID | None, Decimal] = defaultdict(Decimal)
    period_spent: dict[UUID | None, Decimal] = defaultdict(Decimal)
    cumul_spent: dict[UUID | None, Decimal] = defaultdict(Decimal)
    for line in lines:
        planned[line.activity_id] += line.planned
        in_period, cumul = by_line.get(line.id, (Decimal(0), Decimal(0)))
        period_spent[line.activity_id] += in_period
        cumul_spent[line.activity_id] += cumul

    def pct(done: Decimal, total: Decimal) -> str:
        return f"{fmt(done / total * 100, 0, lang)} %" if total else "–"

    def num(value: Decimal) -> str:
        return fmt(value, language=lang)

    c = project.currency
    rows = [
        tr(
            "| Poste | Prévu ({c}) | Dépensé sur la période ({c}) | Dépensé cumulé ({c}) "
            "| Exécution |",
            lang,
            c=c,
        ),
        "|---|---|---|---|---|",
    ]
    order = sorted(planned, key=lambda a: (a is None, nodes[a].code if a in nodes else ""))
    for activity_id in order:
        node = nodes.get(activity_id) if activity_id else None
        label = f"{node.code} {node.title}" if node else tr("Coûts de support", lang)
        rows.append(
            f"| {label} | {num(planned[activity_id])} | {num(period_spent[activity_id])} "
            f"| {num(cumul_spent[activity_id])} "
            f"| {pct(cumul_spent[activity_id], planned[activity_id])} |"
        )
    total_planned = sum(planned.values(), Decimal(0))
    total_period = sum(period_spent.values(), Decimal(0))
    total_cumul = sum(cumul_spent.values(), Decimal(0))
    rows.append(
        f"| **Total** | **{num(total_planned)}** | **{num(total_period)}** "
        f"| **{num(total_cumul)}** | **{pct(total_cumul, total_planned)}** |"
    )
    return "\n".join(rows)


async def tasks_done_in(
    session: AsyncSession, project: Project, start: date, end: date
) -> list[tuple[ProjectTask, str, list[TaskFile]]]:
    """Tâches du projet terminées sur la période, avec la personne qui les a terminées et leurs
    pièces justificatives."""
    rows = (
        await session.execute(
            select(ProjectTask, User.full_name)
            .outerjoin(User, User.id == ProjectTask.done_by_id)
            .where(
                ProjectTask.project_id == project.id,
                ProjectTask.done_at >= datetime.combine(start, time.min, UTC),
                ProjectTask.done_at < datetime.combine(end + timedelta(days=1), time.min, UTC),
            )
            .order_by(ProjectTask.done_at)
        )
    ).all()
    files: dict[UUID, list[TaskFile]] = defaultdict(list)
    if rows:
        for f in await session.scalars(
            select(TaskFile)
            .where(TaskFile.task_id.in_([task.id for task, _ in rows]))
            .order_by(TaskFile.created_at)
        ):
            files[f.task_id].append(f)
    return [(task, name or "", files.get(task.id, [])) for task, name in rows]


def _task_title(task: ProjectTask) -> str:
    # « @Prénom Nom » sert à confier la tâche ; dans un rapport, le nom suffit.
    return " ".join(task.title.replace("@", "").split())


def tasks_markdown(done: list[tuple[ProjectTask, str, list[TaskFile]]], language: str) -> str:
    if not done:
        return ""
    lines = [tr("**Tâches terminées et résultats atteints :**", language)]
    for task, person, files in done:
        when = day(task.done_at.date()) if task.done_at else ""
        line = f"- {when} · {_task_title(task)}"
        if person:
            line += f" ({person})"
        line += f" : {' '.join(task.result.split()) or '–'}"
        if files:
            line += " " + tr(
                "[pièces : {names}]", language, names=", ".join(f.filename for f in files)
            )
        lines.append(line)
    return "\n".join(lines)


def recordings_markdown(items: list[tuple[ActivityRecording, LogframeNode]], language: str) -> str:
    """Enregistrements analysés de la période : ce qui s'y est dit d'utile, par activité."""
    if not items:
        return ""
    lines = [tr("**Enregistrements audio analysés :**", language)]
    for recording, activity in items:
        summary = " ".join(str((recording.analysis or {}).get("summary", "")).split())
        name = f"{activity.code} {activity.title}".strip()
        lines.append(
            f"- {day(recording.recorded_on)} · {name} · « {recording.title} » : {summary or '–'}"
        )
    return "\n".join(lines)


async def computed_sections(
    session: AsyncSession,
    project: Project,
    start: date,
    end: date,
    kind: PeriodicKind = PeriodicKind.QUARTERLY,
) -> dict[str, str]:
    executions = await executions_in(session, project, start, end)
    nodes = {n.id: n for n in await svc.list_nodes(session, project.id)}
    reports = await reports_for(session, executions)
    done = await tasks_done_in(session, project, start, end)
    activities = activities_markdown(executions, nodes, reports, project.language)
    if done:
        activities += "\n\n" + tasks_markdown(done, project.language)
    if heard := await recordings_svc.analyses_in(session, project, start, end):
        activities += "\n\n" + recordings_markdown(heard, project.language)
    computed = {
        "activites": activities,
        "budget": await budget_markdown(session, project, start, end),
    }
    if kind == PeriodicKind.MONTHLY:
        computed["indicateurs"] = await contribution_markdown(
            session, project, start, end, executions, nodes
        )
        computed["preuves"] = await evidence_markdown(
            session, project, start, end, executions, nodes, reports
        )
        task_files = [f for _, _, files in done for f in files]
        if task_files:
            computed["preuves"] += "\n\n" + tr(
                "Pièces jointes aux tâches terminées : {count} fichier(s) ({names}), "
                "incluses dans l'archive des pièces justificatives.",
                project.language,
                count=len(task_files),
                names=", ".join(f.filename for f in task_files[:20]),
            )
    else:
        computed["indicateurs"] = await indicators_markdown(session, project, start, end)
    return computed


def _execution_label(
    execution: ActivityExecution, nodes: dict[UUID, LogframeNode], with_date: bool = True
) -> str:
    activity = nodes.get(execution.activity_id)
    label = f"{activity.code} {execution.title or activity.title}" if activity else execution.title
    label = label.strip() or "?"
    return f"{label} ({day(execution.start_date)})" if with_date else label


async def contribution_markdown(
    session: AsyncSession,
    project: Project,
    start: date,
    end: date,
    executions: list[ActivityExecution],
    nodes: dict[UUID, LogframeNode],
) -> str:
    """Apport du mois à chaque indicateur, avec la provenance de chaque valeur (exécution
    d'activité ou source saisie), pour relier les résultats à leurs preuves."""
    lang = project.language
    indicators = await svc.list_indicators(session, project.id, with_values=True)
    if not indicators:
        return tr("[À compléter : aucun indicateur n'est défini pour ce projet.]", lang)
    by_id = {e.id: e for e in executions}
    missing = [e for e in {v.execution_id for i in indicators for v in i.values} if e]
    missing = [e for e in missing if e not in by_id]
    if missing:
        for execution in await session.scalars(
            select(ActivityExecution).where(ActivityExecution.id.in_(missing))
        ):
            by_id[execution.id] = execution

    def show(value: Decimal | None) -> str:
        return fmt(value, language=lang) if value is not None else "–"

    rows = [
        tr(
            "| Code | Indicateur | Apport du mois | Cumul | Cible | Atteinte | Provenance |",
            lang,
        ),
        "|---|---|---|---|---|---|---|",
    ]
    silent = 0
    for indicator in indicators:
        in_month = [
            v for v in indicator.values if start <= v.period_end <= end and not v.disaggregation
        ]
        to_date = [v for v in indicator.values if v.period_end <= end]
        month_value, _ = svc.achievement(indicator, in_month)
        cumul, rate = svc.achievement(indicator, to_date)
        percent = f"{fmt(Decimal(str(rate)) * 100, 0, lang)} %" if rate is not None else "–"
        origins: list[str] = []
        for value in in_month:
            if value.execution_id and value.execution_id in by_id:
                origin = _execution_label(by_id[value.execution_id], nodes)
            else:
                origin = value.source.strip()[:80] or tr("saisie directe", lang)
            if origin not in origins:
                origins.append(origin)
        if not in_month:
            silent += 1
        unit = indicator.unit or tr("unité ?", lang)
        rows.append(
            f"| {indicator.code or '–'} | {indicator.name} ({unit}) | {show(month_value)} "
            f"| {show(cumul)} | {show(indicator.target)} | {percent} "
            f"| {'; '.join(origins) or '–'} |"
        )
    if silent:
        rows.append("")
        rows.append(
            tr(
                "{count} indicateur(s) sans valeur saisie ce mois-ci : vérifiez s'il manque "
                "une mesure.",
                lang,
                count=silent,
            )
        )
    return "\n".join(rows)


async def evidence_markdown(
    session: AsyncSession,
    project: Project,
    start: date,
    end: date,
    executions: list[ActivityExecution],
    nodes: dict[UUID, LogframeNode],
    reports: dict[UUID, NarrativeReport],
) -> str:
    """Inventaire des pièces justificatives du mois : rapports d'activité, photos, listes de
    présence, procès-verbaux et données collectées."""
    lang = project.language
    evidence = await evidence_for(session, executions)
    lines: list[str] = []
    if executions:
        lines.append(
            tr(
                "| Activité | Rapport d'activité | Photos | Listes de présence | Autres pièces |",
                lang,
            )
        )
        lines.append("|---|---|---|---|---|")
        for execution in executions:
            files = evidence.get(execution.id, [])
            photos = [e for e in files if e.kind == EvidenceKind.PHOTO]
            consented = sum(1 for e in photos if e.consent_given)
            attendance = [e for e in files if e.kind == EvidenceKind.ATTENDANCE]
            others = [
                e for e in files if e.kind not in (EvidenceKind.PHOTO, EvidenceKind.ATTENDANCE)
            ]
            report = reports.get(execution.id)
            report_cell = (
                f"{tr(STATUS_LABELS[report.status], lang)} (v{report.version})"
                if report
                else tr("aucun", lang)
            )
            photo_cell = str(len(photos)) if photos else "–"
            if photos and consented < len(photos):
                photo_cell += " " + tr("(dont {count} diffusable(s))", lang, count=consented)
            other_cell = (
                ", ".join(f"{tr(EVIDENCE_LABELS[e.kind], lang)} : {e.filename}" for e in others)
                or "–"
            )
            attendance_cell = ", ".join(e.filename for e in attendance) or "–"
            lines.append(
                f"| {_execution_label(execution, nodes)} | {report_cell} | {photo_cell} "
                f"| {attendance_cell} | {other_cell} |"
            )
    collected = await session.execute(
        select(CollectionForm.title, func.count(FormSubmission.id))
        .join(CollectionForm, CollectionForm.id == FormSubmission.form_id)
        .where(
            FormSubmission.project_id == project.id,
            FormSubmission.collected_at >= datetime.combine(start, time.min, UTC),
            FormSubmission.collected_at < datetime.combine(end + timedelta(days=1), time.min, UTC),
        )
        .group_by(CollectionForm.title)
        .order_by(CollectionForm.title)
    )
    links = await links_for(session, executions)
    if links:
        if lines:
            lines.append("")
        lines.append(tr("**Liens externes vers les sources de vérification :**", lang))
        for execution in executions:
            for link in links.get(execution.id, []):
                # Le rendu PDF/Word ne gère pas les liens Markdown : adresse en clair.
                label = f"{_one_line(link.label)} – {link.url}" if link.label else link.url
                lines.append(f"- {_execution_label(execution, nodes)} : {label}")
    data = collected.all()
    if data:
        if lines:
            lines.append("")
        lines.append(tr("**Données collectées sur le terrain :**", lang))
        lines += [
            "- " + tr("{form} : {count} réponse(s)", lang, form=title, count=count)
            for title, count in data
        ]
    if not lines:
        return tr(
            "[À compléter : aucune exécution ni aucune donnée collectée n'a été saisie ce mois-ci, "
            "donc aucune pièce justificative.]",
            lang,
        )
    total = sum(len(files) for files in evidence.values())
    lines.append("")
    lines.append(
        tr(
            "{count} fichier(s) justificatif(s) enregistré(s) dans Trasséo pour ce mois ; ils "
            "sont téléchargeables ensemble depuis le rapport (archive des pièces "
            "justificatives). Les photos sans consentement ne sont pas diffusées.",
            lang,
            count=total,
        )
    )
    return "\n".join(lines)


async def evidence_for(
    session: AsyncSession, executions: list[ActivityExecution]
) -> dict[UUID, list[Evidence]]:
    if not executions:
        return {}
    rows = await session.scalars(
        select(Evidence)
        .where(Evidence.execution_id.in_([e.id for e in executions]))
        .order_by(Evidence.created_at)
    )
    out: dict[UUID, list[Evidence]] = defaultdict(list)
    for row in rows:
        out[row.execution_id].append(row)
    return out


async def links_for(
    session: AsyncSession, executions: list[ActivityExecution]
) -> dict[UUID, list[ExecutionLink]]:
    """Liens externes (Google Drive, Photos…) vers les sources de vérification."""
    if not executions:
        return {}
    rows = await session.scalars(
        select(ExecutionLink)
        .where(ExecutionLink.execution_id.in_([e.id for e in executions]))
        .order_by(ExecutionLink.created_at)
    )
    out: dict[UUID, list[ExecutionLink]] = defaultdict(list)
    for row in rows:
        out[row.execution_id].append(row)
    return out


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _shareable(evidence: Evidence) -> bool:
    """Une photo ne sort de Trasséo qu'avec le consentement des personnes photographiées."""
    return evidence.kind != EvidenceKind.PHOTO or evidence.consent_given


async def period_figures(
    session: AsyncSession, project: Project, start: date, end: date
) -> list[Figure]:
    """Photos du mois reprises dans le PDF et le Word (consentement acquis seulement)."""
    executions = await executions_in(session, project, start, end)
    nodes = {n.id: n for n in await svc.list_nodes(session, project.id)}
    evidence = await evidence_for(session, executions)
    storage = get_storage()
    figures: list[Figure] = []
    for execution in executions:
        for photo in evidence.get(execution.id, []):
            if len(figures) >= MAX_FIGURES:
                return figures
            if photo.kind != EvidenceKind.PHOTO or not photo.consent_given:
                continue
            if not photo.thumbnail_key:
                continue
            data = await asyncio.to_thread(_to_jpeg, await storage.get(photo.thumbnail_key))
            activity = nodes.get(execution.activity_id)
            label = f"{activity.code} " if activity else ""
            label += day(execution.start_date)
            figures.append(Figure(data, f"{label} : {photo.caption or photo.filename}"))
    return figures


def _safe(name: str) -> str:
    keep = "".join(c if c.isalnum() or c in " ._-(),'" else "-" for c in name)
    return keep.strip(" .")[:80] or "fichier"


def _has_faces(evidence: Evidence) -> bool:
    return evidence.kind == EvidenceKind.PHOTO and bool((evidence.extra or {}).get("faces"))


async def evidence_archive(
    session: AsyncSession,
    project: Project,
    report: PeriodicReport,
    report_pdf: bytes,
    *,
    originals: bool = True,
    user_id: UUID | None = None,
) -> tuple[bytes, int]:
    """Archive ZIP du rapport et de ses pièces justificatives, rangées par activité, et nombre
    d'originaux avec visages qu'elle contient.

    `originals` faux : une photo avec visages n'y entre que floutée (sa vignette), sauf pour la
    personne qui l'a prise (`user_id`), comme à l'ouverture d'une photo une par une."""
    lang = project.language
    executions = await executions_in(session, project, report.period_start, report.period_end)
    nodes = {n.id: n for n in await svc.list_nodes(session, project.id)}
    evidence = await evidence_for(session, executions)
    links = await links_for(session, executions)
    storage = get_storage()
    manifest = [
        report.title,
        f"{project.title} ({project.code})",
        "",
    ]
    budget = MAX_ZIP_BYTES
    with_faces = 0
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(f"{_safe(report.title)}.pdf", report_pdf)
        for execution in executions:
            folder = _safe(
                f"{execution.start_date.isoformat()} {_execution_label(execution, nodes, False)}"
            )
            names: set[str] = set()
            for item in evidence.get(execution.id, []):
                label = f"{folder}/{_safe(item.filename)}"
                if not _shareable(item):
                    manifest.append(
                        tr("Non incluse (photo sans consentement) : {name}", lang, name=label)
                    )
                    continue
                if item.size_bytes > budget:
                    manifest.append(
                        tr("Non incluse (archive trop lourde) : {name}", lang, name=label)
                    )
                    continue
                name = label
                if name in names:
                    name = f"{folder}/{item.id.hex[:8]}-{_safe(item.filename)}"
                faces = _has_faces(item)
                if faces and not originals and item.uploaded_by != user_id:
                    if not item.thumbnail_key:
                        manifest.append(
                            tr(
                                "Non incluse (visages, réservée aux responsables) : {name}",
                                lang,
                                name=label,
                            )
                        )
                        continue
                    name = name.rsplit(".", 1)[0] + "-floutee.jpg"
                    names.add(name)
                    blurred = await storage.get(item.thumbnail_key)
                    archive.writestr(name, await asyncio.to_thread(_to_jpeg, blurred))
                    manifest.append(tr("Incluse floutée : {name}", lang, name=name))
                    continue
                names.add(name)
                archive.writestr(name, await storage.get(item.storage_key))
                budget -= item.size_bytes
                if faces:
                    with_faces += 1
                manifest.append(tr("Incluse : {name}", lang, name=name))
            for link in links.get(execution.id, []):
                label = f"{link.label} : {link.url}" if link.label else link.url
                manifest.append(tr("Lien externe : {name}", lang, name=f"{folder} – {label}"))
        for task, _, files in await tasks_done_in(
            session, project, report.period_start, report.period_end
        ):
            when = task.done_at.date().isoformat() if task.done_at else ""
            folder = _safe(f"{when} {_task_title(task)}")
            folder = f"{_safe(tr('Tâches', lang))}/{folder}"
            for attached in files:
                label = f"{folder}/{_safe(attached.filename)}"
                if attached.is_photo and not attached.consent_given:
                    manifest.append(
                        tr("Non incluse (photo sans consentement) : {name}", lang, name=label)
                    )
                    continue
                if attached.size_bytes > budget:
                    manifest.append(
                        tr("Non incluse (archive trop lourde) : {name}", lang, name=label)
                    )
                    continue
                name = f"{folder}/{attached.id.hex[:8]}-{_safe(attached.filename)}"
                archive.writestr(name, await storage.get(attached.storage_key))
                budget -= attached.size_bytes
                manifest.append(tr("Incluse : {name}", lang, name=name))
        archive.writestr(tr("LISEZ-MOI.txt", lang), "\n".join(manifest) + "\n")
    return buffer.getvalue(), with_faces


async def reports_for(
    session: AsyncSession, executions: list[ActivityExecution]
) -> dict[UUID, NarrativeReport]:
    if not executions:
        return {}
    rows = await session.scalars(
        select(NarrativeReport).where(NarrativeReport.execution_id.in_([e.id for e in executions]))
    )
    return {r.execution_id: r for r in rows}


# --- Sources pour la rédaction -------------------------------------------------------------


def _clip(text: str) -> str:
    text = text.strip()
    return text if len(text) <= MAX_SOURCE_CHARS else text[:MAX_SOURCE_CHARS] + "\n[… tronqué]"


async def build_sources(
    session: AsyncSession, project: Project, start: date, end: date
) -> tuple[list[dict[str, Any]], list[str]]:
    lang = project.language
    sources: list[dict[str, Any]] = []
    blocks: list[str] = []

    def add(label: str, kind: str, text: str) -> None:
        ref = f"S{len(sources) + 1}"
        sources.append({"ref": ref, "label": label})
        blocks.append(f'<source ref="{ref}" type="{kind}">\n{_clip(text)}\n</source>')

    executions = await executions_in(session, project, start, end)
    nodes = {n.id: n for n in await svc.list_nodes(session, project.id)}
    reports = await reports_for(session, executions)
    for execution in executions:
        activity = nodes.get(execution.activity_id)
        name = f"{activity.code} " if activity else ""
        name += execution.title or (activity.title if activity else "")
        report = reports.get(execution.id)
        if report is not None:
            body = "\n\n".join(
                f"## {s['title']}\n{s['content']}"
                for s in report.sections
                if s["key"] not in REPORT_COMPUTED
            )
            add(
                tr(
                    "Rapport d'activité : {name} ({status})",
                    lang,
                    name=name,
                    status=tr(STATUS_LABELS[report.status], lang).lower(),
                ),
                "rapport_activite",
                f"Activité : {name}, {day(execution.start_date)}, {execution.location}\n{body}",
            )
        else:
            p = Participants.model_validate(execution.participants)
            add(
                tr("Saisie de l'exécution : {name} (sans rapport)", lang, name=name),
                "execution",
                f"Activité : {name}\nDates : {day(execution.start_date)}\n"
                f"Lieu : {execution.location or 'non précisé'}\n"
                f"Participants : {p.total} ({p.women} femmes, {p.men} hommes)\n"
                f"Notes : {execution.notes or 'aucune'}",
            )

    done = await tasks_done_in(session, project, start, end)
    if done:
        add(
            tr("Tâches terminées et résultats atteints", lang),
            "taches",
            "\n".join(
                f"- {day(task.done_at.date()) if task.done_at else ''} · {_task_title(task)}"
                f"{f' ({person})' if person else ''} : {task.result}"
                + (f" [pièces : {', '.join(f.filename for f in files)}]" if files else "")
                for task, person, files in done
            ),
        )

    # Analyses des enregistrements audio (réunions, ateliers, entretiens), relues par l'équipe.
    for recording, activity in await recordings_svc.analyses_in(session, project, start, end):
        add(
            tr("Enregistrement audio : {title}", lang, title=recording.title),
            "enregistrement",
            recordings_svc.report_text(recording, activity),
        )

    entries = list(
        await session.scalars(
            select(FeedbackEntry)
            .where(
                FeedbackEntry.project_id == project.id,
                FeedbackEntry.received_on >= start,
                FeedbackEntry.received_on <= end,
            )
            .order_by(FeedbackEntry.received_on)
        )
    )
    if entries:
        stats = fb.stats(entries, hidden=0, today=end)
        lines = [
            f"Retours reçus sur la période : {stats.total}",
            "Par type : "
            + ", ".join(f"{FEEDBACK_LABELS[k]} {v}" for k, v in stats.by_category.items()),
            f"Répondus ou clos : {stats.total - stats.open} ; en attente : {stats.open} ; "
            f"hors délai à la fin de la période : {stats.overdue}",
            "Délai moyen de réponse : "
            + (f"{stats.average_response_days} jours" if stats.average_response_days else "–"),
        ]
        sensitive = sum(1 for e in entries if e.sensitive)
        if sensitive:
            lines.append(
                f"Dont {sensitive} retour(s) sensible(s), traités de façon confidentielle."
            )
        for e in entries:
            if e.sensitive:
                continue
            line = f"- {e.reference} ({FEEDBACK_LABELS[e.category.value]}, {day(e.received_on)}) : "
            line += e.description[:300]
            if e.response:
                line += f" → Réponse : {e.response[:300]}"
            lines.append(line)
        add(tr("Registre des plaintes et retours", lang), "retours", "\n".join(lines))

    lessons = list(
        await session.scalars(
            select(Lesson)
            .where(
                Lesson.project_id == project.id,
                cast(Lesson.created_at, Date) >= start,
                cast(Lesson.created_at, Date) <= end,
            )
            .order_by(Lesson.created_at)
        )
    )
    if lessons:
        add(
            tr("Leçons apprises enregistrées", lang),
            "lecons",
            "\n".join(
                f"- {x.title} : {x.description} Recommandation : {x.recommendation}".strip()
                for x in lessons
            ),
        )
    return sources, blocks


async def build_context(
    session: AsyncSession,
    project: Project,
    report: PeriodicReport,
    computed: dict[str, str],
    blocks: list[str],
) -> str:
    tree_lines: list[str] = []

    def walk(items: list[NodeTree], depth: int) -> None:
        for item in items:
            tree_lines.append(f"{'  ' * depth}- {item.level.value} {item.code} : {item.title}")
            walk(item.children, depth + 1)

    walk(svc.build_tree(await svc.list_nodes(session, project.id)), 0)
    return "\n".join(
        [
            "<projet>",
            f"Titre : {project.title} ({project.code}) ; "
            f"bailleur : {project.donor or 'non précisé'}",
            f"Langue : {project.language} ; devise : {project.currency}",
            f"Période du rapport : {day(report.period_start)} au {day(report.period_end)} "
            f"({KIND_LABELS[report.kind].lower()})",
            "</projet>",
            "<cadre_logique>",
            *tree_lines,
            "</cadre_logique>",
            "<tableaux_calcules>",
            *[f"## {key}\n{content}" for key, content in computed.items()],
            "</tableaux_calcules>",
            "<sources>",
            *blocks,
            "</sources>",
        ]
    )


async def run_periodic_generation(session: AsyncSession, job: Job) -> dict[str, Any]:
    project = await session.get_one(Project, job.project_id)
    report = await get_periodic(session, project, UUID(job.params["report_id"]))
    if report.status != ReportStatus.DRAFT:
        raise LLMError("Ce rapport est soumis ou approuvé : repassez-le en brouillon d'abord.")
    start, end = report.period_start, report.period_end
    computed = await computed_sections(session, project, start, end, report.kind)
    sources, blocks = await build_sources(session, project, start, end)
    context = await build_context(session, project, report, computed, blocks)
    # Plan de suivi-évaluation validé : sources, méthodes et moments prévus sur la période.
    if follow_up := await meal_plan.periodic_block(session, project, start, end):
        context = f"{context}\n{follow_up}"
    plan = await plan_for(session, project, report.kind, report.template_id)
    if model := templates.model_block(plan):
        context = f"{context}\n{model}"
    result = await call_structured(
        session,
        organization_id=project.organization_id,
        project_id=project.id,
        purpose="periodic_generation",
        prompt_version=prompt.VERSION,
        model=get_settings().llm_model_drafting,
        system=prompt.SYSTEM,
        content=prompt.build_content(
            context, templates.wanted(plan, COMPUTED), report.instructions
        ),
        output_type=PeriodicDraft,
        effort="medium",
    )
    draft = result.output
    lang = project.language
    known = {s["ref"] for s in sources}
    written = {s.key: check_refs(s.content.strip(), known, lang) for s in draft.sections}
    report.sections = templates.assemble(plan, {**written, **computed}, to_complete(lang))
    report.template_id = plan.template_id
    report.sources = sources
    report.missing_information = draft.missing_information
    if draft.title.strip():
        report.title = draft.title.strip()[:300]
    report.version += 1
    snapshot(session, report, job.created_by, "Rédigé par Trasséo")
    audit.record(
        session,
        organization_id=project.organization_id,
        actor_id=job.created_by,
        action="periodic.generated",
        entity_type="periodic_report",
        entity_id=report.id,
        data={"title": report.title, "version": report.version},
    )
    await session.flush()
    return {"report_id": str(report.id), "missing_information": len(draft.missing_information)}


def render_document(project: Project, report: PeriodicReport) -> RenderedDocument:
    lang = project.language
    period = tr(
        "du {start} au {end}", lang, start=day(report.period_start), end=day(report.period_end)
    )
    status = tr(STATUS_LABELS[report.status], lang)
    meta = [
        (tr("Projet", lang), f"{project.title} ({project.code})"),
        (tr("Bailleur", lang), project.donor or "–"),
        (tr("Période", lang), period),
        (tr("Statut", lang), f"{status}, version {report.version}"),
    ]
    if report.approved_at:
        meta.append((tr("Approuvé le", lang), report.approved_at.strftime("%d/%m/%Y")))
    sections = [Section(s["title"], s["content"]) for s in report.sections]
    if report.sources:
        sections.append(
            Section(
                "Sources", "\n".join(f"- **{s['ref']}** : {s['label']}" for s in report.sources)
            )
        )
    return RenderedDocument(
        title=report.title,
        subtitle=tr(KIND_LABELS[report.kind], lang),
        meta=meta,
        sections=sections,
    )


async def create_report(
    session: AsyncSession,
    project: Project,
    *,
    kind: PeriodicKind,
    start: date,
    end: date,
    created_by: UUID | None,
    instructions: str = "",
    template_id: UUID | None = None,
    note: str = "Création",
) -> PeriodicReport:
    """Rapport en brouillon avec ses tableaux calculés ; la rédaction par Trasséo est à part."""
    computed = await computed_sections(session, project, start, end, kind)
    plan = await plan_for(session, project, kind, template_id)
    report = PeriodicReport(
        organization_id=project.organization_id,
        project_id=project.id,
        kind=kind,
        period_start=start,
        period_end=end,
        instructions=instructions,
        title=default_title(kind, start, end, project.language),
        sections=templates.assemble(plan, computed, to_complete(project.language)),
        template_id=plan.template_id,
        created_by=created_by,
    )
    session.add(report)
    await session.flush()
    snapshot(session, report, created_by, note)
    return report

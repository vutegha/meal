"""Plan de suivi-évaluation (plan MEAL) proposé par Trasséo après la validation du chronogramme.

La proposition se fait en deux temps :

1. À la validation du chronogramme, Trasséo propose aussitôt, sans appel au modèle, la structure du
   plan : une ligne par indicateur (source, méthode, fréquence, responsable, à partir de la fiche
   de l'indicateur ou de valeurs par défaut selon son niveau), le calendrier du suivi-évaluation
   aligné sur le chronogramme (étude de référence, revues trimestrielles, vérification de chaque
   activité, contrôles qualité, évaluations à mi-parcours et finale, rapports au bailleur) et les
   parties à rédiger.
2. « Compléter avec Trasséo » (1 crédit) : le modèle rédige les parties du plan, précise les
   sources et méthodes des indicateurs dont la fiche est vide et peut ajouter des moments utiles.

L'équipe modifie le plan, puis le valide : les fiches des indicateurs vides sont alors complétées
et le plan validé sert de repère aux rapports périodiques (app/services/periodic.py).
"""

import calendar as calendar_module
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.documents.render import RenderedDocument, Section
from app.i18n import tr
from app.llm.client import LLMError
from app.llm.prompts import meal_plan as prompt
from app.models import Indicator, Job, LogframeNode, MealPlan, NodeLevel, Project, User
from app.schemas.meal_plan import MealPlanDraft
from app.services import audit
from app.services import projects as svc
from app.services.ai import call_structured
from app.services.occurrences import occurrences

TO_COMPLETE = "[À compléter]"

# Parties rédigées du plan (clé, titre).
SECTIONS: list[tuple[str, str]] = [
    ("objectifs", "Objectifs du suivi-évaluation"),
    ("approche", "Approche et méthodes de collecte"),
    ("qualite", "Qualité des données"),
    ("redevabilite", "Redevabilité et retours des communautés"),
    ("apprentissage", "Apprentissage et utilisation des résultats"),
    ("roles", "Rôles et responsabilités"),
    ("ethique", "Éthique et protection des données"),
]

# Fréquence de collecte proposée quand la fiche de l'indicateur n'en donne pas.
DEFAULT_FREQUENCY = {
    NodeLevel.GOAL: "Début et fin de projet",
    NodeLevel.OUTCOME: "Semestrielle",
    NodeLevel.OUTPUT: "Trimestrielle",
    NodeLevel.ACTIVITY: "Mensuelle",
    NodeLevel.SUB_ACTIVITY: "Mensuelle",
}
DEFAULT_METHOD = {
    NodeLevel.GOAL: "Enquête de référence et enquête finale auprès d'un échantillon de ménages",
    NodeLevel.OUTCOME: "Enquête de suivi et entretiens auprès des participants",
    NodeLevel.OUTPUT: "Comptage à partir des fiches de présence et rapports d'activité",
    NodeLevel.ACTIVITY: "Fiches de présence et rapports d'activité",
    NodeLevel.SUB_ACTIVITY: "Fiches de présence et rapports d'activité",
}
MEAL_OFFICER = "Chargé·e de suivi-évaluation"
PROJECT_MANAGER = "Chef·fe de projet"
EVALUATOR = "Évaluateur·rice externe"
TEAM = "Équipe du projet"

# Une évaluation à mi-parcours n'a de sens que sur un projet d'au moins un an.
MID_TERM_MIN_DAYS = 365
MAX_EXTRA_MILESTONES = 10


def to_complete(language: str) -> str:
    return tr(TO_COMPLETE, language)


def add_months(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 + months
    year, month = divmod(index, 12)
    last = calendar_module.monthrange(year, month + 1)[1]
    return date(year, month + 1, min(day.day, last))


def _number(value: Decimal | None) -> str:
    if value is None:
        return ""
    text = f"{value:f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


async def get_plan(session: AsyncSession, project: Project) -> MealPlan | None:
    return await session.scalar(select(MealPlan).where(MealPlan.project_id == project.id))


async def _names(session: AsyncSession, ids: set[UUID]) -> dict[UUID, str]:
    if not ids:
        return {}
    rows = await session.execute(select(User.id, User.full_name).where(User.id.in_(ids)))
    return {row.id: row.full_name for row in rows}


async def user_name(session: AsyncSession, user_id: UUID | None) -> str | None:
    if user_id is None:
        return None
    return (await _names(session, {user_id})).get(user_id)


async def _project_data(
    session: AsyncSession, project: Project
) -> tuple[list[LogframeNode], list[Indicator], dict[UUID, str]]:
    nodes = list(await svc.list_nodes(session, project.id))
    indicators = list(await svc.list_indicators(session, project.id))
    people = {n.responsible_id for n in nodes if n.responsible_id} | {
        i.owner_id for i in indicators if i.owner_id
    }
    return nodes, indicators, await _names(session, people)


def dated_activities(nodes: list[LogframeNode]) -> list[LogframeNode]:
    return sorted(
        (n for n in nodes if n.level in svc.ACTIVITY_LEVELS and n.planned_start is not None),
        key=lambda n: (n.planned_start or date.min, n.code),
    )


def indicator_rows(
    indicators: list[Indicator],
    nodes: list[LogframeNode],
    names: dict[UUID, str],
    language: str,
    previous: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Une ligne par indicateur. La fiche de l'indicateur prime ; à défaut, ce que l'équipe a
    déjà écrit dans le plan (`previous`) ; à défaut, une valeur par défaut selon le niveau."""
    levels = {n.id: n.level for n in nodes}
    kept = {str(row.get("indicator_id")): row for row in previous or []}
    rows = []
    for indicator in indicators:
        level = levels.get(indicator.node_id, NodeLevel.OUTPUT)
        before = kept.get(str(indicator.id), {})
        owner = names.get(indicator.owner_id) if indicator.owner_id else None

        def pick(own: str, key: str, default: str, before: dict[str, Any] = before) -> str:
            return own.strip() or str(before.get(key) or "") or default

        rows.append(
            {
                "indicator_id": str(indicator.id),
                "code": indicator.code,
                "name": indicator.name,
                "level": level.value,
                "unit": indicator.unit,
                "baseline": _number(indicator.baseline),
                "target": _number(indicator.target),
                "source": pick(indicator.source_of_verification, "source", to_complete(language)),
                "method": pick(
                    indicator.collection_method, "method", tr(DEFAULT_METHOD[level], language)
                ),
                "frequency": pick(
                    indicator.frequency, "frequency", tr(DEFAULT_FREQUENCY[level], language)
                )[:40],
                "responsible": owner
                or str(before.get("responsible") or "")
                or tr(MEAL_OFFICER, language),
                "responsible_id": str(indicator.owner_id)
                if indicator.owner_id
                else before.get("responsible_id"),
                "tools": str(before.get("tools") or ""),
                "disaggregations": list(indicator.disaggregations or []),
            }
        )
    return rows


def _milestone(
    key: str,
    kind: str,
    title: str,
    day: date,
    responsible: str,
    activity_id: UUID | None = None,
) -> dict[str, Any]:
    return {
        "key": key,
        "kind": kind,
        "title": title,
        "date": day.isoformat(),
        "responsible": responsible,
        "activity_id": str(activity_id) if activity_id else None,
    }


def build_calendar(
    project: Project,
    nodes: list[LogframeNode],
    indicators: list[Indicator],
    names: dict[UUID, str],
) -> list[dict[str, Any]]:
    """Calendrier du suivi-évaluation aligné sur le chronogramme et les échéances au bailleur."""
    lang = project.language
    meal, pm = tr(MEAL_OFFICER, lang), tr(PROJECT_MANAGER, lang)
    items: list[dict[str, Any]] = []
    activities = dated_activities(nodes)
    start = project.start_date or (activities[0].planned_start if activities else None)
    end = project.end_date or max(
        (a.planned_end or a.planned_start for a in activities if a.planned_start),
        default=None,
    )
    levels = {n.id: n.level for n in nodes}
    has_results = any(
        levels.get(i.node_id) in (NodeLevel.GOAL, NodeLevel.OUTCOME) for i in indicators
    )

    if start is not None:
        items.append(
            _milestone(
                "baseline",
                "baseline",
                tr("Étude de référence (situation de départ des indicateurs)", lang),
                min(add_months(start, 1), end) if end else add_months(start, 1),
                meal,
            )
        )
    if start is not None and end is not None and end > start:
        # Revues trimestrielles : ITT, retours des communautés, risques, ajustements.
        quarter, number = add_months(start, 3) - timedelta(days=1), 1
        while quarter < end - timedelta(days=30):
            items.append(
                _milestone(
                    f"review-{number}",
                    "review",
                    tr("Revue trimestrielle du suivi n° {number}", lang, number=number),
                    quarter,
                    pm,
                )
            )
            if number % 2 == 0:
                items.append(
                    _milestone(
                        f"quality-{number // 2}",
                        "data_quality",
                        tr("Contrôle de la qualité des données", lang),
                        quarter,
                        meal,
                    )
                )
            quarter, number = add_months(start, 3 * (number + 1)) - timedelta(days=1), number + 1
        duration = (end - start).days
        if duration >= MID_TERM_MIN_DAYS:
            middle = start + timedelta(days=duration // 2)
            items.append(
                _milestone(
                    "mid-term", "evaluation", tr("Évaluation à mi-parcours", lang), middle, meal
                )
            )
            items.append(
                _milestone(
                    "learning-mid",
                    "learning",
                    tr("Atelier d'apprentissage après l'évaluation à mi-parcours", lang),
                    min(middle + timedelta(days=30), end),
                    pm,
                )
            )
        if has_results:
            items.append(
                _milestone(
                    "endline",
                    "collection",
                    tr("Enquête finale (indicateurs d'effet et d'impact)", lang),
                    max(start, end - timedelta(days=45)),
                    meal,
                )
            )
        items.append(
            _milestone(
                "final",
                "evaluation",
                tr("Évaluation finale", lang),
                max(start, end - timedelta(days=14)),
                tr(EVALUATOR, lang),
            )
        )
        items.append(
            _milestone(
                "learning-final",
                "learning",
                tr("Atelier de capitalisation et leçons apprises", lang),
                end,
                pm,
            )
        )

    for activity in activities:
        title = f"{activity.code} {activity.title}".strip()
        periods = occurrences(activity)
        # Activité répétée : une vérification après chacune de ses occurrences.
        for number, (_, day) in enumerate(periods, start=1):
            check = day + timedelta(days=7)
            if end is not None:
                check = min(check, end)
            label = (
                tr("Vérification de la réalisation : {title}", lang, title=title)
                if len(periods) == 1
                else tr(
                    "Vérification de la réalisation : {title} (occurrence {number}/{count})",
                    lang,
                    title=title,
                    number=number,
                    count=len(periods),
                )
            )
            items.append(
                _milestone(
                    f"check-{activity.id}" + (f"-{number}" if len(periods) > 1 else ""),
                    "activity_check",
                    label[:300],
                    check,
                    (names.get(activity.responsible_id) if activity.responsible_id else None)
                    or tr(TEAM, lang),
                    activity.id,
                )
            )

    for index, deadline in enumerate(project.reporting_schedule or []):
        label = str(deadline.get("label") or "").strip()
        kind = str(deadline.get("kind") or "donor")
        items.append(
            _milestone(
                f"report-{index + 1}",
                "report",
                label or tr(REPORT_TITLES.get(kind, REPORT_TITLES["donor"]), lang),
                date.fromisoformat(str(deadline["due_date"])),
                pm,
            )
        )
    return sorted(items, key=lambda m: (m["date"], m["key"]))


REPORT_TITLES = {
    "monthly": "Rapport mensuel au bailleur",
    "quarterly": "Rapport trimestriel au bailleur",
    "annual": "Rapport annuel au bailleur",
    "donor": "Rapport au bailleur",
}


def default_sections(
    project: Project, indicators: list[Indicator], activities: int
) -> list[dict[str, Any]]:
    lang = project.language
    filled = {
        "objectifs": tr(
            "Suivre l'avancement des {count} indicateurs du cadre logique et des {activities} "
            "activités planifiées, rendre compte au bailleur et aux communautés, et tirer les "
            "leçons utiles aux décisions du projet.",
            lang,
            count=len(indicators),
            activities=activities,
        ),
    }
    sections = []
    for key, title in SECTIONS:
        content = filled.get(key, to_complete(lang))
        # `proposed` : dernier texte proposé par Trasséo. Tant que l'équipe ne l'a pas modifié,
        # « Compléter avec Trasséo » peut le remplacer ; un texte de l'équipe est gardé.
        sections.append(
            {"key": key, "title": tr(title, lang), "content": content, "proposed": content}
        )
    return sections


async def propose(
    session: AsyncSession, project: Project, user_id: UUID | None, plan: MealPlan | None = None
) -> MealPlan:
    """Propose le plan (ou le réactualise depuis le chronogramme), sans appel au modèle.

    Sur un plan existant, les parties rédigées et ce que l'équipe a écrit pour chaque indicateur
    sont gardés ; le calendrier est recalculé, les moments ajoutés à la main sont gardés."""
    nodes, indicators, names = await _project_data(session, project)
    calendar = build_calendar(project, nodes, indicators, names)
    if plan is None:
        plan = MealPlan(
            organization_id=project.organization_id,
            project_id=project.id,
            created_by=user_id,
            indicators=indicator_rows(indicators, nodes, names, project.language),
            calendar=calendar,
            sections=default_sections(project, indicators, len(dated_activities(nodes))),
            missing_information=[],
        )
        session.add(plan)
    else:
        generated = {m["key"] for m in calendar}
        manual = [
            m
            for m in plan.calendar
            if str(m.get("key", "")).startswith(("manual-", "traceo-"))
            and m["key"] not in generated
        ]
        plan.calendar = sorted([*calendar, *manual], key=lambda m: (m["date"], m["key"]))
        plan.indicators = indicator_rows(
            indicators, nodes, names, project.language, plan.indicators
        )
        plan.version += 1
    await session.flush()
    return plan


# --- Proposition complétée par Trasséo ------------------------------------------------------


def build_context(
    project: Project,
    nodes: list[LogframeNode],
    plan: MealPlan,
    instructions: str,
) -> str:
    lines = [
        "<projet>",
        f"Titre : {project.title} ({project.code}) ; bailleur : {project.donor or 'non précisé'}",
        f"Langue : {project.language} ; période : {project.start_date or '?'} au "
        f"{project.end_date or '?'}",
        f"Zones : {', '.join(project.zones) or 'non précisées'} ; groupes cibles : "
        f"{', '.join(project.target_groups) or 'non précisés'}",
        f"Description : {project.description or 'non précisée'}",
        "</projet>",
        "<cadre_logique>",
    ]
    for node in nodes:
        period = (
            " (" + " ; ".join(f"{a} → {b}" for a, b in occurrences(node)) + ")"
            if node.planned_start
            else ""
        )
        lines.append(f"- {node.level.value} {node.code} : {node.title}{period}")
    lines += ["</cadre_logique>", "<indicateurs>"]
    for index, row in enumerate(plan.indicators, start=1):
        lines.append(
            f"- I{index} [{row.get('level')}] {row.get('code')} {row.get('name')} ; "
            f"unité : {row.get('unit') or '?'} ; référence : {row.get('baseline') or '?'} ; "
            f"cible : {row.get('target') or '?'} ; source : {row.get('source')} ; "
            f"méthode : {row.get('method')} ; fréquence : {row.get('frequency')} ; "
            f"désagrégations : {', '.join(row.get('disaggregations') or []) or 'aucune'}"
        )
    lines += ["</indicateurs>", "<calendrier>"]
    lines += [f"- {m['date']} [{m['kind']}] {m['title']}" for m in plan.calendar]
    lines.append("</calendrier>")
    if instructions.strip():
        lines += ["<consignes_de_la_personne>", instructions.strip(), "</consignes_de_la_personne>"]
    return "\n".join(lines)


def _blank(text: str, language: str) -> bool:
    return not text.strip() or text.strip() in (TO_COMPLETE, to_complete(language))


async def run_completion(session: AsyncSession, job: Job) -> dict[str, Any]:
    project = await session.get_one(Project, job.project_id)
    plan = await get_plan(session, project)
    if plan is None:
        raise LLMError("Validez d'abord le chronogramme : Trasséo propose alors le plan.")
    if plan.status != "draft":
        raise LLMError("Ce plan est validé : repassez-le en brouillon d'abord.")
    nodes = list(await svc.list_nodes(session, project.id))
    indicators = {str(i.id): i for i in await svc.list_indicators(session, project.id)}
    context = build_context(project, nodes, plan, str(job.params.get("instructions", "")))
    lang = project.language
    result = await call_structured(
        session,
        organization_id=project.organization_id,
        project_id=project.id,
        purpose="meal_plan_generation",
        prompt_version=prompt.VERSION,
        model=get_settings().llm_model_drafting,
        system=prompt.SYSTEM,
        content=prompt.build_content(context, [(s["key"], s["title"]) for s in plan.sections]),
        output_type=MealPlanDraft,
        effort="medium",
    )
    draft = result.output

    written = {s.key: s.content.strip() for s in draft.sections if s.content.strip()}
    sections = []
    for section in plan.sections:
        text = written.get(section["key"])
        untouched = _blank(section["content"], lang) or section["content"] == section.get(
            "proposed"
        )
        if text and untouched:
            section = {**section, "content": text, "proposed": text}
        sections.append(section)
    plan.sections = sections

    # Sources et méthodes : seulement là où la fiche de l'indicateur ne dit rien.
    proposals = {d.ref.strip().upper(): d for d in draft.indicators}
    rows = []
    for index, row in enumerate(plan.indicators, start=1):
        proposal = proposals.get(f"I{index}")
        own = indicators.get(str(row.get("indicator_id")))
        if proposal is None or own is None:
            rows.append(row)
            continue
        row = dict(row)
        for key, value, fixed in (
            ("source", proposal.source, own.source_of_verification),
            ("method", proposal.method, own.collection_method),
            ("frequency", proposal.frequency[:40], own.frequency),
            ("tools", proposal.tools, ""),
        ):
            if value.strip() and not fixed.strip():
                row[key] = value.strip()
        if proposal.responsible.strip() and not own.owner_id:
            row["responsible"] = proposal.responsible.strip()[:200]
        rows.append(row)
    plan.indicators = rows

    # Moments ajoutés par Trasséo : dans la période du projet seulement.
    added = 0
    plan.calendar = [m for m in plan.calendar if not str(m.get("key", "")).startswith("traceo-")]
    for milestone in draft.extra_milestones[:MAX_EXTRA_MILESTONES]:
        try:
            day = date.fromisoformat(milestone.date.strip())
        except ValueError:
            continue
        if (project.start_date and day < project.start_date) or (
            project.end_date and day > project.end_date
        ):
            continue
        added += 1
        plan.calendar.append(
            _milestone(
                f"traceo-{added}",
                milestone.kind,
                milestone.title.strip()[:300] or tr("Moment de suivi", lang),
                day,
                milestone.responsible.strip()[:200],
            )
        )
    plan.calendar = sorted(plan.calendar, key=lambda m: (m["date"], m["key"]))
    plan.missing_information = [m.strip() for m in draft.missing_information if m.strip()]
    plan.completed_by_traceo_at = datetime.now(UTC)
    plan.version += 1
    audit.record(
        session,
        organization_id=project.organization_id,
        actor_id=job.created_by,
        action="meal_plan.completed",
        entity_type="meal_plan",
        entity_id=plan.id,
        data={"version": plan.version},
    )
    await session.flush()
    return {"plan_id": str(plan.id), "milestones_added": added}


# --- Validation, export, réutilisation -------------------------------------------------------


async def apply_to_indicators(session: AsyncSession, project: Project, plan: MealPlan) -> int:
    """Complète les fiches d'indicateurs vides avec le plan validé ; rien n'est écrasé."""
    lang = project.language
    rows = {str(r.get("indicator_id")): r for r in plan.indicators}
    updated = 0
    for indicator in await svc.list_indicators(session, project.id):
        row = rows.get(str(indicator.id))
        if row is None:
            continue
        changed = False
        for attr, key, limit in (
            ("source_of_verification", "source", None),
            ("collection_method", "method", None),
            ("frequency", "frequency", 40),
        ):
            value = str(row.get(key) or "").strip()
            if not getattr(indicator, attr).strip() and value and not _blank(value, lang):
                setattr(indicator, attr, value[:limit] if limit else value)
                changed = True
        responsible = row.get("responsible_id")
        if indicator.owner_id is None and responsible:
            indicator.owner_id = UUID(str(responsible))
            changed = True
        updated += changed
    await session.flush()
    return updated


def _cell(text: Any) -> str:
    return " ".join(str(text or "–").replace("|", "/").split())


KIND_LABELS = {
    "baseline": "Étude de référence",
    "collection": "Collecte",
    "review": "Revue",
    "activity_check": "Vérification d'activité",
    "data_quality": "Qualité des données",
    "evaluation": "Évaluation",
    "report": "Rapport",
    "learning": "Apprentissage",
    "other": "Autre",
}


def indicators_markdown(plan: MealPlan, language: str) -> str:
    head = [
        tr("Indicateur", language),
        tr("Référence → cible", language),
        tr("Source de vérification", language),
        tr("Méthode de collecte", language),
        tr("Fréquence", language),
        tr("Responsable", language),
    ]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for row in plan.indicators:
        values = [
            f"{row.get('code', '')} {row.get('name', '')}".strip(),
            f"{row.get('baseline') or '–'} → {row.get('target') or '–'} {row.get('unit') or ''}",
            row.get("source"),
            " ; ".join(x for x in (row.get("method"), row.get("tools")) if x),
            row.get("frequency"),
            row.get("responsible"),
        ]
        lines.append("| " + " | ".join(_cell(v) for v in values) + " |")
    return "\n".join(lines)


def _day(value: str, language: str) -> str:
    day = date.fromisoformat(value)
    return day.strftime("%d/%m/%Y") if language == "fr" else day.isoformat()


def calendar_markdown(milestones: list[dict[str, Any]], language: str) -> str:
    head = [tr("Date", language), tr("Étape", language), tr("Type", language)]
    head.append(tr("Responsable", language))
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for m in milestones:
        values = [
            _day(m["date"], language),
            m.get("title"),
            tr(KIND_LABELS.get(m.get("kind", "other"), "Autre"), language),
            m.get("responsible"),
        ]
        lines.append("| " + " | ".join(_cell(v) for v in values) + " |")
    return "\n".join(lines)


async def render_document(
    session: AsyncSession, project: Project, plan: MealPlan
) -> RenderedDocument:
    lang = project.language
    status = tr("Validé" if plan.status == "approved" else "Brouillon", lang)
    meta = [
        (tr("Projet", lang), f"{project.title} ({project.code})"),
        (tr("Bailleur", lang), project.donor or "–"),
        (tr("Statut", lang), f"{status}, version {plan.version}"),
    ]
    if project.start_date and project.end_date:
        meta.append(
            (
                tr("Période", lang),
                f"{_day(project.start_date.isoformat(), lang)} – "
                f"{_day(project.end_date.isoformat(), lang)}",
            )
        )
    if plan.approved_at:
        name = await user_name(session, plan.approved_by)
        when = plan.approved_at.strftime("%d/%m/%Y")
        meta.append((tr("Validé le", lang), f"{when} ({name})" if name else when))
    sections = [
        Section(tr("Indicateurs et collecte des données", lang), indicators_markdown(plan, lang)),
        Section(tr("Calendrier du suivi-évaluation", lang), calendar_markdown(plan.calendar, lang)),
        *(Section(s["title"], s["content"]) for s in plan.sections),
    ]
    return RenderedDocument(
        title=tr("Plan de suivi-évaluation", lang),
        subtitle=f"{project.code} · {project.title}",
        meta=meta,
        sections=sections,
    )


async def periodic_block(session: AsyncSession, project: Project, start: date, end: date) -> str:
    """Repère pour un rapport périodique : le plan validé, ses sources et méthodes, et les
    moments de suivi-évaluation prévus sur la période. Vide sans plan validé."""
    plan = await get_plan(session, project)
    if plan is None or plan.status != "approved":
        return ""
    lang = project.language
    period = [
        m for m in plan.calendar if start.isoformat() <= str(m.get("date", "")) <= end.isoformat()
    ]
    lines = ["<plan_suivi_evaluation>", "Indicateurs et collecte :"]
    lines += [
        f"- {r.get('code')} {r.get('name')} : source {r.get('source')} ; méthode "
        f"{r.get('method')} ; fréquence {r.get('frequency')} ; responsable {r.get('responsible')}"
        for r in plan.indicators
    ]
    lines.append("Moments de suivi-évaluation prévus sur la période :")
    lines += [f"- {m['date']} : {m['title']}" for m in period] or [tr("Aucun", lang)]
    lines.append("</plan_suivi_evaluation>")
    return "\n".join(lines)

"""Rapport narratif : sources, contexte de rédaction, génération IA, contrôle des renvois, rendu."""

import asyncio
import re
import tempfile
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.documents.filetypes import EXTENSIONS
from app.documents.render import Figure, RenderedDocument, Section
from app.documents.storage import get_storage
from app.i18n import tr
from app.llm.client import LLMError
from app.llm.privacy import pseudonymize
from app.llm.prompts import narrative_report as prompt
from app.models import (
    ActivityExecution,
    ActivityRecording,
    Evidence,
    EvidenceKind,
    Expense,
    Indicator,
    Job,
    LogframeNode,
    NarrativeReport,
    Project,
    RecordingStatus,
    ReportStatus,
    ReportVersion,
    TermsOfReference,
)
from app.schemas.execution import Participants
from app.schemas.report import ReportDraft
from app.services import audit, recordings, templates, transcription
from app.services import projects as svc
from app.services.ai import call_structured
from app.services.tor import activity_lines, fmt, to_complete

REPORT_SECTIONS: list[tuple[str, str]] = [
    ("resume", "Résumé"),
    ("contexte", "Rappel du contexte et des objectifs"),
    ("deroulement", "Déroulement de l'activité"),
    ("participants", "Participants"),
    ("resultats", "Résultats obtenus : prévu et réalisé"),
    ("ecarts", "Écarts et explications"),
    ("budget", "Exécution budgétaire"),
    ("difficultes", "Difficultés rencontrées et solutions"),
    ("redevabilite", "Redevabilité : retours des participants et protection"),
    ("lecons", "Leçons apprises et recommandations"),
]
# Sections calculées à partir des données saisies, jamais rédigées par le modèle.
COMPUTED = {"participants", "budget"}
MAX_SOURCE_CHARS = 15_000
MAX_FIGURES = 12
# Un enregistrement de l'activité fait plus de N jours avant ou après l'exécution n'en parle pas.
RECORDING_MARGIN_DAYS = 15
STATUS_LABELS = {
    ReportStatus.DRAFT: "Brouillon",
    ReportStatus.SUBMITTED: "Soumis pour validation",
    ReportStatus.APPROVED: "Approuvé",
}
_REF = re.compile(r"\[([SP]\d+)\]")


async def get_execution(
    session: AsyncSession, project: Project, execution_id: UUID
) -> ActivityExecution:
    execution = await session.scalar(
        select(ActivityExecution)
        .where(ActivityExecution.id == execution_id, ActivityExecution.project_id == project.id)
        .options(selectinload(ActivityExecution.evidence))
    )
    if execution is None:
        raise svc.not_found("Exécution")
    return execution


async def get_report(
    session: AsyncSession, project: Project, report_id: UUID, *, for_update: bool = False
) -> NarrativeReport:
    """`for_update` : ligne verrouillée jusqu'à la fin de la transaction (changement de statut)."""
    query = select(NarrativeReport).where(
        NarrativeReport.id == report_id, NarrativeReport.project_id == project.id
    )
    report = await session.scalar(query.with_for_update() if for_update else query)
    if report is None:
        raise svc.not_found("Rapport")
    return report


CALCULATION = {
    "sum": "somme des valeurs",
    "latest": "dernière valeur",
    "mean": "moyenne des valeurs",
    "percent": "pourcentage (numérateurs / dénominateurs)",
}


def snapshot(
    session: AsyncSession, report: NarrativeReport, user_id: UUID | None, note: str
) -> None:
    session.add(
        ReportVersion(
            organization_id=report.organization_id,
            report_id=report.id,
            version=report.version,
            title=report.title,
            sections=report.sections,
            note=note,
            created_by=user_id,
        )
    )


def reportable_photos(execution: ActivityExecution) -> list[Evidence]:
    """Photos reprises dans le rapport : seulement celles dont le consentement est acquis."""
    return [
        e
        for e in execution.evidence
        if e.kind == EvidenceKind.PHOTO and e.consent_given and e.thumbnail_key
    ][:MAX_FIGURES]


def participants_markdown(execution: ActivityExecution, language: str = "fr") -> str:
    p = Participants.model_validate(execution.participants)
    if p.total == 0:
        return tr("[À compléter : aucun participant n'a été saisi pour cette exécution.]", language)
    table = "\n".join(
        [
            tr("| Femmes | Hommes | Filles | Garçons | Total |", language),
            "|---|---|---|---|---|",
            f"| {p.women} | {p.men} | {p.girls} | {p.boys} | **{p.total}** |",
        ]
    )
    if p.with_disability:
        table += "\n\n" + tr(
            "Dont {count} personne(s) en situation de handicap.", language, count=p.with_disability
        )
    return table


async def budget_markdown(
    session: AsyncSession, project: Project, execution: ActivityExecution
) -> str:
    lang = project.language
    activity = await session.get_one(LogframeNode, execution.activity_id)
    lines = await activity_lines(session, activity)
    if not lines:
        return tr("[À compléter : aucune ligne budgétaire n'est rattachée à cette activité.]", lang)
    ids = [line.id for line in lines]
    here = dict(
        (
            await session.execute(
                select(Expense.budget_line_id, func.sum(Expense.amount))
                .where(Expense.execution_id == execution.id, Expense.budget_line_id.in_(ids))
                .group_by(Expense.budget_line_id)
            )
        ).all()
    )
    total_spent = dict(
        (
            await session.execute(
                select(Expense.budget_line_id, func.sum(Expense.amount))
                .where(Expense.budget_line_id.in_(ids))
                .group_by(Expense.budget_line_id)
            )
        ).all()
    )
    c = project.currency
    rows = [
        tr(
            "| Ligne | Prévu ({c}) | Dépensé pour cette exécution ({c}) | Dépensé cumulé ({c}) "
            "| Exécution cumulée |",
            lang,
            c=c,
        ),
        "|---|---|---|---|---|",
    ]
    for line in lines:
        spent = total_spent.get(line.id, Decimal(0))
        rate = f"{fmt(spent / line.planned * 100, 0, lang)} %" if line.planned else "–"
        rows.append(
            f"| {line.donor_line_code} {line.label} | {fmt(line.planned, language=lang)} "
            f"| {fmt(here.get(line.id, Decimal(0)), language=lang)} "
            f"| {fmt(spent, language=lang)} | {rate} |"
        )
    table = "\n".join(rows)
    if not here:
        table += "\n\n" + tr(
            "[À compléter : aucune dépense réelle n'a été saisie pour cette exécution.]", lang
        )
    return table


async def transcribe_evidence(
    session: AsyncSession, execution: ActivityExecution, language: str = "fr"
) -> list[str]:
    """Transcrit (sur le serveur) les pièces audio qui ne l'ont pas encore été ; le texte est
    gardé avec la pièce. Renvoie ce qui n'a pas pu être repris, à signaler dans le rapport."""
    problems = []
    for evidence in execution.evidence:
        if evidence.kind != EvidenceKind.AUDIO:
            continue
        if not evidence.consent_given:
            problems.append(
                tr(
                    "L'enregistrement « {name} » n'est pas repris : le consentement des personnes "
                    "enregistrées n'est pas indiqué.",
                    language,
                    name=evidence.filename,
                )
            )
            continue
        if not (evidence.extra or {}).get("transcribed"):
            storage_key, suffix = evidence.storage_key, EXTENSIONS.get(evidence.content_type, "bin")
            await session.commit()  # rien à garder ouvert pendant la transcription
            try:
                with tempfile.TemporaryDirectory(prefix="trasseo-audio-") as folder:
                    path = Path(folder) / f"audio.{suffix}"
                    with path.open("wb") as out:
                        async for chunk in get_storage().stream(storage_key):
                            out.write(chunk)
                    result = await transcription.transcribe(path, None)
            except transcription.TranscriptionError as exc:
                problems.append(
                    tr(
                        "L'enregistrement « {name} » n'a pas pu être transcrit : {error}",
                        language,
                        name=evidence.filename,
                        error=tr(str(exc), language),
                    )
                )
                continue
            evidence.text = result.text.replace("\x00", "")
            evidence.extra = {**(evidence.extra or {}), "transcribed": True}
            await session.commit()
        if not evidence.text.strip():
            problems.append(
                tr(
                    "Aucune parole reconnue dans l'enregistrement « {name} ».",
                    language,
                    name=evidence.filename,
                )
            )
    return problems


def _days_apart(execution: ActivityExecution, day: date) -> int:
    end = execution.end_date or execution.start_date
    return max((execution.start_date - day).days, (day - end).days, 0)


async def recordings_of(
    session: AsyncSession, execution: ActivityExecution
) -> list[ActivityRecording]:
    """Enregistrements faits sur la fiche de l'activité qui parlent de cette exécution : ceux dont
    elle est, parmi les exécutions de l'activité, la plus proche par la date."""
    found = await session.scalars(
        select(ActivityRecording)
        .where(
            ActivityRecording.activity_id == execution.activity_id,
            ActivityRecording.recorded_on
            >= execution.start_date - timedelta(days=RECORDING_MARGIN_DAYS),
            ActivityRecording.recorded_on
            <= (execution.end_date or execution.start_date) + timedelta(days=RECORDING_MARGIN_DAYS),
        )
        .order_by(ActivityRecording.recorded_on, ActivityRecording.created_at)
    )
    others = list(
        await session.scalars(
            select(ActivityExecution)
            .where(ActivityExecution.activity_id == execution.activity_id)
            .order_by(ActivityExecution.start_date, ActivityExecution.created_at)
        )
    )
    return [
        recording
        for recording in found
        if min(others, key=lambda e: _days_apart(e, recording.recorded_on)).id == execution.id
    ]


def recording_text(recording: ActivityRecording, activity: LogframeNode) -> str:
    if recording.analysis_status == "done":
        return recordings.report_text(recording, activity)
    return pseudonymize(recording.transcript)


async def build_sources(
    session: AsyncSession, execution: ActivityExecution, language: str = "fr"
) -> tuple[list[dict[str, Any]], list[str]]:
    """Sources numérotées (S pour les textes, P pour les photos) et leur texte pour le modèle."""
    sources: list[dict[str, Any]] = []
    blocks: list[str] = []
    p = Participants.model_validate(execution.participants)
    period = str(execution.start_date)
    if execution.end_date and execution.end_date != execution.start_date:
        period += f" au {execution.end_date}"
    field_notes = "\n".join(
        [
            f"Intitulé : {execution.title or 'non précisé'}",
            f"Dates : {period}",
            f"Lieu : {execution.location or 'non précisé'}",
            f"État : {'réalisée' if execution.status == 'completed' else 'en cours'}",
            f"Participants : {p.women} femmes, {p.men} hommes, {p.girls} filles, {p.boys} garçons "
            f"(total {p.total}, dont {p.with_disability} en situation de handicap)",
            f"Notes de l'équipe : {execution.notes or 'aucune'}",
        ]
    )
    sources.append(
        {"ref": "S1", "label": tr("Saisie de l'exécution et notes de terrain", language)}
    )
    blocks.append(f'<source ref="S1">\n{field_notes}\n</source>')

    tor = await session.scalar(
        select(TermsOfReference).where(TermsOfReference.activity_id == execution.activity_id)
    )
    if tor is not None:
        ref = f"S{len(sources) + 1}"
        sources.append(
            {
                "ref": ref,
                "label": tr("TdR de l'activité (version {version})", language, version=tor.version),
            }
        )
        body = "\n\n".join(f"## {s['title']}\n{s['content']}" for s in tor.sections)
        blocks.append(f'<source ref="{ref}" type="tdr">\n{body[:MAX_SOURCE_CHARS]}\n</source>')

    for evidence in execution.evidence:
        if evidence.kind == EvidenceKind.PHOTO or not evidence.text.strip():
            continue
        # Une liste de présence ne contient que des noms, numéros et signatures : elle reste dans
        # le dossier, sans être envoyée au modèle. Les effectifs viennent de la saisie (S1).
        if evidence.kind == EvidenceKind.ATTENDANCE:
            continue
        audio = evidence.kind == EvidenceKind.AUDIO
        # Consentement retiré depuis la transcription : l'enregistrement n'est plus repris.
        if audio and not evidence.consent_given:
            continue
        ref = f"S{len(sources) + 1}"
        label = f"{evidence.filename}"
        sources.append({"ref": ref, "label": label, "evidence_id": str(evidence.id)})
        text = pseudonymize(evidence.text.strip()) if audio else evidence.text.strip()
        if len(text) > MAX_SOURCE_CHARS:
            text = text[:MAX_SOURCE_CHARS] + "\n[… document tronqué]"
        blocks.append(
            f'<source ref="{ref}" type="{evidence.kind.value}" fichier="{evidence.filename}">'
            f"\n{text}\n</source>"
        )

    activity = await session.get_one(LogframeNode, execution.activity_id)
    for recording in await recordings_of(session, execution):
        text = recording_text(recording, activity).strip()
        if not text:
            continue
        ref = f"S{len(sources) + 1}"
        name = recording.title or recording.filename
        sources.append(
            {
                "ref": ref,
                "label": tr(
                    "Enregistrement audio du {date} : {name}",
                    language,
                    date=f"{recording.recorded_on:%d/%m/%Y}",
                    name=name,
                ),
            }
        )
        if len(text) > MAX_SOURCE_CHARS:
            text = text[:MAX_SOURCE_CHARS] + "\n[… document tronqué]"
        blocks.append(f'<source ref="{ref}" type="audio">\n{text}\n</source>')

    for index, photo in enumerate(reportable_photos(execution), start=1):
        ref = f"P{index}"
        caption = photo.caption or "sans légende"
        label = tr(
            "Photo : {caption}", language, caption=photo.caption or tr("sans légende", language)
        )
        sources.append({"ref": ref, "label": label, "evidence_id": str(photo.id)})
        taken = f", prise le {photo.taken_at:%d/%m/%Y}" if photo.taken_at else ""
        blocks.append(f'<source ref="{ref}" type="photo">Légende : {caption}{taken}</source>')
    return sources, blocks


async def build_context(
    session: AsyncSession, project: Project, execution: ActivityExecution, blocks: list[str]
) -> str:
    nodes = {n.id: n for n in await svc.list_nodes(session, project.id)}
    chain = [nodes[execution.activity_id]]
    while chain[0].parent_id and chain[0].parent_id in nodes:
        chain.insert(0, nodes[chain[0].parent_id])
    indicators = (
        await session.scalars(select(Indicator).where(Indicator.node_id.in_([n.id for n in chain])))
    ).all()
    parts = [
        "<projet>",
        f"Titre : {project.title} ({project.code}) ; bailleur : {project.donor or 'non précisé'}",
        f"Langue : {project.language}",
        "</projet>",
        "<cadre_logique>",
        *[f"{'  ' * d}- {n.level.value} {n.code} : {n.title}" for d, n in enumerate(chain)],
        "</cadre_logique>",
        "<indicateurs>",
        *[
            f"- code {i.code} ({nodes[i.node_id].code}) : {i.name} ; unité {i.unit or '?'} ; "
            f"cible {i.target if i.target is not None else 'inconnue'} ; "
            f"calcul {CALCULATION.get(i.aggregation, 'dernière valeur')}"
            for i in indicators
        ],
        "</indicateurs>",
        "<sources>",
        *blocks,
        "</sources>",
    ]
    return "\n".join(parts)


def check_refs(content: str, known: set[str], language: str = "fr") -> str:
    """Signale les renvois vers des sources inconnues, pour que le relecteur les voie."""
    unknown = tr("[source introuvable]", language)
    return _REF.sub(lambda m: m[0] if m[1] in known else unknown, content)


async def run_report_generation(session: AsyncSession, job: Job) -> dict[str, Any]:
    project = await session.get_one(Project, job.project_id)
    execution = await get_execution(session, project, UUID(job.params["execution_id"]))
    report = await session.scalar(
        select(NarrativeReport).where(NarrativeReport.execution_id == execution.id)
    )
    if report is not None and report.status != ReportStatus.DRAFT:
        raise LLMError("Ce rapport est soumis ou approuvé : repassez-le en brouillon d'abord.")

    lang = project.language
    problems = await transcribe_evidence(session, execution, lang)
    problems += [
        tr(
            "L'enregistrement « {name} » de l'activité n'est pas repris : sa transcription n'est "
            "pas disponible.",
            lang,
            name=r.title or r.filename,
        )
        for r in await recordings_of(session, execution)
        if r.status != RecordingStatus.TRANSCRIBED
    ]
    sources, blocks = await build_sources(session, execution, lang)
    context = await build_context(session, project, execution, blocks)
    plan = await templates.resolve(
        session, project, "report", REPORT_SECTIONS, report.template_id if report else None
    )
    if model := templates.model_block(plan):
        context = f"{context}\n{model}"
    result = await call_structured(
        session,
        organization_id=project.organization_id,
        project_id=project.id,
        purpose="report_generation",
        prompt_version=prompt.VERSION,
        model=get_settings().llm_model_drafting,
        system=prompt.SYSTEM,
        content=prompt.build_content(context, templates.wanted(plan, COMPUTED)),
        output_type=ReportDraft,
        effort="medium",
    )
    draft = result.output
    known = {s["ref"] for s in sources}
    written = {s.key: check_refs(s.content.strip(), known, lang) for s in draft.sections}
    computed = {
        "participants": participants_markdown(execution, lang),
        "budget": await budget_markdown(session, project, execution),
    }
    sections = templates.assemble(plan, {**written, **computed}, to_complete(lang))

    indicators = {
        i.code: i
        for i in await session.scalars(select(Indicator).where(Indicator.project_id == project.id))
        if i.code
    }
    suggestions = [
        {
            "indicator_id": str(indicators[s.indicator_code].id),
            "code": s.indicator_code,
            "name": indicators[s.indicator_code].name,
            "unit": indicators[s.indicator_code].unit,
            "value": str(Decimal(str(s.value))),
            "justification": s.justification,
            "source_ref": s.source_ref if s.source_ref in known else "",
            "applied_value_id": None,
        }
        for s in draft.indicator_suggestions
        if s.indicator_code in indicators and s.value >= 0
    ]

    if report is None:
        report = NarrativeReport(
            organization_id=project.organization_id,
            project_id=project.id,
            execution_id=execution.id,
            created_by=job.created_by,
        )
        session.add(report)
    else:
        report.version += 1
    report.title = (draft.title or tr("Rapport : {title}", lang, title=execution.title))[:300]
    report.sections = sections
    report.template_id = plan.template_id
    report.sources = sources
    report.missing_information = [*draft.missing_information, *problems]
    report.indicator_suggestions = suggestions
    await session.flush()
    snapshot(session, report, job.created_by, "Rédigé par Trasséo")
    audit.record(
        session,
        organization_id=project.organization_id,
        actor_id=job.created_by,
        action="report.generated",
        entity_type="narrative_report",
        entity_id=report.id,
        data={"title": report.title, "version": report.version},
    )
    await session.flush()
    return {"report_id": str(report.id), "missing_information": len(report.missing_information)}


def _to_jpeg(data: bytes) -> bytes:
    from PIL import Image

    image = Image.open(BytesIO(data)).convert("RGB")
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=85)
    return buffer.getvalue()


async def render_document(
    session: AsyncSession, project: Project, report: NarrativeReport
) -> RenderedDocument:
    lang = project.language
    execution = await get_execution(session, project, report.execution_id)
    activity = await session.get_one(LogframeNode, execution.activity_id)
    period = execution.start_date.strftime("%d/%m/%Y")
    if execution.end_date and execution.end_date != execution.start_date:
        period += tr(" au {date}", lang, date=f"{execution.end_date:%d/%m/%Y}")
    status = tr(STATUS_LABELS[report.status], lang)
    meta = [
        (tr("Projet", lang), f"{project.title} ({project.code})"),
        (tr("Bailleur", lang), project.donor or "–"),
        (tr("Activité", lang), f"{activity.code} {activity.title}".strip()),
        (
            tr("Dates et lieu", lang),
            f"{period}{', ' + execution.location if execution.location else ''}",
        ),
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
    storage = get_storage()
    figures = []
    for index, photo in enumerate(reportable_photos(execution), start=1):
        data = await asyncio.to_thread(_to_jpeg, await storage.get(photo.thumbnail_key))
        figures.append(Figure(data, f"P{index} : {photo.caption or photo.filename}"))
    return RenderedDocument(
        title=report.title,
        subtitle=tr("Rapport narratif d'activité", lang),
        meta=meta,
        sections=sections,
        figures=figures,
    )

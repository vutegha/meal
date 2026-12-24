"""Déroulement d'une exécution : Trasséo propose un rapport à partir des notes ou de la synthèse
dictée du responsable. Rien n'est enregistré : la proposition revient dans le formulaire."""

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.llm.privacy import pseudonymize
from app.llm.prompts import execution_narrative as prompt
from app.models import Job, LogframeNode, Project
from app.schemas.execution import NarrativeDraft, NarrativeRequest
from app.services.ai import call_structured

PURPOSE = "execution_narrative"
# Longueur acceptée pour le champ « Déroulement » (schemas.execution.ExecutionIn.notes).
MAX_CHARS = 20_000


def _context(project: Project, activity: LogframeNode, entry: NarrativeRequest) -> str:
    lines = [
        f"Langue du projet : {project.language}",
        f"Projet : {project.code} · {project.title}",
        f"Activité : {activity.code} {activity.title}".strip(),
    ]
    if activity.description:
        lines.append(f"Description de l'activité : {activity.description}")
    if activity.planned_start or activity.planned_end:
        lines.append(
            f"Période prévue : {activity.planned_start or '?'} → {activity.planned_end or '?'}"
        )
    if entry.start_date:
        lines.append(f"Dates de réalisation : {entry.start_date} → {entry.end_date or '?'}")
    if entry.location:
        lines.append(f"Lieu : {entry.location}")
    people = entry.participants
    if people.total:
        lines.append(
            f"Participants : {people.women} femmes, {people.men} hommes, {people.girls} filles, "
            f"{people.boys} garçons, dont {people.with_disability} personnes handicapées"
        )
    return "\n".join(lines)


async def run(session: AsyncSession, job: Job) -> dict[str, Any]:
    activity = await session.get_one(LogframeNode, UUID(job.params["activity_id"]))
    project = await session.get_one(Project, activity.project_id)
    entry = NarrativeRequest.model_validate(job.params["entry"])
    result = await call_structured(
        session,
        organization_id=project.organization_id,
        project_id=project.id,
        purpose=PURPOSE,
        prompt_version=prompt.VERSION,
        model=get_settings().llm_model_drafting,
        system=prompt.SYSTEM,
        content=prompt.build_content(
            _context(project, activity, entry), pseudonymize(entry.notes.strip())
        ),
        output_type=NarrativeDraft,
        effort="medium",
        max_tokens=16000,
    )
    return {
        "content": result.output.content.strip()[:MAX_CHARS],
        "missing_information": result.output.missing_information,
    }

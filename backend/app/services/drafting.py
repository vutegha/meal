"""Rédaction de projets : gabarit de sections, versions d'une section et rédaction par l'IA.

Une section avance par versions. Une version proposée (par l'IA ou écrite à la main) attend
d'être acceptée : seul le texte accepté entre dans le document. Rien de ce module ne lit ni ne
modifie les données du cycle MEAL.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.llm.client import LLMError
from app.llm.prompts import drafting_section as prompt
from app.models import Draft, DraftSection, DraftSectionVersion, Job
from app.models.drafting import LANGUAGES
from app.schemas.drafting import (
    DraftIn,
    DraftOut,
    DraftSectionOut,
    DraftSummary,
    DraftVersionOut,
    SectionText,
)
from app.services import audit
from app.services.ai import call_structured

PURPOSE = "drafting_section"

# Gabarit par défaut d'une note conceptuelle ou d'une proposition : clé, titre et consigne de
# chaque section, en français puis en anglais (ordre de `LANGUAGES`).
DEFAULT_SECTIONS: tuple[tuple[str, tuple[str, str], tuple[str, str]], ...] = (
    (
        "context",
        ("Contexte et justification", "Context and rationale"),
        (
            "Situation de la zone et des populations concernées, et raisons d'intervenir "
            "maintenant.",
            "Situation of the area and of the people concerned, and why action is needed now.",
        ),
    ),
    (
        "problem",
        ("Analyse du problème", "Problem analysis"),
        (
            "Le problème central, ses causes et ses conséquences pour les populations visées.",
            "The core problem, its causes and its consequences for the target population.",
        ),
    ),
    (
        "theory_of_change",
        ("Théorie du changement", "Theory of change"),
        (
            "Comment les activités mènent aux résultats puis à l'objectif, et sur quelles "
            "hypothèses.",
            "How activities lead to results and then to the objective, and under which "
            "assumptions.",
        ),
    ),
    (
        "objectives",
        ("Objectifs et résultats attendus", "Objectives and expected results"),
        (
            "Objectif général, objectifs spécifiques et résultats attendus, formulés de façon "
            "mesurable.",
            "Overall objective, specific objectives and expected results, stated in measurable "
            "terms.",
        ),
    ),
    (
        "activities",
        ("Activités", "Activities"),
        (
            "Activités prévues pour chaque résultat, avec leur public et leur calendrier "
            "indicatif.",
            "Planned activities for each result, with their audience and indicative timing.",
        ),
    ),
    (
        "logframe",
        ("Cadre logique", "Logical framework"),
        (
            "Tableau des objectifs, résultats, indicateurs, sources de vérification et hypothèses.",
            "Table of objectives, results, indicators, means of verification and assumptions.",
        ),
    ),
    (
        "monitoring",
        ("Suivi, évaluation et redevabilité", "Monitoring, evaluation and accountability"),
        (
            "Comment les résultats seront mesurés, par qui, à quelle fréquence, et comment les "
            "communautés donneront leur avis.",
            "How results will be measured, by whom, how often, and how communities will give "
            "feedback.",
        ),
    ),
    (
        "budget",
        ("Budget", "Budget"),
        (
            "Grandes lignes du budget par résultat ou par poste, et coûts de fonctionnement.",
            "Main budget lines by result or by cost category, and running costs.",
        ),
    ),
    (
        "risks",
        ("Risques et mesures d'atténuation", "Risks and mitigation measures"),
        (
            "Principaux risques, leur probabilité, leur effet et la réponse prévue.",
            "Main risks, their likelihood, their impact and the planned response.",
        ),
    ),
    (
        "sustainability",
        ("Durabilité", "Sustainability"),
        (
            "Ce qui restera après le projet et qui en prendra la suite.",
            "What will remain after the project and who will take it over.",
        ),
    ),
    (
        "capacity",
        ("Capacité de l'organisation", "Organisational capacity"),
        (
            "Expérience, équipe, partenaires et moyens qui rendent l'organisation crédible pour "
            "ce projet.",
            "Experience, team, partners and resources that make the organisation credible for "
            "this project.",
        ),
    ),
)


def _not_found(message: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, message)


def new_draft(org_id: UUID, body: DraftIn, user_id: UUID) -> Draft:
    """Brouillon avec les sections du gabarit par défaut, dans la langue du document."""
    language = LANGUAGES.index(body.language)
    return Draft(
        organization_id=org_id,
        title=body.title.strip(),
        donor=body.donor.strip(),
        language=body.language,
        brief=body.brief.strip(),
        created_by=user_id,
        sections=[
            DraftSection(
                organization_id=org_id,
                position=position,
                key=key,
                title=titles[language],
                guidance=guidance[language],
                status="todo",
                content="",
            )
            for position, (key, titles, guidance) in enumerate(DEFAULT_SECTIONS, 1)
        ],
    )


async def get_draft(session: AsyncSession, org_id: UUID, draft_id: UUID) -> Draft:
    draft = await session.scalar(
        select(Draft)
        .where(Draft.id == draft_id, Draft.organization_id == org_id)
        .options(selectinload(Draft.sections))
        # Relu de la base à chaque fois : dates et états à jour après une écriture.
        .execution_options(populate_existing=True)
    )
    if draft is None:
        raise _not_found("Brouillon introuvable")
    return draft


async def lock_section(session: AsyncSession, draft: Draft, section_id: UUID) -> DraftSection:
    """La section, verrouillée jusqu'à la fin de la transaction : deux écritures simultanées
    (deux propositions, une validation pendant une rédaction) se suivent au lieu de se croiser."""
    section = await session.scalar(
        select(DraftSection)
        .where(DraftSection.id == section_id, DraftSection.draft_id == draft.id)
        .with_for_update()
    )
    if section is None:
        raise _not_found("Section introuvable")
    return section


def touch(draft: Draft) -> None:
    """Le brouillon remonte dans la liste dès qu'une de ses sections change."""
    draft.updated_at = datetime.now(UTC)


async def pending(session: AsyncSession, section_id: UUID) -> DraftSectionVersion | None:
    """La version en attente de validation, s'il y en a une."""
    return await session.scalar(
        select(DraftSectionVersion)
        .where(
            DraftSectionVersion.section_id == section_id,
            DraftSectionVersion.state == "proposed",
        )
        .order_by(DraftSectionVersion.number.desc())
        .limit(1)
        .execution_options(populate_existing=True)
    )


async def proposals(
    session: AsyncSession, section_ids: Sequence[UUID]
) -> dict[UUID, DraftSectionVersion]:
    """Version en attente de chaque section qui en a une."""
    rows = await session.scalars(
        select(DraftSectionVersion)
        .where(
            DraftSectionVersion.section_id.in_(section_ids),
            DraftSectionVersion.state == "proposed",
        )
        .order_by(DraftSectionVersion.number)
        .execution_options(populate_existing=True)
    )
    return {version.section_id: version for version in rows}


async def propose(
    session: AsyncSession,
    section: DraftSection,
    *,
    content: str,
    origin: str,
    user_id: UUID | None,
    instructions: str = "",
    notes: dict[str, Any] | None = None,
) -> DraftSectionVersion:
    """Nouvelle version en attente. Une proposition restée sans réponse est remplacée (et non
    écartée : personne ne l'a refusée) : il n'y en a jamais qu'une à valider par section."""
    await session.execute(
        update(DraftSectionVersion)
        .where(
            DraftSectionVersion.section_id == section.id,
            DraftSectionVersion.state == "proposed",
        )
        .values(state="superseded")
    )
    last = await session.scalar(
        select(func.max(DraftSectionVersion.number)).where(
            DraftSectionVersion.section_id == section.id
        )
    )
    version = DraftSectionVersion(
        organization_id=section.organization_id,
        section_id=section.id,
        number=(last or 0) + 1,
        origin=origin,
        state="proposed",
        content=content.strip(),
        instructions=instructions.strip(),
        notes=notes or {},
        created_by=user_id,
    )
    session.add(version)
    section.status = "proposed"
    await session.flush()
    return version


def accept(section: DraftSection, version: DraftSectionVersion) -> None:
    """Le texte proposé devient le texte de la section."""
    version.state = "accepted"
    section.content = version.content
    section.status = "validated"


def reject(section: DraftSection, version: DraftSectionVersion) -> None:
    """La proposition est écartée : la section garde son texte validé, s'il y en a un."""
    version.state = "rejected"
    section.status = "validated" if section.content.strip() else "todo"


def version_out(version: DraftSectionVersion) -> DraftVersionOut:
    notes = version.notes or {}
    return DraftVersionOut(
        id=version.id,
        number=version.number,
        origin=version.origin,
        state=version.state,
        content=version.content,
        instructions=version.instructions,
        to_verify=[str(item) for item in notes.get("to_verify", [])],
        questions=[str(item) for item in notes.get("questions", [])],
        created_by=version.created_by,
        created_at=version.created_at,
    )


def section_out(section: DraftSection, proposal: DraftSectionVersion | None) -> DraftSectionOut:
    return DraftSectionOut(
        id=section.id,
        position=section.position,
        key=section.key,
        title=section.title,
        guidance=section.guidance,
        status=section.status,
        content=section.content,
        proposal=version_out(proposal) if proposal else None,
        updated_at=section.updated_at,
    )


async def draft_out(session: AsyncSession, draft: Draft) -> DraftOut:
    waiting = await proposals(session, [section.id for section in draft.sections])
    return DraftOut(
        id=draft.id,
        title=draft.title,
        donor=draft.donor,
        language=draft.language,
        brief=draft.brief,
        created_by=draft.created_by,
        created_at=draft.created_at,
        updated_at=draft.updated_at,
        sections=[section_out(section, waiting.get(section.id)) for section in draft.sections],
    )


async def summaries(session: AsyncSession, org_id: UUID) -> list[DraftSummary]:
    """Brouillons de l'organisation, le dernier modifié d'abord, avec l'avancement de chacun."""
    drafts = list(
        await session.scalars(
            select(Draft)
            .where(Draft.organization_id == org_id)
            .order_by(Draft.updated_at.desc(), Draft.id)
        )
    )
    counts: dict[UUID, dict[str, int]] = {draft.id: {} for draft in drafts}
    rows = await session.execute(
        select(DraftSection.draft_id, DraftSection.status, func.count())
        .where(DraftSection.draft_id.in_(list(counts)))
        .group_by(DraftSection.draft_id, DraftSection.status)
    )
    for draft_id, section_status, count in rows:
        counts[draft_id][section_status] = count
    return [
        DraftSummary(
            id=draft.id,
            title=draft.title,
            donor=draft.donor,
            language=draft.language,
            sections=sum(counts[draft.id].values()),
            validated=counts[draft.id].get("validated", 0),
            proposed=counts[draft.id].get("proposed", 0),
            created_at=draft.created_at,
            updated_at=draft.updated_at,
        )
        for draft in drafts
    ]


async def run_section_generation(session: AsyncSession, job: Job) -> dict[str, Any]:
    """Rédige une section par l'IA et l'enregistre comme proposition à valider."""
    draft = await session.scalar(
        select(Draft)
        .where(Draft.id == UUID(job.params["draft_id"]))
        .options(selectinload(Draft.sections))
    )
    if draft is None:
        raise LLMError("Ce brouillon a été supprimé.")
    target = next((s for s in draft.sections if str(s.id) == job.params["section_id"]), None)
    if target is None:
        raise LLMError("Cette section n'existe plus.")
    instructions = str(job.params.get("instructions", ""))
    waiting = await pending(session, target.id)
    context = prompt.build_context(
        title=draft.title,
        donor=draft.donor,
        language=draft.language,
        brief=draft.brief,
        plan=[section.title for section in draft.sections],
        validated=[
            (section.title, section.content)
            for section in draft.sections
            if section.id != target.id and section.content.strip()
        ],
    )
    result = await call_structured(
        session,
        organization_id=draft.organization_id,
        project_id=None,
        purpose=PURPOSE,
        prompt_version=prompt.VERSION,
        model=get_settings().llm_model_drafting,
        system=prompt.SYSTEM,
        content=prompt.build_content(
            context,
            section=target.title,
            guidance=target.guidance,
            # Une réécriture part de la proposition en attente, sinon du texte validé.
            current=waiting.content if waiting else target.content,
            instructions=instructions,
        ),
        output_type=SectionText,
        effort="medium",
    )
    text = result.output
    if not text.content.strip():
        raise LLMError("Le modèle n'a renvoyé aucun texte pour cette section.")
    section = await lock_section(session, draft, target.id)
    version = await propose(
        session,
        section,
        content=text.content,
        origin="ai",
        user_id=job.created_by,
        instructions=instructions,
        notes={"to_verify": text.to_verify, "questions": text.questions},
    )
    touch(draft)
    audit.record(
        session,
        organization_id=draft.organization_id,
        actor_id=job.created_by,
        action="drafting.section_generated",
        entity_type="draft",
        entity_id=draft.id,
        data={"section": section.title, "version": version.number},
    )
    await session.flush()
    return {
        "draft_id": str(draft.id),
        "section_id": str(section.id),
        "version_id": str(version.id),
    }

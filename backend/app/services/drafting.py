"""Module Rédaction de projets : accès par l'option, gabarits, rédaction d'une section par l'IA.

Module autonome (ADR 0004) : ce service ne lit ni n'écrit aucune table MEAL. La lecture seule des
données de l'organisation (leçons, résultats, rapports validés) arrive avec l'étape 3.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.llm.client import LLMError
from app.llm.prompts import drafting_section as prompt
from app.models import (
    Draft,
    DraftKind,
    DraftSection,
    DraftSectionVersion,
    Job,
    SectionState,
)
from app.schemas.drafting import SectionProposal
from app.services import audit, billing
from app.services.ai import call_structured

FEATURE = billing.DRAFTING
SECTION_PURPOSE = "drafting_section"
MAX_SECTION_CHARS = 6000

# Gabarits par défaut : clé, titre français, titre anglais, consigne.
Template = list[tuple[str, str, str, str]]
PROPOSAL_SECTIONS: Template = [
    ("contexte", "Contexte et justification", "Context and rationale", ""),
    ("probleme", "Analyse du problème", "Problem analysis", "Causes, effets, personnes touchées."),
    ("theorie_changement", "Théorie du changement", "Theory of change", ""),
    ("objectifs", "Objectifs et résultats attendus", "Objectives and expected results", ""),
    ("activites", "Activités", "Activities", "Activités par résultat, avec leur logique."),
    (
        "cadre_logique",
        "Cadre logique",
        "Logical framework",
        "Tableau : niveau, énoncé, "
        "indicateurs (référence, cible), sources de vérification, hypothèses.",
    ),
    ("suivi", "Plan de suivi et d'évaluation", "Monitoring and evaluation plan", ""),
    ("budget", "Budget", "Budget", "Grandes rubriques et montants, cohérents avec les activités."),
    ("risques", "Risques et mesures d'atténuation", "Risks and mitigation", ""),
    ("durabilite", "Durabilité et stratégie de sortie", "Sustainability and exit strategy", ""),
    ("capacites", "Capacité de l'organisation", "Organisational capacity", ""),
]
CONCEPT_NOTE_SECTIONS: Template = [
    ("contexte", "Contexte et justification", "Context and rationale", ""),
    ("probleme", "Problème visé", "Problem addressed", ""),
    (
        "approche",
        "Approche proposée et théorie du changement",
        "Proposed approach and theory of change",
        "",
    ),
    ("resultats", "Résultats attendus", "Expected results", ""),
    ("budget", "Budget indicatif et durée", "Indicative budget and duration", ""),
    ("capacites", "Capacité de l'organisation", "Organisational capacity", ""),
]
TEMPLATES = {DraftKind.PROPOSAL: PROPOSAL_SECTIONS, DraftKind.CONCEPT_NOTE: CONCEPT_NOTE_SECTIONS}


def blank_sections(draft: Draft) -> list[DraftSection]:
    return [
        DraftSection(
            organization_id=draft.organization_id,
            key=key,
            title=title_en if draft.language == "en" else title_fr,
            guidance=guidance,
            position=index,
        )
        for index, (key, title_fr, title_en, guidance) in enumerate(TEMPLATES[draft.kind])
    ]


# --- Accès ------------------------------------------------------------------------


async def access(session: AsyncSession, org_id: UUID, *, write: bool) -> bool:
    """Vrai si l'option est active. Sans elle, une organisation qui a des brouillons les
    consulte en lecture seule ; toute écriture, et tout accès sans brouillon, reçoit 402."""
    try:
        await billing.require_feature(session, org_id, FEATURE)
        return True
    except HTTPException as exc:
        if exc.status_code != status.HTTP_402_PAYMENT_REQUIRED or write:
            raise
        has_drafts = await session.scalar(select(exists().where(Draft.organization_id == org_id)))
        if not has_drafts:
            raise
        return False


async def get_draft(
    session: AsyncSession, org_id: UUID, draft_id: UUID, *, for_update: bool = False
) -> Draft:
    query = select(Draft).where(Draft.id == draft_id, Draft.organization_id == org_id)
    draft = await session.scalar(query.with_for_update() if for_update else query)
    if draft is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Brouillon introuvable")
    return draft


async def get_section(session: AsyncSession, draft: Draft, key: str) -> DraftSection:
    section = await session.scalar(
        select(DraftSection).where(DraftSection.draft_id == draft.id, DraftSection.key == key)
    )
    if section is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Section introuvable")
    return section


def propose_human(section: DraftSection, content: str) -> None:
    """Texte écrit par un membre qui ne valide pas : il attend la validation d'un responsable."""
    section.proposal = {
        "content": content.strip(),
        "to_verify": [],
        "questions": [],
        "instructions": "",
        "origin": "human",
        "created_at": datetime.now(UTC).isoformat(),
    }
    section.state = SectionState.PROPOSED


def keep(
    session: AsyncSession, section: DraftSection, content: str, origin: str, user_id: UUID | None
) -> None:
    """Retient un texte pour la section (validée) et l'ajoute à son historique."""
    section.content = content.strip()
    section.version += 1
    section.state = SectionState.VALIDATED if section.content else SectionState.TO_WRITE
    section.proposal = None
    session.add(
        DraftSectionVersion(
            organization_id=section.organization_id,
            section_id=section.id,
            version=section.version,
            content=section.content,
            origin=origin,
            created_by=user_id,
        )
    )


# --- Rédaction par l'IA -----------------------------------------------------------


def build_context(draft: Draft, sections: list[DraftSection], current: DraftSection) -> str:
    budget = (
        f"{draft.budget_indicative} {draft.currency}"
        if draft.budget_indicative is not None
        else "non précisé"
    )
    duration = f"{draft.duration_months} mois" if draft.duration_months else "non précisée"
    kind = "note conceptuelle" if draft.kind == DraftKind.CONCEPT_NOTE else "proposition de projet"
    parts = [
        "<fiche>",
        f"Document : {kind}",
        f"Titre : {draft.title}",
        f"Langue du document : {draft.language}",
        f"Bailleur visé : {draft.donor or 'non précisé'}",
        f"Appel à projets : {draft.call_reference or 'non précisé'}",
        f"Zones : {', '.join(draft.zones) or 'non précisées'}",
        f"Groupes cibles : {', '.join(draft.target_groups) or 'non précisés'}",
        f"Budget indicatif : {budget}",
        f"Durée : {duration}",
        "</fiche>",
        f"<idee>\n{draft.idea.strip() or 'non décrite'}\n</idee>",
        "<plan>",
        *(f"- {s.key} : {s.title}" for s in sections),
        "</plan>",
    ]
    for section in sections:
        if section.id != current.id and section.state == SectionState.VALIDATED:
            parts.append(
                f'<section_validee key="{section.key}" titre="{section.title}">\n'
                f"{section.content[:MAX_SECTION_CHARS]}\n</section_validee>"
            )
    if current.content.strip():
        parts.append(
            f"<version_actuelle>\n{current.content[:MAX_SECTION_CHARS]}\n</version_actuelle>"
        )
    return "\n".join(parts)


async def run_section(session: AsyncSession, job: Job) -> dict[str, Any]:
    draft = await session.scalar(
        select(Draft).where(
            Draft.id == UUID(job.params["draft_id"]), Draft.organization_id == job.organization_id
        )
    )
    if draft is None:
        raise LLMError("Le brouillon a été supprimé.")
    sections = list(
        await session.scalars(
            select(DraftSection)
            .where(DraftSection.draft_id == draft.id)
            .order_by(DraftSection.position)
        )
    )
    section = next((s for s in sections if s.key == job.params["section_key"]), None)
    if section is None:
        raise LLMError("La section a été supprimée.")
    instructions = job.params.get("instructions", "")
    result = await call_structured(
        session,
        organization_id=draft.organization_id,
        project_id=None,
        purpose=SECTION_PURPOSE,
        prompt_version=prompt.VERSION,
        model=get_settings().llm_model_drafting,
        system=prompt.SYSTEM,
        content=prompt.build_content(
            build_context(draft, sections, section),
            section.key,
            section.title,
            section.guidance,
            instructions,
        ),
        output_type=SectionProposal,
        effort="medium",
    )
    proposal: SectionProposal = result.output
    section.proposal = {
        **proposal.model_dump(),
        "questions": proposal.questions[:3],
        "instructions": instructions,
        "origin": "ai",
        "created_at": datetime.now(UTC).isoformat(),
    }
    section.state = SectionState.PROPOSED
    audit.record(
        session,
        organization_id=draft.organization_id,
        actor_id=job.created_by,
        action="drafting.section_proposed",
        entity_type="draft",
        entity_id=draft.id,
        data={"section": section.key},
    )
    await session.flush()
    return {"draft_id": str(draft.id), "section_key": section.key}

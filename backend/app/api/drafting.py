"""Rédaction de projets : brouillons, sections, propositions de l'IA et validation humaine.

Module vendu en option (`project_drafting`), indépendant du cycle MEAL. Sans l'option, les
brouillons restent consultables et supprimables ; créer, rédiger et valider demandent l'option.
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.api.deps import SessionDep, plan_feature, require_membership
from app.models import DraftSection, DraftSectionVersion, Job, Membership, Role
from app.schemas.ai import JobOut
from app.schemas.drafting import (
    DraftGenerateIn,
    DraftIn,
    DraftOut,
    DraftProposalIn,
    DraftSectionOut,
    DraftSummary,
    DraftVersionOut,
)
from app.services import audit, billing
from app.services import drafting as svc
from app.services.jobs import enqueue

router = APIRouter(prefix="/orgs/{org_id}/drafting", tags=["rédaction"])

# Qui peut quoi. Les agents de terrain n'ont pas accès au module.
Reader = Annotated[
    Membership,
    Depends(
        require_membership(
            Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER, Role.FINANCE, Role.VIEWER
        )
    ),
]
Writer = Annotated[
    Membership,
    Depends(require_membership(Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER)),
]
Validator = Annotated[Membership, Depends(require_membership(Role.ADMIN, Role.PROJECT_MANAGER))]
# Écrire dans le module demande l'option (402 sinon) ; lire et supprimer, non.
OPTION = [plan_feature(billing.DRAFTING)]


def _log(
    session: SessionDep, member: Membership, action: str, draft_id: UUID, data: dict[str, Any]
) -> None:
    audit.record(
        session,
        organization_id=member.organization_id,
        actor_id=member.user_id,
        action=action,
        entity_type="draft",
        entity_id=draft_id,
        data=data,
    )


async def _section_out(session: SessionDep, section: DraftSection) -> DraftSectionOut:
    """La section telle qu'elle est en base après l'écriture, avec sa proposition en attente."""
    await session.refresh(section)
    return svc.section_out(section, await svc.pending(session, section.id))


@router.get("/drafts", response_model=list[DraftSummary])
async def list_drafts(org_id: UUID, _: Reader, session: SessionDep) -> list[DraftSummary]:
    return await svc.summaries(session, org_id)


@router.post(
    "/drafts",
    response_model=DraftOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=OPTION,
)
async def create_draft(
    org_id: UUID, body: DraftIn, member: Writer, session: SessionDep
) -> DraftOut:
    draft = svc.new_draft(org_id, body, member.user_id)
    session.add(draft)
    await session.flush()
    _log(session, member, "drafting.draft_created", draft.id, {"title": draft.title})
    await session.commit()
    return await svc.draft_out(session, await svc.get_draft(session, org_id, draft.id))


@router.get("/drafts/{draft_id}", response_model=DraftOut)
async def get_draft(org_id: UUID, draft_id: UUID, _: Reader, session: SessionDep) -> DraftOut:
    return await svc.draft_out(session, await svc.get_draft(session, org_id, draft_id))


@router.put("/drafts/{draft_id}", response_model=DraftOut, dependencies=OPTION)
async def update_draft(
    org_id: UUID, draft_id: UUID, body: DraftIn, member: Writer, session: SessionDep
) -> DraftOut:
    # Le titre des sections ne change pas avec la langue : elles gardent leur texte.
    draft = await svc.get_draft(session, org_id, draft_id)
    draft.title, draft.donor = body.title.strip(), body.donor.strip()
    draft.language, draft.brief = body.language, body.brief.strip()
    _log(session, member, "drafting.draft_updated", draft.id, {"title": draft.title})
    await session.commit()
    return await svc.draft_out(session, await svc.get_draft(session, org_id, draft_id))


@router.delete("/drafts/{draft_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_draft(
    org_id: UUID, draft_id: UUID, member: Validator, session: SessionDep
) -> None:
    draft = await svc.get_draft(session, org_id, draft_id)
    _log(session, member, "drafting.draft_deleted", draft.id, {"title": draft.title})
    await session.delete(draft)
    await session.commit()


@router.post(
    "/drafts/{draft_id}/sections/{section_id}/generate",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=OPTION,
)
async def generate_section(
    org_id: UUID,
    draft_id: UUID,
    section_id: UUID,
    body: DraftGenerateIn,
    member: Writer,
    session: SessionDep,
) -> Job:
    draft = await svc.get_draft(session, org_id, draft_id)
    section = await svc.lock_section(session, draft, section_id)
    job = Job(
        organization_id=org_id,
        project_id=None,
        kind="drafting_section",
        params={
            "draft_id": str(draft.id),
            "section_id": str(section.id),
            "instructions": body.instructions,
        },
        created_by=member.user_id,
    )
    session.add(job)
    await session.flush()
    _log(
        session,
        member,
        "ai.drafting_section_started",
        draft.id,
        {"section": section.title, "job": str(job.id)},
    )
    await session.commit()
    await enqueue(job)
    await session.refresh(job)
    return job


@router.put(
    "/drafts/{draft_id}/sections/{section_id}/proposal",
    response_model=DraftSectionOut,
    dependencies=OPTION,
)
async def write_proposal(
    org_id: UUID,
    draft_id: UUID,
    section_id: UUID,
    body: DraftProposalIn,
    member: Writer,
    session: SessionDep,
) -> DraftSectionOut:
    # Un texte écrit ou corrigé à la main devient la proposition à valider.
    draft = await svc.get_draft(session, org_id, draft_id)
    section = await svc.lock_section(session, draft, section_id)
    if not body.content.strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Le texte est vide")
    await svc.propose(session, section, content=body.content, origin="user", user_id=member.user_id)
    svc.touch(draft)
    await session.commit()
    return await _section_out(session, section)


@router.post(
    "/drafts/{draft_id}/sections/{section_id}/accept",
    response_model=DraftSectionOut,
    dependencies=OPTION,
)
async def accept_proposal(
    org_id: UUID, draft_id: UUID, section_id: UUID, member: Validator, session: SessionDep
) -> DraftSectionOut:
    draft = await svc.get_draft(session, org_id, draft_id)
    section = await svc.lock_section(session, draft, section_id)
    proposal = await svc.pending(session, section.id)
    if proposal is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Aucune proposition à valider")
    svc.accept(section, proposal)
    svc.touch(draft)
    _log(
        session,
        member,
        "drafting.section_validated",
        draft.id,
        {"section": section.title, "version": proposal.number, "origin": proposal.origin},
    )
    await session.commit()
    return await _section_out(session, section)


@router.post(
    "/drafts/{draft_id}/sections/{section_id}/reject",
    response_model=DraftSectionOut,
    dependencies=OPTION,
)
async def reject_proposal(
    org_id: UUID, draft_id: UUID, section_id: UUID, member: Writer, session: SessionDep
) -> DraftSectionOut:
    draft = await svc.get_draft(session, org_id, draft_id)
    section = await svc.lock_section(session, draft, section_id)
    proposal = await svc.pending(session, section.id)
    if proposal is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Aucune proposition à écarter")
    svc.reject(section, proposal)
    svc.touch(draft)
    _log(
        session,
        member,
        "drafting.section_rejected",
        draft.id,
        {"section": section.title, "version": proposal.number, "origin": proposal.origin},
    )
    await session.commit()
    return await _section_out(session, section)


@router.get(
    "/drafts/{draft_id}/sections/{section_id}/versions", response_model=list[DraftVersionOut]
)
async def list_versions(
    org_id: UUID, draft_id: UUID, section_id: UUID, _: Reader, session: SessionDep
) -> list[DraftVersionOut]:
    draft = await svc.get_draft(session, org_id, draft_id)
    if all(section.id != section_id for section in draft.sections):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Section introuvable")
    rows = await session.scalars(
        select(DraftSectionVersion)
        .where(DraftSectionVersion.section_id == section_id)
        .order_by(DraftSectionVersion.number.desc())
    )
    return [svc.version_out(version) for version in rows]

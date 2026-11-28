"""Module Rédaction de projets : brouillons par sections, rédaction d'une section par l'IA.

Droits (ticket #21) : administrateur et chef de projet rédigent, valident et gèrent ; chargé MEAL
rédige (ses textes attendent une validation) ; finance et lecteur consultent ; agent de terrain
n'a pas accès. Toutes les routes exigent l'option « Rédaction de projets » (402 sinon) ; après
son retrait, les brouillons restent consultables en lecture seule.
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import SessionDep, require_membership
from app.models import (
    Draft,
    DraftSectionVersion,
    DraftStatus,
    Job,
    Membership,
    Role,
    SectionState,
)
from app.schemas.ai import JobOut
from app.schemas.drafting import (
    AcceptSectionIn,
    DraftIn,
    DraftOut,
    DraftSummary,
    DraftUpdate,
    SectionContentIn,
    SectionVersionOut,
    WriteSectionIn,
)
from app.services import audit, billing
from app.services import drafting as svc
from app.services.jobs import enqueue

router = APIRouter(prefix="/orgs/{org_id}/drafting", tags=["rédaction de projets"])

VALIDATORS = (Role.ADMIN, Role.PROJECT_MANAGER)
Reader = Annotated[
    Membership,
    Depends(require_membership(*VALIDATORS, Role.MEAL_OFFICER, Role.FINANCE, Role.VIEWER)),
]
Writer = Annotated[Membership, Depends(require_membership(*VALIDATORS, Role.MEAL_OFFICER))]
Validator = Annotated[Membership, Depends(require_membership(*VALIDATORS))]


def _log(
    session: SessionDep, member: Membership, action: str, draft: Draft, data: dict[str, Any]
) -> None:
    audit.record(
        session,
        organization_id=member.organization_id,
        actor_id=member.user_id,
        action=action,
        entity_type="draft",
        entity_id=draft.id,
        data={"title": draft.title, **data},
    )


def _conflict(message: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, message)


async def _writable(session: SessionDep, org_id: UUID, draft_id: UUID) -> Draft:
    await svc.access(session, org_id, write=True)
    draft = await svc.get_draft(session, org_id, draft_id, for_update=True)
    if draft.status == DraftStatus.ARCHIVED:
        raise _conflict("Ce brouillon est archivé : rouvrez-le pour le modifier")
    return draft


async def _out(session: SessionDep, org_id: UUID, draft_id: UUID, editable: bool) -> DraftOut:
    draft = await session.scalar(
        select(Draft)
        .where(Draft.id == draft_id, Draft.organization_id == org_id)
        .options(selectinload(Draft.sections))
        .execution_options(populate_existing=True)
    )
    if draft is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Brouillon introuvable")
    out = DraftOut.model_validate(draft, from_attributes=True)
    out.editable = editable
    return out


@router.get("/drafts", response_model=list[DraftSummary])
async def list_drafts(org_id: UUID, _: Reader, session: SessionDep) -> list[Draft]:
    await svc.access(session, org_id, write=False)
    rows = await session.scalars(
        select(Draft).where(Draft.organization_id == org_id).order_by(Draft.updated_at.desc())
    )
    return list(rows)


@router.post("/drafts", response_model=DraftOut, status_code=status.HTTP_201_CREATED)
async def create_draft(
    org_id: UUID, body: DraftIn, member: Writer, session: SessionDep
) -> DraftOut:
    """Crée un brouillon avec les sections vides du gabarit (note conceptuelle ou proposition)."""
    await svc.access(session, org_id, write=True)
    draft = Draft(organization_id=org_id, created_by=member.user_id, **body.model_dump())
    session.add(draft)
    await session.flush()
    for section in svc.blank_sections(draft):
        section.draft_id = draft.id
        session.add(section)
    _log(session, member, "drafting.draft_created", draft, {"kind": draft.kind.value})
    await session.commit()
    return await _out(session, org_id, draft.id, True)


@router.get("/drafts/{draft_id}", response_model=DraftOut)
async def get_draft(org_id: UUID, draft_id: UUID, _: Reader, session: SessionDep) -> DraftOut:
    editable = await svc.access(session, org_id, write=False)
    return await _out(session, org_id, draft_id, editable)


@router.patch("/drafts/{draft_id}", response_model=DraftOut)
async def update_draft(
    org_id: UUID, draft_id: UUID, body: DraftUpdate, member: Writer, session: SessionDep
) -> DraftOut:
    """Modifie la fiche ; archiver ou rouvrir un brouillon est réservé aux responsables."""
    await svc.access(session, org_id, write=True)
    draft = await svc.get_draft(session, org_id, draft_id, for_update=True)
    changes = body.model_dump(exclude_unset=True)
    new_status = changes.pop("status", None)
    if new_status is not None and new_status != draft.status:
        if member.role not in VALIDATORS:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Droits insuffisants")
        draft.status = new_status
        _log(session, member, f"drafting.draft_{new_status.value}", draft, {})
    if changes:
        if draft.status == DraftStatus.ARCHIVED:
            raise _conflict("Ce brouillon est archivé : rouvrez-le pour le modifier")
        for field, value in changes.items():
            if value is not None or field in ("budget_indicative", "duration_months"):
                setattr(draft, field, value)
        _log(session, member, "drafting.draft_updated", draft, {"fields": sorted(changes)})
    await session.commit()
    return await _out(session, org_id, draft.id, True)


@router.delete("/drafts/{draft_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_draft(
    org_id: UUID, draft_id: UUID, member: Validator, session: SessionDep
) -> None:
    await svc.access(session, org_id, write=True)
    draft = await svc.get_draft(session, org_id, draft_id)
    _log(session, member, "drafting.draft_deleted", draft, {})
    await session.delete(draft)
    await session.commit()


@router.post(
    "/drafts/{draft_id}/sections/{key}/write",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def write_section(
    org_id: UUID,
    draft_id: UUID,
    key: str,
    body: WriteSectionIn,
    member: Writer,
    session: SessionDep,
) -> Job:
    """Demande à l'IA une proposition pour la section (1 crédit de l'option)."""
    draft = await _writable(session, org_id, draft_id)
    section = await svc.get_section(session, draft, key)
    reason = await billing.ai_block_reason(session, org_id, svc.SECTION_PURPOSE)
    if reason:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, reason)
    job = Job(
        organization_id=org_id,
        project_id=None,
        kind=svc.SECTION_PURPOSE,
        params={
            "draft_id": str(draft.id),
            "section_key": section.key,
            "instructions": body.instructions.strip(),
        },
        created_by=member.user_id,
    )
    session.add(job)
    await session.flush()
    _log(session, member, "drafting.section_requested", draft, {"section": section.key})
    await session.commit()
    await enqueue(job)
    await session.refresh(job)
    return job


@router.post("/drafts/{draft_id}/sections/{key}/accept", response_model=DraftOut)
async def accept_section(
    org_id: UUID,
    draft_id: UUID,
    key: str,
    body: AcceptSectionIn,
    member: Validator,
    session: SessionDep,
) -> DraftOut:
    """Valide la proposition en attente, telle quelle ou retouchée."""
    draft = await _writable(session, org_id, draft_id)
    section = await svc.get_section(session, draft, key)
    proposal = section.proposal
    if not proposal:
        raise _conflict("Aucune proposition en attente pour cette section")
    content = proposal["content"] if body.content is None else body.content
    if proposal.get("origin") == "human":
        origin = "human"
    else:
        origin = "ai" if content.strip() == proposal["content"].strip() else "ai_edited"
    svc.keep(session, section, content, origin, member.user_id)
    _log(session, member, "drafting.section_validated", draft, {"section": key, "origin": origin})
    await session.commit()
    return await _out(session, org_id, draft.id, True)


@router.post("/drafts/{draft_id}/sections/{key}/reject", response_model=DraftOut)
async def reject_section(
    org_id: UUID, draft_id: UUID, key: str, member: Validator, session: SessionDep
) -> DraftOut:
    """Écarte la proposition : la section garde son texte validé, s'il y en a un."""
    draft = await _writable(session, org_id, draft_id)
    section = await svc.get_section(session, draft, key)
    if not section.proposal:
        raise _conflict("Aucune proposition en attente pour cette section")
    section.proposal = None
    section.state = SectionState.VALIDATED if section.content else SectionState.TO_WRITE
    _log(session, member, "drafting.section_rejected", draft, {"section": key})
    await session.commit()
    return await _out(session, org_id, draft.id, True)


@router.put("/drafts/{draft_id}/sections/{key}", response_model=DraftOut)
async def save_section(
    org_id: UUID,
    draft_id: UUID,
    key: str,
    body: SectionContentIn,
    member: Writer,
    session: SessionDep,
) -> DraftOut:
    """Texte écrit à la main : validé d'emblée par un responsable, proposé sinon."""
    draft = await _writable(session, org_id, draft_id)
    section = await svc.get_section(session, draft, key)
    if member.role in VALIDATORS:
        svc.keep(session, section, body.content, "human", member.user_id)
        action = "drafting.section_validated"
    else:
        if not body.content.strip():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Le texte est vide")
        svc.propose_human(section, body.content)
        action = "drafting.section_proposed"
    _log(session, member, action, draft, {"section": key, "origin": "human"})
    await session.commit()
    return await _out(session, org_id, draft.id, True)


@router.get("/drafts/{draft_id}/sections/{key}/versions", response_model=list[SectionVersionOut])
async def list_versions(
    org_id: UUID, draft_id: UUID, key: str, _: Reader, session: SessionDep
) -> list[DraftSectionVersion]:
    await svc.access(session, org_id, write=False)
    draft = await svc.get_draft(session, org_id, draft_id)
    section = await svc.get_section(session, draft, key)
    rows = await session.scalars(
        select(DraftSectionVersion)
        .where(DraftSectionVersion.section_id == section.id)
        .order_by(DraftSectionVersion.version.desc())
    )
    return list(rows)

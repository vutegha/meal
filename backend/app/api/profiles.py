"""Profil de l'organisation et profil professionnel de chaque membre.

Tous les membres voient le profil de l'organisation et celui de leurs collègues (fonction, lieu
d'affectation, compétences, projets et activités confiées) ; l'adresse e-mail d'un membre reste
réservée à la personne et aux administrateurs. L'administrateur modifie le profil de
l'organisation ; chacun complète le sien, l'administrateur peut compléter celui de tous.
"""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, or_, select

from app.api.deps import AnyMember, CurrentUser, OrgAdmin, SessionDep, require_admin_mfa
from app.models import (
    LogframeNode,
    Membership,
    NodeLevel,
    Organization,
    Project,
    ProjectMember,
    ProjectStatus,
    Role,
    TaskStatus,
    User,
)
from app.schemas.profile import (
    OrgProfileOut,
    OrgProfileUpdate,
    PersonActivity,
    PersonProfileOut,
    PersonProfileUpdate,
    PersonProject,
)
from app.services import audit

router = APIRouter(prefix="/orgs/{org_id}", tags=["organizations"])

ACTIVITY_LEVELS = (NodeLevel.ACTIVITY, NodeLevel.SUB_ACTIVITY)


async def _org_profile(session: SessionDep, org: Organization) -> OrgProfileOut:
    members = await session.scalar(
        select(func.count()).select_from(Membership).where(Membership.organization_id == org.id)
    )
    projects = list(await session.scalars(select(Project).where(Project.organization_id == org.id)))
    zones = sorted({z for p in projects for z in (p.zones or []) if z})
    out = OrgProfileOut.model_validate(org)
    out.members = members or 0
    out.projects_total = len(projects)
    out.projects_active = sum(
        p.status == ProjectStatus.ACTIVE and p.archived_at is None for p in projects
    )
    out.zones = zones
    out.logo_version = (
        str(int(org.logo_updated_at.timestamp())) if org.logo_updated_at is not None else None
    )
    return out


@router.get("/profile", response_model=OrgProfileOut)
async def org_profile(org_id: UUID, _: AnyMember, session: SessionDep) -> OrgProfileOut:
    return await _org_profile(session, await session.get_one(Organization, org_id))


@router.patch("/profile", response_model=OrgProfileOut)
async def update_org_profile(
    org_id: UUID, body: OrgProfileUpdate, admin: OrgAdmin, session: SessionDep
) -> OrgProfileOut:
    org = await session.get_one(Organization, org_id)
    changes: dict[str, Any] = {
        k: v.strip() for k, v in body.model_dump(exclude_unset=True, exclude_none=True).items()
    }
    for field, value in changes.items():
        setattr(org, field, value)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="organization.profile_updated",
        entity_type="organization",
        entity_id=org_id,
        data={"fields": sorted(changes)},
    )
    await session.commit()
    await session.refresh(org)
    return await _org_profile(session, org)


async def _person(session: SessionDep, org_id: UUID, user_id: UUID) -> tuple[Membership, User]:
    row = (
        await session.execute(
            select(Membership, User)
            .join(User, User.id == Membership.user_id)
            .where(Membership.organization_id == org_id, Membership.user_id == user_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Membre introuvable")
    return row[0], row[1]


async def _person_profile(
    session: SessionDep, viewer: Membership, membership: Membership, user: User
) -> PersonProfileOut:
    org_id = membership.organization_id
    own = viewer.user_id == user.id
    admin = viewer.role == Role.ADMIN
    in_team = select(ProjectMember.project_id).where(ProjectMember.user_id == user.id)
    responsible = select(LogframeNode.project_id).where(LogframeNode.responsible_id == user.id)
    projects = await session.scalars(
        select(Project)
        .where(
            Project.organization_id == org_id,
            or_(Project.id.in_(in_team), Project.id.in_(responsible)),
        )
        .order_by(Project.code)
    )
    codes: dict[UUID, str] = {}
    project_list = []
    for p in projects:
        codes[p.id] = p.code
        project_list.append(
            PersonProject(id=p.id, code=p.code, title=p.title, status=p.status.value)
        )
    nodes = list(
        await session.scalars(
            select(LogframeNode)
            .where(
                LogframeNode.organization_id == org_id,
                LogframeNode.responsible_id == user.id,
                LogframeNode.level.in_(ACTIVITY_LEVELS),
            )
            .order_by(LogframeNode.planned_start.nulls_last(), LogframeNode.code)
        )
    )
    open_nodes = [n for n in nodes if n.status != TaskStatus.DONE]
    # Charge de travail (activités ouvertes, nombre terminé) : seulement pour qui voit le suivi
    # des engagements de la personne, c'est-à-dire elle-même, l'administrateur et le chef de
    # projet ; les collègues voient la fiche sans ce suivi.
    if not (own or admin or viewer.role == Role.PROJECT_MANAGER):
        nodes, open_nodes = [], []
    return PersonProfileOut(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email if own or admin else None,
        role=membership.role,
        job_title=membership.job_title,
        duty_station=membership.duty_station,
        skills=list(membership.skills or []),
        member_since=membership.created_at,
        can_edit=own or admin,
        can_edit_position=admin,
        projects=project_list,
        activities=[
            PersonActivity(
                id=n.id,
                project_id=n.project_id,
                project_code=codes.get(n.project_id, ""),
                code=n.code,
                title=n.title,
                planned_start=n.planned_start,
                planned_end=n.planned_end,
                status=n.status.value,
            )
            for n in open_nodes
        ],
        activities_done=len(nodes) - len(open_nodes),
    )


@router.get("/people/{user_id}", response_model=PersonProfileOut)
async def person_profile(
    org_id: UUID, user_id: UUID, viewer: AnyMember, session: SessionDep
) -> PersonProfileOut:
    membership, user = await _person(session, org_id, user_id)
    return await _person_profile(session, viewer, membership, user)


@router.patch("/people/{user_id}", response_model=PersonProfileOut)
async def update_person_profile(
    org_id: UUID,
    user_id: UUID,
    body: PersonProfileUpdate,
    viewer: AnyMember,
    actor: CurrentUser,
    session: SessionDep,
) -> PersonProfileOut:
    if viewer.user_id != user_id and viewer.role != Role.ADMIN:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Seuls la personne et l'administrateur modifient ce profil",
        )
    if viewer.user_id != user_id:
        # Modifier la fiche d'autrui est un geste d'administration, comme les autres.
        await require_admin_mfa(session, actor, org_id)
    membership, user = await _person(session, org_id, user_id)
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    # La fonction et le lieu d'affectation engagent l'organisation (et guident le rôle proposé) :
    # la personne ne complète elle-même que ses compétences.
    if viewer.role != Role.ADMIN and changes.keys() & {"job_title", "duty_station"}:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Seul l'administrateur modifie la fonction et le lieu d'affectation",
        )
    if "skills" in changes:
        # Sans doublon, dans l'ordre saisi.
        changes["skills"] = list(dict.fromkeys(s for s in changes["skills"] if s))
    for field in ("job_title", "duty_station"):
        if field in changes:
            changes[field] = changes[field].strip()
    for field, value in changes.items():
        setattr(membership, field, value)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=viewer.user_id,
        action="member.profile_updated",
        entity_type="membership",
        entity_id=membership.id,
        data={"fields": sorted(changes)},
    )
    await session.commit()
    await session.refresh(membership)
    return await _person_profile(session, viewer, membership, user)

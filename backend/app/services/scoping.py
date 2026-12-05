"""Accès limité aux projets de l'équipe (réglage `organizations.project_scoping`).

Quand l'espace l'active, l'agent de terrain, le lecteur et la finance ne voient que les projets
dont l'équipe les compte (un projet sans équipe définie reste ouvert à tous, comme pour les
rappels), et le chef de projet ne modifie que ces projets-là. L'administrateur et le chargé MEAL
gardent tout l'espace. Désactivé par défaut.
"""

from uuid import UUID

from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Membership, Organization, Project, ProjectMember, Role

# Ne voient que les projets de leur équipe.
READ_LIMITED = frozenset({Role.FIELD_AGENT, Role.VIEWER, Role.FINANCE})
# Ne modifient que les projets de leur équipe.
WRITE_LIMITED = frozenset({*READ_LIMITED, Role.PROJECT_MANAGER})


def _in_team(user_id: UUID):  # type: ignore[no-untyped-def]
    """Condition SQL : la personne est dans l'équipe du projet, ou le projet n'en a pas."""
    team = select(ProjectMember.id).where(ProjectMember.project_id == Project.id)
    return or_(
        ~exists(team),
        exists(team.where(ProjectMember.user_id == user_id)),
    )


async def enabled(session: AsyncSession, org_id: UUID) -> bool:
    return bool(
        await session.scalar(select(Organization.project_scoping).where(Organization.id == org_id))
    )


async def visible_projects(session: AsyncSession, member: Membership) -> set[UUID] | None:
    """Projets que la personne voit, ou None si elle voit tout l'espace."""
    if member.role not in READ_LIMITED or not await enabled(session, member.organization_id):
        return None
    return set(
        await session.scalars(
            select(Project.id).where(
                Project.organization_id == member.organization_id, _in_team(member.user_id)
            )
        )
    )


async def allowed(
    session: AsyncSession, org_id: UUID, user_id: UUID, project_id: UUID, write: bool
) -> bool:
    """La personne peut-elle lire (ou modifier) ce projet ? Vrai quand rien ne la limite."""
    role = await session.scalar(
        select(Membership.role).where(
            Membership.organization_id == org_id, Membership.user_id == user_id
        )
    )
    limited = WRITE_LIMITED if write else READ_LIMITED
    if role is None or role not in limited or not await enabled(session, org_id):
        return True
    return bool(
        await session.scalar(
            select(Project.id).where(
                Project.id == project_id,
                Project.organization_id == org_id,
                _in_team(user_id),
            )
        )
    )

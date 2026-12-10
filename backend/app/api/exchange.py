"""Exports pour la coordination et les bailleurs : 5W (clusters, OCHA) et IATI 2.03."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import select

from app import i18n
from app.api.dashboard import DashboardReader
from app.api.deps import SessionDep
from app.models import Organization, Project
from app.services import audit, exchange, scoping

router = APIRouter(prefix="/orgs/{org_id}/exports", tags=["exports 5W et IATI"])

NO_PROJECT = "Aucun projet à exporter"
# Identifiant IATI de l'organisation : préfixe d'enregistrement et numéro (ex. CD-RCCM-20-B-00343).
ORG_REF = r"^[A-Za-z0-9][A-Za-z0-9._\-]{2,59}$"


async def _projects(
    session: SessionDep, member: DashboardReader, org_id: UUID, project_id: UUID | None
) -> tuple[Organization, list[Project]]:
    organization = await session.get(Organization, org_id)
    query = select(Project).where(Project.organization_id == org_id, Project.archived_at.is_(None))
    if project_id:
        query = query.where(Project.id == project_id)
    projects = list(await session.scalars(query))
    visible = await scoping.visible_projects(session, member)
    if visible is not None:
        projects = [p for p in projects if p.id in visible]
    if organization is None or not projects:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NO_PROJECT)
    return organization, projects


@router.get("/5w.xlsx")
async def five_w(
    org_id: UUID,
    member: DashboardReader,
    session: SessionDep,
    year: Annotated[int | None, Query(ge=2000, le=2100)] = None,
    project_id: UUID | None = None,
) -> Response:
    """Tableau 5W : une ligne par projet, activité, lieu et mois (effectifs agrégés)."""
    organization, projects = await _projects(session, member, org_id, project_id)
    content = await exchange.five_w(session, organization, projects, i18n.current(), year)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=member.user_id,
        action="export.5w",
        entity_type="organization",
        entity_id=org_id,
        data={"projects": len(projects), "year": year},
    )
    await session.commit()
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="5W.xlsx"'},
    )


@router.get("/iati.xml")
async def iati_xml(
    org_id: UUID,
    member: DashboardReader,
    session: SessionDep,
    org_ref: Annotated[str, Query(pattern=ORG_REF)],
    project_id: UUID | None = None,
) -> Response:
    """Activités au format IATI 2.03 (projets, budget, dépenses mensuelles, résultats)."""
    organization, projects = await _projects(session, member, org_id, project_id)
    content = await exchange.iati(session, organization, projects, org_ref)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=member.user_id,
        action="export.iati",
        entity_type="organization",
        entity_id=org_id,
        data={"projects": len(projects), "org_ref": org_ref},
    )
    await session.commit()
    return Response(
        content,
        media_type="application/xml",
        headers={"Content-Disposition": 'attachment; filename="iati-activites.xml"'},
    )

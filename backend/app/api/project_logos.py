"""Logos du bailleur et des partenaires techniques et financiers d'un projet.

Repris en tête du timesheet PDF du projet, à côté du logo de l'organisation. Lecture : tout
membre qui voit le projet ; ajout et retrait : les planificateurs (administrateur, chef de
projet, chargé MEAL). Images PNG ou JPEG réencodées en PNG, sans métadonnées.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import undefer

from app.api.deps import AnyMember, SessionDep, require_membership
from app.models import Membership, ProjectLogo, Role
from app.services import audit, invoicing
from app.services import projects as svc

router = APIRouter(prefix="/orgs/{org_id}/projects/{project_id}/logos", tags=["projets"])

Planner = Annotated[
    Membership,
    Depends(require_membership(Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER)),
]
MAX_LOGOS = 8
KINDS = ("donor", "partner")


class ProjectLogoOut(BaseModel):
    id: UUID
    name: str
    kind: str
    position: int


async def project_logos(session: SessionDep, project_id: UUID) -> list[ProjectLogo]:
    """Logos du projet avec leur image, bailleurs d'abord."""
    return list(
        await session.scalars(
            select(ProjectLogo)
            .where(ProjectLogo.project_id == project_id)
            .options(undefer(ProjectLogo.image))
            .order_by(ProjectLogo.kind, ProjectLogo.position, ProjectLogo.created_at)
        )
    )


@router.get("", response_model=list[ProjectLogoOut])
async def list_logos(
    org_id: UUID, project_id: UUID, _: AnyMember, session: SessionDep
) -> list[ProjectLogo]:
    await svc.get_project(session, org_id, project_id)
    return list(
        await session.scalars(
            select(ProjectLogo)
            .where(ProjectLogo.project_id == project_id)
            .order_by(ProjectLogo.kind, ProjectLogo.position, ProjectLogo.created_at)
        )
    )


@router.post("", response_model=ProjectLogoOut, status_code=status.HTTP_201_CREATED)
async def add_logo(
    org_id: UUID,
    project_id: UUID,
    file: UploadFile,
    member: Planner,
    session: SessionDep,
    name: Annotated[str, Form(min_length=1, max_length=200)],
    kind: Annotated[str, Form()] = "partner",
) -> ProjectLogo:
    project = await svc.get_project(session, org_id, project_id)
    if kind not in KINDS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Type de logo inconnu (bailleur ou partenaire)"
        )
    count = await session.scalar(
        select(func.count(ProjectLogo.id)).where(ProjectLogo.project_id == project.id)
    )
    if (count or 0) >= MAX_LOGOS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Un projet compte au plus {MAX_LOGOS} logos",
        )
    image = invoicing.process_logo(await file.read(invoicing.LOGO_MAX_BYTES + 1))
    logo = ProjectLogo(
        organization_id=org_id,
        project_id=project.id,
        name=name.strip(),
        kind=kind,
        position=count or 0,
        image=image,
    )
    session.add(logo)
    await session.flush()
    audit.record(
        session,
        organization_id=org_id,
        actor_id=member.user_id,
        action="project.logo_added",
        entity_type="project",
        entity_id=project.id,
        data={"name": logo.name, "kind": kind},
    )
    await session.commit()
    return logo


async def _logo(session: SessionDep, project_id: UUID, logo_id: UUID) -> ProjectLogo:
    logo = await session.scalar(
        select(ProjectLogo)
        .where(ProjectLogo.id == logo_id, ProjectLogo.project_id == project_id)
        .options(undefer(ProjectLogo.image))
    )
    if logo is None:
        raise svc.not_found("Logo")
    return logo


@router.get("/{logo_id}")
async def get_logo(
    org_id: UUID, project_id: UUID, logo_id: UUID, _: AnyMember, session: SessionDep
) -> Response:
    await svc.get_project(session, org_id, project_id)
    logo = await _logo(session, project_id, logo_id)
    return Response(
        logo.image, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"}
    )


@router.delete("/{logo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_logo(
    org_id: UUID, project_id: UUID, logo_id: UUID, member: Planner, session: SessionDep
) -> None:
    await svc.get_project(session, org_id, project_id)
    logo = await _logo(session, project_id, logo_id)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=member.user_id,
        action="project.logo_removed",
        entity_type="project",
        entity_id=project_id,
        data={"name": logo.name},
    )
    await session.delete(logo)
    await session.commit()

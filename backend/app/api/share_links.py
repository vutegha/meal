"""Liens de consultation d'un projet pour un bailleur ou un partenaire, sans compte.

Le chef de projet ou l'administrateur crée un lien (destinataire, durée, budget montré ou non) ;
le jeton n'est montré qu'une fois et seule son empreinte est gardée. Le lien ouvre en lecture
seule l'ITT, les rapports périodiques approuvés (PDF) et, si coché, le budget : jamais de
données personnelles (plaintes, réponses aux formulaires, listes de présence, équipe). Chaque
consultation est inscrite au journal de l'organisation ; le lien expire et se révoque.
"""

import asyncio
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import select

from app.api.deps import SessionDep, plan_feature
from app.api.periodic import MEDIA_TYPES, _render, _slug
from app.api.projects import ProjectAdmin, _log
from app.core.crypto import token_hash
from app.core.db import bind_org, system_session
from app.models import (
    Organization,
    PeriodicReport,
    Project,
    ProjectShareLink,
    ReportStatus,
)
from app.schemas.project import IttStep
from app.schemas.share import (
    SharedProject,
    SharedReport,
    SharedView,
    ShareLinkCreate,
    ShareLinkCreated,
    ShareLinkOut,
)
from app.services import audit, itt, itt_document, ratelimit
from app.services import projects as svc

router = APIRouter(
    prefix="/orgs/{org_id}/projects/{project_id}/share-links",
    tags=["liens de consultation"],
    dependencies=[plan_feature("periodic_reports")],
)
public_router = APIRouter(prefix="/public/share", tags=["liens de consultation"])

INVALID = "Ce lien de consultation n'existe pas, a expiré ou a été retiré"
# Essais de jetons inconnus par adresse IP et par quart d'heure.
MAX_MISSES = 30
# Une consultation n'est inscrite au journal qu'une fois par heure et par lien.
LOG_EVERY = timedelta(hours=1)


@router.get("", response_model=list[ShareLinkOut])
async def list_links(
    org_id: UUID, project_id: UUID, _: ProjectAdmin, session: SessionDep
) -> list[ProjectShareLink]:
    project = await svc.get_project(session, org_id, project_id)
    rows = await session.scalars(
        select(ProjectShareLink)
        .where(ProjectShareLink.project_id == project.id)
        .order_by(ProjectShareLink.created_at.desc())
    )
    return list(rows)


@router.post("", response_model=ShareLinkCreated, status_code=status.HTTP_201_CREATED)
async def create_link(
    org_id: UUID,
    project_id: UUID,
    body: ShareLinkCreate,
    member: ProjectAdmin,
    session: SessionDep,
) -> ShareLinkCreated:
    project = await svc.get_project(session, org_id, project_id)
    token = secrets.token_urlsafe(32)
    link = ProjectShareLink(
        organization_id=org_id,
        project_id=project.id,
        token_hash=token_hash(token),
        label=body.label.strip(),
        show_budget=body.show_budget,
        show_reports=body.show_reports,
        expires_at=datetime.now(UTC) + timedelta(days=body.days),
        created_by=member.user_id,
        view_count=0,
    )
    session.add(link)
    await session.flush()
    _log(
        session,
        member,
        "share_link.created",
        "project",
        project.id,
        {"link_id": str(link.id), "label": link.label, "days": body.days},
    )
    await session.commit()
    await session.refresh(link)
    return ShareLinkCreated(**ShareLinkOut.model_validate(link).model_dump(), token=token)


@router.delete("/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_link(
    org_id: UUID, project_id: UUID, link_id: UUID, member: ProjectAdmin, session: SessionDep
) -> None:
    project = await svc.get_project(session, org_id, project_id)
    link = await session.scalar(
        select(ProjectShareLink).where(
            ProjectShareLink.id == link_id, ProjectShareLink.project_id == project.id
        )
    )
    if link is None:
        raise svc.not_found("Lien")
    if link.revoked_at is None:
        link.revoked_at = datetime.now(UTC)
        _log(
            session,
            member,
            "share_link.revoked",
            "project",
            project.id,
            {"link_id": str(link.id), "label": link.label},
        )
    await session.commit()


# --- Consultation sans compte --------------------------------------------------------------


async def _open(
    request: Request, session: SessionDep, token: str
) -> tuple[ProjectShareLink, Project]:
    """Retrouve le lien valide (hors RLS : l'organisation n'est pas encore connue), puis limite
    la session de la requête à son organisation pour toutes les lectures qui suivent."""
    ip = request.client.host if request.client else "inconnue"
    key = f"share:{ip}"
    if await ratelimit.failures(key) >= MAX_MISSES:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Trop de tentatives, réessayer plus tard"
        )
    now = datetime.now(UTC)
    async with system_session() as system:
        link = await system.scalar(
            select(ProjectShareLink).where(ProjectShareLink.token_hash == token_hash(token))
        )
        if link is None or link.revoked_at is not None or link.expires_at <= now:
            await ratelimit.add_failure(key, 15 * 60)
            raise HTTPException(status.HTTP_404_NOT_FOUND, INVALID)
        suspended = await system.scalar(
            select(Organization.suspended_at).where(Organization.id == link.organization_id)
        )
        if suspended is not None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, INVALID)
        system.expunge(link)
    await bind_org(session, link.organization_id)
    project = await svc.get_project(session, link.organization_id, link.project_id)
    if project.archived_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, INVALID)
    return link, project


async def _viewed(session: SessionDep, link: ProjectShareLink, what: str) -> None:
    now = datetime.now(UTC)
    row = await session.get(ProjectShareLink, link.id)
    if row is None:
        return
    row.view_count = (row.view_count or 0) + 1
    if row.last_viewed_at is None or now - row.last_viewed_at >= LOG_EVERY or what != "view":
        audit.record(
            session,
            organization_id=row.organization_id,
            actor_id=None,
            action=f"share_link.{what}",
            entity_type="project",
            entity_id=row.project_id,
            data={"link_id": str(row.id), "label": row.label},
        )
    row.last_viewed_at = now
    await session.commit()


async def _approved_reports(session: SessionDep, project: Project) -> list[PeriodicReport]:
    rows = await session.scalars(
        select(PeriodicReport)
        .where(
            PeriodicReport.project_id == project.id,
            PeriodicReport.status == ReportStatus.APPROVED,
        )
        .order_by(PeriodicReport.period_start.desc())
    )
    return list(rows)


@public_router.get("/{token}", response_model=SharedView)
async def shared_view(
    token: str, request: Request, session: SessionDep, step: IttStep = "quarter"
) -> SharedView:
    link, project = await _open(request, session, token)
    organization = await session.get(Organization, project.organization_id)
    reports = None
    if link.show_reports:
        reports = [
            SharedReport(
                id=r.id,
                kind=r.kind,
                title=r.title,
                period_start=r.period_start,
                period_end=r.period_end,
                approved_at=r.approved_at,
                sent_at=r.sent_at,
            )
            for r in await _approved_reports(session, project)
        ]
    view = SharedView(
        label=link.label,
        expires_at=link.expires_at,
        project=SharedProject(
            organization=organization.name if organization else "",
            code=project.code,
            title=project.title,
            description=project.description,
            donor=project.donor,
            start_date=project.start_date,
            end_date=project.end_date,
            zones=list(project.zones or []),
            currency=project.currency,
            language=project.language,
        ),
        itt=await itt.build(session, project, step),
        reports=reports,
        budget=await svc.budget_summary(session, project) if link.show_budget else None,
    )
    await _viewed(session, link, "view")
    return view


@public_router.get("/{token}/itt.{kind}", response_class=Response)
async def shared_itt(
    token: str,
    kind: itt_document.IttFormat,
    request: Request,
    session: SessionDep,
    step: IttStep = "quarter",
) -> Response:
    link, project = await _open(request, session, token)
    organization = await session.get_one(Organization, project.organization_id)
    table = await itt.build(session, project, step)
    content = await asyncio.to_thread(itt_document.export, project, table, organization.name, kind)
    name = itt_document.filename(project, step, kind)
    await _viewed(session, link, "itt_downloaded")
    return Response(
        content,
        media_type=itt_document.MEDIA_TYPES[kind],
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@public_router.get("/{token}/reports/{report_id}.pdf", response_class=Response)
async def shared_report(
    token: str, report_id: UUID, request: Request, session: SessionDep
) -> Response:
    link, project = await _open(request, session, token)
    report = next((r for r in await _approved_reports(session, project) if r.id == report_id), None)
    if not link.show_reports or report is None:
        raise svc.not_found("Rapport")
    content = await _render(session, project, report, "pdf")
    await _viewed(session, link, "report_downloaded")
    return Response(
        content,
        media_type=MEDIA_TYPES["pdf"],
        headers={"Content-Disposition": f'attachment; filename="{_slug(report.title)}.pdf"'},
    )

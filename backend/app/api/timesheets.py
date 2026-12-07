"""Timesheet mensuel des agents : ce que chacun a terminé dans le mois et le temps passé sur
chaque tâche avant sa clôture. Consultable à l'écran, exportable en Excel et en PDF, pour tout
l'espace ou pour un projet.

Chacun voit le sien ; l'administrateur ceux de l'espace ; le chef de projet ceux des membres de
ses équipes. Consulter ou exporter celui d'une autre personne est tracé au journal.
"""

import asyncio
import re
from collections import defaultdict
from dataclasses import asdict
from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import undefer

from app.api.deps import AnyMember, SessionDep
from app.i18n import current
from app.models import Membership, Organization, ProjectLogo, User
from app.schemas.timesheet import TimesheetOut, TimesheetPersonOut, TimesheetsOut
from app.services import audit, scoping
from app.services import projects as project_svc
from app.services import timesheet as svc

router = APIRouter(prefix="/orgs/{org_id}/timesheets", tags=["timesheet"])

MonthParam = Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}$")]
BAD_MONTH = "Mois invalide : écrivez-le sous la forme AAAA-MM"


async def _load(
    session: SessionDep,
    member: Membership,
    month: str | None,
    user_id: UUID | None,
    project_id: UUID | None,
    action: str,
) -> tuple[str, date, date, list[svc.Sheet]]:
    month = month or svc.previous_month(date.today())
    try:
        svc.month_bounds(month)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, BAD_MONTH) from exc
    if project_id is not None:
        await project_svc.get_project(session, member.organization_id, project_id)
        if not await scoping.allowed(
            session, member.organization_id, member.user_id, project_id, write=False
        ):
            raise project_svc.not_found("Projet")
    start, end, sheets = await svc.build(
        session,
        member,
        month,
        user_ids={user_id} if user_id else None,
        project_id=project_id,
    )
    others = [s for s in sheets if s.user_id != member.user_id]
    if others:
        audit.record(
            session,
            organization_id=member.organization_id,
            actor_id=member.user_id,
            action=action,
            entity_type="organization",
            entity_id=member.organization_id,
            data={
                "month": month,
                "members": len(others),
                "project_id": str(project_id) if project_id else None,
            },
        )
        await session.commit()
    return month, start, end, sheets


def _sheet_out(sheet: svc.Sheet) -> TimesheetOut:
    return TimesheetOut.model_validate(
        {
            "user_id": sheet.user_id,
            "full_name": sheet.full_name,
            "role": sheet.role,
            "job_title": sheet.job_title,
            "hours_declared": sheet.hours_declared,
            "missing_hours": sheet.missing_hours,
            "working_days": sheet.working_days,
            "closed": [asdict(e) for e in sheet.closed],
            "still_open": [asdict(e) for e in sheet.still_open],
        }
    )


@router.get("", response_model=TimesheetsOut)
async def timesheets(
    org_id: UUID,
    member: AnyMember,
    session: SessionDep,
    month: MonthParam = None,
    user_id: UUID | None = None,
    project_id: UUID | None = None,
) -> TimesheetsOut:
    """Timesheets du mois (le mois écoulé par défaut) des personnes visibles."""
    month, start, end, sheets = await _load(
        session, member, month, user_id, project_id, "timesheet.viewed"
    )
    visible = await svc.visible_people(session, member)
    people = await session.execute(
        select(User.id, User.full_name)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.organization_id == org_id, User.id.in_(visible))
        .order_by(User.full_name)
    )
    return TimesheetsOut(
        month=month,
        period_start=start,
        period_end=end,
        month_working_days=svc.month_working_days(start, end),
        people=[TimesheetPersonOut(user_id=uid, full_name=name) for uid, name in people.all()],
        sheets=[_sheet_out(s) for s in sheets],
    )


@router.get("/export")
async def export_timesheets(
    org_id: UUID,
    member: AnyMember,
    session: SessionDep,
    format: Literal["xlsx", "pdf"] = "xlsx",
    month: MonthParam = None,
    user_id: UUID | None = None,
    project_id: UUID | None = None,
) -> Response:
    """Timesheets du mois en Excel (une feuille par agent, plus une synthèse) ou en PDF (une
    section par agent, avec les cases de signature)."""
    month, start, end, sheets = await _load(
        session, member, month, user_id, project_id, "timesheet.exported"
    )
    org = await session.get_one(Organization, org_id)
    project = await project_svc.get_project(session, org_id, project_id) if project_id else None
    language = current()
    if format == "pdf":
        org_logo = await session.scalar(
            select(Organization.logo).where(Organization.id == org_id).options(undefer("*"))
        )
        logos: dict[UUID, list[bytes]] = defaultdict(list)
        for logo in await session.scalars(
            select(ProjectLogo)
            .where(ProjectLogo.organization_id == org_id)
            .options(undefer(ProjectLogo.image))
            .order_by(ProjectLogo.kind, ProjectLogo.position, ProjectLogo.created_at)
        ):
            logos[logo.project_id].append(logo.image)
        data = await asyncio.to_thread(
            svc.to_pdf, org, start, end, sheets, language, project, org_logo, logos
        )
        media = "application/pdf"
    else:
        data = await asyncio.to_thread(svc.to_xlsx, org, start, end, sheets, language, project)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    suffix = ""
    if len(sheets) == 1:
        suffix = "-" + re.sub(r"[^a-z0-9]+", "-", sheets[0].full_name.lower()).strip("-")[:40]
    name = f"timesheet-{month}{suffix}.{format}"
    return Response(
        data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )

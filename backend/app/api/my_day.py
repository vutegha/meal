"""« Ma journée » de la personne connectée dans une organisation."""

from datetime import date, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status
from sqlalchemy.dialects.postgresql import insert

from app.api.deps import AnyMember, SessionDep
from app.models import DaySnooze, Organization
from app.schemas.notification import CommitmentsOut, MyDayOut, SnoozeIn
from app.services import audit, commitments
from app.services import my_day as svc

router = APIRouter(prefix="/orgs/{org_id}/my-day", tags=["notifications"])


@router.get("", response_model=MyDayOut)
async def my_day(member: AnyMember, session: SessionDep) -> MyDayOut:
    today = date.today()
    items, snoozed = await svc.build(session, member, today)
    return MyDayOut.model_validate({"today": today, "items": items, "snoozed": snoozed})


@router.post("/snooze", status_code=status.HTTP_204_NO_CONTENT)
async def snooze(body: SnoozeIn, member: AnyMember, session: SessionDep) -> Response:
    """Reporte une proposition d'une semaine."""
    until = date.today() + timedelta(days=svc.SNOOZE_DAYS)
    await session.execute(
        insert(DaySnooze)
        .values(
            organization_id=member.organization_id,
            user_id=member.user_id,
            item_key=body.key,
            until=until,
        )
        .on_conflict_do_update(
            index_elements=["user_id", "organization_id", "item_key"], set_={"until": until}
        )
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


commitments_router = APIRouter(prefix="/orgs/{org_id}/commitments", tags=["notifications"])


@commitments_router.get("", response_model=CommitmentsOut)
async def member_commitments(
    org_id: UUID,
    member: AnyMember,
    session: SessionDep,
    days: Annotated[int, Query(ge=30, le=365)] = commitments.DEFAULT_DAYS,
) -> CommitmentsOut:
    """Engagements tenus par les membres visibles : soi-même, et pour l'administrateur ou le
    chef de projet, les membres de ses équipes. Ni note ni classement."""
    today = date.today()
    start = today - timedelta(days=days)
    org = await session.get_one(Organization, org_id)
    if not org.member_tracking:
        return CommitmentsOut(enabled=False, period_start=start, period_end=today, members=[])
    visible = await commitments.visible_members(session, member)
    rows = await commitments.sheets(session, org_id, visible, today, days)
    if visible - {member.user_id}:
        # Consulter la fiche d'autres personnes est tracé.
        audit.record(
            session,
            organization_id=org_id,
            actor_id=member.user_id,
            action="commitments.viewed",
            entity_type="organization",
            entity_id=org_id,
            data={"members": len(visible), "days": days},
        )
        await session.commit()
    return CommitmentsOut.model_validate(
        {"enabled": True, "period_start": start, "period_end": today, "members": rows}
    )

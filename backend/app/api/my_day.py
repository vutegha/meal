"""« Ma journée » de la personne connectée dans une organisation."""

from datetime import date, timedelta

from fastapi import APIRouter, Response, status
from sqlalchemy.dialects.postgresql import insert

from app.api.deps import AnyMember, SessionDep
from app.models import DaySnooze
from app.schemas.notification import MyDayOut, SnoozeIn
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

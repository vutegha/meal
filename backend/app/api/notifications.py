"""Notifications de la personne connectée dans une organisation (cloche et page « À faire »)."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status
from sqlalchemy import func, select, update

from app.api.deps import AnyMember, OrgAdmin, SessionDep
from app.i18n import current
from app.models import Notification
from app.schemas.notification import NotificationOut, NotificationPage, RemindersRun, UnreadCount
from app.services import notifications as svc
from app.services.projects import not_found

router = APIRouter(prefix="/orgs/{org_id}/notifications", tags=["notifications"])


def _out(n: Notification, language: str) -> NotificationOut:
    return NotificationOut(
        id=n.id,
        kind=n.kind,
        text=svc.render(n.kind, n.data, language),
        project_id=n.project_id,
        project_code=str(n.data.get("project_code", "")),
        tab=str(n.data.get("tab") or svc.KINDS.get(n.kind) or "") or None,
        entity_id=n.entity_id,
        urgent=n.urgent,
        created_at=n.created_at,
        read_at=n.read_at,
    )


@router.get("", response_model=NotificationPage)
async def list_notifications(
    org_id: UUID,
    member: AnyMember,
    session: SessionDep,
    unread: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> NotificationPage:
    """Alertes d'abord parmi les non lues, puis les plus récentes."""
    mine = (Notification.organization_id == org_id, Notification.user_id == member.user_id)
    query = select(Notification).where(*mine)
    if unread:
        query = query.where(Notification.read_at.is_(None))
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.scalars(
        query.order_by(
            Notification.read_at.is_not(None),
            Notification.urgent.desc(),
            Notification.created_at.desc(),
        )
        .limit(limit)
        .offset(offset)
    )
    language = current()
    return NotificationPage(
        items=[_out(n, language) for n in rows],
        total=total,
        unread=await svc.unread_count(session, org_id, member.user_id),
    )


@router.get("/count", response_model=UnreadCount)
async def unread_count(org_id: UUID, member: AnyMember, session: SessionDep) -> UnreadCount:
    """Nombre de non lues, pour la cloche (requête légère, interrogée régulièrement)."""
    return UnreadCount(unread=await svc.unread_count(session, org_id, member.user_id))


@router.post("/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_read(
    org_id: UUID, notification_id: UUID, member: AnyMember, session: SessionDep
) -> Response:
    notification = await session.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.organization_id == org_id,
            Notification.user_id == member.user_id,
        )
    )
    if notification is None:
        raise not_found("Notification")
    if notification.read_at is None:
        notification.read_at = datetime.now(UTC)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/read-all", status_code=status.HTTP_204_NO_CONTENT)
async def mark_all_read(org_id: UUID, member: AnyMember, session: SessionDep) -> Response:
    await session.execute(
        update(Notification)
        .where(
            Notification.organization_id == org_id,
            Notification.user_id == member.user_id,
            Notification.read_at.is_(None),
        )
        .values(read_at=datetime.now(UTC))
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/run", response_model=RemindersRun)
async def run_now(org_id: UUID, _: OrgAdmin, session: SessionDep) -> RemindersRun:
    """Lance tout de suite les rappels de l'organisation (sinon : chaque matin)."""
    created = await svc.run_reminders(session, organization_id=org_id)
    await session.commit()
    return RemindersRun(created=created)

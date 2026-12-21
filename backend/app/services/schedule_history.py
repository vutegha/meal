"""Historique du chronogramme : chaque changement de dates d'une activité est gardé."""

from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import LogframeNode, ScheduleChange, User
from app.services.occurrences import repeated

Snapshot = tuple[date | None, date | None, list[dict[str, Any]] | None]


def snapshot(node: LogframeNode) -> Snapshot:
    """Période actuelle de l'activité, à prendre avant de la modifier."""
    periods = [dict(p) for p in node.periods] if repeated(node) and node.periods else None
    return node.planned_start, node.planned_end, periods


def record(
    session: AsyncSession,
    node: LogframeNode,
    before: Snapshot,
    *,
    source: str,
    reasons: list[str] | None = None,
    user_id: UUID | None,
) -> bool:
    """Garde le changement s'il y en a un et si l'activité avait déjà des dates (une première
    mise au chronogramme n'est pas une reprogrammation)."""
    after = snapshot(node)
    if after == before or before[0] is None:
        return False
    session.add(
        ScheduleChange(
            organization_id=node.organization_id,
            project_id=node.project_id,
            node_id=node.id,
            previous_start=before[0],
            previous_end=before[1],
            previous_periods=before[2],
            new_start=after[0],
            new_end=after[1],
            new_periods=after[2],
            source=source,
            reasons=list(reasons or []),
            changed_by=user_id,
        )
    )
    return True


def _periods(start: date | None, end: date | None, periods: list[dict[str, Any]] | None) -> Any:
    if periods:
        return [{"start": p["start"], "end": p["end"]} for p in periods]
    return [{"start": start, "end": end}] if start and end else []


async def history(session: AsyncSession, node: LogframeNode) -> list[dict[str, Any]]:
    rows = (
        await session.execute(
            select(ScheduleChange, User.full_name)
            .outerjoin(User, User.id == ScheduleChange.changed_by)
            .where(ScheduleChange.node_id == node.id)
            .order_by(ScheduleChange.created_at.desc())
        )
    ).all()
    return [
        {
            "id": change.id,
            "created_at": change.created_at,
            "source": change.source,
            "reasons": change.reasons,
            "changed_by_name": name or "",
            "previous": _periods(
                change.previous_start, change.previous_end, change.previous_periods
            ),
            "new": _periods(change.new_start, change.new_end, change.new_periods),
        }
        for change, name in rows
    ]

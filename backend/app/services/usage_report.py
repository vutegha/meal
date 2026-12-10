"""Bilan d'utilisation d'un espace : ce que l'équipe a fait dans Trasséo sur une période.

Chiffres mesurés dans les données de l'espace (jamais de données personnelles) : ils servent
à l'organisation pour son propre bilan et, si elle le souhaite, à une étude de cas (voir
docs/marketing/etudes-de-cas/protocole-mesure.md). Les délais sont des médianes en jours.
"""

from datetime import UTC, date, datetime, timedelta
from statistics import median
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AiCall,
    FeedbackEntry,
    FormSubmission,
    Indicator,
    IndicatorValue,
    PeriodicReport,
    Project,
    ProjectTask,
)
from app.models.accountability import FeedbackStatus


def _median_days(pairs: list[tuple[date, date | datetime | None]]) -> float | None:
    days = []
    for start, end in pairs:
        if end is None:
            continue
        end_day = end.date() if isinstance(end, datetime) else end
        days.append(max((end_day - start).days, 0))
    return round(float(median(days)), 1) if days else None


async def build(session: AsyncSession, org_id: UUID, months: int) -> dict[str, object]:
    until = datetime.now(UTC)
    since = until - timedelta(days=round(months * 30.44))
    since_day = since.date()

    async def count(model: Any, *where: ColumnElement[bool]) -> int:
        query = select(func.count()).select_from(model).where(model.organization_id == org_id)
        return int(await session.scalar(query.where(*where)) or 0)

    projects = await count(Project, Project.archived_at.is_(None))
    indicators = await count(Indicator)
    values = await count(IndicatorValue, IndicatorValue.created_at >= since)
    submissions = await count(FormSubmission, FormSubmission.created_at >= since)
    tasks_done = await count(ProjectTask, ProjectTask.done_at >= since)
    proposals = await count(AiCall, AiCall.created_at >= since)

    reports = (
        await session.execute(
            select(
                PeriodicReport.period_end, PeriodicReport.approved_at, PeriodicReport.sent_at
            ).where(
                PeriodicReport.organization_id == org_id,
                PeriodicReport.period_end >= since_day,
            )
        )
    ).all()
    approved = [(r.period_end, r.approved_at) for r in reports if r.approved_at]
    sent = [(r.period_end, r.sent_at) for r in reports if r.sent_at]

    feedback = (
        await session.execute(
            select(
                FeedbackEntry.received_on, FeedbackEntry.responded_on, FeedbackEntry.status
            ).where(
                FeedbackEntry.organization_id == org_id,
                FeedbackEntry.received_on >= since_day,
            )
        )
    ).all()
    answered = [
        f for f in feedback if f.status in (FeedbackStatus.RESPONDED, FeedbackStatus.CLOSED)
    ]

    return {
        "since": since_day,
        "until": until.date(),
        "months": months,
        "active_projects": projects,
        "indicators": indicators,
        "indicator_values": values,
        "form_submissions": submissions,
        "tasks_done": tasks_done,
        "reports_approved": len(approved),
        "reports_sent": len(sent),
        "days_period_end_to_approval": _median_days(approved),
        "days_period_end_to_sent": _median_days(sent),
        "feedback_received": len(feedback),
        "feedback_answered_percent": round(100 * len(answered) / len(feedback))
        if feedback
        else None,
        "days_to_feedback_response": _median_days(
            [(f.received_on, f.responded_on) for f in feedback]
        ),
        "trasseo_proposals": proposals,
    }

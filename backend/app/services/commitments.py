"""Suivi des engagements des membres : ce qui leur a été confié et ce qui a été tenu, sur une
période (90 jours par défaut).

Cadre (RGPD) : organiser le travail et repérer qui a besoin d'appui, jamais sanctionner. Aucune
note globale, aucun classement, aucune décision automatique. Chacun voit sa propre fiche ;
l'administrateur et le chef de projet voient celles des membres de leurs équipes. Rien n'est
stocké : les chiffres sont recalculés à chaque lecture à partir des données des projets.
L'administrateur peut désactiver le suivi pour l'espace (page Données personnelles).
"""

from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    ActivityExecution,
    FeedbackEntry,
    Indicator,
    IndicatorValue,
    LogframeNode,
    Membership,
    NarrativeReport,
    NodeLevel,
    PeriodicReport,
    Project,
    Role,
    TaskStatus,
    TermsOfReference,
    User,
)
from app.services import feedback as fb
from app.services import notifications as notes

DEFAULT_DAYS = 90


def _counter() -> dict[str, Any]:
    return {
        "activities": {"on_time": 0, "late": 0, "overdue": 0, "ongoing": 0, "delay_days": []},
        "indicators": {"due": 0, "entered": 0},
        "feedback": {"on_time": 0, "late": 0, "overdue": 0},
        "produced": {"executions": 0, "tors": 0, "reports": 0},
    }


async def visible_members(session: AsyncSession, membership: Membership) -> set[UUID]:
    """Membres dont la personne peut voir la fiche : elle-même ; tous pour l'administrateur ;
    pour un chef de projet, les membres des équipes des projets dont il fait partie (tous les
    membres pour un projet sans équipe définie)."""
    org_id, user_id = membership.organization_id, membership.user_id
    if membership.role not in notes.MANAGERS:
        return {user_id}
    everyone = set(
        await session.scalars(
            select(Membership.user_id).where(Membership.organization_id == org_id)
        )
    )
    if membership.role == Role.ADMIN:
        return everyone
    projects = set(
        await session.scalars(select(Project.id).where(Project.organization_id == org_id))
    )
    teams = await notes.project_teams(session, projects)
    visible = {user_id}
    for project_id in projects:
        team = teams.get(project_id)
        if not team:
            return everyone
        if user_id in team:
            visible |= team
    return visible & everyone | {user_id}


async def sheets(
    session: AsyncSession,
    organization_id: UUID,
    user_ids: set[UUID],
    today: date,
    days: int = DEFAULT_DAYS,
) -> list[dict[str, Any]]:
    start = today - timedelta(days=days)
    since = datetime.combine(start, time.min, tzinfo=UTC)
    stats: dict[UUID, dict[str, Any]] = defaultdict(_counter)
    projects = select(Project.id).where(Project.organization_id == organization_id)

    # Activités confiées dont la fin prévue tombe dans la période.
    for node in await session.scalars(
        select(LogframeNode).where(
            LogframeNode.project_id.in_(projects),
            LogframeNode.level.in_((NodeLevel.ACTIVITY, NodeLevel.SUB_ACTIVITY)),
            LogframeNode.responsible_id.in_(user_ids),
            LogframeNode.planned_end.is_not(None),
            LogframeNode.planned_end >= start,
        )
    ):
        a = stats[node.responsible_id]["activities"]  # type: ignore[index]
        end = node.planned_end
        assert end is not None
        if node.status == TaskStatus.DONE:
            finished = node.actual_end or end
            if finished <= end:
                a["on_time"] += 1
            else:
                a["late"] += 1
                a["delay_days"].append((finished - end).days)
        elif end < today:
            a["overdue"] += 1
            a["delay_days"].append((today - end).days)
        else:
            a["ongoing"] += 1

    # Valeurs d'indicateur attendues des responsables pour les périodes closes dans la période.
    indicators = list(
        await session.scalars(
            select(Indicator).where(
                Indicator.project_id.in_(projects), Indicator.owner_id.in_(user_ids)
            )
        )
    )
    entered: dict[UUID, list[date]] = defaultdict(list)
    if indicators:
        rows = await session.execute(
            select(IndicatorValue.indicator_id, IndicatorValue.period_end).where(
                IndicatorValue.indicator_id.in_([i.id for i in indicators]),
                IndicatorValue.disaggregation == {},
            )
        )
        for indicator_id, period_end in rows.all():
            entered[indicator_id].append(period_end)
    for indicator in indicators:
        counts = stats[indicator.owner_id]["indicators"]  # type: ignore[index]
        for target in indicator.period_targets or []:
            try:
                p_start = date.fromisoformat(str(target.get("period_start")))
                p_end = date.fromisoformat(str(target.get("period_end")))
            except ValueError:
                continue
            if not start <= p_end < today:
                continue
            counts["due"] += 1
            if any(p_start <= v <= p_end for v in entered[indicator.id]):
                counts["entered"] += 1

    # Retours attribués dont l'échéance tombe dans la période (jamais leur contenu).
    for entry in await session.scalars(
        select(FeedbackEntry).where(
            FeedbackEntry.organization_id == organization_id,
            FeedbackEntry.assigned_to.in_(user_ids),
            FeedbackEntry.received_on >= start - timedelta(days=30),
        )
    ):
        due = fb.due_on(entry)
        if not start <= due <= today:
            continue
        f = stats[entry.assigned_to]["feedback"]  # type: ignore[index]
        if entry.responded_on:
            f["on_time" if entry.responded_on <= due else "late"] += 1
        elif entry.status not in fb.ANSWERED and due < today:
            f["overdue"] += 1
        elif entry.status in fb.ANSWERED:
            f["on_time"] += 1

    # Productions de la période.
    for key, query in (
        (
            "executions",
            select(ActivityExecution.created_by, func.count())
            .where(
                ActivityExecution.organization_id == organization_id,
                ActivityExecution.created_by.in_(user_ids),
                ActivityExecution.created_at >= since,
            )
            .group_by(ActivityExecution.created_by),
        ),
        (
            "tors",
            select(TermsOfReference.submitted_by, func.count())
            .where(
                TermsOfReference.organization_id == organization_id,
                TermsOfReference.submitted_by.in_(user_ids),
                TermsOfReference.submitted_at >= since,
            )
            .group_by(TermsOfReference.submitted_by),
        ),
        (
            "reports",
            select(NarrativeReport.submitted_by, func.count())
            .where(
                NarrativeReport.organization_id == organization_id,
                NarrativeReport.submitted_by.in_(user_ids),
                NarrativeReport.submitted_at >= since,
            )
            .group_by(NarrativeReport.submitted_by),
        ),
        (
            "reports",
            select(PeriodicReport.submitted_by, func.count())
            .where(
                PeriodicReport.organization_id == organization_id,
                PeriodicReport.submitted_by.in_(user_ids),
                PeriodicReport.submitted_at >= since,
            )
            .group_by(PeriodicReport.submitted_by),
        ),
    ):
        for user_id, count in (await session.execute(query)).all():
            if user_id is not None:
                stats[user_id]["produced"][key] += count

    people = await session.execute(
        select(User.id, User.full_name, Membership.role)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.organization_id == organization_id, User.id.in_(user_ids))
        .order_by(User.full_name)
    )
    result = []
    for user_id, name, role in people.all():
        data = stats[user_id]
        delays = data["activities"].pop("delay_days")
        data["activities"]["average_delay_days"] = (
            round(sum(delays) / len(delays), 1) if delays else 0
        )
        result.append({"user_id": user_id, "full_name": name, "role": role.value, **data})
    return result

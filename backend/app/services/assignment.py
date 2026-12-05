"""Planification et attribution automatiques des activités d'un projet.

Trasséo propose, par des règles simples et lisibles ; le chef de projet valide (ou laisse
l'attribution automatique du projet désigner seule un responsable, 14 jours avant le début par
défaut, délai réglable dans Organisation > Réglages).

Dates (activités sans dates seulement) : la période restante du projet, d'aujourd'hui à sa date
de fin, est partagée en tranches égales et successives entre les activités d'un même résultat,
dans l'ordre du cadre logique ; les résultats avancent en parallèle. Une sous-activité se place
de même dans la période de son activité. Une activité qui n'a qu'une date reçoit l'autre à
30 jours.

Responsable (activités sans responsable seulement), parmi l'équipe du projet (tous les membres
si elle n'est pas définie), sauf les lecteurs et la finance, qui ne portent pas d'activités :
1. la charge la plus faible sur la période : activités non terminées dont les dates croisent
   celles de l'activité, tous projets de l'espace confondus, plus les activités déjà en retard ;
   les attributions proposées au fil du plan comptent aussitôt, ce qui répartit le travail ;
2. puis le moins d'activités ouvertes en tout, pour répartir le travail dans la durée ;
3. puis la personne qui porte déjà des activités du même résultat ;
4. puis celle qui a déjà saisi des exécutions sur ce projet ;
5. puis l'ordre alphabétique.
Aucun score n'est affiché : la proposition montre les chiffres qui la justifient.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    ActivityExecution,
    LogframeNode,
    Membership,
    NodeLevel,
    Project,
    Role,
    TaskStatus,
    User,
)
from app.services import notifications as notes

# Durée donnée à une activité qui n'a qu'une de ses deux dates.
DEFAULT_DURATION_DAYS = 30
# Attribution automatique : une activité sans responsable en reçoit un N jours avant son début.
AUTO_ASSIGN_AHEAD_DAYS = 14

ACTIVITY_LEVELS = (NodeLevel.ACTIVITY, NodeLevel.SUB_ACTIVITY)


@dataclass
class PlanItem:
    node: LogframeNode
    planned_start: date | None
    planned_end: date | None
    dates_proposed: bool = False
    responsible_id: UUID | None = None
    responsible_name: str = ""
    responsible_proposed: bool = False
    overlapping: int = 0
    overdue: int = 0
    same_output: int = 0
    executions: int = 0

    def out(self) -> dict[str, Any]:
        return {
            "node_id": self.node.id,
            "code": self.node.code,
            "title": self.node.title,
            "level": self.node.level.value,
            "planned_start": self.planned_start,
            "planned_end": self.planned_end,
            "dates_proposed": self.dates_proposed,
            "responsible_id": self.responsible_id,
            "responsible_name": self.responsible_name,
            "responsible_proposed": self.responsible_proposed,
            "overlapping": self.overlapping,
            "overdue": self.overdue,
            "same_output": self.same_output,
            "executions": self.executions,
        }


@dataclass
class _Workload:
    """Périodes de travail ouvertes de chaque candidat, enrichies au fil du plan."""

    periods: dict[UUID, list[tuple[date | None, date | None]]] = field(
        default_factory=lambda: defaultdict(list)
    )
    overdue: Counter[UUID] = field(default_factory=Counter)

    def total(self, user_id: UUID) -> int:
        return len(self.periods[user_id]) + self.overdue[user_id]

    def overlapping(self, user_id: UUID, start: date | None, end: date | None) -> int:
        return sum(
            1
            for s, e in self.periods[user_id]
            if start is None or end is None or s is None or e is None or (s <= end and e >= start)
        )


def _slots(start: date, end: date, count: int) -> list[tuple[date, date]]:
    """`count` tranches successives d'égale longueur couvrant [start, end]."""
    days = (end - start).days + 1
    size = max(1, days // count)
    out = []
    for i in range(count):
        s = min(start + timedelta(days=i * size), end)
        e = end if i == count - 1 else min(s + timedelta(days=size - 1), end)
        out.append((s, e))
    return out


def _plan_dates(
    project: Project, nodes: list[LogframeNode], today: date
) -> dict[UUID, tuple[date | None, date | None]]:
    """Dates de chaque activité : les siennes, ou celles que Trasséo propose."""
    dates: dict[UUID, tuple[date | None, date | None]] = {
        n.id: (n.planned_start, n.planned_end) for n in nodes
    }
    project_start = max(project.start_date or today, today)
    project_end = project.end_date

    def window(parent_id: UUID | None) -> tuple[date, date] | None:
        if parent_id in dates and all(dates[parent_id]):
            s, e = dates[parent_id]
            assert s is not None and e is not None
            s = max(s, today) if e >= today else s
            return s, e
        if project_end is None or project_start > project_end:
            return None
        return project_start, project_end

    # Une seule date : l'autre à 30 jours.
    for n in nodes:
        s, e = dates[n.id]
        if s and not e:
            dates[n.id] = (s, s + timedelta(days=DEFAULT_DURATION_DAYS - 1))
        elif e and not s:
            dates[n.id] = (e - timedelta(days=DEFAULT_DURATION_DAYS - 1), e)

    # Aucune date : tranches successives par résultat (puis par activité pour les sous-activités).
    for level in ACTIVITY_LEVELS:
        groups: dict[UUID | None, list[LogframeNode]] = defaultdict(list)
        for n in nodes:
            if n.level == level and dates[n.id] == (None, None):
                groups[n.parent_id].append(n)
        for parent_id, group in groups.items():
            span = window(parent_id if level == NodeLevel.SUB_ACTIVITY else None)
            if span is None:
                continue
            group.sort(key=lambda n: (n.position, n.code, n.title))
            for n, slot in zip(group, _slots(span[0], span[1], len(group)), strict=True):
                dates[n.id] = slot
    return dates


async def _candidates(session: AsyncSession, project: Project) -> dict[UUID, str]:
    teams = await notes.project_teams(session, [project.id])
    team = teams.get(project.id, set())
    rows = await session.execute(
        select(Membership.user_id, User.full_name)
        .join(User, User.id == Membership.user_id)
        .where(
            Membership.organization_id == project.organization_id,
            Membership.role.not_in((Role.VIEWER, Role.FINANCE)),
            Membership.suspended_at.is_(None),
            User.is_active.is_(True),
        )
    )
    return {uid: name for uid, name in rows.all() if not team or uid in team}


async def plan(
    session: AsyncSession,
    project: Project,
    today: date,
    *,
    dates: bool = True,
    assign: bool = True,
    starting_by: date | None = None,
) -> list[PlanItem]:
    """Propositions pour les activités non terminées du projet à qui il manque des dates ou un
    responsable. `starting_by` : n'attribuer qu'aux activités qui commencent au plus tard ce
    jour-là (attribution automatique)."""
    nodes = list(
        await session.scalars(
            select(LogframeNode).where(
                LogframeNode.project_id == project.id, LogframeNode.level.in_(ACTIVITY_LEVELS)
            )
        )
    )
    open_nodes = [n for n in nodes if n.status != TaskStatus.DONE]
    planned = (
        _plan_dates(project, nodes, today)
        if dates
        else {n.id: (n.planned_start, n.planned_end) for n in nodes}
    )

    candidates = await _candidates(session, project) if assign else {}
    load = _Workload()
    same_output: dict[UUID | None, Counter[UUID]] = defaultdict(Counter)
    executions: Counter[UUID] = Counter()
    if candidates:
        org_projects = select(Project.id).where(Project.organization_id == project.organization_id)
        for n in await session.scalars(
            select(LogframeNode).where(
                LogframeNode.project_id.in_(org_projects),
                LogframeNode.level.in_(ACTIVITY_LEVELS),
                LogframeNode.responsible_id.in_(candidates),
                LogframeNode.status != TaskStatus.DONE,
            )
        ):
            owner = n.responsible_id
            assert owner is not None
            if n.planned_end is not None and n.planned_end < today:
                load.overdue[owner] += 1
            else:
                load.periods[owner].append(planned.get(n.id, (n.planned_start, n.planned_end)))
        for n in nodes:
            if n.responsible_id in candidates:
                same_output[n.parent_id][n.responsible_id] += 1
        rows = await session.execute(
            select(ActivityExecution.created_by, func.count())
            .where(
                ActivityExecution.project_id == project.id,
                ActivityExecution.created_by.in_(candidates),
            )
            .group_by(ActivityExecution.created_by)
        )
        executions.update({uid: count for uid, count in rows.all() if uid is not None})

    items: list[PlanItem] = []
    for n in sorted(
        open_nodes,
        key=lambda n: (planned[n.id][0] or date.max, n.position, n.code),
    ):
        start, end = planned[n.id]
        item = PlanItem(
            node=n,
            planned_start=start,
            planned_end=end,
            dates_proposed=(start, end) != (n.planned_start, n.planned_end),
            responsible_id=n.responsible_id,
        )
        wants_owner = (
            n.responsible_id is None
            and candidates
            and (starting_by is None or (start is not None and start <= starting_by))
        )
        if wants_owner:
            siblings = same_output[n.parent_id]
            best = min(
                candidates,
                key=lambda uid: (
                    load.overlapping(uid, start, end) + load.overdue[uid],
                    load.total(uid),
                    -siblings[uid],
                    -executions[uid],
                    candidates[uid].casefold(),
                ),
            )
            item.responsible_id = best
            item.responsible_name = candidates[best]
            item.responsible_proposed = True
            item.overlapping = load.overlapping(best, start, end)
            item.overdue = load.overdue[best]
            item.same_output = siblings[best]
            item.executions = executions[best]
            # Le plan en tient compte aussitôt : le travail se répartit.
            load.periods[best].append((start, end))
            siblings[best] += 1
        if item.dates_proposed or item.responsible_proposed:
            items.append(item)
    return items


async def notify_assigned(
    session: AsyncSession,
    project: Project,
    node: LogframeNode,
    user_id: UUID,
    *,
    actor_id: UUID | None,
    auto: bool = False,
) -> None:
    """Prévient la personne désignée responsable (sauf si elle s'est désignée elle-même)."""
    if user_id == actor_id:
        return
    await notes.notify(
        session,
        organization_id=project.organization_id,
        user_ids=[user_id],
        kind="activity_assigned",
        data={**notes.node_data(node, project), "auto": auto},
        dedup_key=f"activity_assigned:{node.id}:{user_id}",
        project_id=project.id,
        entity_id=node.id,
    )


async def run_auto_assign(
    session: AsyncSession, today: date, organization_id: UUID | None = None
) -> int:
    """Attribution automatique du jour : pour chaque projet en cours qui l'a activée, désigne un
    responsable aux activités qui commencent dans les 14 jours et n'en ont pas. Renvoie le
    nombre d'activités attribuées. Les dates ne sont jamais changées ici."""
    from app.models import Organization, ProjectStatus
    from app.services import audit

    query = select(Project).where(
        Project.auto_assign.is_(True),
        Project.status != ProjectStatus.CLOSED,
        Project.archived_at.is_(None),
    )
    if organization_id:
        query = query.where(Project.organization_id == organization_id)
    assigned = 0
    ahead: dict[UUID, int] = {}
    for project in list(await session.scalars(query)):
        if project.organization_id not in ahead:
            org = await session.get(Organization, project.organization_id)
            ahead[project.organization_id] = (
                org.auto_assign_days if org and org.auto_assign_days else AUTO_ASSIGN_AHEAD_DAYS
            )
        items = await plan(
            session,
            project,
            today,
            dates=False,
            starting_by=today + timedelta(days=ahead[project.organization_id]),
        )
        for item in items:
            if not item.responsible_proposed or item.responsible_id is None:
                continue
            item.node.responsible_id = item.responsible_id
            audit.record(
                session,
                organization_id=project.organization_id,
                actor_id=None,
                action="logframe.auto_assigned",
                entity_type="logframe_node",
                entity_id=item.node.id,
                data={"responsible_id": str(item.responsible_id)},
            )
            await notify_assigned(
                session, project, item.node, item.responsible_id, actor_id=None, auto=True
            )
            assigned += 1
    return assigned

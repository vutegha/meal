"""Évaluation du chronogramme et proposition d'un chronogramme réaliste (logique Gantt).

Les dates extraites d'un document de projet sont souvent fausses : toutes les activités sur la
durée entière du projet, des dates hors de la période, des sous-activités hors de leur activité,
un ordre qui contredit le cadre logique. Trasséo repère ces problèmes par des règles lisibles,
puis propose un chronogramme réaliste, sans appel au modèle (aucun crédit) :

- la période de travail va du début du projet à un mois avant sa fin quand le projet dure au
  moins six mois : le dernier mois reste à l'évaluation finale et à la clôture ;
- dans chaque résultat, les activités s'enchaînent dans l'ordre du cadre logique (fin → début,
  comme dans un diagramme de Gantt) ; les résultats avancent en parallèle ;
- la durée attendue de l'activité (son budget en jours, sinon son type : un atelier ou une
  formation dure quelques jours, voir app/services/activity_durations.py) est vérifiée et
  sert à la proposition ;
- seules les activités à problème bougent : chacune se place à la fin de la précédente (une
  activité dont seule la durée pose problème garde son début) et garde sa durée quand elle est
  plausible (entre une semaine et deux fois sa part de ce qui reste de la
  période), sinon reçoit une part égale de ce qui reste ;
- une sous-activité se place de même dans la période (proposée) de son activité ;
- une activité sans problème garde ses dates ; une activité commencée ou terminée n'est jamais
  déplacée.

La proposition est appliquée ligne à ligne par le planificateur (POST …/auto-plan).
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import BudgetLine, LogframeNode, NodeLevel, Project, TaskStatus
from app.services.activity_durations import expected_duration

ACTIVITY_LEVELS = (NodeLevel.ACTIVITY, NodeLevel.SUB_ACTIVITY)
MIN_DAYS = 7
# Projet assez long pour garder le dernier mois à l'évaluation finale et à la clôture.
CLOSING_MIN_DAYS = 180
CLOSING_DAYS = 30
# Une activité qui couvre au moins 90 % du projet, à côté d'autres : dates sans doute extraites
# par défaut.
WHOLE_PROJECT_SHARE = 0.9

# Problèmes repérés (clés traduites par l'interface : schedule.review.issues.*).
MISSING = "missing"
OUTSIDE_PROJECT = "outside_project"
WHOLE_PROJECT = "whole_project"
OUTSIDE_PARENT = "outside_parent"
ORDER = "order"
TOO_SHORT = "too_short"
# Durée irréaliste pour le type d'activité ou pour ce que le budget prévoit.
DURATION = "duration"


@dataclass
class ReviewItem:
    node: LogframeNode
    proposed_start: date | None = None
    proposed_end: date | None = None
    issues: list[str] = field(default_factory=list)
    fixed: bool = False
    # Durée attendue (type d'activité, budget) : voir app/services/activity_durations.py.
    expected: dict[str, Any] | None = None

    @property
    def changed(self) -> bool:
        return (self.proposed_start, self.proposed_end) != (
            self.node.planned_start,
            self.node.planned_end,
        )

    def out(self, parents: dict[UUID, LogframeNode]) -> dict[str, Any]:
        parent = parents.get(self.node.parent_id) if self.node.parent_id else None
        return {
            "node_id": self.node.id,
            "code": self.node.code,
            "title": self.node.title,
            "level": self.node.level.value,
            "parent_code": parent.code if parent else "",
            "parent_title": parent.title if parent else "",
            "current_start": self.node.planned_start,
            "current_end": self.node.planned_end,
            "proposed_start": self.proposed_start,
            "proposed_end": self.proposed_end,
            "issues": self.issues,
            "changed": self.changed,
            "fixed": self.fixed,
            "expected": self.expected,
        }


def work_window(project: Project) -> tuple[date, date] | None:
    """Période où placer les activités, ou None sans dates du projet."""
    start, end = project.start_date, project.end_date
    if start is None or end is None or end < start:
        return None
    if (end - start).days >= CLOSING_MIN_DAYS:
        end -= timedelta(days=CLOSING_DAYS)
    return start, end


def _days(start: date, end: date) -> int:
    return (end - start).days + 1


def _lay_out(
    nodes: list[LogframeNode],
    window: tuple[date, date],
    current: dict[UUID, tuple[date | None, date | None]],
    expected: dict[UUID, dict[str, Any] | None] | None = None,
) -> dict[UUID, tuple[date, date]]:
    """Enchaîne `nodes` (dans l'ordre) dans `window`, fin → début."""
    span = _days(*window)
    share = max(1, span // max(1, len(nodes)))
    durations = []
    for n in nodes:
        s, e = current[n.id]
        own = _days(s, e) if s and e else 0
        plausible = MIN_DAYS <= own <= 2 * share and own < span * WHOLE_PROJECT_SHARE
        known = (expected or {}).get(n.id)
        durations.append(known["days"] if known else own if plausible else share)
    total = sum(durations)
    if total > span:
        durations = [max(1, d * span // total) for d in durations]
    out: dict[UUID, tuple[date, date]] = {}
    cursor = window[0]
    for i, (n, length) in enumerate(zip(nodes, durations, strict=True)):
        end = cursor + timedelta(days=length - 1)
        if i == len(nodes) - 1 and total > span:
            end = window[1]
        end = min(end, window[1])
        out[n.id] = (min(cursor, window[1]), end)
        cursor = min(end + timedelta(days=1), window[1])
    return out


def _follow(
    group: list[LogframeNode],
    items: dict[UUID, "ReviewItem"],
    window: tuple[date, date],
    fixed: Any,
) -> dict[UUID, tuple[date, date]]:
    """Replace les seules activités à problème d'un résultat, chacune à la suite de la
    précédente (fin → début) ; les activités sans problème gardent leurs dates."""
    out: dict[UUID, tuple[date, date]] = {}
    cursor = window[0]
    previous_start: date | None = None
    for index, n in enumerate(group):
        s, e = n.planned_start, n.planned_end
        # L'activité précédente a été déplacée après celle-ci : l'ordre est à rétablir.
        if (
            not fixed(n)
            and s is not None
            and previous_start is not None
            and s < previous_start
            and ORDER not in items[n.id].issues
        ):
            items[n.id].issues.append(ORDER)
        if fixed(n) or not items[n.id].issues:
            # Activité commencée aux dates douteuses : la suivante part de son début.
            follow_from = s if items[n.id].issues else e and e + timedelta(days=1)
            if follow_from is not None:
                cursor = max(cursor, follow_from)
            previous_start = s
            continue
        # Part égale de ce qui reste de la période entre les activités restantes du résultat.
        remaining = max(1, len(group) - index)
        left = max(1, _days(min(cursor, window[1]), window[1]))
        share = max(MIN_DAYS, left // remaining)
        own = _days(s, e) if s and e else 0
        plausible = MIN_DAYS <= own <= 2 * share and own < _days(*window) * WHOLE_PROJECT_SHARE
        expected = items[n.id].expected
        length = expected["days"] if expected else own if plausible else share
        start = min(cursor, window[1])
        # Seule la durée pose problème : l'activité garde son début.
        if items[n.id].issues == [DURATION] and s is not None and window[0] <= s <= window[1]:
            start = s
        end = min(start + timedelta(days=length - 1), window[1])
        shortest = min(length, MIN_DAYS if expected is None else 1)
        if _days(start, end) < shortest:
            start = max(window[0], end - timedelta(days=shortest - 1))
        out[n.id] = (start, end)
        cursor = end + timedelta(days=1)
        previous_start = start
    return out


def _diagnose(
    node: LogframeNode,
    window: tuple[date, date] | None,
    project: Project,
    parent_period: tuple[date | None, date | None] | None,
    siblings: int,
    expected: dict[str, Any] | None = None,
) -> list[str]:
    s, e = node.planned_start, node.planned_end
    if s is None or e is None:
        return [MISSING]
    issues = []
    if project.start_date and project.end_date:
        if s < project.start_date or e > project.end_date:
            issues.append(OUTSIDE_PROJECT)
        project_days = _days(project.start_date, project.end_date)
        if siblings > 1 and _days(s, e) >= project_days * WHOLE_PROJECT_SHARE:
            issues.append(WHOLE_PROJECT)
    if (
        parent_period
        and parent_period[0]
        and parent_period[1]
        and (s < parent_period[0] or e > parent_period[1])
    ):
        issues.append(OUTSIDE_PARENT)
    if _days(s, e) < 1:
        issues.append(TOO_SHORT)
    elif expected and not expected["min_days"] <= _days(s, e) <= expected["max_days"]:
        issues.append(DURATION)
    return issues


async def review(session: AsyncSession, project: Project) -> tuple[list[ReviewItem], bool]:
    """Problèmes du chronogramme et chronogramme proposé. Le booléen dit si Trasséo peut
    proposer des dates (le projet a un début et une fin)."""
    nodes = list(
        await session.scalars(
            select(LogframeNode)
            .where(LogframeNode.project_id == project.id)
            .order_by(LogframeNode.position, LogframeNode.code, LogframeNode.title)
        )
    )
    activities = [n for n in nodes if n.level == NodeLevel.ACTIVITY]
    subs = [n for n in nodes if n.level == NodeLevel.SUB_ACTIVITY]
    window = work_window(project)
    current = {n.id: (n.planned_start, n.planned_end) for n in nodes}
    lines: dict[UUID, list[BudgetLine]] = defaultdict(list)
    for line in await session.scalars(
        select(BudgetLine).where(
            BudgetLine.project_id == project.id, BudgetLine.activity_id.is_not(None)
        )
    ):
        assert line.activity_id is not None
        lines[line.activity_id].append(line)
    items = {n.id: ReviewItem(node=n) for n in [*activities, *subs]}
    for item in items.values():
        item.proposed_start, item.proposed_end = item.node.planned_start, item.node.planned_end
        item.expected = expected_duration(item.node.title, lines.get(item.node.id, []))

    def fixed(n: LogframeNode) -> bool:
        return n.status == TaskStatus.DONE or n.actual_start is not None

    # Activités, groupées par résultat.
    groups: dict[UUID | None, list[LogframeNode]] = defaultdict(list)
    for n in activities:
        groups[n.parent_id].append(n)
    for group in groups.values():
        for n in group:
            items[n.id].issues = _diagnose(
                n, window, project, None, len(activities), items[n.id].expected
            )
        # Ordre du cadre logique : une activité qui commence avant la précédente.
        dated = [n for n in group if n.planned_start]
        for before, after in zip(dated, dated[1:], strict=False):
            assert before.planned_start and after.planned_start
            if after.planned_start < before.planned_start:
                items[after.id].issues.append(ORDER)
        for n in group:
            items[n.id].fixed = fixed(n)
        if window is None:
            continue
        for node_id, (s, e) in _follow(group, items, window, fixed).items():
            items[node_id].proposed_start, items[node_id].proposed_end = s, e

    # Sous-activités, dans la période (proposée) de leur activité.
    by_activity: dict[UUID | None, list[LogframeNode]] = defaultdict(list)
    for n in subs:
        by_activity[n.parent_id].append(n)
    for parent_id, group in by_activity.items():
        parent = items.get(parent_id) if parent_id else None
        parent_period = (parent.proposed_start, parent.proposed_end) if parent else (None, None)
        for n in group:
            expected = items[n.id].expected
            # Une sous-activité tient dans son activité : sa durée attendue aussi.
            if expected and parent_period[0] and parent_period[1]:
                room = _days(parent_period[0], parent_period[1])
                expected = items[n.id].expected = {
                    **expected,
                    "days": min(expected["days"], room),
                    "min_days": min(expected["min_days"], room),
                    "max_days": min(expected["max_days"], room),
                }
            items[n.id].issues = _diagnose(n, window, project, parent_period, len(group), expected)
            items[n.id].fixed = fixed(n)
        parent_moved = parent is not None and parent.changed
        if not (parent_moved or any(items[n.id].issues for n in group)):
            continue
        span = (
            (parent_period[0], parent_period[1])
            if parent_period[0] and parent_period[1]
            else window
        )
        if span is None:
            continue
        movable = [n for n in group if not fixed(n)]
        durations = {n.id: items[n.id].expected for n in movable}
        for node_id, (s, e) in _lay_out(movable, span, current, durations).items():
            items[node_id].proposed_start, items[node_id].proposed_end = s, e

    ordered = sorted(
        items.values(),
        key=lambda i: (
            i.proposed_start or date.max,
            i.node.level != NodeLevel.ACTIVITY,
            i.node.position,
            i.node.code,
        ),
    )
    return ordered, window is not None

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
  déplacée ;
- la date du jour compte : une activité non démarrée dont le début est passé est « en retard »
  et Trasséo la reprogramme à partir d'aujourd'hui ; aucune date proposée n'est dans le passé.
  Chaque changement appliqué est gardé dans l'historique du chronogramme (schedule_changes) ;
- une activité répétée (plusieurs périodes, ou un rythme dans son intitulé ou son budget :
  « trimestriel », « 3 fois », ligne comptée par trimestre ou par édition) ne s'enchaîne pas avec
  les autres : chacune de ses occurrences est vérifiée (dans le projet, durée réaliste), et une
  activité répétée placée en une seule période reçoit ses occurrences, réparties sur la période
  de travail.

La proposition est appliquée ligne à ligne par le planificateur (POST …/auto-plan).
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    ActivityExecution,
    BudgetLine,
    LogframeNode,
    NodeLevel,
    Project,
    TaskStatus,
)
from app.services.activity_durations import expected_duration, occurrence_duration, repetition
from app.services.occurrences import Period, occurrences, repeated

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
# Activité qui revient plusieurs fois (trimestrielle, « 3 fois »…) placée en une seule période.
REPEATED = "repeated"
# Début passé et activité pas encore démarrée : à reprogrammer à une date future.
OVERDUE = "overdue"
# Projet assez court pour qu'on garde au moins un mois devant soi quand il est presque fini.
LATE_SPAN_DAYS = 30


def today() -> date:
    """Date du jour (remplaçable dans les tests)."""
    return date.today()


def forward_window(window: tuple[date, date], day: date) -> tuple[date, date]:
    """Période où reprogrammer : à partir d'aujourd'hui. Projet presque ou déjà fini : un mois
    devant soi au moins (les dates hors projet restent signalées)."""
    start = max(window[0], day)
    end = window[1]
    if end < start + timedelta(days=LATE_SPAN_DAYS - 1):
        end = start + timedelta(days=LATE_SPAN_DAYS - 1)
    return start, end


@dataclass
class ReviewItem:
    node: LogframeNode
    proposed_start: date | None = None
    proposed_end: date | None = None
    issues: list[str] = field(default_factory=list)
    fixed: bool = False
    # Durée attendue (type d'activité, budget) : voir app/services/activity_durations.py.
    # Pour une activité répétée, durée de chaque occurrence.
    expected: dict[str, Any] | None = None
    # Activité répétée : occurrences proposées (vide pour une seule période).
    proposed_periods: list[Period] = field(default_factory=list)
    repetition: dict[str, Any] | None = None

    @property
    def spread(self) -> bool:
        """Activité répétée : ses occurrences ne s'enchaînent pas avec les autres activités."""
        return repeated(self.node) or self.repetition is not None

    @property
    def changed(self) -> bool:
        if self.proposed_periods:
            return self.proposed_periods != occurrences(self.node)
        return (self.proposed_start, self.proposed_end) != (
            self.node.planned_start,
            self.node.planned_end,
        )

    def propose(self, periods: list[Period]) -> None:
        if len(periods) > 1:
            self.proposed_periods = periods
        else:
            self.proposed_periods = []
        if periods:
            self.proposed_start, self.proposed_end = periods[0][0], periods[-1][1]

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
            "current_periods": _plain(occurrences(self.node)) if repeated(self.node) else [],
            "proposed_periods": _plain(self.proposed_periods),
            "repetition": self.repetition,
        }


def _plain(periods: list[Period]) -> list[dict[str, date]]:
    return [{"start": s, "end": e} for s, e in periods]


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


def _months(span: tuple[date | None, date | None]) -> int:
    """Nombre de mois de la période (12 sans dates)."""
    start, end = span
    if start is None or end is None or end < start:
        return 12
    return max(1, round(_days(start, end) / 30.44))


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
    group = [n for n in group if not items[n.id].spread]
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


def _diagnose_repeated(
    item: ReviewItem,
    project: Project,
    parent_period: tuple[date | None, date | None] | None,
) -> list[str]:
    """Problèmes d'une activité répétée, occurrence par occurrence."""
    periods = occurrences(item.node)
    issues = [] if periods else [MISSING]
    if item.repetition and len(periods) < 2:
        issues.append(REPEATED)
    first, last = project.start_date, project.end_date
    if first and last and any(s < first or e > last for s, e in periods):
        issues.append(OUTSIDE_PROJECT)
    if (
        parent_period
        and parent_period[0]
        and parent_period[1]
        and any(s < parent_period[0] or e > parent_period[1] for s, e in periods)
    ):
        issues.append(OUTSIDE_PARENT)
    expected = item.expected
    if (
        len(periods) > 1
        and expected
        and any(not expected["min_days"] <= _days(s, e) <= expected["max_days"] for s, e in periods)
    ):
        issues.append(DURATION)
    return issues


def _spread(count: int, span: tuple[date, date], days: int) -> list[Period]:
    """`count` occurrences de `days` jours, réparties à intervalles égaux dans `span`."""
    step = _days(*span) / count
    out = []
    for i in range(count):
        start = span[0] + timedelta(days=int(i * step))
        slot_end = span[0] + timedelta(days=max(int((i + 1) * step) - 1, int(i * step)))
        out.append((start, min(start + timedelta(days=days - 1), slot_end, span[1])))
    return out


def _every(count: int, months: int, span: tuple[date, date], days: int) -> list[Period]:
    """Une occurrence tous les `months` mois depuis le début de `span` (trimestrielle : janvier,
    avril, juillet…) ; repli sur une répartition égale si le rythme déborde de la période."""
    out: list[Period] = []
    for i in range(count):
        index = span[0].year * 12 + span[0].month - 1 + i * months
        start = span[0].replace(year=index // 12, month=index % 12 + 1, day=1) if i else span[0]
        if start > span[1]:
            return _spread(count, span, days)
        out.append((start, min(start + timedelta(days=days - 1), span[1])))
    return out


def _place_repeated(item: ReviewItem, span: tuple[date, date]) -> None:
    """Occurrences proposées pour une activité répétée à problème."""
    days = item.expected["days"] if item.expected else MIN_DAYS
    periods = occurrences(item.node)
    if len(periods) < 2:
        count = item.repetition["count"] if item.repetition else 1
        every = item.repetition["every_months"] if item.repetition else None
        item.propose(_every(count, every, span, days) if every else _spread(count, span, days))
        return
    # Occurrences passées d'une activité pas encore démarrée : décalées ensemble à partir
    # d'aujourd'hui, en gardant leur espacement.
    past = [p for p in periods if p[0] < span[0]]
    if past:
        shift = span[0] - past[0][0]
        periods = sorted([(s + shift, e + shift) if s < span[0] else (s, e) for s, e in periods])
    placed: list[Period] = []
    for s, e in periods:
        own = _days(s, e)
        length = days if DURATION in item.issues else own
        if item.expected and item.expected["min_days"] <= own <= item.expected["max_days"]:
            length = own
        start = min(
            max(s, span[0], placed[-1][1] + timedelta(days=1) if placed else span[0]), span[1]
        )
        placed.append((start, min(start + timedelta(days=length - 1), span[1])))
    # Deux occurrences ramenées en fin de période se recouvriraient : on les fusionne.
    merged: list[Period] = []
    for s, e in placed:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(e, merged[-1][1]))
        else:
            merged.append((s, e))
    item.propose(merged)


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
    months = _months(window or (project.start_date, project.end_date))
    for item in items.values():
        item.proposed_start, item.proposed_end = item.node.planned_start, item.node.planned_end
        own_lines = lines.get(item.node.id, [])
        item.repetition = repetition(item.node.title, own_lines, months)
        if item.spread:
            count = item.repetition["count"] if item.repetition else len(occurrences(item.node))
            item.expected = occurrence_duration(item.node.title, own_lines, count)
        else:
            item.expected = expected_duration(item.node.title, own_lines)

    started = set(
        await session.scalars(
            select(ActivityExecution.activity_id).where(ActivityExecution.project_id == project.id)
        )
    )

    def fixed(n: LogframeNode) -> bool:
        # Commencée (avancement, exécution saisie) ou terminée : jamais déplacée.
        return n.status != TaskStatus.TODO or n.actual_start is not None or n.id in started

    day = today()

    def overdue(n: LogframeNode) -> bool:
        return not fixed(n) and n.planned_start is not None and n.planned_start < day

    # Les activités à placer partent d'aujourd'hui, jamais du passé.
    ahead = forward_window(window, day) if window else None

    # Activités, groupées par résultat.
    groups: dict[UUID | None, list[LogframeNode]] = defaultdict(list)
    for n in activities:
        groups[n.parent_id].append(n)
    for group in groups.values():
        for n in group:
            if items[n.id].spread:
                items[n.id].issues = _diagnose_repeated(items[n.id], project, None)
            else:
                items[n.id].issues = _diagnose(
                    n, window, project, None, len(activities), items[n.id].expected
                )
            if overdue(n):
                items[n.id].issues.insert(0, OVERDUE)
        # Ordre du cadre logique : une activité qui commence avant la précédente.
        dated = [n for n in group if n.planned_start and not items[n.id].spread]
        for before, after in zip(dated, dated[1:], strict=False):
            assert before.planned_start and after.planned_start
            if after.planned_start < before.planned_start:
                items[after.id].issues.append(ORDER)
        for n in group:
            items[n.id].fixed = fixed(n)
        if ahead is None:
            continue
        for node_id, (s, e) in _follow(group, items, ahead, fixed).items():
            items[node_id].proposed_start, items[node_id].proposed_end = s, e
        for n in group:
            if items[n.id].spread and items[n.id].issues and not fixed(n):
                _place_repeated(items[n.id], ahead)

    # Sous-activités, dans la période (proposée) de leur activité.
    by_activity: dict[UUID | None, list[LogframeNode]] = defaultdict(list)
    for n in subs:
        by_activity[n.parent_id].append(n)
    for parent_id, group in by_activity.items():
        parent = items.get(parent_id) if parent_id else None
        parent_period = (parent.proposed_start, parent.proposed_end) if parent else (None, None)
        for n in group:
            expected = items[n.id].expected
            items[n.id].fixed = fixed(n)
            if items[n.id].spread:
                items[n.id].issues = _diagnose_repeated(items[n.id], project, parent_period)
                continue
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
        for n in group:
            if overdue(n):
                items[n.id].issues.insert(0, OVERDUE)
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
        # Jamais dans le passé : la partie à venir de l'activité, sinon à partir d'aujourd'hui.
        span = (max(span[0], day), span[1]) if span[1] >= day else forward_window(span, day)
        movable = [n for n in group if not fixed(n) and not items[n.id].spread]
        durations = {n.id: items[n.id].expected for n in movable}
        if movable:
            for node_id, (s, e) in _lay_out(movable, span, current, durations).items():
                items[node_id].proposed_start, items[node_id].proposed_end = s, e
        for n in group:
            if items[n.id].spread and items[n.id].issues and not fixed(n):
                _place_repeated(items[n.id], span)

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

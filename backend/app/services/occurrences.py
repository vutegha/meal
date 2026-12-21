"""Activités répétées : une même activité peut revenir plusieurs fois au chronogramme (par
exemple en mars, en octobre puis en janvier de l'année suivante).

Les périodes sont gardées dans ``LogframeNode.periods`` ; ``planned_start``/``planned_end``
couvrent alors de la première à la dernière, si bien que les écrans qui ne connaissent qu'une
période restent justes sur l'étendue.
"""

from datetime import date
from typing import Protocol

# Au plus une occurrence par semaine sur un projet de cinq ans.
MAX_PERIODS = 60


class Scheduled(Protocol):
    planned_start: date | None
    planned_end: date | None
    periods: list[dict[str, str]] | None


Period = tuple[date, date]


def occurrences(node: Scheduled) -> list[Period]:
    """Périodes de l'activité, dans l'ordre ; une seule pour une activité ordinaire."""
    if node.periods and len(node.periods) > 1:
        return [
            (date.fromisoformat(p["start"]), date.fromisoformat(p["end"])) for p in node.periods
        ]
    if node.planned_start and node.planned_end:
        return [(node.planned_start, node.planned_end)]
    return []


def repeated(node: Scheduled) -> bool:
    return bool(node.periods and len(node.periods) > 1)


def normalize(periods: list[Period]) -> list[Period]:
    """Trie les périodes ; lève ValueError si l'une finit avant de commencer ou si deux se
    chevauchent."""
    ordered = sorted(periods)
    for start, end in ordered:
        if end < start:
            raise ValueError("La date de fin doit suivre la date de début")
    for (_, end), (start, _) in zip(ordered, ordered[1:], strict=False):
        if start <= end:
            raise ValueError("Les périodes d'une activité répétée ne se chevauchent pas")
    return ordered


def set_periods(node: Scheduled, periods: list[Period]) -> None:
    """Enregistre les périodes (déjà normalisées) : une seule redevient une période ordinaire."""
    if len(periods) > 1:
        node.periods = [{"start": s.isoformat(), "end": e.isoformat()} for s, e in periods]
        node.planned_start, node.planned_end = periods[0][0], periods[-1][1]
        return
    node.periods = None
    node.planned_start, node.planned_end = periods[0] if periods else (None, None)


def current_or_next(node: Scheduled, today: date) -> Period | None:
    """Occurrence en cours aujourd'hui, sinon la prochaine, sinon la dernière."""
    periods = occurrences(node)
    for start, end in periods:
        if end >= today:
            return start, end
    return periods[-1] if periods else None

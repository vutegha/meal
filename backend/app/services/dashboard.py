"""Tableau de bord de l'organisation : chiffres de tous les projets, filtrés par période,
zone, lieu, projet et type de bénéficiaires."""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from app.models import ExecutionStatus, Project, ProjectStatus
from app.schemas.dashboard import (
    Beneficiary,
    Breakdown,
    DashboardOptions,
    DashboardProject,
    OrgDashboard,
    People,
    Spending,
)

CATEGORIES = ("women", "men", "girls", "boys")
# Dans une vue restreinte à un lieu ou à un type de bénéficiaires, un effectif de 1 à 4 peut
# désigner des personnes reconnaissables (« 2 personnes handicapées à Kiwanja ») : il est caché.
SMALL_COUNT = 5


def _hidden(count: int) -> bool:
    return 0 < count < SMALL_COUNT


@dataclass
class Filters:
    year: int | None = None
    month: int | None = None
    zone: str = ""
    location: str = ""
    project_id: UUID | None = None
    beneficiary: Beneficiary | None = None

    def in_period(self, day: date) -> bool:
        return (self.year is None or day.year == self.year) and (
            self.month is None or day.month == self.month
        )


@dataclass
class ExpenseRow:
    """Dépenses d'un projet sur un mois (`spent_on` = premier jour du mois)."""

    project_id: UUID
    amount: Decimal
    spent_on: date


@dataclass
class RunGroup:
    """Exécutions regroupées par la base : même projet, mois, lieu et statut.

    `start_date` est le premier jour du mois et `participants` la somme des effectifs. Le tableau
    de bord n'a jamais besoin des exécutions une à une, et une organisation en saisit des milliers.
    """

    project_id: UUID
    start_date: date
    location: str
    status: ExecutionStatus
    count: int
    participants: dict[str, int]


def _people(execution: RunGroup, beneficiary: Beneficiary | None) -> int:
    counts = execution.participants or {}
    if beneficiary:
        return int(counts.get(beneficiary, 0))
    return sum(int(counts.get(c, 0)) for c in CATEGORIES)


def _location(execution: RunGroup) -> str:
    return execution.location.strip() or "—"


def _zone(execution: RunGroup, project: Project) -> str:
    """Zone d'une exécution : celle du projet que son lieu nomme, ou la zone unique du projet.

    Un projet couvre souvent plusieurs zones ; compter chaque exécution dans toutes faisait
    gonfler chaque zone jusqu'au total du projet. Sans correspondance : « — »."""
    zones = [z.strip() for z in project.zones if z.strip()]
    place = execution.location.strip().casefold()
    for zone in zones:
        if place and (zone.casefold() == place or zone.casefold() in place):
            return zone
    return zones[0] if len(zones) == 1 else "—"


def kept_projects(projects: list[Project], filters: Filters) -> list[Project]:
    """Projets retenus par les filtres de projet et de zone."""
    return [
        p
        for p in projects
        if (filters.project_id is None or p.id == filters.project_id)
        and (not filters.zone or filters.zone in [z.strip() for z in p.zones])
    ]


def place_matches(location: str, project: Project, filters: Filters) -> bool:
    """Lieu et zone d'une exécution (ou d'une réponse) au regard des filtres."""
    probe = RunGroup(
        project_id=project.id,
        start_date=date.min,
        location=location or "",
        status=ExecutionStatus.COMPLETED,
        count=0,
        participants={},
    )
    return (not filters.zone or _zone(probe, project) == filters.zone) and (
        not filters.location or _location(probe) == filters.location
    )


def build_dashboard(
    projects: list[Project],
    executions: list[RunGroup],
    expenses: list[ExpenseRow],
    filters: Filters,
    years: set[int],
    locations: set[str],
) -> OrgDashboard:
    """`executions` est déjà restreint au type de bénéficiaires du filtre ; `years` et
    `locations` couvrent toutes les exécutions et dépenses (choix des filtres)."""
    options = DashboardOptions(
        years=sorted(years | {x.spent_on.year for x in expenses}, reverse=True),
        zones=sorted({z.strip() for p in projects for z in p.zones if z.strip()}),
        locations=sorted({loc.strip() for loc in locations if loc.strip()}),
        projects=[
            DashboardProject(id=p.id, code=p.code, title=p.title)
            for p in sorted(projects, key=lambda p: p.code)
        ],
    )

    kept = kept_projects(projects, filters)
    by_id = {p.id: p for p in kept}
    selected = [
        e
        for e in executions
        if e.project_id in by_id
        and filters.in_period(e.start_date)
        and (not filters.zone or _zone(e, by_id[e.project_id]) == filters.zone)
        and (not filters.location or _location(e) == filters.location)
        and (not filters.beneficiary or _people(e, filters.beneficiary) > 0)
    ]

    people = People()
    for e in selected:
        counts = e.participants or {}
        for category in (*CATEGORIES, "with_disability"):
            setattr(people, category, getattr(people, category) + int(counts.get(category, 0)))
    people.total = (
        getattr(people, filters.beneficiary)
        if filters.beneficiary
        else sum(getattr(people, c) for c in CATEGORIES)
    )

    def breakdown(
        key_of: Callable[[RunGroup], list[str]], label_of: Callable[[str], str]
    ) -> list[Breakdown]:
        rows: dict[str, Breakdown] = {}
        for e in selected:
            for key in key_of(e):
                row = rows.setdefault(key, Breakdown(key=key, label=label_of(key)))
                row.executions += e.count
                row.people += _people(e, filters.beneficiary)
        return list(rows.values())

    by_month = sorted(
        breakdown(lambda e: [e.start_date.strftime("%Y-%m")], lambda k: k), key=lambda r: r.key
    )
    by_location = sorted(
        breakdown(lambda e: [_location(e)], lambda k: k), key=lambda r: (-r.people, r.label)
    )
    by_zone = sorted(
        breakdown(
            lambda e: [_zone(e, by_id[e.project_id])],
            lambda k: k,
        ),
        key=lambda r: (-r.people, r.label),
    )
    by_project = sorted(
        breakdown(
            lambda e: [str(e.project_id)],
            lambda k: f"{by_id[UUID(k)].code} {by_id[UUID(k)].title}".strip(),
        ),
        key=lambda r: (-r.people, r.label),
    )

    # Les montants restent dans la devise de chaque projet : pas d'addition entre devises.
    spending: dict[str, Decimal] = defaultdict(Decimal)
    # Une dépense n'a pas de lieu : avec un filtre de zone, seuls comptent les projets qui
    # n'ont que cette zone.
    if not filters.location and not filters.beneficiary:
        for x in expenses:
            project = by_id.get(x.project_id)
            if (
                project
                and filters.in_period(x.spent_on)
                and (
                    not filters.zone
                    or [z.strip() for z in project.zones if z.strip()] == [filters.zone]
                )
            ):
                spending[by_id[x.project_id].currency] += x.amount

    if filters.location or filters.beneficiary:
        for row in (*by_month, *by_location, *by_zone, *by_project):
            if _hidden(row.people):
                row.people, row.masked = 0, True
        for category in (*CATEGORIES, "with_disability", "total"):
            if _hidden(getattr(people, category)):
                setattr(people, category, 0)
                people.masked.append(category)

    return OrgDashboard(
        options=options,
        projects=len(kept),
        active_projects=sum(
            p.status == ProjectStatus.ACTIVE and p.archived_at is None for p in kept
        ),
        executions=sum(e.count for e in selected),
        completed_executions=sum(
            e.count for e in selected if e.status == ExecutionStatus.COMPLETED
        ),
        people=people,
        spending=[Spending(currency=c, amount=a) for c, a in sorted(spending.items())],
        by_month=by_month,
        by_location=by_location,
        by_zone=by_zone,
        by_project=by_project,
    )

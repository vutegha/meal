from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Beneficiary = Literal["women", "men", "girls", "boys", "with_disability"]


class DashboardProject(BaseModel):
    id: UUID
    code: str
    title: str


class DashboardOptions(BaseModel):
    years: list[int]
    zones: list[str]
    locations: list[str]
    projects: list[DashboardProject]


class People(BaseModel):
    women: int = 0
    men: int = 0
    girls: int = 0
    boys: int = 0
    with_disability: int = 0
    total: int = 0
    # Effectifs de 1 à 4 cachés (remis à 0) dans une vue restreinte : voir services/dashboard.py.
    masked: list[str] = Field(default_factory=list)


class Breakdown(BaseModel):
    """Une ligne de ventilation : un mois, un lieu, une zone ou un projet."""

    key: str
    label: str
    executions: int = 0
    people: int = 0
    # Effectif de 1 à 4 caché (people vaut alors 0).
    masked: bool = False


class Spending(BaseModel):
    currency: str
    amount: Decimal


class ProjectIndicators(BaseModel):
    """État des indicateurs d'un projet, comparés à l'attendu à date."""

    project_id: UUID
    code: str
    title: str
    on_track: int = 0
    watch: int = 0
    late: int = 0
    no_data: int = 0
    not_due: int = 0


class LateIndicator(BaseModel):
    project_id: UUID
    project_code: str
    indicator_id: UUID
    code: str
    name: str
    unit: str
    achieved: Decimal | None = None
    expected: Decimal | None = None
    target: Decimal | None = None
    status: str


class CommonMember(BaseModel):
    """Part d'un projet dans un indicateur commun, exprimée dans l'unité de l'indicateur commun."""

    project_id: UUID
    project_code: str
    indicator_id: UUID
    unit: str
    target: Decimal | None = None
    achieved: Decimal | None = None
    achievement_rate: float | None = None
    status: str = "not_due"


class CommonBreakdown(BaseModel):
    """Désagrégation additionnée sur tous les projets (une dimension à la fois)."""

    dimension: str
    category: str
    value: Decimal


class CommonIndicator(BaseModel):
    """Indicateur commun de l'organisation : même code dans plusieurs projets.

    `mode` dit comment le total est calculé : `sum` additionne les projets (après conversion
    d'unités), `pooled` recalcule un pourcentage sur tous les numérateurs et dénominateurs,
    `none` ne donne pas de total (moyennes, dernière valeur, agrégations mélangées) : les
    projets sont alors comparés côte à côte."""

    common_code: str
    name: str
    unit: str
    projects: list[str]
    target: Decimal | None = None
    achieved: Decimal | None = None
    achievement_rate: float | None = None
    # Faux quand aucun total n'a de sens : chaque projet est montré sans total.
    additive: bool = True
    mode: Literal["sum", "pooled", "none"] = "sum"
    # Vrai quand au moins un projet suit l'indicateur dans une autre unité, convertie.
    converted: bool = False
    members: list[CommonMember] = []
    breakdown: list[CommonBreakdown] = []


class MapPoint(BaseModel):
    """Lieu arrondi à environ 1 km : nombre d'exécutions ou de réponses, jamais de personnes."""

    latitude: float
    longitude: float
    kind: Literal["execution", "response"]
    count: int
    label: str = ""


class OrgDashboard(BaseModel):
    options: DashboardOptions
    projects: int
    active_projects: int
    executions: int
    completed_executions: int
    people: People
    spending: list[Spending]
    by_month: list[Breakdown]
    by_location: list[Breakdown]
    by_zone: list[Breakdown]
    by_project: list[Breakdown]
    # Personnes uniques : codes distincts des listes de présence (participations comptées à part).
    unique_people: int | None = None
    unique_masked: bool = False
    listed_participations: int = 0
    indicators: list[ProjectIndicators] = []
    late_indicators: list[LateIndicator] = []
    common_indicators: list[CommonIndicator] = []
    points: list[MapPoint] = []


class DashboardSummary(BaseModel):
    """Quelques phrases tirées des chiffres du tableau de bord (proposition de l'IA)."""

    highlights: list[str]
    concerns: list[str]

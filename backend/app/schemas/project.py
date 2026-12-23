from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models import Aggregation, NodeLevel, ProjectStatus, TaskStatus


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def _check_ratio(body: Any) -> None:
    """Numérateur et dénominateur vont ensemble ; la valeur devient leur pourcentage."""
    if (body.numerator is None) != (body.denominator is None):
        raise ValueError("Indiquez le numérateur et le dénominateur")
    if body.numerator is not None and body.denominator:
        body.value = (body.numerator * 100 / body.denominator).quantize(Decimal("0.01"))


def _fill_value(data: Any) -> Any:
    """Un pourcentage peut n'arriver qu'avec son numérateur et son dénominateur."""
    if isinstance(data, dict) and data.get("value") is None:
        num, den = data.get("numerator"), data.get("denominator")
        if num is not None and den not in (None, 0, "0"):
            return {**data, "value": 0}
    return data


def _check_dates(start: date | None, end: date | None) -> None:
    if start and end and end < start:
        raise ValueError("La date de fin doit suivre la date de début")


# --- Projets ---------------------------------------------------------------


class ExchangeRate(BaseModel):
    """1 unité de `currency` vaut `rate` unités de la devise du projet, à partir de `valid_from`."""

    currency: str = Field(pattern="^[A-Z]{3}$")
    rate: Decimal = Field(gt=0, max_digits=18, decimal_places=6)
    valid_from: date


class ProjectIn(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    title: str = Field(min_length=2, max_length=300)
    description: str = ""
    donor: str = Field(default="", max_length=200)
    start_date: date | None = None
    end_date: date | None = None
    currency: str = Field(default="USD", pattern="^[A-Z]{3}$")
    language: str = Field(default="fr", pattern="^(fr|en)$")
    status: ProjectStatus = ProjectStatus.DRAFT
    zones: list[str] = []
    target_groups: list[str] = []

    @model_validator(mode="after")
    def dates(self) -> Self:
        _check_dates(self.start_date, self.end_date)
        return self


class ProjectUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=40)
    title: str | None = Field(default=None, min_length=2, max_length=300)
    description: str | None = None
    donor: str | None = Field(default=None, max_length=200)
    start_date: date | None = None
    end_date: date | None = None
    currency: str | None = Field(default=None, pattern="^[A-Z]{3}$")
    language: str | None = Field(default=None, pattern="^(fr|en)$")
    status: ProjectStatus | None = None
    zones: list[str] | None = None
    target_groups: list[str] | None = None


class ReportingDeadline(BaseModel):
    """Échéance d'un rapport au bailleur : période couverte et date limite d'envoi."""

    kind: Literal["monthly", "quarterly", "annual", "donor"] = "quarterly"
    period_start: date
    period_end: date
    due_date: date
    label: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def dates(self) -> Self:
        _check_dates(self.period_start, self.period_end)
        if self.due_date < self.period_start:
            raise ValueError("La date limite doit suivre le début de la période")
        return self


class ProjectOut(ORMModel):
    id: UUID
    code: str
    title: str
    description: str
    donor: str
    start_date: date | None
    end_date: date | None
    currency: str
    language: str
    status: ProjectStatus
    zones: list[str]
    target_groups: list[str]
    exchange_rates: list[ExchangeRate] = []
    reporting_schedule: list[ReportingDeadline] = []
    created_at: datetime
    # Chronogramme validé : Trasséo a proposé le plan de suivi-évaluation.
    schedule_validated_at: datetime | None = None
    # Archivé : lecture seule, hors des listes par défaut. Désarchivable.
    archived_at: datetime | None = None


# --- Cadre logique --------------------------------------------------------


class SchedulePeriod(BaseModel):
    """Une occurrence d'une activité répétée."""

    start: date
    end: date

    @model_validator(mode="after")
    def dates(self) -> Self:
        _check_dates(self.start, self.end)
        return self


def _periods_or_empty(value: Any) -> Any:
    return value or []


class NodeIn(BaseModel):
    parent_id: UUID | None = None
    level: NodeLevel
    code: str = Field(default="", max_length=40)
    title: str = Field(min_length=1)
    description: str = ""
    assumptions: str = ""
    position: int | None = None
    planned_start: date | None = None
    planned_end: date | None = None
    responsible_id: UUID | None = None

    @model_validator(mode="after")
    def dates(self) -> Self:
        _check_dates(self.planned_start, self.planned_end)
        return self


# Heures déclarées pour une tâche ou une activité : au plus 999 h.
HOURS_MAX = 999


class NodeUpdate(BaseModel):
    code: str | None = Field(default=None, max_length=40)
    title: str | None = Field(default=None, min_length=1)
    description: str | None = None
    assumptions: str | None = None
    position: int | None = None
    # Envoyer null retire l'activité du chronogramme.
    planned_start: date | None = None
    planned_end: date | None = None
    # Activité répétée : toutes ses périodes (remplace planned_start/planned_end). Une liste
    # d'une seule période en fait une activité ordinaire.
    periods: list[SchedulePeriod] | None = Field(default=None, max_length=60)
    # Envoyer null retire le responsable.
    responsible_id: UUID | None = None
    status: TaskStatus | None = None
    actual_end: date | None = None
    # Heures de travail déclarées en terminant l'activité (timesheet).
    hours_spent: float | None = Field(default=None, gt=0, le=HOURS_MAX)

    @model_validator(mode="after")
    def dates(self) -> Self:
        _check_dates(self.planned_start, self.planned_end)
        return self


class NodeOut(ORMModel):
    id: UUID
    parent_id: UUID | None
    level: NodeLevel
    code: str
    title: str
    description: str
    assumptions: str
    position: int
    planned_start: date | None
    planned_end: date | None
    # Occurrences d'une activité répétée ; vide pour une activité à une seule période.
    periods: list[SchedulePeriod] = []
    responsible_id: UUID | None = None
    status: TaskStatus = TaskStatus.TODO
    actual_end: date | None = None
    actual_start: date | None = None
    hours_spent: float | None = None

    _periods = field_validator("periods", mode="before")(_periods_or_empty)


class NodeTree(NodeOut):
    children: list["NodeTree"] = []


class ProgressIn(BaseModel):
    """Avancement d'une activité, que son responsable peut tenir lui-même."""

    status: TaskStatus
    actual_end: date | None = None
    # Heures de travail déclarées en terminant l'activité (timesheet mensuel).
    hours_spent: float | None = Field(default=None, gt=0, le=HOURS_MAX)


class TeamMemberOut(BaseModel):
    user_id: UUID
    full_name: str
    role: str
    in_team: bool


class TeamOut(BaseModel):
    # Faux tant qu'aucune équipe n'est définie : tous les membres comptent.
    defined: bool
    members: list[TeamMemberOut]
    # Trasséo désigne seul un responsable 14 jours avant le début des activités qui n'en ont pas.
    auto_assign: bool = False


class TeamIn(BaseModel):
    user_ids: list[UUID] = Field(max_length=500)
    auto_assign: bool | None = None


class PlanItemOut(BaseModel):
    """Proposition de Trasséo pour une activité : dates et/ou responsable, avec les chiffres qui
    justifient le choix du responsable."""

    node_id: UUID
    code: str
    title: str
    level: str
    planned_start: date | None
    planned_end: date | None
    dates_proposed: bool
    responsible_id: UUID | None
    responsible_name: str
    responsible_proposed: bool
    overlapping: int
    overdue: int
    same_output: int
    executions: int


class AutoPlanOut(BaseModel):
    items: list[PlanItemOut]
    # Sans date de fin du projet, Trasséo ne peut pas proposer de dates.
    can_plan_dates: bool


class PlanChoice(BaseModel):
    node_id: UUID
    planned_start: date | None = None
    planned_end: date | None = None
    # Occurrences proposées pour une activité répétée (remplacent planned_start/planned_end).
    periods: list[SchedulePeriod] | None = Field(default=None, max_length=60)
    responsible_id: UUID | None = None
    # Problèmes qui motivent la proposition (overdue, duration…), gardés dans l'historique.
    reasons: list[str] = Field(default=[], max_length=10)


class AutoPlanIn(BaseModel):
    items: list[PlanChoice] = Field(min_length=1, max_length=1000)
    # « review » : propositions de « Évaluer le chronogramme » ; « auto_plan » sinon.
    source: Literal["review", "auto_plan"] = "auto_plan"


class ScheduleChangeOut(BaseModel):
    """Un changement de dates d'une activité au chronogramme."""

    id: UUID
    created_at: datetime
    source: str
    reasons: list[str]
    changed_by_name: str
    previous: list[SchedulePeriod]
    new: list[SchedulePeriod]


class AutoPlanResult(BaseModel):
    updated: int


# --- Budget -----------------------------------------------------------------


class BudgetLineIn(BaseModel):
    activity_id: UUID | None = None
    label: str = Field(min_length=1, max_length=300)
    category: str = Field(default="", max_length=100)
    donor_line_code: str = Field(default="", max_length=40)
    quantity: Decimal = Field(ge=0)
    unit: str = Field(default="", max_length=40)
    unit_cost: Decimal = Field(ge=0)
    frequency: Decimal = Field(default=Decimal(1), ge=0)
    is_estimate: bool = False


class BudgetLineUpdate(BaseModel):
    activity_id: UUID | None = None
    label: str | None = Field(default=None, min_length=1, max_length=300)
    category: str | None = Field(default=None, max_length=100)
    donor_line_code: str | None = Field(default=None, max_length=40)
    quantity: Decimal | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, max_length=40)
    unit_cost: Decimal | None = Field(default=None, ge=0)
    frequency: Decimal | None = Field(default=None, ge=0)
    is_estimate: bool | None = None


class BudgetLineOut(ORMModel):
    id: UUID
    activity_id: UUID | None
    label: str
    category: str
    donor_line_code: str
    quantity: Decimal
    unit: str
    unit_cost: Decimal
    frequency: Decimal
    is_estimate: bool
    planned: Decimal
    spent: Decimal = Decimal(0)


class ExpenseIn(BaseModel):
    # Montant dans `currency` (devise du projet si vide).
    amount: Decimal = Field(gt=0)
    spent_on: date
    reference: str = Field(default="", max_length=100)
    description: str = ""
    currency: str = Field(default="", pattern="^([A-Z]{3})?$")
    # Taux appliqué ; à défaut, celui du projet en vigueur à la date de la dépense.
    exchange_rate: Decimal | None = Field(default=None, gt=0)


class ExpenseOut(ORMModel):
    id: UUID
    budget_line_id: UUID
    # Montant dans la devise du projet.
    amount: Decimal
    spent_on: date
    reference: str
    description: str
    currency: str = ""
    original_amount: Decimal | None = None
    exchange_rate: Decimal | None = None


class ActivityBudget(BaseModel):
    activity_id: UUID | None
    code: str
    title: str
    planned: Decimal
    spent: Decimal
    execution_rate: float | None


class BudgetSummary(BaseModel):
    currency: str
    planned: Decimal
    spent: Decimal
    execution_rate: float | None
    over_budget_lines: int
    by_activity: list[ActivityBudget]


# --- Indicateurs -----------------------------------------------------------


class PeriodTarget(BaseModel):
    period_start: date
    period_end: date
    target: Decimal

    @model_validator(mode="after")
    def dates(self) -> Self:
        _check_dates(self.period_start, self.period_end)
        return self


# on_track : au moins 90 % de l'attendu à date ; watch : 70 à 90 % ; late : moins de 70 % ;
# no_data : quelque chose est attendu mais aucune valeur saisie ; not_due : rien d'attendu encore
# (pas de cible, projet sans dates ou pas commencé).
ProgressStatus = Literal["on_track", "watch", "late", "no_data", "not_due"]


class PeriodProgress(PeriodTarget):
    achieved: Decimal | None = None
    achievement_rate: float | None = None


def _sorted_targets(targets: list[PeriodTarget] | None) -> list[PeriodTarget] | None:
    if targets is None:
        return None
    targets = sorted(targets, key=lambda t: t.period_start)
    for previous, current in zip(targets, targets[1:], strict=False):
        if current.period_start <= previous.period_end:
            raise ValueError("Les périodes des cibles ne doivent pas se chevaucher")
    return targets


class FormRuleFilter(BaseModel):
    key: str = Field(pattern=r"^[a-z0-9_]{1,40}$")
    op: Literal["equals", "not_equals", "includes", "gt", "lt", "answered"] = "equals"
    value: str | float | bool | None = None


class FormRule(BaseModel):
    """Valeur d'un indicateur calculée depuis les réponses d'un formulaire du projet.

    - `count` : nombre de réponses (qui remplissent `where`, s'il est donné) ;
    - `sum` : somme d'une question nombre (`field`) sur ces réponses.

    `split_by` (question à choix ou oui/non) ventile la valeur dans la dimension `dimension`
    de l'indicateur (ex. question « sexe » → dimension « Sexe »). Les réponses rejetées à la
    revue ne comptent jamais ; `only_validated` écarte aussi celles encore à vérifier.
    """

    form_id: UUID
    mode: Literal["count", "sum"] = "count"
    field: str | None = Field(default=None, pattern=r"^[a-z0-9_]{1,40}$")
    where: list[FormRuleFilter] = Field(default_factory=list, max_length=5)
    split_by: str | None = Field(default=None, pattern=r"^[a-z0-9_]{1,40}$")
    dimension: str | None = Field(default=None, max_length=60)
    only_validated: bool = False

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.mode == "sum" and not self.field:
            raise ValueError("Choisissez la question à additionner")
        if bool(self.split_by) != bool(self.dimension):
            raise ValueError("La ventilation demande une question et une dimension")
        return self


class FormProposal(BaseModel):
    """Valeur proposée pour une période à partir du formulaire, à vérifier avant d'enregistrer."""

    form_id: UUID
    form_title: str
    value: Decimal
    breakdown: dict[str, dict[str, Decimal]] = {}
    submissions: int
    # Réponses comptées mais pas encore validées à la revue.
    pending: int
    source: str


Direction = Literal["increase", "decrease"]


def _common_code(value: str | None) -> str | None:
    """Code commun de l'organisation : majuscules, sans espaces autour."""
    return None if value is None else value.strip().upper()


class IndicatorIn(BaseModel):
    node_id: UUID
    code: str = Field(default="", max_length=40)
    name: str = Field(min_length=2)
    definition: str = ""
    unit: str = Field(default="", max_length=40)
    baseline: Decimal | None = None
    target: Decimal | None = None
    aggregation: Aggregation = Aggregation.SUM
    disaggregations: list[str] = []
    source_of_verification: str = ""
    collection_method: str = ""
    frequency: str = Field(default="", max_length=40)
    owner_id: UUID | None = None
    period_targets: list[PeriodTarget] = Field(default=[], max_length=60)
    form_rule: FormRule | None = None
    common_code: str = Field(default="", max_length=40)
    direction: Direction = "increase"
    calculation: str = Field(default="", max_length=4000)
    target_justification: str = Field(default="", max_length=4000)
    limitations: str = Field(default="", max_length=4000)
    baseline_date: date | None = None
    baseline_source: str = Field(default="", max_length=2000)

    _targets = field_validator("period_targets")(_sorted_targets)
    _common = field_validator("common_code")(_common_code)


class IndicatorUpdate(BaseModel):
    node_id: UUID | None = None
    code: str | None = Field(default=None, max_length=40)
    name: str | None = Field(default=None, min_length=2)
    definition: str | None = None
    unit: str | None = Field(default=None, max_length=40)
    baseline: Decimal | None = None
    target: Decimal | None = None
    aggregation: Aggregation | None = None
    disaggregations: list[str] | None = None
    source_of_verification: str | None = None
    collection_method: str | None = None
    frequency: str | None = Field(default=None, max_length=40)
    owner_id: UUID | None = None
    period_targets: list[PeriodTarget] | None = Field(default=None, max_length=60)
    form_rule: FormRule | None = None
    common_code: str | None = Field(default=None, max_length=40)
    direction: Direction | None = None
    calculation: str | None = Field(default=None, max_length=4000)
    target_justification: str | None = Field(default=None, max_length=4000)
    limitations: str | None = Field(default=None, max_length=4000)
    baseline_date: date | None = None
    baseline_source: str | None = Field(default=None, max_length=2000)

    _targets = field_validator("period_targets")(_sorted_targets)
    _common = field_validator("common_code")(_common_code)


class IndicatorOut(ORMModel):
    id: UUID
    node_id: UUID
    code: str
    name: str
    definition: str
    unit: str
    baseline: Decimal | None
    target: Decimal | None
    aggregation: Aggregation
    disaggregations: list[str]
    source_of_verification: str
    collection_method: str
    frequency: str
    owner_id: UUID | None
    form_rule: FormRule | None = None
    common_code: str = ""
    direction: Direction = "increase"
    calculation: str = ""
    target_justification: str = ""
    limitations: str = ""
    baseline_date: date | None = None
    baseline_source: str = ""
    achieved: Decimal | None = None
    achievement_rate: float | None = None
    # Cibles intermédiaires avec la valeur atteinte sur chaque période.
    period_targets: list[PeriodProgress] = []
    # Valeur attendue à la date du jour (cibles par période, sinon prorata de la durée du projet)
    # et état comparé à elle : voir services/projects.py::progress_status.
    expected_to_date: Decimal | None = None
    status: ProgressStatus = "not_due"


class IndicatorValueIn(BaseModel):
    period_start: date
    period_end: date
    value: Decimal
    disaggregation: dict[str, Any] = {}
    source: str = ""
    numerator: Decimal | None = Field(default=None, ge=0)
    denominator: Decimal | None = Field(default=None, gt=0)

    @model_validator(mode="before")
    @classmethod
    def ratio_only(cls, data: Any) -> Any:
        return _fill_value(data)

    @model_validator(mode="after")
    def dates(self) -> Self:
        _check_dates(self.period_start, self.period_end)
        _check_ratio(self)
        return self


class IndicatorEntryIn(BaseModel):
    """Valeur d'une période avec sa ventilation : {"Sexe": {"Femmes": 30, "Hommes": 20}}."""

    period_start: date
    period_end: date
    value: Decimal
    source: str = Field(default="", max_length=2000)
    breakdown: dict[str, dict[str, Decimal]] = Field(default_factory=dict, max_length=10)
    numerator: Decimal | None = Field(default=None, ge=0)
    denominator: Decimal | None = Field(default=None, gt=0)
    # Donné par l'application : renvoyer la même saisie ne crée pas de doublon.
    client_uuid: UUID | None = None

    @model_validator(mode="before")
    @classmethod
    def ratio_only(cls, data: Any) -> Any:
        return _fill_value(data)

    @model_validator(mode="after")
    def check(self) -> Self:
        _check_dates(self.period_start, self.period_end)
        _check_ratio(self)
        clean: dict[str, dict[str, Decimal]] = {}
        for dimension, categories in self.breakdown.items():
            dimension = dimension.strip()
            items = {c.strip(): v for c, v in categories.items() if c.strip()}
            if not dimension or not items:
                continue
            if len(items) > 30 or any(len(c) > 60 for c in items):
                raise ValueError(f"« {dimension} » : 30 catégories de 60 caractères au plus")
            if any(v < 0 for v in items.values()):
                raise ValueError(f"« {dimension} » : valeurs négatives refusées")
            clean[dimension] = items
        self.breakdown = clean
        return self


class IndicatorValueOut(ORMModel):
    id: UUID
    indicator_id: UUID
    period_start: date
    period_end: date
    value: Decimal
    disaggregation: dict[str, Any]
    source: str
    recorded_by: UUID | None
    numerator: Decimal | None = None
    denominator: Decimal | None = None


class LogframeCheck(BaseModel):
    """Contrôles de cohérence du cadre logique."""

    nodes_without_indicator: list[NodeOut]
    indicators_without_source: list[IndicatorOut]
    activities_without_budget: list[NodeOut]


# --- Tableau de suivi des indicateurs (ITT) ---------------------------------

IttStep = Literal["month", "quarter", "year"]


class IttPeriod(BaseModel):
    start: date
    end: date
    label: str


class IttCell(BaseModel):
    target: Decimal | None = None
    actual: Decimal | None = None
    rate: float | None = None
    # Réalisé moins cible de la période (None sans cible ou sans valeur).
    gap: Decimal | None = None


class IttBreakdown(BaseModel):
    dimension: str
    category: str
    cells: list[Decimal | None]
    cumulative: Decimal | None = None


class IttRow(BaseModel):
    indicator_id: UUID
    code: str
    name: str
    level: NodeLevel
    node: str
    unit: str
    aggregation: Aggregation
    baseline: Decimal | None
    target: Decimal | None
    cells: list[IttCell]
    cumulative: Decimal | None = None
    rate: float | None = None
    expected_to_date: Decimal | None = None
    status: ProgressStatus = "not_due"
    breakdown: list[IttBreakdown] = []
    # Ventilations prévues sans aucune valeur saisie : signalées au lecteur.
    missing_breakdown: list[str] = []


class IttOut(BaseModel):
    step: IttStep
    periods: list[IttPeriod]
    rows: list[IttRow]
    # Périodes coupées au-delà de MAX_PERIODS colonnes.
    truncated: bool = False

"""Plan de suivi-évaluation : API et sortie structurée demandée au modèle."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.project import SchedulePeriod

MilestoneKind = Literal[
    "baseline",
    "collection",
    "review",
    "activity_check",
    "data_quality",
    "evaluation",
    "report",
    "learning",
    "other",
]


class PlanIndicator(BaseModel):
    """Comment un indicateur est suivi : source, méthode, fréquence, responsable de la collecte."""

    indicator_id: UUID
    code: str = Field(default="", max_length=40)
    name: str = Field(default="", max_length=2000)
    level: str = Field(default="", max_length=20)
    unit: str = Field(default="", max_length=40)
    baseline: str = Field(default="", max_length=40)
    target: str = Field(default="", max_length=40)
    source: str = Field(default="", max_length=2000)
    method: str = Field(default="", max_length=2000)
    frequency: str = Field(default="", max_length=40)
    responsible: str = Field(default="", max_length=200)
    responsible_id: UUID | None = None
    tools: str = Field(default="", max_length=2000)
    disaggregations: list[str] = Field(default_factory=list, max_length=20)


class PlanMilestone(BaseModel):
    """Un moment du suivi-évaluation : collecte, revue, évaluation, rapport, atelier."""

    key: str = Field(max_length=80)
    kind: MilestoneKind = "other"
    title: str = Field(min_length=1, max_length=300)
    date: date
    responsible: str = Field(default="", max_length=200)
    activity_id: UUID | None = None


class PlanSection(BaseModel):
    key: str = Field(max_length=60)
    title: str = Field(max_length=200)
    content: str = Field(default="", max_length=50_000)


class MealPlanUpdate(BaseModel):
    indicators: list[PlanIndicator] = Field(max_length=500)
    calendar: list[PlanMilestone] = Field(max_length=500)
    sections: list[PlanSection] = Field(max_length=30)


class CompleteIn(BaseModel):
    instructions: str = Field(
        default="", max_length=2000, description="Consignes de la personne pour la proposition"
    )


class MealPlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    status: Literal["draft", "approved"]
    version: int
    indicators: list[PlanIndicator]
    calendar: list[PlanMilestone]
    sections: list[PlanSection]
    missing_information: list[str]
    completed_by_traceo_at: datetime | None
    approved_at: datetime | None
    approved_by_name: str | None = None
    updated_at: datetime


class ScheduleValidationOut(BaseModel):
    schedule_validated_at: datetime | None
    schedule_validated_by_name: str | None = None
    # Vrai quand la validation vient de faire proposer un plan de suivi-évaluation.
    plan_proposed: bool = False
    plan_id: UUID | None = None


class ApproveOut(BaseModel):
    plan: MealPlanOut
    # Fiches d'indicateurs complétées avec le plan (source, méthode, fréquence, responsable).
    indicators_updated: int


# --- Sortie structurée demandée au modèle ------------------------------------------
# Tous les champs sont obligatoires : c'est ce que les sorties structurées demandent.


class DraftIndicator(BaseModel):
    ref: str = Field(description="Référence de l'indicateur, telle que donnée (I1, I2…)")
    source: str = Field(description="Source de vérification proposée")
    method: str = Field(description="Méthode et outil de collecte proposés")
    frequency: str = Field(description="Fréquence de collecte, en quelques mots")
    responsible: str = Field(description="Fonction responsable de la collecte (pas de nom)")
    tools: str = Field(description="Outils ou supports de collecte (fiche, enquête, registre)")


class DraftMilestone(BaseModel):
    kind: MilestoneKind
    title: str = Field(description="Intitulé court du moment de suivi-évaluation")
    date: str = Field(description="Date prévue AAAA-MM-JJ, dans la période du projet")
    responsible: str = Field(description="Fonction responsable (pas de nom)")


class DraftPlanSection(BaseModel):
    key: str = Field(description="Clé de la partie, telle que donnée dans la demande")
    content: str = Field(description="Contenu de la partie en Markdown simple")


class MealPlanDraft(BaseModel):
    sections: list[DraftPlanSection]
    indicators: list[DraftIndicator]
    extra_milestones: list[DraftMilestone] = Field(
        description="Moments de suivi utiles qui manquent au calendrier fourni (10 au plus)"
    )
    missing_information: list[str] = Field(
        description="Informations nécessaires au plan mais absentes des sources"
    )


# --- Évaluation du chronogramme ------------------------------------------------------


class ScheduleReviewItem(BaseModel):
    node_id: UUID
    code: str
    title: str
    level: str
    parent_code: str
    parent_title: str
    current_start: date | None
    current_end: date | None
    proposed_start: date | None
    proposed_end: date | None
    # Problèmes repérés : missing, outside_project, whole_project, outside_parent, order,
    # too_short.
    issues: list[str]
    changed: bool
    # Activité commencée ou terminée : jamais déplacée.
    fixed: bool
    # Durée attendue d'après le budget ou le type d'activité (app/services/activity_durations).
    # Pour une activité répétée : durée de chaque occurrence.
    expected: "ExpectedDuration | None" = None
    # Activité répétée : occurrences actuelles et proposées (vides pour une seule période).
    current_periods: list[SchedulePeriod] = []
    proposed_periods: list[SchedulePeriod] = []
    # Répétition repérée dans l'intitulé ou le budget (trimestrielle, « 3 fois »…).
    repetition: "Repetition | None" = None


class ExpectedDuration(BaseModel):
    days: int
    min_days: int
    max_days: int
    source: Literal["budget", "type", "default"]
    # training, workshop, survey, distribution, procurement, awareness, works, ou vide.
    type: str
    # Ligne de budget qui donne la durée.
    line: str
    sessions: int
    type_min: int | None = None
    type_max: int | None = None


class Repetition(BaseModel):
    count: int
    # Tous les N mois quand l'intitulé donne un rythme (trimestriel = 3), sinon null.
    every_months: int | None
    source: Literal["title", "budget"]
    line: str


class ScheduleReviewOut(BaseModel):
    items: list[ScheduleReviewItem]
    # Sans début ni fin du projet, Trasséo signale les problèmes sans proposer de dates.
    can_propose: bool
    window_start: date | None
    window_end: date | None
    project_start: date | None
    project_end: date | None


ScheduleReviewItem.model_rebuild()

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.i18n import LocalizedStr
from app.models import (
    FeedbackCategory,
    FeedbackChannel,
    FeedbackStatus,
    PeriodicKind,
    SmsDirection,
)
from app.schemas.report import ReportSource
from app.schemas.tor import DraftSection, TorSection

# --- Plaintes et retours ----------------------------------------------------------------


class FeedbackIn(BaseModel):
    received_on: date = Field(default_factory=date.today)
    channel: FeedbackChannel
    category: FeedbackCategory
    # Laissé vide, il est déduit de la catégorie (fraude, exploitation, sécurité).
    sensitive: bool | None = None
    description: str = Field(min_length=3, max_length=10_000)
    location: str = Field(default="", max_length=300)
    activity_id: UUID | None = None
    anonymous: bool = False
    contact: str = Field(default="", max_length=300)
    # Accord de la personne pour être contactée sur WhatsApp : "yes", "no" ou "" (pas demandé).
    whatsapp_consent: Literal["", "yes", "no"] = ""
    client_uuid: UUID | None = None


class FeedbackClassifyIn(BaseModel):
    description: str = Field(min_length=3, max_length=10_000)
    channel: FeedbackChannel | None = None


class FeedbackSuggestion(BaseModel):
    """Classement proposé par le modèle léger ; la personne qui saisit le valide."""

    category: FeedbackCategory
    sensitive: bool
    urgency: Literal["low", "normal", "high"]
    summary: str
    justification: str


class FeedbackSuggestionOut(FeedbackSuggestion):
    # Le modèle a refusé de lire le retour : traité comme sensible et urgent, à classer à la main.
    refused: bool = False


class TrendTheme(BaseModel):
    title: str
    summary: str
    references: list[str]
    locations: list[str]
    weak_signal: bool


class TrendLesson(BaseModel):
    title: str
    description: str
    recommendation: str


class FeedbackTrendsDraft(BaseModel):
    """Analyse proposée par le modèle léger, avant vérification des références."""

    overview: str
    themes: list[TrendTheme]
    lessons: list[TrendLesson]


class FeedbackTrendsIn(BaseModel):
    # Par défaut : les 90 derniers jours.
    period_start: date | None = None
    period_end: date | None = None

    @model_validator(mode="after")
    def _order(self) -> "FeedbackTrendsIn":
        if self.period_start and self.period_end and self.period_start > self.period_end:
            raise ValueError("La fin de la période précède son début")
        return self


class FeedbackTrendsOut(FeedbackTrendsDraft):
    job_id: UUID
    generated_at: datetime | None
    period_start: date
    period_end: date
    # Retours analysés (non sensibles) et retours sensibles seulement comptés.
    analysed: int
    sensitive: int


class FeedbackUpdate(BaseModel):
    received_on: date | None = None
    channel: FeedbackChannel | None = None
    category: FeedbackCategory | None = None
    sensitive: bool | None = None
    description: str | None = Field(default=None, min_length=3, max_length=10_000)
    location: str | None = Field(default=None, max_length=300)
    activity_id: UUID | None = None
    anonymous: bool | None = None
    contact: str | None = Field(default=None, max_length=300)
    whatsapp_consent: Literal["", "yes", "no"] | None = None
    status: FeedbackStatus | None = None
    assigned_to: UUID | None = None
    response: str | None = Field(default=None, max_length=10_000)
    responded_on: date | None = None


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    reference: str
    received_on: date
    channel: FeedbackChannel
    category: FeedbackCategory
    sensitive: bool
    description: str
    location: str
    activity_id: UUID | None
    anonymous: bool
    contact: str
    whatsapp_consent: str = ""
    status: FeedbackStatus
    assigned_to: UUID | None
    response: str
    responded_on: date | None
    closed_on: date | None
    created_by: UUID | None
    client_uuid: UUID | None
    created_at: datetime
    updated_at: datetime
    due_on: date
    overdue: bool
    response_days: int | None
    # Tri automatique d'un retour reçu par SMS ou WhatsApp (proposition, pas une décision).
    ai_triage: dict[str, Any] | None = None
    # Contact connu et lisible par la personne connectée (la valeur est sur la fiche seulement).
    has_contact: bool = False
    # Échange par SMS avec la personne : nombre de messages, dernier message venu d'elle.
    sms_count: int = 0
    sms_awaiting_reply: bool = False


class FeedbackPage(BaseModel):
    """Une page du registre. Le contact n'y figure pas : il se lit sur la fiche (journalisée)."""

    items: list[FeedbackOut]
    total: int
    limit: int
    offset: int


class FeedbackStats(BaseModel):
    total: int
    open: int
    overdue: int
    response_rate: float | None
    average_response_days: float | None
    by_status: dict[str, int]
    by_category: dict[str, int]
    by_channel: dict[str, int]
    # Entrées sensibles comptées ici mais masquées pour l'utilisateur courant.
    hidden_sensitive: int


class SmsSendIn(BaseModel):
    body: str = Field(min_length=1, max_length=640)
    # "auto" : canal par défaut de la plateforme (WhatsApp), repli SMS.
    channel: Literal["auto", "sms", "whatsapp"] = "auto"
    # Laissé vide : le contact enregistré sur le retour.
    to: str | None = Field(default=None, max_length=40)


class SmsSimulateIn(BaseModel):
    body: str = Field(min_length=1, max_length=640)
    channel: Literal["sms", "whatsapp"] = "sms"


class SmsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    feedback_id: UUID | None
    channel: Literal["sms", "whatsapp"]
    direction: SmsDirection
    phone: str
    body: str
    status: str
    provider: str
    error: LocalizedStr
    # Modèle WhatsApp approuvé utilisé (invitation à répondre hors de la fenêtre de 24 h).
    template: str = ""
    status_at: datetime | None = None
    sent_by: UUID | None
    created_at: datetime


class ChannelConfig(BaseModel):
    channel: Literal["sms", "whatsapp"]
    provider: str
    # Mode simulé : aucun message ne part réellement.
    simulated: bool
    # Problème de configuration à signaler (identifiants manquants, prestataire inconnu).
    error: LocalizedStr = ""


class SmsConfig(BaseModel):
    channels: list[ChannelConfig]
    sender: str
    inbound_enabled: bool
    # Canal choisi par défaut pour écrire à une personne (back-office) : whatsapp ou sms.
    default_channel: Literal["sms", "whatsapp"] = "whatsapp"


# --- Leçons apprises -----------------------------------------------------------------


def _clean_tags(tags: list[str]) -> list[str]:
    seen: list[str] = []
    for tag in tags:
        clean = " ".join(tag.strip().lower().split())[:40]
        if clean and clean not in seen:
            seen.append(clean)
    return seen[:10]


class LessonIn(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    description: str = Field(default="", max_length=10_000)
    recommendation: str = Field(default="", max_length=10_000)
    tags: list[str] = []
    activity_id: UUID | None = None
    source_report_id: UUID | None = None

    _tags = field_validator("tags")(_clean_tags)


class LessonUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=300)
    description: str | None = Field(default=None, max_length=10_000)
    recommendation: str | None = Field(default=None, max_length=10_000)
    tags: list[str] | None = None
    activity_id: UUID | None = None

    @field_validator("tags")
    @classmethod
    def _tags(cls, tags: list[str] | None) -> list[str] | None:
        return None if tags is None else _clean_tags(tags)


class LessonOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    project_code: str = ""
    title: str
    description: str
    recommendation: str
    tags: list[str]
    activity_id: UUID | None
    source_report_id: UUID | None
    created_by: UUID | None
    created_at: datetime


# --- Rapports périodiques -------------------------------------------------------------


class PeriodicIn(BaseModel):
    kind: PeriodicKind
    period_start: date
    period_end: date
    instructions: str = Field(default="", max_length=4000)
    # Modèle à suivre ; sinon celui du bailleur du projet ou de l'organisation.
    template_id: UUID | None = None

    @model_validator(mode="after")
    def _period(self) -> "PeriodicIn":
        if self.period_end < self.period_start:
            raise ValueError("La fin de la période précède son début")
        return self


class PeriodicSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: PeriodicKind
    period_start: date
    period_end: date
    title: str
    status: str
    version: int
    updated_at: datetime
    reviewed_at: datetime | None = None
    sent_at: datetime | None = None


class PeriodicOut(PeriodicSummary):
    project_id: UUID
    template_id: UUID | None = None
    sections: list[TorSection]
    sources: list[ReportSource]
    missing_information: list[str]
    instructions: str
    review_comment: str
    submitted_at: datetime | None
    approved_at: datetime | None
    created_at: datetime
    sent_version: int | None = None
    sent_to: str = ""
    sent_note: str = ""
    donor_feedback: str = ""
    donor_feedback_at: datetime | None = None


class PeriodicSend(BaseModel):
    to: str = Field(default="", max_length=300)
    note: str = Field(default="", max_length=2000)


class DonorFeedback(BaseModel):
    comment: str = Field(min_length=1, max_length=4000)


class PeriodicDraft(BaseModel):
    title: str = Field(description="Titre, ex. « Rapport trimestriel T1 2026 »")
    sections: list[DraftSection]
    missing_information: list[str]

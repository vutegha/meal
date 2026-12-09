"""Agrégation et redevabilité : rapports périodiques, plaintes et retours, leçons apprises."""

import enum
from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    event,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.crypto import phone_index
from app.core.db import Base, IdMixin, TimestampMixin
from app.models.report import ReportStatus
from app.models.types import EncryptedText


def _enum(cls: type[enum.Enum], name: str) -> Enum:
    return Enum(cls, name=name, values_callable=lambda e: [m.value for m in e])


# --- Rapports périodiques et bailleur ---------------------------------------------------


class PeriodicKind(enum.StrEnum):
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    ANNUAL = "annual"
    DONOR = "donor"


class PeriodicReport(IdMixin, TimestampMixin, Base):
    __tablename__ = "periodic_reports"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[PeriodicKind] = mapped_column(_enum(PeriodicKind, "periodic_kind"))
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    title: Mapped[str] = mapped_column(String(300))
    status: Mapped[ReportStatus] = mapped_column(
        _enum(ReportStatus, "report_status"), default=ReportStatus.DRAFT
    )
    # Mêmes conventions que les rapports narratifs : sections Markdown, renvois [S1]…
    sections: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    missing_information: Mapped[list[str]] = mapped_column(JSONB, default=list)
    instructions: Mapped[str] = mapped_column(Text, default="")
    version: Mapped[int] = mapped_column(default=1)
    review_comment: Mapped[str] = mapped_column(Text, default="")
    template_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("document_templates.id", ondelete="SET NULL"), index=True
    )
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    submitted_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Revue technique du chargé MEAL (chiffres, indicateurs, preuves) avant l'approbation.
    reviewed_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Envoi au bailleur : date, version envoyée, destinataire, note ; puis son retour.
    sent_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_version: Mapped[int | None]
    sent_to: Mapped[str] = mapped_column(String(300), default="", server_default="")
    sent_note: Mapped[str] = mapped_column(Text, default="", server_default="")
    donor_feedback: Mapped[str] = mapped_column(Text, default="", server_default="")
    donor_feedback_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class PeriodicReportVersion(IdMixin, TimestampMixin, Base):
    __tablename__ = "periodic_report_versions"
    __table_args__ = (UniqueConstraint("report_id", "version"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    report_id: Mapped[UUID] = mapped_column(
        ForeignKey("periodic_reports.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int]
    title: Mapped[str] = mapped_column(String(300))
    sections: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    note: Mapped[str] = mapped_column(String(200), default="")
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )


# --- Plaintes et retours communautaires -------------------------------------------------


class FeedbackChannel(enum.StrEnum):
    HOTLINE = "hotline"
    SUGGESTION_BOX = "suggestion_box"
    COMMUNITY_MEETING = "community_meeting"
    FIELD_VISIT = "field_visit"
    SMS = "sms"
    EMAIL = "email"
    OTHER = "other"


class FeedbackCategory(enum.StrEnum):
    INFORMATION = "information"
    SUGGESTION = "suggestion"
    APPRECIATION = "appreciation"
    COMPLAINT = "complaint"
    FRAUD = "fraud"
    SEXUAL_EXPLOITATION = "sexual_exploitation"
    SAFETY = "safety"
    OTHER = "other"


class FeedbackStatus(enum.StrEnum):
    RECEIVED = "received"
    IN_PROGRESS = "in_progress"
    RESPONDED = "responded"
    CLOSED = "closed"


class FeedbackEntry(IdMixin, TimestampMixin, Base):
    __tablename__ = "feedback_entries"
    __table_args__ = (
        UniqueConstraint("project_id", "reference"),
        # Registre d'un projet, le plus récent d'abord (pagination).
        Index("ix_feedback_entries_project_recent", "project_id", "received_on"),
        # Recherche d'une personne (page Données personnelles) et recherche dans le registre :
        # index trigrammes, utilisés par ILIKE '%…%'.
        Index(
            "ix_feedback_entries_description_trgm",
            "description",
            postgresql_using="gin",
            postgresql_ops={"description": "gin_trgm_ops"},
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    reference: Mapped[str] = mapped_column(String(20))
    received_on: Mapped[date] = mapped_column(Date)
    channel: Mapped[FeedbackChannel] = mapped_column(_enum(FeedbackChannel, "feedback_channel"))
    category: Mapped[FeedbackCategory] = mapped_column(_enum(FeedbackCategory, "feedback_category"))
    # Une entrée sensible (fraude, exploitation et abus sexuels, sécurité) n'est visible que
    # des responsables, de la personne qui l'a saisie et de celle qui la traite.
    sensitive: Mapped[bool] = mapped_column(default=False)
    description: Mapped[str] = mapped_column(Text)
    location: Mapped[str] = mapped_column(String(300), default="")
    activity_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("logframe_nodes.id", ondelete="SET NULL"), index=True
    )
    anonymous: Mapped[bool] = mapped_column(default=False)
    # Chiffré en base (nom, téléphone) : illisible dans une copie de la base ou une sauvegarde
    # volée. `contact_index` permet de retrouver un numéro sans le garder en clair.
    contact: Mapped[str] = mapped_column(EncryptedText, default="")
    contact_index: Mapped[str] = mapped_column(String(40), default="", index=True)
    # Accord de la personne pour recevoir des messages WhatsApp (règle de Meta pour tout
    # message dont elle n'est pas à l'origine) : "yes", "no" (elle a répondu STOP) ou "" (pas
    # demandé). Écrire en premier sur WhatsApp est un accord ; STOP le retire.
    whatsapp_consent: Mapped[str] = mapped_column(String(10), default="", server_default="")
    whatsapp_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[FeedbackStatus] = mapped_column(
        _enum(FeedbackStatus, "feedback_status"), default=FeedbackStatus.RECEIVED
    )
    assigned_to: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    response: Mapped[str] = mapped_column(Text, default="")
    responded_on: Mapped[date | None] = mapped_column(Date)
    closed_on: Mapped[date | None] = mapped_column(Date)
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    client_uuid: Mapped[UUID | None] = mapped_column(unique=True)
    # Tri automatique d'un retour reçu par SMS ou WhatsApp (app/services/triage.py) :
    # {category, sensitive, urgency, summary, justification, refused, prompt_version, at}.
    # Une proposition seulement : la catégorie n'est changée que par une personne.
    ai_triage: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # Contenu personnel effacé (délai de conservation ou demande d'effacement) ; la catégorie,
    # le statut et les dates restent pour les statistiques.
    anonymized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class SmsDirection(enum.StrEnum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"


class SmsMessage(IdMixin, TimestampMixin, Base):
    """SMS ou message WhatsApp échangé avec la personne à l'origine d'un retour.

    Un SMS reçu qu'aucun projet ne reconnaît reste sans organisation : invisible pour tous
    (Row Level Security), il n'est conservé que pour l'administrateur de la plateforme.
    """

    __tablename__ = "sms_messages"

    organization_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    # Supprimer un retour supprime ses SMS : ils contiennent des données personnelles.
    feedback_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("feedback_entries.id", ondelete="CASCADE"), index=True
    )
    # "sms" ou "whatsapp".
    channel: Mapped[str] = mapped_column(String(20), default="sms")
    direction: Mapped[SmsDirection] = mapped_column(_enum(SmsDirection, "sms_direction"))
    # Numéro de la personne (destinataire ou expéditeur), normalisé : « +243990000000 ».
    # Chiffré en base comme le contact des retours ; `phone_index` permet de le retrouver.
    phone: Mapped[str] = mapped_column(EncryptedText)
    phone_index: Mapped[str] = mapped_column(String(40), default="", index=True)
    body: Mapped[str] = mapped_column(Text)
    # Envoi : queued, pending (attend que la personne réponde sur WhatsApp), sent, delivered,
    # read, failed ; réception : received.
    status: Mapped[str] = mapped_column(String(20))
    # Modèle WhatsApp approuvé utilisé (hors de la fenêtre de 24 h), sinon vide.
    template: Mapped[str] = mapped_column(String(100), default="", server_default="")
    # Dernier changement de statut annoncé par le prestataire (remis, lu, échec).
    status_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    provider: Mapped[str] = mapped_column(String(30))
    provider_message_id: Mapped[str] = mapped_column(String(100), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    sent_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )


# --- Leçons apprises ----------------------------------------------------------------------


class Lesson(IdMixin, TimestampMixin, Base):
    __tablename__ = "lessons_learned"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    recommendation: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[list[str]] = mapped_column(JSONB, default=list)
    activity_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("logframe_nodes.id", ondelete="SET NULL"), index=True
    )
    source_report_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("narrative_reports.id", ondelete="SET NULL"), index=True
    )
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )


@event.listens_for(FeedbackEntry, "before_insert")
@event.listens_for(FeedbackEntry, "before_update")
def _index_contact(_: Any, __: Any, entry: FeedbackEntry) -> None:
    entry.contact_index = phone_index(entry.contact or "")


@event.listens_for(SmsMessage, "before_insert")
@event.listens_for(SmsMessage, "before_update")
def _index_phone(_: Any, __: Any, message: SmsMessage) -> None:
    message.phone_index = phone_index(message.phone or "")

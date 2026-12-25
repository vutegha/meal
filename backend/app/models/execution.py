"""Exécution des activités sur le terrain et preuves collectées."""

import enum
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, IdMixin, TimestampMixin


def _enum(cls: type[enum.Enum], name: str) -> Enum:
    return Enum(cls, name=name, values_callable=lambda e: [m.value for m in e])


class ExecutionStatus(enum.StrEnum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class EvidenceKind(enum.StrEnum):
    REPORT = "report"
    STUDY = "study"
    MINUTES = "minutes"
    ATTENDANCE = "attendance"
    PHOTO = "photo"
    AUDIO = "audio"
    VIDEO = "video"
    OTHER = "other"


# Documents attendus après une activité, dans l'ordre d'affichage.
DocumentKey = Literal[
    "activity_report", "study_report", "progress_report", "minutes", "attendance", "photos"
]
# Attendus par défaut : le rapport d'activité et le rapport de déroulement.
DEFAULT_DOCUMENTS: tuple[DocumentKey, ...] = ("activity_report", "progress_report")


class ActivityExecution(IdMixin, TimestampMixin, Base):
    __tablename__ = "activity_executions"
    # Liste d'un projet, la plus récente d'abord (pagination).
    __table_args__ = (
        Index("ix_activity_executions_project_recent", "project_id", "start_date", "created_at"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    activity_id: Mapped[UUID] = mapped_column(
        ForeignKey("logframe_nodes.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(300), default="")
    start_date: Mapped[date]
    end_date: Mapped[date | None]
    location: Mapped[str] = mapped_column(String(300), default="")
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    # Participants désagrégés : women, men, girls, boys, with_disability.
    participants: Mapped[dict[str, int]] = mapped_column(JSONB, default=dict)
    notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[ExecutionStatus] = mapped_column(
        _enum(ExecutionStatus, "execution_status"), default=ExecutionStatus.IN_PROGRESS
    )
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # Identifiant créé par le client hors ligne : renvoyer deux fois la même saisie ne la
    # duplique pas.
    client_uuid: Mapped[UUID | None] = mapped_column(unique=True)
    # Documents attendus après l'activité (clés de services/expected_documents.py) : ce qui
    # manque reste signalé même quand l'activité est réalisée.
    expected_documents: Mapped[list[str]] = mapped_column(
        JSONB,
        default=lambda: list(DEFAULT_DOCUMENTS),
        server_default=text("""'["activity_report", "progress_report"]'::jsonb"""),
    )
    # Rapport d'activité relu et validé par le responsable de l'activité.
    report_validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    report_validated_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

    evidence: Mapped[list["Evidence"]] = relationship(
        back_populates="execution", cascade="all, delete-orphan", order_by="Evidence.created_at"
    )
    links: Mapped[list["ExecutionLink"]] = relationship(
        back_populates="execution",
        cascade="all, delete-orphan",
        order_by="ExecutionLink.created_at",
    )


class Evidence(IdMixin, TimestampMixin, Base):
    __tablename__ = "evidence"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    execution_id: Mapped[UUID] = mapped_column(
        ForeignKey("activity_executions.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[EvidenceKind] = mapped_column(_enum(EvidenceKind, "evidence_kind"))
    filename: Mapped[str] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(120))
    size_bytes: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(300))
    thumbnail_key: Mapped[str] = mapped_column(String(300), default="")
    caption: Mapped[str] = mapped_column(Text, default="")
    taken_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    # Photos de personnes : sans consentement, la photo reste dans le dossier mais n'est pas
    # reprise dans les rapports.
    consent_given: Mapped[bool] = mapped_column(default=False)
    # Preuve du consentement : comment il a été recueilli, par qui et quand.
    consent_method: Mapped[str] = mapped_column(String(20), default="", server_default="")
    consent_recorded_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    consent_recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Texte extrait des documents (comptes rendus, rapports) pour le rapport narratif.
    text: Mapped[str] = mapped_column(Text, default="")
    page_count: Mapped[int] = mapped_column(default=0)
    uploaded_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    client_uuid: Mapped[UUID | None] = mapped_column(unique=True)
    extra: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)

    execution: Mapped[ActivityExecution] = relationship(back_populates="evidence")


class ExecutionLink(IdMixin, TimestampMixin, Base):
    """Lien vers une source de vérification gardée hors de Trasséo : dossier Google Drive,
    album Google Photos, OneDrive, Dropbox, vidéo en ligne… Trasséo n'ouvre jamais le lien
    lui-même : il le garde et l'affiche, l'accès reste réglé par le service qui l'héberge."""

    __tablename__ = "execution_links"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    execution_id: Mapped[UUID] = mapped_column(
        ForeignKey("activity_executions.id", ondelete="CASCADE"), index=True
    )
    url: Mapped[str] = mapped_column(String(2000))
    label: Mapped[str] = mapped_column(String(300), default="")
    # Service reconnu d'après l'adresse : google_drive, google_photos, onedrive, dropbox,
    # youtube, kobo, other.
    kind: Mapped[str] = mapped_column(String(20), default="other")
    added_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

    execution: Mapped[ActivityExecution] = relationship(back_populates="links")


class Attendance(IdMixin, TimestampMixin, Base):
    """Liste de présence d'une exécution, sans nom : un identifiant pseudonymisé par participant
    (numéro de carte, code remis par l'organisation), sa catégorie et le handicap. Sert à compter
    les personnes uniques à côté des participations. La correspondance nom ↔ code reste hors de
    Trasséo."""

    __tablename__ = "execution_attendances"
    __table_args__ = (UniqueConstraint("execution_id", "participant_code"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    execution_id: Mapped[UUID] = mapped_column(
        ForeignKey("activity_executions.id", ondelete="CASCADE"), index=True
    )
    participant_code: Mapped[str] = mapped_column(String(40), index=True)
    # women, men, girls, boys (mêmes catégories que les effectifs de l'exécution).
    category: Mapped[str] = mapped_column(String(10))
    with_disability: Mapped[bool] = mapped_column(Boolean, default=False)

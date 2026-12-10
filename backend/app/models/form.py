"""Formulaires de collecte personnalisés (enquêtes, suivi post-distribution) et réponses."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin

# Brouillon (questions modifiables), publié (réponses acceptées), clos (lecture seule).
FORM_STATUSES = ("draft", "published", "closed")
FIELD_TYPES = (
    "text",
    "number",
    "integer",
    "select",
    "multiselect",
    "yesno",
    "date",
    "time",
    "geopoint",
    "note",
    "photo",
    "repeat",
)
REVIEW_STATUSES = ("pending", "validated", "rejected")


class CollectionForm(IdMixin, TimestampMixin, Base):
    __tablename__ = "collection_forms"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="draft")
    # [{"key", "label", "type", "required", "options": [...], "hint"}]
    fields: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    # Versions : la série de réponses continue quand les questions changent. Les questions des
    # versions précédentes sont gardées ici : [{"version", "fields", "changed_at"}].
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    previous_fields: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    activity_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("logframe_nodes.id", ondelete="SET NULL"), index=True
    )
    # Formulaire KoboToolbox d'origine : ses réponses peuvent être récupérées ici.
    kobo_asset_uid: Mapped[str] = mapped_column(String(40), default="", server_default="")
    kobo_pulled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )


class FormSubmission(IdMixin, TimestampMixin, Base):
    __tablename__ = "form_submissions"
    __table_args__ = (UniqueConstraint("client_uuid"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    form_id: Mapped[UUID] = mapped_column(
        ForeignKey("collection_forms.id", ondelete="CASCADE"), index=True
    )
    answers: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    form_version: Mapped[int] = mapped_column(default=1, server_default="1")
    location: Mapped[str] = mapped_column(String(300), default="")
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]
    # Date de la collecte sur le terrain (la réponse peut être envoyée plus tard).
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    client_uuid: Mapped[UUID | None]
    submitted_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # Revue de la réponse par le chargé MEAL : à vérifier, validée ou rejetée (avec motif).
    review_status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending"
    )
    review_comment: Mapped[str] = mapped_column(Text, default="", server_default="")
    reviewed_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Données personnelles effacées à l'échéance de conservation de l'espace.
    personal_purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FormPhoto(IdMixin, TimestampMixin, Base):
    """Photo prise pour une question « photo » d'un formulaire. Déposée avant la réponse (hors
    ligne, elle attend dans la file d'envoi), puis rattachée à celle-ci. EXIF retiré, visages
    floutés dans la vignette ; sans consentement, elle ne sort pas de Trasséo."""

    __tablename__ = "form_photos"
    __table_args__ = (UniqueConstraint("client_uuid"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    form_id: Mapped[UUID] = mapped_column(
        ForeignKey("collection_forms.id", ondelete="CASCADE"), index=True
    )
    submission_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("form_submissions.id", ondelete="CASCADE"), index=True
    )
    client_uuid: Mapped[UUID | None]
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(500))
    thumbnail_key: Mapped[str] = mapped_column(String(500), default="")
    faces: Mapped[int] = mapped_column(default=0)
    consent_given: Mapped[bool] = mapped_column(default=False)
    uploaded_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

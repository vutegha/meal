"""Termes de référence (TdR) d'une activité, avec leurs versions et leur circuit de validation."""

import enum
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin


class TorStatus(enum.StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"


class TermsOfReference(IdMixin, TimestampMixin, Base):
    __tablename__ = "terms_of_reference"
    # Un TdR par activité : on le révise au lieu d'en créer un second.
    __table_args__ = (UniqueConstraint("activity_id"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    activity_id: Mapped[UUID] = mapped_column(ForeignKey("logframe_nodes.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(300))
    status: Mapped[TorStatus] = mapped_column(
        Enum(TorStatus, name="tor_status", values_callable=lambda e: [m.value for m in e]),
        default=TorStatus.DRAFT,
    )
    # Liste ordonnée de {"key", "title", "content"} ; content est du Markdown simple.
    sections: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    missing_information: Mapped[list[str]] = mapped_column(JSONB, default=list)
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
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class TorVersion(IdMixin, TimestampMixin, Base):
    """Instantané d'un TdR à chaque modification, pour l'historique."""

    __tablename__ = "tor_versions"
    __table_args__ = (UniqueConstraint("tor_id", "version"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    tor_id: Mapped[UUID] = mapped_column(
        ForeignKey("terms_of_reference.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int]
    title: Mapped[str] = mapped_column(String(300))
    sections: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    note: Mapped[str] = mapped_column(String(200), default="")
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )


# Ce que Trasséo retient pour les prochains TdR de l'organisation.
KNOWLEDGE_KINDS = ("edit", "approved", "reference", "note")


class TorKnowledge(IdMixin, TimestampMixin, Base):
    """Élément appris par Trasséo pour rédiger les TdR d'une organisation.

    - `edit` : une section proposée par Trasséo puis améliorée (ou écrite) par l'équipe ;
      `before` garde la proposition, `content` le texte retenu par l'équipe.
    - `approved` : des TdR approuvés, gardés en entier comme exemple de l'organisation.
    - `reference` : un TdR existant téléversé (Word, PDF, texte), comme modèle (`use_as` =
      "model" : structure et style à suivre) ou comme contexte (`use_as` = "context").
    - `note` : une consigne écrite par l'équipe (« nos TdR citent toujours la politique PSEA »).

    Propre à l'organisation (RLS) : jamais utilisé pour une autre organisation. Seul le texte
    d'un document téléversé est gardé, pas le fichier.
    """

    __tablename__ = "tor_knowledge"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))
    use_as: Mapped[str] = mapped_column(String(20), default="context")
    title: Mapped[str] = mapped_column(String(300))
    section_key: Mapped[str] = mapped_column(String(60), default="")
    # Vide : vaut pour tous les projets ; sinon seulement pour les projets de ce bailleur.
    donor: Mapped[str] = mapped_column(String(200), default="")
    before: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(default=True)
    validated: Mapped[bool] = mapped_column(default=False)
    source_tor_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("terms_of_reference.id", ondelete="SET NULL"), index=True
    )
    source_project_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )
    template_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("document_templates.id", ondelete="SET NULL"), index=True
    )
    used_count: Mapped[int] = mapped_column(default=0)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

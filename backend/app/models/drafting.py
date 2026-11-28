"""Module « Rédaction de projets » : brouillons de notes conceptuelles et de propositions.

Module autonome (docs/prompt-redaction-projets.md, ADR 0004) : ses tables ne référencent
aucune table MEAL et aucune de ses routes n'écrit dans le cycle MEAL.
"""

import enum
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, IdMixin, TimestampMixin


def _enum(cls: type[enum.Enum], name: str) -> Enum:
    return Enum(cls, name=name, values_callable=lambda e: [m.value for m in e])


class DraftKind(enum.StrEnum):
    CONCEPT_NOTE = "concept_note"
    PROPOSAL = "proposal"


class DraftStatus(enum.StrEnum):
    IN_PROGRESS = "in_progress"
    ARCHIVED = "archived"


class SectionState(enum.StrEnum):
    # À rédiger : aucun texte retenu. Proposée : un texte de l'agent attend une décision.
    # Validée : le texte retenu a été accepté ou écrit par une personne.
    TO_WRITE = "to_write"
    PROPOSED = "proposed"
    VALIDATED = "validated"


class Draft(IdMixin, TimestampMixin, Base):
    __tablename__ = "drafts"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    kind: Mapped[DraftKind] = mapped_column(_enum(DraftKind, "draft_kind"))
    status: Mapped[DraftStatus] = mapped_column(
        _enum(DraftStatus, "draft_status"), default=DraftStatus.IN_PROGRESS
    )
    language: Mapped[str] = mapped_column(String(8), default="fr")
    donor: Mapped[str] = mapped_column(String(200), default="")
    call_reference: Mapped[str] = mapped_column(String(300), default="")
    zones: Mapped[list[str]] = mapped_column(JSONB, default=list)
    target_groups: Mapped[list[str]] = mapped_column(JSONB, default=list)
    budget_indicative: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    duration_months: Mapped[int | None]
    # L'idée de départ, dans les mots de l'utilisateur.
    idea: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    sections: Mapped[list["DraftSection"]] = relationship(
        back_populates="draft", cascade="all, delete-orphan", order_by="DraftSection.position"
    )


class DraftSection(IdMixin, TimestampMixin, Base):
    __tablename__ = "draft_sections"
    __table_args__ = (UniqueConstraint("draft_id", "key"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    draft_id: Mapped[UUID] = mapped_column(ForeignKey("drafts.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(200))
    guidance: Mapped[str] = mapped_column(Text, default="")
    position: Mapped[int] = mapped_column(default=0)
    state: Mapped[SectionState] = mapped_column(
        _enum(SectionState, "draft_section_state"), default=SectionState.TO_WRITE
    )
    # Texte retenu (Markdown simple) ; vide tant qu'aucun texte n'a été validé.
    content: Mapped[str] = mapped_column(Text, default="")
    # Proposition de l'agent en attente de décision : {content, to_verify, questions}.
    proposal: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    version: Mapped[int] = mapped_column(default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    draft: Mapped[Draft] = relationship(back_populates="sections")


class DraftSectionVersion(IdMixin, TimestampMixin, Base):
    """Chaque texte retenu pour une section, dans l'ordre : l'historique de ses versions."""

    __tablename__ = "draft_section_versions"
    __table_args__ = (UniqueConstraint("section_id", "version"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    section_id: Mapped[UUID] = mapped_column(
        ForeignKey("draft_sections.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int]
    content: Mapped[str] = mapped_column(Text)
    # « ai » : proposition de l'agent acceptée telle quelle ; « ai_edited » : acceptée après
    # retouche ; « human » : texte écrit par une personne.
    origin: Mapped[str] = mapped_column(String(20))
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

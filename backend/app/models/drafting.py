"""Rédaction de projets : brouillons de notes conceptuelles et de propositions, par sections.

Module indépendant du cycle MEAL : aucune de ces tables ne référence un projet, un cadre logique
ou un rapport. Chaque section garde son texte validé et l'historique de ses versions ; une version
proposée (par l'IA ou par une personne) n'entre dans le document qu'une fois acceptée.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, IdMixin, TimestampMixin

LANGUAGES = ("fr", "en")
# État d'une section : à rédiger, proposition en attente de validation, texte validé.
SECTION_STATUSES = ("todo", "proposed", "validated")
VERSION_ORIGINS = ("ai", "user")
# Une version remplacée par une autre avant d'avoir été validée n'est pas « écartée » : la
# différence servira à apprendre des corrections (une réécriture n'est pas un refus).
VERSION_STATES = ("proposed", "accepted", "rejected", "superseded")


class Draft(IdMixin, TimestampMixin, Base):
    __tablename__ = "drafts"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    donor: Mapped[str] = mapped_column(String(200), default="")
    language: Mapped[str] = mapped_column(String(5), default="fr")
    # Note de cadrage : l'idée, le problème, la zone, la durée, le budget indicatif.
    brief: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    sections: Mapped[list["DraftSection"]] = relationship(
        back_populates="draft",
        order_by="DraftSection.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class DraftSection(IdMixin, TimestampMixin, Base):
    __tablename__ = "draft_sections"
    __table_args__ = (UniqueConstraint("draft_id", "position"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    # Sans index propre : la contrainte d'unicité (draft_id, position) le fournit.
    draft_id: Mapped[UUID] = mapped_column(ForeignKey("drafts.id", ondelete="CASCADE"))
    position: Mapped[int]
    key: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(300))
    # Ce que la section doit contenir (gabarit), rappelé à la personne et à l'IA.
    guidance: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="todo")
    # Texte validé, en Markdown simple ; vide tant qu'aucune version n'a été acceptée.
    content: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    draft: Mapped[Draft] = relationship(back_populates="sections")


class DraftSectionVersion(IdMixin, TimestampMixin, Base):
    """Une version d'une section : proposée par l'IA ou écrite par une personne."""

    __tablename__ = "draft_section_versions"
    __table_args__ = (UniqueConstraint("section_id", "number"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    section_id: Mapped[UUID] = mapped_column(ForeignKey("draft_sections.id", ondelete="CASCADE"))
    number: Mapped[int]
    origin: Mapped[str] = mapped_column(String(10))
    state: Mapped[str] = mapped_column(String(20), default="proposed")
    content: Mapped[str] = mapped_column(Text)
    # Consigne donnée à l'IA pour cette version (vide pour un texte écrit à la main).
    instructions: Mapped[str] = mapped_column(Text, default="")
    # Ce que l'IA signale avec son texte : {"to_verify": [...], "questions": [...]}.
    notes: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

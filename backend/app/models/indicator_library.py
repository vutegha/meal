"""Indicateurs que l'organisation garde dans sa propre bibliothèque, à côté des standards."""

from uuid import UUID

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin


class OrgIndicator(IdMixin, TimestampMixin, Base):
    __tablename__ = "org_indicators"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    # Code commun : repris tel quel dans chaque projet, il permet l'agrégation du portefeuille.
    code: Mapped[str] = mapped_column(String(40))
    sector: Mapped[str] = mapped_column(String(40), default="")
    name: Mapped[str] = mapped_column(Text)
    definition: Mapped[str] = mapped_column(Text, default="")
    calculation: Mapped[str] = mapped_column(Text, default="")
    unit: Mapped[str] = mapped_column(String(40), default="")
    aggregation: Mapped[str] = mapped_column(String(20), default="sum")
    direction: Mapped[str] = mapped_column(String(20), default="increase")
    level: Mapped[str] = mapped_column(String(20), default="output")
    disaggregations: Mapped[list[str]] = mapped_column(JSONB, default=list)
    frequency: Mapped[str] = mapped_column(String(40), default="")
    source: Mapped[str] = mapped_column(String(300), default="")
    created_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

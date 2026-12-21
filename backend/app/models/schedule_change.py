"""Historique des changements de dates d'une activité au chronogramme.

Chaque reprogrammation garde l'ancienne et la nouvelle période (occurrences comprises), la
raison (activité en retard reprogrammée par Trasséo, durée irréaliste, saisie manuelle…) et son
auteur : on sait toujours ce qui était prévu au départ.
"""

from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin

# Origine du changement : « review » (proposition de Trasséo appliquée), « auto_plan »
# (dates proposées pour une activité qui n'en avait pas), « manual » (saisie, glisser-déposer).
SCHEDULE_CHANGE_SOURCES = ("review", "auto_plan", "manual")


class ScheduleChange(IdMixin, TimestampMixin, Base):
    __tablename__ = "schedule_changes"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    node_id: Mapped[UUID] = mapped_column(
        ForeignKey("logframe_nodes.id", ondelete="CASCADE"), index=True
    )
    previous_start: Mapped[date | None]
    previous_end: Mapped[date | None]
    previous_periods: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    new_start: Mapped[date | None]
    new_end: Mapped[date | None]
    new_periods: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    source: Mapped[str] = mapped_column(String(20), default="manual")
    # Problèmes qui ont motivé la proposition de Trasséo (overdue, duration…).
    reasons: Mapped[list[str]] = mapped_column(JSONB, default=list)
    changed_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

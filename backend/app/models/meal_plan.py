"""Plan de suivi-évaluation (plan MEAL) d'un projet.

Trasséo le propose une fois le chronogramme validé, à partir du cadre logique, des indicateurs,
des activités datées et des échéances de rapportage ; l'équipe le modifie puis le valide. Le plan
validé complète les fiches des indicateurs et sert de repère aux rapports périodiques.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin

MEAL_PLAN_STATUSES = ("draft", "approved")


class MealPlan(IdMixin, TimestampMixin, Base):
    __tablename__ = "meal_plans"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    # Un plan par projet : on le révise au lieu d'en créer un second.
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), unique=True
    )
    status: Mapped[str] = mapped_column(String(20), default="draft")
    version: Mapped[int] = mapped_column(default=1)
    # Une ligne par indicateur : {indicator_id, code, name, level, unit, baseline, target,
    # source, method, frequency, responsible, responsible_id, tools, disaggregations}.
    indicators: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    # Moments du suivi-évaluation : {key, kind, title, date, responsible, activity_id}.
    calendar: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    # Parties rédigées : {key, title, content} ; content est du Markdown simple.
    sections: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    missing_information: Mapped[list[str]] = mapped_column(JSONB, default=list)
    # Dernière proposition complétée par Trasséo (parties rédigées, sources, méthodes).
    completed_by_traceo_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    approved_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

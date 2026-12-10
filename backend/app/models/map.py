"""Cartes multicouches d'un projet, alimentées par les réponses aux formulaires.

Les limites administratives (zones de santé, territoires, groupements…) sont importées une fois
par l'organisation au format GeoJSON et servent de fond aux cartes de tous ses projets. Aucun
fond de carte externe n'est chargé : aucune position ne part vers un service tiers.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin


class MapBoundary(IdMixin, TimestampMixin, Base):
    """Jeu de limites (polygones nommés), simplifié à l'import."""

    __tablename__ = "map_boundaries"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    source: Mapped[str] = mapped_column(String(300), default="", server_default="")
    # [{"name": str, "geometry": {"type": "Polygon"|"MultiPolygon", "coordinates": ...}}]
    features: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    feature_count: Mapped[int] = mapped_column(default=0)
    # [ouest, sud, est, nord]
    bbox: Mapped[list[float]] = mapped_column(JSONB, default=list)
    created_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class ProjectMap(IdMixin, TimestampMixin, Base):
    """Carte enregistrée : couche de zones colorées par valeur et couches de points."""

    __tablename__ = "project_maps"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

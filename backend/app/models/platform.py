"""Réglages de la plateforme modifiables depuis le back-office (une ligne par sujet).

Les secrets (jetons, mots de passe) restent dans les variables d'environnement : seules des
valeurs sans danger sont gardées ici, par exemple le canal de messagerie par défaut ou le nom des
modèles WhatsApp. Hors RLS, comme `invoice_settings` : seule l'équipe de la plateforme y écrit.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin


class PlatformSetting(IdMixin, TimestampMixin, Base):
    __tablename__ = "platform_settings"

    # Sujet : "messaging"…
    key: Mapped[str] = mapped_column(String(50), unique=True)
    value: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )


class PlatformAuditLog(IdMixin, Base):
    """Journal du back-office : chaque geste de l'équipe de la plateforme (abonnements,
    paiements, factures, messagerie, demandes de services, site public, comptes).

    Distinct du journal de chaque organisation : les notes internes de l'équipe n'y sont pas
    visibles du client. Hors RLS : seule l'équipe de la plateforme le lit.
    """

    __tablename__ = "platform_audit_logs"
    __table_args__ = (Index("ix_platform_audit_logs_recent", "created_at"),)

    actor_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # Espace client concerné, s'il y en a un.
    organization_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(80))
    entity_type: Mapped[str] = mapped_column(String(80))
    entity_id: Mapped[UUID | None]
    data: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

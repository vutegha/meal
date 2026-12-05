"""Abonnement de chaque espace (compte individuel ou organisation) et paiements reçus.

La formule (`plan`) détermine le type de compte, les limites et les fonctions ouvertes : voir
`app/services/billing.py`. Un paiement en ligne passe par un prestataire (simulé pour l'instant) ;
un virement ou un envoi mobile money reste en attente jusqu'à sa confirmation par l'équipe de la
plateforme.
"""

import enum
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Numeric, Sequence, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin


class AccountType(enum.StrEnum):
    INDIVIDUAL = "individual"
    ORGANIZATION = "organization"


# Cycles de facturation : mensuel, annuel, ou à l'usage (crédits achetés à l'unité).
CYCLES = ("monthly", "annual", "usage")


class Subscription(IdMixin, TimestampMixin, Base):
    """Une ligne par espace. Hors RLS, comme `memberships` : `/auth/me` la lit pour chaque
    organisation de l'utilisateur sans en sélectionner une."""

    __tablename__ = "subscriptions"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), unique=True
    )
    plan: Mapped[str] = mapped_column(String(40))
    cycle: Mapped[str] = mapped_column(String(20))
    # trialing, active, canceled ; « expired » est calculé à la lecture (voir services/billing).
    status: Mapped[str] = mapped_column(String(20))
    trial_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Crédits restants des formules à l'usage : une génération IA consomme un crédit.
    credits: Mapped[int] = mapped_column(default=0)
    cancel_at_period_end: Mapped[bool] = mapped_column(default=False)
    # Options ajoutées à la formule, par identifiant : cycle, fin de période (ISO 8601) et arrêt
    # en fin de période. Sur cette ligne, et non dans une table à part, parce que `/auth/me` lit
    # les fonctions ouvertes de chaque espace sans en sélectionner un (voir services/billing).
    addons: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )


class PaymentStatus(enum.StrEnum):
    PENDING = "pending"  # virement ou mobile money annoncé, pas encore reçu
    PAID = "paid"
    CANCELED = "canceled"  # annulé avant d'être reçu
    FAILED = "failed"  # refusé par le prestataire
    REFUNDED = "refunded"


# Moyens de paiement : en ligne (prestataire), ou hors ligne, confirmés par la plateforme.
PAYMENT_METHODS = ("online", "mobile_money", "bank_transfer", "cash", "other")


# Numérotation continue des reçus, toutes organisations confondues.
RECEIPT_SEQUENCE = Sequence("payment_receipt_seq", metadata=Base.metadata)


class Payment(IdMixin, TimestampMixin, Base):
    __tablename__ = "payments"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    plan: Mapped[str] = mapped_column(String(40))
    # Option payée par ce paiement (voir `ADDONS`) ; vide pour le paiement d'une formule.
    addon: Mapped[str | None] = mapped_column(String(40))
    cycle: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3))
    credits: Mapped[int] = mapped_column(default=0)
    description: Mapped[str] = mapped_column(String(300))
    provider: Mapped[str] = mapped_column(String(40))
    reference: Mapped[str] = mapped_column(String(80))
    paid_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[str] = mapped_column(String(20), server_default=text("'paid'"))
    method: Mapped[str] = mapped_column(String(30), server_default=text("'online'"))
    # Numéro de reçu, attribué à l'encaissement : TR-2026-000042 (WM- avant décembre 2026).
    receipt_number: Mapped[str | None] = mapped_column(String(30), unique=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    note: Mapped[str] = mapped_column(String(500), server_default=text("''"))
    # Membre de l'équipe de la plateforme qui a confirmé, saisi ou remboursé le paiement.
    recorded_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

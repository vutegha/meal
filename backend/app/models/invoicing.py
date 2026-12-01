"""Informations imprimées sur les factures et reçus de la plateforme.

Une ligne sans organisation porte les valeurs de la plateforme (l'éditeur qui facture) ; une
ligne par client peut ensuite remplacer certaines de ces valeurs pour ce client seulement et
porter ses propres coordonnées (le bloc « Client » de la facture). Les valeurs absentes
reviennent à celles du niveau au-dessus, puis aux valeurs par défaut du code
(`app/services/invoicing.py`). Hors RLS, comme `subscriptions` : seule l'équipe de la plateforme
écrit les valeurs de l'éditeur, et l'API filtre chaque lecture d'un client par son organisation.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey, Index, LargeBinary, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin


class InvoiceSettings(IdMixin, TimestampMixin, Base):
    __tablename__ = "invoice_settings"
    # Une seule ligne pour la plateforme (organisation vide), une au plus par client.
    __table_args__ = (
        Index(
            "uq_invoice_settings_platform",
            text("(organization_id IS NULL)"),
            unique=True,
            postgresql_where=text("organization_id IS NULL"),
        ),
    )

    organization_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), unique=True
    )
    # Valeurs de l'éditeur (raison sociale, RCCM, banque, TVA…) remplacées à ce niveau.
    issuer: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    # Coordonnées du client imprimées dans le bloc « Client » (lignes des clients seulement).
    customer: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    # Anciennes adresses du siège ({"address", "until"}), de la plus ancienne à la plus récente :
    # ligne de la plateforme seulement, complétée quand le siège change au back-office.
    head_office_history: Mapped[list[dict[str, str]]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    # Logo en tête de facture, PNG réencodé à l'enregistrement (sans métadonnées).
    logo: Mapped[bytes | None] = mapped_column(LargeBinary)
    logo_type: Mapped[str] = mapped_column(String(40), server_default=text("''"))

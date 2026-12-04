"""Réglages de la plateforme modifiables depuis le back-office (une ligne par sujet).

Les secrets (jetons, mots de passe) restent dans les variables d'environnement : seules des
valeurs sans danger sont gardées ici, par exemple le canal de messagerie par défaut ou le nom des
modèles WhatsApp. Hors RLS, comme `invoice_settings` : seule l'équipe de la plateforme y écrit.
"""

from typing import Any

from sqlalchemy import String, text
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

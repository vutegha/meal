"""Connexion unique d'une organisation par son propre annuaire (OpenID Connect).

L'administrateur d'un espace Institution déclare le fournisseur d'identité de son organisation
(Microsoft Entra ID, Google Workspace, Okta, Keycloak…) et les domaines de messagerie qu'il
couvre. Un domaine ne compte qu'une fois sa propriété prouvée par un enregistrement DNS TXT :
sans cela, un espace pourrait se faire passer pour les membres d'une autre organisation.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, false
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin
from app.models.types import EncryptedText


class OrgSso(IdMixin, TimestampMixin, Base):
    __tablename__ = "org_sso"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), unique=True, index=True
    )
    # Émetteur OpenID Connect (https://login.microsoftonline.com/<tenant>/v2.0…).
    issuer: Mapped[str] = mapped_column(String(500), default="")
    client_id: Mapped[str] = mapped_column(String(300), default="")
    client_secret: Mapped[str] = mapped_column(EncryptedText, default="")
    # Domaines déclarés (ong.org) et, parmi eux, ceux dont la propriété est prouvée.
    domains: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    verified_domains: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    # Valeur à publier : TXT « trasseo-verification=<jeton> » sur _trasseo.<domaine>.
    verification_token: Mapped[str] = mapped_column(String(64), default="")
    enabled: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Mot de passe refusé pour les adresses de ces domaines (sauf administrateurs de l'espace,
    # qui gardent un accès de secours si l'annuaire est indisponible).
    enforced: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Première connexion d'une adresse du domaine : compte créé et ajouté à l'espace.
    auto_provision: Mapped[bool] = mapped_column(default=False, server_default=false())
    default_role: Mapped[str] = mapped_column(String(30), default="viewer")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

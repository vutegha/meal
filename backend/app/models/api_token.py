"""Jetons d'accès en lecture aux données de l'organisation (API, Power BI, Excel).

L'administrateur crée un jeton (nom, projets couverts, réponses aux formulaires ou non, durée) ;
le jeton n'est montré qu'une fois et seule son empreinte est gardée. Il ne donne qu'un accès en
lecture, jamais aux données personnelles : questions « Donnée personnelle », plaintes, équipe et
positions exactes restent hors des flux. Chaque usage est inscrit au journal (une fois par heure).
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin


class ApiToken(IdMixin, TimestampMixin, Base):
    __tablename__ = "api_tokens"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    # Début du jeton (« trs_ab12 ») pour le reconnaître dans la liste.
    prefix: Mapped[str] = mapped_column(String(16))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    # Projets couverts : liste d'identifiants, ou vide pour tous les projets non archivés.
    project_ids: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    # Réponses aux formulaires (sans les questions personnelles) dans les flux.
    include_submissions: Mapped[bool] = mapped_column(default=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    use_count: Mapped[int] = mapped_column(default=0)

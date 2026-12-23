"""Téléphones où l'application mobile reçoit des notifications."""

from uuid import UUID

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin


class PushDevice(IdMixin, TimestampMixin, Base):
    """Adresse d'envoi d'un téléphone, liée à la session ouverte dans l'application : session
    fermée (déconnexion, téléphone perdu), plus aucune notification."""

    __tablename__ = "push_devices"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_sessions.id", ondelete="CASCADE"), unique=True
    )
    token: Mapped[str] = mapped_column(String(512), unique=True)
    # android ou ios.
    platform: Mapped[str] = mapped_column(String(10))

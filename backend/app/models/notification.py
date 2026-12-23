"""Notifications : rappels et alertes adressés à une personne dans une organisation.

Une notification ne porte que des références (code du projet, référence d'un retour, intitulé
d'une activité ou d'un indicateur), jamais le texte d'une plainte ni le contact d'une personne :
elle peut partir par e-mail. Son texte est composé à l'affichage, dans la langue de la personne
(app/services/notifications.py).
"""

from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin


class Notification(IdMixin, TimestampMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        # Un même rappel n'est adressé qu'une fois à une personne.
        UniqueConstraint("user_id", "dedup_key"),
        # Cloche : non lues d'une personne dans une organisation, les plus récentes d'abord.
        Index("ix_notifications_user_recent", "organization_id", "user_id", "created_at"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    # Type de rappel (KINDS dans app/services/notifications.py).
    kind: Mapped[str] = mapped_column(String(40))
    # Élément concerné (retour, activité, indicateur, TdR, rapport), pour le lien.
    entity_id: Mapped[UUID | None]
    # Valeurs du texte : référence, code, intitulé, dates. Jamais de donnée personnelle.
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    dedup_key: Mapped[str] = mapped_column(String(200))
    # Alerte (retour sensible, délai dépassé) : envoyée aussi par e-mail sans attendre.
    urgent: Mapped[bool] = mapped_column(default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Alerte ou résumé envoyé (le nom date de l'époque où seul l'e-mail existait).
    emailed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Alerte traitée pour les téléphones de la personne (application mobile).
    pushed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Canal par lequel l'alerte est partie : whatsapp, sms ou email.
    sent_channel: Mapped[str] = mapped_column(String(20), default="", server_default="")


class DaySnooze(IdMixin, TimestampMixin, Base):
    """Proposition de « Ma journée » reportée par une personne jusqu'à une date."""

    __tablename__ = "day_snoozes"
    __table_args__ = (UniqueConstraint("user_id", "organization_id", "item_key"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # Clé de la proposition (type:élément:échéance), stable d'un jour à l'autre.
    item_key: Mapped[str] = mapped_column(String(200))
    until: Mapped[date]

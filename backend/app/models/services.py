"""Demandes de services de conseil reçues par le site public.

En plus de l'abonnement à la plateforme, l'éditeur (LED Initiatives) propose des prestations :
conseil, rédaction de projets, évaluations, études d'impact, gestion du changement, formation.
Le formulaire du site public enregistre chaque demande ici ; l'équipe de la plateforme la suit
dans le back-office. Table hors RLS : une demande n'appartient à aucune organisation cliente.
"""

from datetime import datetime

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin

# Catalogue des services ; le site public en donne la description (i18n `site.services`).
SERVICES = (
    "meal_system",
    "proposal_writing",
    "evaluation",
    "impact_study",
    "change_management",
    "training",
    "consulting",
    "other",
)
REQUEST_STATUSES = ("new", "in_progress", "closed")


class ServiceRequest(IdMixin, TimestampMixin, Base):
    __tablename__ = "service_requests"

    service: Mapped[str] = mapped_column(String(40))
    full_name: Mapped[str] = mapped_column(String(200))
    organization: Mapped[str] = mapped_column(String(200), default="")
    email: Mapped[str] = mapped_column(String(320))
    phone: Mapped[str] = mapped_column(String(40), default="")
    country: Mapped[str] = mapped_column(String(100), default="")
    message: Mapped[str] = mapped_column(Text)
    # Langue de la page d'où vient la demande : celle de la réponse.
    language: Mapped[str] = mapped_column(String(8), default="fr")
    status: Mapped[str] = mapped_column(String(20), default="new", index=True)
    # Note interne de l'équipe (suite donnée, devis envoyé…).
    note: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

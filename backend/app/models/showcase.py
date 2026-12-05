"""Vitrine du site public : organisations de référence et avis d'experts.

L'équipe de la plateforme les gère dans le back-office (page « Site public ») ; l'accueil ne
montre que les lignes publiées, dans l'ordre choisi. Tables hors RLS : elles n'appartiennent à
aucune organisation cliente. Logos et photos sont réencodés en PNG à l'enregistrement (aucune
métadonnée ne passe, voir `app/services/invoicing.process_logo`).
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, LargeBinary, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin


class SiteReference(IdMixin, TimestampMixin, Base):
    """Organisation qui fait confiance à Trasséo, montrée par son logo sur l'accueil."""

    __tablename__ = "site_references"

    name: Mapped[str] = mapped_column(String(200))
    website: Mapped[str] = mapped_column(String(300), default="")
    logo: Mapped[bytes | None] = mapped_column(LargeBinary)
    position: Mapped[int] = mapped_column(Integer, default=0)
    published: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class SiteTestimonial(IdMixin, TimestampMixin, Base):
    """Avis d'un expert sur l'application, en français et en anglais."""

    __tablename__ = "site_testimonials"

    author_name: Mapped[str] = mapped_column(String(200))
    role_fr: Mapped[str] = mapped_column(String(200), default="")
    role_en: Mapped[str] = mapped_column(String(200), default="")
    organization: Mapped[str] = mapped_column(String(200), default="")
    quote_fr: Mapped[str] = mapped_column(Text, default="")
    quote_en: Mapped[str] = mapped_column(Text, default="")
    photo: Mapped[bytes | None] = mapped_column(LargeBinary)
    # La personne a donné son accord écrit pour publier son nom, son avis et sa photo :
    # sans lui, l'avis ne peut pas être publié (RGPD, registre des traitements n° 8).
    consent: Mapped[bool] = mapped_column(Boolean, default=False)
    position: Mapped[int] = mapped_column(Integer, default=0)
    published: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

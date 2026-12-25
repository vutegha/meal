"""Enregistrements audio d'une activité (réunion, atelier, entretien, visite de terrain).

Trasséo les transcrit sur le serveur (modèle Whisper local : l'audio ne quitte pas le
serveur), puis propose sur demande une analyse de la transcription dans le contexte de
l'activité : résumé, points clés, décisions, actions à mener, chiffres cités, difficultés et
retours des communautés. Résumé et analyse alimentent les rapports périodiques.
"""

from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Date, DateTime, Float, ForeignKey, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin


class RecordingStatus:
    """État de la transcription."""

    PENDING = "pending"
    TRANSCRIBING = "transcribing"
    TRANSCRIBED = "transcribed"
    FAILED = "failed"


class ActivityRecording(IdMixin, TimestampMixin, Base):
    __tablename__ = "activity_recordings"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    activity_id: Mapped[UUID] = mapped_column(
        ForeignKey("logframe_nodes.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200), default="")
    recorded_on: Mapped[date] = mapped_column(Date)
    filename: Mapped[str] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(120))
    size_bytes: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(300))
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    # Les personnes enregistrées ont accepté de l'être (obligatoire pour déposer).
    consent_given: Mapped[bool] = mapped_column(default=False)
    uploaded_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # Langue parlée choisie (code ISO 639-1) ; vide : détectée par Trasséo.
    language: Mapped[str] = mapped_column(String(8), default="", server_default="")
    detected_language: Mapped[str] = mapped_column(String(8), default="", server_default="")
    status: Mapped[str] = mapped_column(String(20), default=RecordingStatus.PENDING)
    error: Mapped[str] = mapped_column(Text, default="", server_default="")
    transcript: Mapped[str] = mapped_column(Text, default="", server_default="")
    # Passages horodatés : [{"start": s, "end": s, "text": "..."}].
    segments: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    transcript_edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Analyser avec Trasséo dès la transcription terminée (1 crédit).
    analyze_after: Mapped[bool] = mapped_column(default=False)
    # "" (pas demandée), running, done, failed.
    analysis_status: Mapped[str] = mapped_column(String(20), default="", server_default="")
    analysis: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    analysis_error: Mapped[str] = mapped_column(Text, default="", server_default="")
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Compte rendu relu et validé par l'équipe ; le corriger ou le refaire annule la validation.
    minutes_validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    minutes_validated_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    # Audio effacé après validation : la transcription et le compte rendu restent.
    audio_deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Identifiant donné par le téléphone : un renvoi après une coupure ne crée pas de doublon.
    client_uuid: Mapped[UUID | None] = mapped_column(unique=True)

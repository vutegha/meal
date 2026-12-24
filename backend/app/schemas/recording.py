from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ActionItem(BaseModel):
    title: str
    owner_role: str = ""
    due: str = ""


class Figure(BaseModel):
    label: str
    value: str
    indicator_ref: str = ""


class IndicatorObservation(BaseModel):
    indicator_ref: str
    observation: str


class Quote(BaseModel):
    text: str
    start: float = 0


class RecordingAnalysis(BaseModel):
    """Analyse proposée par Trasséo (sortie du modèle, puis enregistrée telle quelle)."""

    # Compte rendu rédigé de la rencontre, avec des titres « ## ».
    minutes: str = ""
    summary: str
    key_points: list[str] = Field(default_factory=list)
    decisions: list[str] = Field(default_factory=list)
    action_items: list[ActionItem] = Field(default_factory=list)
    figures: list[Figure] = Field(default_factory=list)
    indicator_observations: list[IndicatorObservation] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    community_feedback: list[str] = Field(default_factory=list)
    quotes: list[Quote] = Field(default_factory=list)
    report_paragraph: str = ""


class Segment(BaseModel):
    start: float
    end: float
    text: str


class RecordingOut(BaseModel):
    id: UUID
    activity_id: UUID
    title: str
    recorded_on: date
    filename: str
    content_type: str
    size_bytes: int
    duration_seconds: float | None
    language: str
    detected_language: str
    status: str
    error: str
    transcript: str
    segments: list[Segment]
    transcript_edited_at: datetime | None
    analyze_after: bool
    analysis_status: str
    analysis: RecordingAnalysis | None
    analysis_error: str
    analyzed_at: datetime | None
    uploaded_by_name: str | None
    created_at: datetime
    # Indicateurs cités dans l'analyse : référence I1… → code et nom.
    indicator_refs: dict[str, str] = Field(default_factory=dict)
    # Compte rendu corrigé à la main depuis la proposition de Trasséo.
    minutes_edited: bool = False
    minutes_validated_at: datetime | None = None
    minutes_validated_by_name: str | None = None
    # Audio effacé après la validation du compte rendu.
    audio_deleted_at: datetime | None = None
    client_uuid: UUID | None = None
    can_edit: bool


class RecordingValidation(BaseModel):
    # Effacer définitivement l'audio ; la transcription et le compte rendu sont gardés.
    delete_audio: bool = False


class RecordingUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    recorded_on: date | None = None
    # Transcription corrigée à la main (les passages horodatés sont alors abandonnés).
    transcript: str | None = Field(default=None, max_length=200_000)
    # Compte rendu relu et corrigé par l'équipe.
    minutes: str | None = Field(default=None, max_length=100_000)

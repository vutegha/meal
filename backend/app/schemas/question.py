from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class ProjectQuestionIn(BaseModel):
    question: str = Field(min_length=5, max_length=500)


class AnswerDraft(BaseModel):
    """Réponse du modèle, avant contrôle des repères cités."""

    answer: str
    unknown: bool


class AnswerSource(BaseModel):
    ref: str
    kind: Literal["data", "document"]
    label: str
    document_id: UUID | None = None
    page: int | None = None


class ProjectAnswer(BaseModel):
    answer: str
    unknown: bool
    sources: list[AnswerSource]

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints


class ChatMessageIn(BaseModel):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    # Membres cités avec « @ » : ils sont prévenus.
    mention_ids: list[UUID] = Field(default_factory=list, max_length=20)


class ChatMessageOut(BaseModel):
    id: UUID
    author_id: UUID | None
    author_name: str | None
    body: str
    created_at: datetime
    can_delete: bool
    # Déjà signalé aux administrateurs par la personne qui lit.
    reported: bool = False


class ChatPage(BaseModel):
    """Messages du plus ancien au plus récent."""

    items: list[ChatMessageOut]
    # Il existe des messages plus anciens (à demander avec `before`).
    has_more: bool
    # Jusqu'où la personne a lu, pour placer le repère « Nouveaux messages ».
    last_read_at: datetime
    # Durée de conservation réglée dans l'espace, en mois (0 : sans limite).
    retention_months: int


class ChatReadIn(BaseModel):
    message_id: UUID


ReportReason = Literal["abuse", "personal_data", "spam", "other"]


class ChatReportIn(BaseModel):
    reason: ReportReason


class ChatReportOut(BaseModel):
    """Message signalé, vu par un administrateur."""

    message: ChatMessageOut
    # Un motif par personne qui l'a signalé.
    reasons: list[ReportReason]
    reported_at: datetime


class ChatBlockedOut(BaseModel):
    user_id: UUID
    full_name: str

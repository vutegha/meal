from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class NotificationOut(BaseModel):
    id: UUID
    kind: str
    # Texte composé dans la langue de la requête.
    text: str
    project_id: UUID | None
    project_code: str
    # Onglet du projet où agir (feedback, tor, execution, indicators, reports).
    tab: str | None
    entity_id: UUID | None
    urgent: bool
    created_at: datetime
    read_at: datetime | None


class NotificationPage(BaseModel):
    items: list[NotificationOut]
    total: int
    unread: int


class UnreadCount(BaseModel):
    unread: int


class RemindersRun(BaseModel):
    created: int

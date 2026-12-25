from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field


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


class DayItemOut(BaseModel):
    """Proposition de « Ma journée ». `kind` : activity_start, activity_finish, activity_overdue,
    assign_responsible, indicator_value, feedback_answer, review_tor, review_report,
    review_periodic, periodic_report, activity_documents."""

    key: str
    kind: str
    # overdue (en retard), today (aujourd'hui ou à valider), soon (bientôt).
    urgency: str
    project_id: UUID
    project_code: str
    project_title: str
    tab: str
    label: str
    due: date | None
    entity_id: UUID | None
    # activity_documents : documents manquants ; vide, le rapport transmis reste à valider.
    missing: list[str] = []
    activity_id: UUID | None = None
    # Faux : la proposition reste jusqu'à ce que ce soit fait.
    can_snooze: bool = True


class MyDayOut(BaseModel):
    today: date
    items: list[DayItemOut]
    snoozed: int


class SnoozeIn(BaseModel):
    key: str = Field(min_length=1, max_length=200)


class ActivityCommitments(BaseModel):
    on_time: int
    late: int
    overdue: int
    ongoing: int
    average_delay_days: float


class IndicatorCommitments(BaseModel):
    due: int
    entered: int


class FeedbackCommitments(BaseModel):
    on_time: int
    late: int
    overdue: int


class Production(BaseModel):
    executions: int
    tors: int
    reports: int


class MemberCommitments(BaseModel):
    user_id: UUID
    full_name: str
    role: str
    activities: ActivityCommitments
    indicators: IndicatorCommitments
    feedback: FeedbackCommitments
    produced: Production


class CommitmentsOut(BaseModel):
    # Faux : l'administrateur a désactivé le suivi pour l'espace.
    enabled: bool
    period_start: date
    period_end: date
    members: list[MemberCommitments]

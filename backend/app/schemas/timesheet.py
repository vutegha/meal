from datetime import date
from uuid import UUID

from pydantic import BaseModel


class TimesheetEntryOut(BaseModel):
    kind: str  # « task » (onglet Tâches) ou « activity » (chronogramme)
    project_id: UUID
    project_code: str
    project_title: str
    title: str
    activity_label: str | None
    started_on: date | None
    closed_on: date | None
    due_on: date | None
    # Durée entre le moment où la tâche a été confiée (ou démarrée) et sa clôture.
    working_days: int | None
    # Heures déclarées par la personne en terminant la tâche ; null si non déclarées.
    hours: float | None
    result: str


class TimesheetOut(BaseModel):
    user_id: UUID
    full_name: str
    role: str
    job_title: str
    hours_declared: float
    missing_hours: int
    working_days: int
    closed: list[TimesheetEntryOut]
    still_open: list[TimesheetEntryOut]


class TimesheetsOut(BaseModel):
    month: str
    period_start: date
    period_end: date
    month_working_days: int
    # Personnes que la personne connectée peut choisir (elle-même, son équipe).
    people: list["TimesheetPersonOut"]
    sheets: list[TimesheetOut]


class TimesheetPersonOut(BaseModel):
    user_id: UUID
    full_name: str

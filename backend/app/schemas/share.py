from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models import PeriodicKind
from app.schemas.project import BudgetSummary, IttOut


class ShareLinkCreate(BaseModel):
    label: str = Field(min_length=1, max_length=200)
    days: int = Field(default=90, ge=1, le=365)
    show_budget: bool = False
    show_reports: bool = True


class ShareLinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    label: str
    show_budget: bool
    show_reports: bool
    expires_at: datetime
    revoked_at: datetime | None
    last_viewed_at: datetime | None
    view_count: int
    created_at: datetime


class ShareLinkCreated(ShareLinkOut):
    # Montré une seule fois : seule son empreinte est gardée.
    token: str


class SharedProject(BaseModel):
    organization: str
    code: str
    title: str
    description: str
    donor: str
    start_date: date | None
    end_date: date | None
    zones: list[str]
    currency: str
    language: str


class SharedReport(BaseModel):
    id: UUID
    kind: PeriodicKind
    title: str
    period_start: date
    period_end: date
    approved_at: datetime | None
    sent_at: datetime | None


class SharedView(BaseModel):
    label: str
    expires_at: datetime
    project: SharedProject
    itt: IttOut
    reports: list[SharedReport] | None
    budget: BudgetSummary | None

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class CaseMetric(BaseModel):
    """Résultat chiffré : « Délai de l'ITT trimestriel », 3 jours → 2 heures."""

    label_fr: str = Field(min_length=1, max_length=120)
    label_en: str = Field(default="", max_length=120)
    before: str = Field(default="", max_length=40)
    after: str = Field(min_length=1, max_length=40)

    @field_validator("label_fr", "label_en", "before", "after")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


class CaseStudyIn(BaseModel):
    organization: str = Field(min_length=2, max_length=200)
    website: str = Field(default="", max_length=300)
    sector_fr: str = Field(default="", max_length=200)
    sector_en: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=200)
    title_fr: str = Field(default="", max_length=300)
    title_en: str = Field(default="", max_length=300)
    challenge_fr: str = Field(default="", max_length=2000)
    challenge_en: str = Field(default="", max_length=2000)
    solution_fr: str = Field(default="", max_length=2000)
    solution_en: str = Field(default="", max_length=2000)
    results_fr: str = Field(default="", max_length=2000)
    results_en: str = Field(default="", max_length=2000)
    metrics: list[CaseMetric] = Field(default_factory=list, max_length=4)
    quote_fr: str = Field(default="", max_length=1000)
    quote_en: str = Field(default="", max_length=1000)
    quote_author: str = Field(default="", max_length=200)
    consent: bool = False
    position: int = Field(default=0, ge=0, le=10_000)
    published: bool = False


class CaseStudyOut(CaseStudyIn):
    id: UUID
    has_logo: bool
    updated_at: datetime


class PublicCaseStudy(BaseModel):
    id: UUID
    organization: str
    website: str
    sector_fr: str
    sector_en: str
    location: str
    title_fr: str
    title_en: str
    challenge_fr: str
    challenge_en: str
    solution_fr: str
    solution_en: str
    results_fr: str
    results_en: str
    metrics: list[CaseMetric]
    quote_fr: str
    quote_en: str
    quote_author: str
    # Adresse relative à /api/v1, avec la version pour le cache ; absente sans logo.
    logo_url: str | None


class UsageReportOut(BaseModel):
    """Bilan d'utilisation d'un espace sur une période (chiffres mesurés, sans données
    personnelles). Délais : médianes en jours ; None quand rien n'a été mesuré."""

    since: date
    until: date
    months: int
    active_projects: int
    indicators: int
    indicator_values: int
    form_submissions: int
    tasks_done: int
    reports_approved: int
    reports_sent: int
    days_period_end_to_approval: float | None
    days_period_end_to_sent: float | None
    feedback_received: int
    feedback_answered_percent: int | None
    days_to_feedback_response: float | None
    trasseo_proposals: int

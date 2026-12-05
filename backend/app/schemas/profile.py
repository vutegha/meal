"""Profil de l'organisation et profil professionnel des membres."""

from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from app.models import Role
from app.schemas.organization import ORMModel

Skill = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class OrgProfileOut(ORMModel):
    id: UUID
    name: str
    acronym: str
    description: str
    country: str
    city: str
    address: str
    phone: str
    email: str
    website: str
    created_at: datetime
    members: int = 0
    projects_active: int = 0
    projects_total: int = 0
    zones: list[str] = []


class OrgProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    acronym: str | None = Field(default=None, max_length=40)
    description: str | None = Field(default=None, max_length=4000)
    country: str | None = Field(default=None, max_length=80)
    city: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=300)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=200)
    website: str | None = Field(default=None, max_length=200)


class PersonProject(BaseModel):
    id: UUID
    code: str
    title: str
    status: str


class PersonActivity(BaseModel):
    id: UUID
    project_id: UUID
    project_code: str
    code: str
    title: str
    planned_start: date | None
    planned_end: date | None
    status: str


class PersonProfileOut(BaseModel):
    user_id: UUID
    full_name: str
    # Réservée à la personne elle-même et aux administrateurs (minimisation).
    email: str | None
    role: Role
    job_title: str
    duty_station: str
    skills: list[str]
    member_since: datetime
    can_edit: bool
    projects: list[PersonProject]
    activities: list[PersonActivity]
    activities_done: int


class PersonProfileUpdate(BaseModel):
    job_title: str | None = Field(default=None, max_length=120)
    duty_station: str | None = Field(default=None, max_length=120)
    skills: list[Skill] | None = Field(default=None, max_length=30)

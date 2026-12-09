"""Profil de l'organisation et profil professionnel des membres."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, StringConstraints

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
    # Version du logo pour l'adresse de l'image (absent : pas de logo).
    logo_version: str | None = None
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
    # Fonction et lieu d'affectation : administrateur seulement.
    can_edit_position: bool
    projects: list[PersonProject]
    activities: list[PersonActivity]
    activities_done: int


class PersonProfileUpdate(BaseModel):
    job_title: str | None = Field(default=None, max_length=120)
    duty_station: str | None = Field(default=None, max_length=120)
    skills: list[Skill] | None = Field(default=None, max_length=30)


SmtpSecurity = Literal["auto", "starttls", "ssl", "none"]


class MailSettingsOut(BaseModel):
    sender_name: str = ""
    reply_to: str = ""
    smtp_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_security: SmtpSecurity = "auto"
    smtp_user: str = ""
    smtp_from: str = ""
    # Le mot de passe n'est jamais renvoyé : on dit seulement s'il est enregistré.
    smtp_password_set: bool = False
    # La formule ouvre-t-elle le serveur propre (Institution) ?
    own_smtp_available: bool = False
    # Serveur de la plateforme configuré (sinon, sans serveur propre, aucun e-mail ne part).
    platform_smtp: bool = False
    # « password » : identifiant et mot de passe ; « oauth » : compte Microsoft 365 / Google.
    smtp_auth: Literal["password", "oauth"] = "password"
    oauth_provider: str = ""
    oauth_email: str = ""
    oauth_connected_at: datetime | None = None
    # Fournisseurs OAuth configurés sur ce serveur.
    oauth_providers: list[str] = []
    # Par où partent les e-mails de l'espace : "organization", "platform" ou "none".
    route: Literal["organization", "platform", "none"] = "none"
    updated_at: datetime | None = None


class MailSettingsUpdate(BaseModel):
    sender_name: str | None = Field(default=None, max_length=120)
    reply_to: EmailStr | Literal[""] | None = None
    smtp_enabled: bool | None = None
    smtp_auth: Literal["password", "oauth"] | None = None
    smtp_host: str | None = Field(default=None, max_length=200)
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    smtp_security: SmtpSecurity | None = None
    smtp_user: str | None = Field(default=None, max_length=200)
    # Absent : inchangé ; chaîne vide : effacé.
    smtp_password: str | None = Field(default=None, max_length=500)
    smtp_from: EmailStr | Literal[""] | None = None


class MailTestOut(BaseModel):
    ok: bool
    to: str
    route: Literal["organization", "platform", "none"]
    detail: str = ""


class OrgSettingsOut(BaseModel):
    default_language: Literal["fr", "en"] = "fr"
    reminder_upcoming_days: int = 3
    reminder_escalation_days: int = 7
    auto_assign_days: int = 14
    project_scoping: bool = False
    report_review_required: bool = False


class OrgSettingsUpdate(BaseModel):
    default_language: Literal["fr", "en"] | None = None
    reminder_upcoming_days: int | None = Field(default=None, ge=1, le=30)
    reminder_escalation_days: int | None = Field(default=None, ge=1, le=60)
    auto_assign_days: int | None = Field(default=None, ge=1, le=60)
    project_scoping: bool | None = None
    report_review_required: bool | None = None


class ImportRow(BaseModel):
    line: int
    email: str
    full_name: str
    role: str
    job_title: str = ""
    # ok : sera ajouté (ou l'a été) ; sinon le motif du refus.
    status: Literal["ok", "added", "error"]
    detail: str = ""
    invite_emailed: bool = False


class ImportOut(BaseModel):
    dry_run: bool
    rows: list[ImportRow]
    added: int = 0
    errors: int = 0


class OAuthStartOut(BaseModel):
    url: str

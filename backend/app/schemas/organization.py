from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models import AccountType, Membership, Role
from app.schemas.auth import NewPassword
from app.services.billing import account_type_of, effective_status, features_of

MfaPolicy = Literal["admins", "sensitive", "all"]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class OrganizationIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    default_language: str = Field(default="fr", pattern="^(fr|en)$")


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    default_language: str | None = Field(default=None, pattern="^(fr|en)$")


class PrivacySettings(ORMModel):
    """Réglages de protection des données de l'espace."""

    ai_enabled: bool
    feedback_retention_months: int = Field(ge=0, le=240)
    sms_acknowledgement: bool
    privacy_contact: str = Field(max_length=200)
    member_tracking: bool = True
    form_personal_retention_months: int = Field(default=0, ge=0, le=240)
    chat_retention_months: int = Field(default=12, ge=0, le=240)
    mfa_policy: MfaPolicy = "admins"


class OrganizationCloseIn(BaseModel):
    # Nom de l'espace recopié et mot de passe : deux confirmations pour un geste définitif.
    name: str = Field(max_length=200)
    password: str = Field(max_length=128)
    code: str | None = Field(default=None, max_length=10)
    # Supprimer aussi son compte quand cet espace était le seul.
    delete_account: bool = False


class PrivacyUpdate(BaseModel):
    ai_enabled: bool | None = None
    feedback_retention_months: int | None = Field(default=None, ge=0, le=240)
    sms_acknowledgement: bool | None = None
    privacy_contact: str | None = Field(default=None, max_length=200)
    member_tracking: bool | None = None
    form_personal_retention_months: int | None = Field(default=None, ge=0, le=240)
    chat_retention_months: int | None = Field(default=None, ge=0, le=240)
    mfa_policy: MfaPolicy | None = None


class OrganizationOut(ORMModel):
    id: UUID
    name: str
    slug: str
    default_language: str
    created_at: datetime


class MyOrganizationOut(OrganizationOut):
    role: Role
    account_type: AccountType
    plan: str | None
    features: list[str]
    # État de l'abonnement : les membres sont prévenus d'un espace expiré sans en voir le détail.
    subscription_status: Literal["trialing", "active", "canceled", "expired"] | None = None
    # Espace suspendu par l'équipe de la plateforme : ses pages sont fermées.
    suspended: bool = False
    # Accès de cette personne suspendu par un administrateur de l'espace.
    access_suspended: bool = False
    # Version du logo de l'organisation (absent : pas de logo).
    logo_version: str | None = None


class UserOut(ORMModel):
    id: UUID
    email: str
    full_name: str
    is_active: bool


class MeOut(UserOut):
    is_platform_admin: bool
    # Rôle dans l'équipe de la plateforme : « admin » ou « support » (back-office en lecture).
    platform_role: str = "admin"
    # Langue de l'interface choisie par la personne ; None : celle de l'appareil.
    language: str | None = None
    email_alerts: bool = True
    email_digest: bool = True
    email_planning: bool = True
    phone: str = ""
    phone_alerts: bool = False
    organizations: list[MyOrganizationOut]
    must_change_password: bool = False
    totp_enabled: bool = False
    # Codes de secours de la double authentification encore utilisables.
    recovery_codes_left: int = 0
    # Méthodes de double authentification : code par e-mail et clés d'accès (passkeys).
    email_otp_enabled: bool = False
    passkeys: int = 0
    # Au moins une méthode active (application, e-mail ou clé d'accès).
    mfa_enabled: bool = False
    mfa_recommended: bool = False


class MemberIn(BaseModel):
    email: EmailStr
    role: Role
    full_name: str | None = Field(default=None, max_length=200)
    initial_password: NewPassword | None = None


class MemberUpdate(BaseModel):
    role: Role


class MemberUserOut(ORMModel):
    id: UUID
    # Réservée aux administrateurs de l'organisation (minimisation des données personnelles).
    email: str | None
    full_name: str
    is_active: bool


class AppSessionsOut(BaseModel):
    """Sessions d'un membre ouvertes dans l'application mobile."""

    member_id: UUID
    sessions: int
    last_seen_at: datetime


class MemberOut(ORMModel):
    id: UUID
    role: Role
    user: MemberUserOut
    created_at: datetime
    job_title: str = ""
    duty_station: str = ""
    suspended_at: datetime | None = None


class MemberAddedOut(MemberOut):
    # Nouvelle personne : lien d'invitation pour choisir son mot de passe (aussi envoyé par
    # e-mail quand un serveur d'envoi est configuré). Vide pour un compte qui existait déjà.
    invite_path: str | None = None
    invite_expires_at: datetime | None = None
    invite_emailed: bool = False


class AuditLogOut(ORMModel):
    id: UUID
    actor_id: UUID | None
    # Qui a agi : nom et e-mail du compte (vide pour un geste automatique ou un compte effacé).
    actor_name: str = ""
    actor_email: str = ""
    action: str
    entity_type: str
    entity_id: UUID | None
    data: dict[str, Any]
    created_at: datetime


def my_organization(membership: Membership) -> MyOrganizationOut:
    """L'organisation doit être chargée (avec son abonnement, chargé d'office avec elle)."""
    org = membership.organization
    return MyOrganizationOut.model_validate(
        {
            **OrganizationOut.model_validate(org).model_dump(),
            "role": membership.role,
            "account_type": account_type_of(org.subscription),
            "plan": org.subscription.plan if org.subscription else None,
            "features": features_of(org.subscription),
            "subscription_status": effective_status(org.subscription) if org.subscription else None,
            "suspended": org.suspended_at is not None,
            "access_suspended": membership.suspended_at is not None,
            "logo_version": (
                str(int(org.logo_updated_at.timestamp())) if org.logo_updated_at else None
            ),
        }
    )

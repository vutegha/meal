from datetime import datetime

from pydantic import BaseModel, Field

from app.models.organization import Role


class OrgSsoIn(BaseModel):
    """Annuaire de l'organisation (OpenID Connect) : le secret n'est jamais renvoyé ; vide, il
    reste inchangé."""

    issuer: str = Field(default="", max_length=500)
    client_id: str = Field(default="", max_length=300)
    client_secret: str | None = Field(default=None, max_length=2000)
    domains: list[str] = Field(default_factory=list, max_length=20)
    enabled: bool = False
    enforced: bool = False
    auto_provision: bool = False
    default_role: Role = Role.VIEWER


class SsoDomainOut(BaseModel):
    domain: str
    verified: bool


class OrgSsoOut(BaseModel):
    issuer: str
    client_id: str
    has_secret: bool
    domains: list[SsoDomainOut]
    enabled: bool
    active: bool
    enforced: bool
    auto_provision: bool
    default_role: Role
    redirect_uri: str
    # Enregistrement DNS à publier pour prouver chaque domaine.
    txt_name: str
    txt_value: str
    last_login_at: datetime | None


class SsoTestOut(BaseModel):
    ok: bool
    authorization_endpoint: str = ""
    message: str = ""

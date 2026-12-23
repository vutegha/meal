from datetime import datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    ValidationError,
    model_validator,
)
from pydantic_core import InitErrorDetails, PydanticCustomError

from app.models import AccountType
from app.services import password_policy

# Nouveau mot de passe : 8 caractères au moins, et pas un mot de passe courant.
NewPassword = Annotated[
    str, Field(min_length=8, max_length=128), AfterValidator(password_policy.check)
]


class RegisterIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=200)
    password: NewPassword
    # Facultatif pour un compte individuel : son espace porte alors le nom de la personne.
    organization_name: str | None = Field(default=None, min_length=2, max_length=200)
    account_type: AccountType = AccountType.ORGANIZATION
    # Formule et cycle choisis sur la page Tarifs ; par défaut la formule du type de compte.
    plan: str | None = None
    cycle: Literal["monthly", "annual", "usage"] = "monthly"
    # Langue de l'interface au moment de l'inscription ; par défaut celle de la requête.
    language: Literal["fr", "en", "sw", "ln", "pt"] | None = None

    @model_validator(mode="after")
    def _organization_named(self) -> Self:
        if self.account_type == AccountType.ORGANIZATION and not self.organization_name:
            raise ValueError("Le nom de l'organisation est requis")
        reason = password_policy.weak_reason(
            self.password, self.email.split("@")[0], self.full_name, self.organization_name or ""
        )
        if reason:
            # Rattachée au champ « password » (et non au formulaire) : l'écran l'affiche dessous.
            raise ValidationError.from_exception_data(
                "RegisterIn",
                [
                    InitErrorDetails(
                        type=PydanticCustomError(
                            "value_error", "Value error, {reason}", {"reason": reason}
                        ),
                        loc=("password",),
                        input=self.password,
                    )
                ],
            )
        return self


class MeUpdate(BaseModel):
    """Préférences de la personne connectée."""

    # Langue de l'interface : aussi swahili, lingala et portugais pour les agents de terrain.
    language: Literal["fr", "en", "sw", "ln", "pt"] | None = None
    # E-mails de notification : alertes immédiates et résumé du lundi.
    email_alerts: bool | None = None
    email_digest: bool | None = None
    email_planning: bool | None = None
    # Téléphone des alertes (WhatsApp, repli SMS) et accord pour les y recevoir. "" l'efface.
    phone: str | None = Field(default=None, max_length=40)
    phone_alerts: bool | None = None


class LoginIn(BaseModel):
    email: EmailStr
    # Même plafond qu'à l'inscription : un mot de passe démesuré coûterait cher à vérifier.
    password: str = Field(max_length=128)
    # Code de l'application d'authentification, quand la double authentification est active.
    # Ou l'un des codes de secours (xxxxx-xxxxx).
    otp: str | None = Field(default=None, max_length=16)
    # Demande un (nouveau) code par e-mail, quand cette méthode est active.
    send_email_code: bool = False


class RegisterOut(BaseModel):
    """Inscription : soit le lien de validation est parti (pas encore de session), soit le compte
    est actif tout de suite (aucun serveur d'envoi configuré) et la session est ouverte."""

    verification_required: bool = False
    # Adresse où le lien est parti ; emailed faux : l'envoi a échoué (renvoyer le lien).
    email: str | None = None
    emailed: bool = False
    access_token: str | None = None
    refresh_token: str | None = None
    token_type: str = "bearer"


class VerifyEmailIn(BaseModel):
    token: str = Field(max_length=2048)


class VerifyEmailResendIn(BaseModel):
    email: EmailStr


class OAuthProvidersOut(BaseModel):
    providers: list[str]


class OAuthTicketIn(BaseModel):
    ticket: str = Field(max_length=4096)
    # Secret gardé par l'application mobile qui a ouvert le navigateur ; vide sur le site.
    verifier: str = Field(default="", max_length=128)


class RefreshIn(BaseModel):
    refresh_token: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    # Mot de passe initial fixé par un administrateur : l'interface demande d'en choisir un.
    must_change_password: bool = False


class PasswordChangeIn(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: NewPassword


class PasswordResetOut(BaseModel):
    """Mot de passe réinitialisé. Sans double authentification, la session s'ouvre ; avec, la
    personne repasse par la connexion pour donner son second facteur (le lien reçu par e-mail
    ne remplace jamais le code)."""

    access_token: str | None = None
    refresh_token: str | None = None
    token_type: str = "bearer"
    must_change_password: bool = False
    login_required: bool = False


class PasswordResetIn(BaseModel):
    token: str = Field(max_length=200)
    new_password: NewPassword


class PasswordForgotIn(BaseModel):
    email: EmailStr


class ResetLinkOut(BaseModel):
    # Chemin de l'interface à transmettre à la personne : /reset-password?token=…
    path: str
    expires_at: datetime


class TotpSetupOut(BaseModel):
    secret: str
    uri: str
    # QR code à scanner avec l'application d'authentification (image SVG en data: URL).
    qr_svg: str


class AccountDeleteIn(BaseModel):
    password: str = Field(max_length=128)
    # Code de double authentification, quand elle est active.
    code: str | None = Field(default=None, max_length=16)


class TotpCodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=16)


class RecoveryCodesOut(BaseModel):
    """Codes de secours, montrés une seule fois : seule leur empreinte est gardée."""

    recovery_codes: list[str]


class SessionOut(BaseModel):
    id: UUID
    created_at: datetime
    rotated_at: datetime | None
    user_agent: str
    current: bool


class EmailCodeSent(BaseModel):
    """Code envoyé (ou encore valable : un code vient de partir) à l'adresse du compte."""

    sent: bool
    email_hint: str
    minutes: int


class PasskeyOptionsOut(BaseModel):
    """Défi WebAuthn, transmis tel quel à navigator.credentials (create ou get)."""

    challenge_id: str
    options: dict[str, Any]


class PasskeyLoginOptionsIn(BaseModel):
    # Facultatif : sans adresse, l'appareil propose les clés qu'il connaît pour ce site.
    email: EmailStr | None = None


class PasskeyCredentialIn(BaseModel):
    challenge_id: str = Field(max_length=100)
    # Réponse de l'appareil (PublicKeyCredential encodée en JSON, champs en base64url).
    credential: dict[str, Any]


class PasskeyRegisterIn(PasskeyCredentialIn):
    name: str = Field(default="", max_length=100)


class PasskeyOut(BaseModel):
    id: UUID
    name: str
    created_at: datetime
    last_used_at: datetime | None


class PasswordConfirmIn(BaseModel):
    password: str = Field(max_length=128)


class AccountEventOut(BaseModel):
    """Une ligne du journal de sécurité d'un compte."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    action: str
    ip: str
    user_agent: str
    data: dict[str, Any]
    created_at: datetime


class SsoLookupOut(BaseModel):
    """L'adresse relève de l'annuaire d'une organisation (connexion unique)."""

    sso: bool
    enforced: bool

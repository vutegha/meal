"""Back-office : messagerie (WhatsApp, SMS, e-mail)."""

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.i18n import LocalizedStr


class MessagingSettingsIO(BaseModel):
    default_channel: Literal["whatsapp", "sms"] = "whatsapp"
    fallback_sms: bool = True
    fallback_email: bool = True
    template_followup: str = Field(default="", max_length=100)
    template_alert: str = Field(default="", max_length=100)
    template_languages: list[str] = Field(default_factory=lambda: ["fr"], max_length=10)

    @field_validator("template_followup", "template_alert")
    @classmethod
    def _template_name(cls, value: str) -> str:
        # Noms de modèles Meta : minuscules, chiffres et tirets bas.
        value = value.strip()
        if value and not all(c.islower() or c.isdigit() or c == "_" for c in value):
            raise ValueError(
                "Nom de modèle invalide : minuscules, chiffres et tirets bas seulement"
            )
        return value

    @field_validator("template_languages")
    @classmethod
    def _languages(cls, value: list[str]) -> list[str]:
        cleaned = [code.strip() for code in value if code.strip()]
        return [code[:10] for code in cleaned] or ["fr"]


class WhatsAppStatus(BaseModel):
    provider: str
    error: LocalizedStr = ""
    token_set: bool
    phone_number_id_set: bool
    business_account_id_set: bool
    app_secret_set: bool
    verify_token_set: bool
    api_version: str
    # URL de rappel à déclarer dans l'application Meta.
    webhook_url: str
    webhook_ready: bool


class SmsStatus(BaseModel):
    provider: str
    simulated: bool
    error: LocalizedStr = ""


class EmailStatus(BaseModel):
    configured: bool
    host: str
    port: int
    security: str
    sender: str
    user_set: bool
    password_set: bool


class ChannelCount(BaseModel):
    channel: str
    status: str
    count: int


class MessagingOverview(BaseModel):
    settings: MessagingSettingsIO
    whatsapp: WhatsAppStatus
    sms: SmsStatus
    email: EmailStatus
    meta_status_url: str
    # Messages envoyés ces 30 derniers jours, par canal et statut (sans contenu).
    last_30_days: list[ChannelCount]
    users_with_phone_alerts: int


class MessagingCheck(BaseModel):
    ok: bool
    error: LocalizedStr = ""
    phone: dict[str, Any] = Field(default_factory=dict)
    templates: list[dict[str, Any]] = Field(default_factory=list)
    templates_error: LocalizedStr = ""


class MessagingTestIn(BaseModel):
    channel: Literal["whatsapp", "sms", "email"]
    to: str = Field(min_length=3, max_length=320)
    # WhatsApp : modèle à envoyer (hors fenêtre de 24 h) ; vide : « hello_world », le modèle
    # d'essai que Meta fournit à chaque compte.
    template: str = Field(default="", max_length=100)
    language: str = Field(default="", max_length=10)


class MessagingTestOut(BaseModel):
    ok: bool
    detail: LocalizedStr = ""
    provider_message_id: str = ""

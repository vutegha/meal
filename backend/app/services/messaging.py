"""Messagerie de Trasséo : WhatsApp par défaut, repli SMS puis e-mail.

- Échanges avec la personne à l'origine d'un retour (`send_to_complainant`) : WhatsApp d'abord.
  Dans les 24 h qui suivent son dernier message WhatsApp, le texte part tel quel. Au-delà, Meta
  n'admet qu'un modèle approuvé : si la personne a donné son accord, le modèle de relance
  l'invite à répondre et le texte de l'équipe attend sa réponse (statut « pending »), puis part
  dès qu'elle écrit (`sms.send_pending`). Sinon, repli par SMS.
- Alertes aux utilisateurs (`alert_by_phone`) : WhatsApp (modèle d'alerte) pour qui a donné son
  numéro et coché l'accord dans Mon compte, repli SMS ; l'e-mail reste le dernier recours
  (app/services/notifications.py). Une alerte ne contient que des références, jamais le texte
  d'une plainte ni un contact.

Les réglages sans secret (canal par défaut, replis, noms des modèles) se changent dans le
back-office ; les jetons restent dans les variables d'environnement.
"""

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import phone_index
from app.i18n import tr
from app.models import (
    FeedbackEntry,
    Organization,
    PlatformSetting,
    SmsDirection,
    SmsMessage,
    User,
)
from app.services import sms

SETTINGS_KEY = "messaging"
# Fenêtre de service client de WhatsApp : réponse libre admise pendant 24 h après le dernier
# message de la personne.
WINDOW = timedelta(hours=24)
CHANNELS = ("whatsapp", "sms")


@dataclass
class MessagingSettings:
    default_channel: str = "whatsapp"
    fallback_sms: bool = True
    fallback_email: bool = True
    # Modèle de relance d'un plaignant hors fenêtre : {{1}} organisation, {{2}} référence.
    template_followup: str = ""
    # Modèle d'alerte d'un utilisateur : {{1}} texte de l'alerte, {{2}} lien.
    template_alert: str = ""
    # Langues dans lesquelles les modèles ont été approuvés (la première sert par défaut).
    template_languages: list[str] = field(default_factory=lambda: ["fr"])

    def template_language(self, wanted: str | None) -> str:
        languages = self.template_languages or ["fr"]
        return wanted if wanted in languages else languages[0]


def _defaults() -> MessagingSettings:
    settings = get_settings()
    languages = [
        code.strip() for code in settings.whatsapp_template_language.split(",") if code.strip()
    ]
    return MessagingSettings(
        template_followup=settings.whatsapp_template_followup,
        template_alert=settings.whatsapp_template_alert,
        template_languages=languages or ["fr"],
    )


async def load_settings(session: AsyncSession) -> MessagingSettings:
    """Valeurs du back-office, sinon celles des variables d'environnement."""
    values = _defaults()
    row = await session.scalar(select(PlatformSetting).where(PlatformSetting.key == SETTINGS_KEY))
    if row is not None:
        for key, value in row.value.items():
            if hasattr(values, key) and value is not None:
                setattr(values, key, value)
    if values.default_channel not in CHANNELS:
        values.default_channel = "whatsapp"
    return values


async def save_settings(session: AsyncSession, values: MessagingSettings) -> MessagingSettings:
    row = await session.scalar(select(PlatformSetting).where(PlatformSetting.key == SETTINGS_KEY))
    if row is None:
        row = PlatformSetting(key=SETTINGS_KEY, value={})
        session.add(row)
    row.value = asdict(values)
    await session.flush()
    return values


async def window_open(session: AsyncSession, phone: str, now: datetime | None = None) -> bool:
    """La personne a écrit sur WhatsApp depuis moins de 24 h : réponse libre admise."""
    index = phone_index(phone)
    if not index:
        return False
    since = (now or datetime.now(UTC)) - WINDOW
    found = await session.scalar(
        select(SmsMessage.id)
        .where(
            SmsMessage.phone_index == index,
            SmsMessage.channel == "whatsapp",
            SmsMessage.direction == SmsDirection.INBOUND,
            SmsMessage.created_at >= since,
        )
        .limit(1)
    )
    return found is not None


# --- Échanges avec les plaignants -----------------------------------------------------------


class _Skip(Exception):
    """Canal écarté (pas d'accord, hors fenêtre sans modèle) : on passe au suivant."""


async def send_to_complainant(
    session: AsyncSession,
    entry: FeedbackEntry,
    body: str,
    phone: str,
    channel: str = "auto",
    sent_by: UUID | None = None,
) -> list[SmsMessage]:
    """Écrit à la personne ; renvoie les messages enregistrés (le dernier fait foi).

    `channel` : "auto" (canal par défaut du back-office, puis repli SMS), "whatsapp" ou "sms".
    """
    config = await load_settings(session)
    automatic = channel == "auto"
    if automatic:
        chain = [config.default_channel]
        if config.default_channel == "whatsapp" and config.fallback_sms:
            chain.append("sms")
    else:
        chain = [channel]
    messages: list[SmsMessage] = []
    skipped: list[str] = []
    for current in chain:
        message = SmsMessage(
            organization_id=entry.organization_id,
            project_id=entry.project_id,
            feedback_id=entry.id,
            channel=current,
            direction=SmsDirection.OUTBOUND,
            phone=phone,
            body=body,
            status="queued",
            provider="",
            sent_by=sent_by,
            # Plusieurs messages dans la même transaction : l'ordre de l'échange est gardé.
            created_at=datetime.now(UTC) + timedelta(milliseconds=len(messages)),
        )
        try:
            invitation = await _attempt(session, entry, message, config, automatic)
            if invitation is not None:
                session.add(invitation)
                messages.append(invitation)
        except _Skip as reason:
            skipped.append(str(reason))
            continue
        except sms.SmsError as exc:
            message.status = "failed"
            message.error = str(exc)
        session.add(message)
        messages.append(message)
        if message.status != "failed":
            break
    if not messages:
        # Aucun canal n'a pu être tenté : on garde la trace de la tentative et de sa raison.
        failed = SmsMessage(
            organization_id=entry.organization_id,
            project_id=entry.project_id,
            feedback_id=entry.id,
            channel=chain[0],
            direction=SmsDirection.OUTBOUND,
            phone=phone,
            body=body,
            status="failed",
            provider="",
            sent_by=sent_by,
            error=skipped[0] if skipped else "",
        )
        session.add(failed)
        messages.append(failed)
    await session.flush()
    return messages


async def _attempt(
    session: AsyncSession,
    entry: FeedbackEntry,
    message: SmsMessage,
    config: MessagingSettings,
    automatic: bool,
) -> SmsMessage | None:
    """Envoie `message` ; renvoie l'invitation à répondre envoyée avant lui, s'il y en a une."""
    gateway = sms.get_gateway(channel=message.channel)
    message.provider = gateway.name
    if message.channel == "whatsapp" and gateway.name != "simulated":
        if entry.whatsapp_consent == "no":
            reason = "La personne a demandé à ne plus recevoir de messages WhatsApp (STOP)"
            if automatic:
                raise _Skip(reason)
            raise sms.SmsError(reason)
        if not await window_open(session, message.phone):
            if isinstance(gateway, sms.MetaWhatsAppGateway):
                return await _invite_to_reply(session, entry, message, gateway, config, automatic)
            if automatic:
                raise _Skip("Hors de la fenêtre de 24 h de WhatsApp")
    result = await gateway.send(message.phone, message.body)
    message.status = result.status
    message.provider_message_id = result.provider_message_id[:100]
    return None


async def _invite_to_reply(
    session: AsyncSession,
    entry: FeedbackEntry,
    message: SmsMessage,
    gateway: sms.MetaWhatsAppGateway,
    config: MessagingSettings,
    automatic: bool,
) -> SmsMessage:
    """Hors fenêtre : modèle de relance (avec l'accord de la personne), puis le texte attend."""
    no_template = (
        "Hors de la fenêtre de 24 h de WhatsApp : définissez le modèle de relance dans le "
        "back-office (Messagerie)"
    )
    if entry.whatsapp_consent != "yes":
        reason = "Hors de la fenêtre de 24 h de WhatsApp et sans accord enregistré de la personne"
        if automatic:
            raise _Skip(reason)
        raise sms.SmsError(reason)
    if not config.template_followup:
        if automatic:
            raise _Skip(no_template)
        raise sms.SmsError(no_template)
    organization = await session.get(Organization, entry.organization_id)
    language = config.template_language(organization.default_language if organization else None)
    result = await gateway.send_template(
        message.phone,
        config.template_followup,
        language,
        [organization.name if organization else "", entry.reference],
    )
    invitation = SmsMessage(
        organization_id=entry.organization_id,
        project_id=entry.project_id,
        feedback_id=entry.id,
        channel="whatsapp",
        direction=SmsDirection.OUTBOUND,
        phone=message.phone,
        body=tr(
            "Invitation à répondre (modèle WhatsApp « {template} »)",
            language,
            template=config.template_followup,
        ),
        status=result.status,
        provider=gateway.name,
        provider_message_id=result.provider_message_id[:100],
        template=config.template_followup,
        sent_by=message.sent_by,
        created_at=(message.created_at or datetime.now(UTC)) - timedelta(microseconds=1),
    )
    # Le texte de l'équipe part dès que la personne répond (app/services/sms.py).
    message.status = "pending"
    return invitation


# --- Alertes aux utilisateurs ---------------------------------------------------------------


async def alert_by_phone(
    session: AsyncSession, user: User, text: str, link: str, language: str
) -> str | None:
    """Alerte sur le téléphone de la personne : WhatsApp puis SMS. Renvoie le canal utilisé,
    ou None (rien n'est parti : l'appelant se replie sur l'e-mail)."""
    phone = sms.normalize_phone(user.phone or "")
    if not (user.phone_alerts and phone):
        return None
    config = await load_settings(session)
    order = ["whatsapp", "sms"] if config.default_channel == "whatsapp" else ["sms", "whatsapp"]
    if not config.fallback_sms:
        order = order[:1]
    for channel in order:
        gateway = sms.real_gateway(channel)
        if gateway is None:
            continue
        try:
            if isinstance(gateway, sms.MetaWhatsAppGateway):
                if not config.template_alert:
                    continue
                await gateway.send_template(
                    phone,
                    config.template_alert,
                    config.template_language(language),
                    [text[:900], link],
                )
            else:
                await gateway.send(phone, f"{text[: sms.MAX_BODY_CHARS - len(link) - 2]}\n{link}")
        except sms.SmsError:
            continue
        return channel
    return None

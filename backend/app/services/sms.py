"""Passerelle SMS et WhatsApp de la redevabilité : écrire aux personnes qui ont fait un retour
et recevoir leurs messages.

Chaque canal a son prestataire :
- SMS (`SMS_PROVIDER`) : "simulated" (par défaut, rien ne part), "twilio" ou "africastalking" ;
- WhatsApp (`WHATSAPP_PROVIDER`) : "auto" (par défaut : WhatsApp Cloud API de Meta dès que
  WHATSAPP_TOKEN et WHATSAPP_PHONE_NUMBER_ID sont renseignés, sinon simulé), "meta", "twilio"
  ou "simulated".
Chaque adaptateur sait envoyer un message et lire la requête que le prestataire adresse à
l'URL de réception.
"""

import hashlib
import hmac
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal, Protocol
from uuid import UUID, uuid4

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.crypto import phone_index
from app.i18n import tr
from app.models import (
    FeedbackCategory,
    FeedbackChannel,
    FeedbackEntry,
    FeedbackStatus,
    Organization,
    Project,
    SmsDirection,
    SmsMessage,
)
from app.services import audit

Channel = Literal["sms", "whatsapp"]
CHANNEL_LABELS: dict[str, str] = {"sms": "SMS", "whatsapp": "WhatsApp"}
# Quatre segments SMS au plus : au-delà, le coût et le risque de coupure augmentent.
MAX_BODY_CHARS = 640
TIMEOUT = httpx.Timeout(15.0)


class SmsError(Exception):
    """Envoi refusé ou prestataire injoignable ; le message est lisible par l'utilisateur."""


@dataclass
class SendResult:
    provider_message_id: str
    status: str = "sent"


@dataclass
class InboundSms:
    phone: str
    body: str
    provider_message_id: str = ""


class SmsGateway(Protocol):
    name: str
    channel: str

    async def send(self, to: str, body: str) -> SendResult: ...

    def parse_inbound(self, data: Mapping[str, Any]) -> list[InboundSms]: ...


def normalize_phone(value: str) -> str | None:
    """« +243 99 000-0000 » → « +243990000000 » ; None si ce n'est pas un numéro."""
    phone = re.sub(r"[\s().\-/]", "", value or "")
    if phone.lower().startswith("whatsapp:"):
        phone = phone[len("whatsapp:") :]
    if phone.startswith("00"):
        phone = "+" + phone[2:]
    return phone if re.fullmatch(r"\+?\d{8,15}", phone) else None


def _required(data: Mapping[str, Any], *keys: str) -> str:
    for key in keys:
        if data.get(key):
            return str(data[key])
    raise SmsError(f"Champ « {keys[0]} » absent de la requête du prestataire")


class SimulatedGateway:
    """Aucun envoi réel : le message est enregistré comme envoyé."""

    name = "simulated"

    def __init__(self, channel: str = "sms") -> None:
        self.channel = channel

    async def send(self, to: str, body: str) -> SendResult:
        return SendResult(provider_message_id=f"sim-{uuid4().hex[:12]}")

    def parse_inbound(self, data: Mapping[str, Any]) -> list[InboundSms]:
        return [
            InboundSms(
                phone=_required(data, "from", "phone"),
                body=_required(data, "text", "body"),
                provider_message_id=str(data.get("id", "")),
            )
        ]


class TwilioGateway:
    """SMS Twilio ; avec `whatsapp=True`, la même API sur un numéro WhatsApp Twilio."""

    name = "twilio"

    def __init__(
        self,
        account_sid: str,
        auth_token: str,
        sender: str,
        transport: httpx.AsyncBaseTransport | None = None,
        whatsapp: bool = False,
    ) -> None:
        self.account_sid = account_sid
        self.auth_token = auth_token
        self.sender = sender
        self.transport = transport
        self.channel = "whatsapp" if whatsapp else "sms"

    def _address(self, phone: str) -> str:
        return f"whatsapp:{phone}" if self.channel == "whatsapp" else phone

    async def send(self, to: str, body: str) -> SendResult:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json"
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=TIMEOUT) as client:
                r = await client.post(
                    url,
                    auth=(self.account_sid, self.auth_token),
                    data={
                        "To": self._address(to),
                        "From": self._address(self.sender),
                        "Body": body,
                    },
                )
        except httpx.HTTPError as exc:
            raise SmsError("Twilio est injoignable, réessayez plus tard") from exc
        data = r.json() if r.content else {}
        if r.status_code >= 400:
            raise SmsError(f"Twilio a refusé l'envoi : {data.get('message', r.status_code)}")
        return SendResult(provider_message_id=str(data.get("sid", "")))

    def parse_inbound(self, data: Mapping[str, Any]) -> list[InboundSms]:
        return [
            InboundSms(
                phone=_required(data, "From").removeprefix("whatsapp:"),
                body=str(data.get("Body", "")),
                provider_message_id=str(data.get("MessageSid", "")),
            )
        ]


class AfricasTalkingGateway:
    name = "africastalking"
    channel = "sms"

    def __init__(
        self,
        username: str,
        api_key: str,
        sender: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.username = username
        self.api_key = api_key
        self.sender = sender
        self.transport = transport

    async def send(self, to: str, body: str) -> SendResult:
        host = (
            "api.sandbox.africastalking.com"
            if self.username == "sandbox"
            else "api.africastalking.com"
        )
        form = {"username": self.username, "to": to, "message": body}
        if self.sender:
            form["from"] = self.sender
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=TIMEOUT) as client:
                r = await client.post(
                    f"https://{host}/version1/messaging",
                    headers={"apiKey": self.api_key, "Accept": "application/json"},
                    data=form,
                )
        except httpx.HTTPError as exc:
            raise SmsError("Africa's Talking est injoignable, réessayez plus tard") from exc
        if r.status_code >= 400:
            raise SmsError(f"Africa's Talking a refusé l'envoi : {r.text[:200]}")
        recipients = r.json().get("SMSMessageData", {}).get("Recipients", [])
        # 100 : traité, 101 : envoyé, 102 : en file d'attente.
        if not recipients or recipients[0].get("statusCode") not in (100, 101, 102):
            status = recipients[0].get("status") if recipients else "aucun destinataire"
            raise SmsError(f"Africa's Talking a refusé l'envoi : {status}")
        return SendResult(provider_message_id=str(recipients[0].get("messageId", "")))

    def parse_inbound(self, data: Mapping[str, Any]) -> list[InboundSms]:
        return [
            InboundSms(
                phone=_required(data, "from"),
                body=str(data.get("text", "")),
                provider_message_id=str(data.get("id", "")),
            )
        ]


@dataclass
class StatusUpdate:
    """Accusé du prestataire sur un message envoyé : sent, delivered, read ou failed."""

    provider_message_id: str
    status: str
    error: str = ""


# Ordre des statuts : un accusé arrivé en retard ne fait pas reculer un message déjà lu.
STATUS_RANK = {"queued": 0, "pending": 0, "sent": 1, "delivered": 2, "read": 3}

# Types de message WhatsApp sans texte : on garde une mention, pas le contenu (pas de fichier
# téléchargé depuis Meta).
MEDIA_LABELS = {
    "image": "image",
    "audio": "message vocal",
    "video": "vidéo",
    "document": "document",
    "sticker": "autocollant",
    "location": "position",
    "contacts": "fiche contact",
}


class MetaWhatsAppGateway:
    """WhatsApp Cloud API de Meta (WhatsApp Business Platform).

    Hors de la fenêtre de 24 h qui suit le dernier message de la personne, Meta n'accepte
    qu'un modèle de message approuvé (`send_template`) : un envoi libre est alors refusé.
    """

    name = "meta"
    channel = "whatsapp"

    def __init__(
        self,
        access_token: str,
        phone_number_id: str,
        app_secret: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        api_version: str = "v23.0",
        business_account_id: str | None = None,
    ) -> None:
        self.access_token = access_token
        self.phone_number_id = phone_number_id
        self.app_secret = app_secret
        self.transport = transport
        self.api_version = api_version
        self.business_account_id = business_account_id

    @property
    def base_url(self) -> str:
        return f"https://graph.facebook.com/{self.api_version}"

    async def _request(
        self, method: str, path: str, json: dict[str, Any] | None = None, **params: str
    ) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=TIMEOUT) as client:
                r = await client.request(
                    method,
                    f"{self.base_url}/{path}",
                    headers={"Authorization": f"Bearer {self.access_token}"},
                    json=json,
                    params=params or None,
                )
        except httpx.HTTPError as exc:
            raise SmsError("WhatsApp (Meta) est injoignable, réessayez plus tard") from exc
        try:
            data = r.json() if r.content else {}
        except ValueError:
            data = {}
        if r.status_code >= 400:
            error = data.get("error", {}) if isinstance(data, dict) else {}
            detail = error.get("error_user_msg") or error.get("message") or r.status_code
            code = error.get("code")
            raise SmsError(
                f"WhatsApp (Meta) a refusé la demande : {detail}"
                + (f" (code {code})" if code else "")
            )
        return data if isinstance(data, dict) else {}

    async def _post_message(self, to: str, payload: dict[str, Any]) -> SendResult:
        data = await self._request(
            "POST",
            f"{self.phone_number_id}/messages",
            json={
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": to.lstrip("+"),
                **payload,
            },
        )
        messages = data.get("messages") or [{}]
        return SendResult(provider_message_id=str(messages[0].get("id", "")))

    async def send(self, to: str, body: str) -> SendResult:
        return await self._post_message(
            to, {"type": "text", "text": {"preview_url": False, "body": body}}
        )

    async def send_template(
        self, to: str, name: str, language: str, parameters: Sequence[str] = ()
    ) -> SendResult:
        """Modèle approuvé ; `parameters` remplit {{1}}, {{2}}… du corps du modèle."""
        template: dict[str, Any] = {"name": name, "language": {"code": language}}
        if parameters:
            template["components"] = [
                {
                    "type": "body",
                    "parameters": [
                        # Meta refuse les retours à la ligne et les longues suites d'espaces
                        # dans un paramètre.
                        {"type": "text", "text": " ".join(p.split())[:1000] or "-"}
                        for p in parameters
                    ],
                }
            ]
        return await self._post_message(to, {"type": "template", "template": template})

    async def phone_number(self) -> dict[str, Any]:
        """Numéro déclaré chez Meta : nom affiché, qualité, statut de vérification."""
        return await self._request(
            "GET",
            self.phone_number_id,
            fields="display_phone_number,verified_name,quality_rating,code_verification_status,"
            "name_status,messaging_limit_tier,platform_type,throughput",
        )

    async def templates(self) -> list[dict[str, Any]]:
        """Modèles du compte WhatsApp Business (nom, langue, catégorie, statut d'approbation)."""
        if not self.business_account_id:
            raise SmsError(
                "WHATSAPP_BUSINESS_ACCOUNT_ID manquant : impossible de lister les modèles"
            )
        data = await self._request(
            "GET",
            f"{self.business_account_id}/message_templates",
            fields="name,language,category,status",
            limit="100",
        )
        return list(data.get("data") or [])

    def verify_signature(self, raw_body: bytes, signature: str | None) -> bool:
        """En-tête X-Hub-Signature-256 ; sans secret d'application configuré, pas de contrôle."""
        if not self.app_secret:
            return True
        expected = hmac.new(self.app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(f"sha256={expected}", signature or "")

    def parse_inbound(self, data: Mapping[str, Any]) -> list[InboundSms]:
        # Une notification peut regrouper plusieurs messages, ou seulement des accusés
        # (remis, lu), lus par `parse_statuses`.
        found: list[InboundSms] = []
        for value in _meta_values(data):
            for message in value.get("messages") or []:
                kind = str(message.get("type", ""))
                if kind == "text":
                    body = str((message.get("text") or {}).get("body", ""))
                elif kind == "button":
                    body = str((message.get("button") or {}).get("text", ""))
                elif kind == "interactive":
                    reply = message.get("interactive") or {}
                    picked = reply.get("button_reply") or reply.get("list_reply") or {}
                    body = str(picked.get("title", ""))
                elif kind in MEDIA_LABELS:
                    caption = str((message.get(kind) or {}).get("caption", "") or "")
                    body = f"[{MEDIA_LABELS[kind]}]" + (f" {caption}" if caption else "")
                else:
                    continue
                found.append(
                    InboundSms(
                        phone="+" + str(message.get("from", "")).lstrip("+"),
                        body=body,
                        provider_message_id=str(message.get("id", "")),
                    )
                )
        return found

    def parse_statuses(self, data: Mapping[str, Any]) -> list[StatusUpdate]:
        found: list[StatusUpdate] = []
        for value in _meta_values(data):
            for item in value.get("statuses") or []:
                errors = item.get("errors") or []
                error = ""
                if errors:
                    first = errors[0]
                    detail = (first.get("error_data") or {}).get("details") or first.get("title")
                    error = f"{detail or first.get('message', '')} (code {first.get('code')})"
                found.append(
                    StatusUpdate(
                        provider_message_id=str(item.get("id", "")),
                        status=str(item.get("status", "")),
                        error=error,
                    )
                )
        return found


def _meta_values(data: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    values: list[Mapping[str, Any]] = []
    for entry in data.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value")
            if isinstance(value, Mapping):
                values.append(value)
    return values


def get_gateway(settings: Settings | None = None, channel: str = "sms") -> SmsGateway:
    settings = settings or get_settings()
    if channel == "whatsapp":
        return _whatsapp_gateway(settings)
    provider = settings.sms_provider.strip().lower()
    if provider == "twilio":
        if not (settings.twilio_account_sid and settings.twilio_auth_token and settings.sms_sender):
            raise SmsError(
                "Twilio n'est pas configuré : TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN et SMS_SENDER"
            )
        return TwilioGateway(
            settings.twilio_account_sid, settings.twilio_auth_token, settings.sms_sender
        )
    if provider == "africastalking":
        if not (settings.africastalking_username and settings.africastalking_api_key):
            raise SmsError(
                "Africa's Talking n'est pas configuré : "
                "AFRICASTALKING_USERNAME et AFRICASTALKING_API_KEY"
            )
        return AfricasTalkingGateway(
            settings.africastalking_username, settings.africastalking_api_key, settings.sms_sender
        )
    if provider == "simulated":
        return SimulatedGateway()
    raise SmsError(f"Prestataire SMS inconnu : {settings.sms_provider}")


def whatsapp_provider(settings: Settings | None = None) -> str:
    """Prestataire WhatsApp en service ; "auto" devient "meta" dès que Meta est configuré."""
    settings = settings or get_settings()
    provider = settings.whatsapp_provider.strip().lower() or "auto"
    if provider == "auto":
        configured = settings.whatsapp_token and settings.whatsapp_phone_number_id
        return "meta" if configured else "simulated"
    return provider


def meta_gateway(settings: Settings | None = None) -> MetaWhatsAppGateway:
    settings = settings or get_settings()
    if not (settings.whatsapp_token and settings.whatsapp_phone_number_id):
        raise SmsError(
            "WhatsApp (Meta) n'est pas configuré : WHATSAPP_TOKEN et WHATSAPP_PHONE_NUMBER_ID"
        )
    return MetaWhatsAppGateway(
        settings.whatsapp_token,
        settings.whatsapp_phone_number_id,
        settings.whatsapp_app_secret,
        api_version=settings.whatsapp_api_version,
        business_account_id=settings.whatsapp_business_account_id,
    )


def _whatsapp_gateway(settings: Settings) -> SmsGateway:
    provider = whatsapp_provider(settings)
    if provider == "twilio":
        if not (
            settings.twilio_account_sid
            and settings.twilio_auth_token
            and settings.twilio_whatsapp_sender
        ):
            raise SmsError(
                "WhatsApp par Twilio n'est pas configuré : TWILIO_ACCOUNT_SID, "
                "TWILIO_AUTH_TOKEN et TWILIO_WHATSAPP_SENDER"
            )
        return TwilioGateway(
            settings.twilio_account_sid,
            settings.twilio_auth_token,
            settings.twilio_whatsapp_sender,
            whatsapp=True,
        )
    if provider == "meta":
        return meta_gateway(settings)
    if provider == "simulated":
        return SimulatedGateway("whatsapp")
    raise SmsError(f"Prestataire WhatsApp inconnu : {settings.whatsapp_provider}")


def real_gateway(channel: str, settings: Settings | None = None) -> SmsGateway | None:
    """Passerelle qui envoie vraiment (ni simulée ni mal configurée), sinon None."""
    try:
        gateway = get_gateway(settings, channel)
    except SmsError:
        return None
    return None if gateway.name == "simulated" else gateway


# --- Réception ---------------------------------------------------------------------------


# Délai pendant lequel une réponse rejoint le dernier échange avec ce numéro.
REPLY_WINDOW_DAYS = 30
# Mots qui retirent l'accord WhatsApp de la personne (désinscription).
STOP_WORDS = {"stop", "arret", "arrêt", "stop whatsapp", "desabonner", "désabonner", "unsubscribe"}


def is_stop(text: str) -> bool:
    return " ".join(text.lower().split()).strip(" .!") in STOP_WORDS


async def next_reference(session: AsyncSession, project_id: UUID) -> str:
    count = await session.scalar(select(func.count()).where(FeedbackEntry.project_id == project_id))
    return f"RET-{(count or 0) + 1:04d}"


async def route_inbound(
    session: AsyncSession, inbound: InboundSms, provider: str, channel: str = "sms"
) -> SmsMessage:
    """Range un SMS ou message WhatsApp reçu (session système : on ne sait pas encore de quelle
    organisation il vient).

    1. Le numéro a reçu un message (SMS ou WhatsApp) depuis moins de REPLY_WINDOW_DAYS jours
       au sujet d'un retour non clôturé : la réponse rejoint cet échange.
    2. Sinon, un message qui commence par le code d'un projet crée un nouveau retour,
       confidentiel jusqu'à sa qualification.
    3. Sinon il est conservé sans organisation, invisible des utilisateurs.
    """
    if inbound.provider_message_id:
        duplicate = await session.scalar(
            select(SmsMessage).where(
                SmsMessage.channel == channel,
                SmsMessage.provider == provider,
                SmsMessage.provider_message_id == inbound.provider_message_id,
                SmsMessage.direction == SmsDirection.INBOUND,
            )
        )
        if duplicate is not None:  # le prestataire renvoie une notification déjà reçue
            return duplicate

    phone = normalize_phone(inbound.phone) or inbound.phone.strip()[:32]
    text = inbound.body.strip()
    message = SmsMessage(
        channel=channel,
        direction=SmsDirection.INBOUND,
        phone=phone,
        body=text,
        status="received",
        provider=provider,
        provider_message_id=inbound.provider_message_id[:100],
    )
    # Une réponse ne rejoint qu'un échange récent sur un retour encore ouvert : un numéro
    # partagé ou réattribué ne doit pas verser un nouveau message dans un ancien dossier.
    last = await session.scalar(
        select(SmsMessage)
        .join(FeedbackEntry, FeedbackEntry.id == SmsMessage.feedback_id)
        .where(
            SmsMessage.phone_index == phone_index(phone),
            SmsMessage.direction == SmsDirection.OUTBOUND,
            SmsMessage.created_at >= datetime.now(UTC) - timedelta(days=REPLY_WINDOW_DAYS),
            FeedbackEntry.status != FeedbackStatus.CLOSED,
        )
        .order_by(SmsMessage.created_at.desc())
        .limit(1)
    )
    acknowledge: FeedbackEntry | None = None
    if last is not None:
        message.organization_id = last.organization_id
        message.project_id = last.project_id
        message.feedback_id = last.feedback_id
    else:
        code, _, rest = text.partition(" ")
        projects = (
            list(
                await session.scalars(
                    select(Project).where(func.upper(Project.code) == code.upper())
                )
            )
            if code
            else []
        )
        # Un code porté par plusieurs organisations ne permet pas de choisir : on s'abstient.
        if len(projects) == 1:
            project = projects[0]
            entry = FeedbackEntry(
                organization_id=project.organization_id,
                project_id=project.id,
                reference=await next_reference(session, project.id),
                received_on=date.today(),
                channel=FeedbackChannel.SMS,
                # À qualifier par l'équipe, comme tout retour reçu sans saisie. Confidentiel
                # tant qu'un responsable ne l'a pas lu : il peut signaler un abus ou une fraude.
                category=FeedbackCategory.OTHER,
                sensitive=True,
                description=rest.strip() or text,
                contact=phone,
            )
            session.add(entry)
            await session.flush()
            audit.record(
                session,
                organization_id=project.organization_id,
                actor_id=None,
                action="feedback.recorded",
                entity_type="feedback",
                entity_id=entry.id,
                data={"reference": entry.reference, "channel": channel},
            )
            message.organization_id = project.organization_id
            message.project_id = project.id
            message.feedback_id = entry.id
            acknowledge = entry
            # Retours créés pendant cette requête : triés après l'enregistrement
            # (app/services/triage.py).
            session.info.setdefault("new_feedback", []).append(entry.id)
    session.add(message)
    await session.flush()
    stop = False
    if channel == "whatsapp" and message.feedback_id is not None:
        current = await session.get(FeedbackEntry, message.feedback_id)
        if current is not None:
            stop = is_stop(text)
            # Écrire sur WhatsApp vaut accord pour la réponse ; STOP le retire.
            current.whatsapp_consent = "no" if stop else "yes"
            current.whatsapp_consent_at = datetime.now(UTC)
    if stop and message.feedback_id is not None:
        await _confirm_stop(session, message)
    elif acknowledge is not None:
        await _acknowledge(session, acknowledge, phone, channel)
    elif channel == "whatsapp" and message.feedback_id is not None:
        await send_pending(session, message.feedback_id, phone)
    return message


async def _outbound(
    session: AsyncSession, source: SmsMessage, phone: str, text: str, channel: str
) -> SmsMessage:
    """Réponse automatique (sans auteur) dans l'échange de `source` ; un échec est enregistré
    dans l'échange, sans bloquer la réception."""
    reply = SmsMessage(
        organization_id=source.organization_id,
        project_id=source.project_id,
        feedback_id=source.feedback_id,
        channel=channel,
        direction=SmsDirection.OUTBOUND,
        phone=phone,
        body=text,
        status="queued",
        provider="",
        # Après le message reçu, même dans la même transaction (now() y est figé).
        created_at=datetime.now(UTC) + timedelta(milliseconds=1),
    )
    try:
        gateway = get_gateway(channel=channel)
        reply.provider = gateway.name
        result = await gateway.send(phone, text)
        reply.status = result.status
        reply.provider_message_id = result.provider_message_id[:100]
    except SmsError as exc:
        reply.status = "failed"
        reply.error = str(exc)
    session.add(reply)
    await session.flush()
    return reply


async def _confirm_stop(session: AsyncSession, message: SmsMessage) -> None:
    organization = (
        await session.get(Organization, message.organization_id)
        if message.organization_id
        else None
    )
    lang = organization.default_language if organization else "fr"
    text = tr(
        "C'est noté : vous ne recevrez plus de messages WhatsApp de notre part au sujet de ce "
        "retour. Écrivez-nous à nouveau sur WhatsApp si vous changez d'avis.",
        lang,
    )
    await _outbound(session, message, message.phone, text, "whatsapp")


async def send_pending(session: AsyncSession, feedback_id: UUID, phone: str) -> int:
    """La personne vient d'écrire sur WhatsApp : la fenêtre de 24 h est ouverte, les messages
    de l'équipe qui attendaient sa réponse (statut « pending ») partent maintenant."""
    pending = list(
        await session.scalars(
            select(SmsMessage)
            .where(
                SmsMessage.feedback_id == feedback_id,
                SmsMessage.channel == "whatsapp",
                SmsMessage.direction == SmsDirection.OUTBOUND,
                SmsMessage.status == "pending",
            )
            .order_by(SmsMessage.created_at)
        )
    )
    if not pending:
        return 0
    try:
        gateway = get_gateway(channel="whatsapp")
    except SmsError:
        return 0
    for message in pending:
        try:
            result = await gateway.send(phone, message.body)
            message.status = result.status
            message.provider = gateway.name
            message.provider_message_id = result.provider_message_id[:100]
            message.error = ""
        except SmsError as exc:
            message.status = "failed"
            message.error = str(exc)
        message.status_at = datetime.now(UTC)
    await session.flush()
    return len(pending)


async def apply_statuses(
    session: AsyncSession, updates: Sequence[StatusUpdate], provider: str
) -> int:
    """Accusés de remise et de lecture : met à jour les messages envoyés concernés."""
    changed = 0
    for update in updates:
        if not update.provider_message_id or not update.status:
            continue
        message = await session.scalar(
            select(SmsMessage).where(
                SmsMessage.provider == provider,
                SmsMessage.provider_message_id == update.provider_message_id[:100],
                SmsMessage.direction == SmsDirection.OUTBOUND,
            )
        )
        if message is None:
            continue
        if update.status == "failed":
            message.status = "failed"
            message.error = update.error or message.error
        elif STATUS_RANK.get(update.status, -1) > STATUS_RANK.get(message.status, -1):
            message.status = update.status
        else:
            continue
        message.status_at = datetime.now(UTC)
        changed += 1
    await session.flush()
    return changed


async def _acknowledge(
    session: AsyncSession, entry: FeedbackEntry, phone: str, channel: str
) -> None:
    """Accusé de réception et information de la personne (RGPD, art. 13), si l'espace l'a
    activé. Un échec d'envoi est enregistré dans l'échange, sans bloquer la réception."""
    organization = await session.get(Organization, entry.organization_id)
    if organization is None or not organization.sms_acknowledgement:
        return
    source = SmsMessage(
        organization_id=entry.organization_id, project_id=entry.project_id, feedback_id=entry.id
    )
    await _outbound(
        session,
        source,
        phone,
        acknowledgement_text(organization, entry.reference, channel),
        channel,
    )


def acknowledgement_text(organization: Organization, reference: str, channel: str = "sms") -> str:
    """Accusé de réception, dans la langue de l'organisation (la personne n'a pas de compte)."""
    lang = organization.default_language
    rights = (
        tr(
            " Pour consulter ou faire effacer vos données : {contact}.",
            lang,
            contact=organization.privacy_contact,
        )
        if organization.privacy_contact
        else ""
    )
    text = tr(
        "{name} : message reçu (réf. {reference}). Il sera traité de façon confidentielle ; vos "
        "données ne servent qu'à y répondre.{rights} Répondez à ce numéro pour ajouter des "
        "précisions.",
        lang,
        name=organization.name,
        reference=reference,
        rights=rights,
    )
    if channel == "whatsapp":
        text += tr(" Répondez STOP pour ne plus recevoir de messages WhatsApp.", lang)
    return text


async def summaries(session: AsyncSession, project_id: UUID) -> dict[UUID, tuple[int, bool]]:
    """Par retour : nombre de messages, et si le dernier vient de la personne (réponse attendue)."""
    rows = await session.execute(
        select(SmsMessage.feedback_id, SmsMessage.direction, SmsMessage.sent_by)
        .where(SmsMessage.project_id == project_id, SmsMessage.feedback_id.is_not(None))
        .order_by(SmsMessage.created_at)
    )
    result: dict[UUID, tuple[int, bool]] = {}
    for feedback_id, direction, sent_by in rows:
        if feedback_id is None:
            continue
        count, awaiting = result.get(feedback_id, (0, False))
        # L'accusé de réception automatique (sans auteur) ne répond pas à la personne.
        if direction == SmsDirection.INBOUND:
            awaiting = True
        elif sent_by is not None:
            awaiting = False
        result[feedback_id] = (count + 1, awaiting)
    return result

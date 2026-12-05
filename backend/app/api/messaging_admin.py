"""Back-office : messagerie de la plateforme (WhatsApp par défaut, SMS, e-mail).

État de la configuration (sans aucun secret), réglages sans secret (canal par défaut, replis,
modèles WhatsApp), vérification du numéro auprès de Meta et envoi d'essai.
"""

import asyncio
import smtplib
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import func, select

from app.api.admin import PlatformAdmin, PlatformOwner
from app.api.deps import SessionDep
from app.api.sms import verify_token
from app.core.config import get_settings
from app.models import SmsDirection, SmsMessage, User
from app.schemas.messaging import (
    ChannelCount,
    EmailStatus,
    MessagingCheck,
    MessagingOverview,
    MessagingSettingsIO,
    MessagingTestIn,
    MessagingTestOut,
    SmsStatus,
    WhatsAppStatus,
)
from app.services import audit, mailer, messaging, sms

router = APIRouter(prefix="/admin/messaging", tags=["administration"])

META_STATUS_URL = "https://metastatus.com/"


def _settings_io(values: messaging.MessagingSettings) -> MessagingSettingsIO:
    return MessagingSettingsIO.model_validate(values.__dict__)


@router.get("", response_model=MessagingOverview)
async def overview(_: PlatformAdmin, session: SessionDep) -> MessagingOverview:
    settings = get_settings()
    whatsapp_error = sms_error = ""
    try:
        whatsapp_provider = sms.get_gateway(settings, "whatsapp").name
    except sms.SmsError as exc:
        whatsapp_provider, whatsapp_error = sms.whatsapp_provider(settings), str(exc)
    try:
        sms_provider = sms.get_gateway(settings, "sms").name
    except sms.SmsError as exc:
        sms_provider, sms_error = settings.sms_provider, str(exc)
    rows = await session.execute(
        select(SmsMessage.channel, SmsMessage.status, func.count())
        .where(
            SmsMessage.direction == SmsDirection.OUTBOUND,
            SmsMessage.created_at >= datetime.now(UTC) - timedelta(days=30),
        )
        .group_by(SmsMessage.channel, SmsMessage.status)
        .order_by(SmsMessage.channel, SmsMessage.status)
    )
    phone_users = await session.scalar(
        select(func.count()).where(User.phone_alerts.is_(True), User.is_active.is_(True))
    )
    return MessagingOverview(
        settings=_settings_io(await messaging.load_settings(session)),
        whatsapp=WhatsAppStatus(
            provider=whatsapp_provider,
            error=whatsapp_error,
            token_set=bool(settings.whatsapp_token),
            phone_number_id_set=bool(settings.whatsapp_phone_number_id),
            business_account_id_set=bool(settings.whatsapp_business_account_id),
            app_secret_set=bool(settings.whatsapp_app_secret),
            verify_token_set=bool(verify_token()),
            api_version=settings.whatsapp_api_version,
            webhook_url=f"{settings.public_url.rstrip('/')}/api/v1/whatsapp/webhook",
            webhook_ready=bool(
                whatsapp_provider == "meta" and settings.whatsapp_app_secret and verify_token()
            ),
        ),
        sms=SmsStatus(
            provider=sms_provider, simulated=sms_provider == "simulated", error=sms_error
        ),
        email=EmailStatus(
            configured=mailer.enabled(),
            host=settings.smtp_host,
            port=settings.smtp_port,
            security=mailer.security(),
            sender=mailer.sender(),
            user_set=bool(settings.smtp_user),
            password_set=bool(settings.smtp_password),
        ),
        meta_status_url=META_STATUS_URL,
        last_30_days=[
            ChannelCount(channel=channel, status=status_, count=count)
            for channel, status_, count in rows.all()
        ],
        users_with_phone_alerts=phone_users or 0,
    )


@router.put("/settings", response_model=MessagingSettingsIO)
async def update_settings(
    body: MessagingSettingsIO, admin: PlatformOwner, session: SessionDep
) -> MessagingSettingsIO:
    values = messaging.MessagingSettings(**body.model_dump())
    await messaging.save_settings(session, values)
    audit.platform(
        session,
        actor_id=admin.id,
        action="messaging.update_settings",
        entity_type="messaging",
        data=body.model_dump(),
    )
    await session.commit()
    return _settings_io(values)


@router.post("/check", response_model=MessagingCheck)
async def check(_: PlatformAdmin) -> MessagingCheck:
    """Interroge Meta : numéro (nom affiché, qualité, vérification) et modèles du compte."""
    try:
        gateway = sms.meta_gateway()
        phone = await gateway.phone_number()
    except sms.SmsError as exc:
        return MessagingCheck(ok=False, error=str(exc))
    result = MessagingCheck(ok=True, phone=phone)
    try:
        result.templates = await gateway.templates()
    except sms.SmsError as exc:
        result.templates_error = str(exc)
    return result


@router.post("/test", response_model=MessagingTestOut)
async def send_test(
    body: MessagingTestIn, admin: PlatformOwner, session: SessionDep
) -> MessagingTestOut:
    """Envoi d'essai à un numéro ou une adresse donnés par l'équipe de la plateforme ; inscrit
    au journal de la plateforme avec le destinataire masqué."""
    result = await _send_test(body)
    to = body.to.strip()
    audit.platform(
        session,
        actor_id=admin.id,
        action="messaging.send_test",
        entity_type="messaging",
        data={"channel": body.channel, "to": f"…{to[-4:]}", "ok": result.ok},
    )
    await session.commit()
    return result


async def _send_test(body: MessagingTestIn) -> MessagingTestOut:
    app = get_settings().app_name
    text = f"{app} : message d'essai / test message."
    if body.channel == "email":
        if not mailer.enabled():
            return MessagingTestOut(ok=False, detail="SMTP_HOST n'est pas renseigné")
        message = mailer.build(body.to.strip(), f"{app} : essai d'envoi", text)
        try:
            await asyncio.to_thread(mailer.send_now, message)
        except (OSError, smtplib.SMTPException) as exc:
            return MessagingTestOut(ok=False, detail=f"{type(exc).__name__} : {exc}")
        return MessagingTestOut(ok=True)
    phone = sms.normalize_phone(body.to)
    if phone is None:
        return MessagingTestOut(ok=False, detail="Numéro de téléphone invalide (ex. +243990000000)")
    try:
        gateway = sms.get_gateway(channel=body.channel)
        if isinstance(gateway, sms.MetaWhatsAppGateway):
            # Hors fenêtre de 24 h, Meta n'accepte qu'un modèle : celui d'essai par défaut.
            template = body.template.strip() or "hello_world"
            language = body.language.strip() or ("en_US" if template == "hello_world" else "fr")
            result = await gateway.send_template(phone, template, language)
        else:
            result = await gateway.send(phone, text)
    except sms.SmsError as exc:
        return MessagingTestOut(ok=False, detail=str(exc))
    return MessagingTestOut(ok=True, provider_message_id=result.provider_message_id)

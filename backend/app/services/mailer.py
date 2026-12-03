"""Envoi d'e-mails par SMTP. Sans SMTP_HOST configuré, rien ne part.

Variables lues (fichier .env, transmises aux services api et worker par docker-compose.yml) :
SMTP_HOST, SMTP_PORT (587 par défaut), SMTP_USER, SMTP_PASSWORD, SMTP_FROM (sinon SMTP_USER) et
SMTP_SECURITY : "auto" (SSL sur le port 465, STARTTLS sinon), "starttls", "ssl" ou "none".
Essai : `docker compose exec api python -m app.scripts.test_email vous@exemple.org`.
"""

import asyncio
import logging
import smtplib
from email.message import EmailMessage

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def enabled() -> bool:
    return bool(get_settings().smtp_host)


def security() -> str:
    """Chiffrement effectivement utilisé : starttls, ssl ou none."""
    settings = get_settings()
    mode = (settings.smtp_security or "auto").strip().lower()
    if mode == "auto":
        return "ssl" if settings.smtp_port == 465 else "starttls"
    return mode if mode in ("starttls", "ssl", "none") else "starttls"


def _connect() -> smtplib.SMTP:
    settings = get_settings()
    mode = security()
    smtp: smtplib.SMTP
    if mode == "ssl":
        smtp = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=20)
    else:
        smtp = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20)
        if mode == "starttls":
            smtp.starttls()
    return smtp


def sender() -> str:
    settings = get_settings()
    return settings.smtp_from or settings.smtp_user


def send_now(message: EmailMessage) -> None:
    """Envoi synchrone ; les erreurs remontent (script d'essai, back-office)."""
    settings = get_settings()
    with _connect() as smtp:
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(message)


def build(to: str, subject: str, body: str) -> EmailMessage:
    message = EmailMessage()
    message["From"] = sender()
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    return message


async def send(to: str, subject: str, body: str) -> bool:
    if not enabled():
        return False
    try:
        await asyncio.to_thread(send_now, build(to, subject, body))
        return True
    except (OSError, smtplib.SMTPException):
        logger.exception("Échec de l'envoi d'un e-mail")
        return False

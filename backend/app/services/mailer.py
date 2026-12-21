"""Envoi d'e-mails par SMTP. Sans serveur configuré, rien ne part.

Serveur de la plateforme : variables du fichier .env (transmises aux services api et worker par
docker-compose.yml) SMTP_HOST, SMTP_PORT (587 par défaut), SMTP_USER, SMTP_PASSWORD, SMTP_FROM
(sinon SMTP_USER) et SMTP_SECURITY : "auto" (SSL sur le port 465, STARTTLS sinon), "starttls",
"ssl" ou "none".
Essai : `docker compose exec api python -m app.scripts.test_email vous@exemple.org`.

Une organisation peut ajouter un nom d'expéditeur et une adresse de réponse, et, avec la formule
Institution, son propre serveur SMTP (table org_mail_settings) : les e-mails qui la concernent
(invitations, alertes, résumés) partent alors par ce serveur, depuis son adresse.
"""

import asyncio
import ipaddress
import logging
import smtplib
import socket
from dataclasses import dataclass
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formataddr, parseaddr
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings

if TYPE_CHECKING:
    from app.models import OrgMailSettings

logger = logging.getLogger(__name__)

# Ports SMTP usuels : un serveur d'organisation ne peut pas viser un autre service.
SMTP_PORTS = (25, 465, 587, 2525)
SECURITY_MODES = ("auto", "starttls", "ssl", "none")


@dataclass(frozen=True)
class Server:
    host: str
    port: int
    security: str
    user: str
    password: str
    sender: str
    # Serveur d'une organisation : l'adresse visée est contrôlée à chaque connexion.
    external: bool = False
    # Jeton d'accès OAuth (Microsoft 365, Google Workspace) : authentification XOAUTH2.
    oauth_token: str = ""


@dataclass(frozen=True)
class Profile:
    """Ce qu'une organisation change à ses e-mails."""

    sender_name: str = ""
    reply_to: str = ""
    server: Server | None = None


def platform_server() -> Server | None:
    return _settings_server() if get_settings().smtp_host else None


def _settings_server() -> Server:
    settings = get_settings()
    return Server(
        host=settings.smtp_host,
        port=settings.smtp_port,
        security=settings.smtp_security,
        user=settings.smtp_user,
        password=settings.smtp_password,
        sender=settings.smtp_from or settings.smtp_user,
    )


def enabled() -> bool:
    return bool(get_settings().smtp_host)


def _mode(server: Server) -> str:
    mode = (server.security or "auto").strip().lower()
    if mode == "auto":
        return "ssl" if server.port == 465 else "starttls"
    return mode if mode in ("starttls", "ssl", "none") else "starttls"


def security() -> str:
    """Chiffrement effectivement utilisé par le serveur de la plateforme."""
    return _mode(_settings_server())


def check_host(host: str, port: int) -> str | None:
    """Motif de refus d'un serveur d'organisation, ou None s'il est acceptable.

    Seuls les ports SMTP usuels et les adresses publiques sont permis : un administrateur ne
    doit pas pouvoir faire sonder par Trasséo le réseau interne de la plateforme."""
    if port not in SMTP_PORTS:
        return "Port SMTP non autorisé (25, 465, 587 ou 2525)"
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except (OSError, UnicodeError):
        return "Serveur SMTP introuvable"
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if not address.is_global:
            return "Ce serveur SMTP pointe vers une adresse privée"
    return None


def _connect(server: Server) -> smtplib.SMTP:
    if server.external and (reason := check_host(server.host, server.port)):
        raise smtplib.SMTPConnectError(0, reason)
    mode = _mode(server)
    smtp: smtplib.SMTP
    if mode == "ssl":
        smtp = smtplib.SMTP_SSL(server.host, server.port, timeout=20)
    else:
        smtp = smtplib.SMTP(server.host, server.port, timeout=20)
        if mode == "starttls":
            smtp.starttls()
    return smtp


def sender() -> str:
    return _settings_server().sender


def send_now(message: EmailMessage, server: Server | None = None) -> None:
    """Envoi synchrone ; les erreurs remontent (script d'essai, back-office, essai d'un espace)."""
    server = server or platform_server()
    if server is None:
        raise smtplib.SMTPException("Aucun serveur d'envoi configuré")
    with _connect(server) as smtp:
        if server.oauth_token:
            from app.services.mail_oauth import xoauth2

            smtp.ehlo()
            smtp.auth(
                "XOAUTH2",
                lambda challenge=None: xoauth2(server.user, server.oauth_token),
                initial_response_ok=True,
            )
        elif server.user:
            smtp.login(server.user, server.password)
        smtp.send_message(message)


def _from(server: Server, profile: Profile | None) -> str:
    """Expéditeur affiché : le nom choisi par l'espace, sinon celui de SMTP_FROM, sinon
    « Trasséo » (jamais la seule partie locale de l'adresse, « info », que les messageries
    affichent quand aucun nom n'est donné)."""
    name, address = parseaddr(server.sender)
    if profile and profile.sender_name:
        name = profile.sender_name
    name = name or get_settings().app_name
    return formataddr((name, address)) if address else name


def build(
    to: str, subject: str, body: str, profile: Profile | None = None, server: Server | None = None
) -> EmailMessage:
    server = server or (profile.server if profile else None) or _settings_server()
    message = EmailMessage()
    message["From"] = _from(server, profile)
    message["To"] = to
    message["Subject"] = subject
    if profile and profile.reply_to:
        message["Reply-To"] = str(Address(addr_spec=profile.reply_to))
    message.set_content(body)
    # Version mise en page, aux couleurs de Trasséo ; le texte reste pour les messageries simples.
    from app.services.mail_layout import LOGO, LOGO_CID, render

    message.add_alternative(render(subject, body), subtype="html")
    page = message.get_body(preferencelist=("html",))
    if page is not None and LOGO.exists():
        # Logo joint à la partie HTML (multipart/related), appelé par cid:traceo-logo.
        page.add_related(
            LOGO.read_bytes(), "image", "png", cid=f"<{LOGO_CID}>", filename="traceo.png"
        )
    return message


async def send(to: str, subject: str, body: str, profile: Profile | None = None) -> bool:
    """Envoie par le serveur de l'organisation s'il y en a un, sinon par celui de la plateforme."""
    server = (profile.server if profile else None) or platform_server()
    if server is None:
        return False
    try:
        await asyncio.to_thread(send_now, build(to, subject, body, profile, server), server)
        return True
    except (OSError, smtplib.SMTPException, ValueError):
        logger.exception("Échec de l'envoi d'un e-mail")
        return False


async def org_profile(session: AsyncSession, organization_id: UUID) -> Profile | None:
    """Réglages d'envoi d'une organisation ; le serveur propre n'est retenu que s'il est activé
    et que la formule de l'espace l'ouvre."""
    from app.models import Organization, OrgMailSettings
    from app.services.billing import features_of

    row = await session.scalar(
        select(OrgMailSettings).where(OrgMailSettings.organization_id == organization_id)
    )
    if row is None:
        return None
    server = None
    oauth_ready = row.smtp_auth == "oauth" and bool(row.oauth_refresh_token)
    if row.smtp_enabled and (oauth_ready or row.smtp_host):
        org = await session.get(Organization, organization_id)
        if org is not None and "own_smtp" in features_of(org.subscription):
            server = await _oauth_server(session, row) if oauth_ready else org_server(row)
    return Profile(sender_name=row.sender_name, reply_to=row.reply_to, server=server)


async def _oauth_server(session: AsyncSession, row: "OrgMailSettings") -> Server | None:
    """Jeton d'accès d'une heure tiré du jeton de rafraîchissement ; s'il est refusé (accès
    retiré chez Microsoft ou Google), les e-mails repartent par le serveur de la plateforme."""
    import httpx

    from app.services import mail_oauth, oauth

    p = mail_oauth.provider(row.oauth_provider)
    if p is None:
        return None
    try:
        token, rotated = await mail_oauth.access_token(p.name, row.oauth_refresh_token)
    except (oauth.OAuthError, httpx.HTTPError):
        logger.warning("Jeton OAuth refusé pour l'envoi de l'organisation %s", row.organization_id)
        return None
    if rotated:
        row.oauth_refresh_token = rotated
        await session.flush()
    return Server(
        host=p.smtp_host,
        port=p.smtp_port,
        security="starttls",
        user=row.oauth_email,
        password="",
        sender=row.smtp_from or row.oauth_email,
        external=True,
        oauth_token=token,
    )


def org_server(row: "OrgMailSettings") -> Server:
    return Server(
        host=row.smtp_host,
        port=row.smtp_port,
        security=row.smtp_security,
        user=row.smtp_user,
        password=row.smtp_password,
        sender=row.smtp_from or row.smtp_user,
        external=True,
    )

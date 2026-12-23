"""Notifications de l'application mobile des agents.

Android passe par Firebase Cloud Messaging (API HTTP v1, compte de service), iPhone directement
par Apple (APNs, clé .p8) : aucune bibliothèque Firebase dans la version iPhone. Sans ces clés,
rien n'est envoyé et le reste de la plateforme n'en dépend pas.

Une notification s'affiche sur un écran verrouillé que d'autres voient : elle dit qu'il se passe
quelque chose, jamais ce qui a été écrit. Ni texte de commentaire ou de message, ni titre de
tâche, ni détail d'un retour (voir `render`).
"""

import base64
import json
import logging
import time
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Any
from uuid import UUID

import httpx
import jwt
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.i18n import normalize, tr
from app.models import (
    ChatBlock,
    ChatMessage,
    ChatRead,
    Membership,
    Notification,
    Organization,
    PushDevice,
    User,
    UserSession,
)
from app.services import notifications as notes

logger = logging.getLogger(__name__)

TIMEOUT = httpx.Timeout(15.0)
# Remplacé par les tests (httpx.MockTransport).
transport: httpx.AsyncBaseTransport | None = None

# Alerte plus ancienne : la personne la verra dans l'application, on ne réveille plus son téléphone.
MAX_AGE = timedelta(hours=24)
# Discussion animée : une notification au premier message non lu, puis au plus une par tranche.
CHAT_QUIET = timedelta(minutes=10)

FCM_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"


class Result(Enum):
    SENT = "sent"
    # Application désinstallée ou adresse remplacée : le téléphone est oublié.
    GONE = "gone"
    # Refus définitif de ce message.
    REFUSED = "refused"
    # Service injoignable : nouvel essai au passage suivant.
    RETRY = "retry"


@dataclass(frozen=True)
class Push:
    title: str
    body: str
    # Page de l'application à ouvrir.
    path: str
    # Une notification du même sujet remplace la précédente sur le téléphone.
    topic: str


# --- Clés ------------------------------------------------------------------------------------


def _secret(value: str) -> str:
    """Contenu d'un fichier de clé donné tel quel ou en base64 (plus simple dans un .env)."""
    value = value.strip()
    if not value or value.startswith(("{", "-----")):
        return value.replace("\\n", "\n") if value.startswith("-----") else value
    try:
        return base64.b64decode(value).decode()
    except ValueError:
        logger.error("Clé de notification illisible : ni texte, ni base64")
        return ""


def _firebase() -> dict[str, Any] | None:
    raw = _secret(get_settings().firebase_service_account)
    if not raw:
        return None
    try:
        account = json.loads(raw)
    except ValueError:
        account = None
    if not isinstance(account, dict) or not all(
        account.get(k) for k in ("project_id", "client_email", "private_key")
    ):
        logger.error("FIREBASE_SERVICE_ACCOUNT illisible : notifications Android inactives")
        return None
    return account


def platforms() -> list[str]:
    """Téléphones que la plateforme sait joindre, d'après ses clés."""
    settings = get_settings()
    if settings.demo_mode:
        return []
    ready = []
    if _firebase():
        ready.append("android")
    if settings.apns_key and settings.apns_key_id and settings.apns_team_id:
        ready.append("ios")
    return ready


# Jetons d'accès des deux services, réutilisés jusqu'à peu avant leur expiration.
_tokens: dict[str, tuple[str, float]] = {}


async def _fcm_token(client: httpx.AsyncClient, account: dict[str, Any]) -> str:
    key = f"fcm:{account['client_email']}"
    token, until = _tokens.get(key, ("", 0.0))
    if until > time.time():
        return token
    now = int(time.time())
    assertion = jwt.encode(
        {
            "iss": account["client_email"],
            "scope": FCM_SCOPE,
            "aud": GOOGLE_TOKEN_URL,
            "iat": now,
            "exp": now + 3600,
        },
        account["private_key"],
        algorithm="RS256",
    )
    response = await client.post(
        GOOGLE_TOKEN_URL,
        data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion},
    )
    response.raise_for_status()
    body = response.json()
    token = str(body["access_token"])
    _tokens[key] = (token, now + int(body.get("expires_in", 3600)) - 120)
    return token


def _apns_token() -> str:
    settings = get_settings()
    key = f"apns:{settings.apns_key_id}"
    token, until = _tokens.get(key, ("", 0.0))
    if until > time.time():
        return token
    now = int(time.time())
    token = jwt.encode(
        {"iss": settings.apns_team_id, "iat": now},
        _secret(settings.apns_key),
        algorithm="ES256",
        headers={"kid": settings.apns_key_id},
    )
    # Apple accepte un jeton une heure et refuse d'en voir un nouveau trop souvent.
    _tokens[key] = (token, now + 45 * 60)
    return token


# --- Envoi -----------------------------------------------------------------------------------


async def _send_android(client: httpx.AsyncClient, token: str, push: Push) -> Result:
    account = _firebase()
    if account is None:
        return Result.RETRY
    response = await client.post(
        f"https://fcm.googleapis.com/v1/projects/{account['project_id']}/messages:send",
        headers={"Authorization": f"Bearer {await _fcm_token(client, account)}"},
        json={
            "message": {
                "token": token,
                "notification": {"title": push.title, "body": push.body},
                "data": {"path": push.path},
                "android": {
                    "priority": "high",
                    "collapse_key": push.topic[:64],
                    # Écran verrouillé réglé sur « masquer le contenu sensible » : texte masqué.
                    "notification": {"tag": push.topic, "visibility": "PRIVATE"},
                },
            }
        },
    )
    if response.status_code == 200:
        return Result.SENT
    if response.status_code == 404 or "UNREGISTERED" in response.text:
        return Result.GONE
    if response.status_code == 401:
        _tokens.clear()
    if response.status_code in (401, 429) or response.status_code >= 500:
        return Result.RETRY
    logger.warning("Notification Android refusée (%s)", response.status_code)
    return Result.REFUSED


async def _send_ios(client: httpx.AsyncClient, token: str, push: Push) -> Result:
    settings = get_settings()
    host = "api.sandbox.push.apple.com" if settings.apns_sandbox else "api.push.apple.com"
    response = await client.post(
        f"https://{host}/3/device/{token}",
        headers={
            "authorization": f"bearer {_apns_token()}",
            "apns-topic": settings.apns_topic,
            "apns-push-type": "alert",
            "apns-priority": "10",
            "apns-collapse-id": push.topic[:64],
            "apns-expiration": str(int(time.time() + MAX_AGE.total_seconds())),
        },
        json={
            "aps": {
                "alert": {"title": push.title, "body": push.body},
                "sound": "default",
                "thread-id": push.topic,
            },
            "path": push.path,
        },
    )
    if response.status_code == 200:
        return Result.SENT
    if response.status_code == 410 or "BadDeviceToken" in response.text:
        return Result.GONE
    if response.status_code in (403, 429) or response.status_code >= 500:
        _tokens.clear()
        logger.warning("Notification iPhone non envoyée (%s)", response.status_code)
        return Result.RETRY
    logger.warning("Notification iPhone refusée (%s)", response.status_code)
    return Result.REFUSED


async def _deliver(
    session: AsyncSession, client: httpx.AsyncClient, devices: Iterable[PushDevice], push: Push
) -> bool:
    """Envoie à chaque téléphone de la personne. False : tout est à réessayer plus tard."""
    results = []
    for device in devices:
        send = _send_ios if device.platform == "ios" else _send_android
        try:
            result = await send(client, device.token, push)
        except (httpx.HTTPError, jwt.PyJWTError, KeyError, ValueError) as error:
            # Jamais l'adresse du téléphone ni la clé dans le journal.
            logger.warning("Notification non envoyée : %s", type(error).__name__)
            result = Result.RETRY
        if result is Result.GONE:
            await session.execute(delete(PushDevice).where(PushDevice.id == device.id))
        results.append(result)
    return not results or any(r is not Result.RETRY for r in results)


def _client() -> httpx.AsyncClient:
    # Apple n'accepte que HTTP/2.
    return httpx.AsyncClient(transport=transport, timeout=TIMEOUT, http2=True)


async def _devices(session: AsyncSession, user_ids: Iterable[UUID]) -> dict[UUID, list[PushDevice]]:
    """Téléphones joignables, session de l'application encore ouverte."""
    found: dict[UUID, list[PushDevice]] = {}
    for device in await session.scalars(
        select(PushDevice)
        .join(UserSession, UserSession.id == PushDevice.session_id)
        .where(
            PushDevice.user_id.in_(set(user_ids)),
            PushDevice.platform.in_(platforms()),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > datetime.now(UTC),
        )
    ):
        found.setdefault(device.user_id, []).append(device)
    return found


# --- Alertes ---------------------------------------------------------------------------------


def render(kind: str, data: dict[str, Any], language: str) -> str:
    """Texte pour un écran verrouillé : comme dans l'application, sans ce que quelqu'un a écrit."""
    project = str(data.get("project_code", ""))
    person = str(data.get("person", ""))
    if kind.startswith("feedback_"):
        text = tr("{project} : un retour attend votre attention.", language, project=project)
    elif kind == "task_assigned":
        text = tr(
            "{project} : {person} vous confie une tâche.", language, project=project, person=person
        )
    elif kind == "comment_added" and data.get("target") == "activity":
        text = tr(
            "{project} : {person} a commenté une activité.",
            language,
            project=project,
            person=person,
        )
    elif kind == "comment_added":
        text = tr(
            "{project} : {person} a commenté une tâche.", language, project=project, person=person
        )
    else:
        text = notes.render(kind, data, language)
    return text


def _path(notification: Notification) -> str:
    org = f"/orgs/{notification.organization_id}"
    if notification.kind in ("chat_mention", "chat_reported"):
        return f"{org}/discussion"
    return f"{org}/notifications"


async def send_pending(session: AsyncSession) -> int:
    """Alertes récentes pas encore signalées sur le téléphone des personnes concernées."""
    if not platforms():
        return 0
    now = datetime.now(UTC)
    rows = (
        await session.execute(
            select(Notification, User, Organization)
            .join(User, User.id == Notification.user_id)
            .join(Organization, Organization.id == Notification.organization_id)
            .where(
                Notification.urgent.is_(True),
                Notification.pushed_at.is_(None),
                Notification.read_at.is_(None),
                Notification.created_at > now - MAX_AGE,
                User.is_active.is_(True),
                notes.active_member(),
                # Alertes arrivées avant le téléphone : elles attendent dans l'application.
                select(PushDevice.id)
                .where(
                    PushDevice.user_id == Notification.user_id,
                    PushDevice.created_at <= Notification.created_at,
                )
                .exists(),
            )
            .order_by(Notification.created_at)
            .with_for_update(of=Notification, skip_locked=True)
        )
    ).all()
    devices = await _devices(session, (user.id for _, user, _ in rows))
    groups: dict[tuple[UUID, UUID], list[tuple[Notification, User, Organization]]] = {}
    for note, user, org in rows:
        if user.id in devices:
            groups.setdefault((user.id, org.id), []).append((note, user, org))
    sent = 0
    async with _client() as client:
        for group in groups.values():
            _, user, org = group[0]
            language = normalize(user.language) or org.default_language or "fr"
            items = [n for n, _, _ in group]
            # Rappels du matin : une seule notification qui les annonce tous.
            push = (
                Push(
                    org.name,
                    render(items[0].kind, items[0].data, language),
                    _path(items[0]),
                    str(items[0].id),
                )
                if len(items) == 1
                else Push(
                    org.name,
                    tr("{count} nouvelles alertes à lire", language, count=len(items)),
                    f"/orgs/{org.id}/notifications",
                    f"alertes:{org.id}",
                )
            )
            if await _deliver(session, client, devices[user.id], push):
                sent += 1
                for n in items:
                    n.pushed_at = now
    await session.flush()
    return sent


# --- Discussion ------------------------------------------------------------------------------


async def send_chat(session: AsyncSession, message_id: UUID) -> int:
    """Prévient les membres d'un nouveau message de la discussion, sans son texte. Les personnes
    citées avec « @ » reçoivent déjà leur alerte."""
    if not platforms():
        return 0
    message = await session.get(ChatMessage, message_id)
    if message is None or message.author_id is None:
        return 0
    org_id, author_id = message.organization_id, message.author_id
    recipients = (
        await session.execute(
            select(User, func.coalesce(ChatRead.last_read_at, Membership.created_at))
            .join(Membership, Membership.user_id == User.id)
            .outerjoin(
                ChatRead,
                (ChatRead.user_id == User.id) & (ChatRead.organization_id == org_id),
            )
            .where(
                Membership.organization_id == org_id,
                Membership.suspended_at.is_(None),
                User.is_active.is_(True),
                User.id != author_id,
                ~select(ChatBlock.id)
                .where(
                    ChatBlock.organization_id == org_id,
                    ChatBlock.user_id == User.id,
                    ChatBlock.blocked_id == author_id,
                )
                .exists(),
                ~select(Notification.id)
                .where(
                    Notification.user_id == User.id,
                    Notification.kind == "chat_mention",
                    Notification.entity_id == message.id,
                )
                .exists(),
            )
        )
    ).all()
    devices = await _devices(session, (user.id for user, _ in recipients))
    org = await session.get_one(Organization, org_id)
    author = await session.scalar(select(User.full_name).where(User.id == author_id)) or ""
    sent = 0
    async with _client() as client:
        for user, read_at in recipients:
            if user.id not in devices or read_at >= message.created_at:
                continue
            already = await session.scalar(
                select(ChatMessage.id)
                .where(
                    ChatMessage.organization_id == org_id,
                    or_(ChatMessage.author_id.is_(None), ChatMessage.author_id != user.id),
                    ChatMessage.created_at < message.created_at,
                    ChatMessage.created_at > max(read_at, message.created_at - CHAT_QUIET),
                )
                .limit(1)
            )
            if already is not None:
                continue
            language = normalize(user.language) or org.default_language or "fr"
            push = Push(
                org.name,
                tr("{person} a écrit dans la discussion.", language, person=author),
                f"/orgs/{org_id}/discussion",
                f"chat:{org_id}",
            )
            sent += await _deliver(session, client, devices[user.id], push)
    return sent

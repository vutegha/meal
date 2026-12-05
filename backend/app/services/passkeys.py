"""Clés d'accès (passkeys, WebAuthn) : créées par la personne sur son ordinateur ou son téléphone.

L'appareil garde la clé privée, protégée par Windows Hello, Touch ID, le code du téléphone ou
une clé USB ; la plateforme ne garde que la clé publique. Une clé d'accès vaut connexion
complète (appareil + empreinte, visage ou code de l'appareil) : elle sert à se connecter sans
mot de passe, ou à la place du code après le mot de passe.

Le domaine des clés (RP ID) est celui de PUBLIC_URL : une clé créée sur
www.traceo.ledinitiatives.com ne sert que là. Les navigateurs n'acceptent les clés d'accès qu'en
HTTPS, ou sur http://localhost.
"""

import json
import secrets
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.exceptions import (
    InvalidAuthenticationResponse,
    InvalidJSONStructure,
    InvalidRegistrationResponse,
)
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    AuthenticatorTransport,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.core.config import get_settings
from app.models import Passkey, User
from app.services import ratelimit

CHALLENGE_SECONDS = 300
MAX_PER_USER = 10


class PasskeyError(Exception):
    """Réponse de l'appareil refusée (défi expiré, signature, domaine)."""


def rp_id() -> str:
    return urlsplit(get_settings().public_url).hostname or "localhost"


def expected_origins(origin: str | None) -> list[str]:
    """Adresse publique, plus l'origine de la page quand elle est sur le même domaine (port
    différent sur un poste de développement : http://localhost:8282)."""
    public = urlsplit(get_settings().public_url)
    origins = [f"{public.scheme}://{public.netloc}"]
    if origin and urlsplit(origin).hostname == rp_id() and origin not in origins:
        origins.append(origin)
    return origins


def _transports(values: list[str]) -> list[AuthenticatorTransport]:
    known = {t.value for t in AuthenticatorTransport}
    return [AuthenticatorTransport(v) for v in values if v in known]


async def _store_challenge(kind: str, challenge: bytes, user_id: UUID | None) -> str:
    challenge_id = secrets.token_urlsafe(24)
    value = json.dumps(
        {"kind": kind, "challenge": bytes_to_base64url(challenge), "user": str(user_id or "")}
    )
    await ratelimit.put_value(f"passkey:{challenge_id}", value, CHALLENGE_SECONDS)
    return challenge_id


async def _take_challenge(kind: str, challenge_id: str) -> tuple[bytes, str]:
    raw = await ratelimit.pop_value(f"passkey:{challenge_id}")
    data = json.loads(raw) if raw else None
    if not data or data.get("kind") != kind:
        raise PasskeyError("Demande expirée : recommencez")
    return base64url_to_bytes(data["challenge"]), data["user"]


async def user_passkeys(session: AsyncSession, user_id: UUID) -> list[Passkey]:
    return list(
        await session.scalars(
            select(Passkey).where(Passkey.user_id == user_id).order_by(Passkey.created_at)
        )
    )


async def registration_options(session: AsyncSession, user: User) -> tuple[str, dict[str, Any]]:
    existing = await user_passkeys(session, user.id)
    options = generate_registration_options(
        rp_id=rp_id(),
        rp_name=get_settings().app_name,
        user_id=user.id.bytes,
        user_name=user.email,
        user_display_name=user.full_name,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
        exclude_credentials=[
            PublicKeyCredentialDescriptor(id=p.credential_id, transports=_transports(p.transports))
            for p in existing
        ],
    )
    challenge_id = await _store_challenge("register", options.challenge, user.id)
    return challenge_id, json.loads(options_to_json(options))


async def register(
    session: AsyncSession,
    user: User,
    challenge_id: str,
    credential: dict[str, Any],
    name: str,
    origin: str | None,
) -> Passkey:
    challenge, owner = await _take_challenge("register", challenge_id)
    if owner != str(user.id):
        raise PasskeyError("Demande expirée : recommencez")
    count = await session.scalar(select(func.count(Passkey.id)).where(Passkey.user_id == user.id))
    if (count or 0) >= MAX_PER_USER:
        raise PasskeyError(f"{MAX_PER_USER} clés d'accès au plus : supprimez-en une d'abord")
    try:
        verified = verify_registration_response(
            credential=credential,
            expected_challenge=challenge,
            expected_rp_id=rp_id(),
            expected_origin=expected_origins(origin),
            require_user_verification=True,
        )
    except (InvalidRegistrationResponse, InvalidJSONStructure) as error:
        raise PasskeyError("Clé d'accès refusée par la vérification") from error
    if await session.scalar(
        select(Passkey.id).where(Passkey.credential_id == verified.credential_id)
    ):
        raise PasskeyError("Cette clé d'accès est déjà enregistrée")
    transports = credential.get("response", {}).get("transports") or []
    passkey = Passkey(
        user_id=user.id,
        credential_id=verified.credential_id,
        public_key=verified.credential_public_key,
        sign_count=verified.sign_count,
        transports=[str(t) for t in transports][:6],
        name=name.strip()[:100] or "Clé d'accès",
    )
    session.add(passkey)
    user.has_passkeys = True
    await session.flush()
    return passkey


async def login_options(session: AsyncSession, email: str | None) -> tuple[str, dict[str, Any]]:
    """Défi de connexion. Sans adresse, l'appareil propose les clés qu'il connaît pour ce site
    (clés « découvrables ») ; avec une adresse connue, seules ses clés sont proposées. Une
    adresse inconnue ne se distingue pas d'une adresse sans clé."""
    allowed: list[PublicKeyCredentialDescriptor] = []
    if email:
        user = await session.scalar(select(User).where(User.email == email.lower()))
        if user is not None:
            allowed = [
                PublicKeyCredentialDescriptor(
                    id=p.credential_id, transports=_transports(p.transports)
                )
                for p in await user_passkeys(session, user.id)
            ]
    options = generate_authentication_options(
        rp_id=rp_id(),
        allow_credentials=allowed or None,
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    challenge_id = await _store_challenge("login", options.challenge, None)
    return challenge_id, json.loads(options_to_json(options))


async def authenticate(
    session: AsyncSession, challenge_id: str, credential: dict[str, Any], origin: str | None
) -> User:
    challenge, _ = await _take_challenge("login", challenge_id)
    raw_id = credential.get("rawId") or credential.get("id")
    try:
        credential_id = base64url_to_bytes(str(raw_id or ""))
    except ValueError as error:
        raise PasskeyError("Clé d'accès inconnue") from error
    passkey = await session.scalar(
        select(Passkey).where(Passkey.credential_id == credential_id).with_for_update()
    )
    if passkey is None:
        raise PasskeyError("Clé d'accès inconnue")
    try:
        verified = verify_authentication_response(
            credential=credential,
            expected_challenge=challenge,
            expected_rp_id=rp_id(),
            expected_origin=expected_origins(origin),
            credential_public_key=passkey.public_key,
            credential_current_sign_count=passkey.sign_count,
            require_user_verification=True,
        )
    except (InvalidAuthenticationResponse, InvalidJSONStructure) as error:
        raise PasskeyError("Clé d'accès refusée par la vérification") from error
    user = await session.get(User, passkey.user_id)
    if user is None or not user.is_active:
        raise PasskeyError("Clé d'accès inconnue")
    passkey.sign_count = verified.new_sign_count
    passkey.last_used_at = datetime.now(UTC)
    return user


async def remove(session: AsyncSession, user: User, passkey_id: UUID) -> bool:
    passkey = await session.scalar(
        select(Passkey).where(Passkey.id == passkey_id, Passkey.user_id == user.id)
    )
    if passkey is None:
        return False
    await session.delete(passkey)
    await session.flush()
    left = await session.scalar(select(func.count(Passkey.id)).where(Passkey.user_id == user.id))
    user.has_passkeys = bool(left)
    return True

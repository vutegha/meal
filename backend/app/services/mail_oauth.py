"""Envoi des e-mails d'une organisation par son compte Microsoft 365 ou Google Workspace (OAuth).

Microsoft retire l'authentification par mot de passe du SMTP d'Exchange Online : le compte
d'envoi de l'organisation se connecte une fois, sur la page de Microsoft ou de Google, et
Trasséo garde un jeton de rafraîchissement chiffré (org_mail_settings.oauth_refresh_token). À
chaque envoi, ce jeton donne un jeton d'accès d'une heure, présenté au serveur SMTP par
XOAUTH2. Les inscriptions d'application sont celles de la connexion « Google / Microsoft »
(app/services/oauth.py), avec une adresse de retour à déclarer en plus (voir
docs/messagerie/connexion-google-microsoft.md).

L'état de la demande (organisation, administrateur, vérificateur PKCE, nonce) voyage chiffré
dans le paramètre `state` et vaut 10 minutes.
"""

import base64
import hashlib
import json
import secrets
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode
from uuid import UUID

import httpx
import jwt

from app.core import crypto
from app.core.config import get_settings
from app.services import oauth

STATE_SECONDS = 600


@dataclass(frozen=True)
class MailProvider:
    name: str
    client_id: str
    client_secret: str
    authorize_url: str
    token_url: str
    scope: str
    smtp_host: str
    smtp_port: int


def provider(name: str) -> MailProvider | None:
    base = oauth.provider(name)
    if base is None:
        return None
    if name == "google":
        scope = "openid email https://mail.google.com/"
        host = "smtp.gmail.com"
    else:
        scope = "openid email offline_access https://outlook.office.com/SMTP.Send"
        host = "smtp.office365.com"
    return MailProvider(
        name=name,
        client_id=base.client_id,
        client_secret=base.client_secret,
        authorize_url=base.authorize_url,
        token_url=base.token_url,
        scope=scope,
        smtp_host=host,
        smtp_port=587,
    )


def available() -> list[str]:
    """Fournisseurs configurés sur ce serveur (aucun en version de démonstration)."""
    return oauth.enabled()


def redirect_uri(name: str) -> str:
    return f"{get_settings().public_url.rstrip('/')}/api/v1/mail-oauth/{name}/callback"


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def start(p: MailProvider, org_id: UUID, user_id: UUID, login_hint: str = "") -> str:
    verifier, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(16)
    state = crypto.encrypt(
        json.dumps(
            {
                "purpose": "mail_oauth",
                "provider": p.name,
                "org": str(org_id),
                "uid": str(user_id),
                "verifier": verifier,
                "nonce": nonce,
                "exp": int(time.time()) + STATE_SECONDS,
            }
        )
    )
    params = {
        "client_id": p.client_id,
        "response_type": "code",
        "redirect_uri": redirect_uri(p.name),
        "scope": p.scope,
        "state": state,
        "nonce": nonce,
        "code_challenge": _b64(hashlib.sha256(verifier.encode()).digest()),
        "code_challenge_method": "S256",
    }
    if p.name == "google":
        # Sans « consent », Google ne renvoie le jeton de rafraîchissement qu'une fois.
        params |= {"access_type": "offline", "prompt": "consent"}
    else:
        params["prompt"] = "select_account"
    if login_hint:
        params["login_hint"] = login_hint
    return f"{p.authorize_url}?{urlencode(params)}"


def read_state(value: str, name: str) -> dict[str, Any]:
    raw = crypto.decrypt(value) if value else None
    try:
        data = json.loads(raw) if raw else None
    except ValueError:
        data = None
    if (
        not isinstance(data, dict)
        or data.get("purpose") != "mail_oauth"
        or data.get("provider") != name
        or int(data.get("exp", 0)) < time.time()
    ):
        raise oauth.OAuthError("failed")
    return data


async def _token(p: MailProvider, data: dict[str, str]) -> dict[str, Any]:
    async with httpx.AsyncClient(transport=oauth.transport, timeout=oauth.TIMEOUT) as client:
        response = await client.post(
            p.token_url,
            data={"client_id": p.client_id, "client_secret": p.client_secret, **data},
            headers={"Accept": "application/json"},
        )
    if response.status_code != 200:
        raise oauth.OAuthError("failed")
    result: dict[str, Any] = response.json()
    return result


async def connect(p: MailProvider, code: str, state: dict[str, Any]) -> tuple[str, str]:
    """(adresse du compte connecté, jeton de rafraîchissement)."""
    tokens = await _token(
        p,
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri(p.name),
            "code_verifier": str(state["verifier"]),
        },
    )
    refresh, id_token = tokens.get("refresh_token"), tokens.get("id_token")
    if not isinstance(refresh, str) or not isinstance(id_token, str):
        raise oauth.OAuthError("failed")
    try:
        # Jeton reçu directement du fournisseur par HTTPS (OpenID Connect § 3.1.3.7).
        claims: dict[str, Any] = jwt.decode(
            id_token,
            options={"verify_signature": False, "verify_exp": True, "verify_aud": True},
            audience=p.client_id,
            leeway=60,
        )
    except jwt.PyJWTError as exc:
        raise oauth.OAuthError("failed") from exc
    if not secrets.compare_digest(str(claims.get("nonce", "")), str(state["nonce"])):
        raise oauth.OAuthError("failed")
    email = str(claims.get("email") or claims.get("preferred_username") or "").lower()
    if "@" not in email:
        raise oauth.OAuthError("unverified")
    return email, refresh


async def access_token(name: str, refresh: str) -> tuple[str, str | None]:
    """(jeton d'accès, nouveau jeton de rafraîchissement s'il a changé)."""
    p = provider(name)
    if p is None:
        raise oauth.OAuthError("disabled")
    data = {"grant_type": "refresh_token", "refresh_token": refresh}
    if name == "microsoft":
        data["scope"] = p.scope
    tokens = await _token(p, data)
    access = tokens.get("access_token")
    if not isinstance(access, str):
        raise oauth.OAuthError("failed")
    new = tokens.get("refresh_token")
    return access, new if isinstance(new, str) and new != refresh else None


def xoauth2(user: str, token: str) -> str:
    """Réponse XOAUTH2 attendue par smtplib (encodée en base64 par lui)."""
    return f"user={user}\x01auth=Bearer {token}\x01\x01"

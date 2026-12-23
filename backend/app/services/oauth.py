"""Connexion avec Google ou Microsoft (OpenID Connect, code d'autorisation + PKCE).

Un navigateur ne laisse aucun site lire le compte de messagerie ouvert sur l'ordinateur : c'est
le fournisseur (Google, Microsoft) qui, sur sa propre page, reconnaît la personne déjà connectée
et renvoie à Trasséo une preuve signée de son adresse. Si cette adresse est celle d'un compte
Trasséo actif, la personne entre sans mot de passe (un clic, ou aucun si elle a déjà accepté).

Règles :
- seul un compte Trasséo existant peut entrer ainsi (aucune création de compte) ;
- l'adresse doit être confirmée par le fournisseur (Google : `email_verified` ; Microsoft :
  adresse de l'annuaire lue par Microsoft Graph, `mail` ou `userPrincipalName`, dont le domaine
  est vérifié par l'organisation ; jamais la revendication `email` libre du jeton) ;
- un compte protégé par la double authentification passe par le mot de passe et son code ;
- le jeton d'identité est reçu directement du fournisseur par HTTPS (OpenID Connect § 3.1.3.7) :
  émetteur, audience, expiration et `nonce` sont contrôlés.

Le navigateur garde l'état de la demande (state, nonce, vérificateur PKCE) dans un cookie
chiffré, limité aux adresses /api/v1/auth/oauth et valable 10 minutes. Au retour, Trasséo remet
à l'interface un ticket chiffré, valable 60 secondes et utilisable une fois, qu'elle échange
contre une session (POST /auth/oauth/exchange).
"""

import base64
import hashlib
import json
import re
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

PROVIDERS = ("google", "microsoft")
COOKIE = "traceo_oauth"
COOKIE_PATH = "/api/v1/auth/oauth"
# Retour dans l'application mobile : le téléphone l'ouvre à cette adresse.
APP_LOGIN = "trasseo://login"
STATE_SECONDS = 600
TICKET_SECONDS = 60
TIMEOUT = httpx.Timeout(15.0)
# Remplacé par les tests (httpx.MockTransport).
transport: httpx.AsyncBaseTransport | None = None

GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")
MICROSOFT_ISSUER = re.compile(r"^https://login\.microsoftonline\.com/([0-9a-f-]{36})/v2\.0$")


class OAuthError(Exception):
    """Motif court (unknown, mfa, unverified, failed, disabled), repris par la page de
    connexion."""


@dataclass(frozen=True)
class Provider:
    name: str
    client_id: str
    client_secret: str
    authorize_url: str
    token_url: str
    scope: str


def provider(name: str) -> Provider | None:
    settings = get_settings()
    if name == "google" and settings.google_client_id and settings.google_client_secret:
        return Provider(
            name="google",
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
            token_url="https://oauth2.googleapis.com/token",
            scope="openid email profile",
        )
    if name == "microsoft" and settings.microsoft_client_id and settings.microsoft_client_secret:
        tenant = settings.microsoft_tenant or "common"
        base = f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0"
        return Provider(
            name="microsoft",
            client_id=settings.microsoft_client_id,
            client_secret=settings.microsoft_client_secret,
            authorize_url=f"{base}/authorize",
            token_url=f"{base}/token",
            scope="openid email profile User.Read",
        )
    return None


def enabled() -> list[str]:
    if get_settings().demo_mode:
        return []
    return [name for name in PROVIDERS if provider(name)]


def redirect_uri(name: str) -> str:
    return f"{get_settings().public_url.rstrip('/')}/api/v1/auth/oauth/{name}/callback"


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def start(p: Provider, login_hint: str = "", challenge: str = "") -> tuple[str, str]:
    """(adresse du fournisseur où envoyer le navigateur, contenu chiffré du cookie)."""
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    challenge = _b64(hashlib.sha256(verifier.encode()).digest())
    params = {
        "client_id": p.client_id,
        "response_type": "code",
        "redirect_uri": redirect_uri(p.name),
        "scope": p.scope,
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        # Compte déjà ouvert sur l'ordinateur : le fournisseur le propose directement.
        "prompt": "select_account",
    }
    if login_hint:
        params["login_hint"] = login_hint
    cookie = crypto.encrypt(
        json.dumps(
            {
                "provider": p.name,
                "state": state,
                "nonce": nonce,
                "verifier": verifier,
                "app_challenge": challenge,
                "exp": int(time.time()) + STATE_SECONDS,
            }
        )
    )
    return f"{p.authorize_url}?{urlencode(params)}", cookie


def app_challenge(cookie: str | None) -> str:
    """Défi de l'application mobile gardé dans le cookie d'état ; vide pour le site."""
    raw = crypto.decrypt(cookie) if cookie else None
    data = json.loads(raw) if raw else None
    return str(data.get("app_challenge", "")) if isinstance(data, dict) else ""


def read_cookie(value: str | None, name: str, state: str) -> dict[str, Any]:
    raw = crypto.decrypt(value) if value else None
    data = json.loads(raw) if raw else None
    if (
        not isinstance(data, dict)
        or data.get("provider") != name
        or not secrets.compare_digest(str(data.get("state", "")), state)
        or int(data.get("exp", 0)) < time.time()
    ):
        raise OAuthError("failed")
    return data


async def _post(url: str, data: dict[str, str]) -> dict[str, Any]:
    async with httpx.AsyncClient(transport=transport, timeout=TIMEOUT) as client:
        response = await client.post(url, data=data, headers={"Accept": "application/json"})
    if response.status_code != 200:
        raise OAuthError("failed")
    result: dict[str, Any] = response.json()
    return result


async def _get(url: str, token: str) -> dict[str, Any]:
    async with httpx.AsyncClient(transport=transport, timeout=TIMEOUT) as client:
        response = await client.get(url, headers={"Authorization": f"Bearer {token}"})
    if response.status_code != 200:
        raise OAuthError("failed")
    result: dict[str, Any] = response.json()
    return result


def _claims(id_token: str, p: Provider, nonce: str) -> dict[str, Any]:
    """Jeton reçu directement du fournisseur par HTTPS : la signature n'est pas revérifiée,
    mais l'émetteur, l'audience, l'expiration et le nonce le sont."""
    try:
        claims: dict[str, Any] = jwt.decode(
            id_token,
            options={"verify_signature": False, "verify_exp": True, "verify_aud": True},
            audience=p.client_id,
            leeway=60,
        )
    except jwt.PyJWTError as exc:
        raise OAuthError("failed") from exc
    if not secrets.compare_digest(str(claims.get("nonce", "")), nonce):
        raise OAuthError("failed")
    issuer = str(claims.get("iss", ""))
    if p.name == "google" and issuer not in GOOGLE_ISSUERS:
        raise OAuthError("failed")
    if p.name == "microsoft":
        match = MICROSOFT_ISSUER.match(issuer)
        if not match or match.group(1) != str(claims.get("tid", "")):
            raise OAuthError("failed")
    return claims


async def verified_emails(p: Provider, code: str, state: dict[str, Any]) -> list[str]:
    """Adresses e-mail prouvées par le fournisseur pour la personne qui revient."""
    tokens = await _post(
        p.token_url,
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri(p.name),
            "client_id": p.client_id,
            "client_secret": p.client_secret,
            "code_verifier": str(state["verifier"]),
        },
    )
    id_token = tokens.get("id_token")
    if not isinstance(id_token, str):
        raise OAuthError("failed")
    claims = _claims(id_token, p, str(state["nonce"]))
    if p.name == "google":
        email = str(claims.get("email", ""))
        if not email or claims.get("email_verified") is not True:
            raise OAuthError("unverified")
        return [email.lower()]
    access = tokens.get("access_token")
    if not isinstance(access, str):
        raise OAuthError("failed")
    me = await _get("https://graph.microsoft.com/v1.0/me?$select=mail,userPrincipalName", access)
    emails = [
        str(value).lower()
        for value in (me.get("mail"), me.get("userPrincipalName"))
        if value and "@" in str(value) and "#EXT#" not in str(value)
    ]
    if not emails:
        raise OAuthError("unverified")
    return emails


def make_ticket(user_id: UUID, name: str, challenge: str = "") -> str:
    return crypto.encrypt(
        json.dumps(
            {
                "purpose": "sso",
                "uid": str(user_id),
                "provider": name,
                "exp": int(time.time()) + TICKET_SECONDS,
                "jti": secrets.token_urlsafe(12),
                "app_challenge": challenge,
            }
        )
    )


def read_ticket(ticket: str, verifier: str = "") -> tuple[UUID, str, str] | None:
    """(compte, fournisseur, identifiant unique du ticket), ou None. Un ticket remis à
    l'application mobile ne vaut qu'avec le secret du téléphone qui l'a demandé : une autre
    application qui intercepterait le retour ne pourrait rien en faire."""
    raw = crypto.decrypt(ticket)
    try:
        data = json.loads(raw) if raw else None
        if not isinstance(data, dict) or data.get("purpose") != "sso":
            return None
        if int(data["exp"]) < time.time():
            return None
        challenge = str(data.get("app_challenge", ""))
        if challenge and not secrets.compare_digest(
            _b64(hashlib.sha256(verifier.encode()).digest()), challenge
        ):
            return None
        return UUID(data["uid"]), str(data["provider"]), str(data["jti"])
    except (KeyError, ValueError, TypeError):
        return None

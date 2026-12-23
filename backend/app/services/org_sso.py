"""Connexion unique par l'annuaire de l'organisation (recommandation C12).

OpenID Connect, code d'autorisation + PKCE, comme la connexion avec Google ou Microsoft
(`services/oauth.py`), mais avec le fournisseur d'identité déclaré par l'espace :

- le domaine de l'adresse saisie désigne l'espace (domaine prouvé par DNS, configuration active) ;
- l'émetteur, l'audience, l'expiration et le `nonce` du jeton d'identité sont contrôlés, et le
  jeton est reçu directement du fournisseur par HTTPS (OpenID Connect § 3.1.3.7) ;
- l'adresse prouvée doit appartenir à un domaine vérifié de cet espace ;
- une personne déjà inscrite n'entre ainsi que si elle est membre de l'espace ; sinon, avec la
  création automatique, un compte est créé et ajouté à l'espace avec le rôle choisi.
"""

import base64
import hashlib
import json
import re
import secrets
import time
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import crypto
from app.core.config import get_settings
from app.models.org_sso import OrgSso

COOKIE = "trasseo_sso"
COOKIE_PATH = "/api/v1/auth/sso"
STATE_SECONDS = 600
TIMEOUT = httpx.Timeout(15.0)
TXT_NAME = "_trasseo"
TXT_PREFIX = "trasseo-verification="
DOH_URL = "https://cloudflare-dns.com/dns-query"
# Remplacé par les tests (httpx.MockTransport).
transport: httpx.AsyncBaseTransport | None = None

DOMAIN = re.compile(r"^(?=.{4,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
# Messageries ouvertes à tous : personne n'en est « propriétaire ».
PUBLIC_DOMAINS = {
    "gmail.com",
    "googlemail.com",
    "yahoo.com",
    "yahoo.fr",
    "hotmail.com",
    "hotmail.fr",
    "outlook.com",
    "outlook.fr",
    "live.com",
    "live.fr",
    "msn.com",
    "icloud.com",
    "me.com",
    "aol.com",
    "proton.me",
    "protonmail.com",
    "gmx.com",
    "gmx.fr",
    "mail.com",
    "yandex.com",
    "orange.fr",
    "free.fr",
    "laposte.net",
}


class SsoError(Exception):
    """Motif court (disabled, failed, unknown, unverified, mfa, cancelled)."""


def domain_of(email: str) -> str:
    return email.strip().lower().rpartition("@")[2]


def clean_domain(value: str) -> str | None:
    domain = value.strip().lower().removeprefix("@").rstrip(".")
    if not DOMAIN.match(domain) or domain in PUBLIC_DOMAINS:
        return None
    return domain


def redirect_uri() -> str:
    return f"{get_settings().public_url.rstrip('/')}/api/v1/auth/sso/callback"


def active(config: OrgSso | None) -> bool:
    return bool(
        config
        and config.enabled
        and config.issuer
        and config.client_id
        and config.client_secret
        and config.verified_domains
    )


async def for_email(session: AsyncSession, email: str) -> OrgSso | None:
    """Configuration active qui couvre le domaine de l'adresse (session sans RLS)."""
    domain = domain_of(email)
    if not domain:
        return None
    rows = await session.scalars(select(OrgSso).where(OrgSso.enabled.is_(True)))
    for config in rows:
        if active(config) and domain in (config.verified_domains or []):
            return config
    return None


async def _get_json(url: str, **kwargs: Any) -> dict[str, Any]:
    async with httpx.AsyncClient(transport=transport, timeout=TIMEOUT) as client:
        response = await client.get(url, **kwargs)
    if response.status_code != 200:
        raise SsoError("failed")
    data = response.json()
    if not isinstance(data, dict):
        raise SsoError("failed")
    return data


async def discover(issuer: str) -> dict[str, Any]:
    """Document de découverte OpenID ; son émetteur doit être celui configuré."""
    if not issuer.startswith("https://"):
        raise SsoError("failed")
    data = await _get_json(issuer.rstrip("/") + "/.well-known/openid-configuration")
    for key in ("authorization_endpoint", "token_endpoint"):
        if not str(data.get(key, "")).startswith("https://"):
            raise SsoError("failed")
    if str(data.get("issuer", "")).rstrip("/") != issuer.rstrip("/"):
        raise SsoError("failed")
    return data


async def txt_records(name: str) -> list[str]:
    """Enregistrements TXT d'un nom (DNS sur HTTPS)."""
    data = await _get_json(
        DOH_URL, params={"name": name, "type": "TXT"}, headers={"Accept": "application/dns-json"}
    )
    out = []
    for answer in data.get("Answer") or []:
        if isinstance(answer, dict) and answer.get("type") == 16:
            out.append(str(answer.get("data", "")).replace('" "', "").strip('"'))
    return out


async def verify_domain(domain: str, token: str) -> bool:
    try:
        records = await txt_records(f"{TXT_NAME}.{domain}")
    except (SsoError, httpx.HTTPError, ValueError):
        return False
    expected = TXT_PREFIX + token
    return any(secrets.compare_digest(r.strip(), expected) for r in records)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


async def start(config: OrgSso, email: str, challenge: str = "") -> tuple[str, str]:
    """(adresse du fournisseur, contenu chiffré du cookie d'état)."""
    meta = await discover(config.issuer)
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    params = {
        "client_id": config.client_id,
        "response_type": "code",
        "redirect_uri": redirect_uri(),
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "code_challenge": _b64(hashlib.sha256(verifier.encode()).digest()),
        "code_challenge_method": "S256",
        "login_hint": email,
    }
    cookie = crypto.encrypt(
        json.dumps(
            {
                "org": str(config.organization_id),
                "state": state,
                "nonce": nonce,
                "verifier": verifier,
                "app_challenge": challenge,
                "exp": int(time.time()) + STATE_SECONDS,
            }
        )
    )
    separator = "&" if "?" in meta["authorization_endpoint"] else "?"
    return f"{meta['authorization_endpoint']}{separator}{urlencode(params)}", cookie


def read_cookie(value: str | None, state: str) -> dict[str, Any]:
    raw = crypto.decrypt(value) if value else None
    data = json.loads(raw) if raw else None
    if (
        not isinstance(data, dict)
        or not secrets.compare_digest(str(data.get("state", "")), state)
        or int(data.get("exp", 0)) < time.time()
    ):
        raise SsoError("failed")
    return data


async def verified_email(config: OrgSso, code: str, state: dict[str, Any]) -> str:
    """Adresse prouvée par l'annuaire de l'organisation, dans un de ses domaines vérifiés."""
    meta = await discover(config.issuer)
    async with httpx.AsyncClient(transport=transport, timeout=TIMEOUT) as client:
        response = await client.post(
            meta["token_endpoint"],
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri(),
                "client_id": config.client_id,
                "client_secret": config.client_secret,
                "code_verifier": str(state["verifier"]),
            },
            headers={"Accept": "application/json"},
        )
    if response.status_code != 200:
        raise SsoError("failed")
    id_token = response.json().get("id_token")
    if not isinstance(id_token, str):
        raise SsoError("failed")
    try:
        claims: dict[str, Any] = jwt.decode(
            id_token,
            options={"verify_signature": False, "verify_exp": True, "verify_aud": True},
            audience=config.client_id,
            leeway=60,
        )
    except jwt.PyJWTError as exc:
        raise SsoError("failed") from exc
    if not secrets.compare_digest(str(claims.get("nonce", "")), str(state["nonce"])):
        raise SsoError("failed")
    if str(claims.get("iss", "")).rstrip("/") != config.issuer.rstrip("/"):
        raise SsoError("failed")
    email = str(claims.get("email") or claims.get("preferred_username") or "").lower()
    if "@" not in email or claims.get("email_verified") is False:
        raise SsoError("unverified")
    if domain_of(email) not in (config.verified_domains or []):
        raise SsoError("unverified")
    return email

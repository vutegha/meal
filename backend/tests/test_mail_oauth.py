"""Envoi des e-mails d'une organisation par son compte Microsoft 365 (OAuth, XOAUTH2)."""

import base64
import json
import secrets
import smtplib
import time
from email.message import EmailMessage
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import system_session
from app.services import mail_oauth, mailer, oauth
from tests.conftest import register
from tests.test_organizations import add_member, login
from tests.test_team_mail import _public_dns, _set_plan


def _jwt(claims: dict[str, Any]) -> str:
    def part(data: dict[str, Any]) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()

    return f"{part({'alg': 'RS256', 'typ': 'JWT'})}.{part(claims)}.c2ln"


@pytest.fixture
def microsoft(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    # Valeurs tirées au hasard : aucun identifiant figé dans le dépôt.
    state: dict[str, Any] = {
        "client": secrets.token_hex(8),
        "refresh": secrets.token_urlsafe(24),
        "access": secrets.token_urlsafe(24),
        "email": "Alertes@Kivu.org",
        "refused": False,
        "calls": [],
    }
    monkeypatch.setattr(get_settings(), "microsoft_client_id", state["client"])
    monkeypatch.setattr(get_settings(), "microsoft_client_secret", secrets.token_hex(8))

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "login.microsoftonline.com"
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        state["calls"].append(form)
        if state["refused"]:
            return httpx.Response(400, json={"error": "invalid_grant"})
        if form["grant_type"] == "authorization_code":
            assert form["code"] == "le-code" and form["code_verifier"]
            assert form["redirect_uri"].endswith("/api/v1/mail-oauth/microsoft/callback")
            claims = {
                "aud": state["client"],
                "exp": int(time.time()) + 300,
                "nonce": state["nonce"],
                "preferred_username": state["email"],
            }
            return httpx.Response(
                200, json={"id_token": _jwt(claims), "refresh_token": state["refresh"]}
            )
        assert form["grant_type"] == "refresh_token"
        assert form["refresh_token"] == state["refresh"]
        assert "SMTP.Send" in form["scope"]
        return httpx.Response(200, json={"access_token": state["access"]})

    monkeypatch.setattr(oauth, "transport", httpx.MockTransport(handler))
    return state


async def _connect(client: AsyncClient, h: dict[str, str], org: str, state: dict[str, Any]) -> str:
    url = f"/api/v1/orgs/{org}/mail-settings"
    r = await client.post(f"{url}/oauth/microsoft/start", headers=h)
    assert r.status_code == 200, r.text
    query = {k: v[0] for k, v in parse_qs(urlparse(r.json()["url"]).query).items()}
    assert "SMTP.Send" in query["scope"] and query["code_challenge_method"] == "S256"
    state["nonce"] = query["nonce"]
    r = await client.get(
        "/api/v1/mail-oauth/microsoft/callback",
        params={"code": "le-code", "state": query["state"]},
    )
    assert r.status_code == 302
    return r.headers["location"]


async def test_connect_send_and_disconnect(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch, microsoft: dict[str, Any]
) -> None:
    ctx = await register(client, "admin@example.org")
    h, org = ctx["headers"], ctx["org_id"]
    url = f"/api/v1/orgs/{org}/mail-settings"
    await add_member(client, ctx, "agent@example.org", "field_agent")
    agent_h = await login(client, "agent@example.org")

    # Formule Institution et administrateur seulement.
    await _set_plan(org, "team")
    assert (await client.post(f"{url}/oauth/microsoft/start", headers=h)).status_code == 402
    await _set_plan(org, "institution")
    r = await client.post(f"{url}/oauth/microsoft/start", headers=agent_h)
    assert r.status_code == 403
    assert (await client.post(f"{url}/oauth/google/start", headers=h)).status_code == 404
    assert (await client.get(url, headers=h)).json()["oauth_providers"] == ["microsoft"]

    # Mode OAuth sans compte connecté : refusé.
    r = await client.patch(url, headers=h, json={"smtp_auth": "oauth", "smtp_enabled": True})
    assert r.status_code == 422

    location = await _connect(client, h, org, microsoft)
    assert location.endswith(f"/orgs/{org}/messagerie?oauth=ok")
    out = (await client.get(url, headers=h)).json()
    assert out["smtp_auth"] == "oauth" and out["oauth_provider"] == "microsoft"
    assert out["oauth_email"] == "alertes@kivu.org" and out["route"] == "organization"
    assert "oauth_refresh_token" not in out
    async with system_session() as session:
        stored = await session.scalar(
            text("SELECT oauth_refresh_token FROM org_mail_settings WHERE organization_id = :o"),
            {"o": org},
        )
    assert stored and microsoft["refresh"] not in stored

    sent: list[tuple[EmailMessage, mailer.Server]] = []

    def fake_send_now(message: EmailMessage, server: mailer.Server | None = None) -> None:
        assert server is not None
        sent.append((message, server))

    monkeypatch.setattr(mailer, "send_now", fake_send_now)
    r = await client.post(f"{url}/test", headers=h)
    assert r.status_code == 200 and r.json()["ok"] is True, r.text
    message, used = sent[0]
    assert used.host == "smtp.office365.com" and used.port == 587
    assert used.user == "alertes@kivu.org" and used.oauth_token == microsoft["access"]
    assert "alertes@kivu.org" in message["From"]

    # Accès retiré chez Microsoft : retour au serveur de la plateforme (aucun ici).
    microsoft["refused"] = True
    r = await client.post(f"{url}/test", headers=h)
    assert r.json()["route"] == "none"
    microsoft["refused"] = False

    r = await client.delete(f"{url}/oauth", headers=h)
    assert r.status_code == 200
    out = r.json()
    assert out["oauth_email"] == "" and out["smtp_enabled"] is False and out["route"] == "none"
    async with system_session() as session:
        actions = (
            await session.scalars(
                text("SELECT action FROM audit_logs WHERE organization_id = :o"), {"o": org}
            )
        ).all()
    assert "organization.mail_oauth_connected" in actions
    assert "organization.mail_oauth_disconnected" in actions


async def test_callback_refuses_bad_state_and_former_admin(
    client: AsyncClient, microsoft: dict[str, Any]
) -> None:
    ctx = await register(client, "admin@example.org")
    h, org = ctx["headers"], ctx["org_id"]
    await _set_plan(org, "institution")
    callback = "/api/v1/mail-oauth/microsoft/callback"

    r = await client.get(callback, params={"code": "le-code", "state": "faux"})
    assert r.status_code == 302 and r.headers["location"].endswith("/?oauth=failed")

    r = await client.post(f"/api/v1/orgs/{org}/mail-settings/oauth/microsoft/start", headers=h)
    state = parse_qs(urlparse(r.json()["url"]).query)["state"][0]
    # Retour vers un autre fournisseur que celui de la demande : refusé.
    r = await client.get(
        "/api/v1/mail-oauth/google/callback", params={"code": "le-code", "state": state}
    )
    assert r.headers["location"].endswith("/?oauth=failed")
    # Refus sur la page de Microsoft.
    r = await client.get(callback, params={"error": "access_denied", "state": state})
    assert r.headers["location"].endswith("?oauth=cancelled")

    # Plus administrateur entre la demande et le retour : rien n'est enregistré.
    async with system_session() as session:
        await session.execute(
            text("UPDATE memberships SET role = 'viewer' WHERE organization_id = :o"), {"o": org}
        )
        await session.commit()
    r = await client.get(callback, params={"code": "le-code", "state": state})
    assert r.headers["location"].endswith("?oauth=failed")
    assert microsoft["calls"] == []


def test_send_now_authenticates_with_xoauth2(monkeypatch: pytest.MonkeyPatch) -> None:
    token = secrets.token_urlsafe(16)
    seen: dict[str, Any] = {}

    class FakeSMTP:
        def __init__(self, host: str, port: int, timeout: float) -> None:
            seen["host"] = host

        def __enter__(self) -> "FakeSMTP":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def ehlo(self) -> None:
            return None

        def starttls(self, **kwargs: object) -> None:
            seen["tls"] = True

        def login(self, user: str, password: str) -> None:
            raise AssertionError("pas de mot de passe en OAuth")

        def auth(self, mechanism: str, authobject: Any, initial_response_ok: bool = True) -> None:
            seen["auth"] = (mechanism, authobject())

        def send_message(self, message: EmailMessage) -> None:
            seen["sent"] = message["To"]

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    _public_dns(monkeypatch)
    server = mailer.Server(
        host="smtp.office365.com",
        port=587,
        security="starttls",
        user="alertes@kivu.org",
        password="",
        sender="alertes@kivu.org",
        external=True,
        oauth_token=token,
    )
    mailer.send_now(mailer.build("x@example.org", "Essai", "Corps"), server)
    assert seen["tls"] is True and seen["sent"] == "x@example.org"
    assert seen["auth"] == ("XOAUTH2", mail_oauth.xoauth2("alertes@kivu.org", token))

import secrets
import socket
from email.message import EmailMessage
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.core.db import SessionLocal, system_session
from app.services import mailer
from tests.conftest import register
from tests.test_organizations import add_member, login


async def _set_plan(org_id: str, plan: str) -> None:
    async with SessionLocal() as session:
        await session.execute(
            text("UPDATE subscriptions SET plan = :plan WHERE organization_id = :org"),
            {"plan": plan, "org": org_id},
        )
        await session.commit()


async def test_suspend_and_reactivate_member(client: AsyncClient) -> None:
    ctx = await register(client, "admin@example.org")
    h, org = ctx["headers"], ctx["org_id"]
    agent = await add_member(client, ctx, "agent@example.org", "field_agent")
    agent_h = await login(client, "agent@example.org")
    base = f"/api/v1/orgs/{org}/members"
    assert (await client.get(f"/api/v1/orgs/{org}/profile", headers=agent_h)).status_code == 200

    # Seul l'administrateur suspend ; jamais son propre accès.
    r = await client.post(f"{base}/{agent['id']}/suspend", headers=agent_h)
    assert r.status_code == 403
    me = next(
        m
        for m in (await client.get(base, headers=h)).json()
        if m["user"]["id"] != agent["user"]["id"]
    )
    assert (await client.post(f"{base}/{me['id']}/suspend", headers=h)).status_code == 409

    r = await client.post(f"{base}/{agent['id']}/suspend", headers=h)
    assert r.status_code == 200 and r.json()["suspended_at"]
    r = await client.get(f"/api/v1/orgs/{org}/profile", headers=agent_h)
    assert r.status_code == 403 and "suspendu" in r.json()["detail"]
    mine = (await client.get("/api/v1/auth/me", headers=agent_h)).json()["organizations"][0]
    assert mine["access_suspended"] is True

    r = await client.post(f"{base}/{agent['id']}/reactivate", headers=h)
    assert r.status_code == 200 and r.json()["suspended_at"] is None
    assert (await client.get(f"/api/v1/orgs/{org}/profile", headers=agent_h)).status_code == 200

    async with system_session() as session:
        actions = (
            await session.scalars(
                text("SELECT action FROM audit_logs WHERE organization_id = :o"), {"o": org}
            )
        ).all()
    assert "member.suspended" in actions and "member.reactivated" in actions


async def test_last_active_admin_cannot_be_suspended(client: AsyncClient) -> None:
    ctx = await register(client, "admin@example.org")
    org = ctx["org_id"]
    second = await add_member(client, ctx, "admin2@example.org", "admin")
    second_h = await login(client, "admin2@example.org")
    base = f"/api/v1/orgs/{org}/members"
    first = next(
        m
        for m in (await client.get(base, headers=ctx["headers"])).json()
        if m["id"] != second["id"]
    )
    r = await client.post(f"{base}/{first['id']}/suspend", headers=second_h)
    assert r.status_code == 200
    # Le second administrateur est maintenant le seul actif : son rôle ne peut plus baisser.
    r = await client.patch(f"{base}/{second['id']}", headers=second_h, json={"role": "viewer"})
    assert r.status_code == 409


def _public_dns(monkeypatch: pytest.MonkeyPatch, address: str = "93.184.216.34") -> None:
    def fake(host: str, port: int, *args: Any, **kwargs: Any) -> list[Any]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake)


async def test_mail_settings(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = await register(client, "admin@example.org")
    h, org = ctx["headers"], ctx["org_id"]
    url = f"/api/v1/orgs/{org}/mail-settings"
    await add_member(client, ctx, "agent@example.org", "field_agent")
    agent_h = await login(client, "agent@example.org")
    assert (await client.get(url, headers=agent_h)).status_code == 403

    r = await client.patch(
        url, headers=h, json={"sender_name": "ONG Kivu", "reply_to": "contact@kivu.org"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["sender_name"] == "ONG Kivu" and r.json()["route"] == "none"

    # Valeur tirée au hasard : aucun identifiant figé dans le dépôt.
    password = secrets.token_urlsafe(12)
    server = {
        "smtp_enabled": True,
        "smtp_host": "smtp.kivu.org",
        "smtp_port": 587,
        "smtp_user": "alertes@kivu.org",
        "smtp_password": password,
        "smtp_from": "alertes@kivu.org",
    }
    _public_dns(monkeypatch)
    # Serveur propre : formule Institution seulement.
    await _set_plan(org, "team")
    assert (await client.patch(url, headers=h, json=server)).status_code == 402
    await _set_plan(org, "institution")
    # Port ou adresse non permis : refusés.
    r = await client.patch(url, headers=h, json={**server, "smtp_port": 5432})
    assert r.status_code == 422
    _public_dns(monkeypatch, "10.0.0.5")
    assert (await client.patch(url, headers=h, json=server)).status_code == 422
    _public_dns(monkeypatch)

    r = await client.patch(url, headers=h, json=server)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["route"] == "organization" and out["smtp_password_set"] is True
    assert "smtp_password" not in out
    async with system_session() as session:
        stored = await session.scalar(
            text("SELECT smtp_password FROM org_mail_settings WHERE organization_id = :o"),
            {"o": org},
        )
    assert stored and password not in stored

    # Mot de passe absent : inchangé.
    r = await client.patch(url, headers=h, json={"smtp_user": "alertes@kivu.org"})
    assert r.json()["smtp_password_set"] is True

    sent: list[tuple[EmailMessage, mailer.Server]] = []

    def fake_send_now(message: EmailMessage, server: mailer.Server | None = None) -> None:
        assert server is not None
        sent.append((message, server))

    monkeypatch.setattr(mailer, "send_now", fake_send_now)
    r = await client.post(f"{url}/test", headers=h)
    assert r.status_code == 200 and r.json()["ok"] is True, r.text
    message, used = sent[0]
    assert used.host == "smtp.kivu.org" and used.password == password
    assert message["From"] == "ONG Kivu <alertes@kivu.org>"
    assert message["Reply-To"] == "contact@kivu.org"
    assert message["To"] == "admin@example.org"

    # Les invitations partent aussi par ce serveur.
    r = await client.post(
        f"/api/v1/orgs/{org}/members",
        headers=h,
        json={"email": "nouveau@example.org", "role": "viewer", "full_name": "Nouveau"},
    )
    assert r.status_code == 201 and r.json()["invite_emailed"] is True
    assert sent[-1][0]["To"] == "nouveau@example.org"

    # Formule descendue : retour au serveur de la plateforme (aucun ici).
    await _set_plan(org, "team")
    assert (await client.get(url, headers=h)).json()["route"] == "none"


def test_check_host_rejects_private_addresses(monkeypatch: pytest.MonkeyPatch) -> None:
    _public_dns(monkeypatch, "127.0.0.1")
    assert mailer.check_host("localhost", 587) is not None
    _public_dns(monkeypatch)
    assert mailer.check_host("smtp.exemple.org", 587) is None
    assert mailer.check_host("smtp.exemple.org", 6379) is not None

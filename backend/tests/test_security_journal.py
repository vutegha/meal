"""Lot 3 de l'évaluation des rôles : journal de sécurité des comptes (super admins compris),
consultations du back-office journalisées, environnement affiché."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from app.core.db import system_session
from app.models import PlatformAuditLog, User
from tests.conftest import register
from tests.test_sessions import PASSWORD

AUTH = "/api/v1/auth"


async def test_account_security_events(client: AsyncClient) -> None:
    ctx = await register(client, "a@example.org")
    r = await client.post(f"{AUTH}/login", json={"email": "a@example.org", "password": "faux-mdp1"})
    assert r.status_code == 401
    # Adresse inconnue : rien n'est inscrit (aucune donnée sur un compte qui n'existe pas).
    await client.post(f"{AUTH}/login", json={"email": "x@example.org", "password": "faux-mdp1"})
    ok = await client.post(f"{AUTH}/login", json={"email": "a@example.org", "password": PASSWORD})
    assert ok.status_code == 200
    events = (await client.get(f"{AUTH}/security-events", headers=ctx["headers"])).json()
    actions = [e["action"] for e in events]
    assert actions[:2] == ["login", "login_failed"]
    assert events[0]["data"]["method"] == "password"


async def test_platform_admin_logins_and_views_are_logged(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await register(client, "root@example.org")
    client_ctx = await register(client, "client@example.org", org="Client")
    async with system_session() as session:
        await session.execute(
            update(User).where(User.email == "root@example.org").values(is_platform_admin=True)
        )
        await session.commit()
    r = await client.post(f"{AUTH}/login", json={"email": "root@example.org", "password": PASSWORD})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    # Connexion du super admin : dans son journal de sécurité, même sans espace.
    events = (await client.get(f"{AUTH}/security-events", headers=h)).json()
    assert events[0]["action"] == "login"

    org = client_ctx["org_id"]
    for _ in range(2):  # deux consultations rapprochées : une seule ligne
        assert (await client.get(f"/api/v1/admin/organizations/{org}", headers=h)).is_success
    assert (await client.get("/api/v1/admin/users", headers=h)).is_success
    await client.post(f"{AUTH}/login", json={"email": "client@example.org", "password": PASSWORD})
    me = (await client.get(f"{AUTH}/me", headers=client_ctx["headers"])).json()["id"]
    r = await client.get(f"/api/v1/admin/users/{me}/security-events", headers=h)
    assert r.status_code == 200 and r.json()[0]["action"] == "login"
    async with system_session() as session:
        logged = list(await session.scalars(select(PlatformAuditLog.action)))
    assert sorted(logged) == ["view.organization", "view.user_security", "view.users"]

    summary = (await client.get("/api/v1/admin/subscriptions", headers=h)).json()["summary"]
    assert summary["environment"] and summary["demo_mode"] is False
    # Un membre d'espace n'a pas accès au journal d'un autre compte.
    r = await client.get(f"/api/v1/admin/users/{me}/security-events", headers=client_ctx["headers"])
    assert r.status_code == 404

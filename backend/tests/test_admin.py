from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.core.config import get_settings
from app.scripts.platform_admin import create as create_admin
from app.scripts.platform_admin import main as grant
from tests.conftest import owner_engine, register
from tests.test_billing import billing_of, signup


async def platform_admin(client: AsyncClient) -> dict[str, Any]:
    """Compte dédié de l'équipe de la plateforme, sans organisation."""
    assert await create_admin("ops@wemeal.org", "Ops", "motdepasse1") == 0
    r = await client.post(
        "/api/v1/auth/login", json={"email": "ops@wemeal.org", "password": "motdepasse1"}
    )
    assert r.status_code == 200, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    assert me["is_platform_admin"] is True
    assert me["organizations"] == []
    return {"headers": headers, "tokens": r.json()}


async def test_create_platform_admin_without_organization(client: AsyncClient) -> None:
    assert await create_admin("Root@Wemeal.org", "Administration", "court") == 1
    assert await create_admin("Root@Wemeal.org", "Administration", "provisoire1") == 0
    assert await create_admin("root@wemeal.org", "Administration", "provisoire1") == 1
    r = await client.post(
        "/api/v1/auth/login", json={"email": "root@wemeal.org", "password": "provisoire1"}
    )
    assert r.status_code == 200
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    assert me["is_platform_admin"] is True
    assert me["must_change_password"] is True
    assert (await client.get("/api/v1/admin/subscriptions", headers=headers)).status_code == 200


async def test_admin_is_hidden_from_other_users(client: AsyncClient) -> None:
    ctx = await register(client, "user@x.org")
    me = (await client.get("/api/v1/auth/me", headers=ctx["headers"])).json()
    assert me["is_platform_admin"] is False
    r = await client.get("/api/v1/admin/subscriptions", headers=ctx["headers"])
    assert r.status_code == 404
    r = await client.patch(
        f"/api/v1/admin/subscriptions/{ctx['org_id']}",
        headers=ctx["headers"],
        json={"plan": "institution"},
    )
    assert r.status_code == 404
    assert (await client.get("/api/v1/admin/subscriptions")).status_code == 401


async def test_admin_lists_every_organization(client: AsyncClient) -> None:
    admin = await platform_admin(client)
    trial = await register(client, "trial@x.org")
    solo = await signup(client, "solo@x.org", account_type="individual", cycle="usage")
    team = await register(client, "team@x.org")
    await client.post(
        f"/api/v1/orgs/{team['org_id']}/billing/checkout",
        headers=team["headers"],
        json={"plan": "team", "cycle": "annual"},
    )

    r = await client.get("/api/v1/admin/subscriptions", headers=admin["headers"])
    assert r.status_code == 200, r.text
    data = r.json()
    rows = {row["organization_id"]: row for row in data["items"]}
    assert len(rows) == 3
    assert rows[solo["org_id"]]["contact_email"] == "solo@x.org"
    assert (rows[solo["org_id"]]["plan"], rows[solo["org_id"]]["credits"]) == ("solo", 5)
    assert rows[team["org_id"]]["status"] == "active"
    assert rows[team["org_id"]]["total_paid"] == "590.00"
    summary = data["summary"]
    assert summary["organizations"] == 3
    assert summary["by_status"] == {"trialing": 1, "active": 2, "canceled": 0, "expired": 0}
    assert summary["monthly_recurring"] == "49.17"
    assert summary["revenue_last_30_days"] == "590.00"

    r = await client.get(
        "/api/v1/admin/subscriptions", headers=admin["headers"], params={"q": "SOLO@"}
    )
    assert [row["organization_id"] for row in r.json()["items"]] == [solo["org_id"]]
    r = await client.get(
        "/api/v1/admin/subscriptions", headers=admin["headers"], params={"status": "trialing"}
    )
    assert [row["organization_id"] for row in r.json()["items"]] == [trial["org_id"]]
    assert r.json()["summary"]["organizations"] == 3


async def test_admin_updates_a_subscription(client: AsyncClient) -> None:
    admin = await platform_admin(client)
    team = await register(client, "late@x.org")
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("UPDATE subscriptions SET trial_ends_at = :end WHERE organization_id = :org"),
            {"end": datetime.now(UTC) - timedelta(days=3), "org": team["org_id"]},
        )
    assert (await billing_of(client, team))["status"] == "expired"
    url = f"/api/v1/admin/subscriptions/{team['org_id']}"

    # Paiement reçu hors ligne : Institution active pour un an.
    r = await client.patch(
        url,
        headers=admin["headers"],
        json={"plan": "institution", "cycle": "annual", "status": "active", "note": "Virement"},
    )
    assert r.status_code == 200, r.text
    row = r.json()
    assert (row["plan"], row["cycle"], row["status"]) == ("institution", "annual", "active")
    end = datetime.fromisoformat(row["current_period_end"])
    assert timedelta(days=364) < end - datetime.now(UTC) <= timedelta(days=365)
    me = (await client.get("/api/v1/auth/me", headers=team["headers"])).json()
    assert "messaging" in me["organizations"][0]["features"]

    r = await client.patch(url, headers=admin["headers"], json={"extend_days": 30})
    assert datetime.fromisoformat(r.json()["current_period_end"]) - end == timedelta(days=30)

    r = await client.patch(
        url, headers=admin["headers"], json={"cycle": "usage", "add_credits": 40}
    )
    assert (r.json()["status"], r.json()["credits"]) == ("active", 40)
    r = await client.patch(url, headers=admin["headers"], json={"add_credits": -100})
    assert r.json()["credits"] == 0

    # Une formule individuelle n'accueille qu'une personne.
    await client.post(
        f"/api/v1/orgs/{team['org_id']}/members",
        headers=team["headers"],
        json={
            "email": "second@x.org",
            "role": "viewer",
            "full_name": "Second",
            "initial_password": "motdepasse1",
        },
    )
    r = await client.patch(url, headers=admin["headers"], json={"plan": "solo"})
    assert r.status_code == 409
    r = await client.patch(
        "/api/v1/admin/subscriptions/00000000-0000-0000-0000-000000000000",
        headers=admin["headers"],
        json={"plan": "team"},
    )
    assert r.status_code == 404

    # Les changements apparaissent dans le journal de l'espace.
    audit = await client.get(f"/api/v1/orgs/{team['org_id']}/audit", headers=team["headers"])
    entries = [e for e in audit.json() if e["action"] == "subscription.admin_updated"]
    assert len(entries) == 4
    first = entries[-1]
    assert first["data"]["before"]["plan"] == "team"
    assert first["data"]["after"]["plan"] == "institution"
    # La note interne de l'équipe reste au journal de la plateforme, invisible du client.
    assert "note" not in first["data"]
    async with owner_engine.begin() as conn:
        notes = await conn.scalars(
            text(
                "SELECT data->>'note' FROM platform_audit_logs "
                "WHERE action = 'subscription.admin_updated' AND organization_id = :org"
            ),
            {"org": team["org_id"]},
        )
        assert "Virement" in list(notes)


async def test_back_office_requires_mfa_in_production(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    admin = await platform_admin(client)
    settings = get_settings()
    monkeypatch.setattr(settings, "environment", "production")
    r = await client.get("/api/v1/admin/subscriptions", headers=admin["headers"])
    assert r.status_code == 403
    assert "double authentification" in r.json()["detail"]
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("UPDATE users SET totp_enabled_at = now() WHERE email = :email"),
            {"email": "ops@wemeal.org"},
        )
    r = await client.get("/api/v1/admin/subscriptions", headers=admin["headers"])
    assert r.status_code == 200


async def test_platform_admin_stays_out_of_organizations(client: AsyncClient) -> None:
    admin = await platform_admin(client)
    # Pas d'espace créé par l'équipe de la plateforme…
    r = await client.post("/api/v1/orgs", headers=admin["headers"], json={"name": "Perso"})
    assert r.status_code == 409
    # …ni d'ajout à l'espace d'un client.
    org = await register(client, "client@x.org")
    r = await client.post(
        f"/api/v1/orgs/{org['org_id']}/members",
        headers=org["headers"],
        json={"email": "ops@wemeal.org", "role": "viewer"},
    )
    assert r.status_code == 409
    # Un membre d'organisation ne reçoit pas l'accès au back-office.
    assert await grant("client@x.org", revoke=False) == 1
    me = (await client.get("/api/v1/auth/me", headers=org["headers"])).json()
    assert me["is_platform_admin"] is False


async def test_back_office_actions_are_logged(client: AsyncClient) -> None:
    admin = await platform_admin(client)
    r = await client.put(
        "/api/v1/admin/messaging/settings",
        headers=admin["headers"],
        json={
            "default_channel": "sms",
            "fallback_sms": True,
            "fallback_email": False,
            "template_followup": "",
            "template_alert": "",
            "template_languages": ["fr"],
        },
    )
    assert r.status_code == 200, r.text
    r = await client.post(
        "/api/v1/admin/messaging/test",
        headers=admin["headers"],
        json={"channel": "sms", "to": "+243990001234"},
    )
    assert r.status_code == 200
    async with owner_engine.begin() as conn:
        rows = (
            await conn.execute(
                text("SELECT action, data FROM platform_audit_logs ORDER BY created_at")
            )
        ).all()
    actions = [row.action for row in rows]
    assert "messaging.update_settings" in actions and "messaging.send_test" in actions
    # Destinataire de l'essai masqué.
    test = next(row.data for row in rows if row.action == "messaging.send_test")
    assert test["to"] == "…1234"

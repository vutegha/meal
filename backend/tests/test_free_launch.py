"""Lancement gratuit : prix et paiements masqués, toutes les fonctions ouvertes."""

from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient

from tests.test_admin import platform_admin
from tests.test_billing import billing_of, set_subscription, signup


async def start_free_launch(client: AsyncClient, ops: dict[str, Any] | None = None) -> None:
    ops = ops or await platform_admin(client)
    r = await client.put("/api/v1/admin/launch", headers=ops["headers"], json={"free": True})
    assert r.status_code == 200, r.text
    assert r.json()["free"] is True


async def features(client: AsyncClient, ctx: dict[str, Any]) -> list[str]:
    me = (await client.get("/api/v1/auth/me", headers=ctx["headers"])).json()
    return list(next(o for o in me["organizations"] if o["id"] == ctx["org_id"])["features"])


async def test_back_office_switches_free_launch(client: AsyncClient) -> None:
    ops = await platform_admin(client)
    r = await client.get("/api/v1/admin/launch", headers=ops["headers"])
    # Les tests coupent le lancement gratuit par la configuration (FREE_LAUNCH=false).
    assert r.json() == {"free": False, "default": False}
    ctx = await signup(client, "client@x.org", account_type="organization", organization_name="ONG")
    refused = await client.put("/api/v1/admin/launch", headers=ctx["headers"], json={"free": True})
    assert refused.status_code in (403, 404)

    await start_free_launch(client, ops)
    assert (await client.get("/api/v1/billing/plans")).json()["free_launch"] is True
    r = await client.put("/api/v1/admin/launch", headers=ops["headers"], json={"free": False})
    assert r.json()["free"] is False
    assert (await client.get("/api/v1/billing/plans")).json()["free_launch"] is False


async def test_public_catalog_hides_prices(client: AsyncClient) -> None:
    await start_free_launch(client)
    catalog = (await client.get("/api/v1/billing/plans")).json()
    assert catalog["free_launch"] is True
    assert catalog["payment_instructions"] == "" and catalog["mobile_money_online"] is False
    assert all(plan["prices"] is None for plan in catalog["plans"])
    assert all(addon["prices"] == {"monthly": None, "annual": None} for addon in catalog["addons"])
    plans = {plan["id"]: plan for plan in catalog["plans"]}
    # Chaque formule annonce ce qui est vraiment ouvert : tout, selon le type de compte.
    assert "messaging" in plans["solo"]["features"] and "team" not in plans["solo"]["features"]
    assert "sso" in plans["team"]["features"] and "data_api" in plans["team"]["features"]
    assert plans["team"]["limits"]["projects"] is None
    assert plans["team"]["limits"]["members"] is None
    assert plans["solo"]["limits"]["members"] == 1


async def test_every_space_gets_all_features_and_addon(client: AsyncClient) -> None:
    await start_free_launch(client)
    org = await signup(
        client, "ong@x.org", account_type="organization", organization_name="ONG", plan="team"
    )
    solo = await signup(client, "solo@x.org", account_type="individual")
    org_features = await features(client, org)
    for feature in ("messaging", "own_smtp", "data_api", "sso", "team", "project_drafting"):
        assert feature in org_features
    solo_features = await features(client, solo)
    assert "project_drafting" in solo_features and "messaging" in solo_features
    assert "team" not in solo_features

    billing = await billing_of(client, org)
    assert billing["free_launch"] is True and billing["status"] == "active"
    assert billing["limits"]["projects"] is None


async def test_expired_trial_and_project_limit_do_not_apply(client: AsyncClient) -> None:
    await start_free_launch(client)
    ctx = await signup(client, "solo2@x.org", account_type="individual")
    await set_subscription(
        ctx["org_id"], status="trialing", trial_ends_at=datetime.now(UTC) - timedelta(days=3)
    )
    assert (await billing_of(client, ctx))["status"] == "active"
    # La formule Solo limite à 3 projets : le lancement gratuit lève la limite.
    for i in range(4):
        r = await client.post(
            f"/api/v1/orgs/{ctx['org_id']}/projects",
            headers=ctx["headers"],
            json={"code": f"P{i}", "title": f"Projet {i}", "currency": "USD"},
        )
        assert r.status_code == 201, r.text


async def test_no_payment_is_taken(client: AsyncClient) -> None:
    await start_free_launch(client)
    ctx = await signup(client, "pay@x.org", account_type="organization", organization_name="ONG")
    url = f"/api/v1/orgs/{ctx['org_id']}/billing"
    r = await client.post(
        f"{url}/checkout", headers=ctx["headers"], json={"plan": "institution", "cycle": "monthly"}
    )
    assert r.status_code == 409 and "gratuites" in r.json()["detail"]
    r = await client.post(
        f"{url}/addons/project_drafting/checkout", headers=ctx["headers"], json={"cycle": "monthly"}
    )
    assert r.status_code == 409

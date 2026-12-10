"""Options d'abonnement : vendues à part, sur toutes les formules."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.core.db import SessionLocal, bind_org
from app.models import AiCall
from app.services import billing
from app.services.ai import log_call
from tests.conftest import TEST_PASSWORD, register
from tests.test_admin import platform_admin
from tests.test_billing import billing_of, set_subscription, signup

ADDON = "project_drafting"


def addon_url(ctx: dict[str, Any], action: str) -> str:
    return f"/api/v1/orgs/{ctx['org_id']}/billing/addons/{ADDON}/{action}"


async def pay_plan(client: AsyncClient, ctx: dict[str, Any], plan: str) -> None:
    r = await client.post(
        f"/api/v1/orgs/{ctx['org_id']}/billing/checkout",
        headers=ctx["headers"],
        json={"plan": plan, "cycle": "monthly"},
    )
    assert r.status_code == 200, r.text


async def buy(client: AsyncClient, ctx: dict[str, Any], **body: Any) -> Any:
    return await client.post(
        addon_url(ctx, "checkout"), headers=ctx["headers"], json={"cycle": "monthly", **body}
    )


async def features(client: AsyncClient, ctx: dict[str, Any]) -> list[str]:
    me = (await client.get("/api/v1/auth/me", headers=ctx["headers"])).json()
    return list(next(o for o in me["organizations"] if o["id"] == ctx["org_id"])["features"])


async def test_catalog_lists_the_addon_apart_from_plans(client: AsyncClient) -> None:
    catalog = (await client.get("/api/v1/billing/plans")).json()
    [addon] = catalog["addons"]
    assert addon["id"] == ADDON and addon["available"] is True
    assert addon["prices"] == {"monthly": "30", "annual": "300"}
    assert addon["monthly_credits"] == 3 and addon["features"] == [ADDON]
    # Aucune formule ne comprend l'option.
    assert all(ADDON not in plan["features"] for plan in catalog["plans"])


async def test_addon_without_price_is_announced_but_not_sold(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = await register(client, "attente@x.org")
    await pay_plan(client, ctx, "team")
    monkeypatch.setattr(get_settings(), "drafting_addon_monthly_usd", None)
    [addon] = (await client.get("/api/v1/billing/plans")).json()["addons"]
    assert addon["available"] is False and addon["prices"]["monthly"] is None
    r = await buy(client, ctx)
    assert r.status_code == 409 and "prix" in r.json()["detail"]
    assert ADDON not in await features(client, ctx)


async def test_back_office_sets_addon_prices(client: AsyncClient) -> None:
    ops = await platform_admin(client)
    ctx = await register(client, "client@x.org")
    url = f"/api/v1/admin/addons/{ADDON}"
    body = {"monthly": "25", "annual": "250", "monthly_credits": 12}
    assert (await client.put(url, headers=ctx["headers"], json=body)).status_code in (403, 404)

    [listed] = (await client.get("/api/v1/admin/addons", headers=ops["headers"])).json()
    assert listed["defaults"] == {"monthly": "30", "annual": "300", "monthly_credits": 3}
    r = await client.put(url, headers=ops["headers"], json=body)
    assert r.status_code == 200, r.text
    assert r.json()["available"] is True and r.json()["monthly"] == "25"
    [addon] = (await client.get("/api/v1/billing/plans")).json()["addons"]
    assert addon["prices"] == {"monthly": "25", "annual": "250"}
    assert addon["monthly_credits"] == 12
    # Le prix du back-office s'applique à l'achat.
    paid = (await buy(client, ctx)).json()
    assert Decimal(paid["payment"]["amount"]) == Decimal("25")

    # Prix vidé : l'option est annoncée mais ne se vend plus.
    empty = {"monthly": None, "annual": None, "monthly_credits": None}
    r = await client.put(url, headers=ops["headers"], json=empty)
    assert r.json()["available"] is False
    assert (await buy(client, ctx)).status_code == 409
    assert (
        await client.put("/api/v1/admin/addons/inconnue", headers=ops["headers"], json=body)
    ).status_code == 404


@pytest.mark.parametrize(
    ("email", "account", "plan"),
    [
        ("solo@x.org", {"account_type": "individual"}, "solo"),
        ("equipe@x.org", {"organization_name": "ONG Équipe"}, "team"),
        ("institution@x.org", {"organization_name": "ONG Institution"}, "institution"),
    ],
)
async def test_addon_opens_its_feature_on_every_plan(
    client: AsyncClient, email: str, account: dict[str, Any], plan: str
) -> None:
    ctx = await signup(client, email, **account)
    await pay_plan(client, ctx, plan)
    assert ADDON not in await features(client, ctx)
    assert (await billing_of(client, ctx))["addons"] == []
    async with SessionLocal() as session:
        with pytest.raises(Exception) as locked:
            await billing.require_feature(session, UUID(ctx["org_id"]), ADDON)
    assert getattr(locked.value, "status_code", None) == 402
    assert "option « Rédaction de projets »" in str(getattr(locked.value, "detail", ""))

    plan_end = (await billing_of(client, ctx))["current_period_end"]
    r = await buy(client, ctx)
    assert r.status_code == 200, r.text
    payment, subscription = r.json()["payment"], r.json()["subscription"]
    assert (payment["addon"], payment["amount"], payment["status"]) == (ADDON, "30.00", "paid")
    assert payment["description"] == "Option Rédaction de projets, 1 mois"
    assert payment["receipt_number"]
    # La formule n'est ni changée ni prolongée par l'achat de l'option.
    assert (subscription["plan"], subscription["current_period_end"]) == (plan, plan_end)
    [addon] = subscription["addons"]
    assert (addon["id"], addon["cycle"], addon["status"]) == (ADDON, "monthly", "active")
    end = datetime.fromisoformat(addon["current_period_end"])
    assert timedelta(days=29) < end - datetime.now(UTC) <= timedelta(days=30)
    assert ADDON in subscription["features"] and ADDON in await features(client, ctx)
    async with SessionLocal() as session:
        await billing.require_feature(session, UUID(ctx["org_id"]), ADDON)

    receipt = await client.get(
        f"/api/v1/orgs/{ctx['org_id']}/billing/payments/{payment['id']}/receipt.pdf",
        headers=ctx["headers"],
    )
    assert receipt.status_code == 200


async def test_addon_can_be_added_during_the_trial(client: AsyncClient) -> None:
    ctx = await register(client, "essai@x.org")
    r = await buy(client, ctx)
    assert r.status_code == 200, r.text
    subscription = r.json()["subscription"]
    assert subscription["status"] == "trialing"
    assert ADDON in subscription["features"]


async def test_addon_renews_cancels_and_follows_the_plan(client: AsyncClient) -> None:
    ctx = await register(client, "suivi@x.org")
    await pay_plan(client, ctx, "team")
    assert (await buy(client, ctx, cycle="usage")).status_code == 422
    assert (
        await client.post(
            f"/api/v1/orgs/{ctx['org_id']}/billing/addons/inconnue/checkout",
            headers=ctx["headers"],
            json={"cycle": "monthly"},
        )
    ).status_code == 404

    first = (await buy(client, ctx)).json()["subscription"]["addons"][0]
    # Un renouvellement prolonge la période en cours.
    second = (await buy(client, ctx, cycle="annual")).json()["subscription"]["addons"][0]
    assert datetime.fromisoformat(second["current_period_end"]) - datetime.fromisoformat(
        first["current_period_end"]
    ) == timedelta(days=365)
    assert second["cycle"] == "annual"

    r = await client.post(addon_url(ctx, "cancel"), headers=ctx["headers"])
    assert r.status_code == 200, r.text
    [addon] = r.json()["addons"]
    assert (addon["status"], addon["cancel_at_period_end"]) == ("canceled", True)
    # Arrêtée, elle reste ouverte jusqu'à la fin de la période payée.
    assert ADDON in await features(client, ctx)
    assert (await client.post(addon_url(ctx, "cancel"), headers=ctx["headers"])).status_code == 409

    # La formule expire : l'option est suspendue avec elle, et reprend à son renouvellement.
    await set_subscription(ctx["org_id"], current_period_end=datetime.now(UTC) - timedelta(days=1))
    current = await billing_of(client, ctx)
    assert current["status"] == "expired" and current["addons"][0]["status"] == "suspended"
    assert ADDON not in await features(client, ctx)
    assert (await buy(client, ctx)).status_code == 402
    await pay_plan(client, ctx, "team")
    assert (await billing_of(client, ctx))["addons"][0]["status"] == "canceled"
    assert ADDON in await features(client, ctx)


async def test_offline_addon_payment_waits_for_confirmation(client: AsyncClient) -> None:
    admin = await platform_admin(client)
    ctx = await register(client, "virement@x.org")
    await pay_plan(client, ctx, "team")
    r = await buy(client, ctx, method="bank_transfer")
    assert r.status_code == 200, r.text
    payment = r.json()["payment"]
    assert (payment["status"], payment["addon"]) == ("pending", ADDON)
    assert r.json()["subscription"]["addons"] == []
    assert ADDON not in await features(client, ctx)

    r = await client.post(
        f"/api/v1/admin/payments/{payment['id']}/confirm", headers=admin["headers"], json={}
    )
    assert r.status_code == 200, r.text
    assert r.json()["addon"] == ADDON and r.json()["status"] == "paid"
    current = await billing_of(client, ctx)
    assert current["plan"] == "team" and current["addons"][0]["status"] == "active"
    assert ADDON in await features(client, ctx)


async def test_addon_credits_are_counted_apart_from_the_plan(client: AsyncClient) -> None:
    ctx = await register(client, "credits@x.org")
    org_id = UUID(ctx["org_id"])
    await pay_plan(client, ctx, "team")
    async with SessionLocal() as session:
        await bind_org(session, org_id)
        reason = await billing.ai_block_reason(session, org_id, "drafting_section")
    assert reason and "n'est pas active" in reason
    await buy(client, ctx)

    async def log(purpose: str, count: int) -> None:
        for _ in range(count):
            await log_call(
                AiCall(
                    organization_id=org_id,
                    purpose=purpose,
                    prompt_version="v1",
                    model="test",
                    status="ok",
                )
            )

    await log("tor_generation", 4)
    await log("drafting_section", 2)
    async with SessionLocal() as session:
        await bind_org(session, org_id)
        # Les crédits de la formule ne comptent pas la rédaction, et inversement.
        assert await billing.credits_used_this_month(session, org_id) == 4
        assert await billing.ai_block_reason(session, org_id, "drafting_ideas") is None
    current = await billing_of(client, ctx)
    assert current["usage"]["credits_used_this_month"] == 4
    assert current["addons"][0]["credits_used_this_month"] == 2
    assert current["addons"][0]["monthly_credits"] == 3

    await log("drafting_check", 1)
    async with SessionLocal() as session:
        await bind_org(session, org_id)
        reason = await billing.ai_block_reason(session, org_id, "drafting_ideas")
        assert reason and "3 crédits du mois de l'option" in reason
        # La formule garde ses propres crédits.
        assert await billing.ai_block_reason(session, org_id, "tor_generation") is None


async def test_only_an_admin_buys_or_stops_an_addon(client: AsyncClient) -> None:
    ctx = await register(client, "droits@x.org")
    await pay_plan(client, ctx, "team")
    await client.post(
        f"/api/v1/orgs/{ctx['org_id']}/members",
        headers=ctx["headers"],
        json={
            "email": "lecteur@x.org",
            "role": "viewer",
            "full_name": "Lecteur",
            "initial_password": TEST_PASSWORD,
        },
    )
    login = await client.post(
        "/api/v1/auth/login", json={"email": "lecteur@x.org", "password": TEST_PASSWORD}
    )
    viewer = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert (
        await client.post(addon_url(ctx, "checkout"), headers=viewer, json={"cycle": "monthly"})
    ).status_code == 403
    assert (await client.post(addon_url(ctx, "cancel"), headers=viewer)).status_code == 403

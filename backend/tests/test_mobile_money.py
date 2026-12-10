"""Paiement mobile money en ligne par FlexPay ou pawaPay (comparaison C9)."""

import json
from typing import Any

import httpx
import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.services import mobile_money
from tests.conftest import register


def test_normalize_phone() -> None:
    assert mobile_money.normalize_phone("+243 81 234 5678") == "243812345678"
    assert mobile_money.normalize_phone("0991234567") == "243991234567"
    assert mobile_money.normalize_phone("00243 97 000 0000") == "243970000000"
    assert mobile_money.normalize_phone("812345678") == "243812345678"
    assert mobile_money.normalize_phone("+254712345678") is None
    assert mobile_money.normalize_phone("12") is None


@pytest.fixture
def pawapay(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setattr(get_settings(), "mobile_money_provider", "pawapay")
    monkeypatch.setattr(get_settings(), "pawapay_api_token", "jeton-sandbox")
    state: dict[str, Any] = {"deposits": {}, "status": "ACCEPTED", "reject": False}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer jeton-sandbox"
        assert request.url.host == "api.sandbox.pawapay.io"
        if request.method == "POST" and request.url.path == "/v2/deposits":
            body = json.loads(request.content)
            assert body["payer"]["accountDetails"] == {
                "phoneNumber": "243812345678",
                "provider": "VODACOM_MPESA_COD",
            }
            assert body["currency"] == "USD" and float(body["amount"]) > 0
            if state["reject"]:
                return httpx.Response(200, json={"status": "REJECTED"})
            state["deposits"][body["depositId"]] = body
            return httpx.Response(200, json={"depositId": body["depositId"], "status": "ACCEPTED"})
        if request.method == "GET" and request.url.path.startswith("/v2/deposits/"):
            deposit_id = request.url.path.rsplit("/", 1)[1]
            if deposit_id not in state["deposits"]:
                return httpx.Response(200, json={"status": "NOT_FOUND"})
            return httpx.Response(
                200,
                json={
                    "status": "FOUND",
                    "data": {"depositId": deposit_id, "status": state["status"]},
                },
            )
        return httpx.Response(404)

    monkeypatch.setattr(mobile_money, "transport", httpx.MockTransport(handler))
    return state


async def test_pawapay_checkout(client: AsyncClient, pawapay: dict[str, Any]) -> None:
    ctx = await register(client, "momo@ong.cd")
    h = ctx["headers"]
    url = f"/api/v1/orgs/{ctx['org_id']}/billing"
    catalog = (await client.get("/api/v1/billing/plans")).json()
    assert catalog["mobile_money_online"] is True
    body = {
        "plan": "team",
        "cycle": "monthly",
        "method": "mobile_money",
        "operator": "mpesa",
        "phone": "+243 81 234 5678",
    }
    r = await client.post(f"{url}/checkout", headers=h, json={**body, "phone": "12"})
    assert r.status_code == 422
    pawapay["reject"] = True
    r = await client.post(f"{url}/checkout", headers=h, json=body)
    assert r.status_code == 502
    pawapay["reject"] = False

    r = await client.post(f"{url}/checkout", headers=h, json=body)
    assert r.status_code == 200, r.text
    payment = r.json()["payment"]
    assert (payment["provider"], payment["status"]) == ("pawapay", "pending")
    deposit_id = payment["reference"]
    assert deposit_id in pawapay["deposits"]

    # Toujours en attente de la confirmation sur le téléphone.
    r = await client.post(f"{url}/payments/{payment['id']}/refresh", headers=h)
    assert r.json()["payment"]["status"] == "pending"

    # Notification falsifiée : l'état est redemandé à pawaPay, rien ne change.
    r = await client.post(
        "/api/v1/billing/pawapay/callback", json={"depositId": deposit_id, "status": "COMPLETED"}
    )
    assert r.status_code == 200
    r = await client.post(f"{url}/payments/{payment['id']}/refresh", headers=h)
    assert r.json()["payment"]["status"] == "pending"

    # Confirmé chez pawaPay : la notification encaisse le paiement.
    pawapay["status"] = "COMPLETED"
    r = await client.post("/api/v1/billing/pawapay/callback", json={"depositId": deposit_id})
    assert r.json() == {"status": "ok"}
    r = await client.post(f"{url}/payments/{payment['id']}/refresh", headers=h)
    out = r.json()
    assert out["payment"]["status"] == "paid" and out["payment"]["receipt_number"]
    assert (out["subscription"]["plan"], out["subscription"]["status"]) == ("team", "active")
    assert (await client.post("/api/v1/billing/pawapay/callback", json={})).json() == {
        "status": "ignored"
    }


def test_provider_needs_its_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "mobile_money_provider", "flexpay")
    monkeypatch.setattr(settings, "pawapay_api_token", "jeton")
    monkeypatch.setattr(settings, "flexpay_token", "")
    assert mobile_money.provider() is None
    monkeypatch.setattr(settings, "flexpay_token", "jeton-flexpay")
    monkeypatch.setattr(settings, "flexpay_merchant", "LEDINX")
    assert mobile_money.provider() == "flexpay"


@pytest.fixture
def flexpay(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    settings = get_settings()
    monkeypatch.setattr(settings, "mobile_money_provider", "flexpay")
    monkeypatch.setattr(settings, "flexpay_token", "jeton-flexpay")
    monkeypatch.setattr(settings, "flexpay_merchant", "LEDINX")
    state: dict[str, Any] = {"orders": {}, "status": "2", "reject": False}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer jeton-flexpay"
        if request.method == "POST" and request.url.path.endswith("/paymentService"):
            body = json.loads(request.content)
            assert body["merchant"] == "LEDINX" and body["type"] == "1"
            assert body["phone"] == "243812345678" and body["currency"] == "USD"
            assert body["callbackUrl"].endswith("/api/v1/billing/flexpay/callback")
            if state["reject"]:
                return httpx.Response(200, json={"code": "1", "message": "Refusé"})
            order = f"ORD{len(state['orders']) + 1:05d}"
            state["orders"][order] = body
            return httpx.Response(200, json={"code": "0", "orderNumber": order})
        if request.method == "GET" and "/check/" in request.url.path:
            order = request.url.path.rsplit("/", 1)[1]
            if order not in state["orders"]:
                return httpx.Response(200, json={"code": "1", "message": "Introuvable"})
            return httpx.Response(
                200,
                json={
                    "code": "0",
                    "transaction": {"status": state["status"], "currency": "USD"},
                },
            )
        return httpx.Response(404)

    monkeypatch.setattr(mobile_money, "transport", httpx.MockTransport(handler))
    return state


async def test_flexpay_checkout(client: AsyncClient, flexpay: dict[str, Any]) -> None:
    ctx = await register(client, "flexpay@ong.cd")
    h = ctx["headers"]
    url = f"/api/v1/orgs/{ctx['org_id']}/billing"
    body = {
        "plan": "team",
        "cycle": "monthly",
        "method": "mobile_money",
        "operator": "airtel",
        "phone": "0812345678",
    }
    flexpay["reject"] = True
    assert (await client.post(f"{url}/checkout", headers=h, json=body)).status_code == 502
    flexpay["reject"] = False
    r = await client.post(f"{url}/checkout", headers=h, json=body)
    assert r.status_code == 200, r.text
    payment = r.json()["payment"]
    assert (payment["provider"], payment["status"]) == ("flexpay", "pending")
    order = payment["reference"]

    # Notification falsifiée : FlexPay dit encore « en cours », rien ne change.
    r = await client.post(
        "/api/v1/billing/flexpay/callback", json={"orderNumber": order, "code": "0"}
    )
    assert r.json() == {"status": "ok"}
    r = await client.post(f"{url}/payments/{payment['id']}/refresh", headers=h)
    assert r.json()["payment"]["status"] == "pending"

    flexpay["status"] = "0"
    r = await client.post("/api/v1/billing/flexpay/callback", json={"orderNumber": order})
    assert r.json() == {"status": "ok"}
    r = await client.post(f"{url}/payments/{payment['id']}/refresh", headers=h)
    out = r.json()
    assert out["payment"]["status"] == "paid"
    assert out["subscription"]["plan"] == "team"
    assert (await client.post("/api/v1/billing/flexpay/callback", json={})).json() == {
        "status": "ignored"
    }


async def test_flexpay_failure(client: AsyncClient, flexpay: dict[str, Any]) -> None:
    ctx = await register(client, "flexpay2@ong.cd")
    url = f"/api/v1/orgs/{ctx['org_id']}/billing"
    body = {
        "plan": "team",
        "cycle": "monthly",
        "method": "mobile_money",
        "operator": "orange",
        "phone": "+243812345678",
    }
    payment = (await client.post(f"{url}/checkout", headers=ctx["headers"], json=body)).json()[
        "payment"
    ]
    flexpay["status"] = "1"
    r = await client.post(f"{url}/payments/{payment['id']}/refresh", headers=ctx["headers"])
    assert r.json()["payment"]["status"] == "failed"

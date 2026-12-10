"""Paiement mobile money en ligne par pawaPay (comparaison C9)."""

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

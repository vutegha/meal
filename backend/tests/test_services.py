from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.core.config import get_settings
from app.services import mailer
from tests.conftest import owner_engine, register
from tests.test_admin import platform_admin

URL = "/api/v1/public/service-requests"


def body(**extra: Any) -> dict[str, Any]:
    return {
        "service": "impact_study",
        "full_name": "Awa Kahindo",
        "organization": "ONG Espoir",
        "email": "Awa@Espoir.org",
        "phone": "+243 990 000 000",
        "country": "RDC",
        "message": "Nous cherchons une étude d'impact pour un projet WASH à Goma.",
        "consent": True,
        **extra,
    }


async def test_public_request_is_saved_and_mailed(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[tuple[str, str, str]] = []

    async def fake_send(to: str, subject: str, content: str, **_: object) -> bool:
        sent.append((to, subject, content))
        return True

    monkeypatch.setattr(mailer, "send", fake_send)
    r = await client.post(URL, json=body())
    assert r.status_code == 201, r.text
    assert r.json()["id"]
    assert sent[0][0] == get_settings().services_contact_email == "info@ledinitiatives.com"
    assert "Étude d'impact" in sent[0][1]
    assert "awa@espoir.org" in sent[0][2]

    admin = await platform_admin(client)
    r = await client.get("/api/v1/admin/service-requests", headers=admin["headers"])
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["counts"] == {"new": 1, "in_progress": 0, "closed": 0}
    row = data["items"][0]
    assert row["service"] == "impact_study" and row["email"] == "awa@espoir.org"

    r = await client.patch(
        f"/api/v1/admin/service-requests/{row['id']}",
        headers=admin["headers"],
        json={"status": "in_progress", "note": "Devis envoyé le 2 décembre"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "in_progress"
    r = await client.get("/api/v1/admin/service-requests?status=new", headers=admin["headers"])
    assert r.json()["items"] == []

    r = await client.delete(f"/api/v1/admin/service-requests/{row['id']}", headers=admin["headers"])
    assert r.status_code == 204
    r = await client.get("/api/v1/admin/service-requests", headers=admin["headers"])
    assert r.json()["items"] == []


async def test_request_needs_consent_and_valid_fields(client: AsyncClient) -> None:
    assert (await client.post(URL, json=body(consent=False))).status_code == 422
    assert (await client.post(URL, json=body(service="astrologie"))).status_code == 422
    assert (await client.post(URL, json=body(email="pas-un-mail"))).status_code == 422
    assert (await client.post(URL, json=body(message="court"))).status_code == 422


async def test_honeypot_and_rate_limit(client: AsyncClient) -> None:
    r = await client.post(URL, json=body(website="http://spam.example"))
    assert r.status_code == 201 and r.json()["id"] is None
    for _ in range(get_settings().services_requests_per_hour):
        assert (await client.post(URL, json=body())).status_code == 201
    assert (await client.post(URL, json=body())).status_code == 429
    async with owner_engine.begin() as conn:
        count = await conn.scalar(text("SELECT count(*) FROM service_requests"))
    assert count == get_settings().services_requests_per_hour


async def test_requests_are_reserved_to_the_platform_team(client: AsyncClient) -> None:
    ctx = await register(client, "user@x.org")
    r = await client.get("/api/v1/admin/service-requests", headers=ctx["headers"])
    assert r.status_code == 404
    assert (await client.get("/api/v1/admin/service-requests")).status_code == 401


async def test_old_requests_are_purged(client: AsyncClient) -> None:
    from app.core.db import SessionLocal, bind_system
    from app.services.retention import purge

    assert (await client.post(URL, json=body())).status_code == 201
    assert (await client.post(URL, json=body(full_name="Récent"))).status_code == 201
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("UPDATE service_requests SET created_at = :d WHERE full_name = 'Awa Kahindo'"),
            {"d": datetime.now(UTC) - timedelta(days=4 * 365)},
        )
    async with SessionLocal() as session:
        await bind_system(session)
        counts = await purge(session)
        await session.commit()
    assert counts["service_requests"] == 1
    async with owner_engine.begin() as conn:
        names = (await conn.execute(text("SELECT full_name FROM service_requests"))).scalars()
        assert list(names) == ["Récent"]

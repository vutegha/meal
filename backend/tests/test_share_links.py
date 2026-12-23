"""Lien de consultation d'un projet pour un bailleur ou un partenaire (comparaison C1)."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select, update

from app.core.db import system_session
from app.models import AuditLog, ProjectShareLink
from app.services import ratelimit
from tests.fake_llm import FakeLLM
from tests.test_organizations import add_member, login
from tests.test_reports import prepare
from tests.test_tor import fake_llm  # noqa: F401

__all__ = ["fake_llm"]

QUARTER = {"kind": "quarterly", "period_start": "2026-01-01", "period_end": "2026-03-31"}


async def test_share_link_read_only_view(client: AsyncClient, fake_llm: FakeLLM) -> None:
    ratelimit.clear_memory()
    ctx, base, _, _ = await prepare(client)
    h = ctx["headers"]
    # Rapport approuvé (seul administrateur : il approuve lui-même) et brouillon.
    approved = (await client.post(f"{base}/periodic-reports", headers=h, json=QUARTER)).json()
    url = f"{base}/periodic-reports/{approved['id']}"
    assert (await client.post(f"{url}/submit", headers=h)).status_code == 200
    assert (await client.post(f"{url}/approve", headers=h, json={})).status_code == 200
    draft = (
        await client.post(
            f"{base}/periodic-reports",
            headers=h,
            json={**QUARTER, "period_start": "2026-04-01", "period_end": "2026-06-30"},
        )
    ).json()

    # Le chargé MEAL ne crée pas de lien : chef de projet ou administrateur seulement.
    await add_member(client, ctx, "meal@example.org", "meal_officer")
    meal = await login(client, "meal@example.org")
    body = {"label": "Bailleur X", "days": 30}
    assert (await client.post(f"{base}/share-links", headers=meal, json=body)).status_code == 403

    r = await client.post(f"{base}/share-links", headers=h, json=body)
    assert r.status_code == 201, r.text
    created = r.json()
    token = created["token"]
    assert created["show_reports"] is True and created["show_budget"] is False
    links = (await client.get(f"{base}/share-links", headers=h)).json()
    assert len(links) == 1 and "token" not in links[0]
    async with system_session() as session:
        stored = await session.scalar(select(ProjectShareLink))
        assert stored is not None and token not in stored.token_hash

    # Consultation sans compte : ITT, rapports approuvés seulement, pas de budget.
    r = await client.get(f"/api/v1/public/share/{token}?step=year")
    assert r.status_code == 200, r.text
    view = r.json()
    assert view["project"]["title"] and view["itt"]["step"] == "year"
    assert view["itt"]["rows"][0]["code"] == "I1"
    assert [x["id"] for x in view["reports"]] == [approved["id"]]
    assert view["budget"] is None
    r = await client.get(f"/api/v1/public/share/{token}/itt.pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    r = await client.get(f"/api/v1/public/share/{token}/itt.xlsx")
    assert r.status_code == 200 and r.content[:2] == b"PK"
    r = await client.get(f"/api/v1/public/share/{token}/reports/{approved['id']}.pdf")
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    r = await client.get(f"/api/v1/public/share/{token}/reports/{draft['id']}.pdf")
    assert r.status_code == 404

    links = (await client.get(f"{base}/share-links", headers=h)).json()
    assert links[0]["view_count"] == 4 and links[0]["last_viewed_at"]
    async with system_session() as session:
        actions = set(
            await session.scalars(
                select(AuditLog.action).where(AuditLog.action.like("share_link.%"))
            )
        )
    assert {"share_link.created", "share_link.view", "share_link.report_downloaded"} <= actions

    # Budget montré seulement si coché.
    r = await client.post(
        f"{base}/share-links",
        headers=h,
        json={"label": "Partenaire", "show_budget": True, "show_reports": False},
    )
    other = r.json()["token"]
    view = (await client.get(f"/api/v1/public/share/{other}")).json()
    assert view["budget"] is not None and view["reports"] is None
    r = await client.get(f"/api/v1/public/share/{other}/reports/{approved['id']}.pdf")
    assert r.status_code == 404

    # Révoqué ou expiré : le lien ne s'ouvre plus.
    r = await client.delete(f"{base}/share-links/{created['id']}", headers=h)
    assert r.status_code == 204
    assert (await client.get(f"/api/v1/public/share/{token}")).status_code == 404
    async with system_session() as session:
        await session.execute(
            update(ProjectShareLink).values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
        await session.commit()
    assert (await client.get(f"/api/v1/public/share/{other}")).status_code == 404


async def test_unknown_tokens_are_rate_limited(client: AsyncClient) -> None:
    ratelimit.clear_memory()
    for _ in range(30):
        assert (await client.get("/api/v1/public/share/nimporte-quoi")).status_code == 404
    assert (await client.get("/api/v1/public/share/nimporte-quoi")).status_code == 429
    ratelimit.clear_memory()

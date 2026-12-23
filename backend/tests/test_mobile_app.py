"""Application mobile des agents : appels depuis les pages gardées dans le téléphone."""

import asyncio
from uuid import uuid4

import pytest
from httpx import AsyncClient

from tests.conftest import TEST_PASSWORD, register
from tests.test_projects import build_logframe, create_project


@pytest.mark.parametrize("origin", ["https://localhost", "capacitor://localhost"])
async def test_mobile_origins_are_allowed(client: AsyncClient, origin: str) -> None:
    r = await client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == origin


async def test_login_headers_are_readable_by_the_app(client: AsyncClient) -> None:
    """Sans eux, l'application ne saurait pas qu'un code de double authentification est attendu."""
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": "inconnu@ong.org", "password": TEST_PASSWORD},
        headers={"Origin": "https://localhost"},
    )
    exposed = r.headers["access-control-expose-headers"]
    for name in ("X-OTP-Required", "X-MFA-Methods", "X-OTP-Email", "X-Email-Unverified"):
        assert name in exposed


async def test_other_origins_stay_refused(client: AsyncClient) -> None:
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": "inconnu@ong.org", "password": TEST_PASSWORD},
        headers={"Origin": "https://exemple-malveillant.org"},
    )
    assert "access-control-allow-origin" not in r.headers


async def test_resent_entries_are_recorded_once(client: AsyncClient) -> None:
    """Commentaire, valeur et tâche terminée renvoyés après une coupure : pas de doublon."""
    ctx = await register(client, "agent-mobile@example.org")
    h = ctx["headers"]
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    nodes = await build_logframe(client, ctx, base)
    task = (await client.post(f"{base}/tasks", headers=h, json={"title": "Visiter l'école"})).json()

    comment = {"task_id": task["id"], "body": "École fermée", "client_uuid": str(uuid4())}
    first, again = await asyncio.gather(
        client.post(f"{base}/comments", headers=h, json=comment),
        client.post(f"{base}/comments", headers=h, json=comment),
    )
    assert {first.status_code, again.status_code} == {200, 201}
    assert first.json()["id"] == again.json()["id"]
    listed = await client.get(f"{base}/comments", headers=h, params={"task_id": task["id"]})
    assert len(listed.json()) == 1

    form = {"result": "École visitée", "client_uuid": str(uuid4())}
    for _ in range(2):
        r = await client.post(
            f"{base}/tasks/{task['id']}/complete",
            headers=h,
            data=form,
            files={"files": ("notes.txt", b"RAS", "text/plain")},
        )
        assert r.status_code == 200, r.text
    assert len(r.json()["files"]) == 1

    r = await client.post(
        f"{base}/indicators",
        headers=h,
        json={"node_id": nodes["output"]["id"], "name": "Élèves touchés"},
    )
    assert r.status_code == 201, r.text
    values = f"{base}/indicators/{r.json()['id']}"
    entry = {
        "period_start": "2027-01-01",
        "period_end": "2027-01-31",
        "value": "12",
        "client_uuid": str(uuid4()),
    }
    codes = [
        (await client.post(f"{values}/entries", headers=h, json=entry)).status_code
        for _ in range(2)
    ]
    assert codes == [201, 200]
    assert len((await client.get(f"{values}/values", headers=h)).json()) == 1

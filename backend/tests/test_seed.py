from httpx import AsyncClient

from app.core.db import system_session
from app.scripts.seed import DEMO_EMAIL, seed


async def test_seed_creates_usable_demo_project(client: AsyncClient) -> None:
    async with system_session() as session:
        password = await seed(session)
    assert password
    async with system_session() as session:
        assert await seed(session) is None  # idempotent

    tokens = (
        await client.post("/api/v1/auth/login", json={"email": DEMO_EMAIL, "password": password})
    ).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    org_id = (await client.get("/api/v1/orgs", headers=headers)).json()[0]["id"]
    projects = (await client.get(f"/api/v1/orgs/{org_id}/projects", headers=headers)).json()
    base = f"/api/v1/orgs/{org_id}/projects/{projects[0]['id']}"

    tree = (await client.get(f"{base}/logframe", headers=headers)).json()
    assert tree[0]["code"] == "OG"
    assert [o["code"] for o in tree[0]["children"]] == ["OS1", "OS2"]
    summary = (await client.get(f"{base}/budget/summary", headers=headers)).json()
    assert summary["planned"] == "68100.00"
    indicators = (await client.get(f"{base}/indicators", headers=headers)).json()
    assert {i["code"]: i["achieved"] for i in indicators}["I2"] == "390.0000"


async def test_seed_fills_dashboard_and_adds_closed_and_draft_projects(
    client: AsyncClient,
) -> None:
    from app.scripts.seed_activity import seed_activity

    async with system_session() as session:
        password = await seed(session)
    async with system_session() as session:
        assert await seed_activity(session) is True  # deuxième passage : rien en double
    tokens = (
        await client.post("/api/v1/auth/login", json={"email": DEMO_EMAIL, "password": password})
    ).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    org_id = (await client.get("/api/v1/orgs", headers=headers)).json()[0]["id"]
    projects = (await client.get(f"/api/v1/orgs/{org_id}/projects", headers=headers)).json()
    assert [(p["code"], p["status"]) for p in projects] == [
        ("RES-NK-01", "active"),
        ("SAN-RU-24", "closed"),
        ("SEC-MA-27", "draft"),
    ]
    base = f"/api/v1/orgs/{org_id}/projects/{projects[0]['id']}"
    runs = (await client.get(f"{base}/executions/summary", headers=headers)).json()
    assert len(runs) == 4 and all(run["completed"] >= 1 for run in runs)
    assert sum(run["count"] for run in runs) == 9
    assert sum(run["approved_reports"] for run in runs) == 7
    tors = (await client.get(f"{base}/tors", headers=headers)).json()
    assert len(tors) == 4 and {t["status"] for t in tors} == {"approved"}

from datetime import date, timedelta

from httpx import AsyncClient

from tests.conftest import register
from tests.test_organizations import add_member, login
from tests.test_projects import build_logframe, create_project


async def test_commitments_are_seen_by_the_person_and_managers_only(client: AsyncClient) -> None:
    ctx = await register(client, "pm@example.org")
    h = ctx["headers"]
    org = ctx["org_id"]
    base = f"/api/v1/orgs/{org}/projects/{await create_project(client, ctx)}"
    nodes = await build_logframe(client, ctx, base)
    today = date.today()
    await add_member(client, ctx, "agent@example.org", "field_agent")
    await add_member(client, ctx, "meal@example.org", "meal_officer")
    agent = await login(client, "agent@example.org")
    meal = await login(client, "meal@example.org")
    me = (await client.get("/api/v1/auth/me", headers=agent)).json()["id"]
    url = f"/api/v1/orgs/{org}/commitments"

    # Trois activités confiées à l'agent : une tenue, une terminée en retard, une en retard.
    ids = []
    for code, end in (("A1.1.2", -20), ("A1.1.3", -15), ("A1.1.4", -5)):
        r = await client.post(
            f"{base}/logframe/nodes",
            headers=h,
            json={
                "level": "activity",
                "parent_id": nodes["output"]["id"],
                "code": code,
                "title": code,
                "responsible_id": me,
                "planned_start": str(today + timedelta(days=end - 10)),
                "planned_end": str(today + timedelta(days=end)),
            },
        )
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])
    for node_id, finished in ((ids[0], -21), (ids[1], -10)):
        r = await client.patch(
            f"{base}/logframe/nodes/{node_id}",
            headers=h,
            json={"status": "done", "actual_end": str(today + timedelta(days=finished))},
        )
        assert r.status_code == 200, r.text

    # L'agent ne voit que sa fiche.
    mine = (await client.get(url, headers=agent)).json()
    assert mine["enabled"] is True and [m["user_id"] for m in mine["members"]] == [me]
    sheet = mine["members"][0]["activities"]
    assert sheet == {
        "on_time": 1,
        "late": 1,
        "overdue": 1,
        "ongoing": 0,
        "average_delay_days": 5.0,
    }
    assert "score" not in mine["members"][0] and "rank" not in mine["members"][0]
    # Le chargé MEAL non plus ne voit pas les autres.
    assert len((await client.get(url, headers=meal)).json()["members"]) == 1
    # L'administrateur voit tout le monde ; sa consultation est tracée.
    everyone = (await client.get(url, headers=h)).json()
    assert len(everyone["members"]) == 3
    audit = (await client.get(f"/api/v1/orgs/{org}/audit", headers=h)).json()
    assert any(e["action"] == "commitments.viewed" for e in audit)

    # Suivi désactivé par l'administrateur : plus rien.
    r = await client.patch(
        f"/api/v1/orgs/{org}/privacy", headers=h, json={"member_tracking": False}
    )
    assert r.status_code == 200 and r.json()["member_tracking"] is False
    off = (await client.get(url, headers=agent)).json()
    assert off == {**off, "enabled": False, "members": []}

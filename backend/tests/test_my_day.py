from datetime import date, timedelta

from httpx import AsyncClient

from tests.conftest import register
from tests.test_organizations import add_member, login
from tests.test_projects import build_logframe, create_project


async def test_my_day_proposes_actions_to_each_member(client: AsyncClient) -> None:
    ctx = await register(client, "pm@example.org")
    h = ctx["headers"]
    org = ctx["org_id"]
    base = f"/api/v1/orgs/{org}/projects/{await create_project(client, ctx)}"
    nodes = await build_logframe(client, ctx, base)
    today = date.today()
    await add_member(client, ctx, "agent@example.org", "field_agent")
    agent = await login(client, "agent@example.org")
    me = (await client.get("/api/v1/auth/me", headers=agent)).json()["id"]
    day = f"/api/v1/orgs/{org}/my-day"

    # Rien pour l'instant.
    assert (await client.get(day, headers=agent)).json()["items"] == []

    # A1.1.1 confiée à l'agent, commence demain ; A1.1.2 confiée, en retard ; A1.1.3 sans
    # responsable dans 10 jours.
    r = await client.patch(
        f"{base}/logframe/nodes/{nodes['activity']['id']}",
        headers=h,
        json={
            "responsible_id": me,
            "planned_start": str(today + timedelta(days=1)),
            "planned_end": str(today + timedelta(days=30)),
        },
    )
    assert r.status_code == 200, r.text
    for code, start, end, responsible in (
        ("A1.1.2", -30, -2, me),
        ("A1.1.3", 10, 40, None),
    ):
        r = await client.post(
            f"{base}/logframe/nodes",
            headers=h,
            json={
                "level": "activity",
                "parent_id": nodes["output"]["id"],
                "code": code,
                "title": f"Activité {code}",
                "responsible_id": responsible,
                "planned_start": str(today + timedelta(days=start)),
                "planned_end": str(today + timedelta(days=end)),
            },
        )
        assert r.status_code == 201, r.text

    mine = (await client.get(day, headers=agent)).json()
    assert [(i["kind"], i["urgency"]) for i in mine["items"]] == [
        ("activity_overdue", "overdue"),
        ("activity_start", "soon"),
    ]
    first = mine["items"][0]
    assert first["label"] == "A1.1.2 Activité A1.1.2" and first["tab"] == "schedule"
    assert first["project_code"] == "P1"

    # Le chef de projet : l'activité sans responsable à confier.
    lead = (await client.get(day, headers=h)).json()
    assert [i["kind"] for i in lead["items"]] == ["assign_responsible"]

    # Reporter une proposition la masque une semaine.
    r = await client.post(f"{day}/snooze", headers=agent, json={"key": first["key"]})
    assert r.status_code == 204
    mine = (await client.get(day, headers=agent)).json()
    assert [i["kind"] for i in mine["items"]] == ["activity_start"] and mine["snoozed"] == 1
    # Une fois commencée, l'activité ne demande plus à démarrer.
    r = await client.patch(
        f"{base}/activities/{nodes['activity']['id']}/progress",
        headers=agent,
        json={"status": "in_progress"},
    )
    assert r.status_code == 200
    assert (await client.get(day, headers=agent)).json()["items"] == []

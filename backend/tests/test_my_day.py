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


async def test_give_myself_a_task_linked_to_an_activity(client: AsyncClient) -> None:
    ctx = await register(client, "pm@example.org")
    h = ctx["headers"]
    org = ctx["org_id"]
    pid = await create_project(client, ctx)
    base = f"/api/v1/orgs/{org}/projects/{pid}"
    nodes = await build_logframe(client, ctx, base)
    other_pid = await create_project(client, ctx, code="P2")
    other = f"/api/v1/orgs/{org}/projects/{other_pid}"
    other_nodes = await build_logframe(client, ctx, other)
    await add_member(client, ctx, "agent@example.org", "field_agent")
    await add_member(client, ctx, "lecteur@example.org", "viewer")
    agent = await login(client, "agent@example.org")
    viewer = await login(client, "lecteur@example.org")
    me = (await client.get("/api/v1/auth/me", headers=agent)).json()["id"]
    pm = (await client.get("/api/v1/auth/me", headers=h)).json()["id"]
    day = f"/api/v1/orgs/{org}/my-day"

    # P2 a une équipe sans l'agent : seul P1 est proposé, avec ses activités.
    assert (await client.put(f"{other}/team", headers=h, json={"user_ids": [pm]})).status_code in (
        200,
        204,
    )
    await client.patch(
        f"{base}/logframe/nodes/{nodes['activity']['id']}", headers=h, json={"responsible_id": me}
    )
    choices = (await client.get(f"{day}/activities", headers=agent)).json()
    assert [p["id"] for p in choices] == [pid]
    assert [(a["code"], a["mine"]) for a in choices[0]["activities"]] == [("A1.1.1", True)]

    # L'agent se donne une tâche liée à l'activité.
    r = await client.post(
        f"{day}/tasks",
        headers=agent,
        json={
            "project_id": pid,
            "activity_id": nodes["activity"]["id"],
            "title": "Préparer les listes de présence",
            "due_on": "2027-01-15",
        },
    )
    assert r.status_code == 201, r.text
    task = r.json()
    assert task["assignee_id"] == me and task["created_by_id"] == me and task["assigned_at"]
    assert task["project_code"] == "P1" and task["activity_label"].startswith("A1.1.1")

    # Elle figure dans Ma journée et dans l'onglet « Tâches » du projet.
    mine = (await client.get(f"{day}/tasks", headers=agent)).json()
    assert [t["id"] for t in mine] == [task["id"]]
    listed = (await client.get(f"{base}/tasks", headers=h)).json()
    assert task["id"] in [t["id"] for t in listed]

    # Activité obligatoire, du bon projet ; projet de son équipe seulement ; pas le lecteur.
    r = await client.post(f"{day}/tasks", headers=agent, json={"project_id": pid, "title": "x"})
    assert r.status_code == 422
    r = await client.post(
        f"{day}/tasks",
        headers=agent,
        json={"project_id": pid, "activity_id": nodes["output"]["id"], "title": "x"},
    )
    assert r.status_code == 422
    r = await client.post(
        f"{day}/tasks",
        headers=agent,
        json={"project_id": pid, "activity_id": other_nodes["activity"]["id"], "title": "x"},
    )
    assert r.status_code == 422
    r = await client.post(
        f"{day}/tasks",
        headers=agent,
        json={"project_id": other_pid, "activity_id": other_nodes["activity"]["id"], "title": "x"},
    )
    assert r.status_code == 403
    assert (await client.get(f"{day}/activities", headers=viewer)).json() == []
    r = await client.post(
        f"{day}/tasks",
        headers=viewer,
        json={"project_id": pid, "activity_id": nodes["activity"]["id"], "title": "x"},
    )
    assert r.status_code == 403

    # Une fois terminée, elle quitte Ma journée.
    r = await client.post(
        f"{base}/tasks/{task['id']}/complete", headers=agent, data={"result": "60 listes prêtes"}
    )
    assert r.status_code == 200
    assert (await client.get(f"{day}/tasks", headers=agent)).json() == []

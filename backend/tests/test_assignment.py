from datetime import date, timedelta

from httpx import AsyncClient

from tests.conftest import register
from tests.test_notifications import run
from tests.test_organizations import add_member, login
from tests.test_projects import build_logframe, create_project


async def _me(client: AsyncClient, headers: dict[str, str]) -> str:
    return str((await client.get("/api/v1/auth/me", headers=headers)).json()["id"])


async def test_auto_plan_spreads_dates_and_work_then_notifies(client: AsyncClient) -> None:
    ctx = await register(client, "pm@example.org")
    h, org = ctx["headers"], ctx["org_id"]
    base = f"/api/v1/orgs/{org}/projects/{await create_project(client, ctx)}"
    nodes = await build_logframe(client, ctx, base)
    for code in ("A1.1.2", "A1.1.3"):
        r = await client.post(
            f"{base}/logframe/nodes",
            headers=h,
            json={
                "level": "activity",
                "parent_id": nodes["output"]["id"],
                "code": code,
                "title": f"Activité {code}",
            },
        )
        assert r.status_code == 201, r.text
    await add_member(client, ctx, "a1@example.org", "field_agent")
    await add_member(client, ctx, "a2@example.org", "meal_officer")
    await add_member(client, ctx, "lecteur@example.org", "viewer")
    await add_member(client, ctx, "fin@example.org", "finance")
    agent = await login(client, "a1@example.org")
    viewer = await _me(client, await login(client, "lecteur@example.org"))
    finance = await _me(client, await login(client, "fin@example.org"))

    # Un agent ne voit pas les propositions : réservées aux planificateurs.
    assert (await client.get(f"{base}/auto-plan", headers=agent)).status_code == 403

    preview = (await client.get(f"{base}/auto-plan", headers=h)).json()
    assert preview["can_plan_dates"] is True
    items = preview["items"]
    assert [i["code"] for i in items] == ["A1.1.1", "A1.1.2", "A1.1.3"]
    today = date.today()
    # Trois tranches successives de la période restante du projet.
    assert items[0]["planned_start"] == str(today)
    assert items[2]["planned_end"] == "2027-12-31"
    for before, after in zip(items, items[1:], strict=False):
        assert date.fromisoformat(before["planned_end"]) < date.fromisoformat(
            after["planned_start"]
        )
    # Une activité par personne, jamais au lecteur ni à la finance.
    owners = {i["responsible_id"] for i in items}
    assert len(owners) == 3 and viewer not in owners and finance not in owners
    assert all(i["dates_proposed"] and i["responsible_proposed"] for i in items)

    # Rien n'est enregistré tant que le chef de projet ne valide pas.
    assert (await client.get(f"{base}/auto-plan", headers=h)).json()["items"] == items

    r = await client.post(
        f"{base}/auto-plan",
        headers=h,
        json={
            "items": [
                {
                    "node_id": i["node_id"],
                    "planned_start": i["planned_start"],
                    "planned_end": i["planned_end"],
                    "responsible_id": i["responsible_id"],
                }
                for i in items
            ]
        },
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"updated": 3}
    assert (await client.get(f"{base}/auto-plan", headers=h)).json()["items"] == []

    # La personne désignée est prévenue.
    page = (await client.get(f"/api/v1/orgs/{org}/notifications", headers=agent)).json()
    assigned = [n for n in page["items"] if n["kind"] == "activity_assigned"]
    assert await _me(client, agent) in owners
    assert len(assigned) == 1 and "vous êtes responsable" in assigned[0]["text"]


async def test_auto_assign_designates_owner_two_weeks_ahead(client: AsyncClient) -> None:
    ctx = await register(client, "pm@example.org")
    h, org = ctx["headers"], ctx["org_id"]
    project = await create_project(client, ctx)
    base = f"/api/v1/orgs/{org}/projects/{project}"
    nodes = await build_logframe(client, ctx, base)
    await add_member(client, ctx, "a1@example.org", "field_agent")
    agent = await login(client, "a1@example.org")
    me = await _me(client, agent)
    today = date.today()
    soon = await client.post(
        f"{base}/logframe/nodes",
        headers=h,
        json={
            "level": "activity",
            "parent_id": nodes["output"]["id"],
            "code": "A1.1.2",
            "title": "Distribuer les kits",
            "planned_start": str(today + timedelta(days=5)),
            "planned_end": str(today + timedelta(days=20)),
        },
    )
    later = await client.post(
        f"{base}/logframe/nodes",
        headers=h,
        json={
            "level": "activity",
            "parent_id": nodes["output"]["id"],
            "code": "A1.1.3",
            "title": "Évaluer",
            "planned_start": str(today + timedelta(days=60)),
            "planned_end": str(today + timedelta(days=90)),
        },
    )
    # L'équipe : l'agent seul ; attribution automatique activée.
    r = await client.put(f"{base}/team", headers=h, json={"user_ids": [me], "auto_assign": True})
    assert r.status_code == 200 and r.json()["auto_assign"] is True

    await run(today)
    tree = (await client.get(f"{base}/logframe", headers=h)).json()
    flat: dict[str, dict] = {}

    def walk(items: list[dict]) -> None:
        for item in items:
            flat[item["id"]] = item
            walk(item.get("children", []))

    walk(tree if isinstance(tree, list) else tree.get("nodes", []))
    assert flat[soon.json()["id"]]["responsible_id"] == me
    assert flat[later.json()["id"]]["responsible_id"] is None
    page = (await client.get(f"/api/v1/orgs/{org}/notifications", headers=agent)).json()
    assert "activity_assigned" in {n["kind"] for n in page["items"]}
    # Un second passage ne prévient pas deux fois.
    await run(today)
    page = (await client.get(f"/api/v1/orgs/{org}/notifications", headers=agent)).json()
    assert [n["kind"] for n in page["items"]].count("activity_assigned") == 1

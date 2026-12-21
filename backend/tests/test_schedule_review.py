"""Trasséo évalue le chronogramme et propose des dates réalistes (logique Gantt)."""

from datetime import date, timedelta
from typing import Any

from httpx import AsyncClient

from tests.conftest import register
from tests.test_organizations import add_member, login
from tests.test_projects import add_node, build_logframe, create_project


async def dated(
    client: AsyncClient, ctx: dict[str, Any], base: str, node: dict[str, Any], s: str, e: str
) -> None:
    r = await client.patch(
        f"{base}/logframe/nodes/{node['id']}",
        headers=ctx["headers"],
        json={"planned_start": s, "planned_end": e},
    )
    assert r.status_code == 200, r.text


async def test_review_flags_extracted_dates_and_proposes_a_gantt(client: AsyncClient) -> None:
    ctx = await register(client, "pm@example.org")
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    nodes = await build_logframe(client, ctx, base)
    h = ctx["headers"]
    output = nodes["output"]["id"]
    a1 = nodes["activity"]
    a2 = await add_node(client, ctx, base, "activity", "Distribuer les kits", output, "A1.1.2")
    a3 = await add_node(client, ctx, base, "activity", "Suivre les AVEC", output, "A1.1.3")
    sub = await add_node(client, ctx, base, "sub_activity", "Recruter", a1["id"], "A1.1.1.1")
    other = await add_node(client, ctx, base, "output", "Marchés", nodes["outcome"]["id"], "R1.2")
    b1 = await add_node(client, ctx, base, "activity", "Étude de marché", other["id"], "A1.2.1")
    # Dates mal extraites : toute la durée du projet, hors période, sous-activité hors activité.
    await dated(client, ctx, base, a1, "2026-01-01", "2027-12-31")
    await dated(client, ctx, base, a2, "2025-06-01", "2025-07-01")
    await dated(client, ctx, base, a3, "2026-03-01", "2026-04-30")
    await dated(client, ctx, base, sub, "2027-11-01", "2027-11-30")
    await dated(client, ctx, base, b1, "2026-02-01", "2026-03-31")

    r = await client.get(f"{base}/schedule/review", headers=h)
    assert r.status_code == 200, r.text
    review = r.json()
    assert review["can_propose"] is True
    assert review["window_start"] == "2026-01-01" and review["window_end"] == "2027-12-01"
    items = {i["code"]: i for i in review["items"]}
    assert items["A1.1.1"]["issues"] == ["whole_project"]
    assert items["A1.1.2"]["issues"] == ["outside_project", "order"]
    assert items["A1.1.3"]["issues"] == ["order"]  # précédente déplacée après elle
    assert items["A1.2.1"]["issues"] == [] and items["A1.2.1"]["changed"] is False

    # Le résultat R1.1 s'enchaîne dans l'ordre du cadre logique, fin → début.
    p1, p2, p3 = (
        (
            date.fromisoformat(items[c]["proposed_start"]),
            date.fromisoformat(items[c]["proposed_end"]),
        )
        for c in ("A1.1.1", "A1.1.2", "A1.1.3")
    )
    assert p1[0] == date(2026, 1, 1)
    assert p2[0] == p1[1] + timedelta(days=1) and p3[0] == p2[1] + timedelta(days=1)
    assert (p2[1] - p2[0]).days == 30  # durée plausible gardée (31 jours)
    assert (p3[1] - p3[0]).days == 60
    assert p3[1] <= date(2027, 12, 1)
    # La sous-activité suit son activité.
    s = items["A1.1.1.1"]
    assert "outside_parent" in s["issues"]
    assert date.fromisoformat(s["proposed_start"]) >= p1[0]
    assert date.fromisoformat(s["proposed_end"]) <= p1[1]
    assert s["parent_code"] == "A1.1.1"

    # Le planificateur applique la proposition : le chronogramme ne pose plus de problème.
    chosen = [
        {
            "node_id": i["node_id"],
            "planned_start": i["proposed_start"],
            "planned_end": i["proposed_end"],
        }
        for i in review["items"]
        if i["changed"]
    ]
    r = await client.post(f"{base}/auto-plan", headers=h, json={"items": chosen})
    assert r.json()["updated"] == 4
    again = (await client.get(f"{base}/schedule/review", headers=h)).json()
    assert [i["code"] for i in again["items"] if i["issues"] or i["changed"]] == []


async def test_started_activity_is_never_moved_and_rights(client: AsyncClient) -> None:
    ctx = await register(client, "pm@example.org")
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    nodes = await build_logframe(client, ctx, base)
    h = ctx["headers"]
    a1 = nodes["activity"]
    a2 = await add_node(
        client, ctx, base, "activity", "Distribuer", nodes["output"]["id"], "A1.1.2"
    )
    await dated(client, ctx, base, a1, "2026-01-01", "2027-12-31")
    r = await client.patch(
        f"{base}/activities/{a1['id']}/progress", headers=h, json={"status": "in_progress"}
    )
    assert r.status_code == 200, r.text

    items = {
        i["code"]: i
        for i in (await client.get(f"{base}/schedule/review", headers=h)).json()["items"]
    }
    assert items["A1.1.1"]["fixed"] is True and items["A1.1.1"]["changed"] is False
    assert items["A1.1.2"]["issues"] == ["missing"]
    assert items["A1.1.2"]["proposed_start"] == "2026-01-01"

    await add_member(client, ctx, "viewer@example.org", "viewer")
    viewer = await login(client, "viewer@example.org")
    assert (await client.get(f"{base}/schedule/review", headers=viewer)).status_code == 403

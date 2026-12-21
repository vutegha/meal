"""Trasséo évalue le chronogramme et propose des dates réalistes (logique Gantt)."""

from datetime import date
from typing import Any

import pytest
from httpx import AsyncClient

from app.services import schedule_review
from tests.conftest import register
from tests.test_organizations import add_member, login
from tests.test_projects import add_node, build_logframe, create_project


@pytest.fixture(autouse=True)
def before_the_project(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ces tests datent le projet en 2026-2027 : on se place avant son début."""
    monkeypatch.setattr(schedule_review, "today", lambda: date(2025, 12, 1))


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
    # Une formation sur deux ans : dates par défaut et durée irréaliste.
    assert items["A1.1.1"]["issues"] == ["whole_project", "duration"]
    assert items["A1.1.1"]["expected"]["type"] == "training"
    # Dates de 2025 déjà passées : en retard aussi.
    assert items["A1.1.2"]["issues"] == ["overdue", "outside_project", "order"]
    assert "A1.1.3" not in {c for c, i in items.items() if i["issues"] or i["changed"]}
    assert items["A1.2.1"]["issues"] == [] and items["A1.2.1"]["changed"] is False

    # Le résultat R1.1 s'enchaîne dans l'ordre du cadre logique, fin → début, avec des durées
    # réalistes : une formation de 5 jours, une distribution de 2 semaines.
    p1, p2 = (
        (
            date.fromisoformat(items[c]["proposed_start"]),
            date.fromisoformat(items[c]["proposed_end"]),
        )
        for c in ("A1.1.1", "A1.1.2")
    )
    assert p1 == (date(2026, 1, 1), date(2026, 1, 5))
    assert p2 == (date(2026, 1, 6), date(2026, 1, 19))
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
    assert r.json()["updated"] == 3
    again = (await client.get(f"{base}/schedule/review", headers=h)).json()
    assert [i["code"] for i in again["items"] if i["issues"] or i["changed"]] == []


async def test_started_activity_is_never_moved_and_rights(client: AsyncClient) -> None:
    ctx = await register(client, "pm@example.org")
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    nodes = await build_logframe(client, ctx, base)
    h = ctx["headers"]
    a1 = nodes["activity"]
    await add_node(client, ctx, base, "activity", "Distribuer", nodes["output"]["id"], "A1.1.2")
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


async def test_duration_follows_the_budget_and_the_type(client: AsyncClient) -> None:
    ctx = await register(client, "pm@example.org")
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    nodes = await build_logframe(client, ctx, base)
    h = ctx["headers"]
    output = nodes["output"]["id"]
    training = nodes["activity"]  # « Former 30 AVEC »
    workshop = await add_node(
        client, ctx, base, "activity", "Atelier de lancement", output, "A1.1.2"
    )
    series = await add_node(
        client, ctx, base, "activity", "Organiser 4 ateliers communautaires", output, "A1.1.3"
    )
    await dated(client, ctx, base, training, "2026-02-02", "2026-04-30")
    await dated(client, ctx, base, workshop, "2026-05-04", "2026-05-06")
    await dated(client, ctx, base, series, "2026-06-01", "2026-08-31")
    # Le budget dit 4 jours de formation (per diem par personne et par jour × 4).
    r = await client.post(
        f"{base}/budget/lines",
        headers=h,
        json={
            "label": "Per diem participants",
            "activity_id": training["id"],
            "quantity": "30",
            "unit": "personne/jour",
            "unit_cost": "10",
            "frequency": "4",
        },
    )
    assert r.status_code == 201, r.text

    items = {
        i["code"]: i
        for i in (await client.get(f"{base}/schedule/review", headers=h)).json()["items"]
    }
    first = items["A1.1.1"]
    assert first["issues"] == ["duration"]
    assert first["expected"]["source"] == "budget" and first["expected"]["days"] == 4
    assert first["expected"]["line"] == "Per diem participants"
    # Seule la durée pose problème : le début est gardé.
    assert (first["proposed_start"], first["proposed_end"]) == ("2026-02-02", "2026-02-05")
    # Un atelier de 3 jours est plausible ; quatre ateliers s'étalent sur trois mois.
    assert items["A1.1.2"]["issues"] == [] and items["A1.1.2"]["expected"]["days"] == 3
    assert items["A1.1.3"]["issues"] == []
    assert items["A1.1.3"]["expected"]["sessions"] == 4


async def test_overdue_activities_are_rescheduled_and_history_kept(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Au 15 juin 2026, une activité non démarrée prévue en mars est reprogrammée à partir
    d'aujourd'hui ; une activité commencée ne bouge pas ; le changement reste dans l'historique."""
    monkeypatch.setattr(schedule_review, "today", lambda: date(2026, 6, 15))
    ctx = await register(client, "pm@example.org")
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    nodes = await build_logframe(client, ctx, base)
    h = ctx["headers"]
    output = nodes["output"]["id"]
    late = nodes["activity"]  # « Former 30 AVEC », prévue en mars, jamais démarrée
    started = await add_node(client, ctx, base, "activity", "Distribuer les kits", output, "A1.1.2")
    future = await add_node(client, ctx, base, "activity", "Atelier de bilan", output, "A1.1.3")
    await dated(client, ctx, base, late, "2026-03-02", "2026-03-06")
    await dated(client, ctx, base, started, "2026-04-01", "2026-04-14")
    await dated(client, ctx, base, future, "2026-09-07", "2026-09-09")
    r = await client.patch(
        f"{base}/activities/{started['id']}/progress", headers=h, json={"status": "in_progress"}
    )
    assert r.status_code == 200

    review = (await client.get(f"{base}/schedule/review", headers=h)).json()
    items = {i["code"]: i for i in review["items"]}
    overdue = items["A1.1.1"]
    assert overdue["issues"] == ["overdue"]
    assert overdue["proposed_start"] >= "2026-06-15"
    # Durée gardée : une formation de cinq jours.
    assert (
        date.fromisoformat(overdue["proposed_end"]) - date.fromisoformat(overdue["proposed_start"])
    ).days == 4
    assert items["A1.1.2"]["fixed"] is True and items["A1.1.2"]["changed"] is False
    assert items["A1.1.3"]["issues"] == [] and items["A1.1.3"]["changed"] is False

    r = await client.post(
        f"{base}/auto-plan",
        headers=h,
        json={
            "source": "review",
            "items": [
                {
                    "node_id": overdue["node_id"],
                    "planned_start": overdue["proposed_start"],
                    "planned_end": overdue["proposed_end"],
                    "reasons": overdue["issues"],
                }
            ],
        },
    )
    assert r.status_code == 200, r.text
    # Puis une correction à la main.
    await dated(client, ctx, base, late, "2026-07-06", "2026-07-10")
    history = (
        await client.get(f"{base}/logframe/nodes/{late['id']}/schedule-history", headers=h)
    ).json()
    assert [c["source"] for c in history] == ["manual", "review"]
    first = history[1]
    assert first["reasons"] == ["overdue"]
    assert first["previous"] == [{"start": "2026-03-02", "end": "2026-03-06"}]
    assert first["new"] == [{"start": overdue["proposed_start"], "end": overdue["proposed_end"]}]
    assert first["changed_by_name"] == "pm"
    assert history[0]["new"] == [{"start": "2026-07-06", "end": "2026-07-10"}]
    again = {
        i["code"]: i
        for i in (await client.get(f"{base}/schedule/review", headers=h)).json()["items"]
    }
    assert again["A1.1.1"]["issues"] == []

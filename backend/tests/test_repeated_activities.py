"""Activités répétées : la même activité peut revenir en mars, en octobre puis en janvier."""

from datetime import date
from typing import Any

import pytest
from httpx import AsyncClient

from app.schemas.ai import ApplyNode, MonthRange
from app.services import schedule_review
from app.services.activity_durations import repetition
from app.services.proposals import planned_periods
from tests.conftest import register
from tests.test_projects import add_node, build_logframe, create_project

THREE = [
    {"start": "2026-03-02", "end": "2026-03-04"},
    {"start": "2026-10-05", "end": "2026-10-07"},
    {"start": "2027-01-11", "end": "2027-01-13"},
]


@pytest.fixture(autouse=True)
def before_the_project(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ces tests datent le projet en 2026-2027 : on se place avant son début."""
    monkeypatch.setattr(schedule_review, "today", lambda: date(2025, 12, 1))


async def setup(client: AsyncClient) -> tuple[dict[str, Any], str, dict[str, Any]]:
    ctx = await register(client, "pm@example.org")
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    return ctx, base, await build_logframe(client, ctx, base)


async def test_an_activity_keeps_several_periods(client: AsyncClient) -> None:
    ctx, base, nodes = await setup(client)
    h = ctx["headers"]
    url = f"{base}/logframe/nodes/{nodes['activity']['id']}"

    r = await client.patch(url, headers=h, json={"periods": list(reversed(THREE))})
    assert r.status_code == 200, r.text
    node = r.json()
    # Triées ; la période d'ensemble va de la première à la dernière occurrence.
    assert node["periods"] == THREE
    assert (node["planned_start"], node["planned_end"]) == ("2026-03-02", "2027-01-13")
    tree = (await client.get(f"{base}/logframe", headers=h)).json()
    assert tree[0]["children"][0]["children"][0]["children"][0]["periods"] == THREE

    # Deux occurrences qui se chevauchent : refusé, en anglais aussi.
    overlap = [THREE[0], {"start": "2026-03-03", "end": "2026-03-10"}]
    r = await client.patch(url, headers={**h, "Accept-Language": "en"}, json={"periods": overlap})
    assert r.status_code == 422
    assert r.json()["detail"] == "The periods of a repeated activity must not overlap"

    # Une période unique (glisser la barre) : l'activité redevient ordinaire.
    r = await client.patch(
        url, headers=h, json={"planned_start": "2026-04-01", "planned_end": "2026-04-30"}
    )
    assert r.json()["periods"] == []
    r = await client.patch(url, headers=h, json={"periods": [THREE[1]]})
    assert r.json()["periods"] == []
    assert (r.json()["planned_start"], r.json()["planned_end"]) == ("2026-10-05", "2026-10-07")

    # Seules les activités se placent au chronogramme.
    r = await client.patch(
        f"{base}/logframe/nodes/{nodes['output']['id']}", headers=h, json={"periods": THREE}
    )
    assert r.status_code == 422


async def test_review_spreads_a_recurring_activity_and_checks_each_occurrence(
    client: AsyncClient,
) -> None:
    ctx, base, nodes = await setup(client)
    h = ctx["headers"]
    output = nodes["output"]["id"]
    meeting = await add_node(
        client, ctx, base, "activity", "Réunion de coordination trimestrielle", output, "A1.1.2"
    )
    rounds = await add_node(
        client, ctx, base, "activity", "Atelier de restitution", output, "A1.1.3"
    )
    # Extraction naïve : la réunion trimestrielle couvre tout le projet en un seul bloc.
    r = await client.patch(
        f"{base}/logframe/nodes/{meeting['id']}",
        headers=h,
        json={"planned_start": "2026-01-01", "planned_end": "2027-12-31"},
    )
    assert r.status_code == 200
    # Activité déjà répétée, mais une occurrence dure deux mois et une autre sort du projet.
    r = await client.patch(
        f"{base}/logframe/nodes/{rounds['id']}",
        headers=h,
        json={
            "periods": [
                {"start": "2026-03-02", "end": "2026-04-30"},
                {"start": "2026-10-05", "end": "2026-10-07"},
                {"start": "2028-01-10", "end": "2028-01-12"},
            ]
        },
    )
    assert r.status_code == 200, r.text

    review = (await client.get(f"{base}/schedule/review", headers=h)).json()
    items = {i["code"]: i for i in review["items"]}
    quarterly = items["A1.1.2"]
    assert quarterly["issues"] == ["repeated"]
    assert quarterly["repetition"]["every_months"] == 3
    count = quarterly["repetition"]["count"]
    assert count == 7  # 23 mois de travail / 3
    proposed = quarterly["proposed_periods"]
    assert len(proposed) == count and quarterly["current_periods"] == []
    starts = [date.fromisoformat(p["start"]) for p in proposed]
    # Un trimestre sur trois mois : janvier, avril, juillet, octobre…
    assert starts == [
        date(2026, 1, 1),
        date(2026, 4, 1),
        date(2026, 7, 1),
        date(2026, 10, 1),
        date(2027, 1, 1),
        date(2027, 4, 1),
        date(2027, 7, 1),
    ]
    # Une réunion de quelques jours par trimestre, jamais au-delà de la période de travail.
    assert all(
        (date.fromisoformat(p["end"]) - date.fromisoformat(p["start"])).days < 5 for p in proposed
    )
    assert date.fromisoformat(proposed[-1]["end"]) <= date(2027, 12, 1)
    # Elle ne décale pas les autres activités du résultat.
    assert "order" not in items["A1.1.1"]["issues"]

    spread = items["A1.1.3"]
    assert set(spread["issues"]) == {"outside_project", "duration"}
    assert len(spread["current_periods"]) == 3
    assert spread["proposed_periods"][0] == {"start": "2026-03-02", "end": "2026-03-04"}
    assert spread["proposed_periods"][1] == {"start": "2026-10-05", "end": "2026-10-07"}
    assert date.fromisoformat(spread["proposed_periods"][2]["end"]) <= date(2027, 12, 1)

    # Le planificateur applique : plus aucun problème pour ces deux activités.
    r = await client.post(
        f"{base}/auto-plan",
        headers=h,
        json={
            "items": [
                {"node_id": i["node_id"], "periods": i["proposed_periods"]}
                for i in (quarterly, spread)
            ]
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["updated"] == 2
    again = {
        i["code"]: i
        for i in (await client.get(f"{base}/schedule/review", headers=h)).json()["items"]
    }
    assert again["A1.1.2"]["issues"] == [] and again["A1.1.2"]["changed"] is False
    assert len(again["A1.1.2"]["current_periods"]) == count
    assert again["A1.1.3"]["issues"] == []


async def test_meal_plan_checks_each_occurrence(client: AsyncClient) -> None:
    ctx, base, nodes = await setup(client)
    h = ctx["headers"]
    activity = nodes["activity"]["id"]
    r = await client.patch(f"{base}/logframe/nodes/{activity}", headers=h, json={"periods": THREE})
    assert r.status_code == 200
    assert (await client.post(f"{base}/schedule/validate", headers=h)).status_code == 200
    plan = (await client.get(f"{base}/meal-plan", headers=h)).json()
    checks = [m for m in plan["calendar"] if m["kind"] == "activity_check"]
    assert [m["date"] for m in checks] == ["2026-03-11", "2026-10-14", "2027-01-20"]
    assert checks[2]["title"].endswith("(occurrence 3/3)")


def test_repetition_is_read_in_the_title_and_the_budget() -> None:
    assert repetition("Réunion trimestrielle de coordination", [], 24) == {
        "count": 8,
        "every_months": 3,
        "source": "title",
        "line": "",
    }
    assert repetition("Organiser 4 ateliers trimestriels", [], 24)["count"] == 4  # type: ignore[index]
    assert repetition("Mission de suivi (3 fois)", [], 24)["count"] == 3  # type: ignore[index]
    assert repetition("Former 30 AVEC", [], 24) is None
    assert repetition("Organiser 4 ateliers communautaires", [], 24) is None


def test_extracted_months_become_periods() -> None:
    node = ApplyNode(
        ref="A1",
        parent_ref="R1",
        level="activity",
        code="A1",
        title="Campagne de vaccination",
        assumptions="",
        start_month=3,
        end_month=13,
        month_ranges=[
            MonthRange(start_month=3, end_month=3),
            MonthRange(start_month=10, end_month=10),
            MonthRange(start_month=13, end_month=13),
        ],
        source_document=1,
        source_page=None,
        source_quote="",
    )
    periods = planned_periods(date(2026, 1, 1), node)
    assert periods == [
        (date(2026, 3, 1), date(2026, 3, 31)),
        (date(2026, 10, 1), date(2026, 10, 31)),
        (date(2027, 1, 1), date(2027, 1, 31)),
    ]
    assert planned_periods(date(2026, 1, 1), node.model_copy(update={"month_ranges": []})) == []

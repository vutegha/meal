"""Lot 4 de l'évaluation MEAL : indicateurs du portefeuille, personnes uniques, carte, export."""

from io import BytesIO
from typing import Any

from httpx import AsyncClient
from openpyxl import load_workbook

from tests.conftest import register
from tests.test_executions import execution_body
from tests.test_projects import build_logframe, create_project


async def _project(client: AsyncClient, ctx: dict[str, Any], code: str) -> tuple[str, dict]:
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx, code)}"
    return base, await build_logframe(client, ctx, base)


async def test_portfolio_indicators_unique_people_and_export(client: AsyncClient) -> None:
    ctx = await register(client, "direction@example.org")
    h, org = ctx["headers"], ctx["org_id"]
    common = {"name": "Femmes formées", "unit": "personnes", "common_code": " avec-f "}
    totals = {}
    for code, achieved in (("P1", 120), ("P2", 30)):
        base, nodes = await _project(client, ctx, code)
        r = await client.post(
            f"{base}/indicators",
            headers=h,
            json={**common, "node_id": nodes["output"]["id"], "code": "I1", "target": 200},
        )
        assert r.status_code == 201 and r.json()["common_code"] == "AVEC-F"
        entry = {"period_start": "2026-01-01", "period_end": "2026-03-31", "value": achieved}
        await client.post(f"{base}/indicators/{r.json()['id']}/values", headers=h, json=entry)
        totals[code] = (base, nodes)

    base, nodes = totals["P1"]
    activity = nodes["activity"]["id"]
    ids = []
    for day in ("2026-03-14", "2026-04-11"):
        body = execution_body(
            activity, start_date=day, end_date=day, latitude=-1.1834, longitude=29.4456
        )
        ids.append((await client.post(f"{base}/executions", headers=h, json=body)).json()["id"])
    # Trois personnes à la première séance, deux d'entre elles reviennent avec une nouvelle.
    first = [
        {"code": "kw-001", "category": "women"},
        {"code": "KW-002", "category": "women", "with_disability": True},
        {"code": "KW-003", "category": "men"},
    ]
    second = [
        {"code": "KW-001", "category": "women"},
        {"code": "KW-003", "category": "men"},
        {"code": "KW-004", "category": "girls"},
    ]
    url = f"{base}/executions/{ids[0]}/attendance"
    r = await client.put(url, headers=h, json={"items": first})
    assert r.status_code == 200, r.text
    assert (
        r.json()["participants"]["women"] == 2 and r.json()["participants"]["with_disability"] == 1
    )
    execution = (await client.get(f"{base}/executions/{ids[0]}", headers=h)).json()
    assert execution["participants"]["women"] == 2 and execution["participants"]["men"] == 1
    await client.put(f"{base}/executions/{ids[1]}/attendance", headers=h, json={"items": second})
    assert [i["code"] for i in (await client.get(url, headers=h)).json()["items"]] == [
        "KW-001",
        "KW-002",
        "KW-003",
    ]
    twice = {"items": [first[0], {**first[0], "code": "KW-001"}]}
    assert (await client.put(url, headers=h, json=twice)).status_code == 422
    named = {"items": [{"code": "Marie Kahindo", "category": "women"}]}
    assert (await client.put(url, headers=h, json=named)).status_code == 422

    board = (await client.get(f"/api/v1/orgs/{org}/dashboard", headers=h)).json()
    assert board["unique_people"] == 4 and board["listed_participations"] == 6
    assert board["people"]["total"] == 6
    by_code = {p["code"]: p for p in board["indicators"]}
    assert set(by_code) == {"P1", "P2"}
    assert sum(by_code["P1"][k] for k in ("on_track", "watch", "late", "no_data", "not_due")) == 1
    [shared] = board["common_indicators"]
    assert shared["common_code"] == "AVEC-F" and shared["projects"] == ["P1", "P2"]
    assert float(shared["achieved"]) == 150 and float(shared["target"]) == 400
    [point] = board["points"]
    assert point["kind"] == "execution" and point["count"] == 2
    assert point["latitude"] == -1.18 and point["longitude"] == 29.45

    # Vue restreinte à un type de bénéficiaires : petits effectifs masqués.
    girls = (await client.get(f"/api/v1/orgs/{org}/dashboard?beneficiary=girls", headers=h)).json()
    assert girls["unique_people"] == 0 and girls["unique_masked"] is True
    # Filtre de mois : une seule séance.
    march = (await client.get(f"/api/v1/orgs/{org}/dashboard?year=2026&month=3", headers=h)).json()
    assert march["unique_people"] == 3

    r = await client.get(f"/api/v1/orgs/{org}/dashboard.xlsx?year=2026", headers=h)
    assert r.status_code == 200
    wb = load_workbook(BytesIO(r.content))
    assert {"Synthèse", "Par mois", "Indicateurs", "Indicateurs communs"} <= set(wb.sheetnames)
    summary = {row[0]: row[1] for row in wb["Synthèse"].iter_rows(values_only=True) if row}
    assert summary["Personnes uniques (listes de présence)"] == 4
    en = await client.get(
        f"/api/v1/orgs/{org}/dashboard.xlsx", headers={**h, "Accept-Language": "en"}
    )
    assert "Common indicators" in load_workbook(BytesIO(en.content)).sheetnames


async def test_common_indicators_convert_units_pool_percent_and_compare(
    client: AsyncClient,
) -> None:
    """C8 : tonnes et kilogrammes additionnés, pourcentage recalculé, ventilation cumulée."""
    ctx = await register(client, "c8@example.org", "ONG C8")
    h, org = ctx["headers"], ctx["org_id"]
    period = {"period_start": "2026-01-01", "period_end": "2026-03-31"}
    for code, unit, target, value, split, num, den in (
        ("P1", "t", 2, 1.5, {"Sexe": {"Femmes": 1, "Hommes": 0.5}}, 30, 100),
        ("P2", "kg", 1000, 500, {"sexe": {"femmes": 200, "Hommes": 300}}, 90, 100),
    ):
        base, nodes = await _project(client, ctx, code)
        node = nodes["output"]["id"]
        seeds = {
            "node_id": node,
            "name": "Semences distribuées",
            "unit": unit,
            "target": target,
            "common_code": "SEM-01",
            "disaggregations": [next(iter(split))],
        }
        seeds_id = (await client.post(f"{base}/indicators", headers=h, json=seeds)).json()["id"]
        r = await client.post(
            f"{base}/indicators/{seeds_id}/entries",
            headers=h,
            json={**period, "value": value, "breakdown": split},
        )
        assert r.status_code == 201, r.text
        rate = {
            "node_id": node,
            "name": "Ménages satisfaits",
            "unit": "%",
            "aggregation": "percent",
            "target": 80,
            "common_code": "SATIS",
        }
        rate_id = (await client.post(f"{base}/indicators", headers=h, json=rate)).json()["id"]
        r = await client.post(
            f"{base}/indicators/{rate_id}/entries",
            headers=h,
            json={**period, "value": 0, "numerator": num, "denominator": den},
        )
        assert r.status_code == 201, r.text

    board = (await client.get(f"/api/v1/orgs/{org}/dashboard", headers=h)).json()
    common = {c["common_code"]: c for c in board["common_indicators"]}
    seeds_row = common["SEM-01"]
    # Unité du premier projet (t) : 1,5 t + 500 kg = 2 t sur une cible de 3 t.
    assert seeds_row["mode"] == "sum" and seeds_row["converted"] is True
    assert float(seeds_row["achieved"]) == 2 and float(seeds_row["target"]) == 3
    assert [m["project_code"] for m in seeds_row["members"]] == ["P1", "P2"]
    assert float(seeds_row["members"][1]["achieved"]) == 0.5
    split = {(b["dimension"], b["category"]): float(b["value"]) for b in seeds_row["breakdown"]}
    assert split == {("Sexe", "Femmes"): 1.2, ("Sexe", "Hommes"): 0.8}
    # (30 + 90) / (100 + 100) = 60 %, cible moyenne 80 %.
    satis = common["SATIS"]
    assert satis["mode"] == "pooled" and float(satis["achieved"]) == 60
    assert float(satis["target"]) == 80 and satis["achievement_rate"] == 0.75

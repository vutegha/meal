"""Lot 5 (R15) : moyenne, pourcentage calculé, sens attendu, fiche de référence, versions."""

from decimal import Decimal

from httpx import AsyncClient

from app.models import Aggregation
from app.services.projects import progress_status
from tests.conftest import register
from tests.test_itt import _indicator
from tests.test_projects import build_logframe, create_project


def test_decrease_status_for_cumulated_indicator() -> None:
    cases = _indicator(direction="decrease")
    assert progress_status(cases, Decimal(40), Decimal(50)) == "on_track"
    assert progress_status(cases, Decimal(60), Decimal(50)) == "watch"
    assert progress_status(cases, Decimal(90), Decimal(50)) == "late"
    # Taux à faire baisser (dernière valeur) : la formule par rapport à la référence suffit.
    rate = _indicator(aggregation=Aggregation.LATEST, baseline=Decimal(30), target=Decimal(10))
    assert progress_status(rate, Decimal(19), Decimal(20)) == "on_track"
    assert progress_status(rate, Decimal(28), Decimal(20)) == "late"


async def test_percent_mean_and_pirs(client: AsyncClient) -> None:
    ctx = await register(client, "meal@example.org")
    h = ctx["headers"]
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    nodes = await build_logframe(client, ctx, base)
    pirs = {
        "calculation": "Ménages avec score ≥ 42 / ménages enquêtés × 100",
        "target_justification": "Moyenne des projets précédents + 10 points",
        "limitations": "Déclaratif",
        "baseline_date": "2025-11-15",
        "baseline_source": "Enquête de référence",
    }
    r = await client.post(
        f"{base}/indicators",
        headers=h,
        json={
            "node_id": nodes["outcome"]["id"],
            "code": "I2",
            "name": "Ménages avec un score de consommation acceptable",
            "unit": "%",
            "aggregation": "percent",
            "baseline": 40,
            "target": 70,
            **pirs,
        },
    )
    assert r.status_code == 201, r.text
    percent = r.json()
    assert {k: percent[k] for k in pirs} == pirs and percent["direction"] == "increase"
    url = f"{base}/indicators/{percent['id']}"
    for start, end, num, den in (
        ("2026-01-01", "2026-03-31", 45, 100),
        ("2026-04-01", "2026-06-30", 90, 150),
    ):
        body = {
            "period_start": start,
            "period_end": end,
            "value": 0,
            "numerator": num,
            "denominator": den,
        }
        r = await client.post(f"{url}/entries", headers=h, json=body)
        assert r.status_code == 201, r.text
        assert r.json()[0]["numerator"] is not None
    one = {"period_start": "2026-01-01", "period_end": "2026-01-31", "value": 1, "numerator": 2}
    assert (await client.post(f"{url}/entries", headers=h, json=one)).status_code == 422
    out = next(
        i for i in (await client.get(f"{base}/indicators", headers=h)).json() if i["code"] == "I2"
    )
    # (45 + 90) / (100 + 150) = 54 %, pas la moyenne des taux (52,5 %).
    assert Decimal(out["achieved"]) == Decimal("54.00")
    assert round(out["achievement_rate"], 2) == round((54 - 40) / (70 - 40), 2)

    r = await client.post(
        f"{base}/indicators",
        headers=h,
        json={
            "node_id": nodes["output"]["id"],
            "code": "I3",
            "name": "Score moyen de connaissances",
            "aggregation": "mean",
            "target": 80,
        },
    )
    mean = r.json()
    for value in (60, 70, 74):
        body = {"period_start": "2026-02-01", "period_end": "2026-02-28", "value": value}
        await client.post(f"{base}/indicators/{mean['id']}/values", headers=h, json=body)
    out = next(
        i for i in (await client.get(f"{base}/indicators", headers=h)).json() if i["code"] == "I3"
    )
    assert Decimal(out["achieved"]) == Decimal("68.00")

    itt = (await client.get(f"{base}/itt?step=quarter", headers=h)).json()
    row = next(r for r in itt["rows"] if r["code"] == "I2")
    cells = [c["actual"] for c in row["cells"][:2]]
    assert [Decimal(c) for c in cells] == [Decimal("45.00"), Decimal("60.00")]

    r = await client.patch(url, headers=h, json={"direction": "decrease"})
    assert r.json()["direction"] == "decrease"
    assert (await client.patch(url, headers=h, json={"direction": "down"})).status_code == 422


async def test_form_versions_keep_the_series(client: AsyncClient) -> None:
    ctx = await register(client, "meal@example.org")
    h = ctx["headers"]
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}/forms"
    fields = [
        {"key": "taille", "label": "Taille du ménage", "type": "number", "required": True},
        {"key": "village", "label": "Village", "type": "text"},
    ]
    form = (await client.post(base, headers=h, json={"title": "Suivi", "fields": fields})).json()
    url = f"{base}/{form['id']}"
    await client.patch(url, headers=h, json={"status": "published"})
    r = await client.post(
        f"{url}/submissions", headers=h, json={"answers": {"taille": 5, "village": "Kiwanja"}}
    )
    assert r.json()["form_version"] == 1
    new = [fields[0], {"key": "eau", "label": "Accès à l'eau ?", "type": "yesno"}]
    r = await client.patch(url, headers=h, json={"fields": new})
    assert r.status_code == 200 and r.json()["version"] == 2
    r = await client.post(
        f"{url}/submissions", headers=h, json={"answers": {"taille": 4, "eau": True}}
    )
    assert r.status_code == 201 and r.json()["form_version"] == 2
    # Une réponse saisie hors ligne sur la version 1 reste acceptée.
    old = {"answers": {"taille": 3, "village": "Rutshuru"}, "form_version": 1}
    r = await client.post(f"{url}/submissions", headers=h, json=old)
    assert r.status_code == 201 and r.json()["answers"]["village"] == "Rutshuru"
    bad = {"answers": {"taille": 3}, "form_version": 9}
    assert (await client.post(f"{url}/submissions", headers=h, json=bad)).status_code == 409

    from io import BytesIO

    from openpyxl import load_workbook

    export = await client.get(f"{url}/export.xlsx", headers=h)
    sheet = load_workbook(BytesIO(export.content)).active
    assert sheet is not None
    headers = [c.value for c in sheet[1]]
    assert "Village (v1)" in headers and "Accès à l'eau ?" in headers

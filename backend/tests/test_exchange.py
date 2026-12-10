"""Exports 5W et IATI (comparaison C7)."""

from io import BytesIO
from xml.etree import ElementTree as ET

from httpx import AsyncClient
from openpyxl import load_workbook

from tests.test_executions import execution_body, setup


async def test_five_w_and_iati_exports(client: AsyncClient) -> None:
    ctx, base, nodes, line = await setup(client)
    h = ctx["headers"]
    org = f"/api/v1/orgs/{ctx['org_id']}"
    activity = nodes["activity"]["id"]
    for day in ("2026-03-14", "2026-03-21"):
        body = execution_body(
            activity, start_date=day, end_date=day, latitude=-1.1834, longitude=29.4456
        )
        assert (await client.post(f"{base}/executions", headers=h, json=body)).status_code == 201
    await client.patch(
        base,
        headers=h,
        json={"start_date": "2026-01-01", "end_date": "2027-12-31", "donor": "Fonds X"},
    )
    r = await client.post(
        f"{base}/indicators",
        headers=h,
        json={
            "node_id": nodes["output"]["id"],
            "code": "I1",
            "name": "Femmes formées",
            "unit": "personnes",
            "baseline": 0,
            "target": 600,
            "common_code": "EDU-ENSEIGN",
        },
    )
    indicator = r.json()["id"]
    entry = {"period_start": "2026-01-01", "period_end": "2026-03-31", "value": 36}
    await client.post(f"{base}/indicators/{indicator}/values", headers=h, json=entry)
    await client.post(
        f"{base}/budget/lines/{line}/expenses",
        headers=h,
        json={"amount": "1200", "spent_on": "2026-03-20", "reference": "F-1"},
    )

    # 5W : une ligne par activité, lieu et mois ; effectifs additionnés, position arrondie.
    r = await client.get(f"{org}/exports/5w.xlsx", headers=h)
    assert r.status_code == 200, r.text
    sheet = load_workbook(BytesIO(r.content))["5W"]
    header, *rows = list(sheet.iter_rows(values_only=True))
    assert header[0] == "Organisation (qui)" and len(rows) == 1
    row = dict(zip(header, rows[0], strict=True))
    assert row["Lieu (où)"] == "Kiwanja" and row["Mois (quand)"] == "2026-03"
    assert row["Séances réalisées"] + row["Séances en cours"] == 2
    assert row["Femmes"] == 44 and row["Total (pour qui)"] == 72
    assert row["Latitude (≈1 km)"] == -1.18 and row["Bailleur"] == "Fonds X"
    assert row["Secteur (quoi)"] == "Éducation"
    assert (await client.get(f"{org}/exports/5w.xlsx?year=2020", headers=h)).status_code == 200

    # IATI 2.03.
    assert (await client.get(f"{org}/exports/iati.xml", headers=h)).status_code == 422
    r = await client.get(f"{org}/exports/iati.xml", headers=h, params={"org_ref": "CD-RCCM-123"})
    assert r.status_code == 200, r.text
    root = ET.fromstring(r.content)
    assert root.tag == "iati-activities" and root.get("version") == "2.03"
    activity_el = root.find("iati-activity")
    assert activity_el is not None
    assert activity_el.findtext("iati-identifier", "").startswith("CD-RCCM-123-")
    assert activity_el.find("recipient-country").get("code") == "CD"  # type: ignore[union-attr]
    budgets = activity_el.findall("budget")
    # Deux années civiles (2026 et 2027) : périodes d'un an au plus, total conservé.
    assert len(budgets) == 2
    assert sum(int(b.findtext("value", "0")) for b in budgets) == 19200
    (transaction,) = activity_el.findall("transaction")
    assert transaction.findtext("value") == "1200"
    titles = [i.findtext("title/narrative") for i in activity_el.iter("indicator")]
    assert "Femmes formées" in titles
    actuals = [a.get("value") for a in activity_el.iter("actual")]
    assert "36" in actuals

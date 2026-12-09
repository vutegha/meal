"""Lot 5c MEAL : formats de rapport des bailleurs livrés par Trasséo."""

from httpx import AsyncClient

from app.services import periodic
from tests.conftest import register


async def test_donor_formats(client: AsyncClient) -> None:
    ctx = await register(client, "formats@example.org")
    h, org = ctx["headers"], ctx["org_id"]
    r = await client.get(f"/api/v1/orgs/{org}/templates/donor-formats", headers=h)
    assert r.status_code == 200
    formats = {f["id"]: f for f in r.json()}
    assert set(formats) == {"ue-intermediaire", "ue-final", "onu-trimestriel", "iptt-trimestriel"}
    for item in formats.values():
        keys = [s["key"] for s in item["template"]["sections"]]
        # Les tableaux calculés gardent leur clé : Trasséo les remplit lui-même.
        assert "indicateurs" in keys and "budget" in keys
        assert set(keys) & periodic.COMPUTED
    ue = formats["ue-intermediaire"]["template"]
    assert ue["donor"] == "Union européenne" and ue["kind"] == "periodic"
    # Le format s'enregistre tel quel comme modèle de l'organisation.
    r = await client.post(f"/api/v1/orgs/{org}/templates", headers=h, json=ue)
    assert r.status_code == 201, r.text
    en = await client.get(
        f"/api/v1/orgs/{org}/templates/donor-formats",
        headers={**h, "Accept-Language": "en"},
    )
    titles = [s["title"] for s in en.json()[0]["template"]["sections"]]
    assert "Indicator tracking table" in titles

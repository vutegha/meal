"""Bibliothèque d'indicateurs : standards et indicateurs de l'organisation (comparaison C6)."""

from httpx import AsyncClient

from app.services import indicator_library as lib
from tests.conftest import register
from tests.test_organizations import add_member, login
from tests.test_projects import build_logframe, create_project


async def test_library_lists_standards_and_own_items(client: AsyncClient) -> None:
    ctx = await register(client, "biblio@ong.org", "ONG Biblio")
    h = ctx["headers"]
    org = f"/api/v1/orgs/{ctx['org_id']}"
    url = f"{org}/indicator-library"

    r = await client.get(url, headers=h)
    assert r.status_code == 200, r.text
    data = r.json()
    assert len(data["items"]) == len(lib.STANDARD)
    assert {s["key"] for s in data["sectors"]} >= {"wash", "nutrition", "accountability"}

    # Recherche sans accents et filtre par secteur.
    found = (await client.get(url, headers=h, params={"q": "securite alimentaire"})).json()
    assert any(i["code"] == "ODD-2.1.2" for i in found["items"])
    wash = (await client.get(url, headers=h, params={"sector": "wash"})).json()["items"]
    assert wash and all(i["sector"] == "wash" for i in wash)
    english = (await client.get(url, headers=h, params={"lang": "en", "q": "SPH-WASH-01"})).json()
    assert english["items"][0]["name"].startswith("Average volume of water")

    # Indicateur propre à l'organisation : le chef de projet l'ajoute, le lecteur non.
    body = {
        "code": "led-avec-01",
        "sector": "livelihoods",
        "name": "Nombre de membres d'AVEC ayant un plan d'affaires",
        "unit": "personnes",
        "disaggregations": ["sexe"],
    }
    await add_member(client, ctx, "lecteur@ong.org", "viewer")
    viewer = await login(client, "lecteur@ong.org")
    assert (await client.post(url, headers=viewer, json=body)).status_code == 403
    r = await client.post(url, headers=h, json=body)
    assert r.status_code == 201, r.text
    own = r.json()
    assert own["code"] == "LED-AVEC-01" and own["origin"] == "organization"
    assert (await client.post(url, headers=h, json=body)).status_code == 409
    assert (
        await client.post(url, headers=h, json={**body, "code": "ODD-6.1.1"})
    ).status_code == 409

    # Repris dans un projet avec son code commun : la bibliothèque compte le projet.
    project = await create_project(client, ctx)
    nodes = await build_logframe(client, ctx, f"{org}/projects/{project}")
    r = await client.post(
        f"{org}/projects/{project}/indicators",
        headers=h,
        json={
            "node_id": nodes["outcome"]["id"],
            "name": "Volume d'eau",
            "unit": "L/pers/jour",
            "aggregation": "mean",
            "common_code": "SPH-WASH-01",
        },
    )
    assert r.status_code == 201, r.text
    item = (await client.get(url, headers=h, params={"q": "SPH-WASH-01"})).json()["items"][0]
    assert item["used_in"] == 1

    assert (await client.delete(f"{url}/{own['id']}", headers=h)).status_code == 204
    left = (await client.get(url, headers=h)).json()["items"]
    assert all(i["origin"] == "standard" for i in left)


def test_standard_codes_unique_and_valid() -> None:
    assert len(lib.BY_CODE) == len(lib.STANDARD)
    for item in lib.STANDARD:
        assert item.sector in lib.SECTORS, item.code
        assert item.level in {"outcome", "output"}, item.code
        assert len(item.code) <= 40 and item.unit, item.code

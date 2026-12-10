"""Cartes multicouches : limites GeoJSON, zones colorées par valeur, points par catégorie."""

import json
from typing import Any

from httpx import AsyncClient

from app.services import maps as maps_svc
from tests.conftest import register
from tests.test_organizations import add_member, login
from tests.test_projects import create_project


def square(name: str, west: float, south: float, size: float = 1.0) -> dict[str, Any]:
    ring = [
        [west, south],
        [west + size, south],
        [west + size, south + size],
        [west, south + size],
        [west, south],
    ]
    return {
        "type": "Feature",
        "properties": {"shapeName": name},
        "geometry": {"type": "Polygon", "coordinates": [ring]},
    }


GEOJSON = {
    "type": "FeatureCollection",
    "features": [
        square("Kalehé", 28.0, -2.0),
        square("Minova", 29.0, -2.0),
        {"type": "Feature", "properties": {}, "geometry": {"type": "Point", "coordinates": [1, 2]}},
    ],
}

SITE_FORM = {
    "title": "Évaluation des sites",
    "fields": [
        {"key": "zone", "label": "Zone", "type": "text"},
        {"key": "gps", "label": "Position du site", "type": "geopoint"},
        {"key": "menages", "label": "Ménages", "type": "integer"},
        {
            "key": "pret",
            "label": "Site prêt",
            "type": "select",
            "options": ["Prêt", "Presque prêt", "Pas prêt"],
        },
        {"key": "eau", "label": "Point d'eau", "type": "yesno"},
    ],
}


def test_parse_and_locate() -> None:
    features, bbox, warnings = maps_svc.parse_boundaries(json.dumps(GEOJSON).encode())
    assert [f["name"] for f in features] == ["Kalehé", "Minova"]
    assert bbox == [28.0, -2.0, 30.0, -1.0]
    assert warnings  # le point est ignoré et signalé
    zones = maps_svc.zones_of(features)
    assert maps_svc.locate(zones, 28.5, -1.5) == "Kalehé"
    assert maps_svc.locate(zones, 29.5, -1.2) == "Minova"
    assert maps_svc.locate(zones, 31, -1.5) is None
    assert maps_svc.normalize("  Kalehé-Centre ") == "kalehe centre"
    assert maps_svc.auto_breaks([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 5) == [3, 5, 7, 9]
    for bad, message in [
        (b"pas du json", "illisible"),
        (b'{"type": "Topology"}', "TopoJSON"),
        (
            json.dumps(
                {"type": "FeatureCollection", "features": [square("X", 500000, 9000000)]}
            ).encode(),
            "WGS 84",
        ),
    ]:
        try:
            maps_svc.parse_boundaries(bad)
        except maps_svc.InvalidBoundary as exc:
            assert message in str(exc)
        else:
            raise AssertionError(message)


async def test_map_layers(client: AsyncClient) -> None:
    ctx = await register(client, "carte@ong.org", "ONG Carte")
    h = ctx["headers"]
    org = f"/api/v1/orgs/{ctx['org_id']}"
    project = f"{org}/projects/{await create_project(client, ctx)}"

    files = {"file": ("zones.geojson", json.dumps(GEOJSON).encode(), "application/geo+json")}
    r = await client.post(
        f"{org}/map-boundaries", headers=h, files=files, data={"name": "Territoires"}
    )
    assert r.status_code == 201, r.text
    boundary = r.json()
    assert boundary["feature_count"] == 2 and boundary["warnings"]
    bad = {"file": ("z.geojson", b"{}", "application/json")}
    r = await client.post(f"{org}/map-boundaries", headers=h, files=bad, data={"name": "X"})
    assert r.status_code == 422

    r = await client.post(f"{project}/forms", headers=h, json=SITE_FORM)
    form = r.json()
    url = f"{project}/forms/{form['id']}"
    await client.patch(url, headers=h, json={"status": "published"})
    sites = [
        ("Kalehe", 28.2, -1.5, 40, "Prêt", True),
        ("kalehé", 28.6, -1.4, 20, "Pas prêt", False),
        ("Minova", 29.5, -1.5, 10, "Presque prêt", True),
        ("Ailleurs", 35.0, -1.5, 5, "Prêt", True),
    ]
    for zone, lon, lat, menages, pret, eau in sites:
        answers = {
            "zone": zone,
            "gps": {"latitude": lat, "longitude": lon},
            "menages": menages,
            "pret": pret,
            "eau": eau,
        }
        r = await client.post(
            f"{url}/submissions",
            headers=h,
            json={"answers": answers, "latitude": lat + 0.01, "longitude": lon},
        )
        assert r.status_code == 201, r.text

    config: dict[str, Any] = {
        "boundary_id": boundary["id"],
        "zones": {
            "form_id": form["id"],
            "position_key": "gps",
            "measure": "sum",
            "value_key": "menages",
            "title": "Ménages",
        },
        "points": [{"form_id": form["id"], "position_key": "gps", "category_key": "pret"}],
        "filters": [{"form_id": form["id"], "key": "eau"}],
    }
    r = await client.post(f"{project}/maps/render", headers=h, json={"config": config})
    assert r.status_code == 200, r.text
    data = r.json()
    values = {z["name"]: z["value"] for z in data["zones"]}
    assert values == {"Kalehé": 60, "Minova": 10}
    assert data["responses"] == 4 and data["zones_covered"] == 2
    layer = data["layers"][0]
    assert [c["label"] for c in layer["categories"]] == ["Prêt", "Presque prêt", "Pas prêt"]
    assert len(layer["points"]) == 4
    assert {p["zone"] for p in layer["points"]} == {"Kalehé", "Minova", None}
    assert layer["points"][0]["lat"] == round(layer["points"][0]["lat"], 3)
    assert data["filters"][0]["options"] == ["Oui", "Non"]

    # Filtres : oui / non et zone choisie.
    r = await client.post(
        f"{project}/maps/render",
        headers=h,
        json={"config": config, "filters": {"values": {f"{form['id']}:eau": ["Non"]}}},
    )
    assert {z["name"]: z["value"] for z in r.json()["zones"]} == {"Kalehé": 20, "Minova": None}
    r = await client.post(
        f"{project}/maps/render",
        headers=h,
        json={"config": config, "filters": {"zones": ["Minova"]}},
    )
    assert len(r.json()["layers"][0]["points"]) == 1

    # Pourcentage, rattachement par nom (sans accents), seuil de masquage.
    config["zones"] = {
        "form_id": form["id"],
        "join": "field",
        "join_key": "zone",
        "measure": "percent",
        "value_key": "pret",
        "value_option": "Prêt",
    }
    config["min_count"] = 2
    data = (await client.post(f"{project}/maps/render", headers=h, json={"config": config})).json()
    zones = {z["name"]: z for z in data["zones"]}
    assert zones["Kalehé"]["value"] == 50 and zones["Kalehé"]["count"] == 2
    assert zones["Minova"]["hidden"] and zones["Minova"]["value"] is None
    assert data["unit"] == "%"

    # Contrôles de la configuration.
    for bad_zones in [
        {"form_id": form["id"], "measure": "sum", "value_key": "pret"},
        {
            "form_id": form["id"],
            "measure": "percent",
            "value_key": "pret",
            "value_option": "Inconnu",
        },
        {"form_id": form["id"], "position_key": "zone"},
    ]:
        r = await client.post(
            f"{project}/maps/render", headers=h, json={"config": {**config, "zones": bad_zones}}
        )
        assert r.status_code == 422, bad_zones

    # Carte enregistrée ; un agent de collecte n'y a pas accès.
    r = await client.post(
        f"{project}/maps", headers=h, json={"title": "Sites et ménages", "config": config}
    )
    assert r.status_code == 201, r.text
    saved = r.json()
    r = await client.put(
        f"{project}/maps/{saved['id']}", headers=h, json={"title": "Sites", "config": config}
    )
    assert r.json()["title"] == "Sites"
    assert len((await client.get(f"{project}/maps", headers=h)).json()) == 1
    await add_member(client, ctx, "agent@ong.org", "field_agent")
    agent = await login(client, "agent@ong.org")
    r = await client.get(f"{project}/maps", headers=agent)
    assert r.status_code == 403
    r = await client.delete(f"{org}/map-boundaries/{boundary['id']}", headers=agent)
    assert r.status_code in (403, 404)
    r = await client.delete(f"{project}/maps/{saved['id']}", headers=h)
    assert r.status_code == 204
    r = await client.delete(f"{org}/map-boundaries/{boundary['id']}", headers=h)
    assert r.status_code == 204

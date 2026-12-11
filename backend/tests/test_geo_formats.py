"""Import des limites : Shapefile (.zip ou fichiers séparés) et GeoPackage, reprojetés en WGS 84."""

import io
import json
import sqlite3
import struct
import zipfile
from pathlib import Path
from typing import Any

import pytest
import shapefile
from httpx import AsyncClient
from pyproj import CRS, Transformer

from app.services import geo_formats
from app.services import maps as maps_svc
from tests.conftest import register

# Deux carrés près de Lubumbashi, en UTM 35 S (mètres).
TO_UTM = Transformer.from_crs(4326, 32735, always_xy=True)


def utm_square(west: float, south: float) -> list[list[float]]:
    corners = [(west, south), (west + 0.1, south), (west + 0.1, south + 0.1), (west, south + 0.1)]
    ring = [list(TO_UTM.transform(x, y)) for x, y in corners]
    # Sens horaire pour un contour extérieur de Shapefile.
    return [ring[0], ring[3], ring[2], ring[1], ring[0]]


def shapefile_parts() -> dict[str, bytes]:
    shp, shx, dbf = io.BytesIO(), io.BytesIO(), io.BytesIO()
    with shapefile.Writer(shp=shp, shx=shx, dbf=dbf, shapeType=shapefile.POLYGON) as writer:
        writer.field("NOM", "C", size=50)
        writer.field("CODE", "N")
        writer.poly([utm_square(27.4, -11.7)])
        writer.record("Kampemba", 1)
        writer.poly([utm_square(27.5, -11.7)])
        writer.record("Kenya", 2)
    return {
        "zones.shp": shp.getvalue(),
        "zones.shx": shx.getvalue(),
        "zones.dbf": dbf.getvalue(),
        "zones.prj": CRS.from_epsg(32735).to_wkt("WKT1_ESRI").encode(),
        "zones.cpg": b"UTF-8",
    }


def zipped(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in files.items():
            archive.writestr(f"limites/{name}", data)
    return buffer.getvalue()


def gpkg_blob(rings: list[list[list[float]]]) -> bytes:
    header = b"GP" + bytes([0, 0b00000001]) + struct.pack("<i", 4326)  # sans emprise
    wkb = struct.pack("<BII", 1, 3, len(rings))
    for ring in rings:
        wkb += struct.pack("<I", len(ring)) + b"".join(struct.pack("<dd", *p) for p in ring)
    return header + wkb


def geopackage(tmp_path: Path) -> bytes:
    path = tmp_path / "zones.gpkg"
    db = sqlite3.connect(path)
    db.executescript(
        """
        CREATE TABLE gpkg_spatial_ref_sys (srs_name TEXT, srs_id INTEGER PRIMARY KEY,
          organization TEXT, organization_coordsys_id INTEGER, definition TEXT);
        CREATE TABLE gpkg_contents (table_name TEXT PRIMARY KEY, data_type TEXT);
        CREATE TABLE gpkg_geometry_columns (table_name TEXT, column_name TEXT,
          geometry_type_name TEXT, srs_id INTEGER, z INTEGER, m INTEGER);
        INSERT INTO gpkg_spatial_ref_sys VALUES ('WGS 84', 4326, 'EPSG', 4326, '');
        INSERT INTO gpkg_contents VALUES ('zones_sante', 'features');
        INSERT INTO gpkg_geometry_columns
          VALUES ('zones_sante', 'geom', 'MULTIPOLYGON', 4326, 0, 0);
        CREATE TABLE zones_sante (fid INTEGER PRIMARY KEY, geom BLOB, nom TEXT);
        """
    )
    square = [[28.0, -2.0], [29.0, -2.0], [29.0, -1.0], [28.0, -1.0], [28.0, -2.0]]
    db.execute("INSERT INTO zones_sante (geom, nom) VALUES (?, ?)", (gpkg_blob([square]), "Kalehé"))
    db.commit()
    db.close()
    return path.read_bytes()


def names_and_bbox(data: bytes) -> tuple[list[str], list[float]]:
    features, bbox, _ = maps_svc.parse_boundaries(data)
    return [f["name"] for f in features], bbox


def test_shapefile_zip_is_reprojected() -> None:
    names, bbox = names_and_bbox(geo_formats.to_geojson({"l.zip": zipped(shapefile_parts())}))
    assert names == ["Kampemba", "Kenya"]
    assert bbox == pytest.approx([27.4, -11.7, 27.6, -11.6], abs=1e-3)


def test_shapefile_separate_files_and_missing_parts() -> None:
    parts = shapefile_parts()
    names, _ = names_and_bbox(geo_formats.to_geojson(parts))
    assert names == ["Kampemba", "Kenya"]
    without_prj = {k: v for k, v in parts.items() if not k.endswith(".prj")}
    with pytest.raises(geo_formats.GeoFormatError, match="prj"):
        geo_formats.to_geojson(without_prj)
    with pytest.raises(geo_formats.GeoFormatError, match="dbf"):
        geo_formats.to_geojson({"zones.shp": parts["zones.shp"]})


def test_geopackage(tmp_path: Path) -> None:
    data = geopackage(tmp_path)
    names, bbox = names_and_bbox(geo_formats.to_geojson({"zones.gpkg": data}))
    assert names == ["Kalehé"] and bbox == [28.0, -2.0, 29.0, -1.0]
    names, _ = names_and_bbox(geo_formats.to_geojson({"z.zip": zipped({"zones.gpkg": data})}))
    assert names == ["Kalehé"]


def test_geojson_passes_through() -> None:
    doc: dict[str, Any] = {"type": "FeatureCollection", "features": []}
    assert json.loads(geo_formats.to_geojson({"a.geojson": json.dumps(doc).encode()})) == doc


async def test_upload_shapefile_and_geopackage(client: AsyncClient, tmp_path: Path) -> None:
    ctx = await register(client, "shp@ong.org", "ONG Shp")
    url = f"/api/v1/orgs/{ctx['org_id']}/map-boundaries"
    h = ctx["headers"]
    r = await client.post(
        url,
        headers=h,
        files={"file": ("limites.zip", zipped(shapefile_parts()), "application/zip")},
        data={"name": "Communes de Lubumbashi"},
    )
    assert r.status_code == 201, r.text
    assert r.json()["feature_count"] == 2
    parts = shapefile_parts()
    files = [("file", ("zones.shp", parts.pop("zones.shp"), "application/octet-stream"))] + [
        ("others", (name, data, "application/octet-stream")) for name, data in parts.items()
    ]
    r = await client.post(url, headers=h, files=files, data={"name": "Communes (fichiers)"})
    assert r.status_code == 201, r.text
    r = await client.post(
        url,
        headers=h,
        files={"file": ("zones.gpkg", geopackage(tmp_path), "application/geopackage+sqlite3")},
        data={"name": "Zones de santé"},
    )
    assert r.status_code == 201, r.text
    assert r.json()["feature_count"] == 1
    r = await client.post(
        url,
        headers=h,
        files={"file": ("x.shp", parts["zones.dbf"], "application/octet-stream")},
        data={"name": "Mauvais"},
    )
    assert r.status_code == 422


def test_geojson_with_crs_member_is_reprojected() -> None:
    doc = {
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::32735"}},
        "features": [
            {
                "type": "Feature",
                "properties": {"nom": "Kampemba"},
                "geometry": {"type": "Polygon", "coordinates": [utm_square(27.4, -11.7)]},
            }
        ],
    }
    names, bbox = names_and_bbox(geo_formats.to_geojson({"z.geojson": json.dumps(doc).encode()}))
    assert names == ["Kampemba"]
    assert bbox == pytest.approx([27.4, -11.7, 27.5, -11.6], abs=1e-3)

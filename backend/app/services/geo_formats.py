"""Fichiers de limites administratives : GeoJSON, Shapefile ou GeoPackage → GeoJSON WGS 84.

Le système de coordonnées du fichier est toujours respecté : les limites sont reprojetées en
WGS 84 (norme GeoJSON) pour être gardées, puis la carte les affiche en Web Mercator
(EPSG:3857, voir frontend MapCanvas), comme les cartes web.

- GeoJSON (.geojson, .json) : lu tel quel, ou reprojeté s'il déclare un membre « crs ».
- Shapefile : un .zip qui contient .shp, .dbf et .prj (et .cpg pour l'encodage), ou ces
  fichiers envoyés ensemble.
- GeoPackage (.gpkg), seul ou dans un .zip : la première couche de polygones.

Les coordonnées sont reprojetées en longitude / latitude (WGS 84, EPSG:4326) à partir du système
déclaré (.prj, ou table gpkg_spatial_ref_sys). Les fichiers sont lus en mémoire ou dans un
fichier temporaire effacé aussitôt ; rien n'est gardé hormis le résultat.
"""

import io
import json
import os
import sqlite3
import struct
import tempfile
import zipfile
from collections.abc import Callable
from typing import Any

import shapefile
from pyproj import CRS, Transformer
from pyproj.exceptions import CRSError

from app.i18n import tr

# Somme des tailles décompressées d'une archive : protège des « bombes » zip.
MAX_UNZIPPED_BYTES = 80 * 1024 * 1024
SQLITE_MAGIC = b"SQLite format 3\x00"

Point = tuple[float, float]


class GeoFormatError(Exception):
    """Message lisible pour la personne qui importe le fichier."""


def to_geojson(files: dict[str, bytes]) -> bytes:
    """Fichiers reçus (nom → contenu) → GeoJSON FeatureCollection, en octets UTF-8."""
    files = _unzip(files)
    by_ext = _by_extension(files)
    if "gpkg" in by_ext:
        collection = _geopackage(by_ext["gpkg"])
    elif "shp" in by_ext:
        if "dbf" not in by_ext:
            raise GeoFormatError(tr("Shapefile incomplet : ajoutez le fichier .dbf"))
        collection = _shapefile(by_ext)
    elif len(files) == 1:
        data = next(iter(files.values()))
        if data.startswith(SQLITE_MAGIC):
            return json.dumps(_geopackage(data)).encode()
        return _geojson(data)
    elif "geojson" in by_ext or "json" in by_ext:
        return _geojson(by_ext.get("geojson") or by_ext["json"])
    else:
        raise GeoFormatError(
            tr("Format non reconnu : GeoJSON, Shapefile (.zip ou .shp + .dbf + .prj) ou GeoPackage")
        )
    return json.dumps(collection).encode()


def _geojson(data: bytes) -> bytes:
    """GeoJSON qui déclare un autre système (membre « crs », ex. export QGIS en UTM 35 S) :
    reprojeté en WGS 84. Sans « crs », la norme impose déjà WGS 84 : rendu tel quel."""
    try:
        doc = json.loads(data)
    except (UnicodeDecodeError, ValueError):
        return data  # message d'erreur donné par l'analyse
    name = (
        ((doc.get("crs") or {}).get("properties") or {}).get("name")
        if isinstance(doc, dict)
        else None
    )
    if not name or str(name).upper().endswith(("CRS84", "4326")):
        return data
    try:
        crs = CRS.from_user_input(str(name))
    except CRSError:
        raise GeoFormatError(tr("Système de coordonnées (.prj) non reconnu")) from None
    raw = doc.get("features") if doc.get("type") == "FeatureCollection" else [doc]
    rows = [
        (f.get("properties") or {}, f.get("geometry")) for f in raw or [] if isinstance(f, dict)
    ]
    return json.dumps(_collection(rows, crs)).encode()


# --- Archives et extensions ---------------------------------------------------------------


def _unzip(files: dict[str, bytes]) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    for name, data in files.items():
        if not data.startswith(b"PK"):
            out[name] = data
            continue
        try:
            archive = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise GeoFormatError(tr("Archive .zip illisible")) from None
        members = [
            i
            for i in archive.infolist()
            if not i.is_dir() and not os.path.basename(i.filename).startswith(("._", "."))
        ]
        if sum(i.file_size for i in members) > MAX_UNZIPPED_BYTES:
            raise GeoFormatError(tr("Archive trop lourde une fois décompressée (80 Mo au plus)"))
        for info in members:
            out[info.filename] = archive.read(info)
    return out


def _by_extension(files: dict[str, bytes]) -> dict[str, bytes]:
    """Un fichier par extension ; pour un Shapefile, celui qui va avec le premier .shp."""
    shp = sorted(n for n in files if n.lower().endswith(".shp"))
    stem = os.path.splitext(shp[0])[0].lower() if shp else None
    out: dict[str, bytes] = {}
    for name in sorted(files):
        base, ext = os.path.splitext(name)
        ext = ext.lower().lstrip(".")
        sidecar = ext in {"shp", "shx", "dbf", "prj", "cpg"}
        if stem is not None and sidecar and base.lower() != stem:
            continue
        out.setdefault(ext, files[name])
    return out


# --- Reprojection -------------------------------------------------------------------------


def _projector(crs: CRS | None) -> Callable[[float, float], Point]:
    if crs is None or crs.equals(CRS.from_epsg(4326), ignore_axis_order=True):
        return lambda x, y: (x, y)
    transformer = Transformer.from_crs(crs, 4326, always_xy=True)
    return lambda x, y: tuple(transformer.transform(x, y))


def _crs_from_wkt(text: str) -> CRS:
    try:
        return CRS.from_wkt(text)
    except CRSError:
        try:
            return CRS.from_user_input(text)
        except CRSError:
            raise GeoFormatError(tr("Système de coordonnées (.prj) non reconnu")) from None


def _check_degrees(features: list[dict[str, Any]]) -> None:
    """Sans système déclaré, les coordonnées doivent déjà être en degrés."""
    for feature in features[:20]:
        for x, y in _points(feature["geometry"]["coordinates"]):
            if not (-180 <= x <= 180 and -90 <= y <= 90):
                raise GeoFormatError(
                    tr("Coordonnées en mètres sans fichier .prj : ajoutez le .prj du Shapefile")
                )


def _points(coords: Any) -> list[Point]:
    if coords and isinstance(coords[0], (int, float)):
        return [(float(coords[0]), float(coords[1]))]
    out: list[Point] = []
    for part in coords:
        out.extend(_points(part))
    return out


def _reproject(coords: Any, project: Callable[[float, float], Point]) -> Any:
    if coords and isinstance(coords[0], (int, float)):
        return list(project(float(coords[0]), float(coords[1])))
    return [_reproject(part, project) for part in coords]


def _collection(
    rows: list[tuple[dict[str, Any], dict[str, Any] | None]], crs: CRS | None
) -> dict[str, Any]:
    project = _projector(crs)
    features = []
    for props, geometry in rows:
        if not geometry or geometry.get("type") not in ("Polygon", "MultiPolygon"):
            features.append({"type": "Feature", "properties": props, "geometry": None})
            continue
        features.append(
            {
                "type": "Feature",
                "properties": props,
                "geometry": {
                    "type": geometry["type"],
                    "coordinates": _reproject(geometry["coordinates"], project),
                },
            }
        )
    if crs is None:
        _check_degrees([f for f in features if f["geometry"]])
    return {"type": "FeatureCollection", "features": features}


def _clean(value: Any) -> Any:
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


# --- Shapefile ----------------------------------------------------------------------------


def _shapefile(parts: dict[str, bytes]) -> dict[str, Any]:
    encoding = parts.get("cpg", b"").decode("ascii", "ignore").strip() or "utf-8"
    if encoding.lower() in {"1252", "ansi 1252"}:
        encoding = "cp1252"
    crs = _crs_from_wkt(parts["prj"].decode("utf-8", "replace")) if parts.get("prj") else None
    try:
        reader = shapefile.Reader(
            shp=io.BytesIO(parts["shp"]),
            shx=io.BytesIO(parts["shx"]) if parts.get("shx") else None,
            dbf=io.BytesIO(parts["dbf"]),
            encoding=encoding,
            encodingErrors="replace",
        )
        rows = [
            (
                {k: _clean(v) for k, v in record.record.as_dict().items()},
                record.shape.__geo_interface__ if record.shape.points else None,
            )
            for record in reader.iterShapeRecords()
        ]
    except (shapefile.ShapefileException, struct.error, ValueError, LookupError):
        raise GeoFormatError(tr("Shapefile illisible")) from None
    return _collection(rows, crs)


# --- GeoPackage ---------------------------------------------------------------------------


def _geopackage(data: bytes) -> dict[str, Any]:
    if not data.startswith(SQLITE_MAGIC):
        raise GeoFormatError(tr("GeoPackage illisible"))
    handle, path = tempfile.mkstemp(suffix=".gpkg")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            return _read_geopackage(connection)
        except sqlite3.DatabaseError:
            raise GeoFormatError(tr("GeoPackage illisible")) from None
        finally:
            connection.close()
    finally:
        os.unlink(path)


def _read_geopackage(connection: sqlite3.Connection) -> dict[str, Any]:
    layers = connection.execute(
        "SELECT c.table_name, g.column_name, g.srs_id, g.geometry_type_name "
        "FROM gpkg_contents c JOIN gpkg_geometry_columns g ON g.table_name = c.table_name "
        "WHERE c.data_type = 'features' ORDER BY c.table_name"
    ).fetchall()
    layer = next(
        (row for row in layers if "POLYGON" in str(row[3]).upper()),
        next(
            (row for row in layers if str(row[3]).upper() in {"GEOMETRY", "GEOMETRYCOLLECTION"}),
            None,
        ),
    )
    if layer is None:
        raise GeoFormatError(tr("Aucune couche de polygones dans ce GeoPackage"))
    table, column, srs_id, _ = layer
    crs = _gpkg_crs(connection, srs_id)
    quoted_table = '"' + str(table).replace('"', '""') + '"'
    cursor = connection.execute(f"SELECT * FROM {quoted_table}")  # noqa: S608 - nom lu dans le fichier, cité
    names = [d[0] for d in cursor.description]
    rows: list[tuple[dict[str, Any], dict[str, Any] | None]] = []
    for values in cursor:
        record = dict(zip(names, values, strict=True))
        blob = record.pop(column, None)
        props = {k: _clean(v) for k, v in record.items() if not isinstance(v, bytes)}
        rows.append((props, _gpkg_geometry(blob) if blob else None))
    return _collection(rows, crs)


def _gpkg_crs(connection: sqlite3.Connection, srs_id: int) -> CRS | None:
    if srs_id in (0, -1):
        return None  # non défini : degrés attendus
    row = connection.execute(
        "SELECT organization, organization_coordsys_id, definition "
        "FROM gpkg_spatial_ref_sys WHERE srs_id = ?",
        (srs_id,),
    ).fetchone()
    if row is None:
        return None
    organization, code, definition = row
    if str(organization).upper() == "EPSG" and code:
        try:
            return CRS.from_epsg(int(code))
        except CRSError:
            pass
    if definition and str(definition).strip() not in ("", "undefined"):
        return _crs_from_wkt(str(definition))
    return None


ENVELOPE_BYTES = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}


def _gpkg_geometry(blob: bytes) -> dict[str, Any] | None:
    if len(blob) < 8 or blob[:2] != b"GP":
        raise GeoFormatError(tr("GeoPackage illisible"))
    flags = blob[3]
    if flags & 0b10000:  # géométrie vide
        return None
    envelope = ENVELOPE_BYTES.get((flags >> 1) & 0b111)
    if envelope is None:
        raise GeoFormatError(tr("GeoPackage illisible"))
    geometry, _ = _wkb(blob, 8 + envelope)
    return geometry


def _wkb(data: bytes, offset: int) -> tuple[dict[str, Any] | None, int]:
    """WKB (ISO ou étendu) → géométrie GeoJSON ; seuls les polygones sont gardés."""
    order = "<" if data[offset] == 1 else ">"
    (code,) = struct.unpack_from(order + "I", data, offset + 1)
    offset += 5
    has_z = bool(code & 0x80000000) or (code % 10000) // 1000 in (1, 3)
    has_m = bool(code & 0x40000000) or (code % 10000) // 1000 in (2, 3)
    if code & 0x20000000:  # SRID en WKB étendu
        offset += 4
    kind = (code & 0x0FFFFFFF) % 1000
    size = 2 + has_z + has_m

    def ring(at: int) -> tuple[list[list[float]], int]:
        (count,) = struct.unpack_from(order + "I", data, at)
        at += 4
        points = []
        for _ in range(count):
            values = struct.unpack_from(order + "d" * size, data, at)
            points.append([values[0], values[1]])
            at += 8 * size
        return points, at

    def polygon(at: int) -> tuple[list[list[list[float]]], int]:
        (count,) = struct.unpack_from(order + "I", data, at)
        at += 4
        rings = []
        for _ in range(count):
            points, at = ring(at)
            rings.append(points)
        return rings, at

    if kind == 3:
        rings, offset = polygon(offset)
        return {"type": "Polygon", "coordinates": rings}, offset
    if kind in (6, 7):
        (count,) = struct.unpack_from(order + "I", data, offset)
        offset += 4
        polygons: list[Any] = []
        for _ in range(count):
            part, offset = _wkb(data, offset)
            if part and part["type"] == "Polygon":
                polygons.append(part["coordinates"])
            elif part and part["type"] == "MultiPolygon":
                polygons.extend(part["coordinates"])
        return ({"type": "MultiPolygon", "coordinates": polygons} if polygons else None), offset
    # Points et lignes : ignorés (la carte n'affiche que des zones).
    return None, len(data)

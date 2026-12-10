"""Cartes multicouches : import des limites (GeoJSON) et calcul des couches à partir des réponses.

Tout est calculé ici, sans service cartographique externe : rattachement des réponses aux zones
(point dans le polygone ou nom de zone donné par une question), valeur par zone, classes, points
par catégorie. Les positions envoyées au navigateur sont arrondies (100 m ou 1 km) et les zones
sous le seuil de réponses n'affichent pas de valeur.
"""

import json
import unicodedata
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from math import hypot
from typing import Any
from uuid import UUID

from app.i18n import tr
from app.schemas.form import FormField
from app.schemas.map import (
    CategoryCount,
    FilterOut,
    MapConfig,
    MapPoint,
    PointLayerOut,
    RenderFilters,
    ZoneValue,
)

MAX_FEATURES = 3000
MAX_VERTICES = 80_000
MAX_POINTS = 5000
MAX_CATEGORIES = 4
NAME_KEYS = (
    "shapeName",
    "name",
    "nom",
    "NAME",
    "NOM",
    "ADM3_FR",
    "ADM2_FR",
    "ADM1_FR",
    "admin3Name_fr",
    "admin2Name_fr",
    "admin1Name_fr",
    "ADM3_EN",
    "ADM2_EN",
    "ADM1_EN",
    "NAME_3",
    "NAME_2",
    "NAME_1",
)


class InvalidBoundary(ValueError):
    pass


Ring = list[tuple[float, float]]
Polygon = list[Ring]


def normalize(text: str) -> str:
    """Nom comparable : sans accents, casse ni espaces superflus (« Kalehé » = « kalehe »)."""
    raw = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(raw.lower().replace("-", " ").replace("_", " ").split())


# --- Import -------------------------------------------------------------------------------


def _ring(raw: Any) -> Ring:
    if not isinstance(raw, list) or len(raw) < 4:
        raise InvalidBoundary("Polygone invalide dans le fichier")
    ring: Ring = []
    for point in raw:
        if not isinstance(point, list | tuple) or len(point) < 2:
            raise InvalidBoundary("Polygone invalide dans le fichier")
        lon, lat = float(point[0]), float(point[1])
        if not (-180 <= lon <= 180 and -90 <= lat <= 90):
            raise InvalidBoundary(
                "Coordonnées hors degrés : enregistrez le fichier en WGS 84 (EPSG:4326)"
            )
        ring.append((lon, lat))
    return ring


def _polygons(geometry: Any) -> list[Polygon]:
    if not isinstance(geometry, dict):
        return []
    kind, coords = geometry.get("type"), geometry.get("coordinates") or []
    if kind == "Polygon":
        return [[_ring(r) for r in coords]]
    if kind == "MultiPolygon":
        return [[_ring(r) for r in poly] for poly in coords]
    if kind == "GeometryCollection":
        return [p for g in geometry.get("geometries") or [] for p in _polygons(g)]
    return []


def _perpendicular(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    if dx == 0 and dy == 0:
        return hypot(p[0] - a[0], p[1] - a[1])
    return abs(dy * p[0] - dx * p[1] + b[0] * a[1] - b[1] * a[0]) / hypot(dx, dy)


def _simplify(ring: Ring, tolerance: float) -> Ring:
    """Douglas-Peucker (itératif) ; l'anneau reste fermé et garde au moins 4 points."""
    if tolerance <= 0 or len(ring) <= 5:
        return ring
    keep = [False] * len(ring)
    keep[0] = keep[-1] = True
    stack = [(0, len(ring) - 1)]
    while stack:
        start, end = stack.pop()
        best, index = 0.0, -1
        for i in range(start + 1, end):
            d = _perpendicular(ring[i], ring[start], ring[end])
            if d > best:
                best, index = d, i
        if index >= 0 and best > tolerance:
            keep[index] = True
            stack += [(start, index), (index, end)]
    out = [p for p, k in zip(ring, keep, strict=True) if k]
    return out if len(out) >= 4 else ring


def _rounded(ring: Ring) -> list[list[float]]:
    out: list[list[float]] = []
    for lon, lat in ring:
        point = [round(lon, 5), round(lat, 5)]
        if not out or out[-1] != point:
            out.append(point)
    if out[0] != out[-1]:
        out.append(out[0])
    return out


def parse_boundaries(data: bytes) -> tuple[list[dict[str, Any]], list[float], list[str]]:
    """GeoJSON → [{name, geometry}], emprise et avertissements. Simplifie si trop détaillé."""
    try:
        doc = json.loads(data)
    except (UnicodeDecodeError, ValueError):
        raise InvalidBoundary("Fichier GeoJSON illisible") from None
    if isinstance(doc, dict) and doc.get("type") == "Topology":
        raise InvalidBoundary("Fichier TopoJSON : enregistrez-le en GeoJSON")
    if isinstance(doc, dict) and doc.get("type") == "FeatureCollection":
        raw_features = doc.get("features") or []
    elif isinstance(doc, dict) and doc.get("type") == "Feature":
        raw_features = [doc]
    else:
        raise InvalidBoundary("Fichier GeoJSON attendu (FeatureCollection)")
    if len(raw_features) > MAX_FEATURES:
        raise InvalidBoundary(f"Trop de zones ({len(raw_features)}) : {MAX_FEATURES} au plus")

    warnings: list[str] = []
    parsed: list[tuple[str, list[Polygon]]] = []
    skipped = 0
    for number, feature in enumerate(raw_features, start=1):
        props = feature.get("properties") or {} if isinstance(feature, dict) else {}
        polygons = _polygons(feature.get("geometry") if isinstance(feature, dict) else None)
        if not polygons:
            skipped += 1
            continue
        name = next(
            (str(props[k]).strip() for k in NAME_KEYS if str(props.get(k) or "").strip()),
            "",
        ) or next(
            (str(v).strip() for v in props.values() if isinstance(v, str) and v.strip()),
            f"Zone {number}",
        )
        parsed.append((name[:200], polygons))
    if not parsed:
        raise InvalidBoundary("Aucun polygone dans ce fichier")
    if skipped:
        warnings.append(tr("{count} élément(s) sans polygone ignoré(s)", count=skipped))

    total = sum(len(r) for _, polys in parsed for poly in polys for r in poly)
    tolerance = 0.0
    for step in (0.0, 0.0001, 0.0003, 0.001, 0.003, 0.01):
        tolerance = step
        if (
            step
            and sum(len(_simplify(r, step)) for _, polys in parsed for poly in polys for r in poly)
            <= MAX_VERTICES
        ):
            break
        if not step and total <= MAX_VERTICES:
            break
    if tolerance:
        warnings.append(tr("Contours simplifiés pour rester légers à afficher"))

    features: list[dict[str, Any]] = []
    west, south, east, north = 180.0, 90.0, -180.0, -90.0
    for name, polygons in parsed:
        coords = [[_rounded(_simplify(r, tolerance)) for r in poly] for poly in polygons]
        for poly in coords:
            for lon, lat in poly[0]:
                west, east = min(west, lon), max(east, lon)
                south, north = min(south, lat), max(north, lat)
        features.append({"name": name, "geometry": {"type": "MultiPolygon", "coordinates": coords}})
    return features, [west, south, east, north], warnings


# --- Rattachement -------------------------------------------------------------------------


@dataclass
class Zone:
    name: str
    polygons: list[list[list[list[float]]]]
    bbox: tuple[float, float, float, float] = field(default=(0, 0, 0, 0))

    def __post_init__(self) -> None:
        lons = [p[0] for poly in self.polygons for p in poly[0]]
        lats = [p[1] for poly in self.polygons for p in poly[0]]
        self.bbox = (min(lons), min(lats), max(lons), max(lats))

    def contains(self, lon: float, lat: float) -> bool:
        w, s, e, n = self.bbox
        if not (w <= lon <= e and s <= lat <= n):
            return False
        for poly in self.polygons:
            if _inside(poly[0], lon, lat) and not any(_inside(h, lon, lat) for h in poly[1:]):
                return True
        return False


def _inside(ring: list[list[float]], x: float, y: float) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def zones_of(features: list[dict[str, Any]]) -> list[Zone]:
    return [Zone(f["name"], f["geometry"]["coordinates"]) for f in features]


def locate(zones: list[Zone], lon: float, lat: float) -> str | None:
    return next((z.name for z in zones if z.contains(lon, lat)), None)


# --- Calcul -------------------------------------------------------------------------------


@dataclass
class Response:
    form_id: UUID
    answers: dict[str, Any]
    latitude: float | None
    longitude: float | None
    day: date


def position(response: Response, key: str | None) -> tuple[float, float] | None:
    """(lon, lat) de la réponse, ou de sa question GPS."""
    if key:
        value = response.answers.get(key)
        if isinstance(value, dict) and "latitude" in value:
            return float(value["longitude"]), float(value["latitude"])
        return None
    if response.latitude is None or response.longitude is None:
        return None
    return float(response.longitude), float(response.latitude)


def _yes_no(value: Any) -> str | None:
    if isinstance(value, bool):
        return tr("Oui") if value else tr("Non")
    return None


def answer_labels(field: FormField, value: Any) -> list[str]:
    if value is None:
        return []
    if field.type == "yesno":
        label = _yes_no(value)
        return [label] if label else []
    if isinstance(value, list):
        return [str(v) for v in value if isinstance(v, str)]
    return [str(value)]


def filter_options(field: FormField) -> list[str]:
    if field.type == "yesno":
        return [tr("Oui"), tr("Non")]
    return list(field.options)


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def _nice(value: float) -> float:
    if abs(value) >= 100:
        return float(round(value))
    if abs(value) >= 10:
        return round(value, 1) if value % 1 else float(round(value))
    return round(value, 2)


def auto_breaks(values: list[float], classes: int) -> list[float]:
    """Seuils par quantiles, dédoublonnés et arrondis (k classes → k-1 seuils)."""
    data = sorted(values)
    if len(set(data)) < 2:
        return []
    out: list[float] = []
    for i in range(1, classes):
        q = data[min(len(data) - 1, round(i * len(data) / classes))]
        b = _nice(q)
        if b > data[0] and (not out or b > out[-1]):
            out.append(b)
    return out


@dataclass
class FormInfo:
    title: str
    fields: dict[str, FormField]


def render(
    config: MapConfig,
    filters: RenderFilters,
    forms: dict[UUID, FormInfo],
    responses: list[Response],
    zones: list[Zone],
) -> dict[str, Any]:
    digits = 3 if config.precision == "100m" else 2

    # Filtres : période, choix des questions retenues, zones.
    wanted = {k: set(v) for k, v in filters.values.items() if v}
    filter_fields = {f"{f.form_id}:{f.key}": f for f in config.filters}

    def kept(r: Response) -> bool:
        if filters.date_from and r.day < filters.date_from:
            return False
        if filters.date_to and r.day > filters.date_to:
            return False
        for fid, choices in wanted.items():
            spec = filter_fields.get(fid)
            if spec is None or spec.form_id != r.form_id:
                continue
            fdef = forms[spec.form_id].fields[spec.key]
            if not choices & set(answer_labels(fdef, r.answers.get(spec.key))):
                return False
        return True

    pool = [r for r in responses if kept(r)]
    zone_names = {z.name: z for z in zones}
    by_norm = {normalize(z.name): z.name for z in zones}
    cache: dict[tuple[float, float], str | None] = {}

    def zone_at(pos: tuple[float, float] | None) -> str | None:
        if pos is None or not zones:
            return None
        key = (round(pos[0], 5), round(pos[1], 5))
        if key not in cache:
            cache[key] = locate(zones, *key)
        return cache[key]

    only = set(filters.zones) & set(zone_names)

    # Couche de zones
    out_zones: list[ZoneValue] = []
    breaks: list[float] = []
    unit = ""
    layer = config.zones
    if layer is not None and zones:
        fields = forms[layer.form_id].fields
        value_field = fields.get(layer.value_key or "")
        per_zone: dict[str, list[Any]] = {}
        for r in pool:
            if r.form_id != layer.form_id:
                continue
            if layer.join == "field":
                raw = r.answers.get(layer.join_key or "")
                name = by_norm.get(normalize(str(raw))) if isinstance(raw, str) else None
            else:
                name = zone_at(position(r, layer.position_key))
            if name is None or (only and name not in only):
                continue
            per_zone.setdefault(name, []).append(
                r.answers.get(layer.value_key) if layer.value_key else None
            )
        unit = "%" if layer.measure == "percent" else ""
        for zone in zones:
            items = per_zone.get(zone.name, [])
            count = len(items)
            value: float | None = None
            if count:
                if layer.measure == "count":
                    value = float(count)
                elif layer.measure in ("sum", "mean"):
                    numbers = [n for n in (_number(v) for v in items) if n is not None]
                    if numbers:
                        total = sum(numbers)
                        value = total if layer.measure == "sum" else total / len(numbers)
                elif value_field is not None:
                    answered = [answer_labels(value_field, v) for v in items if v is not None]
                    target = layer.value_option or tr("Oui")
                    if answered:
                        hits = sum(1 for labels in answered if target in labels)
                        value = 100 * hits / len(answered)
            hidden = 0 < count < config.min_count
            out_zones.append(
                ZoneValue(
                    name=zone.name,
                    count=count,
                    value=None if hidden or value is None else round(value, 2),
                    hidden=hidden,
                )
            )
        shown = [z.value for z in out_zones if z.value is not None]
        breaks = list(layer.breaks) if layer.breaks else auto_breaks(shown, layer.classes)
        for z in out_zones:
            if z.value is not None:
                z.cls = bisect_right(breaks, z.value) if breaks else 0

    # Couches de points
    layers: list[PointLayerOut] = []
    for spec in config.points:
        info = forms[spec.form_id]
        cat_field = info.fields.get(spec.category_key or "")
        raw_points: list[tuple[float, float, str, str | None, date]] = []
        for r in pool:
            if r.form_id != spec.form_id:
                continue
            pos = position(r, spec.position_key)
            if pos is None:
                continue
            where = zone_at(pos)
            if only and where not in only:
                continue
            if cat_field is None:
                category = spec.title or info.title
            else:
                labels = answer_labels(cat_field, r.answers.get(cat_field.key))
                category = (
                    labels[0]
                    if len(labels) == 1
                    else (tr("Plusieurs choix") if labels else tr("Sans réponse"))
                )
            raw_points.append((pos[0], pos[1], category, where, r.day))
        counts = Counter(p[2] for p in raw_points)
        order = [c for c in (cat_field.options if cat_field else []) if c in counts]
        if cat_field is not None and cat_field.type == "yesno":
            order = [c for c in (tr("Oui"), tr("Non")) if c in counts]
        order += [c for c, _ in counts.most_common() if c not in order]
        top = order[:MAX_CATEGORIES]
        other = tr("Autres")
        if len(order) > MAX_CATEGORIES:
            top = order[: MAX_CATEGORIES - 1]
        categories = [CategoryCount(label=c, count=counts[c]) for c in top]
        rest = sum(counts[c] for c in order if c not in top)
        if rest:
            categories.append(CategoryCount(label=other, count=rest))
        points = [
            MapPoint(
                lon=round(lon, digits),
                lat=round(lat, digits),
                category=cat if cat in top else other,
                zone=where,
                date=day,
            )
            for lon, lat, cat, where, day in raw_points[:MAX_POINTS]
        ]
        layers.append(
            PointLayerOut(
                title=spec.title or info.title,
                categories=categories,
                points=points,
                truncated=len(raw_points) > MAX_POINTS,
            )
        )

    filters_out = []
    for fspec in config.filters:
        fdef = forms[fspec.form_id].fields[fspec.key]
        filters_out.append(
            FilterOut(
                id=f"{fspec.form_id}:{fspec.key}", label=fdef.label, options=filter_options(fdef)
            )
        )
    return {
        "zones": out_zones,
        "zone_title": (layer.title if layer else "") or "",
        "measure": layer.measure if layer else None,
        "unit": unit,
        "breaks": breaks,
        "layers": layers,
        "filters": filters_out,
        "responses": len(pool),
        "zones_covered": sum(1 for z in out_zones if z.count),
    }

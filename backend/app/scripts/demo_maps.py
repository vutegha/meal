"""Démonstration de la carte multicouche (projet PRO-UV-07, plaine de la Ruzizi).

Les contours des zones sont **fictifs** (grille déformée autour d'Uvira) : ils ne servent qu'à
montrer la fonction. Une vraie organisation importe les limites officielles (COD-AB, HDX).
"""

import random
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CollectionForm, FormSubmission, MapBoundary, ProjectMap
from app.services import maps as maps_svc

ZONES = [
    "Kamanyola", "Katogota", "Luvungi", "Bwegera",
    "Lubarika", "Mutarule", "Luberizi", "Kabunambo",
    "Sange", "Runingo", "Kigoma", "Lemera",
    "Kiliba", "Ndunda", "Kavimvira", "Uvira-Centre",
    "Kalundu", "Kasenga", "Makobola", "Mboko",
]  # fmt: skip
WEST, EAST, NORTH, SOUTH = 28.85, 29.35, -2.75, -3.45
COLS, ROWS = 4, 5
STATES = ["Prêt", "Partiellement prêt", "Pas prêt"]
RISKS = ["Faible", "Moyen", "Élevé"]


def demo_geojson(rng: random.Random) -> bytes:
    """Grille de 4 × 5 zones aux bords irréguliers (sommets partagés, donc sans trou)."""
    import json

    def vertex(i: int, j: int) -> tuple[float, float]:
        lon = WEST + (EAST - WEST) * i / COLS
        lat = NORTH - (NORTH - SOUTH) * j / ROWS
        inner_i, inner_j = 0 < i < COLS, 0 < j < ROWS
        r = random.Random(i * 97 + j * 13)
        return (
            lon + (r.uniform(-0.03, 0.03) if inner_i else 0),
            lat + (r.uniform(-0.03, 0.03) if inner_j else 0),
        )

    def edge(a: tuple[int, int], b: tuple[int, int]) -> list[tuple[float, float]]:
        """Bord découpé en segments ondulés, identique pour les deux zones voisines."""
        key = tuple(sorted([a, b]))
        r = random.Random(hash(key) & 0xFFFF)
        p, q = vertex(*key[0]), vertex(*key[1])
        border = a[0] == b[0] in (0, COLS) or a[1] == b[1] in (0, ROWS)
        points = [p]
        for step in range(1, 6):
            t = step / 6
            wobble = 0 if border else r.uniform(-0.012, 0.012)
            dx, dy = q[0] - p[0], q[1] - p[1]
            points.append((p[0] + dx * t - dy * wobble * 3, p[1] + dy * t + dx * wobble * 3))
        points.append(q)
        return points if key[0] == a else points[::-1]

    features = []
    for j in range(ROWS):
        for i in range(COLS):
            corners = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            ring: list[tuple[float, float]] = []
            for k in range(4):
                ring += edge(corners[k], corners[(k + 1) % 4])[:-1]
            ring.append(ring[0])
            features.append(
                {
                    "type": "Feature",
                    "properties": {"shapeName": ZONES[j * COLS + i]},
                    "geometry": {"type": "Polygon", "coordinates": [[list(p) for p in ring]]},
                }
            )
    del rng
    return json.dumps({"type": "FeatureCollection", "features": features}).encode()


async def seed_maps(
    session: AsyncSession,
    organization_id: UUID,
    project_id: UUID,
    author_id: UUID,
    collectors: list[UUID],
    today: date,
) -> None:
    rng = random.Random("carte-ruzizi")
    features, bbox, _ = maps_svc.parse_boundaries(demo_geojson(rng))
    boundary = MapBoundary(
        organization_id=organization_id,
        name="Groupements de la plaine de la Ruzizi (contours fictifs, exemple)",
        source="Démonstration Trasséo : contours inventés, à remplacer par les limites COD-AB",
        features=features,
        feature_count=len(features),
        bbox=bbox,
        created_by=author_id,
    )
    form = CollectionForm(
        organization_id=organization_id,
        project_id=project_id,
        title="Évaluation des sites d'accueil des familles déplacées",
        description="Visite de chaque site : capacité, état, risque d'expulsion, accès à l'eau.",
        status="published",
        fields=[
            {"key": "site", "label": "Nom du site", "type": "text", "required": True},
            {"key": "gps", "label": "Position du site", "type": "geopoint", "required": True},
            {"key": "menages", "label": "Ménages accueillis", "type": "integer", "min": 0},
            {"key": "etat", "label": "État du site", "type": "select", "options": STATES},
            {
                "key": "risque",
                "label": "Risque d'expulsion",
                "type": "select",
                "options": RISKS,
            },
            {"key": "eau", "label": "Point d'eau fonctionnel", "type": "yesno"},
        ],
        created_by=author_id,
    )
    session.add_all([boundary, form])
    await session.flush()

    zones = maps_svc.zones_of(features)
    # Risque plus élevé au nord de la plaine (zone de tensions), plus faible près d'Uvira.
    pressure = {z.name: rng.random() * 0.6 + (0.4 if n < 8 else 0.0) for n, z in enumerate(zones)}
    number = 0
    for zone in zones:
        w, s, e, n = zone.bbox
        for _ in range(rng.randint(2, 9)):
            for _try in range(30):
                lon, lat = rng.uniform(w, e), rng.uniform(s, n)
                if zone.contains(lon, lat):
                    break
            p = pressure[zone.name]
            risk = rng.choices(RISKS, weights=[1.2 - p, 0.8, 0.2 + 1.6 * p])[0]
            state = rng.choices(STATES, weights=[1.0 - p * 0.6, 1.0, 0.3 + p])[0]
            number += 1
            day = today - timedelta(days=rng.randint(3, 120))
            session.add(
                FormSubmission(
                    organization_id=organization_id,
                    project_id=project_id,
                    form_id=form.id,
                    answers={
                        "site": f"Site {zone.name} {number:02d}",
                        "gps": {"latitude": round(lat, 5), "longitude": round(lon, 5)},
                        "menages": rng.randint(15, 260),
                        "etat": state,
                        "risque": risk,
                        "eau": rng.random() > 0.35 + p * 0.3,
                    },
                    location=zone.name,
                    collected_at=datetime(day.year, day.month, day.day, 11, tzinfo=UTC),
                    submitted_by=collectors[number % len(collectors)],
                    review_status="validated",
                )
            )
    session.add(
        ProjectMap(
            organization_id=organization_id,
            project_id=project_id,
            title="Sites d'accueil : risque d'expulsion et état des sites",
            description=(
                "Zones : part des sites à risque d'expulsion élevé. Points : un site, coloré "
                "selon son état. Contours des zones fictifs (démonstration)."
            ),
            config={
                "boundary_id": str(boundary.id),
                "zones": {
                    "title": "Sites à risque d'expulsion élevé",
                    "form_id": str(form.id),
                    "join": "position",
                    "position_key": "gps",
                    "measure": "percent",
                    "value_key": "risque",
                    "value_option": "Élevé",
                    "classes": 4,
                    "breaks": [20, 40, 60],
                },
                "points": [
                    {
                        "title": "État des sites",
                        "form_id": str(form.id),
                        "position_key": "gps",
                        "category_key": "etat",
                    }
                ],
                "filters": [
                    {"form_id": str(form.id), "key": "risque"},
                    {"form_id": str(form.id), "key": "eau"},
                ],
                "min_count": 2,
                "precision": "100m",
            },
            created_by=author_id,
        )
    )

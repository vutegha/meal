"""Conversion d'unités pour additionner un indicateur commun suivi en unités différentes
(tonnes et kilogrammes, mètres cubes et litres…). Les monnaies ne se convertissent pas ici :
chaque projet a ses propres taux."""

import unicodedata
from decimal import Decimal

# Unité normalisée -> (famille, facteur vers l'unité de base de la famille).
UNITS: dict[str, tuple[str, Decimal]] = {
    "g": ("masse", Decimal("0.001")),
    "kg": ("masse", Decimal(1)),
    "kilogramme": ("masse", Decimal(1)),
    "kilogrammes": ("masse", Decimal(1)),
    "t": ("masse", Decimal(1000)),
    "tm": ("masse", Decimal(1000)),
    "tonne": ("masse", Decimal(1000)),
    "tonnes": ("masse", Decimal(1000)),
    "l": ("volume", Decimal(1)),
    "litre": ("volume", Decimal(1)),
    "litres": ("volume", Decimal(1)),
    "m3": ("volume", Decimal(1000)),
    "m³": ("volume", Decimal(1000)),
    "m": ("longueur", Decimal(1)),
    "metre": ("longueur", Decimal(1)),
    "metres": ("longueur", Decimal(1)),
    "km": ("longueur", Decimal(1000)),
    "m2": ("surface", Decimal(1)),
    "m²": ("surface", Decimal(1)),
    "ha": ("surface", Decimal(10000)),
    "hectare": ("surface", Decimal(10000)),
    "hectares": ("surface", Decimal(10000)),
}


def normalize(unit: str) -> str:
    raw = unicodedata.normalize("NFKD", unit.strip().casefold())
    text = "".join(c for c in raw if not unicodedata.combining(c) or c == "³" or c == "²")
    return " ".join(text.replace(".", "").split())


def family(unit: str) -> tuple[str, Decimal] | None:
    return UNITS.get(normalize(unit))


def group_key(unit: str) -> str:
    """Clé de regroupement : la famille quand l'unité se convertit, sinon l'unité elle-même."""
    known = family(unit)
    return f"~{known[0]}" if known else normalize(unit)


def factor(source: str, target: str) -> Decimal:
    """Facteur pour exprimer une valeur `source` dans l'unité `target` (1 si identiques)."""
    a, b = family(source), family(target)
    if a is None or b is None or a[0] != b[0]:
        return Decimal(1)
    return a[1] / b[1]

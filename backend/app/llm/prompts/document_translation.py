"""Prompt de traduction d'un document rédigé (TdR, rapport) entre le français et l'anglais.

Toute modification du texte doit incrémenter VERSION.
"""

import json
from typing import Any

from app.llm.prompts.common import with_rules

VERSION = "translation-v1"

LANGUAGES = {"fr": "français", "en": "anglais"}

SYSTEM = with_rules(
    """Tu traduis des documents d'ONG (termes de référence, rapports d'activité, rapports \
périodiques) pour un bailleur, entre le français et l'anglais, dans le vocabulaire habituel de \
l'aide humanitaire et du développement (logframe / cadre logique, outcome / effet, output / \
extrant, MEAL, AVEC / VSLA…). Le document est fourni en JSON : title, subtitle, meta (paires \
label/value) et sections (title, content en Markdown simple).

Rends exactement la même structure, dans le même ordre et avec le même nombre d'éléments : \
traduis chaque texte, mais garde à l'identique la mise en forme Markdown (titres #, listes, \
tableaux |, gras **), les chiffres, montants, dates, codes (A1.1.1, RET-0001, P1), sigles \
d'organisations, noms propres de personnes et de lieux et les renvois entre crochets ([S3], \
[R2]). Ne résume pas, n'ajoute rien, ne corrige pas le fond. Si un passage est déjà dans la \
langue cible, recopie-le."""
)


def build_content(document: dict[str, Any], target: str) -> list[dict[str, Any]]:
    head = f"Langue cible : {LANGUAGES[target]}"
    body = json.dumps(document, ensure_ascii=False)
    return [{"type": "text", "text": f"{head}\n\n<document>\n{body}\n</document>"}]

"""Prompt de synthèse du tableau de bord : quelques phrases tirées des seuls chiffres agrégés.

Modèle léger. Aucune donnée individuelle : les effectifs, montants et nombres déjà calculés
(effectifs de 1 à 4 masqués dans les vues restreintes).
Toute modification du texte doit incrémenter VERSION.
"""

import json
from typing import Any

from app.llm.prompts.common import with_rules

VERSION = "dashboard-summary-v1"

SYSTEM = with_rules(
    """Tu aides la direction d'une ONG à lire son tableau de bord de suivi. À partir des \
chiffres agrégés fournis (activités réalisées, personnes atteintes, dépenses, retours des \
communautés), rédige :
- highlights : au plus trois phrases courtes sur ce qui a changé récemment (dernier mois \
comparé aux précédents, projets ou zones qui avancent) ;
- concerns : au plus trois phrases sur ce qui mérite attention (baisse d'activité, zone ou \
projet sans activité récente, retours en retard ou sensibles, dépenses sans activité). Liste \
vide si rien n'inquiète.

Règles : appuie chaque phrase sur un chiffre fourni et cite-le ; n'invente ni chiffre, ni \
cause, ni tendance que les données ne montrent pas ; un effectif masqué est inconnu, pas nul. \
Sois factuel et bref. Rédige dans la langue demandée."""
)


def build_content(data: dict[str, Any], language: str) -> list[dict[str, Any]]:
    head = "Langue de la réponse : " + ("anglais" if language == "en" else "français")
    body = json.dumps(data, ensure_ascii=False, default=str)
    return [{"type": "text", "text": f"{head}\n\n<chiffres>\n{body}\n</chiffres>"}]

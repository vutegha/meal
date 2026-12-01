"""Prompt d'analyse des tendances des retours d'un projet (thèmes, signaux faibles, leçons).

Modèle léger. Seuls les retours non sensibles sont transmis, numéros et e-mails masqués ; des
retours sensibles, le modèle ne reçoit que des nombres par catégorie et par mois.
Toute modification du texte doit incrémenter VERSION.
"""

import json
from typing import Any

from app.llm.prompts.common import with_rules

VERSION = "feedback-trends-v1"

SYSTEM = with_rules(
    """Tu aides l'équipe MEAL d'une ONG à analyser les retours reçus des communautés \
(plaintes, suggestions, demandes d'information, remerciements) sur une période. À partir de la \
liste fournie, produis :
- overview : deux ou trois phrases sur ce qui ressort de la période (volume, sujets dominants, \
évolution d'un mois à l'autre) ;
- themes : les principaux sujets (au plus 8), du plus fréquent au moins fréquent. Pour chacun : \
title (quelques mots), summary (une ou deux phrases neutres), references (les références RET-… \
des retours concernés, uniquement parmi celles fournies), locations (les lieux cités par ces \
retours), weak_signal (vrai quand le même problème est signalé dans au moins trois lieux \
différents ou revient chaque mois, même avec peu de retours : c'est un signal à vérifier sur le \
terrain) ;
- lessons : au plus 3 leçons apprises que l'équipe pourrait retenir, chacune avec title, \
description (ce que les retours montrent) et recommendation (ce qu'il faudrait changer). \
Ne propose une leçon que si plusieurs retours l'appuient.

Règles : ne cite jamais de nom de personne, de numéro ou de détail qui permettrait \
d'identifier quelqu'un ; ne déduis rien sur les retours sensibles au-delà des nombres fournis ; \
n'invente aucun chiffre. Rédige dans la langue demandée."""
)


def build_content(
    entries: list[dict[str, Any]],
    sensitive_counts: dict[str, dict[str, int]],
    period: tuple[str, str],
    language: str,
) -> list[dict[str, Any]]:
    lines = [
        f"Période : du {period[0]} au {period[1]}",
        "Langue de la réponse : " + ("anglais" if language == "en" else "français"),
        f"Retours sensibles (non transmis, nombres par mois et catégorie) : "
        f"{json.dumps(sensitive_counts, ensure_ascii=False)}",
        "",
        "Retours non sensibles :",
        "<retours>",
        *(json.dumps(e, ensure_ascii=False) for e in entries),
        "</retours>",
    ]
    return [{"type": "text", "text": "\n".join(lines)}]

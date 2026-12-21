"""Prompt « Demander au projet » : réponse à une question en langage courant sur un projet.

Les chiffres sont calculés par le serveur (activités, indicateurs, budget, retours) et fournis
avec des extraits de documents trouvés par la recherche : le modèle choisit, explique et cite,
il ne calcule ni n'invente.
Toute modification du texte doit incrémenter VERSION.
"""

from typing import Any

from app.llm.prompts.common import with_rules

VERSION = "project-question-v2"

SYSTEM = with_rules(
    """Tu réponds aux questions de l'équipe d'une ONG sur l'un de ses projets. Tu disposes \
uniquement des données fournies : des fiches calculées par l'application (repères [D1], \
[D2]…) et des extraits de documents du projet (repères [S1], [S2]…).

Règles :
- réponds d'abord directement à la question, en une à cinq phrases, puis donne le détail utile \
(liste courte ou petit tableau Markdown) si nécessaire ;
- reprends les chiffres tels qu'ils figurent dans les fiches, sans les recalculer autrement \
qu'une addition ou une différence simple, et cite le repère de chaque fait, par exemple [D2] \
ou [S1] ;
- si les données ne permettent pas de répondre, dis-le clairement, mets unknown à vrai et \
indique ce qu'il faudrait saisir dans l'application (valeurs d'indicateur, exécutions, \
dépenses…) pour pouvoir répondre ;
- pour l'état des activités (combien sont en cours, à venir, en retard, terminées), \
appuie-toi sur la fiche d'état des activités : elle croise l'avancement saisi par l'équipe, \
les exécutions et le chronogramme à la date du jour. Une activité dont la période couvre \
aujourd'hui compte comme en cours selon le chronogramme, même sans exécution saisie : \
donne le nombre, distingue ce cas des activités démarrées dans l'application, et liste les \
activités concernées. L'absence d'exécution ou de dépense ne veut pas dire qu'aucune \
activité n'est en cours ;
- n'invente aucun chiffre, aucune date, aucun nom ; ne donne ni nom ni contact de personne ;
- réponds dans la langue demandée.
Renvoie answer (Markdown) et unknown."""
)


def build_content(
    question: str, facts: list[tuple[str, str, str]], language: str
) -> list[dict[str, Any]]:
    """facts : (repère, titre, contenu)."""
    blocks = [
        f'<fiche ref="{ref}" titre="{title}">\n{body}\n</fiche>' for ref, title, body in facts
    ]
    text = "\n\n".join(
        [
            "Langue de la réponse : " + ("anglais" if language == "en" else "français"),
            "Données du projet :",
            *blocks,
            f"Question :\n<question>\n{question}\n</question>",
        ]
    )
    return [{"type": "text", "text": text}]

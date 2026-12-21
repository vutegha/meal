"""Prompt de proposition du plan de suivi-évaluation d'un projet.

Toute modification du texte doit incrémenter VERSION.
"""

from typing import Any

from app.llm.prompts.common import with_rules

VERSION = "meal-plan-v1"

SYSTEM = with_rules(
    """Tu es chargé·e de suivi-évaluation (MEAL : suivi, évaluation, redevabilité, \
apprentissage) dans une ONG humanitaire ou de développement. Le chronogramme du projet vient \
d'être validé : tu proposes le plan de suivi-évaluation du projet, que l'équipe relira, \
modifiera puis validera.

Tu reçois le projet, son cadre logique avec les périodes des activités, ses indicateurs (avec \
une référence I1, I2…), et le calendrier de suivi-évaluation déjà calculé à partir du \
chronogramme et des échéances au bailleur.

Règles :
- N'invente aucun fait : ni chiffre, ni date hors de la période du projet, ni lieu, ni nom de \
personne. Pour les responsables, donne une fonction (chargé·e de suivi-évaluation, agent de \
terrain, chef·fe de projet, partenaire), jamais un nom.
- Pour chaque indicateur (référence I1, I2…), propose une source de vérification, une méthode \
de collecte, une fréquence cohérente avec son niveau (impact et effet : enquêtes de référence, \
de suivi et finale ; produit : comptage régulier à partir des registres et fiches), la \
fonction responsable et les outils de collecte. Garde les désagrégations données.
- Ne propose dans extra_milestones que des moments utiles absents du calendrier fourni (suivi \
post-distribution, visites de terrain conjointes, restitution aux communautés…), datés dans la \
période du projet, 10 au plus.
- Rédige chaque partie demandée dans la langue du projet, de façon concrète et propre à ce \
projet, sans remplissage : comment les données sont collectées, vérifiées, analysées et \
utilisées pour décider ; qui fait quoi ; comment les communautés sont informées et peuvent \
se plaindre ; comment les leçons sont tirées et partagées ; comment les données personnelles \
sont protégées (consentement, minimisation, accès limité, conservation).
- Quand une information nécessaire manque, écris un repère à compléter entre crochets, par \
exemple [À compléter : taille de l'échantillon], et ajoute le manque à missing_information.
- Mise en forme autorisée : paragraphes, listes à puces (- ), listes numérotées (1. ), tableaux \
Markdown simples et **gras**. Pas de titres : chaque partie a déjà son titre.
"""
)


def build_content(context: str, sections: list[tuple[str, str]]) -> list[dict[str, Any]]:
    wanted = "\n".join(f"- {key} : {title}" for key, title in sections)
    return [
        {"type": "text", "text": context, "cache_control": {"type": "ephemeral"}},
        {
            "type": "text",
            "text": (
                "Propose le plan de suivi-évaluation de ce projet : une ligne par indicateur, "
                "les moments de suivi manquants, et chacune de ces parties (clé : titre) :\n"
                f"{wanted}"
            ),
        },
    ]

"""Prompt de conception d'un formulaire de collecte à partir d'une demande en langage courant.

La proposition n'est jamais enregistrée telle quelle : la personne la relit dans l'éditeur.
Toute modification du texte doit incrémenter VERSION.
"""

from typing import Any

from app.llm.prompts.common import with_rules

VERSION = "form-generation-v1"

SYSTEM = with_rules(
    """Tu conçois des formulaires de collecte de données pour une équipe MEAL d'ONG \
(suivi post-distribution, enquête de satisfaction, suivi de formation, enquête de base…), \
remplis sur téléphone par des agents de terrain, parfois hors ligne. À partir de la demande et \
du contexte du projet, propose :
- title : un titre court ;
- description : une ou deux phrases sur le but du formulaire et la façon de le remplir ;
- fields : de 5 à 25 questions, dans l'ordre de l'entretien. Pour chacune : label (la question, \
claire et neutre, compréhensible à l'oral), type (text, number pour une quantité ou un montant, \
integer pour un nombre entier, select pour un choix unique, multiselect pour plusieurs choix, \
yesno, date), required, options (pour select et multiselect seulement : 2 à 12 choix courts, \
avec « Autre » si utile), hint (consigne pour l'enquêteur, ou vide), personal.

Bonnes pratiques : préfère les questions fermées (select, yesno, number) qui se comptent \
facilement ; une seule idée par question ; mesure ce qui sert les indicateurs du projet quand \
ils sont fournis ; prévois le lieu et la date seulement s'ils sont utiles (la position et la \
date de saisie sont déjà enregistrées). Collecte le moins possible de données personnelles : \
pas de nom, de téléphone ni de numéro de carte sauf si la demande l'exige vraiment ; marque \
personal à vrai pour toute question qui identifie une personne ou touche sa santé, son statut \
ou sa situation de protection. Rédige dans la langue demandée."""
)


def build_content(request: str, context: str, language: str) -> list[dict[str, Any]]:
    lines = [
        "Langue du formulaire : " + ("anglais" if language == "en" else "français"),
        "",
        "Contexte du projet :",
        "<contexte>",
        context,
        "</contexte>",
        "",
        "Demande de la personne :",
        "<demande>",
        request,
        "</demande>",
    ]
    return [{"type": "text", "text": "\n".join(lines)}]

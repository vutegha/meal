"""Pseudonymisation légère avant l'envoi d'un texte libre au modèle.

Les notes de terrain et les retours des communautés contiennent parfois un numéro de téléphone
ou une adresse e-mail saisis tels quels. On les remplace par un repère neutre : le modèle n'en a
pas besoin pour classer ou rédiger, et ces données ne quittent pas le serveur.
"""

import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Numéros de 8 chiffres et plus, avec indicatif, espaces, points ou tirets (+243 99 000 0000,
# 0990000000, 00243-81-111-1111). Les montants (« 5 000 FC ») et les années restent.
PHONE = re.compile(r"(?<![\w])(?:\+|00)?\d(?:[\s.\-/]?\d){7,14}(?![\w])")


def pseudonymize(text: str) -> str:
    text = EMAIL.sub("[e-mail]", text)
    return PHONE.sub("[téléphone]", text)

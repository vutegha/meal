"""Mots de passe trop faibles refusés à la création ou au changement (recommandations ANSSI /
NIST 800-63B : longueur, liste des mots de passe les plus courants, pas de suite évidente).
Pas de règle de composition imposée (majuscule, symbole…) : une phrase longue vaut mieux."""

import re
import unicodedata

WEAK_PASSWORD = (
    "Mot de passe trop facile à deviner : évitez les mots courants, les suites (123456, azerty) "
    "et votre nom ; une courte phrase est plus sûre"
)

# Mots de passe et racines parmi les plus utilisés (listes publiques de fuites, français et
# anglais) ; comparés sans accents, sans casse et sans chiffres ni symboles autour.
COMMON = {
    "password", "motdepasse", "azerty", "qwerty", "azertyuiop", "qwertyuiop", "abc", "abcdef",
    "abcdefgh", "admin", "administrateur", "administrator", "welcome", "bienvenue", "bonjour",
    "soleil", "loulou", "doudou", "chouchou", "jetaime", "iloveyou", "monkey", "dragon",
    "football", "baseball", "letmein", "master", "sunshine", "princess", "starwars", "secret",
    "passw0rd", "changeme", "default", "user", "utilisateur", "test", "demo", "trasseo",
    "traceo", "meal", "ong", "projet", "congo", "kinshasa", "goma", "bukavu", "lubumbashi",
    "rdc", "dieu", "jesus", "marie", "nicolas", "camille", "superman", "batman", "pokemon",
    "123456", "1234567", "12345678", "123456789", "1234567890", "000000", "111111", "121212",
    "123123", "654321", "666666", "696969", "987654321", "112233", "147258", "159753",
}  # fmt: skip
SEQUENCES = ("0123456789", "abcdefghijklmnopqrstuvwxyz", "azertyuiop", "qwertyuiop")


def _plain(text: str) -> str:
    raw = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return raw


def is_weak(password: str, *context: str) -> bool:
    plain = _plain(password)
    core = re.sub(r"^[^a-z]+|[^a-z]+$", "", plain) or plain
    if plain in COMMON or core in COMMON:
        return True
    if len(set(plain)) < 4:
        return True
    compact = re.sub(r"[^a-z0-9]", "", plain)
    if any(compact in seq or compact in seq[::-1] for seq in SEQUENCES):
        return True
    for word in context:
        for piece in re.split(r"[^a-z0-9]+", _plain(word)):
            if len(piece) >= 4 and piece in plain and len(plain) - len(piece) < 6:
                return True
    return False


def check(password: str) -> str:
    """Validateur pydantic : refuse un mot de passe trop faible."""
    if is_weak(password):
        raise ValueError(WEAK_PASSWORD)
    return password

"""Double authentification : codes à usage unique et codes de secours.

Un code TOTP n'est accepté qu'une fois : la période acceptée est gardée sur le compte et un code
de la même période (ou d'une plus ancienne) est refusé, même dans les 90 secondes où il reste
valable. Les codes de secours remplacent le téléphone perdu ; chacun ne sert qu'une fois et seule
son empreinte est gardée.
"""

import secrets

from app.core import crypto
from app.core.security import hash_password, verify_password
from app.models import User

RECOVERY_CODES = 10
_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # sans 0/o, 1/l/i : se recopient sans erreur


def _normalize(code: str) -> str:
    return code.strip().lower().replace(" ", "").replace("-", "")


def new_recovery_codes(user: User) -> list[str]:
    """Remplace les codes de secours du compte ; renvoie les nouveaux, montrés une seule fois."""
    codes = ["".join(secrets.choice(_ALPHABET) for _ in range(10)) for _ in range(RECOVERY_CODES)]
    user.totp_recovery_codes = [hash_password(code) for code in codes]
    return [f"{code[:5]}-{code[5:]}" for code in codes]


def accept_totp(user: User, code: str) -> bool:
    """Code de l'application seulement (activation) ; il ne pourra plus resservir."""
    secret = crypto.decrypt(user.totp_secret) if user.totp_secret else None
    if secret is None:
        return False
    step = crypto.totp_step(secret, code)
    if step is None or (user.totp_last_step is not None and step <= user.totp_last_step):
        return False
    user.totp_last_step = step
    return True


def verify(user: User, code: str | None) -> bool:
    """Code de l'application ou code de secours ; un code accepté est consommé."""
    if not code:
        return False
    if accept_totp(user, code):
        return True
    wanted = _normalize(code)
    if len(wanted) != 10:
        return False
    for stored in user.totp_recovery_codes or []:
        if verify_password(wanted, stored):
            user.totp_recovery_codes = [c for c in user.totp_recovery_codes if c != stored]
            return True
    return False

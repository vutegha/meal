"""Double authentification : application (TOTP), code par e-mail, clés d'accès, codes de secours.

Trois méthodes, au choix de la personne dans Mon compte, cumulables :
- l'application d'authentification (code TOTP) ;
- le code à 6 chiffres envoyé par e-mail une fois le mot de passe accepté ;
- la clé d'accès (passkey, voir services/passkeys.py), créée sur l'ordinateur ou le téléphone.

Un code TOTP n'est accepté qu'une fois : la période acceptée est gardée sur le compte et un code
de la même période (ou d'une plus ancienne) est refusé, même dans les 90 secondes où il reste
valable. Les codes de secours remplacent le téléphone perdu ; chacun ne sert qu'une fois et seule
son empreinte est gardée.
"""

import hmac
import secrets
from datetime import UTC, datetime, timedelta
from enum import Enum

from app import i18n
from app.core import crypto
from app.core.config import get_settings
from app.core.security import hash_password, verify_password
from app.i18n import tr
from app.models import User
from app.services import mailer, ratelimit

RECOVERY_CODES = 10
_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # sans 0/o, 1/l/i : se recopient sans erreur


def _normalize(code: str) -> str:
    return code.strip().lower().replace(" ", "").replace("-", "")


def enabled(user: User) -> bool:
    """La double authentification est active : au moins une méthode."""
    return bool(user.totp_enabled_at or user.email_otp_enabled_at or user.has_passkeys)


def methods(user: User) -> list[str]:
    """Méthodes actives, dans l'ordre où l'interface les propose."""
    found = []
    if user.email_otp_enabled_at:
        found.append("email")
    if user.totp_enabled_at and user.totp_secret:
        found.append("totp")
    if user.has_passkeys:
        found.append("passkey")
    return found


def asks_code(user: User) -> bool:
    """Un code (application, e-mail ou secours) peut être demandé pour confirmer un geste."""
    return bool(user.totp_enabled_at or user.email_otp_enabled_at)


def ensure_recovery_codes(user: User) -> list[str]:
    """Première méthode activée : remet les codes de secours ; sinon garde les existants."""
    return [] if user.totp_recovery_codes else new_recovery_codes(user)


def reset_all(user: User) -> None:
    """Retire toutes les méthodes (compte effacé, remise à zéro par le back-office). Les clés
    d'accès elles-mêmes sont supprimées par l'appelant."""
    user.totp_secret = None
    user.totp_enabled_at = None
    user.totp_last_step = None
    user.totp_recovery_codes = []
    user.email_otp_enabled_at = None
    clear_email_code(user)
    user.has_passkeys = False


def drop_recovery_codes_if_unused(user: User) -> None:
    """Dernière méthode retirée : les codes de secours ne servent plus à rien."""
    if not enabled(user):
        user.totp_recovery_codes = []


# --- Code par e-mail --------------------------------------------------------------------------

EMAIL_CODE_MINUTES = 10
EMAIL_CODE_ATTEMPTS = 5
EMAIL_RESEND_SECONDS = 60


class EmailSend(Enum):
    SENT = "sent"
    TOO_SOON = "too_soon"  # un code vient de partir : il reste valable
    UNAVAILABLE = "unavailable"  # pas de serveur SMTP, ou envoi en échec
    LIMITED = "limited"  # trop d'envois en peu de temps


EMAIL_SENDS_PER_WINDOW = 5


def _email_hash(user: User, code: str) -> str:
    return crypto.blind_index(f"email-otp:{user.id}:{code}")


def clear_email_code(user: User) -> None:
    user.email_otp_hash = None
    user.email_otp_expires_at = None
    user.email_otp_attempts = 0


async def send_email_code(user: User, *, purpose: str = "login") -> EmailSend:
    """Envoie un nouveau code à 6 chiffres (le précédent ne vaut plus). `purpose` : « login »
    (connexion) ou « confirm » (confirmer un geste, activer la méthode)."""
    if not mailer.enabled():
        return EmailSend.UNAVAILABLE
    now = datetime.now(UTC)
    if (
        user.email_otp_sent_at
        and user.email_otp_hash
        and now - user.email_otp_sent_at < timedelta(seconds=EMAIL_RESEND_SECONDS)
    ):
        return EmailSend.TOO_SOON
    key = f"email-code:{user.id}"
    if await ratelimit.failures(key) >= EMAIL_SENDS_PER_WINDOW:
        return EmailSend.LIMITED
    await ratelimit.add_failure(key)
    code = f"{secrets.randbelow(1_000_000):06d}"
    user.email_otp_hash = _email_hash(user, code)
    user.email_otp_expires_at = now + timedelta(minutes=EMAIL_CODE_MINUTES)
    user.email_otp_sent_at = now
    user.email_otp_attempts = 0
    language = i18n.resolve(user.language)
    app = get_settings().app_name
    intro = (
        tr("Voici votre code pour vous connecter à {app} :", language, app=app)
        if purpose == "login"
        else tr("Voici votre code de vérification {app} :", language, app=app)
    )
    sent = await mailer.send(
        user.email,
        tr("{app} : votre code de vérification {code}", language, app=app, code=code),
        tr(
            "Bonjour {name},\n\n{intro}\n\n{code}\n\nIl est valable {minutes} minutes et ne sert "
            "qu'une fois. Ne le communiquez à personne : l'équipe de {app} ne vous le demandera "
            "jamais.\n\nSi vous n'êtes pas à l'origine de cette demande, changez votre mot de "
            "passe dès que possible : quelqu'un d'autre le connaît.",
            language,
            name=user.full_name,
            intro=intro,
            code=code,
            minutes=EMAIL_CODE_MINUTES,
            app=app,
        ),
    )
    if not sent:
        clear_email_code(user)
        user.email_otp_sent_at = None
        return EmailSend.UNAVAILABLE
    return EmailSend.SENT


def accept_email_code(user: User, code: str) -> bool:
    """Code reçu par e-mail : valable 10 minutes, 5 essais, une seule fois."""
    wanted = code.strip().replace(" ", "")
    if not (user.email_otp_hash and user.email_otp_expires_at) or len(wanted) != 6:
        return False
    if user.email_otp_expires_at < datetime.now(UTC):
        clear_email_code(user)
        return False
    user.email_otp_attempts += 1
    if not hmac.compare_digest(_email_hash(user, wanted), user.email_otp_hash):
        if user.email_otp_attempts >= EMAIL_CODE_ATTEMPTS:
            clear_email_code(user)
        return False
    clear_email_code(user)
    return True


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
    """Code de l'application, code reçu par e-mail ou code de secours ; un code accepté est
    consommé."""
    if not code:
        return False
    if user.totp_enabled_at and accept_totp(user, code):
        return True
    if accept_email_code(user, code):
        return True
    return accept_recovery(user, code)


def accept_recovery(user: User, code: str) -> bool:
    """Code de secours : consommé une fois accepté."""
    wanted = _normalize(code)
    if len(wanted) != 10:
        return False
    for stored in user.totp_recovery_codes or []:
        if verify_password(wanted, stored):
            user.totp_recovery_codes = [c for c in user.totp_recovery_codes if c != stored]
            return True
    return False

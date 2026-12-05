"""Validation de l'adresse e-mail à l'inscription.

Le compte créé depuis la page d'inscription reste inactif pour la connexion tant que la personne
n'a pas ouvert le lien reçu par e-mail. Le lien est un jeton signé (clé SECRET_KEY) qui porte
l'identifiant du compte et l'adresse : il ne vaut plus rien si l'adresse change. Le premier
clic confirme l'adresse et ouvre une session ; les suivants renvoient vers la connexion.

EMAIL_VERIFICATION : "auto" (exigée dès qu'un serveur SMTP est configuré), "required", "off".
"""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import jwt

from app import i18n
from app.core.config import get_settings
from app.core.security import ALGORITHM
from app.i18n import tr
from app.models import User
from app.services import mailer

PURPOSE = "verify_email"


def required() -> bool:
    mode = get_settings().email_verification.strip().lower()
    if mode == "off" or get_settings().demo_mode:
        return False
    if mode == "required":
        return True
    return mailer.enabled()


def is_verified(user: User) -> bool:
    return user.email_verified_at is not None


def make_token(user: User) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user.id),
        "type": PURPOSE,
        "email": user.email,
        "iat": now,
        "exp": now + timedelta(hours=settings.email_verification_hours),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def read_token(token: str) -> tuple[UUID, str] | None:
    """(identifiant du compte, adresse) du lien, ou None s'il est faux ou expiré."""
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=[ALGORITHM])
        if payload.get("type") != PURPOSE:
            return None
        return UUID(payload["sub"]), str(payload["email"])
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        return None


def link(token: str) -> str:
    return f"{get_settings().public_url.rstrip('/')}/verify-email?token={token}"


async def send(user: User) -> bool:
    settings = get_settings()
    language = i18n.resolve(user.language)
    return await mailer.send(
        user.email,
        tr("{app} : confirmez votre adresse e-mail", language, app=settings.app_name),
        tr(
            "Bonjour {name},\n\nMerci d'avoir créé votre compte {app}. Pour l'activer, confirmez "
            "votre adresse e-mail en ouvrant ce lien (valable {hours} heures) :\n{link}\n\n"
            "Tant que l'adresse n'est pas confirmée, la connexion reste fermée.\n\nSi vous "
            "n'avez pas créé de compte, ignorez ce message.\n\nL'équipe {app}",
            language,
            name=user.full_name,
            app=settings.app_name,
            hours=settings.email_verification_hours,
            link=link(make_token(user)),
        ),
    )

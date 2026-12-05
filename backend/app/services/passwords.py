"""Changement et réinitialisation des mots de passe."""

import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import token_hash
from app.core.security import hash_password
from app.models import PasswordReset, User
from app.services import sessions


async def set_password(
    session: AsyncSession, user: User, password: str, keep_session: UUID | None = None
) -> None:
    """Nouveau mot de passe : les autres sessions sont fermées, les liens en attente annulés."""
    user.password_hash = hash_password(password)
    user.must_change_password = False
    user.password_changed_at = datetime.now(UTC)
    await sessions.revoke_all(session, user.id, keep=keep_session)
    await session.execute(
        update(PasswordReset)
        .where(PasswordReset.user_id == user.id, PasswordReset.used_at.is_(None))
        .values(used_at=datetime.now(UTC))
    )


INVITATION_DAYS = 7


async def create_reset(
    session: AsyncSession, user: User, created_by: UUID | None, hours: int | None = None
) -> tuple[str, datetime]:
    token = secrets.token_urlsafe(32)
    expires = datetime.now(UTC) + timedelta(hours=hours or get_settings().password_reset_hours)
    session.add(
        PasswordReset(
            user_id=user.id, token_hash=token_hash(token), expires_at=expires, created_by=created_by
        )
    )
    await session.flush()
    return token, expires


async def use_reset(session: AsyncSession, token: str) -> User | None:
    reset = await session.scalar(
        select(PasswordReset).where(PasswordReset.token_hash == token_hash(token)).with_for_update()
    )
    if reset is None or reset.used_at is not None or reset.expires_at <= datetime.now(UTC):
        return None
    reset.used_at = datetime.now(UTC)
    return await session.get(User, reset.user_id)


def reset_path(token: str) -> str:
    return f"/reset-password?token={token}"


async def notify_changed(user: User) -> bool:
    """Prévient la personne que son mot de passe vient de changer : si ce n'est pas elle, elle
    le sait tout de suite et peut réagir (mot de passe oublié, administrateur)."""
    from app import i18n
    from app.i18n import tr
    from app.services import mailer

    settings = get_settings()
    language = i18n.resolve(user.language)
    return await mailer.send(
        user.email,
        tr("{app} : votre mot de passe a été modifié", language, app=settings.app_name),
        tr(
            "Bonjour {name},\n\nLe mot de passe de votre compte {app} ({email}) vient d'être "
            "modifié. Les autres appareils connectés ont été déconnectés.\n\nSi vous n'êtes pas "
            "à l'origine de ce changement, choisissez tout de suite un nouveau mot de passe avec "
            "« Mot de passe oublié » :\n{link}\npuis prévenez l'administrateur de votre espace."
            "\n\nL'équipe {app}",
            language,
            name=user.full_name,
            app=settings.app_name,
            email=user.email,
            link=settings.public_url.rstrip("/") + "/forgot-password",
        ),
    )

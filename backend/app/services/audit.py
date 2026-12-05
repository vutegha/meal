from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog, PlatformAuditLog


def record(
    session: AsyncSession,
    *,
    organization_id: UUID,
    actor_id: UUID | None,
    action: str,
    entity_type: str,
    entity_id: UUID | None = None,
    data: dict[str, Any] | None = None,
) -> None:
    """Ajoute une entrée d'audit dans la transaction en cours (validée avec elle)."""
    session.add(
        AuditLog(
            organization_id=organization_id,
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            data=data or {},
        )
    )


async def login(
    session: AsyncSession, user_id: UUID, user_agent: str = "", method: str = "password"
) -> None:
    """Inscrit une connexion au journal de chaque organisation dont la personne est membre,
    avec la méthode utilisée (password, password+totp, password+email, password+recovery,
    passkey)."""
    data: dict[str, Any] = {"method": method}
    if user_agent:
        data["agent"] = user_agent[:80]
    await account(session, user_id, "auth.login", data)


async def account(
    session: AsyncSession, user_id: UUID, action: str, data: dict[str, Any] | None = None
) -> None:
    """Geste sur son propre compte (connexion, double authentification), inscrit au journal de
    chaque organisation dont la personne est membre, sous le cloisonnement de chacune (RLS)."""
    from app.core.db import bind_org
    from app.models import Membership

    orgs = list(
        await session.scalars(
            select(Membership.organization_id).where(Membership.user_id == user_id)
        )
    )
    for org_id in orgs:
        await bind_org(session, org_id)
        record(
            session,
            organization_id=org_id,
            actor_id=user_id,
            action=action,
            entity_type="user",
            entity_id=user_id,
            data=data,
        )
        await session.flush()


def platform(
    session: AsyncSession,
    *,
    actor_id: UUID | None,
    action: str,
    entity_type: str,
    entity_id: UUID | None = None,
    organization_id: UUID | None = None,
    data: dict[str, Any] | None = None,
) -> None:
    """Inscrit un geste du back-office au journal de la plateforme (validé avec la transaction).
    Les notes internes de l'équipe vont ici, jamais dans le journal de l'organisation."""
    session.add(
        PlatformAuditLog(
            actor_id=actor_id,
            organization_id=organization_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            data=data or {},
        )
    )


# Une même consultation répétée (actualisation de la page) n'est inscrite qu'une fois par période.
ACCESS_WINDOW = timedelta(minutes=15)


async def record_access(
    session: AsyncSession,
    *,
    organization_id: UUID,
    actor_id: UUID | None,
    action: str,
    entity_type: str,
    entity_id: UUID,
    data: dict[str, Any] | None = None,
) -> None:
    """Inscrit la consultation de données personnelles (plainte sensible, contact, échanges,
    photo originale), sauf si la même personne a vu la même chose il y a moins de 15 minutes.
    """
    data = data or {}
    seen = await session.scalar(
        select(AuditLog.id)
        .where(
            AuditLog.organization_id == organization_id,
            AuditLog.actor_id == actor_id,
            AuditLog.action == action,
            AuditLog.entity_id == entity_id,
            AuditLog.data == data,
            AuditLog.created_at >= datetime.now(UTC) - ACCESS_WINDOW,
        )
        .limit(1)
    )
    if seen is None:
        record(
            session,
            organization_id=organization_id,
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            data=data,
        )

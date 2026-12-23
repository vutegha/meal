"""Discussion de groupe de l'organisation (sans IA).

Tous les membres lisent ; tous écrivent sauf le lecteur, comme pour les tâches et commentaires.
Un membre cité avec « @ » reçoit la notification urgente `chat_mention`, qui dit qui l'a cité
mais ne reprend jamais le texte du message : il peut parler de n'importe quoi et serait sinon
copié dans un e-mail ou un message WhatsApp, hors de portée d'un effacement.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ChatMessage, ChatRead, Membership, Notification, Role, User
from app.services import notifications as notes

MENTION = "chat_mention"


async def people(session: AsyncSession, org_id: UUID) -> list[tuple[UUID, str, Role]]:
    """Membres que l'on peut citer, par ordre alphabétique."""
    rows = await session.execute(
        select(User.id, User.full_name, Membership.role)
        .join(Membership, Membership.user_id == User.id)
        .where(
            Membership.organization_id == org_id,
            Membership.suspended_at.is_(None),
            User.is_active.is_(True),
        )
        .order_by(User.full_name)
    )
    return [(uid, name, role) for uid, name, role in rows.all()]


async def last_read_at(session: AsyncSession, member: Membership) -> datetime:
    """Dernier message lu ; à défaut l'arrivée dans l'espace : un nouveau membre voit l'historique
    sans que tout lui soit compté comme non lu."""
    read = await session.scalar(
        select(ChatRead.last_read_at).where(
            ChatRead.organization_id == member.organization_id, ChatRead.user_id == member.user_id
        )
    )
    return read or member.created_at


async def unread_count(session: AsyncSession, member: Membership) -> int:
    since = await last_read_at(session, member)
    return (
        await session.scalar(
            select(func.count(ChatMessage.id)).where(
                ChatMessage.organization_id == member.organization_id,
                ChatMessage.created_at > since,
                # Auteur parti (NULL) : le message compte aussi.
                or_(ChatMessage.author_id.is_(None), ChatMessage.author_id != member.user_id),
            )
        )
        or 0
    )


async def mark_read(session: AsyncSession, member: Membership, until: datetime) -> None:
    """Avance le repère de lecture (jamais en arrière) et marque lues les citations jusque-là."""
    statement = insert(ChatRead).values(
        organization_id=member.organization_id, user_id=member.user_id, last_read_at=until
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=["organization_id", "user_id"],
            set_={
                "last_read_at": func.greatest(
                    ChatRead.last_read_at, statement.excluded.last_read_at
                )
            },
        )
    )
    await session.execute(
        update(Notification)
        .where(
            Notification.organization_id == member.organization_id,
            Notification.user_id == member.user_id,
            Notification.kind == MENTION,
            Notification.read_at.is_(None),
            Notification.created_at <= until,
        )
        .values(read_at=datetime.now(UTC))
    )


async def notify_mentions(
    session: AsyncSession, message: ChatMessage, author_name: str, mentioned: set[UUID]
) -> int:
    recipients = mentioned - {message.author_id}
    return await notes.notify(
        session,
        organization_id=message.organization_id,
        user_ids=[uid for uid in recipients if uid is not None],
        kind=MENTION,
        data={"person": author_name},
        dedup_key=f"{MENTION}:{message.id}",
        entity_id=message.id,
    )

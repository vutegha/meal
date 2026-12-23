"""Discussion de groupe de l'organisation : une conversation commune à tous les membres.

L'écran ouvert redemande la dernière page toutes les quelques secondes : cela suffit à une équipe,
traverse tout proxy et reprend seul après une coupure de réseau.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, func, select, tuple_
from sqlalchemy.dialects.postgresql import insert

from app.api.deps import AnyMember, OrgAdmin, SessionDep, plan_feature, require_membership
from app.models import (
    ChatBlock,
    ChatMessage,
    ChatReport,
    Membership,
    Organization,
    Role,
    User,
)
from app.schemas.chat import (
    ChatBlockedOut,
    ChatMessageIn,
    ChatMessageOut,
    ChatPage,
    ChatReadIn,
    ChatReportIn,
    ChatReportOut,
)
from app.schemas.notification import UnreadCount
from app.schemas.task import PersonOut
from app.services import audit
from app.services import chat as svc
from app.services import tasks as tasks_svc
from app.services.projects import not_found

# Un compte individuel n'a personne avec qui discuter.
router = APIRouter(
    prefix="/orgs/{org_id}/chat", tags=["discussion"], dependencies=[plan_feature("team")]
)

Writer = Annotated[Membership, Depends(require_membership(*tasks_svc.WRITER_ROLES))]


def _out(
    message: ChatMessage, author_name: str | None, member: Membership, reported: bool = False
) -> ChatMessageOut:
    return ChatMessageOut(
        id=message.id,
        author_id=message.author_id,
        author_name=author_name,
        body=message.body,
        created_at=message.created_at,
        can_delete=message.author_id == member.user_id or member.role == Role.ADMIN,
        reported=reported,
    )


async def _message(session: SessionDep, org_id: UUID, message_id: UUID) -> ChatMessage:
    message = await session.scalar(
        select(ChatMessage).where(
            ChatMessage.id == message_id, ChatMessage.organization_id == org_id
        )
    )
    if message is None:
        raise not_found("Message")
    return message


@router.get("/people", response_model=list[PersonOut])
async def list_people(org_id: UUID, _: AnyMember, session: SessionDep) -> list[PersonOut]:
    """Membres que l'on peut citer avec « @ »."""
    return [
        PersonOut(user_id=uid, full_name=name, role=role.value)
        for uid, name, role in await svc.people(session, org_id)
    ]


@router.get("/messages", response_model=ChatPage)
async def list_messages(
    org_id: UUID,
    member: AnyMember,
    session: SessionDep,
    before: Annotated[UUID | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> ChatPage:
    """Les derniers messages, ou ceux qui précèdent le message `before`."""
    query = (
        select(ChatMessage, User.full_name, ChatReport.id)
        .outerjoin(User, User.id == ChatMessage.author_id)
        .outerjoin(
            ChatReport,
            (ChatReport.message_id == ChatMessage.id) & (ChatReport.reporter_id == member.user_id),
        )
        .where(ChatMessage.organization_id == org_id, svc.visible_to(member))
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .limit(limit + 1)
    )
    if before is not None:
        cursor = await _message(session, org_id, before)
        query = query.where(
            tuple_(ChatMessage.created_at, ChatMessage.id) < (cursor.created_at, cursor.id)
        )
    rows = (await session.execute(query)).all()
    return ChatPage(
        items=[
            _out(m, name, member, report is not None) for m, name, report in reversed(rows[:limit])
        ],
        has_more=len(rows) > limit,
        last_read_at=await svc.last_read_at(session, member),
        retention_months=await session.scalar(
            select(Organization.chat_retention_months).where(Organization.id == org_id)
        )
        or 0,
    )


@router.post("/messages", response_model=ChatMessageOut, status_code=status.HTTP_201_CREATED)
async def post_message(
    org_id: UUID, body: ChatMessageIn, member: Writer, session: SessionDep
) -> ChatMessageOut:
    """Publie un message ; les membres cités avec « @ » sont prévenus."""
    mentioned = set(body.mention_ids)
    if mentioned and not mentioned <= {uid for uid, _, _ in await svc.people(session, org_id)}:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Cette personne ne fait pas partie de l'organisation",
        )
    message = ChatMessage(organization_id=org_id, author_id=member.user_id, body=body.body)
    session.add(message)
    await session.flush()
    name = await session.scalar(select(User.full_name).where(User.id == member.user_id)) or ""
    notified = await svc.notify_mentions(session, message, name, mentioned)
    await session.commit()
    await session.refresh(message)
    if notified:
        await tasks_svc.send_alerts_soon()
    await tasks_svc.push_chat_soon(message.id)
    return _out(message, name, member)


@router.delete("/messages/{message_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_message(
    org_id: UUID, message_id: UUID, member: AnyMember, session: SessionDep
) -> None:
    message = await _message(session, org_id, message_id)
    if message.author_id != member.user_id:
        if member.role != Role.ADMIN:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Seuls l'auteur d'un message et l'administrateur le suppriment",
            )
        # Modération : le journal dit qui a retiré le message de qui, sans en garder le texte.
        audit.record(
            session,
            organization_id=org_id,
            actor_id=member.user_id,
            action="chat.message_deleted",
            entity_type="chat_message",
            entity_id=message.id,
            data={"author_id": str(message.author_id) if message.author_id else None},
        )
    # La citation n'a plus d'objet : ni rappel, ni e-mail en attente.
    await svc.forget_alerts(session, message, svc.MENTION, svc.REPORTED)
    await session.delete(message)
    await session.commit()


@router.get("/unread", response_model=UnreadCount)
async def unread_count(org_id: UUID, member: AnyMember, session: SessionDep) -> UnreadCount:
    """Messages non lus, pour la pastille du menu (requête légère, interrogée régulièrement)."""
    return UnreadCount(unread=await svc.unread_count(session, member))


@router.post("/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_read(org_id: UUID, body: ChatReadIn, member: AnyMember, session: SessionDep) -> None:
    """La personne a lu jusqu'à ce message."""
    message = await _message(session, org_id, body.message_id)
    await svc.mark_read(session, member, message.created_at)
    await session.commit()


# --- Signaler et bloquer ----------------------------------------------------------------------


@router.post("/messages/{message_id}/report", status_code=status.HTTP_204_NO_CONTENT)
async def report_message(
    org_id: UUID, message_id: UUID, body: ChatReportIn, member: AnyMember, session: SessionDep
) -> None:
    """Signale un message aux administrateurs de l'espace, prévenus sans attendre."""
    message = await _message(session, org_id, message_id)
    if message.author_id == member.user_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Vous êtes l'auteur de ce message")
    await svc.report(session, message, member.user_id, body.reason)
    await session.commit()
    await tasks_svc.send_alerts_soon()


@router.get("/reports", response_model=list[ChatReportOut])
async def list_reports(org_id: UUID, admin: OrgAdmin, session: SessionDep) -> list[ChatReportOut]:
    """Messages signalés à examiner. Qui les a signalés n'est pas dit."""
    rows = await session.execute(
        select(
            ChatMessage,
            User.full_name,
            func.array_agg(ChatReport.reason),
            func.min(ChatReport.created_at),
        )
        .join(ChatReport, ChatReport.message_id == ChatMessage.id)
        .outerjoin(User, User.id == ChatMessage.author_id)
        .where(ChatMessage.organization_id == org_id)
        .group_by(ChatMessage.id, User.full_name)
        .order_by(func.min(ChatReport.created_at))
        .limit(50)
    )
    return [
        ChatReportOut(message=_out(m, name, admin), reasons=reasons, reported_at=at)
        for m, name, reasons, at in rows.all()
    ]


@router.post("/messages/{message_id}/reports/dismiss", status_code=status.HTTP_204_NO_CONTENT)
async def dismiss_reports(
    org_id: UUID, message_id: UUID, admin: OrgAdmin, session: SessionDep
) -> None:
    """L'administrateur garde le message : ses signalements sont clos."""
    message = await _message(session, org_id, message_id)
    await session.execute(delete(ChatReport).where(ChatReport.message_id == message.id))
    await svc.forget_alerts(session, message, svc.REPORTED)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="chat.report_dismissed",
        entity_type="chat_message",
        entity_id=message.id,
        data={"author_id": str(message.author_id) if message.author_id else None},
    )
    await session.commit()


@router.get("/blocks", response_model=list[ChatBlockedOut])
async def list_blocks(org_id: UUID, member: AnyMember, session: SessionDep) -> list[ChatBlockedOut]:
    """Personnes dont on ne voit plus les messages."""
    rows = await session.execute(
        select(User.id, User.full_name)
        .join(ChatBlock, ChatBlock.blocked_id == User.id)
        .where(ChatBlock.organization_id == org_id, ChatBlock.user_id == member.user_id)
        .order_by(User.full_name)
    )
    return [ChatBlockedOut(user_id=uid, full_name=name) for uid, name in rows.all()]


@router.put("/blocks/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def block_person(org_id: UUID, user_id: UUID, member: AnyMember, session: SessionDep) -> None:
    """Ne plus voir les messages de cette personne ; elle n'en est pas informée."""
    if user_id == member.user_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Vous ne pouvez pas vous bloquer vous-même")
    if user_id not in {uid for uid, _, _ in await svc.people(session, org_id)}:
        raise not_found("Membre")
    await session.execute(
        insert(ChatBlock)
        .values(organization_id=org_id, user_id=member.user_id, blocked_id=user_id)
        .on_conflict_do_nothing(index_elements=["organization_id", "user_id", "blocked_id"])
    )
    await session.commit()


@router.delete("/blocks/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unblock_person(
    org_id: UUID, user_id: UUID, member: AnyMember, session: SessionDep
) -> None:
    await session.execute(
        delete(ChatBlock).where(
            ChatBlock.organization_id == org_id,
            ChatBlock.user_id == member.user_id,
            ChatBlock.blocked_id == user_id,
        )
    )
    await session.commit()

"""Droits des personnes : retrouver, exporter et effacer les données d'une personne.

Réservé aux administrateurs de l'organisation, qui répondent aux demandes (RGPD, art. 15 à 17).
Le journal garde le nombre d'éléments trouvés ou effacés, jamais ce qui a été cherché.
"""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import ColumnElement, String, cast, delete, or_, select

from app.api.deps import OrgAdmin, SessionDep
from app.core.crypto import phone_index
from app.documents.storage import get_storage
from app.models import (
    ChatMessage,
    CollectionForm,
    Evidence,
    FeedbackEntry,
    FormPhoto,
    FormSubmission,
    Project,
    SmsMessage,
    User,
)
from app.schemas.personal_data import (
    ChatMatch,
    ErasureIn,
    ErasureOut,
    EvidenceMatch,
    FeedbackMatch,
    PersonalDataResult,
    SubmissionMatch,
)
from app.services import audit, erasures, sms
from app.services.retention import anonymize_feedback

router = APIRouter(prefix="/orgs/{org_id}/personal-data", tags=["données personnelles"])

LIMIT = 200


def _like(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _excerpt(text: str, needle: str, width: int = 80) -> str:
    index = text.lower().find(needle.lower())
    if index < 0:
        return ""
    start = max(0, index - width)
    return ("…" if start else "") + text[start : index + len(needle) + width].strip() + "…"


@router.get("", response_model=PersonalDataResult)
async def search_person(
    org_id: UUID,
    admin: OrgAdmin,
    session: SessionDep,
    q: str = Query(min_length=3, max_length=200),
) -> PersonalDataResult:
    """Tout ce qui mentionne une personne : nom, numéro de téléphone ou adresse e-mail."""
    needle = q.strip()
    pattern = _like(needle)
    phone = sms.normalize_phone(needle)
    projects = {p.id: p.code for p in await session.scalars(select(Project))}

    feedback_filter: list[ColumnElement[bool]] = [
        FeedbackEntry.description.ilike(pattern),
        FeedbackEntry.response.ilike(pattern),
    ]
    # Le contact est chiffré en base : un numéro se retrouve par son empreinte (« +243 99
    # 000-0001 » et « 0990000001 » donnent la même), un nom en lisant les contacts de l'espace.
    lowered = needle.lower()
    named = [
        entry_id
        for entry_id, contact in await session.execute(
            select(FeedbackEntry.id, FeedbackEntry.contact).where(FeedbackEntry.contact != "")
        )
        if lowered in contact.lower()
    ]
    if named:
        feedback_filter.append(FeedbackEntry.id.in_(named))
    if phone:
        phone_ids = select(SmsMessage.feedback_id).where(
            SmsMessage.phone_index == phone_index(phone)
        )
        feedback_filter += [
            FeedbackEntry.contact_index == phone_index(phone),
            FeedbackEntry.id.in_(phone_ids),
        ]
    entries = list(
        await session.scalars(
            select(FeedbackEntry)
            .where(or_(*feedback_filter))
            .order_by(FeedbackEntry.received_on.desc())
            .limit(LIMIT)
        )
    )
    messages: dict[UUID, list[dict[str, Any]]] = {}
    if entries:
        for m in await session.scalars(
            select(SmsMessage)
            .where(SmsMessage.feedback_id.in_([e.id for e in entries]))
            .order_by(SmsMessage.created_at)
        ):
            assert m.feedback_id is not None
            messages.setdefault(m.feedback_id, []).append(
                {
                    "date": m.created_at.isoformat(),
                    "direction": m.direction.value,
                    "channel": m.channel,
                    "phone": m.phone,
                    "body": m.body,
                }
            )

    submissions = (
        await session.execute(
            select(FormSubmission, CollectionForm.title)
            .join(CollectionForm, CollectionForm.id == FormSubmission.form_id)
            .where(
                or_(
                    cast(FormSubmission.answers, String).ilike(pattern),
                    FormSubmission.location.ilike(pattern),
                )
            )
            .order_by(FormSubmission.collected_at.desc())
            .limit(LIMIT)
        )
    ).all()

    evidence = list(
        await session.scalars(
            select(Evidence)
            .where(or_(Evidence.caption.ilike(pattern), Evidence.text.ilike(pattern)))
            .limit(LIMIT)
        )
    )

    chat = (
        await session.execute(
            select(ChatMessage, User.full_name)
            .outerjoin(User, User.id == ChatMessage.author_id)
            .where(
                ChatMessage.organization_id == org_id,
                or_(
                    ChatMessage.body.ilike(pattern),
                    User.full_name.ilike(pattern),
                    User.email.ilike(pattern),
                ),
            )
            .order_by(ChatMessage.created_at.desc())
            .limit(LIMIT)
        )
    ).all()

    result = PersonalDataResult(
        query=needle,
        feedback=[
            FeedbackMatch(
                id=e.id,
                project_code=projects.get(e.project_id, ""),
                reference=e.reference,
                received_on=e.received_on,
                category=e.category.value,
                status=e.status.value,
                sensitive=e.sensitive,
                contact=e.contact,
                description=e.description,
                response=e.response,
                anonymized=e.anonymized_at is not None,
                messages=messages.get(e.id, []),
            )
            for e in entries
        ],
        submissions=[
            SubmissionMatch(
                id=s.id,
                project_code=projects.get(s.project_id, ""),
                form_title=title,
                collected_at=s.collected_at,
                location=s.location,
                answers=s.answers,
            )
            for s, title in submissions
        ],
        evidence=[
            EvidenceMatch(
                id=e.id,
                project_code=projects.get(e.project_id, ""),
                filename=e.filename,
                kind=e.kind.value,
                caption=e.caption,
                excerpt=_excerpt(e.text, needle),
            )
            for e in evidence
        ],
        chat=[
            ChatMatch(id=m.id, author_name=name or "", created_at=m.created_at, body=m.body)
            for m, name in chat
        ],
    )
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="personal_data.searched",
        entity_type="organization",
        entity_id=org_id,
        data={
            "feedback": len(result.feedback),
            "submissions": len(result.submissions),
            "evidence": len(result.evidence),
            "chat": len(result.chat),
        },
    )
    await session.commit()
    return result


@router.post("/erase", response_model=ErasureOut)
async def erase_person(
    org_id: UUID, body: ErasureIn, admin: OrgAdmin, session: SessionDep
) -> ErasureOut:
    """Efface le contenu des retours choisis (et leurs SMS) et supprime les réponses et messages
    de discussion choisis."""
    entries = (
        list(
            await session.scalars(
                select(FeedbackEntry).where(FeedbackEntry.id.in_(body.feedback_ids))
            )
        )
        if body.feedback_ids
        else []
    )
    if len(entries) != len(set(body.feedback_ids)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Retour introuvable")
    await anonymize_feedback(session, entries)
    removed = 0
    photo_keys: list[str] = []
    if body.submission_ids:
        photo_keys = [
            key
            for row in await session.execute(
                select(FormPhoto.storage_key, FormPhoto.thumbnail_key).where(
                    FormPhoto.submission_id.in_(body.submission_ids)
                )
            )
            for key in row
            if key
        ]
        result = await session.execute(
            delete(FormSubmission).where(FormSubmission.id.in_(body.submission_ids))
        )
        removed = result.rowcount  # type: ignore[attr-defined]
    messages = 0
    if body.chat_ids:
        result = await session.execute(
            delete(ChatMessage).where(
                ChatMessage.id.in_(body.chat_ids), ChatMessage.organization_id == org_id
            )
        )
        messages = result.rowcount  # type: ignore[attr-defined]
    # Refaits après une restauration de sauvegarde (registre hors de la base).
    erasures.record(session, "feedback", [e.id for e in entries], org_id)
    erasures.record(session, "submission", body.submission_ids, org_id)
    erasures.record(session, "chat", body.chat_ids, org_id)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="personal_data.erased",
        entity_type="organization",
        entity_id=org_id,
        data={
            "feedback": [e.reference for e in entries],
            "submissions": removed,
            "chat": messages,
            "reason": body.reason,
        },
    )
    await session.commit()
    storage = get_storage()
    for key in photo_keys:
        await storage.delete(key)
    return ErasureOut(feedback=len(entries), submissions=removed, chat=messages)

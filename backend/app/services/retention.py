"""Durées de conservation : effacement automatique des données personnelles devenues inutiles.

Lancé chaque nuit par le worker (app/workers/settings.py) ou à la main :
`uv run python -m app.scripts.purge`.
"""

import asyncio
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.documents.storage import get_storage
from app.models import (
    AccountEvent,
    AuditLog,
    ChatMessage,
    CollectionForm,
    FeedbackEntry,
    FeedbackStatus,
    FormPhoto,
    FormSubmission,
    Organization,
    PasswordReset,
    ServiceRequest,
    SmsMessage,
    UserSession,
)
from app.services import notifications, uploads

# SMS qu'aucun projet n'a reconnus : gardés le temps d'un éventuel rattachement manuel.
UNMATCHED_SMS_DAYS = 30
# Sessions et liens de réinitialisation expirés ou utilisés.
CREDENTIALS_DAYS = 30
# Traces de consultation (qui a vu quoi) : un an.
ACCESS_LOG_DAYS = 365
ACCOUNT_EVENT_DAYS = 180
ACCESS_ACTIONS = (
    "feedback.viewed",
    "feedback.messages_viewed",
    "evidence.original_viewed",
    "form.exported",
    "form.personal_viewed",
)
ERASED = "[Contenu effacé : données personnelles]"
# Demandes de services (site public) : trois ans après la demande, délai d'usage pour un
# contact commercial resté sans suite.
SERVICE_REQUESTS_DAYS = 3 * 365
# Lignes effacées par transaction lors des purges volumineuses.
PURGE_BATCH = 5000


async def anonymize_feedback(session: AsyncSession, entries: list[FeedbackEntry]) -> None:
    """Efface le contenu personnel d'un retour et ses échanges SMS ; garde catégorie, statut
    et dates pour les statistiques."""
    if not entries:
        return
    now = datetime.now(UTC)
    for entry in entries:
        entry.description = ERASED
        entry.contact = ""
        entry.response = ""
        entry.location = ""
        entry.ai_triage = None
        entry.anonymized_at = now
    await session.execute(
        delete(SmsMessage).where(SmsMessage.feedback_id.in_([e.id for e in entries]))
    )


def _months_ago(today: date, months: int) -> date:
    year, month = divmod(today.year * 12 + today.month - 1 - months, 12)
    return date(year, month + 1, min(today.day, 28))


async def purge(session: AsyncSession, today: date | None = None) -> dict[str, Any]:
    """Applique toutes les durées de conservation ; renvoie le décompte par catégorie."""
    today = today or date.today()
    now = datetime.now(UTC)
    counts: dict[str, Any] = {}

    result = await session.execute(
        delete(SmsMessage).where(
            SmsMessage.organization_id.is_(None),
            SmsMessage.created_at < now - timedelta(days=UNMATCHED_SMS_DAYS),
        )
    )
    counts["unmatched_sms"] = result.rowcount  # type: ignore[attr-defined]

    anonymized: dict[str, int] = {}
    for org_id, months in (
        await session.execute(
            select(Organization.id, Organization.feedback_retention_months).where(
                Organization.feedback_retention_months > 0
            )
        )
    ).all():
        entries = list(
            await session.scalars(
                select(FeedbackEntry).where(
                    FeedbackEntry.organization_id == org_id,
                    FeedbackEntry.status == FeedbackStatus.CLOSED,
                    FeedbackEntry.anonymized_at.is_(None),
                    FeedbackEntry.closed_on < _months_ago(today, months),
                )
            )
        )
        await anonymize_feedback(session, entries)
        if entries:
            anonymized[str(org_id)] = len(entries)
            _record(session, org_id, len(entries), months)
    counts["feedback"] = anonymized

    purged: dict[str, int] = {}
    for org_id, months in (
        await session.execute(
            select(Organization.id, Organization.form_personal_retention_months).where(
                Organization.form_personal_retention_months > 0
            )
        )
    ).all():
        count = await purge_form_personal(session, org_id, months, today)
        if count:
            purged[str(org_id)] = count
    counts["form_personal"] = purged

    counts["chat_messages"] = 0
    for org_id, months in (
        await session.execute(
            select(Organization.id, Organization.chat_retention_months).where(
                Organization.chat_retention_months > 0
            )
        )
    ).all():
        result = await session.execute(
            delete(ChatMessage).where(
                ChatMessage.organization_id == org_id,
                ChatMessage.created_at
                < datetime.combine(_months_ago(today, months), time.min, UTC),
            )
        )
        counts["chat_messages"] += result.rowcount  # type: ignore[attr-defined]

    stale = now - timedelta(days=CREDENTIALS_DAYS)
    result = await session.execute(
        delete(UserSession).where(
            or_(UserSession.expires_at < stale, UserSession.revoked_at < stale)
        )
    )
    counts["sessions"] = result.rowcount  # type: ignore[attr-defined]
    result = await session.execute(
        delete(PasswordReset).where(
            or_(PasswordReset.expires_at < stale, PasswordReset.used_at < stale)
        )
    )
    counts["password_resets"] = result.rowcount  # type: ignore[attr-defined]
    result = await session.execute(
        delete(ServiceRequest).where(
            ServiceRequest.created_at < now - timedelta(days=SERVICE_REQUESTS_DAYS)
        )
    )
    counts["service_requests"] = result.rowcount  # type: ignore[attr-defined]

    # Journal des consultations : la table qui grandit le plus vite (une ligne par fiche
    # ouverte). Effacé par lots validés un à un : jamais de long verrou ni de grosse transaction.
    expired = (
        select(AuditLog.id)
        .where(
            AuditLog.action.in_(ACCESS_ACTIONS),
            AuditLog.created_at < now - timedelta(days=ACCESS_LOG_DAYS),
        )
        .limit(PURGE_BATCH)
    )
    counts["access_logs"] = 0
    while True:
        result = await session.execute(delete(AuditLog).where(AuditLog.id.in_(expired)))
        deleted = result.rowcount  # type: ignore[attr-defined]
        counts["access_logs"] += deleted
        await session.commit()
        if deleted < PURGE_BATCH:
            break
    # Journal de sécurité des comptes : 180 jours suffisent pour repérer une intrusion.
    result = await session.execute(
        delete(AccountEvent).where(
            AccountEvent.created_at < now - timedelta(days=ACCOUNT_EVENT_DAYS)
        )
    )
    counts["account_events"] = result.rowcount  # type: ignore[attr-defined]
    await session.commit()
    counts["partial_uploads"] = await asyncio.to_thread(uploads.purge_stale)
    # Notifications anciennes (rappels lus depuis 90 jours, tous au-delà d'un an).
    await notifications.purge_old(session, now)
    return counts


def _record(session: AsyncSession, org_id: UUID, count: int, months: int) -> None:
    session.add(
        AuditLog(
            organization_id=org_id,
            actor_id=None,
            action="feedback.anonymized",
            entity_type="organization",
            entity_id=org_id,
            data={"count": count, "reason": f"clôturés depuis plus de {months} mois"},
        )
    )


def personal_keys(form: CollectionForm) -> tuple[set[str], dict[str, set[str]]]:
    """Questions « Donnée personnelle » de toutes les versions du formulaire : clés de premier
    niveau, et pour chaque groupe répété, ses sous-questions personnelles."""
    top: set[str] = set()
    groups: dict[str, set[str]] = {}
    versions = [form.fields] + [v.get("fields") or [] for v in form.previous_fields or []]
    for fields in versions:
        for field in fields:
            if field.get("personal"):
                top.add(field["key"])
            if field.get("type") == "repeat":
                sub = {f["key"] for f in field.get("fields") or [] if f.get("personal")}
                if sub:
                    groups.setdefault(field["key"], set()).update(sub)
    return top, groups


def strip_personal(
    answers: dict[str, Any], top: set[str], groups: dict[str, set[str]]
) -> dict[str, Any]:
    out = {k: v for k, v in answers.items() if k not in top}
    for key, sub in groups.items():
        entries = out.get(key)
        if isinstance(entries, list):
            out[key] = [
                {k: v for k, v in e.items() if k not in sub} if isinstance(e, dict) else e
                for e in entries
            ]
    return out


async def purge_form_personal(session: AsyncSession, org_id: UUID, months: int, today: date) -> int:
    """Réponses collectées avant l'échéance : réponses personnelles effacées, originaux des
    photos avec visages supprimés (la vignette floutée reste). Le reste (choix, nombres,
    dates) est gardé pour les indicateurs et les rapports."""
    cutoff = datetime.combine(_months_ago(today, months), time.min, UTC)
    now = datetime.now(UTC)
    forms = {
        f.id: personal_keys(f)
        for f in await session.scalars(
            select(CollectionForm).where(CollectionForm.organization_id == org_id)
        )
    }
    submissions = list(
        await session.scalars(
            select(FormSubmission)
            .where(
                FormSubmission.organization_id == org_id,
                FormSubmission.collected_at < cutoff,
                FormSubmission.personal_purged_at.is_(None),
            )
            .limit(PURGE_BATCH)
        )
    )
    if not submissions:
        return 0
    for submission in submissions:
        top, groups = forms.get(submission.form_id, (set(), {}))
        if top or groups:
            submission.answers = strip_personal(submission.answers or {}, top, groups)
        submission.personal_purged_at = now
    storage = get_storage()
    photos = await session.scalars(
        select(FormPhoto).where(
            FormPhoto.submission_id.in_([s.id for s in submissions]), FormPhoto.faces > 0
        )
    )
    for photo in photos:
        if photo.thumbnail_key and photo.storage_key != photo.thumbnail_key:
            await storage.delete(photo.storage_key)
            photo.storage_key = photo.thumbnail_key
    session.add(
        AuditLog(
            organization_id=org_id,
            actor_id=None,
            action="form.personal_purged",
            entity_type="organization",
            entity_id=org_id,
            data={"count": len(submissions), "reason": f"collectées depuis plus de {months} mois"},
        )
    )
    await session.commit()
    return len(submissions)

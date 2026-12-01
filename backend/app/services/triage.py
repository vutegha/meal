"""Classement des retours par le modèle léger, et tri automatique des retours reçus par SMS ou
WhatsApp.

- `classify` : catégorie, sensibilité, urgence et résumé proposés pour un texte. Une catégorie
  sensible l'est toujours, quoi qu'en dise le modèle. Un refus du modèle n'est pas une erreur :
  le retour décrit probablement des violences ou des abus, il est traité comme sensible et
  urgent, à classer à la main.
- `triage_feedback` : à la réception d'un message qui crée un retour, la proposition est gardée
  sur le retour (`ai_triage`) et les responsables sont prévenus ; un retour probablement
  sensible déclenche une alerte (e-mail sans attendre). Le retour reste confidentiel et classé
  « autre » jusqu'à ce qu'une personne le qualifie.

Seul le texte part vers le modèle, numéros et adresses masqués ; jamais le contact.
"""

import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import system_session
from app.llm.client import LLMError, ModelRefusal
from app.llm.prompts import feedback_classification as prompt
from app.models import FeedbackCategory, FeedbackEntry, Organization, Project, SmsMessage
from app.schemas.accountability import FeedbackSuggestion, FeedbackSuggestionOut
from app.services import feedback as fb
from app.services import notifications
from app.services.ai import call_structured

logger = logging.getLogger(__name__)

REFUSED = (
    "Le modèle a refusé de lire ce retour : il décrit peut-être des violences ou des abus. "
    "Traitez-le comme sensible et classez-le à la main."
)


async def classify(
    session: AsyncSession,
    *,
    organization_id: UUID,
    project_id: UUID,
    description: str,
    channel: str | None,
    language: str = "fr",
) -> FeedbackSuggestionOut:
    """Lève LLMError si l'IA est indisponible (sauf refus du modèle, voir plus haut)."""
    try:
        result = await call_structured(
            session,
            organization_id=organization_id,
            project_id=project_id,
            purpose="feedback_classification",
            prompt_version=prompt.VERSION,
            model=get_settings().llm_model_light,
            system=prompt.SYSTEM,
            content=prompt.build_content(description, channel, language),
            output_type=FeedbackSuggestion,
            effort="low",
        )
    except ModelRefusal:
        return FeedbackSuggestionOut(
            category=FeedbackCategory.OTHER,
            sensitive=True,
            urgency="high",
            summary="",
            justification=REFUSED,
            refused=True,
        )
    suggestion = FeedbackSuggestionOut(**result.output.model_dump())
    if suggestion.category in fb.SENSITIVE_CATEGORIES:
        suggestion.sensitive = True
        suggestion.urgency = "high"
    return suggestion


def is_alert(suggestion: FeedbackSuggestionOut | None) -> bool:
    return suggestion is not None and (suggestion.sensitive or suggestion.urgency == "high")


async def triage_feedback(session: AsyncSession, feedback_id: UUID) -> FeedbackSuggestionOut | None:
    """Tri d'un retour tout juste reçu (session système). Sans IA (désactivée, sans clé, plafond
    atteint, service injoignable), les responsables sont prévenus sans proposition."""
    entry = await session.get(FeedbackEntry, feedback_id)
    if entry is None or entry.ai_triage is not None:
        return None
    project = await session.get(Project, entry.project_id)
    if project is None:
        return None
    # SMS ou WhatsApp : canal du premier message reçu (le retour est enregistré « sms »).
    channel = (
        await session.scalar(
            select(SmsMessage.channel).where(SmsMessage.feedback_id == entry.id).limit(1)
        )
        or entry.channel.value
    )
    suggestion: FeedbackSuggestionOut | None = None
    try:
        suggestion = await classify(
            session,
            organization_id=entry.organization_id,
            project_id=entry.project_id,
            description=entry.description,
            channel=channel,
            # Aucune personne connectée : la langue de l'espace.
            language=await session.scalar(
                select(Organization.default_language).where(
                    Organization.id == entry.organization_id
                )
            )
            or "fr",
        )
    except LLMError as exc:
        logger.info("Tri automatique indisponible pour un retour : %s", exc)
    if suggestion is not None:
        entry.ai_triage = {
            **suggestion.model_dump(mode="json"),
            "prompt_version": prompt.VERSION,
            "at": datetime.now(UTC).isoformat(),
        }
    alert = is_alert(suggestion)
    kind = "feedback_sensitive" if alert else "feedback_received"
    # Le retour reste confidentiel : seuls les responsables le voient avant qualification.
    recipients = await notifications.members_with_roles(
        session, entry.organization_id, notifications.MANAGERS
    )
    if entry.assigned_to:
        recipients.add(entry.assigned_to)
    await notifications.notify(
        session,
        organization_id=entry.organization_id,
        user_ids=recipients,
        kind=kind,
        data={**notifications.feedback_data(entry, project), "channel": _label(channel)},
        dedup_key=f"{kind}:{entry.id}",
        project_id=project.id,
        entity_id=entry.id,
    )
    await session.flush()
    return suggestion


def _label(channel: str) -> str:
    return {"sms": "SMS", "whatsapp": "WhatsApp"}.get(channel, channel)


async def run_triage(feedback_ids: list[UUID]) -> None:
    """Tâche du worker (ou exécution directe) : tri puis alertes par e-mail."""
    for feedback_id in feedback_ids:
        async with system_session() as session:
            await triage_feedback(session, feedback_id)
            await session.commit()
            await notifications.send_alert_emails(session)
            await session.commit()


async def schedule(feedback_ids: list[UUID]) -> None:
    """Confie le tri au worker pour ne pas faire attendre le prestataire SMS ; si le worker est
    injoignable, prévient les responsables sans proposition."""
    if not feedback_ids:
        return
    if get_settings().jobs_inline:
        await run_triage(feedback_ids)
        return
    from arq import create_pool
    from arq.connections import RedisSettings

    try:
        redis = RedisSettings.from_dsn(get_settings().redis_dsn)
        redis.conn_retries = 1
        pool = await create_pool(redis)
        try:
            await pool.enqueue_job("triage_feedback_task", [str(i) for i in feedback_ids])
        finally:
            await pool.aclose()
    except Exception:  # noqa: BLE001 - Redis injoignable, quelle que soit l'erreur
        logger.exception("Tri automatique non confié au worker")
        async with system_session() as session:
            for feedback_id in feedback_ids:
                await _notify_without_ai(session, feedback_id)
            await session.commit()


async def _notify_without_ai(session: AsyncSession, feedback_id: UUID) -> None:
    entry = await session.get(FeedbackEntry, feedback_id)
    project = await session.get(Project, entry.project_id) if entry else None
    if entry is None or project is None:
        return
    await notifications.notify(
        session,
        organization_id=entry.organization_id,
        user_ids=await notifications.members_with_roles(
            session, entry.organization_id, notifications.MANAGERS
        ),
        kind="feedback_received",
        data={**notifications.feedback_data(entry, project), "channel": entry.channel.value},
        dedup_key=f"feedback_received:{entry.id}",
        project_id=project.id,
        entity_id=entry.id,
    )

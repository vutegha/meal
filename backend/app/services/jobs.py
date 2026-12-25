"""Tâches longues : création, exécution (dans la requête ou par le worker ARQ) et suivi.

Une tâche ne s'exécute qu'une fois : le worker la prend en charge en la faisant passer de « en
attente » à « en cours » ; une seconde livraison (redémarrage du worker, relance d'ARQ) la
trouve déjà prise et ne refait pas l'appel au modèle, qui serait facturé deux fois. Une tâche
interrompue, ou restée trop longtemps en attente, passe en échec avec un message clair.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import bind_org, system_session
from app.llm.client import LLMError
from app.models import Job, JobStatus, Project
from app.services import (
    drafting,
    evidence_analysis,
    meal_plan,
    narrative,
    notifications,
    ocr,
    recordings,
    translation,
    trends,
)
from app.services.extraction import run_logframe_extraction
from app.services.periodic import run_periodic_generation
from app.services.report import run_report_generation
from app.services.tor import run_tor_elaboration, run_tor_generation

logger = logging.getLogger(__name__)

Handler = Callable[[AsyncSession, Job], Awaitable[dict[str, Any]]]
Abandon = Callable[[AsyncSession, Job, str], Awaitable[None]]

HANDLERS: dict[str, Handler] = {
    "logframe_extraction": run_logframe_extraction,
    "tor_generation": run_tor_generation,
    "tor_elaboration": run_tor_elaboration,
    "report_generation": run_report_generation,
    "periodic_generation": run_periodic_generation,
    "document_ocr": ocr.run_document_ocr,
    "drafting_section": drafting.run_section,
    "feedback_trends": trends.run_feedback_trends,
    "document_translation": translation.run_translation,
    "meal_plan_generation": meal_plan.run_completion,
    "recording_transcription": recordings.run_transcription,
    "recording_analysis": recordings.run_analysis,
    "evidence_analysis": evidence_analysis.run,
    "execution_narrative": narrative.run,
}
# Ce qu'il faut remettre d'aplomb quand une tâche est abandonnée sans avoir pu finir.
ON_ABANDON: dict[str, Abandon] = {
    "document_ocr": ocr.abandon,
    "recording_transcription": recordings.abandon,
    "recording_analysis": recordings.abandon,
    "evidence_analysis": evidence_analysis.abandon,
}

# Durée maximale d'une tâche (les extractions sur de longs documents durent plusieurs minutes).
JOB_TIMEOUT = timedelta(minutes=30)
# Types plus longs : une transcription audio dure à peu près la durée de l'enregistrement.
# Le rapport narratif commence par transcrire les pièces audio de l'exécution.
KIND_TIMEOUTS: dict[str, timedelta] = {
    "recording_transcription": timedelta(hours=2),
    "report_generation": timedelta(hours=2),
}
# Délai donné au worker ARQ : celui du type le plus long (chaque type a ensuite le sien).
MAX_JOB_TIMEOUT = max([JOB_TIMEOUT, *KIND_TIMEOUTS.values()])
# Au-delà, une tâche « en cours » a été perdue (worker arrêté net) ; une tâche « en attente »
# ne sera plus attendue par personne.
LOST_AFTER = timedelta(minutes=5)
RUNNING_TOO_LONG = JOB_TIMEOUT + LOST_AFTER
QUEUED_TOO_LONG = timedelta(hours=2)

INTERRUPTED = "Tâche interrompue (délai dépassé ou arrêt du serveur). Relancez-la."
NOT_STARTED = "Tâche jamais démarrée (service des tâches arrêté). Relancez-la."
QUEUE_DOWN = "Service des tâches indisponible : réessayez dans quelques minutes."


# Durée de départ, en secondes, tant que l'organisation n'a pas d'historique pour ce type.
DEFAULT_SECONDS: dict[str, int] = {
    "logframe_extraction": 150,
    "tor_generation": 60,
    "tor_elaboration": 30,
    "report_generation": 60,
    "periodic_generation": 90,
    "document_ocr": 60,
    "drafting_section": 45,
    "feedback_trends": 30,
    "document_translation": 90,
    "meal_plan_generation": 60,
    "recording_transcription": 300,
    "recording_analysis": 45,
    "evidence_analysis": 40,
    "execution_narrative": 20,
}
# Nombre de tâches terminées prises en compte pour l'estimation.
HISTORY = 20


async def expected_seconds(session: AsyncSession, organization_id: Any, kind: str) -> int | None:
    """Durée habituelle d'une tâche : médiane des dernières tâches réussies du même type dans
    l'organisation, sinon une valeur de départ."""
    rows = await session.execute(
        select(Job.started_at, Job.finished_at)
        .where(
            Job.organization_id == organization_id,
            Job.kind == kind,
            Job.status == JobStatus.SUCCEEDED,
            Job.started_at.is_not(None),
            Job.finished_at.is_not(None),
        )
        .order_by(Job.finished_at.desc())
        .limit(HISTORY)
    )
    durations = sorted(
        (finished - started).total_seconds()
        for started, finished in rows.all()
        if finished and started
    )
    if not durations:
        return DEFAULT_SECONDS.get(kind)
    return max(1, round(durations[len(durations) // 2]))


def timeout_of(kind: str) -> timedelta:
    return KIND_TIMEOUTS.get(kind, JOB_TIMEOUT)


class QueueUnavailable(Exception):
    """La tâche n'a pas pu être confiée au worker (Redis injoignable) ; elle est en échec."""


async def run_job(job_id: UUID) -> None:
    async with system_session() as session:
        claimed = await session.scalar(
            update(Job)
            .where(Job.id == job_id, Job.status == JobStatus.QUEUED)
            .values(status=JobStatus.RUNNING, started_at=datetime.now(UTC))
            .returning(Job.organization_id)
        )
        await session.commit()
        if claimed is None:
            logger.warning("Tâche %s déjà prise en charge ou terminée : pas relancée", job_id)
            return
        await bind_org(session, claimed)
        job = await session.get_one(Job, job_id)
        try:
            job.result = await asyncio.wait_for(
                HANDLERS[job.kind](session, job), timeout_of(job.kind).total_seconds()
            )
            job.status = JobStatus.SUCCEEDED
        except TimeoutError:
            await session.rollback()
            await abandon(job_id, INTERRUPTED)
            return
        except asyncio.CancelledError:
            # Délai d'ARQ dépassé ou arrêt du worker : la tâche ne reste pas « en cours ».
            await asyncio.shield(abandon(job_id, INTERRUPTED))
            raise
        except Exception as exc:
            if not isinstance(exc, LLMError):
                logger.exception("Échec de la tâche %s", job_id)
            await session.rollback()
            job = await session.get_one(Job, job_id)
            job.status = JobStatus.FAILED
            job.error = str(exc) if isinstance(exc, LLMError) else "Erreur inattendue du serveur."
        job.finished_at = datetime.now(UTC)
        await _notify_finished(session, job)
        await session.commit()


# Au-delà, la personne a sans doute quitté l'écran : elle est prévenue de la fin.
LONG_JOB = timedelta(seconds=30)
# Suivies dans un formulaire en cours de saisie : il n'y a rien à retrouver après coup.
WATCHED_KINDS = frozenset({"evidence_analysis", "execution_narrative"})
# Onglet du projet où retrouver le résultat.
JOB_TABS = {
    "logframe_extraction": "documents",
    "document_ocr": "documents",
    "tor_generation": "tor",
    "tor_elaboration": "tor",
    "report_generation": "execution",
    "periodic_generation": "reports",
    "feedback_trends": "feedback",
    "meal_plan_generation": "mealPlan",
    "recording_transcription": "schedule",
    "recording_analysis": "schedule",
}
# Onglet selon le document traduit.
TRANSLATION_TABS = {"tor": "tor", "report": "execution", "periodic": "reports"}


async def _notify_finished(session: AsyncSession, job: Job) -> None:
    if (
        job.kind in WATCHED_KINDS
        or job.created_by is None
        or job.started_at is None
        or job.finished_at is None
        or job.finished_at - job.started_at < LONG_JOB
    ):
        return
    project = await session.get(Project, job.project_id) if job.project_id else None
    kind = "job_succeeded" if job.status == JobStatus.SUCCEEDED else "job_failed"
    await notifications.notify(
        session,
        organization_id=job.organization_id,
        user_ids={job.created_by},
        kind=kind,
        data={
            "project_code": project.code if project else "",
            "job_kind": job.kind,
            "tab": TRANSLATION_TABS.get(job.params.get("document", ""), "")
            if job.kind == "document_translation"
            else JOB_TABS.get(job.kind, ""),
        },
        dedup_key=f"{kind}:{job.id}",
        project_id=project.id if project else None,
        entity_id=job.id,
    )


async def abandon(job_id: UUID, message: str) -> bool:
    """Passe en échec une tâche en attente ou en cours. Renvoie False si elle était finie."""
    async with system_session() as session:
        job = await session.get(Job, job_id, with_for_update=True)
        if job is None or job.status not in (JobStatus.QUEUED, JobStatus.RUNNING):
            return False
        job.status = JobStatus.FAILED
        job.error = message
        job.finished_at = datetime.now(UTC)
        if hook := ON_ABANDON.get(job.kind):
            await hook(session, job, message)
        await session.commit()
    logger.warning("Tâche %s abandonnée : %s", job_id, message)
    return True


async def fail_stale() -> int:
    """Tâches perdues (worker arrêté net, file vidée) : passées en échec. Lancé par le worker."""
    now = datetime.now(UTC)
    async with system_session() as session:
        lost = (
            await session.execute(
                select(Job.id, Job.status, Job.kind, Job.started_at).where(
                    or_(
                        and_(
                            Job.status == JobStatus.RUNNING,
                            Job.started_at < now - RUNNING_TOO_LONG,
                        ),
                        and_(
                            Job.status == JobStatus.QUEUED,
                            Job.created_at < now - QUEUED_TOO_LONG,
                        ),
                    )
                )
            )
        ).all()
    count = 0
    for job_id, job_status, kind, started_at in lost:
        if (
            job_status == JobStatus.RUNNING
            and started_at is not None
            and started_at >= now - timeout_of(kind) - LOST_AFTER
        ):
            continue  # type plus long : pas encore perdue
        message = INTERRUPTED if job_status == JobStatus.RUNNING else NOT_STARTED
        count += await abandon(job_id, message)
    return count


async def enqueue(job: Job) -> None:
    if get_settings().jobs_inline:
        await run_job(job.id)
        return
    from arq import create_pool
    from arq.connections import RedisSettings

    try:
        redis = RedisSettings.from_dsn(get_settings().redis_dsn)
        # Une seule tentative : la personne attend la réponse.
        redis.conn_retries = 1
        pool = await create_pool(redis)
        try:
            # Identifiant ARQ = celui de la tâche : un double envoi n'en crée pas deux.
            await pool.enqueue_job("run_job_task", str(job.id), _job_id=str(job.id))
        finally:
            await pool.aclose()
    except Exception as exc:  # noqa: BLE001 - Redis injoignable, quelle que soit l'erreur
        logger.exception("Tâche %s non confiée au worker", job.id)
        await abandon(job.id, QUEUE_DOWN)
        raise QueueUnavailable(QUEUE_DOWN) from exc

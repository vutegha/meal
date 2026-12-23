"""Configuration du worker ARQ. Lancer avec : arq app.workers.settings.WorkerSettings"""

from typing import Any
from uuid import UUID

from arq import cron
from arq.connections import RedisSettings

from app.core.config import get_settings
from app.core.db import check_role, system_session
from app.core.observability import init_sentry, setup_logging
from app.services import notifications, planning_mail, push, triage
from app.services.jobs import MAX_JOB_TIMEOUT, fail_stale, run_job
from app.services.retention import purge


async def run_job_task(ctx: dict[str, Any], job_id: str) -> None:
    await run_job(UUID(job_id))


async def purge_task(ctx: dict[str, Any]) -> None:
    async with system_session() as session:
        await purge(session)
        await session.commit()


async def reminders_task(ctx: dict[str, Any]) -> None:
    async with system_session() as session:
        await notifications.run_reminders(session)
        await session.commit()
        await push.send_pending(session)
        await session.commit()
        await notifications.send_alert_emails(session)
        await session.commit()


async def triage_feedback_task(ctx: dict[str, Any], feedback_ids: list[str]) -> None:
    await triage.run_triage([UUID(i) for i in feedback_ids])


async def push_chat_task(ctx: dict[str, Any], message_id: str) -> None:
    async with system_session() as session:
        await push.send_chat(session, UUID(message_id))
        await session.commit()


async def alert_emails_task(ctx: dict[str, Any]) -> None:
    async with system_session() as session:
        await push.send_pending(session)
        await session.commit()
        await notifications.send_alert_emails(session)
        await session.commit()


async def weekly_digest_task(ctx: dict[str, Any]) -> None:
    async with system_session() as session:
        await notifications.send_weekly_digest(session)
        await session.commit()


async def weekly_planning_task(ctx: dict[str, Any]) -> None:
    async with system_session() as session:
        await planning_mail.send_period(session, "week")


async def monthly_planning_task(ctx: dict[str, Any]) -> None:
    async with system_session() as session:
        await planning_mail.send_period(session, "month")


async def fail_stale_task(ctx: dict[str, Any]) -> None:
    await fail_stale()


async def startup(ctx: dict[str, Any]) -> None:
    setup_logging()
    init_sentry()
    await check_role()


class WorkerSettings:
    on_startup = startup
    functions = [run_job_task, triage_feedback_task, alert_emails_task, push_chat_task]
    cron_jobs = [
        # Durées de conservation des données personnelles, chaque nuit.
        cron(purge_task, hour=3, minute=0, run_at_startup=False),
        # Tâches perdues (worker arrêté net) passées en échec, au démarrage puis toutes les
        # 10 minutes.
        # Rappels du jour (retours en retard, activités, indicateurs, rapports, validations) à
        # 5 h UTC, soit 6 h à Kinshasa et 7 h à Lubumbashi ; alertes par e-mail toutes les
        # 10 minutes ; résumé de la semaine le lundi.
        cron(reminders_task, hour=5, minute=0, run_at_startup=False),
        cron(alert_emails_task, minute=set(range(5, 60, 10)), run_at_startup=False),
        cron(weekly_digest_task, weekday=0, hour=5, minute=30, run_at_startup=False),
        # Planning des activités de chacun : semaine le lundi, mois le 1er.
        cron(weekly_planning_task, weekday=0, hour=5, minute=15, run_at_startup=False),
        cron(monthly_planning_task, day=1, hour=5, minute=20, run_at_startup=False),
        cron(fail_stale_task, minute=set(range(0, 60, 10)), run_at_startup=True),
    ]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_dsn)
    job_timeout = int(MAX_JOB_TIMEOUT.total_seconds())

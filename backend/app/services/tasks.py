"""Tâches du projet et commentaires (sans IA).

- Les personnes à qui l'on peut confier une tâche (ou que l'on peut citer avec « @ ») sont les
  membres actifs, non suspendus, de l'équipe du projet (tous les membres si l'équipe n'est pas
  définie), sauf les lecteurs, qui n'écrivent rien.
- Confier une tâche crée la notification urgente `task_assigned` ; un commentaire crée
  `comment_added` pour le responsable de l'activité ou de la tâche et pour les personnes citées.
  Toutes deux partent par e-mail (ou WhatsApp/SMS selon Mon compte) avec les autres alertes ;
  `send_alerts_soon` demande au worker de les envoyer sans attendre son passage des 10 minutes.
"""

import logging
import time
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import (
    Comment,
    LogframeNode,
    Membership,
    Project,
    ProjectMember,
    ProjectTask,
    Role,
    User,
)
from app.services import notifications as notes

logger = logging.getLogger(__name__)

# Rôles qui écrivent (tâches, commentaires) et que l'on peut citer : tous sauf le lecteur.
WRITER_ROLES = (
    Role.ADMIN,
    Role.PROJECT_MANAGER,
    Role.MEAL_OFFICER,
    Role.FIELD_AGENT,
    Role.FINANCE,
)
# Rôles qui modifient ou suppriment toute tâche du projet.
TASK_MANAGERS = (Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER)
EXCERPT = 280


async def people(session: AsyncSession, project: Project) -> list[tuple[UUID, str, Role]]:
    """Personnes que l'on peut citer dans le projet, par ordre alphabétique."""
    team = set(
        await session.scalars(
            select(ProjectMember.user_id).where(ProjectMember.project_id == project.id)
        )
    )
    rows = await session.execute(
        select(User.id, User.full_name, Membership.role)
        .join(Membership, Membership.user_id == User.id)
        .where(
            Membership.organization_id == project.organization_id,
            Membership.suspended_at.is_(None),
            Membership.role.in_(WRITER_ROLES),
            User.is_active.is_(True),
        )
        .order_by(User.full_name)
    )
    return [(uid, name, role) for uid, name, role in rows.all() if not team or uid in team]


async def check_people(session: AsyncSession, project: Project, user_ids: set[UUID]) -> bool:
    if not user_ids:
        return True
    allowed = {uid for uid, _, _ in await people(session, project)}
    return user_ids <= allowed


def excerpt(text: str) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= EXCERPT else flat[: EXCERPT - 1].rstrip() + "…"


async def _name(session: AsyncSession, user_id: UUID) -> str:
    return (await session.scalar(select(User.full_name).where(User.id == user_id))) or ""


async def notify_task_assigned(
    session: AsyncSession, project: Project, task: ProjectTask, actor_id: UUID
) -> None:
    """Prévient la personne à qui la tâche est confiée (sauf si elle se l'est confiée)."""
    if task.assignee_id is None or task.assignee_id == actor_id:
        return
    await notes.notify(
        session,
        organization_id=project.organization_id,
        user_ids=[task.assignee_id],
        kind="task_assigned",
        data={
            "project_code": project.code,
            "title": excerpt(task.title)[:200],
            "due_on": task.due_on.isoformat() if task.due_on else "",
            "person": await _name(session, actor_id),
            "tab": "tasks",
        },
        dedup_key=f"task_assigned:{task.id}:{task.assignee_id}",
        project_id=project.id,
        entity_id=task.id,
    )


async def notify_task_done(
    session: AsyncSession, project: Project, task: ProjectTask, actor_id: UUID
) -> None:
    """Prévient la personne qui a créé la tâche qu'elle est terminée, avec le résultat."""
    if task.created_by_id is None or task.created_by_id == actor_id:
        return
    await notes.notify(
        session,
        organization_id=project.organization_id,
        user_ids=[task.created_by_id],
        kind="task_done",
        data={
            "project_code": project.code,
            "title": excerpt(task.title)[:200],
            "person": await _name(session, actor_id),
            "excerpt": excerpt(task.result),
            "tab": "tasks",
        },
        dedup_key=f"task_done:{task.id}:{task.done_at.isoformat() if task.done_at else ''}",
        project_id=project.id,
        entity_id=task.id,
    )


async def notify_comment(
    session: AsyncSession,
    project: Project,
    comment: Comment,
    *,
    target: LogframeNode | ProjectTask,
    mentioned: set[UUID],
) -> int:
    """Le commentaire part au responsable de l'activité (ou de la tâche) et aux personnes
    citées, jamais à son auteur. Renvoie le nombre de destinataires."""
    if isinstance(target, LogframeNode):
        responsible = target.responsible_id
        data: dict[str, Any] = {"target": "activity", "code": target.code, "tab": "schedule"}
        data["title"] = target.title[:200]
    else:
        responsible = target.assignee_id
        data = {"target": "task", "code": "", "tab": "tasks", "title": excerpt(target.title)[:200]}
    recipients = set(mentioned)
    if responsible is not None:
        recipients.add(responsible)
    if comment.author_id is not None:
        recipients.discard(comment.author_id)
    if not recipients:
        return 0
    data |= {
        "project_code": project.code,
        "person": await _name(session, comment.author_id) if comment.author_id else "",
        "excerpt": excerpt(comment.body),
    }
    return await notes.notify(
        session,
        organization_id=project.organization_id,
        user_ids=recipients,
        kind="comment_added",
        data=data,
        dedup_key=f"comment_added:{comment.id}",
        project_id=project.id,
        entity_id=target.id,
    )


async def send_alerts_soon() -> None:
    """Demande au worker d'envoyer les alertes en attente tout de suite. Sans worker joignable,
    son passage des 10 minutes s'en charge."""
    # Une demande par tranche de 20 secondes, lancée à la fin de la tranche : plusieurs
    # commentaires d'affilée partent ensemble, sans double envoi.
    now = time.time()
    slot = int(now // 20)
    await _enqueue(
        "alert_emails_task", _job_id=f"alert-emails-{slot}", _defer_by=(slot + 1) * 20 - now
    )


async def push_chat_soon(message_id: UUID) -> None:
    """Demande au worker de prévenir les téléphones d'un nouveau message de la discussion."""
    from app.services import push

    if push.platforms():
        await _enqueue("push_chat_task", str(message_id))


async def _enqueue(task: str, *args: Any, **options: Any) -> None:
    if get_settings().jobs_inline:
        return
    from arq import create_pool
    from arq.connections import RedisSettings

    try:
        redis = RedisSettings.from_dsn(get_settings().redis_dsn)
        redis.conn_retries = 1
        pool = await create_pool(redis)
        try:
            await pool.enqueue_job(task, *args, **options)
        finally:
            await pool.aclose()
    except Exception:  # noqa: BLE001 - Redis injoignable : le passage suivant enverra
        logger.warning("Envoi immédiat des alertes non confié au worker")

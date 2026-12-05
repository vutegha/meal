"""Tâches du projet (« @ » pour les confier) et commentaires sur les activités et les tâches.

Lecture : tout membre qui voit le projet (l'accès limité aux projets de l'équipe s'applique
avant la route). Écriture : tous les rôles sauf le lecteur. Une tâche se modifie par la personne
qui l'a créée, celle à qui elle est confiée, ou un planificateur ; un commentaire se supprime par
son auteur ou un administrateur.
"""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from app.api.deps import AnyMember, SessionDep, require_membership
from app.models import (
    Comment,
    LogframeNode,
    Membership,
    Project,
    ProjectTask,
    Role,
    User,
)
from app.schemas.task import CommentIn, CommentOut, PersonOut, TaskIn, TaskOut, TaskUpdate
from app.services import audit
from app.services import projects as svc
from app.services import tasks as tasks_svc

router = APIRouter(prefix="/orgs/{org_id}/projects/{project_id}", tags=["tâches"])

Writer = Annotated[Membership, Depends(require_membership(*tasks_svc.WRITER_ROLES))]

NOT_ALLOWED_PERSON = "Cette personne ne fait pas partie de l'équipe du projet"


def _log(
    session: SessionDep, member: Membership, action: str, entity_type: str, entity_id: UUID
) -> None:
    audit.record(
        session,
        organization_id=member.organization_id,
        actor_id=member.user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
    )


async def _activity(session: SessionDep, project: Project, node_id: UUID) -> LogframeNode:
    node = await svc.get_node(session, project, node_id)
    if node.level not in svc.ACTIVITY_LEVELS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Seules les activités se commentent"
        )
    return node


async def _task(session: SessionDep, project: Project, task_id: UUID) -> ProjectTask:
    task = await session.scalar(
        select(ProjectTask).where(ProjectTask.id == task_id, ProjectTask.project_id == project.id)
    )
    if task is None:
        raise svc.not_found("Tâche")
    return task


def _can_edit(task: ProjectTask, member: Membership) -> bool:
    return member.role in tasks_svc.TASK_MANAGERS or member.user_id in (
        task.created_by_id,
        task.assignee_id,
    )


def _can_delete(task: ProjectTask, member: Membership) -> bool:
    return member.role in (Role.ADMIN, Role.PROJECT_MANAGER) or task.created_by_id == member.user_id


async def _check_person(session: SessionDep, project: Project, user_id: UUID | None) -> None:
    if user_id is not None and not await tasks_svc.check_people(session, project, {user_id}):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, NOT_ALLOWED_PERSON)


async def _task_rows(
    session: SessionDep, project: Project, member: Membership, task_id: UUID | None = None
) -> list[TaskOut]:
    assignee = aliased(User)
    creator = aliased(User)
    comments = (
        select(func.count(Comment.id))
        .where(Comment.task_id == ProjectTask.id)
        .correlate(ProjectTask)
        .scalar_subquery()
    )
    query = (
        select(
            ProjectTask,
            assignee.full_name,
            creator.full_name,
            LogframeNode.code,
            LogframeNode.title,
            comments,
        )
        .outerjoin(assignee, assignee.id == ProjectTask.assignee_id)
        .outerjoin(creator, creator.id == ProjectTask.created_by_id)
        .outerjoin(LogframeNode, LogframeNode.id == ProjectTask.activity_id)
        .where(ProjectTask.project_id == project.id)
        .order_by(
            ProjectTask.done_at.is_not(None),
            ProjectTask.due_on.nulls_last(),
            ProjectTask.created_at.desc(),
        )
    )
    if task_id is not None:
        query = query.where(ProjectTask.id == task_id)
    rows = await session.execute(query)
    return [
        TaskOut(
            id=task.id,
            title=task.title,
            assignee_id=task.assignee_id,
            assignee_name=assignee_name,
            created_by_id=task.created_by_id,
            created_by_name=creator_name,
            due_on=task.due_on,
            activity_id=task.activity_id,
            activity_label=f"{code} {title}".strip() if title else None,
            done_at=task.done_at,
            created_at=task.created_at,
            comments=count or 0,
            can_edit=_can_edit(task, member),
            can_delete=_can_delete(task, member),
        )
        for task, assignee_name, creator_name, code, title, count in rows.all()
    ]


# --- Personnes ----------------------------------------------------------------------------


@router.get("/people", response_model=list[PersonOut])
async def list_people(
    org_id: UUID, project_id: UUID, _: AnyMember, session: SessionDep
) -> list[PersonOut]:
    """Personnes que l'on peut citer avec « @ » : l'équipe du projet, sans les lecteurs."""
    project = await svc.get_project(session, org_id, project_id)
    return [
        PersonOut(user_id=uid, full_name=name, role=role.value)
        for uid, name, role in await tasks_svc.people(session, project)
    ]


# --- Tâches -------------------------------------------------------------------------------


@router.get("/tasks", response_model=list[TaskOut])
async def list_tasks(
    org_id: UUID, project_id: UUID, member: AnyMember, session: SessionDep
) -> list[TaskOut]:
    project = await svc.get_project(session, org_id, project_id)
    return await _task_rows(session, project, member)


@router.post("/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(
    org_id: UUID, project_id: UUID, body: TaskIn, member: Writer, session: SessionDep
) -> TaskOut:
    """Tout membre de l'équipe (sauf lecteur) crée une tâche et la confie à n'importe qui de
    l'équipe ; la personne désignée est prévenue."""
    project = await svc.get_project(session, org_id, project_id)
    await _check_person(session, project, body.assignee_id)
    if body.activity_id is not None:
        await _activity(session, project, body.activity_id)
    task = ProjectTask(
        organization_id=org_id,
        project_id=project.id,
        title=body.title.strip(),
        assignee_id=body.assignee_id,
        created_by_id=member.user_id,
        due_on=body.due_on,
        activity_id=body.activity_id,
    )
    session.add(task)
    await session.flush()
    await tasks_svc.notify_task_assigned(session, project, task, member.user_id)
    _log(session, member, "task.created", "project_task", task.id)
    await session.commit()
    await tasks_svc.send_alerts_soon()
    return (await _task_rows(session, project, member, task.id))[0]


@router.patch("/tasks/{task_id}", response_model=TaskOut)
async def update_task(
    org_id: UUID,
    project_id: UUID,
    task_id: UUID,
    body: TaskUpdate,
    member: Writer,
    session: SessionDep,
) -> TaskOut:
    project = await svc.get_project(session, org_id, project_id)
    task = await _task(session, project, task_id)
    if not _can_edit(task, member):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Seuls la personne qui a créé la tâche, celle à qui elle est confiée et les "
            "planificateurs la modifient",
        )
    fields = body.model_fields_set
    if "title" in fields and body.title is not None:
        task.title = body.title.strip()
    if "due_on" in fields:
        task.due_on = body.due_on
    if "activity_id" in fields:
        if body.activity_id is not None:
            await _activity(session, project, body.activity_id)
        task.activity_id = body.activity_id
    reassigned = False
    if "assignee_id" in fields and body.assignee_id != task.assignee_id:
        await _check_person(session, project, body.assignee_id)
        task.assignee_id = body.assignee_id
        reassigned = True
    if "done" in fields and body.done is not None:
        if body.done and task.done_at is None:
            task.done_at = datetime.now(UTC)
            task.done_by_id = member.user_id
        elif not body.done:
            task.done_at = None
            task.done_by_id = None
    if reassigned:
        await session.flush()
        await tasks_svc.notify_task_assigned(session, project, task, member.user_id)
    _log(session, member, "task.updated", "project_task", task.id)
    await session.commit()
    if reassigned:
        await tasks_svc.send_alerts_soon()
    return (await _task_rows(session, project, member, task.id))[0]


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    org_id: UUID, project_id: UUID, task_id: UUID, member: Writer, session: SessionDep
) -> None:
    project = await svc.get_project(session, org_id, project_id)
    task = await _task(session, project, task_id)
    if not _can_delete(task, member):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Seuls la personne qui a créé la tâche et les chefs de projet la suppriment",
        )
    _log(session, member, "task.deleted", "project_task", task.id)
    await session.delete(task)
    await session.commit()


# --- Commentaires -------------------------------------------------------------------------


def _comment_out(
    comment: Comment, author_name: str | None, member: Membership, notified: int = 0
) -> CommentOut:
    return CommentOut(
        id=comment.id,
        author_id=comment.author_id,
        author_name=author_name,
        body=comment.body,
        created_at=comment.created_at,
        can_delete=comment.author_id == member.user_id or member.role == Role.ADMIN,
        notified=notified,
    )


@router.get("/comments", response_model=list[CommentOut])
async def list_comments(
    org_id: UUID,
    project_id: UUID,
    member: AnyMember,
    session: SessionDep,
    activity_id: Annotated[UUID | None, Query()] = None,
    task_id: Annotated[UUID | None, Query()] = None,
) -> list[CommentOut]:
    """Commentaires d'une activité ou d'une tâche, du plus ancien au plus récent."""
    project = await svc.get_project(session, org_id, project_id)
    if (activity_id is None) == (task_id is None):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Indiquez une activité ou une tâche"
        )
    query = (
        select(Comment, User.full_name)
        .outerjoin(User, User.id == Comment.author_id)
        .where(Comment.project_id == project.id)
        .order_by(Comment.created_at)
    )
    if activity_id is not None:
        await _activity(session, project, activity_id)
        query = query.where(Comment.activity_id == activity_id)
    else:
        assert task_id is not None
        await _task(session, project, task_id)
        query = query.where(Comment.task_id == task_id)
    return [_comment_out(c, name, member) for c, name in (await session.execute(query)).all()]


@router.post("/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
async def create_comment(
    org_id: UUID, project_id: UUID, body: CommentIn, member: Writer, session: SessionDep
) -> CommentOut:
    """Le commentaire est transmis par e-mail au responsable de l'activité ou de la tâche et
    aux personnes citées avec « @ »."""
    project = await svc.get_project(session, org_id, project_id)
    target: LogframeNode | ProjectTask
    if body.activity_id is not None:
        target = await _activity(session, project, body.activity_id)
    else:
        assert body.task_id is not None
        target = await _task(session, project, body.task_id)
    mentioned = set(body.mention_ids)
    if not await tasks_svc.check_people(session, project, mentioned):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, NOT_ALLOWED_PERSON)
    comment = Comment(
        organization_id=org_id,
        project_id=project.id,
        activity_id=body.activity_id,
        task_id=body.task_id,
        author_id=member.user_id,
        body=body.body.strip(),
    )
    session.add(comment)
    await session.flush()
    notified = await tasks_svc.notify_comment(
        session, project, comment, target=target, mentioned=mentioned
    )
    _log(session, member, "comment.created", "comment", comment.id)
    await session.commit()
    await session.refresh(comment)
    if notified:
        await tasks_svc.send_alerts_soon()
    name = await session.scalar(select(User.full_name).where(User.id == member.user_id))
    return _comment_out(comment, name, member, notified)


@router.delete("/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(
    org_id: UUID, project_id: UUID, comment_id: UUID, member: AnyMember, session: SessionDep
) -> None:
    project = await svc.get_project(session, org_id, project_id)
    comment = await session.scalar(
        select(Comment).where(Comment.id == comment_id, Comment.project_id == project.id)
    )
    if comment is None:
        raise svc.not_found("Commentaire")
    if comment.author_id != member.user_id and member.role != Role.ADMIN:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Seul l'auteur d'un commentaire peut le supprimer"
        )
    _log(session, member, "comment.deleted", "comment", comment.id)
    await session.delete(comment)
    await session.commit()

"""« Ma journée » de la personne connectée dans une organisation."""

import re
from datetime import UTC, date, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.api.deps import AnyMember, SessionDep
from app.api.tasks import task_rows
from app.models import DaySnooze, LogframeNode, Organization, Project, ProjectTask, TaskStatus
from app.schemas.notification import CommitmentsOut, MyDayOut, SnoozeIn
from app.schemas.task import ActivityChoice, MyTaskIn, MyTaskOut, ProjectActivities
from app.services import audit, commitments
from app.services import my_day as svc
from app.services import projects as projects_svc
from app.services import tasks as tasks_svc

router = APIRouter(prefix="/orgs/{org_id}/my-day", tags=["notifications"])


@router.get("", response_model=MyDayOut)
async def my_day(member: AnyMember, session: SessionDep) -> MyDayOut:
    today = date.today()
    items, snoozed = await svc.build(session, member, today)
    return MyDayOut.model_validate({"today": today, "items": items, "snoozed": snoozed})


@router.post("/snooze", status_code=status.HTTP_204_NO_CONTENT)
async def snooze(body: SnoozeIn, member: AnyMember, session: SessionDep) -> Response:
    """Reporte une proposition d'une semaine."""
    until = date.today() + timedelta(days=svc.SNOOZE_DAYS)
    await session.execute(
        insert(DaySnooze)
        .values(
            organization_id=member.organization_id,
            user_id=member.user_id,
            item_key=body.key,
            until=until,
        )
        .on_conflict_do_update(
            index_elements=["user_id", "organization_id", "item_key"], set_={"until": until}
        )
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Tâches que la personne se donne ------------------------------------------------------

NOT_IN_TEAM = "Vous ne faites pas partie de l'équipe de ce projet"
NOT_AN_ACTIVITY = "Choisissez une activité du projet"


def _natural(code: str) -> list[int | str]:
    """Clé de tri « A1.2 » < « A1.10 »."""
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", code)]


async def _writable_projects(session: SessionDep, member: AnyMember) -> dict[UUID, Project]:
    """Projets en cours où la personne peut se confier une tâche : ceux dont elle fait partie de
    l'équipe (ou sans équipe définie), si son rôle écrit des tâches (pas le lecteur)."""
    if member.role not in tasks_svc.WRITER_ROLES:
        return {}
    projects, mine = await svc.projects_of(session, member.organization_id, member.user_id)
    return {pid: projects[pid] for pid in mine}


@router.get("/activities", response_model=list[ProjectActivities])
async def my_activities(member: AnyMember, session: SessionDep) -> list[ProjectActivities]:
    """Projets et activités non terminées entre lesquels choisir en se donnant une tâche ; les
    activités dont la personne est responsable sont signalées."""
    projects = await _writable_projects(session, member)
    if not projects:
        return []
    by_project: dict[UUID, list[ActivityChoice]] = {pid: [] for pid in projects}
    for node in await session.scalars(
        select(LogframeNode).where(
            LogframeNode.project_id.in_(projects),
            LogframeNode.level.in_(projects_svc.ACTIVITY_LEVELS),
            LogframeNode.status != TaskStatus.DONE,
        )
    ):
        by_project[node.project_id].append(
            ActivityChoice(
                id=node.id,
                code=node.code,
                title=node.title,
                level=node.level.value,
                planned_start=node.planned_start,
                planned_end=node.planned_end,
                status=node.status.value,
                mine=node.responsible_id == member.user_id,
            )
        )
    out = []
    for pid, project in projects.items():
        activities = sorted(by_project[pid], key=lambda a: (_natural(a.code), a.title))
        if activities:
            out.append(
                ProjectActivities(
                    id=pid,
                    code=project.code,
                    title=project.title,
                    activities=activities,
                )
            )
    out.sort(key=lambda p: (_natural(p.code), p.title))
    return out


async def _my_task_rows(
    session: SessionDep, member: AnyMember, *conditions: object
) -> list[MyTaskOut]:
    projects, _ = await svc.projects_of(session, member.organization_id, member.user_id)
    if not projects:
        return []
    rows = await task_rows(
        session,
        member,
        ProjectTask.project_id.in_(projects),
        ProjectTask.assignee_id == member.user_id,
        *conditions,
    )
    return [
        MyTaskOut(
            **row.model_dump(),
            project_code=projects[row.project_id].code,
            project_title=projects[row.project_id].title,
        )
        for row in rows
    ]


@router.get("/tasks", response_model=list[MyTaskOut])
async def my_tasks(member: AnyMember, session: SessionDep) -> list[MyTaskOut]:
    """Tâches confiées à la personne (par elle-même ou par un collègue) et pas encore terminées,
    dans les projets en cours de l'espace, les plus proches de leur échéance d'abord."""
    return await _my_task_rows(session, member, ProjectTask.done_at.is_(None))


@router.post("/tasks", response_model=MyTaskOut, status_code=status.HTTP_201_CREATED)
async def give_myself_a_task(body: MyTaskIn, member: AnyMember, session: SessionDep) -> MyTaskOut:
    """La personne se donne une tâche rattachée à une activité d'un projet de son équipe. Elle
    figure aussi dans l'onglet « Tâches » du projet et compte dans son timesheet."""
    projects = await _writable_projects(session, member)
    project = projects.get(body.project_id)
    if project is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, NOT_IN_TEAM)
    node = await session.scalar(
        select(LogframeNode).where(
            LogframeNode.id == body.activity_id, LogframeNode.project_id == body.project_id
        )
    )
    if node is None or node.level not in projects_svc.ACTIVITY_LEVELS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, NOT_AN_ACTIVITY)
    task = ProjectTask(
        organization_id=member.organization_id,
        project_id=body.project_id,
        title=body.title.strip(),
        assignee_id=member.user_id,
        created_by_id=member.user_id,
        due_on=body.due_on,
        activity_id=node.id,
        assigned_at=datetime.now(UTC),
    )
    session.add(task)
    await session.flush()
    audit.record(
        session,
        organization_id=member.organization_id,
        actor_id=member.user_id,
        action="task.created",
        entity_type="project_task",
        entity_id=task.id,
        data={"from": "my_day"},
    )
    await session.commit()
    return (await _my_task_rows(session, member, ProjectTask.id == task.id))[0]


commitments_router = APIRouter(prefix="/orgs/{org_id}/commitments", tags=["notifications"])


@commitments_router.get("", response_model=CommitmentsOut)
async def member_commitments(
    org_id: UUID,
    member: AnyMember,
    session: SessionDep,
    days: Annotated[int, Query(ge=30, le=365)] = commitments.DEFAULT_DAYS,
) -> CommitmentsOut:
    """Engagements tenus par les membres visibles : soi-même, et pour l'administrateur ou le
    chef de projet, les membres de ses équipes. Ni note ni classement."""
    today = date.today()
    start = today - timedelta(days=days)
    org = await session.get_one(Organization, org_id)
    if not org.member_tracking:
        return CommitmentsOut(enabled=False, period_start=start, period_end=today, members=[])
    visible = await commitments.visible_members(session, member)
    rows = await commitments.sheets(session, org_id, visible, today, days)
    if visible - {member.user_id}:
        # Consulter la fiche d'autres personnes est tracé.
        audit.record(
            session,
            organization_id=org_id,
            actor_id=member.user_id,
            action="commitments.viewed",
            entity_type="organization",
            entity_id=org_id,
            data={"members": len(visible), "days": days},
        )
        await session.commit()
    return CommitmentsOut.model_validate(
        {"enabled": True, "period_start": start, "period_end": today, "members": rows}
    )

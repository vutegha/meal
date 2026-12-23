import asyncio
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import AnyMember, SessionDep, require_membership
from app.documents.render import to_docx, to_pdf
from app.models import (
    PARENT_LEVEL,
    Aggregation,
    BudgetLine,
    Expense,
    Indicator,
    IndicatorValue,
    LogframeNode,
    Membership,
    NodeLevel,
    Organization,
    Project,
    ProjectMember,
    Role,
    TaskStatus,
    User,
)
from app.schemas.project import (
    AutoPlanIn,
    AutoPlanOut,
    AutoPlanResult,
    BudgetLineIn,
    BudgetLineOut,
    BudgetLineUpdate,
    BudgetSummary,
    ExchangeRate,
    ExpenseIn,
    ExpenseOut,
    FormProposal,
    IndicatorEntryIn,
    IndicatorIn,
    IndicatorOut,
    IndicatorUpdate,
    IndicatorValueIn,
    IndicatorValueOut,
    IttOut,
    IttStep,
    LogframeCheck,
    NodeIn,
    NodeOut,
    NodeTree,
    NodeUpdate,
    PlanItemOut,
    ProgressIn,
    ProjectIn,
    ProjectOut,
    ProjectUpdate,
    ReportingDeadline,
    ScheduleChangeOut,
    TeamIn,
    TeamMemberOut,
    TeamOut,
)
from app.services import (
    assignment,
    audit,
    billing,
    form_indicator,
    itt,
    itt_document,
    occurrences,
    planning_mail,
    schedule_history,
    scoping,
)
from app.services import projects as svc
from app.services.export import logframe_document, logframe_workbook

router = APIRouter(prefix="/orgs/{org_id}/projects", tags=["projets"])

# Qui peut modifier quoi.
PLANNER_ROLES = (Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER)
Planner = Annotated[Membership, Depends(require_membership(*PLANNER_ROLES))]
DOCUMENT_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}
FinanceEditor = Annotated[
    Membership, Depends(require_membership(Role.ADMIN, Role.PROJECT_MANAGER, Role.FINANCE))
]
Collector = Annotated[
    Membership,
    Depends(
        require_membership(Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER, Role.FIELD_AGENT)
    ),
]
ProjectAdmin = Annotated[Membership, Depends(require_membership(Role.ADMIN, Role.PROJECT_MANAGER))]

# Lectures alignées sur les onglets de l'écran (frontend/src/lib/access.ts) : l'API ne donne pas
# à un rôle ce que son menu ne lui montre pas.
BUDGET_READERS = (Role.ADMIN, Role.PROJECT_MANAGER, Role.FINANCE, Role.VIEWER)
BudgetReader = Annotated[Membership, Depends(require_membership(*BUDGET_READERS))]
LogframeReader = Annotated[
    Membership,
    Depends(
        require_membership(
            Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER, Role.FINANCE, Role.VIEWER
        )
    ),
]
LessonReader = Annotated[
    Membership,
    Depends(require_membership(Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER, Role.VIEWER)),
]


def _log(
    session: SessionDep,
    member: Membership,
    action: str,
    entity_type: str,
    entity_id: UUID,
    data: dict[str, Any] | None = None,
) -> None:
    audit.record(
        session,
        organization_id=member.organization_id,
        actor_id=member.user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        data=data,
    )


async def _flush(session: SessionDep, conflict: str) -> None:
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, conflict) from exc


# --- Projets ---------------------------------------------------------------


@router.get("", response_model=list[ProjectOut])
async def list_projects(
    org_id: UUID, member: AnyMember, session: SessionDep, archived: bool = False
) -> list[Project]:
    """Projets en cours ; `archived=true` donne seulement les projets archivés. Avec l'accès
    limité aux projets de l'équipe, seulement ceux que la personne voit."""
    query = (
        select(Project)
        .where(
            Project.organization_id == org_id,
            Project.archived_at.is_not(None) if archived else Project.archived_at.is_(None),
        )
        .order_by(Project.code)
    )
    visible = await scoping.visible_projects(session, member)
    if visible is not None:
        query = query.where(Project.id.in_(visible))
    return list(await session.scalars(query))


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(
    org_id: UUID, body: ProjectIn, member: ProjectAdmin, session: SessionDep
) -> Project:
    await billing.ensure_can_create_project(session, org_id)
    project = Project(organization_id=org_id, **body.model_dump())
    session.add(project)
    await _flush(session, "Un projet porte déjà ce code")
    _log(session, member, "project.created", "project", project.id, {"code": body.code})
    await session.commit()
    return project


@router.get("/{project_id}", response_model=ProjectOut)
async def get_project(org_id: UUID, project_id: UUID, _: AnyMember, session: SessionDep) -> Project:
    return await svc.get_project(session, org_id, project_id)


@router.patch("/{project_id}", response_model=ProjectOut)
async def update_project(
    org_id: UUID, project_id: UUID, body: ProjectUpdate, member: ProjectAdmin, session: SessionDep
) -> Project:
    project = await svc.get_project(session, org_id, project_id)
    changes = body.model_dump(exclude_unset=True)
    for field, value in changes.items():
        if value is None and field not in {"start_date", "end_date"}:
            continue
        setattr(project, field, value)
    if project.start_date and project.end_date and project.end_date < project.start_date:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "La date de fin doit suivre la date de début"
        )
    await _flush(session, "Un projet porte déjà ce code")
    _log(
        session,
        member,
        "project.updated",
        "project",
        project.id,
        body.model_dump(mode="json", exclude_unset=True),
    )
    await session.commit()
    await session.refresh(project)
    return project


# Un projet ne se supprime pas : il s'archive (lecture seule, hors des listes et des rappels)
# et se désarchive. Les preuves, rapports et budgets restent pour les bailleurs et les audits.
@router.post("/{project_id}/archive", response_model=ProjectOut)
async def archive_project(
    org_id: UUID, project_id: UUID, member: ProjectAdmin, session: SessionDep
) -> Project:
    project = await svc.get_project(session, org_id, project_id)
    if project.archived_at is None:
        project.archived_at = datetime.now(UTC)
        _log(session, member, "project.archived", "project", project.id, {"code": project.code})
        await session.commit()
        await session.refresh(project)
    return project


@router.post("/{project_id}/unarchive", response_model=ProjectOut)
async def unarchive_project(
    org_id: UUID, project_id: UUID, member: ProjectAdmin, session: SessionDep
) -> Project:
    project = await svc.get_project(session, org_id, project_id)
    if project.archived_at is not None:
        project.archived_at = None
        _log(session, member, "project.unarchived", "project", project.id, {"code": project.code})
        await session.commit()
        await session.refresh(project)
    return project


@router.get("/{project_id}/export.xlsx", response_class=Response)
async def export_project(
    org_id: UUID, project_id: UUID, member: LogframeReader, session: SessionDep
) -> Response:
    project = await svc.get_project(session, org_id, project_id)
    content = await logframe_workbook(
        session, project, include_budget=member.role in BUDGET_READERS
    )
    _log(session, member, "export.project", "project", project.id, {"format": "xlsx"})
    await session.commit()
    filename = f"cadre-logique-{project.code}.xlsx"
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{project_id}/export.{fmt}", response_class=Response)
async def export_project_document(
    org_id: UUID, project_id: UUID, fmt: str, member: LogframeReader, session: SessionDep
) -> Response:
    if fmt not in DOCUMENT_TYPES:
        raise svc.not_found("Format")
    project = await svc.get_project(session, org_id, project_id)
    document = await logframe_document(
        session, project, include_budget=member.role in BUDGET_READERS
    )
    content = await asyncio.to_thread(to_docx if fmt == "docx" else to_pdf, document)
    _log(session, member, "export.project", "project", project.id, {"format": fmt})
    await session.commit()
    return Response(
        content,
        media_type=DOCUMENT_TYPES[fmt],
        headers={
            "Content-Disposition": f'attachment; filename="cadre-logique-{project.code}.{fmt}"'
        },
    )


# --- Cadre logique --------------------------------------------------------


@router.get("/{project_id}/logframe", response_model=list[NodeTree])
async def get_logframe(
    org_id: UUID, project_id: UUID, _: AnyMember, session: SessionDep
) -> list[NodeTree]:
    project = await svc.get_project(session, org_id, project_id)
    return svc.build_tree(await svc.list_nodes(session, project.id))


@router.get("/{project_id}/logframe/check", response_model=LogframeCheck)
async def check_logframe(
    org_id: UUID, project_id: UUID, _: AnyMember, session: SessionDep
) -> LogframeCheck:
    project = await svc.get_project(session, org_id, project_id)
    nodes = await svc.list_nodes(session, project.id)
    indicators = await svc.list_indicators(session, project.id)
    measured = {i.node_id for i in indicators}
    budgeted = set(
        await session.scalars(
            select(BudgetLine.activity_id).where(BudgetLine.project_id == project.id).distinct()
        )
    )
    return LogframeCheck(
        nodes_without_indicator=[
            NodeOut.model_validate(n)
            for n in nodes
            if n.level in (NodeLevel.GOAL, NodeLevel.OUTCOME, NodeLevel.OUTPUT)
            and n.id not in measured
        ],
        indicators_without_source=await svc.indicator_outs(
            session, [i for i in indicators if not i.source_of_verification.strip()]
        ),
        activities_without_budget=[
            NodeOut.model_validate(n)
            for n in nodes
            if n.level in svc.ACTIVITY_LEVELS and n.id not in budgeted
        ],
    )


@router.post(
    "/{project_id}/logframe/nodes", response_model=NodeOut, status_code=status.HTTP_201_CREATED
)
async def create_node(
    org_id: UUID, project_id: UUID, body: NodeIn, member: Planner, session: SessionDep
) -> LogframeNode:
    project = await svc.get_project(session, org_id, project_id)
    expected_parent = PARENT_LEVEL[body.level]
    if body.parent_id is None:
        if expected_parent is not None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Un élément de niveau « {body.level.value} » doit avoir un parent "
                f"de niveau « {expected_parent.value} »",
            )
    else:
        parent = await svc.get_node(session, project, body.parent_id)
        if parent.level != expected_parent:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Un élément de niveau « {body.level.value} » ne peut pas être rattaché "
                f"à un élément de niveau « {parent.level.value} »",
            )
    if body.responsible_id is not None:
        _activity_only(body.level)
        await _check_owner(session, org_id, body.responsible_id)
    position = (
        body.position
        if body.position is not None
        else await svc.next_position(session, project.id, body.parent_id)
    )
    node = LogframeNode(
        organization_id=org_id,
        project_id=project.id,
        **body.model_dump(exclude={"position"}),
        position=position,
    )
    session.add(node)
    await session.flush()
    if node.responsible_id is not None:
        await assignment.notify_assigned(
            session, project, node, node.responsible_id, actor_id=member.user_id
        )
    _log(
        session,
        member,
        "logframe.node_created",
        "logframe_node",
        node.id,
        {"level": body.level.value, "title": body.title},
    )
    await session.commit()
    return node


@router.patch("/{project_id}/logframe/nodes/{node_id}", response_model=NodeOut)
async def update_node(
    org_id: UUID,
    project_id: UUID,
    node_id: UUID,
    body: NodeUpdate,
    member: Planner,
    session: SessionDep,
) -> LogframeNode:
    project = await svc.get_project(session, org_id, project_id)
    node = await svc.get_node(session, project, node_id)
    before = schedule_history.snapshot(node)
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    changes.pop("periods", None)
    # Les dates du chronogramme peuvent être effacées (null) ; elles vont toujours par paire.
    schedule = body.model_dump(include={"planned_start", "planned_end"}, exclude_unset=True)
    if body.periods is not None:
        # Activité répétée : ses périodes remplacent la période unique.
        _schedulable(node.level)
        periods = _normalized([(p.start, p.end) for p in body.periods])
        occurrences.set_periods(node, periods)
        changes.update(
            periods=node.periods, planned_start=node.planned_start, planned_end=node.planned_end
        )
        schedule = {}
    if schedule:
        # Une seule période : l'activité cesse d'être répétée.
        changes["periods"] = None
        _schedulable(node.level)
        start = schedule.get("planned_start", node.planned_start)
        end = schedule.get("planned_end", node.planned_end)
        if (start is None) != (end is None):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Indiquez à la fois le début et la fin de la période",
            )
        if start and end and end < start:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "La date de fin doit suivre la date de début",
            )
        changes.update(schedule)
    tracking = body.model_dump(include={"responsible_id", "actual_end"}, exclude_unset=True)
    if tracking or body.status is not None:
        _activity_only(node.level)
    if "responsible_id" in tracking:
        await _check_owner(session, org_id, tracking["responsible_id"])
    changes.update(tracking)
    if body.status is not None:
        changes.update(
            _progress(
                node,
                body.status,
                tracking.get("actual_end", node.actual_end),
                body.hours_spent,
            )
        )
    previous_owner = node.responsible_id
    for field, value in changes.items():
        setattr(node, field, value)
    schedule_history.record(session, node, before, source="manual", user_id=member.user_id)
    if node.responsible_id is not None and node.responsible_id != previous_owner:
        await assignment.notify_assigned(
            session, project, node, node.responsible_id, actor_id=member.user_id
        )
    _log(
        session,
        member,
        "logframe.node_updated",
        "logframe_node",
        node.id,
        {k: _plain(v) for k, v in changes.items()},
    )
    await session.commit()
    await session.refresh(node)
    return node


def _schedulable(level: NodeLevel) -> None:
    if level not in svc.ACTIVITY_LEVELS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Seules les activités se placent au chronogramme",
        )


def _normalized(periods: list[tuple[date, date]]) -> list[tuple[date, date]]:
    try:
        return occurrences.normalize(periods)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc


def _plain(value: Any) -> Any:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def _activity_only(level: NodeLevel) -> None:
    if level not in svc.ACTIVITY_LEVELS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Seules les activités ont un responsable et un avancement",
        )


def _progress(
    node: LogframeNode, new: TaskStatus, actual_end: date | None, hours: float | None = None
) -> dict[str, Any]:
    """État, dates réelles et heures déclarées.

    - « en cours » pose la date de démarrage réel (aujourd'hui) si elle manque ;
    - « terminé » pose la date de fin réelle (aujourd'hui par défaut) et garde les heures
      déclarées ;
    - « à faire » efface les dates réelles et les heures.
    """
    today = date.today()
    if new == TaskStatus.DONE:
        changes: dict[str, Any] = {
            "status": new,
            "actual_end": actual_end or node.actual_end or today,
        }
        if hours is not None:
            changes["hours_spent"] = Decimal(str(round(hours, 2)))
        return changes
    if new == TaskStatus.IN_PROGRESS:
        return {"status": new, "actual_end": None, "actual_start": node.actual_start or today}
    return {"status": new, "actual_end": None, "actual_start": None, "hours_spent": None}


@router.patch("/{project_id}/activities/{node_id}/progress", response_model=NodeOut)
async def update_progress(
    org_id: UUID,
    project_id: UUID,
    node_id: UUID,
    body: ProgressIn,
    member: AnyMember,
    session: SessionDep,
) -> LogframeNode:
    """Le responsable d'une activité (quel que soit son rôle) et les planificateurs tiennent son
    avancement."""
    project = await svc.get_project(session, org_id, project_id)
    node = await svc.get_node(session, project, node_id)
    _activity_only(node.level)
    if member.role not in PLANNER_ROLES and node.responsible_id != member.user_id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Seul le responsable de l'activité ou un planificateur peut en changer l'état",
        )
    changes = _progress(node, body.status, body.actual_end, body.hours_spent)
    for field, value in changes.items():
        setattr(node, field, value)
    _log(
        session,
        member,
        "logframe.progress_updated",
        "logframe_node",
        node.id,
        {k: _plain(v) for k, v in changes.items()},
    )
    await session.commit()
    await session.refresh(node)
    return node


# --- Équipe du projet ----------------------------------------------------------


async def _team(session: SessionDep, org_id: UUID, project: Project) -> TeamOut:
    team = set(
        await session.scalars(
            select(ProjectMember.user_id).where(ProjectMember.project_id == project.id)
        )
    )
    rows = await session.execute(
        select(Membership.user_id, Membership.role, User.full_name)
        .join(User, User.id == Membership.user_id)
        .where(Membership.organization_id == org_id, User.is_active.is_(True))
        .order_by(User.full_name)
    )
    return TeamOut(
        defined=bool(team),
        auto_assign=project.auto_assign,
        members=[
            TeamMemberOut(user_id=user_id, full_name=name, role=role.value, in_team=user_id in team)
            for user_id, role, name in rows.all()
        ],
    )


@router.get("/{project_id}/team", response_model=TeamOut)
async def get_team(org_id: UUID, project_id: UUID, _: AnyMember, session: SessionDep) -> TeamOut:
    project = await svc.get_project(session, org_id, project_id)
    return await _team(session, org_id, project)


@router.put("/{project_id}/team", response_model=TeamOut)
async def set_team(
    org_id: UUID, project_id: UUID, body: TeamIn, member: ProjectAdmin, session: SessionDep
) -> TeamOut:
    """Remplace l'équipe du projet ; une liste vide revient à « tous les membres »."""
    project = await svc.get_project(session, org_id, project_id)
    wanted = set(body.user_ids)
    members = set(
        await session.scalars(
            select(Membership.user_id).where(
                Membership.organization_id == org_id, Membership.user_id.in_(wanted)
            )
        )
    )
    if wanted - members:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Les membres de l'équipe doivent être membres de l'organisation",
        )
    current = {
        row.user_id: row
        for row in await session.scalars(
            select(ProjectMember).where(ProjectMember.project_id == project.id)
        )
    }
    for user_id, row in current.items():
        if user_id not in wanted:
            await session.delete(row)
    for user_id in wanted - set(current):
        session.add(ProjectMember(organization_id=org_id, project_id=project.id, user_id=user_id))
    if body.auto_assign is not None:
        project.auto_assign = body.auto_assign
    _log(
        session,
        member,
        "project.team_updated",
        "project",
        project.id,
        {"members": len(wanted), "auto_assign": project.auto_assign},
    )
    await session.commit()
    return await _team(session, org_id, project)


# --- Planification et attribution automatiques ------------------------------------


@router.get("/{project_id}/auto-plan", response_model=AutoPlanOut)
async def preview_auto_plan(
    org_id: UUID, project_id: UUID, _: Planner, session: SessionDep
) -> AutoPlanOut:
    """Ce que Trasséo propose : dates des activités qui n'en ont pas, responsable de celles qui
    n'en ont pas. Rien n'est enregistré."""
    project = await svc.get_project(session, org_id, project_id)
    items = await assignment.plan(session, project, date.today())
    return AutoPlanOut(
        items=[PlanItemOut(**item.out()) for item in items],
        can_plan_dates=project.end_date is not None,
    )


@router.get(
    "/{project_id}/logframe/nodes/{node_id}/schedule-history",
    response_model=list[ScheduleChangeOut],
)
async def node_schedule_history(
    org_id: UUID, project_id: UUID, node_id: UUID, _: AnyMember, session: SessionDep
) -> list[dict[str, Any]]:
    """Changements de dates de l'activité, du plus récent au plus ancien."""
    project = await svc.get_project(session, org_id, project_id)
    node = await svc.get_node(session, project, node_id)
    return await schedule_history.history(session, node)


@router.post("/{project_id}/auto-plan", response_model=AutoPlanResult)
async def apply_auto_plan(
    org_id: UUID, project_id: UUID, body: AutoPlanIn, member: Planner, session: SessionDep
) -> AutoPlanResult:
    """Enregistre les propositions retenues ; chaque responsable désigné est prévenu."""
    project = await svc.get_project(session, org_id, project_id)
    updated = 0
    assigned: set[UUID] = set()
    for choice in body.items:
        node = await svc.get_node(session, project, choice.node_id)
        _activity_only(node.level)
        if node.status == TaskStatus.DONE:
            continue
        start, end = choice.planned_start, choice.planned_end
        if (start is None) != (end is None) or (start and end and end < start):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Indiquez à la fois le début et la fin, la fin après le début",
            )
        changed = False
        before = schedule_history.snapshot(node)
        if choice.periods is not None:
            periods = _normalized([(p.start, p.end) for p in choice.periods])
            if periods and periods != occurrences.occurrences(node):
                occurrences.set_periods(node, periods)
                changed = True
        elif start and end and (start, end) != (node.planned_start, node.planned_end):
            node.planned_start, node.planned_end = start, end
            node.periods = None
            changed = True
        schedule_history.record(
            session,
            node,
            before,
            source=body.source,
            reasons=choice.reasons,
            user_id=member.user_id,
        )
        owner = choice.responsible_id
        if owner is not None and owner != node.responsible_id:
            await _check_owner(session, org_id, owner)
            node.responsible_id = owner
            await assignment.notify_assigned(session, project, node, owner, actor_id=member.user_id)
            if owner != member.user_id:
                assigned.add(owner)
            changed = True
        updated += changed
    _log(session, member, "logframe.auto_planned", "project", project.id, {"updated": updated})
    await session.commit()
    if assigned:
        # Chaque personne désignée reçoit tout de suite son planning du projet par e-mail.
        await planning_mail.send_assignments(session, project, assigned)
        await session.commit()
    return AutoPlanResult(updated=updated)


@router.delete("/{project_id}/logframe/nodes/{node_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_node(
    org_id: UUID, project_id: UUID, node_id: UUID, member: Planner, session: SessionDep
) -> None:
    project = await svc.get_project(session, org_id, project_id)
    node = await svc.get_node(session, project, node_id)
    _log(
        session,
        member,
        "logframe.node_deleted",
        "logframe_node",
        node.id,
        {"level": node.level.value, "title": node.title},
    )
    await session.delete(node)
    await session.commit()


# --- Budget -----------------------------------------------------------------


async def _check_activity(session: SessionDep, project: Project, activity_id: UUID | None) -> None:
    if activity_id is None:
        return
    node = await svc.get_node(session, project, activity_id)
    if node.level not in svc.ACTIVITY_LEVELS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Une ligne budgétaire se rattache à une activité ou une sous-activité",
        )


async def _get_line(session: SessionDep, project: Project, line_id: UUID) -> BudgetLine:
    line = await session.scalar(
        select(BudgetLine).where(BudgetLine.id == line_id, BudgetLine.project_id == project.id)
    )
    if line is None:
        raise svc.not_found("Ligne budgétaire")
    return line


@router.get("/{project_id}/budget/lines", response_model=list[BudgetLineOut])
async def list_budget_lines(
    org_id: UUID, project_id: UUID, member: AnyMember, session: SessionDep
) -> list[BudgetLineOut]:
    project = await svc.get_project(session, org_id, project_id)
    lines = await session.scalars(
        select(BudgetLine)
        .where(BudgetLine.project_id == project.id)
        .order_by(BudgetLine.donor_line_code, BudgetLine.created_at)
    )
    spent = await svc.spent_by_line(session, project.id)
    out = [svc.budget_line_out(line, spent.get(line.id)) for line in lines]
    if member.role not in BUDGET_READERS:
        # Chargé MEAL, agent de terrain : les lignes servent à rattacher une dépense, sans les
        # montants du budget (onglet Budget réservé à la direction, à la finance et au lecteur).
        zero = Decimal(0)
        out = [
            line.model_copy(
                update={
                    "quantity": zero,
                    "unit_cost": zero,
                    "frequency": zero,
                    "planned": zero,
                    "spent": zero,
                }
            )
            for line in out
        ]
    return out


@router.put("/{project_id}/exchange-rates", response_model=ProjectOut)
async def set_exchange_rates(
    org_id: UUID,
    project_id: UUID,
    body: list[ExchangeRate],
    member: FinanceEditor,
    session: SessionDep,
) -> Project:
    project = await svc.get_project(session, org_id, project_id)
    if any(r.currency == project.currency for r in body):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"{project.currency} est déjà la devise du projet",
        )
    keys = [(r.currency, r.valid_from) for r in body]
    if len(set(keys)) != len(keys):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Deux taux pour la même devise et la même date"
        )
    rates = sorted(body, key=lambda r: (r.currency, r.valid_from))
    project.exchange_rates = [r.model_dump(mode="json") for r in rates]
    _log(
        session,
        member,
        "budget.exchange_rates_updated",
        "project",
        project.id,
        {"rates": project.exchange_rates},
    )
    await session.commit()
    await session.refresh(project)
    return project


@router.put("/{project_id}/reporting-schedule", response_model=ProjectOut)
async def set_reporting_schedule(
    org_id: UUID,
    project_id: UUID,
    body: list[ReportingDeadline],
    member: Planner,
    session: SessionDep,
) -> Project:
    """Calendrier des rapports dus au bailleur : Trasséo rappelle les échéances."""
    project = await svc.get_project(session, org_id, project_id)
    if len(body) > 120:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "120 échéances au plus")
    keys = [(d.kind, d.period_start, d.period_end) for d in body]
    if len(set(keys)) != len(keys):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Deux échéances pour la même période"
        )
    rows = sorted(body, key=lambda d: (d.due_date, d.period_start))
    project.reporting_schedule = [d.model_dump(mode="json") for d in rows]
    _log(
        session,
        member,
        "project.reporting_schedule_updated",
        "project",
        project.id,
        {"deadlines": len(rows)},
    )
    await session.commit()
    await session.refresh(project)
    return project


@router.get("/{project_id}/budget/summary", response_model=BudgetSummary)
async def get_budget_summary(
    org_id: UUID, project_id: UUID, _: AnyMember, session: SessionDep
) -> BudgetSummary:
    project = await svc.get_project(session, org_id, project_id)
    return await svc.budget_summary(session, project)


@router.post(
    "/{project_id}/budget/lines",
    response_model=BudgetLineOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_budget_line(
    org_id: UUID, project_id: UUID, body: BudgetLineIn, member: FinanceEditor, session: SessionDep
) -> BudgetLineOut:
    project = await svc.get_project(session, org_id, project_id)
    await _check_activity(session, project, body.activity_id)
    line = BudgetLine(organization_id=org_id, project_id=project.id, **body.model_dump())
    session.add(line)
    await session.flush()
    _log(
        session,
        member,
        "budget.line_created",
        "budget_line",
        line.id,
        {"label": body.label, "planned": str(line.planned)},
    )
    await session.commit()
    return svc.budget_line_out(line, None)


@router.patch("/{project_id}/budget/lines/{line_id}", response_model=BudgetLineOut)
async def update_budget_line(
    org_id: UUID,
    project_id: UUID,
    line_id: UUID,
    body: BudgetLineUpdate,
    member: FinanceEditor,
    session: SessionDep,
) -> BudgetLineOut:
    project = await svc.get_project(session, org_id, project_id)
    line = await _get_line(session, project, line_id)
    changes = body.model_dump(exclude_unset=True)
    if "activity_id" in changes:
        await _check_activity(session, project, body.activity_id)
    for field, value in changes.items():
        if value is None and field != "activity_id":
            continue
        setattr(line, field, value)
    _log(
        session,
        member,
        "budget.line_updated",
        "budget_line",
        line.id,
        body.model_dump(mode="json", exclude_unset=True),
    )
    await session.commit()
    await session.refresh(line)
    spent = await svc.spent_by_line(session, project.id)
    return svc.budget_line_out(line, spent.get(line.id))


@router.delete("/{project_id}/budget/lines/{line_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_budget_line(
    org_id: UUID, project_id: UUID, line_id: UUID, member: FinanceEditor, session: SessionDep
) -> None:
    project = await svc.get_project(session, org_id, project_id)
    line = await _get_line(session, project, line_id)
    _log(session, member, "budget.line_deleted", "budget_line", line.id, {"label": line.label})
    await session.delete(line)
    await session.commit()


@router.get("/{project_id}/budget/lines/{line_id}/expenses", response_model=list[ExpenseOut])
async def list_expenses(
    org_id: UUID, project_id: UUID, line_id: UUID, _: BudgetReader, session: SessionDep
) -> list[Expense]:
    project = await svc.get_project(session, org_id, project_id)
    line = await _get_line(session, project, line_id)
    rows = await session.scalars(
        select(Expense).where(Expense.budget_line_id == line.id).order_by(Expense.spent_on)
    )
    return list(rows)


@router.post(
    "/{project_id}/budget/lines/{line_id}/expenses",
    response_model=ExpenseOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_expense(
    org_id: UUID,
    project_id: UUID,
    line_id: UUID,
    body: ExpenseIn,
    member: FinanceEditor,
    session: SessionDep,
) -> Expense:
    project = await svc.get_project(session, org_id, project_id)
    line = await _get_line(session, project, line_id)
    fields = body.model_dump(exclude={"amount", "currency", "exchange_rate"})
    money = svc.convert_expense(
        project, body.amount, body.currency, body.exchange_rate, body.spent_on
    )
    expense = Expense(organization_id=org_id, budget_line_id=line.id, **fields, **money)
    session.add(expense)
    await session.flush()
    _log(
        session,
        member,
        "budget.expense_recorded",
        "expense",
        expense.id,
        {"line": line.label, "amount": str(expense.amount)},
    )
    await session.commit()
    return expense


@router.delete(
    "/{project_id}/budget/lines/{line_id}/expenses/{expense_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_expense(
    org_id: UUID,
    project_id: UUID,
    line_id: UUID,
    expense_id: UUID,
    member: FinanceEditor,
    session: SessionDep,
) -> None:
    project = await svc.get_project(session, org_id, project_id)
    line = await _get_line(session, project, line_id)
    expense = await session.scalar(
        select(Expense).where(Expense.id == expense_id, Expense.budget_line_id == line.id)
    )
    if expense is None:
        raise svc.not_found("Dépense")
    _log(
        session,
        member,
        "budget.expense_deleted",
        "expense",
        expense.id,
        {"line": line.label, "amount": str(expense.amount)},
    )
    await session.delete(expense)
    await session.commit()


# --- Indicateurs -----------------------------------------------------------


async def _get_indicator(session: SessionDep, project: Project, indicator_id: UUID) -> Indicator:
    indicator = await session.scalar(
        select(Indicator).where(Indicator.id == indicator_id, Indicator.project_id == project.id)
    )
    if indicator is None:
        raise svc.not_found("Indicateur")
    return indicator


async def _check_owner(session: SessionDep, org_id: UUID, owner_id: UUID | None) -> None:
    if owner_id is None:
        return
    member = await session.scalar(
        select(Membership.id).where(
            Membership.organization_id == org_id, Membership.user_id == owner_id
        )
    )
    if member is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Le responsable doit être membre de l'organisation",
        )


@router.get("/{project_id}/indicators", response_model=list[IndicatorOut])
async def list_indicators(
    org_id: UUID, project_id: UUID, _: AnyMember, session: SessionDep
) -> list[IndicatorOut]:
    project = await svc.get_project(session, org_id, project_id)
    return await svc.indicator_outs(session, await svc.list_indicators(session, project.id))


@router.post(
    "/{project_id}/indicators", response_model=IndicatorOut, status_code=status.HTTP_201_CREATED
)
async def create_indicator(
    org_id: UUID, project_id: UUID, body: IndicatorIn, member: Planner, session: SessionDep
) -> IndicatorOut:
    project = await svc.get_project(session, org_id, project_id)
    await svc.get_node(session, project, body.node_id)
    await _check_owner(session, org_id, body.owner_id)
    if body.form_rule:
        await form_indicator.check_rule(session, project, body.disaggregations, body.form_rule)
    indicator = Indicator(organization_id=org_id, project_id=project.id, **body.model_dump())
    session.add(indicator)
    await session.flush()
    _log(session, member, "indicator.created", "indicator", indicator.id, {"name": body.name})
    await session.commit()
    return await svc.indicator_out(session, await _get_indicator(session, project, indicator.id))


@router.patch("/{project_id}/indicators/{indicator_id}", response_model=IndicatorOut)
async def update_indicator(
    org_id: UUID,
    project_id: UUID,
    indicator_id: UUID,
    body: IndicatorUpdate,
    member: Planner,
    session: SessionDep,
) -> IndicatorOut:
    project = await svc.get_project(session, org_id, project_id)
    indicator = await _get_indicator(session, project, indicator_id)
    changes = body.model_dump(exclude_unset=True)
    nullable = {"baseline", "target", "owner_id", "form_rule"}
    if body.form_rule:
        dimensions = (
            body.disaggregations if body.disaggregations is not None else indicator.disaggregations
        )
        await form_indicator.check_rule(session, project, dimensions, body.form_rule)
    if changes.get("node_id"):
        await svc.get_node(session, project, changes["node_id"])
    if "owner_id" in changes:
        await _check_owner(session, org_id, body.owner_id)
    for field, value in changes.items():
        if value is None and field not in nullable:
            continue
        setattr(indicator, field, value)
    _log(
        session,
        member,
        "indicator.updated",
        "indicator",
        indicator.id,
        body.model_dump(mode="json", exclude_unset=True),
    )
    await session.commit()
    session.expunge(indicator)
    return await svc.indicator_out(session, await _get_indicator(session, project, indicator_id))


@router.delete("/{project_id}/indicators/{indicator_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_indicator(
    org_id: UUID, project_id: UUID, indicator_id: UUID, member: Planner, session: SessionDep
) -> None:
    project = await svc.get_project(session, org_id, project_id)
    indicator = await _get_indicator(session, project, indicator_id)
    _log(session, member, "indicator.deleted", "indicator", indicator.id, {"name": indicator.name})
    await session.delete(indicator)
    await session.commit()


@router.get(
    "/{project_id}/indicators/{indicator_id}/values", response_model=list[IndicatorValueOut]
)
async def list_indicator_values(
    org_id: UUID, project_id: UUID, indicator_id: UUID, _: AnyMember, session: SessionDep
) -> list[IndicatorValue]:
    project = await svc.get_project(session, org_id, project_id)
    indicator = await _get_indicator(session, project, indicator_id)
    rows = await session.scalars(
        select(IndicatorValue)
        .where(IndicatorValue.indicator_id == indicator.id)
        .order_by(IndicatorValue.period_end, IndicatorValue.created_at)
    )
    return list(rows)


@router.post(
    "/{project_id}/indicators/{indicator_id}/values",
    response_model=IndicatorValueOut,
    status_code=status.HTTP_201_CREATED,
)
async def record_indicator_value(
    org_id: UUID,
    project_id: UUID,
    indicator_id: UUID,
    body: IndicatorValueIn,
    member: Collector,
    session: SessionDep,
) -> IndicatorValue:
    project = await svc.get_project(session, org_id, project_id)
    indicator = await _get_indicator(session, project, indicator_id)
    unknown = set(body.disaggregation) - set(indicator.disaggregations)
    if unknown:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Désagrégations non prévues pour cet indicateur : {', '.join(sorted(unknown))}",
        )
    locked = await svc.check_value_unlocked(session, project.id, body.period_end, member.role)
    value = IndicatorValue(
        organization_id=org_id,
        indicator_id=indicator.id,
        recorded_by=member.user_id,
        **body.model_dump(),
    )
    session.add(value)
    await session.flush()
    _log(
        session,
        member,
        "indicator.value_recorded",
        "indicator_value",
        value.id,
        {
            "indicator": indicator.name,
            "value": str(body.value),
            **({"approved_report": locked.title} if locked else {}),
        },
    )
    await session.commit()
    return value


def _sum_mismatch(entry: IndicatorEntryIn) -> list[str]:
    return [
        dimension
        for dimension, categories in entry.breakdown.items()
        if sum(categories.values(), Decimal(0)) != entry.value
    ]


@router.post(
    "/{project_id}/indicators/{indicator_id}/entries",
    response_model=list[IndicatorValueOut],
    status_code=status.HTTP_201_CREATED,
)
async def record_indicator_entry(
    org_id: UUID,
    project_id: UUID,
    indicator_id: UUID,
    body: IndicatorEntryIn,
    member: Collector,
    session: SessionDep,
    response: Response,
) -> list[IndicatorValue]:
    """Valeur totale d'une période et sa ventilation, enregistrées ensemble.

    Pour un indicateur cumulé (`sum`), chaque ventilation doit totaliser la valeur : 30 femmes
    et 20 hommes pour 50 personnes. Une valeur en dernière mesure (taux, score) se ventile sans
    contrôle de somme.
    """
    project = await svc.get_project(session, org_id, project_id)
    indicator = await _get_indicator(session, project, indicator_id)
    if body.client_uuid:
        await svc.lock_client_uuid(session, body.client_uuid)
        sent = await session.scalar(
            select(IndicatorValue).where(
                IndicatorValue.client_uuid == body.client_uuid,
                IndicatorValue.indicator_id == indicator.id,
            )
        )
        if sent:
            response.status_code = status.HTTP_200_OK
            return [sent]
    unknown = set(body.breakdown) - set(indicator.disaggregations)
    if unknown:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Désagrégations non prévues pour cet indicateur : {', '.join(sorted(unknown))}",
        )
    if indicator.aggregation == Aggregation.SUM and (wrong := _sum_mismatch(body)):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"La ventilation ne correspond pas au total : {', '.join(sorted(wrong))}",
        )
    locked = await svc.check_value_unlocked(session, project.id, body.period_end, member.role)
    common = {
        "organization_id": org_id,
        "indicator_id": indicator.id,
        "recorded_by": member.user_id,
        "period_start": body.period_start,
        "period_end": body.period_end,
        "source": body.source,
    }
    rows = [
        IndicatorValue(
            **common,
            value=body.value,
            disaggregation={},
            numerator=body.numerator,
            denominator=body.denominator,
            client_uuid=body.client_uuid,
        )
    ]
    rows += [
        IndicatorValue(**common, value=amount, disaggregation={dimension: category})
        for dimension, categories in body.breakdown.items()
        for category, amount in categories.items()
    ]
    session.add_all(rows)
    await session.flush()
    _log(
        session,
        member,
        "indicator.value_recorded",
        "indicator_value",
        rows[0].id,
        {
            "indicator": indicator.name,
            "value": str(body.value),
            "breakdown": {
                d: {c: str(v) for c, v in cats.items()} for d, cats in body.breakdown.items()
            },
            **({"approved_report": locked.title} if locked else {}),
        },
    )
    await session.commit()
    return rows


@router.get("/{project_id}/indicators/{indicator_id}/form-proposal", response_model=FormProposal)
async def propose_from_form(
    org_id: UUID,
    project_id: UUID,
    indicator_id: UUID,
    period_start: date,
    period_end: date,
    _: Collector,
    session: SessionDep,
) -> FormProposal:
    """Valeur de la période calculée depuis le formulaire relié, à vérifier puis enregistrer."""
    if period_end < period_start:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "La date de fin doit suivre la date de début"
        )
    project = await svc.get_project(session, org_id, project_id)
    indicator = await _get_indicator(session, project, indicator_id)
    return await form_indicator.propose(session, project, indicator, period_start, period_end)


@router.get("/{project_id}/itt", response_model=IttOut)
async def indicator_tracking_table(
    org_id: UUID,
    project_id: UUID,
    _: AnyMember,
    session: SessionDep,
    step: IttStep = "quarter",
) -> IttOut:
    """Tableau de suivi des indicateurs : cible, réalisé, taux et écart par période."""
    project = await svc.get_project(session, org_id, project_id)
    return await itt.build(session, project, step)


@router.get("/{project_id}/itt.{kind}", response_class=Response)
async def export_indicator_tracking_table(
    org_id: UUID,
    project_id: UUID,
    kind: itt_document.IttFormat,
    member: LogframeReader,
    session: SessionDep,
    step: IttStep = "quarter",
) -> Response:
    """Tableau de suivi des indicateurs en Excel, Word ou PDF."""
    project = await svc.get_project(session, org_id, project_id)
    organization = await session.get_one(Organization, org_id)
    table = await itt.build(session, project, step)
    content = await asyncio.to_thread(itt_document.export, project, table, organization.name, kind)
    _log(session, member, "export.itt", "project", project.id, {"format": kind, "step": step})
    await session.commit()
    return Response(
        content,
        media_type=itt_document.MEDIA_TYPES[kind],
        headers={
            "Content-Disposition": (
                f'attachment; filename="{itt_document.filename(project, step, kind)}"'
            )
        },
    )


@router.delete(
    "/{project_id}/indicators/{indicator_id}/values/{value_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_indicator_value(
    org_id: UUID,
    project_id: UUID,
    indicator_id: UUID,
    value_id: UUID,
    member: Planner,
    session: SessionDep,
) -> None:
    project = await svc.get_project(session, org_id, project_id)
    indicator = await _get_indicator(session, project, indicator_id)
    value = await session.scalar(
        select(IndicatorValue).where(
            IndicatorValue.id == value_id, IndicatorValue.indicator_id == indicator.id
        )
    )
    if value is None:
        raise svc.not_found("Valeur")
    locked = await svc.check_value_unlocked(session, project.id, value.period_end, member.role)
    _log(
        session,
        member,
        "indicator.value_deleted",
        "indicator_value",
        value.id,
        {
            "indicator": indicator.name,
            "value": str(value.value),
            **({"approved_report": locked.title} if locked else {}),
        },
    )
    await session.delete(value)
    await session.commit()

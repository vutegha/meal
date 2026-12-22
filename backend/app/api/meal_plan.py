"""Validation du chronogramme et plan de suivi-évaluation proposé par Trasséo."""

import asyncio
import re
import unicodedata
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.api.deps import SessionDep, require_membership
from app.api.projects import Planner, ProjectAdmin, _log
from app.documents.render import to_docx, to_pdf
from app.models import Job, MealPlan, Membership, Project, Role
from app.schemas.ai import JobOut
from app.schemas.meal_plan import (
    ApproveOut,
    CompleteIn,
    MealPlanOut,
    MealPlanUpdate,
    ScheduleReviewItem,
    ScheduleReviewOut,
    ScheduleValidationOut,
)
from app.services import itt, schedule_review
from app.services import meal_plan as plan_svc
from app.services import projects as svc
from app.services.jobs import enqueue

router = APIRouter(prefix="/orgs/{org_id}/projects/{project_id}", tags=["Plan de suivi-évaluation"])

# Mêmes lecteurs que le cadre logique (frontend/src/lib/access.ts, onglet « mealPlan »).
PlanReader = Annotated[
    Membership,
    Depends(
        require_membership(
            Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER, Role.FINANCE, Role.VIEWER
        )
    ),
]

MEDIA_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def _conflict(message: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, message)


async def _out(session: SessionDep, plan: MealPlan) -> MealPlanOut:
    out = MealPlanOut.model_validate(plan)
    out.approved_by_name = await plan_svc.user_name(session, plan.approved_by)
    return out


async def _validation(
    session: SessionDep, project: Project, plan: MealPlan | None = None, proposed: bool = False
) -> ScheduleValidationOut:
    return ScheduleValidationOut(
        schedule_validated_at=project.schedule_validated_at,
        schedule_validated_by_name=await plan_svc.user_name(session, project.schedule_validated_by),
        plan_proposed=proposed,
        plan_id=plan.id if plan else None,
    )


async def _draft(session: SessionDep, project: Project) -> MealPlan:
    plan = await plan_svc.get_plan(session, project)
    if plan is None:
        raise svc.not_found("Plan de suivi-évaluation")
    if plan.status != "draft":
        raise _conflict("Ce plan est validé : repassez-le en brouillon d'abord")
    return plan


@router.get("/schedule/validation", response_model=ScheduleValidationOut)
async def schedule_validation(
    org_id: UUID, project_id: UUID, _: PlanReader, session: SessionDep
) -> ScheduleValidationOut:
    project = await svc.get_project(session, org_id, project_id)
    return await _validation(session, project, await plan_svc.get_plan(session, project))


@router.get("/schedule/review", response_model=ScheduleReviewOut)
async def review_schedule(
    org_id: UUID, project_id: UUID, _: Planner, session: SessionDep
) -> ScheduleReviewOut:
    """Trasséo évalue le chronogramme et propose des dates réalistes (rien n'est enregistré :
    les dates retenues s'appliquent par POST …/auto-plan)."""
    project = await svc.get_project(session, org_id, project_id)
    items, can_propose = await schedule_review.review(session, project)
    parents = {n.id: n for n in await svc.list_nodes(session, project.id)}
    window = schedule_review.work_window(project)
    return ScheduleReviewOut(
        items=[ScheduleReviewItem(**item.out(parents)) for item in items],
        can_propose=can_propose,
        window_start=window[0] if window else None,
        window_end=window[1] if window else None,
        project_start=project.start_date,
        project_end=project.end_date,
    )


@router.post("/schedule/validate", response_model=ScheduleValidationOut)
async def validate_schedule(
    org_id: UUID, project_id: UUID, member: ProjectAdmin, session: SessionDep
) -> ScheduleValidationOut:
    """Valide le chronogramme ; Trasséo propose alors le plan de suivi-évaluation."""
    project = await svc.get_project(session, org_id, project_id)
    nodes = list(await svc.list_nodes(session, project.id))
    if not plan_svc.dated_activities(nodes):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Placez au moins une activité au chronogramme avant de le valider",
        )
    project.schedule_validated_at = datetime.now(UTC)
    project.schedule_validated_by = member.user_id
    plan = await plan_svc.get_plan(session, project)
    proposed = plan is None
    if plan is None:
        plan = await plan_svc.propose(session, project, member.user_id)
        _log(session, member, "meal_plan.proposed", "meal_plan", plan.id, {})
    _log(session, member, "schedule.validated", "project", project.id, {"code": project.code})
    await session.commit()
    await session.refresh(project)
    return await _validation(session, project, plan, proposed)


@router.delete("/schedule/validate", response_model=ScheduleValidationOut)
async def reopen_schedule(
    org_id: UUID, project_id: UUID, member: ProjectAdmin, session: SessionDep
) -> ScheduleValidationOut:
    """Rouvre le chronogramme ; le plan de suivi-évaluation est gardé."""
    project = await svc.get_project(session, org_id, project_id)
    project.schedule_validated_at = None
    project.schedule_validated_by = None
    _log(session, member, "schedule.reopened", "project", project.id, {"code": project.code})
    await session.commit()
    await session.refresh(project)
    return await _validation(session, project, await plan_svc.get_plan(session, project))


@router.get("/meal-plan", response_model=MealPlanOut | None)
async def get_meal_plan(
    org_id: UUID, project_id: UUID, _: PlanReader, session: SessionDep
) -> MealPlanOut | None:
    project = await svc.get_project(session, org_id, project_id)
    plan = await plan_svc.get_plan(session, project)
    return await _out(session, plan) if plan else None


@router.post("/meal-plan/propose", response_model=MealPlanOut)
async def propose_meal_plan(
    org_id: UUID, project_id: UUID, member: Planner, session: SessionDep
) -> MealPlanOut:
    """Propose le plan, ou le réactualise depuis le chronogramme et les indicateurs (brouillon)."""
    project = await svc.get_project(session, org_id, project_id)
    plan = await plan_svc.get_plan(session, project)
    if plan is None and project.schedule_validated_at is None:
        raise _conflict("Validez d'abord le chronogramme : Trasséo propose alors le plan")
    if plan is not None and plan.status != "draft":
        raise _conflict("Ce plan est validé : repassez-le en brouillon d'abord")
    plan = await plan_svc.propose(session, project, member.user_id, plan)
    _log(session, member, "meal_plan.proposed", "meal_plan", plan.id, {"version": plan.version})
    await session.commit()
    await session.refresh(plan)
    return await _out(session, plan)


@router.put("/meal-plan", response_model=MealPlanOut)
async def update_meal_plan(
    org_id: UUID, project_id: UUID, body: MealPlanUpdate, member: Planner, session: SessionDep
) -> MealPlanOut:
    project = await svc.get_project(session, org_id, project_id)
    plan = await _draft(session, project)
    known = {str(i.id) for i in await svc.list_indicators(session, project.id)}
    proposed = {s["key"]: s.get("proposed") for s in plan.sections}
    drafted = {s["key"]: s.get("drafted") for s in plan.sections}
    plan.indicators = [
        row.model_dump(mode="json") for row in body.indicators if str(row.indicator_id) in known
    ]
    plan.calendar = sorted(
        (m.model_dump(mode="json") for m in body.calendar), key=lambda m: (m["date"], m["key"])
    )
    plan.sections = [
        {**s.model_dump(), "proposed": proposed.get(s.key), "drafted": drafted.get(s.key)}
        for s in body.sections
    ]
    plan.version += 1
    _log(session, member, "meal_plan.updated", "meal_plan", plan.id, {"version": plan.version})
    await session.commit()
    await session.refresh(plan)
    return await _out(session, plan)


@router.post("/meal-plan/complete", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
async def complete_meal_plan(
    org_id: UUID, project_id: UUID, body: CompleteIn, member: Planner, session: SessionDep
) -> Job:
    """« Compléter avec Trasséo » : parties rédigées, sources et méthodes des indicateurs."""
    project = await svc.get_project(session, org_id, project_id)
    plan = await _draft(session, project)
    job = Job(
        organization_id=org_id,
        project_id=project.id,
        kind="meal_plan_generation",
        params={"plan_id": str(plan.id), "instructions": body.instructions},
        created_by=member.user_id,
    )
    session.add(job)
    await session.flush()
    _log(session, member, "ai.meal_plan_generation_started", "job", job.id, {})
    await session.commit()
    await enqueue(job)
    await session.refresh(job)
    return job


@router.post("/meal-plan/approve", response_model=ApproveOut)
async def approve_meal_plan(
    org_id: UUID, project_id: UUID, member: ProjectAdmin, session: SessionDep
) -> ApproveOut:
    """Valide le plan : les fiches d'indicateurs vides sont complétées (rien n'est écrasé)."""
    project = await svc.get_project(session, org_id, project_id)
    plan = await _draft(session, project)
    plan.status = "approved"
    plan.approved_by = member.user_id
    plan.approved_at = datetime.now(UTC)
    updated = await plan_svc.apply_to_indicators(session, project, plan)
    _log(
        session,
        member,
        "meal_plan.approved",
        "meal_plan",
        plan.id,
        {"version": plan.version, "indicators_updated": updated},
    )
    await session.commit()
    await session.refresh(plan)
    return ApproveOut(plan=await _out(session, plan), indicators_updated=updated)


@router.post("/meal-plan/reopen", response_model=MealPlanOut)
async def reopen_meal_plan(
    org_id: UUID, project_id: UUID, member: ProjectAdmin, session: SessionDep
) -> MealPlanOut:
    project = await svc.get_project(session, org_id, project_id)
    plan = await plan_svc.get_plan(session, project)
    if plan is None:
        raise svc.not_found("Plan de suivi-évaluation")
    plan.status = "draft"
    plan.approved_at = None
    plan.approved_by = None
    _log(session, member, "meal_plan.reopened", "meal_plan", plan.id, {})
    await session.commit()
    await session.refresh(plan)
    return await _out(session, plan)


@router.get("/meal-plan/export.{fmt}")
async def export_meal_plan(
    org_id: UUID, project_id: UUID, fmt: str, member: PlanReader, session: SessionDep
) -> Response:
    if fmt not in MEDIA_TYPES:
        raise svc.not_found("Format")
    project = await svc.get_project(session, org_id, project_id)
    plan = await plan_svc.get_plan(session, project)
    if plan is None:
        raise svc.not_found("Plan de suivi-évaluation")
    if fmt == "xlsx":
        tracking = await itt.build(session, project)
        content = await asyncio.to_thread(plan_svc.workbook, project, plan, tracking)
    else:
        document = await plan_svc.render_document(session, project, plan)
        content = await asyncio.to_thread(to_docx if fmt == "docx" else to_pdf, document)
    _log(session, member, "export.meal_plan", "meal_plan", plan.id, {"format": fmt})
    await session.commit()
    code = unicodedata.normalize("NFKD", project.code).encode("ascii", "ignore").decode()
    code = re.sub(r"[^A-Za-z0-9]+", "-", code).strip("-")[:40] or "projet"
    filename = f"plan-suivi-evaluation-{code}-v{plan.version}.{fmt}"
    return Response(
        content,
        media_type=MEDIA_TYPES[fmt],
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

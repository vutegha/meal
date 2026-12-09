"""Tableau de bord de l'organisation, tous projets confondus."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import Date, Integer, func, select

from app import i18n
from app.api.deps import SessionDep, require_membership
from app.core.config import get_settings
from app.llm.client import LLMError
from app.llm.prompts import dashboard_summary as prompt
from app.models import (
    ActivityExecution,
    BudgetLine,
    Expense,
    FeedbackEntry,
    Membership,
    Organization,
    Project,
    Role,
)
from app.schemas.dashboard import Beneficiary, DashboardSummary, OrgDashboard
from app.services import feedback as fb
from app.services import portfolio, scoping
from app.services.ai import call_structured
from app.services.dashboard import (
    CATEGORIES,
    ExpenseRow,
    Filters,
    RunGroup,
    build_dashboard,
    kept_projects,
)

router = APIRouter(prefix="/orgs/{org_id}", tags=["tableau de bord"])

# Tableau de bord de l'organisation : tous les rôles sauf l'agent de terrain (comme le menu).
DashboardReader = Annotated[
    Membership,
    Depends(
        require_membership(
            Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER, Role.FINANCE, Role.VIEWER
        )
    ),
]


@router.get("/dashboard", response_model=OrgDashboard)
async def org_dashboard(
    org_id: UUID,
    member: DashboardReader,
    session: SessionDep,
    year: Annotated[int | None, Query(ge=2000, le=2100)] = None,
    month: Annotated[int | None, Query(ge=1, le=12)] = None,
    zone: str = "",
    location: str = "",
    project_id: UUID | None = None,
    beneficiary: Beneficiary | None = None,
) -> OrgDashboard:
    projects = list(await session.scalars(select(Project).where(Project.organization_id == org_id)))
    # Accès limité aux projets de l'équipe : le tableau ne compte que les projets visibles.
    visible = await scoping.visible_projects(session, member)
    if visible is not None:
        projects = [p for p in projects if p.id in visible]
    org = ActivityExecution.organization_id == org_id
    run_month = func.date_trunc("month", ActivityExecution.start_date).cast(Date)
    place = func.trim(ActivityExecution.location)
    people = [
        func.coalesce(func.sum(ActivityExecution.participants[key].as_integer()), 0).label(key)
        for key in (*CATEGORIES, "with_disability")
    ]
    runs = (
        select(
            ActivityExecution.project_id,
            run_month.label("month"),
            place.label("location"),
            ActivityExecution.status,
            func.count().label("n"),
            *people,
        )
        .where(org)
        .group_by(ActivityExecution.project_id, run_month, place, ActivityExecution.status)
    )
    if beneficiary:
        # Filtre par exécution, avant le regroupement : comme une exécution prise seule.
        runs = runs.where(ActivityExecution.participants[beneficiary].as_integer() > 0)
    executions = [
        RunGroup(
            project_id=row.project_id,
            start_date=row.month,
            location=row.location,
            status=row.status,
            count=row.n,
            participants={key: getattr(row, key) for key in (*CATEGORIES, "with_disability")},
        )
        for row in await session.execute(runs)
    ]
    years = set(
        await session.scalars(
            select(func.extract("year", ActivityExecution.start_date).cast(Integer))
            .where(org)
            .distinct()
        )
    )
    locations: set[str] = set(await session.scalars(select(place).where(org).distinct()))
    spent_month = func.date_trunc("month", Expense.spent_on).cast(Date)
    expenses = [
        ExpenseRow(project_id=project, amount=amount, spent_on=spent_on)
        for project, spent_on, amount in await session.execute(
            select(BudgetLine.project_id, spent_month, func.sum(Expense.amount))
            .join(Expense.budget_line)
            .where(Expense.organization_id == org_id)
            .group_by(BudgetLine.project_id, spent_month)
        )
    ]
    if visible is not None:
        executions = [e for e in executions if e.project_id in visible]
        expenses = [x for x in expenses if x.project_id in visible]
    filters = Filters(
        year=year,
        month=month,
        zone=zone,
        location=location,
        project_id=project_id,
        beneficiary=beneficiary,
    )
    board = build_dashboard(projects, executions, expenses, filters, years, locations)
    return await portfolio.enrich(session, board, org_id, kept_projects(projects, filters), filters)


@router.get("/dashboard.xlsx")
async def export_dashboard(
    org_id: UUID,
    member: DashboardReader,
    session: SessionDep,
    year: Annotated[int | None, Query(ge=2000, le=2100)] = None,
    month: Annotated[int | None, Query(ge=1, le=12)] = None,
    zone: str = "",
    location: str = "",
    project_id: UUID | None = None,
    beneficiary: Beneficiary | None = None,
) -> Response:
    """Le tableau de bord affiché, avec ses filtres, en Excel (effectifs masqués compris)."""
    board = await org_dashboard(
        org_id, member, session, year, month, zone, location, project_id, beneficiary
    )
    name = await session.scalar(select(Organization.name).where(Organization.id == org_id))
    filters = Filters(
        year=year,
        month=month,
        zone=zone,
        location=location,
        project_id=project_id,
        beneficiary=beneficiary,
    )
    content = portfolio.workbook(board, name or "", filters, i18n.current())
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="tableau-de-bord.xlsx"'},
    )


# Mois récents transmis pour la synthèse : assez pour comparer, peu de jetons.
SUMMARY_MONTHS = 6


@router.post("/dashboard/summary", response_model=DashboardSummary)
async def dashboard_summary(
    org_id: UUID,
    member: DashboardReader,
    session: SessionDep,
    year: Annotated[int | None, Query(ge=2000, le=2100)] = None,
    month: Annotated[int | None, Query(ge=1, le=12)] = None,
    zone: str = "",
    location: str = "",
    project_id: UUID | None = None,
    beneficiary: Beneficiary | None = None,
) -> DashboardSummary:
    """Quelques phrases sur le tableau de bord affiché, tirées des seuls chiffres agrégés."""
    board = await org_dashboard(
        org_id, member, session, year, month, zone, location, project_id, beneficiary
    )
    entries = select(
        FeedbackEntry.status,
        FeedbackEntry.category,
        FeedbackEntry.channel,
        FeedbackEntry.sensitive,
        FeedbackEntry.received_on,
        FeedbackEntry.responded_on,
        FeedbackEntry.created_by,
        FeedbackEntry.assigned_to,
    ).where(FeedbackEntry.organization_id == org_id)
    if project_id:
        entries = entries.where(FeedbackEntry.project_id == project_id)
    visible = await scoping.visible_projects(session, member)
    if visible is not None:
        entries = entries.where(FeedbackEntry.project_id.in_(visible))
    rows = list((await session.execute(entries)).all())
    stats = fb.stats(rows, hidden=0)  # type: ignore[arg-type]
    code = next((p.code for p in board.options.projects if p.id == project_id), "")
    data = {
        "filtres": {
            "annee": year,
            "mois": month,
            "zone": zone,
            "lieu": location,
            "projet": code,
            "beneficiaires": beneficiary,
        },
        "projets": board.projects,
        "projets_actifs": board.active_projects,
        "activites_realisees": board.executions,
        "activites_terminees": board.completed_executions,
        "personnes": board.people.model_dump(),
        "depenses": [s.model_dump() for s in board.spending],
        "par_mois": [b.model_dump() for b in board.by_month[-SUMMARY_MONTHS:]],
        "par_zone": [b.model_dump() for b in board.by_zone],
        "par_projet": [b.model_dump() for b in board.by_project],
        "retours": {
            "total": stats.total,
            "ouverts": stats.open,
            "en_retard": stats.overdue,
            "sensibles_ouverts": sum(
                1 for r in rows if r.sensitive and r.status not in fb.ANSWERED
            ),
            "par_categorie": stats.by_category,
        },
    }
    try:
        result = await call_structured(
            session,
            organization_id=org_id,
            project_id=project_id if code else None,
            purpose="dashboard_summary",
            prompt_version=prompt.VERSION,
            model=get_settings().llm_model_light,
            system=prompt.SYSTEM,
            content=prompt.build_content(data, i18n.current()),
            output_type=DashboardSummary,
            effort="low",
            max_tokens=2000,
        )
    except LLMError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    out = result.output
    return DashboardSummary(highlights=out.highlights[:3], concerns=out.concerns[:3])

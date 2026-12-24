"""Exécution des activités : saisie terrain, preuves, dépenses réelles.

Les créations acceptent un `client_uuid` généré par l'application hors ligne : renvoyer la
même saisie (après une coupure réseau) renvoie l'élément existant au lieu de le dupliquer.
"""

import asyncio
import hashlib
import re
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, BinaryIO
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import Date, delete, func, select
from sqlalchemy.orm import selectinload
from starlette.datastructures import Headers

from app import i18n
from app.api.deps import AnyMember, SessionDep, require_membership
from app.api.projects import Collector, ProjectAdmin, _flush, _log
from app.core.config import get_settings
from app.documents.filetypes import (
    EXTENSIONS,
    HEAD_BYTES,
    inline_allowed,
    media_type,
    served_type,
    sniff,
)
from app.documents.storage import CHUNK_BYTES, get_storage
from app.models import (
    ActivityExecution,
    Attendance,
    BudgetLine,
    Evidence,
    EvidenceKind,
    ExecutionLink,
    ExecutionStatus,
    Expense,
    Job,
    LogframeNode,
    Membership,
    NarrativeReport,
    Project,
    ReportStatus,
    Role,
    TaskStatus,
    User,
)
from app.schemas.ai import JobOut
from app.schemas.execution import (
    ActivityRuns,
    AttendanceIn,
    AttendanceItem,
    AttendanceOut,
    ConsentMethod,
    EvidenceOut,
    EvidenceUpdate,
    ExecutionDetail,
    ExecutionExpenseIn,
    ExecutionExpenseOut,
    ExecutionIn,
    ExecutionLinkIn,
    ExecutionLinkOut,
    ExecutionOut,
    ExecutionPage,
    ExecutionUpdate,
    ExpectedDocumentOut,
    NarrativeRequest,
    Participants,
    PendingDocumentsOut,
    ReportValidationIn,
    UploadProgress,
    link_kind,
)
from app.services import audit, evidence_analysis, expected_documents, uploads
from app.services import projects as svc
from app.services.evidence import UnsupportedFile, media_file, process, render_thumbnail
from app.services.jobs import enqueue

router = APIRouter(prefix="/orgs/{org_id}/projects/{project_id}", tags=["exécution"])

# Les agents terrain saisissent les dépenses réelles de leurs activités, la finance aussi.
Spender = Annotated[
    Membership,
    Depends(
        require_membership(
            Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER, Role.FIELD_AGENT, Role.FINANCE
        )
    ),
]


_COMPUTED = {"has_thumbnail", "faces", "blur_faces"}


def evidence_out(evidence: Evidence) -> EvidenceOut:
    extra = evidence.extra or {}
    return EvidenceOut.model_validate(
        {
            **{k: getattr(evidence, k) for k in EvidenceOut.model_fields if k not in _COMPUTED},
            "has_thumbnail": bool(evidence.thumbnail_key),
            "faces": extra.get("faces", 0),
            "blur_faces": extra.get("blur_faces", True),
        }
    )


# Voir les visages d'une photo (original, vignette non floutée) : responsables et suivi-évaluation.
FACE_ROLES = (Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER)


async def _spent(session: SessionDep, execution_ids: list[UUID]) -> dict[UUID, Decimal]:
    rows = await session.execute(
        select(Expense.execution_id, func.sum(Expense.amount))
        .where(Expense.execution_id.in_(execution_ids))
        .group_by(Expense.execution_id)
    )
    return {execution_id: total for execution_id, total in rows if execution_id}


_COUNTED = {
    "participants",
    "participants_total",
    "evidence_count",
    "link_count",
    "documents",
    "spent",
}


def execution_out(
    execution: ActivityExecution,
    spent: Decimal | None,
    documents: list[ExpectedDocumentOut],
    evidence_count: int | None = None,
    link_count: int | None = None,
) -> ExecutionOut:
    participants = Participants.model_validate(execution.participants)
    return ExecutionOut.model_validate(
        {
            **{k: getattr(execution, k) for k in ExecutionOut.model_fields if k not in _COUNTED},
            "participants": participants,
            "participants_total": participants.total,
            "evidence_count": len(execution.evidence) if evidence_count is None else evidence_count,
            "link_count": len(execution.links) if link_count is None else link_count,
            "documents": documents,
            "spent": spent or Decimal(0),
        }
    )


async def _get_execution(
    session: SessionDep, project: Project, execution_id: UUID
) -> ActivityExecution:
    execution = await session.scalar(
        select(ActivityExecution)
        .where(ActivityExecution.id == execution_id, ActivityExecution.project_id == project.id)
        .options(selectinload(ActivityExecution.evidence), selectinload(ActivityExecution.links))
        .execution_options(populate_existing=True)
    )
    if execution is None:
        raise svc.not_found("Exécution")
    return execution


async def _get_evidence(session: SessionDep, project: Project, evidence_id: UUID) -> Evidence:
    evidence = await session.scalar(
        select(Evidence).where(Evidence.id == evidence_id, Evidence.project_id == project.id)
    )
    if evidence is None:
        raise svc.not_found("Pièce")
    return evidence


async def _detail(
    session: SessionDep, execution: ActivityExecution, member: Membership
) -> ExecutionDetail:
    expenses = list(
        await session.scalars(
            select(Expense)
            .where(Expense.execution_id == execution.id)
            .order_by(Expense.spent_on, Expense.created_at)
        )
    )
    children = select(LogframeNode.id).where(LogframeNode.parent_id == execution.activity_id)
    lines = await session.scalars(
        select(BudgetLine).where(
            (BudgetLine.activity_id == execution.activity_id) | BudgetLine.activity_id.in_(children)
        )
    )
    documents = await expected_documents.states(session, [execution])
    base = execution_out(
        execution, sum((e.amount for e in expenses), Decimal(0)), documents[execution.id]
    )
    return ExecutionDetail(
        **base.model_dump(),
        evidence=[evidence_out(e) for e in execution.evidence],
        links=[ExecutionLinkOut.model_validate(link) for link in execution.links],
        expenses=[ExecutionExpenseOut.model_validate(e) for e in expenses],
        planned=sum((line.planned for line in lines), Decimal(0)),
        report_validated_at=execution.report_validated_at,
        can_validate_report=await expected_documents.can_validate(session, execution, member),
    )


# --- Exécutions ------------------------------------------------------------------


@router.get("/executions", response_model=ExecutionPage)
async def list_executions(
    org_id: UUID,
    project_id: UUID,
    _: AnyMember,
    session: SessionDep,
    activity_id: UUID | None = None,
    status_filter: Annotated[ExecutionStatus | None, Query(alias="status")] = None,
    q: Annotated[str, Query(max_length=200)] = "",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ExecutionPage:
    project = await svc.get_project(session, org_id, project_id)
    where = [ActivityExecution.project_id == project.id]
    if activity_id:
        where.append(ActivityExecution.activity_id == activity_id)
    if status_filter:
        where.append(ActivityExecution.status == status_filter)
    if q.strip():
        pattern = f"%{q.strip()}%"
        # Aussi par l'activité : son titre, son code ou son numéro (« 1.1.2 » trouve « A1.1.2 »).
        by_activity = select(LogframeNode.id).where(
            LogframeNode.project_id == project.id,
            LogframeNode.title.ilike(pattern) | LogframeNode.code.ilike(pattern),
        )
        where.append(
            ActivityExecution.title.ilike(pattern)
            | ActivityExecution.location.ilike(pattern)
            | ActivityExecution.activity_id.in_(by_activity)
        )
    total = await session.scalar(select(func.count()).select_from(ActivityExecution).where(*where))
    evidence_count = (
        select(func.count(Evidence.id))
        .where(Evidence.execution_id == ActivityExecution.id)
        .correlate(ActivityExecution)
        .scalar_subquery()
    )
    link_count = (
        select(func.count(ExecutionLink.id))
        .where(ExecutionLink.execution_id == ActivityExecution.id)
        .correlate(ActivityExecution)
        .scalar_subquery()
    )
    rows = (
        await session.execute(
            select(ActivityExecution, evidence_count, link_count)
            .where(*where)
            .order_by(ActivityExecution.start_date.desc(), ActivityExecution.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    spent = await _spent(session, [e.id for e, _, _ in rows])
    documents = await expected_documents.states(session, [e for e, _, _ in rows])
    return ExecutionPage(
        items=[
            execution_out(e, spent.get(e.id), documents[e.id], count, links)
            for e, count, links in rows
        ],
        total=total or 0,
        limit=limit,
        offset=offset,
    )


@router.get("/executions/summary", response_model=list[ActivityRuns])
async def executions_summary(
    org_id: UUID, project_id: UUID, _: AnyMember, session: SessionDep
) -> list[ActivityRuns]:
    """Par activité : nombre d'exécutions, terminées, participants et rapports approuvés."""
    project = await svc.get_project(session, org_id, project_id)
    people = {
        key: func.coalesce(func.sum(ActivityExecution.participants[key].as_integer()), 0).label(key)
        for key in Participants.model_fields
    }
    approved = (
        select(
            ActivityExecution.activity_id.label("activity_id"),
            func.count(NarrativeReport.id).label("approved"),
        )
        .join(NarrativeReport, NarrativeReport.execution_id == ActivityExecution.id)
        .where(
            ActivityExecution.project_id == project.id,
            NarrativeReport.status == ReportStatus.APPROVED,
        )
        .group_by(ActivityExecution.activity_id)
        .subquery()
    )
    runs = (
        select(
            ActivityExecution.activity_id,
            func.count().label("n"),
            func.count()
            .filter(ActivityExecution.status == ExecutionStatus.COMPLETED)
            .label("completed"),
            func.max(ActivityExecution.start_date).label("last_start_date"),
            func.array_agg(
                func.date_trunc("month", ActivityExecution.start_date).cast(Date).distinct()
            ).label("months"),
            *people.values(),
        )
        .where(ActivityExecution.project_id == project.id)
        .group_by(ActivityExecution.activity_id)
        .subquery()
    )
    rows = await session.execute(
        select(runs, func.coalesce(approved.c.approved, 0).label("approved")).outerjoin(
            approved, approved.c.activity_id == runs.c.activity_id
        )
    )
    return [
        ActivityRuns(
            activity_id=row.activity_id,
            count=row.n,
            completed=row.completed,
            last_start_date=row.last_start_date,
            months=sorted(row.months),
            participants=Participants.model_construct(
                **{key: getattr(row, key) for key in Participants.model_fields}
            ),
            approved_reports=row.approved,
        )
        for row in rows
    ]


@router.post("/executions", response_model=ExecutionDetail, status_code=status.HTTP_201_CREATED)
async def create_execution(
    org_id: UUID,
    project_id: UUID,
    body: ExecutionIn,
    member: Collector,
    session: SessionDep,
    response: Response,
) -> ExecutionDetail:
    project = await svc.get_project(session, org_id, project_id)
    if body.client_uuid:
        existing = await session.scalar(
            select(ActivityExecution.id).where(
                ActivityExecution.client_uuid == body.client_uuid,
                ActivityExecution.project_id == project.id,
            )
        )
        if existing:
            response.status_code = status.HTTP_200_OK
            return await _detail(session, await _get_execution(session, project, existing), member)
    activity = await svc.get_node(session, project, body.activity_id)
    if activity.level not in svc.ACTIVITY_LEVELS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Seule une activité peut être exécutée"
        )
    execution = ActivityExecution(
        organization_id=org_id,
        project_id=project.id,
        created_by=member.user_id,
        **body.model_dump(exclude={"participants", "links"}),
        participants=body.participants.model_dump(),
    )
    session.add(execution)
    for link in body.links:
        session.add(_new_link(execution, link, member))
    # Une exécution saisie montre que l'activité a commencé.
    if activity.status == TaskStatus.TODO:
        activity.status = TaskStatus.IN_PROGRESS
    await _flush(session, "Cette saisie a déjà été envoyée")
    _log(
        session,
        member,
        "execution.created",
        "activity_execution",
        execution.id,
        {"title": execution.title or activity.title, "code": activity.code},
    )
    await session.commit()
    return await _detail(session, await _get_execution(session, project, execution.id), member)


@router.get("/executions/{execution_id}", response_model=ExecutionDetail)
async def get_execution(
    org_id: UUID, project_id: UUID, execution_id: UUID, member: AnyMember, session: SessionDep
) -> ExecutionDetail:
    project = await svc.get_project(session, org_id, project_id)
    return await _detail(session, await _get_execution(session, project, execution_id), member)


@router.patch("/executions/{execution_id}", response_model=ExecutionDetail)
async def update_execution(
    org_id: UUID,
    project_id: UUID,
    execution_id: UUID,
    body: ExecutionUpdate,
    member: Collector,
    session: SessionDep,
) -> ExecutionDetail:
    project = await svc.get_project(session, org_id, project_id)
    execution = await _get_execution(session, project, execution_id)
    changes = body.model_dump(exclude_unset=True)
    if "participants" in changes:
        changes["participants"] = body.participants.model_dump() if body.participants else {}
    for field, value in changes.items():
        setattr(execution, field, value)
    if execution.end_date and execution.end_date < execution.start_date:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "La date de fin précède la date de début"
        )
    _log(
        session,
        member,
        "execution.updated",
        "activity_execution",
        execution.id,
        {"fields": sorted(changes)},
    )
    await session.commit()
    return await _detail(session, await _get_execution(session, project, execution_id), member)


@router.put("/executions/{execution_id}/report-validation", response_model=ExecutionDetail)
async def validate_report(
    org_id: UUID,
    project_id: UUID,
    execution_id: UUID,
    body: ReportValidationIn,
    member: AnyMember,
    session: SessionDep,
) -> ExecutionDetail:
    """Le responsable de l'activité valide le rapport d'activité transmis (ou revient dessus).

    Quand le rapport est le brouillon proposé par Trasséo, le valider le soumet au chef de projet,
    dont l'approbation reste à part."""
    project = await svc.get_project(session, org_id, project_id)
    execution = await _get_execution(session, project, execution_id)
    if not await expected_documents.can_validate(session, execution, member):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Seul le responsable de l'activité peut valider son rapport"
        )
    if body.validated:
        report = await session.scalar(
            select(NarrativeReport)
            .where(NarrativeReport.execution_id == execution.id)
            .with_for_update()
        )
        has_file = any(e.kind == EvidenceKind.REPORT for e in execution.evidence)
        if report is None and not has_file:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Transmettez d'abord le rapport d'activité"
            )
        now = datetime.now(UTC)
        if report is not None and not has_file and report.status == ReportStatus.DRAFT:
            report.status = ReportStatus.SUBMITTED
            report.submitted_by, report.submitted_at = member.user_id, now
            report.review_comment = ""
            _log(
                session,
                member,
                "report.submitted",
                "narrative_report",
                report.id,
                {"title": report.title},
            )
        execution.report_validated_at, execution.report_validated_by = now, member.user_id
    else:
        expected_documents.forget_validation(execution)
    _log(
        session,
        member,
        "execution.report_validated" if body.validated else "execution.report_unvalidated",
        "activity_execution",
        execution.id,
        {"title": execution.title},
    )
    await session.commit()
    return await _detail(session, await _get_execution(session, project, execution_id), member)


@router.get("/pending-documents", response_model=list[PendingDocumentsOut])
async def pending_documents(
    org_id: UUID, project_id: UUID, _: AnyMember, session: SessionDep
) -> list[PendingDocumentsOut]:
    """Activités réalisées dont il manque un document, ou dont le rapport reste à valider."""
    project = await svc.get_project(session, org_id, project_id)
    items = await expected_documents.pending(session, [project.id])
    people = {i.responsible_id for i in items if i.responsible_id}
    names = {
        user_id: name
        for user_id, name in await session.execute(
            select(User.id, User.full_name).where(User.id.in_(people))
        )
    }
    return [
        PendingDocumentsOut(
            execution_id=i.execution.id if i.execution else None,
            activity_id=i.activity.id,
            label=i.label,
            done_on=i.done_on,
            responsible_id=i.responsible_id,
            responsible_name=names.get(i.responsible_id, "") if i.responsible_id else "",
            missing=i.missing,
            to_validate=i.to_validate,
        )
        for i in items
    ]


def _counts(items: list[AttendanceItem]) -> Participants:
    counts = Participants()
    for item in items:
        setattr(counts, item.category, getattr(counts, item.category) + 1)
        counts.with_disability += item.with_disability
    return counts


@router.get("/executions/{execution_id}/attendance", response_model=AttendanceOut)
async def get_attendance(
    org_id: UUID, project_id: UUID, execution_id: UUID, _: Collector, session: SessionDep
) -> AttendanceOut:
    project = await svc.get_project(session, org_id, project_id)
    execution = await _get_execution(session, project, execution_id)
    rows = await session.scalars(
        select(Attendance)
        .where(Attendance.execution_id == execution.id)
        .order_by(Attendance.participant_code)
    )
    items = [
        AttendanceItem.model_validate(
            {
                "code": r.participant_code,
                "category": r.category,
                "with_disability": r.with_disability,
            }
        )
        for r in rows
    ]
    return AttendanceOut(items=items, participants=_counts(items))


@router.put("/executions/{execution_id}/attendance", response_model=AttendanceOut)
async def set_attendance(
    org_id: UUID,
    project_id: UUID,
    execution_id: UUID,
    body: AttendanceIn,
    member: Collector,
    session: SessionDep,
) -> AttendanceOut:
    """Liste de présence pseudonymisée : compte les personnes uniques sur plusieurs séances."""
    project = await svc.get_project(session, org_id, project_id)
    execution = await _get_execution(session, project, execution_id)
    await session.execute(delete(Attendance).where(Attendance.execution_id == execution.id))
    session.add_all(
        Attendance(
            organization_id=project.organization_id,
            project_id=project.id,
            execution_id=execution.id,
            participant_code=item.code,
            category=item.category,
            with_disability=item.with_disability,
        )
        for item in body.items
    )
    counts = _counts(body.items)
    if body.update_counts and body.items:
        execution.participants = counts.model_dump()
    _log(
        session,
        member,
        "execution.attendance_updated",
        "activity_execution",
        execution.id,
        {"participants": len(body.items), "counts_updated": body.update_counts},
    )
    await session.commit()
    return AttendanceOut(items=body.items, participants=counts)


@router.delete("/executions/{execution_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_execution(
    org_id: UUID, project_id: UUID, execution_id: UUID, member: ProjectAdmin, session: SessionDep
) -> None:
    project = await svc.get_project(session, org_id, project_id)
    execution = await _get_execution(session, project, execution_id)
    keys = [k for e in execution.evidence for k in (e.storage_key, e.thumbnail_key) if k]
    _log(
        session,
        member,
        "execution.deleted",
        "activity_execution",
        execution.id,
        {"title": execution.title},
    )
    await session.delete(execution)
    await session.commit()
    storage = get_storage()
    for key in keys:
        await storage.delete(key)


# --- Liens externes (sources de vérification hébergées ailleurs) -------------------


def _new_link(
    execution: ActivityExecution, body: ExecutionLinkIn, member: Membership
) -> ExecutionLink:
    return ExecutionLink(
        organization_id=execution.organization_id,
        project_id=execution.project_id,
        execution=execution,
        url=body.url,
        label=body.label,
        kind=link_kind(body.url),
        added_by=member.user_id,
    )


MAX_LINKS = 50  # message d'erreur ci-dessous à garder en phase


@router.post(
    "/executions/{execution_id}/links",
    response_model=ExecutionLinkOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_link(
    org_id: UUID,
    project_id: UUID,
    execution_id: UUID,
    body: ExecutionLinkIn,
    member: Collector,
    session: SessionDep,
) -> ExecutionLinkOut:
    """Ajoute un lien (dossier Google Drive, album photo, vidéo…) vers les sources de
    vérification de l'activité. Trasséo garde l'adresse sans jamais l'ouvrir."""
    project = await svc.get_project(session, org_id, project_id)
    execution = await _get_execution(session, project, execution_id)
    if len(execution.links) >= MAX_LINKS:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Nombre maximal de liens atteint pour cette exécution (50)"
        )
    if any(link.url == body.url for link in execution.links):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce lien est déjà enregistré")
    link = _new_link(execution, body, member)
    session.add(link)
    await session.flush()
    _log(
        session,
        member,
        "execution.link_added",
        "activity_execution",
        execution.id,
        {"kind": link.kind, "label": link.label},
    )
    await session.commit()
    await session.refresh(link)
    return ExecutionLinkOut.model_validate(link)


@router.delete("/execution-links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_link(
    org_id: UUID, project_id: UUID, link_id: UUID, member: Collector, session: SessionDep
) -> None:
    project = await svc.get_project(session, org_id, project_id)
    link = await session.scalar(
        select(ExecutionLink).where(
            ExecutionLink.id == link_id, ExecutionLink.project_id == project.id
        )
    )
    if link is None:
        raise svc.not_found("Lien")
    # Comme pour les pièces : l'auteur du lien ou un responsable du projet.
    if link.added_by != member.user_id and member.role not in (
        Role.ADMIN,
        Role.PROJECT_MANAGER,
    ):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Seul l'auteur ou un responsable peut retirer ce lien"
        )
    _log(
        session,
        member,
        "execution.link_removed",
        "activity_execution",
        link.execution_id,
        {"kind": link.kind, "label": link.label},
    )
    await session.delete(link)
    await session.commit()


# --- Preuves ---------------------------------------------------------------------


def _limit(megabytes: int) -> int:
    return megabytes * 1024 * 1024


def _check_size(size: int, megabytes: int) -> None:
    if size > _limit(megabytes):
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE, f"Fichier trop volumineux (maximum {megabytes} Mo)"
        )


@router.post(
    "/activities/{activity_id}/evidence-analysis",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def analyze_evidence(
    org_id: UUID,
    project_id: UUID,
    activity_id: UUID,
    files: list[UploadFile],
    member: Collector,
    session: SessionDep,
) -> Job:
    """« Remplir à partir de documents » : Trasséo lit les documents de preuve et propose la
    saisie de l'exécution et les valeurs d'indicateurs (1 crédit). Rien n'est enregistré : la
    personne vérifie, puis enregistre le formulaire."""
    project = await svc.get_project(session, org_id, project_id)
    activity = await svc.get_node(session, project, activity_id)
    if activity.level not in svc.ACTIVITY_LEVELS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Seule une activité peut être exécutée"
        )
    if len(files) > evidence_analysis.MAX_FILES:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"{evidence_analysis.MAX_FILES} documents au plus par analyse",
        )
    megabytes = get_settings().max_upload_mb
    received: list[tuple[str, str, bytes]] = []
    for file in files:
        name = file.filename or "document"
        data = await file.read(_limit(megabytes) + 1)
        _check_size(len(data), megabytes)
        mime = sniff(data, name, file.content_type)
        if mime not in evidence_analysis.READABLE:
            raise HTTPException(
                status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                f"« {name} » ne peut pas être lu : PDF, Word, Excel, texte ou photo d'un document",
            )
        received.append((name, mime, data))
    job = Job(
        organization_id=org_id,
        project_id=project.id,
        kind="evidence_analysis",
        params={
            "activity_id": str(activity.id),
            "language": i18n.current(),
            "files": await evidence_analysis.store(project, received),
        },
        created_by=member.user_id,
    )
    session.add(job)
    await session.flush()
    _log(
        session,
        member,
        "ai.evidence_analysis_started",
        "logframe_node",
        activity.id,
        {"code": activity.code, "files": len(received)},
    )
    await session.commit()
    await enqueue(job)
    await session.refresh(job)
    return job


@router.post(
    "/activities/{activity_id}/narrative",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def draft_narrative(
    org_id: UUID,
    project_id: UUID,
    activity_id: UUID,
    body: NarrativeRequest,
    member: Collector,
    session: SessionDep,
) -> Job:
    """« Rédiger le rapport de déroulement » : Trasséo met en forme les notes ou la synthèse
    dictée. La proposition revient à l'écran, où la personne la garde ou l'écarte."""
    project = await svc.get_project(session, org_id, project_id)
    activity = await svc.get_node(session, project, activity_id)
    if activity.level not in svc.ACTIVITY_LEVELS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Seule une activité peut être exécutée"
        )
    job = Job(
        organization_id=org_id,
        project_id=project.id,
        kind="execution_narrative",
        params={"activity_id": str(activity.id), "entry": body.model_dump(mode="json")},
        created_by=member.user_id,
    )
    session.add(job)
    await session.flush()
    _log(
        session,
        member,
        "ai.execution_narrative_started",
        "logframe_node",
        activity.id,
        {"code": activity.code},
    )
    await session.commit()
    await enqueue(job)
    await session.refresh(job)
    return job


def _measure(source: BinaryIO, limit: int) -> tuple[int, str]:
    """Taille et empreinte SHA-256 d'un fichier lu par morceaux (lecture arrêtée au-delà de la
    limite) ; le fichier est ensuite rembobiné."""
    digest = hashlib.sha256()
    size = 0
    while size <= limit and (chunk := source.read(CHUNK_BYTES)):
        digest.update(chunk)
        size += len(chunk)
    source.seek(0)
    return size, digest.hexdigest()


@router.get("/uploads/{upload_id}", response_model=UploadProgress)
async def upload_progress(
    org_id: UUID, project_id: UUID, upload_id: UUID, member: Collector, session: SessionDep
) -> UploadProgress:
    """Où en est un envoi par morceaux : le téléphone reprend à partir de `received`."""
    await svc.get_project(session, org_id, project_id)
    return UploadProgress(
        received=uploads.received(uploads.part_path(org_id, member.user_id, upload_id))
    )


@router.put("/uploads/{upload_id}", response_model=UploadProgress)
async def upload_chunk(
    org_id: UUID,
    project_id: UUID,
    upload_id: UUID,
    request: Request,
    member: Collector,
    session: SessionDep,
    content_range: Annotated[str, Header()],
) -> UploadProgress | JSONResponse:
    """Ajoute un morceau (`Content-Range: bytes début-fin/total`) à un envoi en cours."""
    await svc.get_project(session, org_id, project_id)
    await session.commit()  # rien à garder ouvert pendant la réception du morceau
    path = uploads.part_path(org_id, member.user_id, upload_id)
    try:
        start, end, total = uploads.parse_range(content_range)
        if end - start + 1 > uploads.MAX_CHUNK_BYTES:
            raise uploads.RangeError("Morceau trop gros", uploads.received(path))
        chunk = await request.body()
        if len(chunk) != end - start + 1:
            raise uploads.RangeError(
                "Taille du morceau différente du Content-Range", uploads.received(path)
            )
        limit = _limit(max(get_settings().max_media_mb, get_settings().max_upload_mb))
        done = await asyncio.to_thread(uploads.append, path, start, chunk, total, limit)
    except uploads.RangeError as exc:
        return JSONResponse(
            {"detail": str(exc), "received": exc.received}, status_code=status.HTTP_409_CONFLICT
        )
    return UploadProgress(received=done)


@router.post(
    "/executions/{execution_id}/evidence",
    response_model=EvidenceOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_evidence(
    org_id: UUID,
    project_id: UUID,
    execution_id: UUID,
    member: Collector,
    session: SessionDep,
    response: Response,
    file: UploadFile | None = None,
    # Fichier envoyé par morceaux (PUT /uploads/{id}) : nom et type d'origine à part.
    upload_id: Annotated[UUID | None, Form()] = None,
    upload_filename: Annotated[str, Form(max_length=300)] = "",
    upload_content_type: Annotated[str, Form(max_length=200)] = "",
    kind: Annotated[EvidenceKind, Form()] = EvidenceKind.OTHER,
    caption: Annotated[str, Form(max_length=2000)] = "",
    consent_given: Annotated[bool, Form()] = False,
    consent_method: Annotated[ConsentMethod | None, Form()] = None,
    client_uuid: Annotated[UUID | None, Form()] = None,
    # Date et position lues sur le téléphone : la photo compressée avant envoi a perdu son EXIF,
    # et les vidéos n'en ont pas. Celles du fichier priment.
    taken_at: Annotated[datetime | None, Form()] = None,
    latitude: Annotated[Decimal | None, Form(ge=-90, le=90)] = None,
    longitude: Annotated[Decimal | None, Form(ge=-180, le=180)] = None,
) -> EvidenceOut:
    project = await svc.get_project(session, org_id, project_id)
    execution = await _get_execution(session, project, execution_id)
    if client_uuid:
        existing = await session.scalar(
            select(Evidence).where(
                Evidence.client_uuid == client_uuid, Evidence.project_id == project.id
            )
        )
        if existing:
            response.status_code = status.HTTP_200_OK
            return evidence_out(existing)

    part = None
    if file is None:
        if upload_id is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Fichier manquant")
        part = uploads.part_path(org_id, member.user_id, upload_id)
        if not part.exists():
            raise HTTPException(status.HTTP_409_CONFLICT, "Envoi par morceaux introuvable")
        file = UploadFile(
            file=part.open("rb"),
            filename=upload_filename or "piece",
            headers=Headers({"content-type": upload_content_type or "application/octet-stream"}),
        )
    try:
        return await _store_evidence(
            session,
            project,
            execution,
            member,
            file,
            kind,
            caption,
            consent_given,
            consent_method,
            client_uuid,
            taken_at,
            latitude,
            longitude,
        )
    finally:
        if part is not None:
            await file.close()
            part.unlink(missing_ok=True)


async def _store_evidence(
    session: SessionDep,
    project: Project,
    execution: ActivityExecution,
    member: Membership,
    file: UploadFile,
    kind: EvidenceKind,
    caption: str,
    consent_given: bool,
    consent_method: ConsentMethod | None,
    client_uuid: UUID | None,
    taken_at: datetime | None,
    latitude: Decimal | None,
    longitude: Decimal | None,
) -> EvidenceOut:
    org_id = project.organization_id
    filename = file.filename or "piece"
    settings = get_settings()
    storage = get_storage()
    prefix = f"{org_id}/{project.id}/executions/{execution.id}/{uuid4()}"
    head = await file.read(HEAD_BYTES)
    await file.seek(0)
    thumbnail_key = ""
    if recording := media_type(head, file.content_type):
        # Enregistrement audio ou vidéo : mesuré puis copié par morceaux, jamais chargé entier.
        size, sha256 = await asyncio.to_thread(_measure, file.file, _limit(settings.max_media_mb))
        _check_size(size, settings.max_media_mb)
        processed = media_file(recording, sha256)
        # Le nom choisi par l'utilisateur reste en base, jamais dans le chemin du fichier.
        key = f"{prefix}.{EXTENSIONS[recording]}"
        await storage.put_file(key, file.file, recording)
    else:
        data = await file.read(_limit(settings.max_upload_mb) + 1)
        _check_size(len(data), settings.max_upload_mb)
        try:
            processed = await process(data, filename, file.content_type)
        except UnsupportedFile as exc:
            raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)) from exc
        key = f"{prefix}.{EXTENSIONS[processed.content_type]}"
        stored = processed.stored or data
        size = len(stored)
        await storage.put(key, stored, processed.content_type)
        if processed.thumbnail:
            thumbnail_key = f"{prefix}-vignette.webp"
            await storage.put(thumbnail_key, processed.thumbnail, "image/webp")
    if processed.is_image and kind == EvidenceKind.OTHER:
        kind = EvidenceKind.PHOTO
    if media := processed.extra.get("media"):
        kind = EvidenceKind(media)
    evidence = Evidence(
        organization_id=org_id,
        project_id=project.id,
        execution_id=execution.id,
        kind=kind,
        filename=filename[:300],
        content_type=processed.content_type,
        size_bytes=size,
        sha256=processed.sha256,
        storage_key=key,
        thumbnail_key=thumbnail_key,
        caption=caption,
        taken_at=processed.taken_at or taken_at,
        latitude=processed.latitude if processed.latitude is not None else latitude,
        longitude=processed.longitude if processed.longitude is not None else longitude,
        consent_given=consent_given,
        consent_method=(consent_method or "") if consent_given else "",
        consent_recorded_by=member.user_id if consent_given else None,
        consent_recorded_at=datetime.now(UTC) if consent_given else None,
        text=processed.text,
        page_count=processed.page_count,
        uploaded_by=member.user_id,
        client_uuid=client_uuid,
        extra=processed.extra,
    )
    session.add(evidence)
    if kind == EvidenceKind.REPORT:
        expected_documents.forget_validation(execution)
    await _flush(session, "Cette pièce a déjà été envoyée")
    _log(session, member, "evidence.uploaded", "evidence", evidence.id, {"name": evidence.filename})
    await session.commit()
    await session.refresh(evidence)
    return evidence_out(evidence)


@router.patch("/evidence/{evidence_id}", response_model=EvidenceOut)
async def update_evidence(
    org_id: UUID,
    project_id: UUID,
    evidence_id: UUID,
    body: EvidenceUpdate,
    member: Collector,
    session: SessionDep,
) -> EvidenceOut:
    project = await svc.get_project(session, org_id, project_id)
    evidence = await _get_evidence(session, project, evidence_id)
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    blur = changes.pop("blur_faces", None)
    consent_before = evidence.consent_given
    if "kind" in changes and changes["kind"] != evidence.kind:
        await _report_file_changed(session, project, evidence, changes["kind"])
    for field, value in changes.items():
        setattr(evidence, field, value)
    # Qui a enregistré le consentement, et quand ; effacé s'il est retiré.
    if evidence.consent_given and (not consent_before or "consent_method" in changes):
        evidence.consent_recorded_by = member.user_id
        evidence.consent_recorded_at = datetime.now(UTC)
    elif not evidence.consent_given:
        evidence.consent_method = ""
        evidence.consent_recorded_by = None
        evidence.consent_recorded_at = None
    # Consentement retiré : les visages redeviennent floutés.
    if not evidence.consent_given and not (evidence.extra or {}).get("blur_faces", True):
        await _set_blur(evidence, True, member, force=True)
    elif blur is not None and evidence.thumbnail_key:
        await _set_blur(evidence, blur, member)
    _log(session, member, "evidence.updated", "evidence", evidence.id, {"name": evidence.filename})
    await session.commit()
    await session.refresh(evidence)
    return evidence_out(evidence)


async def _report_file_changed(
    session: SessionDep, project: Project, evidence: Evidence, new_kind: EvidenceKind | None
) -> None:
    """Rapport d'activité ajouté, retiré ou requalifié : sa validation ne tient plus."""
    if EvidenceKind.REPORT in (evidence.kind, new_kind):
        execution = await _get_execution(session, project, evidence.execution_id)
        expected_documents.forget_validation(execution)


async def _set_blur(
    evidence: Evidence, blur: bool, member: Membership, force: bool = False
) -> None:
    extra = evidence.extra or {}
    if blur == extra.get("blur_faces", True):
        return
    if not force and member.role not in FACE_ROLES:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Seul un responsable peut décider du floutage des visages"
        )
    if not blur and not evidence.consent_given:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Sans consentement des personnes photographiées, les visages restent floutés",
        )
    storage = get_storage()
    try:
        thumbnail, faces = await asyncio.to_thread(
            render_thumbnail, await storage.get(evidence.storage_key), blur
        )
    except UnsupportedFile as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    await storage.put(evidence.thumbnail_key, thumbnail, "image/webp")
    evidence.extra = {**extra, "blur_faces": blur, "faces": faces}


@router.delete("/evidence/{evidence_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_evidence(
    org_id: UUID, project_id: UUID, evidence_id: UUID, member: Collector, session: SessionDep
) -> None:
    project = await svc.get_project(session, org_id, project_id)
    evidence = await _get_evidence(session, project, evidence_id)
    # L'auteur du dépôt peut retirer sa pièce ; sinon, il faut être responsable du projet.
    if evidence.uploaded_by != member.user_id and member.role not in (
        Role.ADMIN,
        Role.PROJECT_MANAGER,
    ):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Seul l'auteur ou un responsable peut retirer cette pièce"
        )
    _log(session, member, "evidence.deleted", "evidence", evidence.id, {"name": evidence.filename})
    await _report_file_changed(session, project, evidence, None)
    await session.delete(evidence)
    await session.commit()
    storage = get_storage()
    for key in (evidence.storage_key, evidence.thumbnail_key):
        if key:
            await storage.delete(key)


@router.get("/evidence/{evidence_id}/{variant}")
async def download_evidence(
    org_id: UUID,
    project_id: UUID,
    evidence_id: UUID,
    variant: str,
    member: AnyMember,
    session: SessionDep,
) -> Response:
    if variant not in ("file", "thumbnail"):
        raise svc.not_found("Fichier")
    project = await svc.get_project(session, org_id, project_id)
    evidence = await _get_evidence(session, project, evidence_id)
    # L'original n'est pas flouté : réservé aux responsables et à l'auteur de la photo.
    if (
        variant == "file"
        and (evidence.extra or {}).get("faces")
        and member.role not in FACE_ROLES
        and evidence.uploaded_by != member.user_id
    ):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Photo avec visages : l'original est réservé aux responsables",
        )
    key = evidence.storage_key if variant == "file" else evidence.thumbnail_key
    if not key:
        raise svc.not_found("Vignette")
    # Original d'une photo avec visages (non flouté) : la consultation est journalisée.
    if variant == "file" and (evidence.extra or {}).get("faces"):
        await audit.record_access(
            session,
            organization_id=org_id,
            actor_id=member.user_id,
            action="evidence.original_viewed",
            entity_type="evidence",
            entity_id=evidence.id,
            data={"filename": evidence.filename},
        )
        await session.commit()
    content_type = served_type(evidence.content_type) if variant == "file" else "image/webp"
    # Seuls les photos et enregistrements s'affichent dans la page ; le reste se télécharge, et
    # rien de ce qui est servi ici ne peut s'exécuter dans le navigateur.
    disposition = "inline" if inline_allowed(content_type) else "attachment"
    ascii_name = re.sub(r"[^\w. -]", "_", evidence.filename, flags=re.ASCII) or "piece"
    headers = {
        "Content-Disposition": f'{disposition}; filename="{ascii_name}"',
        "Cache-Control": "private, max-age=3600",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
    }
    if content_type.startswith(("audio/", "video/")):
        # Enregistrement de plusieurs centaines de Mo : envoyé par morceaux.
        headers["Content-Length"] = str(evidence.size_bytes)
        return StreamingResponse(
            get_storage().stream(key), media_type=content_type, headers=headers
        )
    data = await get_storage().get(key)
    return Response(data, media_type=content_type, headers=headers)


# --- Dépenses réelles ------------------------------------------------------------


@router.post(
    "/executions/{execution_id}/expenses",
    response_model=ExecutionExpenseOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_execution_expense(
    org_id: UUID,
    project_id: UUID,
    execution_id: UUID,
    body: ExecutionExpenseIn,
    member: Spender,
    session: SessionDep,
) -> Expense:
    project = await svc.get_project(session, org_id, project_id)
    execution = await _get_execution(session, project, execution_id)
    line = await session.scalar(
        select(BudgetLine).where(
            BudgetLine.id == body.budget_line_id, BudgetLine.project_id == project.id
        )
    )
    if line is None:
        raise svc.not_found("Ligne budgétaire")
    fields = body.model_dump(exclude={"amount", "currency", "exchange_rate"})
    money = svc.convert_expense(
        project, body.amount, body.currency, body.exchange_rate, body.spent_on
    )
    expense = Expense(organization_id=org_id, execution_id=execution.id, **fields, **money)
    session.add(expense)
    await session.flush()
    _log(
        session,
        member,
        "budget.expense_recorded",
        "expense",
        expense.id,
        {"label": line.label, "amount": str(expense.amount)},
    )
    await session.commit()
    await session.refresh(expense)
    return expense

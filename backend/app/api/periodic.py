"""Rapports périodiques et bailleur : création, rédaction IA, édition, validation, export."""

import asyncio
import re
import unicodedata
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select

from app.api.deps import AnyMember, SessionDep, plan_feature
from app.api.executions import FACE_ROLES
from app.api.projects import Planner, ProjectAdmin, _log
from app.documents.render import to_docx, to_pdf
from app.i18n import tr
from app.models import (
    Job,
    Organization,
    PeriodicKind,
    PeriodicReport,
    PeriodicReportVersion,
    Project,
    ReportStatus,
    Role,
)
from app.schemas.accountability import (
    DonorFeedback,
    PeriodicIn,
    PeriodicOut,
    PeriodicSend,
    PeriodicSummary,
)
from app.schemas.ai import JobOut
from app.schemas.tor import TorReview, TorUpdate, TorVersionOut
from app.services import periodic as periodic_svc
from app.services import projects as svc
from app.services import templates, workflow
from app.services.jobs import enqueue

router = APIRouter(prefix="/orgs/{org_id}/projects/{project_id}", tags=["rapports périodiques"])

MEDIA_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}


@router.get("/periodic-reports", response_model=list[PeriodicSummary])
async def list_periodic(
    org_id: UUID, project_id: UUID, _: AnyMember, session: SessionDep
) -> list[PeriodicReport]:
    project = await svc.get_project(session, org_id, project_id)
    rows = await session.scalars(
        select(PeriodicReport)
        .where(PeriodicReport.project_id == project.id)
        .order_by(PeriodicReport.period_end.desc(), PeriodicReport.created_at.desc())
    )
    return list(rows)


@router.post(
    "/periodic-reports",
    response_model=PeriodicOut,
    status_code=201,
    dependencies=[plan_feature("periodic_reports")],
)
async def create_periodic(
    org_id: UUID, project_id: UUID, body: PeriodicIn, member: Planner, session: SessionDep
) -> PeriodicReport:
    """Crée le rapport avec ses tableaux calculés ; la rédaction IA est une étape à part."""
    project = await svc.get_project(session, org_id, project_id)
    report = await periodic_svc.create_report(
        session,
        project,
        kind=body.kind,
        start=body.period_start,
        end=body.period_end,
        created_by=member.user_id,
        instructions=body.instructions,
        template_id=body.template_id,
    )
    _log(session, member, "periodic.created", "periodic_report", report.id, {"title": report.title})
    await session.commit()
    await session.refresh(report)
    return report


@router.post(
    "/periodic-reports/{report_id}/generate",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[plan_feature("periodic_reports")],
)
async def generate_periodic(
    org_id: UUID, project_id: UUID, report_id: UUID, member: Planner, session: SessionDep
) -> Job:
    project = await svc.get_project(session, org_id, project_id)
    report = await periodic_svc.get_periodic(session, project, report_id)
    if report.status != ReportStatus.DRAFT:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Ce rapport est soumis ou approuvé : repassez-le en brouillon d'abord",
        )
    job = Job(
        organization_id=org_id,
        project_id=project.id,
        kind="periodic_generation",
        params={"report_id": str(report.id)},
        created_by=member.user_id,
    )
    session.add(job)
    await session.flush()
    _log(session, member, "ai.periodic_generation_started", "job", job.id, {"title": report.title})
    await session.commit()
    await enqueue(job)
    await session.refresh(job)
    return job


@router.get("/periodic-reports/{report_id}", response_model=PeriodicOut)
async def get_periodic(
    org_id: UUID, project_id: UUID, report_id: UUID, _: AnyMember, session: SessionDep
) -> PeriodicReport:
    project = await svc.get_project(session, org_id, project_id)
    return await periodic_svc.get_periodic(session, project, report_id)


@router.put(
    "/periodic-reports/{report_id}",
    response_model=PeriodicOut,
    dependencies=[plan_feature("periodic_reports")],
)
async def update_periodic(
    org_id: UUID,
    project_id: UUID,
    report_id: UUID,
    body: TorUpdate,
    member: Planner,
    session: SessionDep,
) -> PeriodicReport:
    project = await svc.get_project(session, org_id, project_id)
    report = await periodic_svc.get_periodic(session, project, report_id)
    if report.status != ReportStatus.DRAFT:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Seuls les rapports en brouillon peuvent être modifiés"
        )
    sections = [s.model_dump() for s in body.sections]
    if body.title == report.title and sections == report.sections:
        return report
    report.title, report.sections = body.title, sections
    report.version += 1
    periodic_svc.snapshot(session, report, member.user_id, "Modification")
    _log(session, member, "periodic.updated", "periodic_report", report.id, {"title": report.title})
    await session.commit()
    await session.refresh(report)
    return report


@router.post(
    "/periodic-reports/{report_id}/refresh",
    response_model=PeriodicOut,
    dependencies=[plan_feature("periodic_reports")],
)
async def refresh_tables(
    org_id: UUID, project_id: UUID, report_id: UUID, member: Planner, session: SessionDep
) -> PeriodicReport:
    """Recalcule les tableaux (activités, indicateurs, budget) avec les données actuelles."""
    project = await svc.get_project(session, org_id, project_id)
    report = await periodic_svc.get_periodic(session, project, report_id)
    if report.status != ReportStatus.DRAFT:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Seuls les rapports en brouillon peuvent être modifiés"
        )
    computed = await periodic_svc.computed_sections(
        session, project, report.period_start, report.period_end, report.kind
    )
    sections = [{**s, "content": computed.get(s["key"], s["content"])} for s in report.sections]
    if sections != report.sections:
        report.sections = sections
        report.version += 1
        periodic_svc.snapshot(session, report, member.user_id, "Tableaux recalculés")
        _log(
            session,
            member,
            "periodic.updated",
            "periodic_report",
            report.id,
            {"title": report.title},
        )
        await session.commit()
        await session.refresh(report)
    return report


@router.post(
    "/periodic-reports/{report_id}/check",
    response_model=PeriodicOut,
    dependencies=[plan_feature("periodic_reports")],
)
async def check_periodic(
    org_id: UUID, project_id: UUID, report_id: UUID, member: Planner, session: SessionDep
) -> PeriodicReport:
    """Revue technique MEAL : chiffres, indicateurs et preuves vérifiés avant l'approbation."""
    if member.role not in (Role.ADMIN, Role.MEAL_OFFICER):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Réservé au chargé MEAL")
    project = await svc.get_project(session, org_id, project_id)
    report = await periodic_svc.get_periodic(session, project, report_id, for_update=True)
    if report.status != ReportStatus.SUBMITTED:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Seuls les rapports soumis peuvent être vérifiés"
        )
    if report.reviewed_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce rapport a déjà été vérifié")
    await workflow.forbid_self_approval(session, report.submitted_by, member)
    report.reviewed_by, report.reviewed_at = member.user_id, datetime.now(UTC)
    _log(session, member, "periodic.checked", "periodic_report", report.id, {"title": report.title})
    await session.commit()
    await session.refresh(report)
    return report


@router.post(
    "/periodic-reports/{report_id}/send",
    response_model=PeriodicOut,
    dependencies=[plan_feature("periodic_reports")],
)
async def send_periodic(
    org_id: UUID,
    project_id: UUID,
    report_id: UUID,
    body: PeriodicSend,
    member: ProjectAdmin,
    session: SessionDep,
) -> PeriodicReport:
    """Enregistre l'envoi au bailleur : date, version envoyée, destinataire."""
    project = await svc.get_project(session, org_id, project_id)
    report = await periodic_svc.get_periodic(session, project, report_id, for_update=True)
    if report.status != ReportStatus.APPROVED:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Seuls les rapports approuvés peuvent être envoyés"
        )
    report.sent_by, report.sent_at = member.user_id, datetime.now(UTC)
    report.sent_version = report.version
    report.sent_to, report.sent_note = body.to.strip(), body.note.strip()
    _log(
        session,
        member,
        "periodic.sent",
        "periodic_report",
        report.id,
        {"title": report.title, "to": report.sent_to, "version": report.version},
    )
    await session.commit()
    await session.refresh(report)
    return report


@router.post(
    "/periodic-reports/{report_id}/feedback",
    response_model=PeriodicOut,
    dependencies=[plan_feature("periodic_reports")],
)
async def donor_feedback(
    org_id: UUID,
    project_id: UUID,
    report_id: UUID,
    body: DonorFeedback,
    member: Planner,
    session: SessionDep,
) -> PeriodicReport:
    """Note le retour du bailleur sur le rapport envoyé."""
    project = await svc.get_project(session, org_id, project_id)
    report = await periodic_svc.get_periodic(session, project, report_id, for_update=True)
    if report.sent_at is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Ce rapport n'a pas encore été envoyé au bailleur"
        )
    report.donor_feedback = body.comment.strip()
    report.donor_feedback_at = datetime.now(UTC)
    _log(
        session, member, "periodic.feedback", "periodic_report", report.id, {"title": report.title}
    )
    await session.commit()
    await session.refresh(report)
    return report


@router.post(
    "/periodic-reports/{report_id}/{action}",
    response_model=PeriodicOut,
    dependencies=[plan_feature("periodic_reports")],
)
async def transition_periodic(
    org_id: UUID,
    project_id: UUID,
    report_id: UUID,
    action: str,
    member: Planner,
    session: SessionDep,
    body: TorReview | None = None,
) -> PeriodicReport:
    project = await svc.get_project(session, org_id, project_id)
    report = await periodic_svc.get_periodic(session, project, report_id, for_update=True)
    if action == "approve":
        await workflow.forbid_self_approval(session, report.submitted_by, member)
        required = await session.scalar(
            select(Organization.report_review_required).where(Organization.id == org_id)
        )
        if required and report.reviewed_at is None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "La revue technique MEAL doit être faite avant l'approbation",
            )
    verb = workflow.transition(report, action, member, body.comment if body else "")
    if action in ("submit", "return", "reopen"):
        report.reviewed_by = report.reviewed_at = None
    if action == "reopen":
        report.sent_by = report.sent_at = report.sent_version = None
    _log(session, member, f"periodic.{verb}", "periodic_report", report.id, {"title": report.title})
    await session.commit()
    await session.refresh(report)
    return report


@router.delete(
    "/periodic-reports/{report_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[plan_feature("periodic_reports")],
)
async def delete_periodic(
    org_id: UUID, project_id: UUID, report_id: UUID, member: ProjectAdmin, session: SessionDep
) -> None:
    project = await svc.get_project(session, org_id, project_id)
    report = await periodic_svc.get_periodic(session, project, report_id)
    _log(session, member, "periodic.deleted", "periodic_report", report.id, {"title": report.title})
    await session.delete(report)
    await session.commit()


@router.get("/periodic-reports/{report_id}/versions", response_model=list[TorVersionOut])
async def list_periodic_versions(
    org_id: UUID, project_id: UUID, report_id: UUID, _: AnyMember, session: SessionDep
) -> list[PeriodicReportVersion]:
    project = await svc.get_project(session, org_id, project_id)
    report = await periodic_svc.get_periodic(session, project, report_id)
    rows = await session.scalars(
        select(PeriodicReportVersion)
        .where(PeriodicReportVersion.report_id == report.id)
        .order_by(PeriodicReportVersion.version.desc())
    )
    return list(rows)


async def _render(session: SessionDep, project: Project, report: PeriodicReport, fmt: str) -> bytes:
    document = periodic_svc.render_document(project, report)
    document.layout = (
        await templates.layout_for(session, project, "periodic", report.template_id)
        or document.layout
    )
    if report.kind == PeriodicKind.MONTHLY:
        document.figures = await periodic_svc.period_figures(
            session, project, report.period_start, report.period_end
        )
        document.figures_title = tr("Photos du mois", project.language)
    return await asyncio.to_thread(to_docx if fmt == "docx" else to_pdf, document)


def _slug(title: str) -> str:
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", ascii_title).strip("-")[:60] or "Rapport"


@router.get("/periodic-reports/{report_id}/evidence.zip")
async def export_evidence(
    org_id: UUID, project_id: UUID, report_id: UUID, member: AnyMember, session: SessionDep
) -> Response:
    """Le rapport en PDF et toutes ses pièces justificatives (photos avec consentement)."""
    project = await svc.get_project(session, org_id, project_id)
    report = await periodic_svc.get_periodic(session, project, report_id)
    pdf = await _render(session, project, report, "pdf")
    # Les originaux avec visages (non floutés) restent aux responsables, comme une par une.
    content, with_faces = await periodic_svc.evidence_archive(
        session,
        project,
        report,
        pdf,
        originals=member.role in FACE_ROLES,
        user_id=member.user_id,
    )
    _log(
        session,
        member,
        "export.periodic_evidence",
        "periodic_report",
        report.id,
        {"title": report.title, "format": "zip", "originals_with_faces": with_faces},
    )
    await session.commit()
    return Response(
        content,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{_slug(report.title)}-pieces.zip"'},
    )


@router.get("/periodic-reports/{report_id}/export.{fmt}")
async def export_periodic(
    org_id: UUID,
    project_id: UUID,
    report_id: UUID,
    fmt: str,
    member: AnyMember,
    session: SessionDep,
) -> Response:
    if fmt not in MEDIA_TYPES:
        raise svc.not_found("Format")
    project = await svc.get_project(session, org_id, project_id)
    report = await periodic_svc.get_periodic(session, project, report_id)
    content = await _render(session, project, report, fmt)
    slug = _slug(report.title)
    _log(
        session,
        member,
        "export.periodic_report",
        "periodic_report",
        report.id,
        {"title": report.title, "format": fmt},
    )
    await session.commit()
    return Response(
        content,
        media_type=MEDIA_TYPES[fmt],
        headers={"Content-Disposition": f'attachment; filename="{slug}-v{report.version}.{fmt}"'},
    )

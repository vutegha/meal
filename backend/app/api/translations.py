"""Traduction FR ↔ EN des TdR et des rapports pour un bailleur (tâche longue, 1 crédit)."""

import asyncio
import re
import unicodedata
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select

from app.api.deps import AnyMember, SessionDep
from app.api.projects import Planner, _log
from app.documents.render import to_docx, to_pdf
from app.models import Job, JobStatus
from app.schemas.ai import JobOut, TranslationIn
from app.services import billing, translation
from app.services import projects as svc
from app.services.jobs import enqueue

router = APIRouter(prefix="/orgs/{org_id}/projects/{project_id}", tags=["documents et IA"])

MEDIA_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}


@router.post("/translations", response_model=JobOut, status_code=202)
async def start_translation(
    org_id: UUID, project_id: UUID, body: TranslationIn, member: Planner, session: SessionDep
) -> Job:
    """Traduit le document dans l'autre langue ; l'original n'est pas modifié."""
    project = await svc.get_project(session, org_id, project_id)
    # Vérifie que le document existe dans ce projet avant de consommer quoi que ce soit.
    await translation.source(session, project, body.document, body.document_id)
    reason = await billing.ai_block_reason(session, org_id, "document_translation")
    if reason:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, reason)
    job = Job(
        organization_id=org_id,
        project_id=project.id,
        kind="document_translation",
        params={
            "document": body.document,
            "document_id": str(body.document_id),
            "target": body.target,
        },
        created_by=member.user_id,
    )
    session.add(job)
    await session.flush()
    _log(session, member, "ai.translation_started", "job", job.id, {"document": body.document})
    await session.commit()
    await enqueue(job)
    await session.refresh(job)
    return job


@router.get("/translations/{job_id}/export.{fmt}")
async def export_translation(
    org_id: UUID, project_id: UUID, job_id: UUID, fmt: str, _: AnyMember, session: SessionDep
) -> Response:
    if fmt not in MEDIA_TYPES:
        raise svc.not_found("Format")
    project = await svc.get_project(session, org_id, project_id)
    job = await session.scalar(
        select(Job).where(
            Job.id == job_id,
            Job.project_id == project.id,
            Job.kind == "document_translation",
            Job.status == JobStatus.SUCCEEDED,
        )
    )
    if job is None:
        raise svc.not_found("Traduction")
    document = await translation.render(session, project, job)
    content = await asyncio.to_thread(to_docx if fmt == "docx" else to_pdf, document)
    ascii_title = unicodedata.normalize("NFKD", document.title).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^A-Za-z0-9]+", "-", ascii_title).strip("-")[:60] or "Document"
    target = job.params["target"].upper()
    return Response(
        content,
        media_type=MEDIA_TYPES[fmt],
        headers={"Content-Disposition": f'attachment; filename="{slug}-{target}.{fmt}"'},
    )

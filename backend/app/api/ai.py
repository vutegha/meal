from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, UploadFile, status
from sqlalchemy import func, literal_column, select

from app import i18n
from app.api.deps import AnyMember, OrgAdmin, SessionDep
from app.api.projects import Planner, _log
from app.core.config import get_settings
from app.documents.storage import get_storage
from app.llm.client import LLMError
from app.models import (
    AiCall,
    AiProposal,
    DocumentPage,
    DocumentStatus,
    Job,
    JobStatus,
    Project,
    ProposalStatus,
    SourceDocument,
)
from app.schemas.ai import (
    AiCallOut,
    AiUsage,
    AiUsageRow,
    ApplyLogframeIn,
    DocumentOut,
    JobOut,
    LogframeProposal,
    ProposalOut,
    SearchHit,
)
from app.schemas.question import ProjectAnswer, ProjectQuestionIn
from app.services import billing, project_question, search
from app.services import projects as svc
from app.services.ai import month_cost, month_start
from app.services.documents import ingest, pending_ocr
from app.services.jobs import enqueue, expected_seconds
from app.services.proposals import apply_logframe

router = APIRouter(prefix="/orgs/{org_id}", tags=["documents et IA"])
PROJECT = "/projects/{project_id}"


# --- Documents -------------------------------------------------------------


@router.get(f"{PROJECT}/documents", response_model=list[DocumentOut])
async def list_documents(
    org_id: UUID, project_id: UUID, _: Planner, session: SessionDep
) -> list[SourceDocument]:
    project = await svc.get_project(session, org_id, project_id)
    rows = await session.scalars(
        select(SourceDocument)
        .where(SourceDocument.project_id == project.id)
        .order_by(SourceDocument.created_at)
    )
    return list(rows)


@router.post(
    f"{PROJECT}/documents", response_model=DocumentOut, status_code=status.HTTP_201_CREATED
)
async def upload_document(
    org_id: UUID, project_id: UUID, file: UploadFile, member: Planner, session: SessionDep
) -> SourceDocument:
    project = await svc.get_project(session, org_id, project_id)
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    document = await ingest(
        session,
        project=project,
        filename=file.filename or "document",
        content_type=file.content_type,
        data=data,
        uploaded_by=member.user_id,
    )
    _log(
        session,
        member,
        "document.uploaded",
        "source_document",
        document.id,
        {"name": document.filename},
    )
    ocr = await pending_ocr(session, document)
    await session.commit()
    if ocr is not None:
        await enqueue(ocr)
    await session.refresh(document)
    return document


@router.delete(f"{PROJECT}/documents/{{document_id}}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    org_id: UUID, project_id: UUID, document_id: UUID, member: Planner, session: SessionDep
) -> None:
    project = await svc.get_project(session, org_id, project_id)
    document = await session.scalar(
        select(SourceDocument).where(
            SourceDocument.id == document_id, SourceDocument.project_id == project.id
        )
    )
    if document is None:
        raise svc.not_found("Document")
    _log(
        session,
        member,
        "document.deleted",
        "source_document",
        document.id,
        {"name": document.filename},
    )
    await session.delete(document)
    await session.commit()
    await get_storage().delete(document.storage_key)


@router.get(f"{PROJECT}/documents/search", response_model=list[SearchHit])
async def search_documents(
    org_id: UUID,
    project_id: UUID,
    _: Planner,
    session: SessionDep,
    q: str = Query(min_length=2, max_length=200),
) -> list[SearchHit]:
    project = await svc.get_project(session, org_id, project_id)
    hits = await search.search_pages(session, project, q, limit=20)
    # Embeddings calculés pendant la recherche : conservés pour les suivantes.
    await session.commit()
    if not hits:
        return []
    snippet = func.ts_headline(
        literal_column("'french'"),
        DocumentPage.text,
        search.text_query(q),
        "StartSel=«, StopSel=», MaxWords=30, MinWords=10",
    )
    rows = {
        page_id: (document_id, filename, number, text)
        for page_id, document_id, filename, number, text in await session.execute(
            select(
                DocumentPage.id,
                DocumentPage.document_id,
                SourceDocument.filename,
                DocumentPage.number,
                snippet,
            )
            .join(SourceDocument)
            .where(DocumentPage.id.in_([h.page_id for h in hits]))
        )
    }
    return [
        SearchHit(
            document_id=rows[h.page_id][0],
            filename=rows[h.page_id][1],
            page=rows[h.page_id][2],
            snippet=rows[h.page_id][3],
            rank=h.score,
            semantic=not h.by_text,
        )
        for h in hits
        if h.page_id in rows
    ]


@router.post(f"{PROJECT}/ask", response_model=ProjectAnswer)
async def ask_project(
    org_id: UUID, project_id: UUID, body: ProjectQuestionIn, _: Planner, session: SessionDep
) -> ProjectAnswer:
    """« Demander au projet » : une question en langage courant, une réponse appuyée sur les
    chiffres calculés par le serveur et les documents du projet, avec ses sources."""
    project = await svc.get_project(session, org_id, project_id)
    try:
        answer = await project_question.answer(session, project, body.question, i18n.current())
    except LLMError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    # Embeddings calculés pendant la recherche : conservés pour les suivantes.
    await session.commit()
    return answer


# --- Extraction et propositions ---------------------------------------------------


EXTRACTION_RUNNING = "Une extraction est déjà en cours pour ce projet"
ALREADY_EXTRACTED = (
    "Ces documents ont déjà été extraits : la proposition est conservée sur la page. "
    "Importez un nouveau document pour relancer une extraction"
)


def same_documents(payload: dict[str, Any], ready: list[Any]) -> bool:
    """Vrai si la proposition a été faite sur exactement ces documents lisibles."""
    hashes = payload.get("source_hashes")
    if hashes:
        return sorted(hashes) == sorted(row.sha256 for row in ready)
    # Propositions antérieures aux empreintes : comparaison par nom de fichier.
    return sorted(payload.get("documents") or []) == sorted(row.filename for row in ready)


async def _already_extracted(session: SessionDep, project_id: UUID, ready: list[Any]) -> bool:
    """Une proposition en attente ou enregistrée couvre déjà ces documents (crédits Trasséo)."""
    rows: Any = await session.scalars(
        select(AiProposal.payload).where(
            AiProposal.project_id == project_id,
            AiProposal.kind == "logframe",
            AiProposal.status.in_((ProposalStatus.PENDING, ProposalStatus.APPLIED)),
        )
    )
    return any(same_documents(payload, ready) for payload in rows)


@router.post(
    f"{PROJECT}/ai/logframe-extraction", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED
)
async def start_logframe_extraction(
    org_id: UUID, project_id: UUID, member: Planner, session: SessionDep
) -> Job:
    project = await svc.get_project(session, org_id, project_id)
    ready = list(
        await session.execute(
            select(SourceDocument.sha256, SourceDocument.filename).where(
                SourceDocument.project_id == project.id,
                SourceDocument.status == DocumentStatus.EXTRACTED,
            )
        )
    )
    if not ready:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Importez d'abord au moins un document lisible"
        )
    running = await session.scalar(
        select(func.count())
        .select_from(Job)
        .where(
            Job.project_id == project.id,
            Job.kind == "logframe_extraction",
            Job.status.in_((JobStatus.QUEUED, JobStatus.RUNNING)),
            # Une tâche abandonnée (worker arrêté) ne bloque pas le bouton indéfiniment.
            Job.created_at > datetime.now(UTC) - timedelta(minutes=30),
        )
    )
    if running:
        raise HTTPException(status.HTTP_409_CONFLICT, EXTRACTION_RUNNING)
    if await _already_extracted(session, project.id, ready):
        raise HTTPException(status.HTTP_409_CONFLICT, ALREADY_EXTRACTED)
    job = Job(
        organization_id=org_id,
        project_id=project.id,
        kind="logframe_extraction",
        created_by=member.user_id,
    )
    session.add(job)
    await session.flush()
    _log(session, member, "ai.extraction_started", "job", job.id, {"title": project.title})
    await session.commit()
    await enqueue(job)
    await session.refresh(job)
    return job


@router.get("/jobs/{job_id}", response_model=JobOut)
async def get_job(org_id: UUID, job_id: UUID, _: AnyMember, session: SessionDep) -> JobOut:
    job = await session.scalar(select(Job).where(Job.id == job_id, Job.organization_id == org_id))
    if job is None:
        raise svc.not_found("Tâche")
    out = JobOut.model_validate(job)
    if job.status in (JobStatus.QUEUED, JobStatus.RUNNING):
        out.expected_seconds = await expected_seconds(session, org_id, job.kind)
    return out


async def _get_proposal(
    session: SessionDep, org_id: UUID, project_id: UUID, proposal_id: UUID
) -> AiProposal:
    project = await svc.get_project(session, org_id, project_id)
    proposal = await session.scalar(
        select(AiProposal).where(AiProposal.id == proposal_id, AiProposal.project_id == project.id)
    )
    if proposal is None:
        raise svc.not_found("Proposition")
    return proposal


@router.get(f"{PROJECT}/proposals", response_model=list[ProposalOut])
async def list_proposals(
    org_id: UUID, project_id: UUID, _: Planner, session: SessionDep
) -> list[AiProposal]:
    project = await svc.get_project(session, org_id, project_id)
    rows = await session.scalars(
        select(AiProposal)
        .where(AiProposal.project_id == project.id)
        .order_by(AiProposal.created_at.desc())
    )
    return list(rows)


@router.get(f"{PROJECT}/proposals/{{proposal_id}}", response_model=ProposalOut)
async def get_proposal(
    org_id: UUID, project_id: UUID, proposal_id: UUID, _: Planner, session: SessionDep
) -> AiProposal:
    return await _get_proposal(session, org_id, project_id, proposal_id)


def retained(stored: LogframeProposal, body: ApplyLogframeIn) -> dict[str, Any]:
    """Ce que l'équipe a gardé, pour relire le rapport d'extraction après l'enregistrement."""
    titles = {n.ref: n.title for n in stored.nodes}
    kept_indicators = {(i.node_ref, i.code, i.name) for i in body.indicators}
    kept_lines = {(b.activity_ref, b.label) for b in body.budget_lines}
    return {
        "nodes": [n.ref for n in body.nodes],
        "titles": {n.ref: n.title for n in body.nodes if titles.get(n.ref) != n.title},
        "indicators": [
            index
            for index, i in enumerate(stored.indicators)
            if (i.node_ref, i.code, i.name) in kept_indicators
        ],
        "budget_lines": [
            index
            for index, b in enumerate(stored.budget_lines)
            if (b.activity_ref, b.label) in kept_lines
        ],
    }


def _ensure_pending(proposal: AiProposal) -> None:
    if proposal.status != ProposalStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette proposition a déjà été traitée")


@router.post(f"{PROJECT}/proposals/{{proposal_id}}/apply", response_model=ProposalOut)
async def apply_proposal(
    org_id: UUID,
    project_id: UUID,
    proposal_id: UUID,
    body: ApplyLogframeIn,
    member: Planner,
    session: SessionDep,
) -> AiProposal:
    proposal = await _get_proposal(session, org_id, project_id, proposal_id)
    _ensure_pending(proposal)
    project = await svc.get_project(session, org_id, project_id)
    stored = LogframeProposal.model_validate(proposal.payload)
    counts = await apply_logframe(session, project, body, stored.project, stored.summary)
    proposal.payload = {**proposal.payload, "retained": retained(stored, body)}
    proposal.status = ProposalStatus.APPLIED
    proposal.reviewed_by = member.user_id
    proposal.reviewed_at = datetime.now(UTC)
    _log(session, member, "ai.proposal_applied", "ai_proposal", proposal.id, counts)
    await session.commit()
    await session.refresh(proposal)
    return proposal


@router.post(f"{PROJECT}/proposals/{{proposal_id}}/reject", response_model=ProposalOut)
async def reject_proposal(
    org_id: UUID, project_id: UUID, proposal_id: UUID, member: Planner, session: SessionDep
) -> AiProposal:
    proposal = await _get_proposal(session, org_id, project_id, proposal_id)
    _ensure_pending(proposal)
    proposal.status = ProposalStatus.REJECTED
    proposal.reviewed_by = member.user_id
    proposal.reviewed_at = datetime.now(UTC)
    _log(session, member, "ai.proposal_rejected", "ai_proposal", proposal.id)
    await session.commit()
    await session.refresh(proposal)
    return proposal


@router.get("/ai/usage", response_model=AiUsage)
async def ai_usage(org_id: UUID, _: OrgAdmin, session: SessionDep) -> AiUsage:
    start = month_start()
    in_org = AiCall.organization_id == org_id
    totals = (
        func.count(),
        func.count().filter(AiCall.status != "ok"),
        func.coalesce(func.sum(AiCall.cost_usd), 0),
        func.coalesce(func.sum(AiCall.input_tokens), 0),
        func.coalesce(func.sum(AiCall.output_tokens), 0),
    )

    def rows(result: Any, labels: dict[str, str] | None = None) -> list[AiUsageRow]:
        return [
            AiUsageRow(
                key=str(key or ""),
                label=(labels or {}).get(str(key), ""),
                calls=calls,
                errors=errors,
                cost_usd=cost,
                input_tokens=tokens_in,
                output_tokens=tokens_out,
            )
            for key, calls, errors, cost, tokens_in, tokens_out in result
        ]

    by_purpose = await session.execute(
        select(AiCall.purpose, *totals)
        .where(in_org, AiCall.created_at >= start)
        .group_by(AiCall.purpose)
        .order_by(func.sum(AiCall.cost_usd).desc())
    )
    by_project = await session.execute(
        select(AiCall.project_id, *totals)
        .where(in_org, AiCall.created_at >= start)
        .group_by(AiCall.project_id)
        .order_by(func.sum(AiCall.cost_usd).desc())
    )
    projects = {
        str(p.id): f"{p.code} · {p.title}"
        for p in await session.scalars(select(Project).where(Project.organization_id == org_id))
    }
    month = func.to_char(func.date_trunc("month", AiCall.created_at), "YYYY-MM")
    first = (start - timedelta(days=150)).replace(day=1)
    by_month = await session.execute(
        select(month, *totals)
        .where(in_org, AiCall.created_at >= first)
        .group_by(month)
        .order_by(month)
    )
    recent = await session.execute(
        select(AiCall, Project.code)
        .outerjoin(Project, Project.id == AiCall.project_id)
        .where(in_org)
        .order_by(AiCall.created_at.desc())
        .limit(25)
    )
    purpose_rows = rows(by_purpose)
    cap = await billing.ai_cap(session, org_id)
    return AiUsage(
        month_cost_usd=await month_cost(session, org_id),
        monthly_budget_usd=cap,
        calls_this_month=sum(r.calls for r in purpose_rows),
        by_purpose=purpose_rows,
        by_project=rows(by_project, projects),
        by_month=rows(by_month),
        recent=[
            AiCallOut.model_validate(call).model_copy(update={"project_code": code})
            for call, code in recent
        ],
    )

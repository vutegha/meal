"""Enregistrements audio des activités : enregistrés dans la fiche de l'activité, transcrits sur
le serveur, puis analysés par Trasséo dans le contexte de l'activité (sur demande, 1 crédit).

Lecture : tout membre qui voit le projet. Dépôt : tous les rôles sauf le lecteur. Un
enregistrement se corrige, se relance ou se supprime par la personne qui l'a déposé ou un
responsable (administrateur, chef de projet, chargé de suivi-évaluation).
"""

import asyncio
import re
from datetime import UTC, date, datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.api.deps import AnyMember, SessionDep, require_membership
from app.api.executions import _check_size, _limit, _measure
from app.core.config import get_settings
from app.documents.filetypes import EXTENSIONS, HEAD_BYTES, media_type, served_type
from app.documents.storage import get_storage
from app.models import (
    ActivityRecording,
    Job,
    LogframeNode,
    Membership,
    Project,
    RecordingStatus,
    Role,
    User,
)
from app.schemas.ai import JobOut
from app.schemas.recording import RecordingAnalysis, RecordingOut, RecordingUpdate
from app.services import audit, transcription
from app.services import projects as svc
from app.services import tasks as tasks_svc
from app.services.jobs import enqueue

router = APIRouter(prefix="/orgs/{org_id}/projects/{project_id}", tags=["enregistrements"])

Writer = Annotated[Membership, Depends(require_membership(*tasks_svc.WRITER_ROLES))]
# Corrigent, relancent et suppriment tous les enregistrements du projet.
MANAGER_ROLES = (Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER)
CONSENT_REQUIRED = (
    "Confirmez que les personnes enregistrées ont été informées et ont donné leur accord"
)
NOT_AUDIO = "Format non reconnu : déposez un enregistrement audio (mp3, m4a, wav, ogg, webm…)"


def _log(
    session: SessionDep,
    member: Membership,
    action: str,
    recording: ActivityRecording,
    data: dict[str, object] | None = None,
) -> None:
    audit.record(
        session,
        organization_id=member.organization_id,
        actor_id=member.user_id,
        action=action,
        entity_type="activity_recording",
        entity_id=recording.id,
        data=data or {},
    )


async def _activity(session: SessionDep, project: Project, node_id: UUID) -> LogframeNode:
    node = await svc.get_node(session, project, node_id)
    if node.level not in svc.ACTIVITY_LEVELS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Seules les activités ont des enregistrements"
        )
    return node


async def _get(session: SessionDep, project: Project, recording_id: UUID) -> ActivityRecording:
    recording = await session.scalar(
        select(ActivityRecording).where(
            ActivityRecording.id == recording_id, ActivityRecording.project_id == project.id
        )
    )
    if recording is None:
        raise svc.not_found("Enregistrement")
    return recording


def _can_edit(member: Membership, recording: ActivityRecording) -> bool:
    return member.role in MANAGER_ROLES or (
        member.role in tasks_svc.WRITER_ROLES and recording.uploaded_by == member.user_id
    )


def _require_edit(member: Membership, recording: ActivityRecording) -> None:
    if not _can_edit(member, recording):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Seule la personne qui a déposé l'enregistrement ou un responsable peut le modifier",
        )


async def _out(
    session: SessionDep, member: Membership, recordings: list[ActivityRecording]
) -> list[RecordingOut]:
    ids = {r.uploaded_by for r in recordings if r.uploaded_by}
    names = (
        dict((await session.execute(select(User.id, User.full_name).where(User.id.in_(ids)))).all())
        if ids
        else {}
    )
    result = []
    for r in recordings:
        analysis = dict(r.analysis or {})
        refs = analysis.pop("indicator_refs", {}) or {}
        minutes_edited = bool(analysis.pop("minutes_edited", False))
        result.append(
            RecordingOut(
                id=r.id,
                activity_id=r.activity_id,
                title=r.title,
                recorded_on=r.recorded_on,
                filename=r.filename,
                content_type=r.content_type,
                size_bytes=r.size_bytes,
                duration_seconds=r.duration_seconds,
                language=r.language,
                detected_language=r.detected_language,
                status=r.status,
                error=r.error,
                transcript=r.transcript,
                segments=r.segments or [],
                transcript_edited_at=r.transcript_edited_at,
                analyze_after=r.analyze_after,
                analysis_status=r.analysis_status,
                analysis=RecordingAnalysis.model_validate(analysis) if analysis else None,
                analysis_error=r.analysis_error,
                analyzed_at=r.analyzed_at,
                uploaded_by_name=names.get(r.uploaded_by) if r.uploaded_by else None,
                created_at=r.created_at,
                indicator_refs=refs,
                minutes_edited=minutes_edited,
                can_edit=_can_edit(member, r),
            )
        )
    return result


async def _start(
    session: SessionDep, member: Membership, recording: ActivityRecording, kind: str
) -> Job:
    job = Job(
        organization_id=recording.organization_id,
        project_id=recording.project_id,
        kind=kind,
        params={"recording_id": str(recording.id)},
        created_by=member.user_id,
    )
    session.add(job)
    await session.flush()
    return job


@router.get("/activities/{node_id}/recordings", response_model=list[RecordingOut])
async def list_recordings(
    org_id: UUID, project_id: UUID, node_id: UUID, member: AnyMember, session: SessionDep
) -> list[RecordingOut]:
    project = await svc.get_project(session, org_id, project_id)
    node = await _activity(session, project, node_id)
    rows = await session.scalars(
        select(ActivityRecording)
        .where(ActivityRecording.activity_id == node.id)
        .order_by(ActivityRecording.recorded_on.desc(), ActivityRecording.created_at.desc())
    )
    return await _out(session, member, list(rows))


@router.post(
    "/activities/{node_id}/recordings",
    response_model=RecordingOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_recording(
    org_id: UUID,
    project_id: UUID,
    node_id: UUID,
    member: Writer,
    session: SessionDep,
    file: UploadFile,
    consent_given: Annotated[bool, Form()],
    title: Annotated[str, Form(max_length=200)] = "",
    recorded_on: Annotated[date | None, Form()] = None,
    language: Annotated[str, Form(max_length=8)] = "",
    analyze_after: Annotated[bool, Form()] = True,
    duration_seconds: Annotated[float | None, Form(ge=0)] = None,
) -> RecordingOut:
    """Dépose un enregistrement (fait dans la fiche ou téléversé) puis lance sa transcription,
    suivie, si demandé, de l'analyse par Trasséo."""
    project = await svc.get_project(session, org_id, project_id)
    node = await _activity(session, project, node_id)
    if not consent_given:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, CONSENT_REQUIRED)
    if language and language not in transcription.LANGUAGES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Langue non prise en charge")
    head = await file.read(HEAD_BYTES)
    await file.seek(0)
    mime = media_type(head, file.content_type)
    if mime is None:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, NOT_AUDIO)
    settings = get_settings()
    size, sha256 = await asyncio.to_thread(_measure, file.file, _limit(settings.max_media_mb))
    _check_size(size, settings.max_media_mb)
    measured = await asyncio.to_thread(_duration, file)
    duration = measured if measured is not None else duration_seconds
    if duration is not None and duration > settings.max_recording_minutes * 60:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Enregistrement trop long (maximum {settings.max_recording_minutes} minutes)",
        )
    # Le nom choisi par l'utilisateur reste en base, jamais dans le chemin du fichier.
    key = f"{org_id}/{project.id}/recordings/{node.id}/{uuid4()}.{EXTENSIONS[mime]}"
    await get_storage().put_file(key, file.file, mime)
    filename = (file.filename or "enregistrement")[:300]
    enabled = bool(settings.transcription_model)
    recording = ActivityRecording(
        organization_id=org_id,
        project_id=project.id,
        activity_id=node.id,
        title=title.strip() or filename,
        recorded_on=recorded_on or datetime.now(UTC).date(),
        filename=filename,
        content_type=mime,
        size_bytes=size,
        sha256=sha256,
        storage_key=key,
        duration_seconds=duration,
        consent_given=True,
        uploaded_by=member.user_id,
        language=language,
        status=RecordingStatus.PENDING if enabled else RecordingStatus.FAILED,
        error="" if enabled else "La transcription n'est pas activée sur ce serveur.",
        analyze_after=analyze_after,
        analysis_status="pending" if analyze_after and enabled else "",
    )
    session.add(recording)
    await session.flush()
    _log(session, member, "recording.added", recording, {"activity_id": str(node.id)})
    job = await _start(session, member, recording, "recording_transcription") if enabled else None
    await session.commit()
    if job is not None:
        await enqueue(job)
    await session.refresh(recording)
    return (await _out(session, member, [recording]))[0]


def _duration(file: UploadFile) -> float | None:
    """Durée lue dans le fichier téléversé (sans le charger en mémoire), ou None."""
    try:
        return transcription.duration_of(file.file)
    finally:
        file.file.seek(0)


@router.get("/recordings/{recording_id}/file")
async def recording_file(
    org_id: UUID, project_id: UUID, recording_id: UUID, member: AnyMember, session: SessionDep
) -> Response:
    project = await svc.get_project(session, org_id, project_id)
    recording = await _get(session, project, recording_id)
    content_type = served_type(recording.content_type)
    ascii_name = re.sub(r"[^\w. -]", "_", recording.filename, flags=re.ASCII) or "audio"
    headers = {
        "Content-Disposition": f'inline; filename="{ascii_name}"',
        "Cache-Control": "private, max-age=3600",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
        "Content-Length": str(recording.size_bytes),
    }
    return StreamingResponse(
        get_storage().stream(recording.storage_key), media_type=content_type, headers=headers
    )


@router.patch("/recordings/{recording_id}", response_model=RecordingOut)
async def update_recording(
    org_id: UUID,
    project_id: UUID,
    recording_id: UUID,
    body: RecordingUpdate,
    member: Writer,
    session: SessionDep,
) -> RecordingOut:
    """Titre, date ou transcription corrigée à la main."""
    project = await svc.get_project(session, org_id, project_id)
    recording = await _get(session, project, recording_id)
    _require_edit(member, recording)
    if body.title is not None:
        recording.title = body.title.strip() or recording.filename
    if body.recorded_on is not None:
        recording.recorded_on = body.recorded_on
    if body.transcript is not None and body.transcript != recording.transcript:
        if recording.status != RecordingStatus.TRANSCRIBED:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "La transcription n'est pas encore disponible"
            )
        recording.transcript = body.transcript.replace("\x00", "")
        recording.transcript_edited_at = datetime.now(UTC)
        _log(session, member, "recording.transcript_edited", recording)
    if body.minutes is not None and recording.analysis:
        recording.analysis = {
            **recording.analysis,
            "minutes": body.minutes.replace("\x00", ""),
            "minutes_edited": True,
        }
        _log(session, member, "recording.minutes_edited", recording)
    await session.commit()
    await session.refresh(recording)
    return (await _out(session, member, [recording]))[0]


@router.post(
    "/recordings/{recording_id}/transcribe",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def transcribe_recording(
    org_id: UUID, project_id: UUID, recording_id: UUID, member: Writer, session: SessionDep
) -> Job:
    """Relance la transcription (après un échec, ou dans une autre langue)."""
    project = await svc.get_project(session, org_id, project_id)
    recording = await _get(session, project, recording_id)
    _require_edit(member, recording)
    if not get_settings().transcription_model:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "La transcription n'est pas activée sur ce serveur"
        )
    if recording.status in (RecordingStatus.PENDING, RecordingStatus.TRANSCRIBING):
        raise HTTPException(status.HTTP_409_CONFLICT, "Transcription déjà en cours")
    recording.status = RecordingStatus.PENDING
    recording.error = ""
    recording.analysis_status = ""
    job = await _start(session, member, recording, "recording_transcription")
    await session.commit()
    await enqueue(job)
    await session.refresh(job)
    return job


@router.post(
    "/recordings/{recording_id}/analyze",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def analyze_recording(
    org_id: UUID, project_id: UUID, recording_id: UUID, member: Writer, session: SessionDep
) -> Job:
    """« Analyser avec Trasséo » : résumé, décisions, actions, chiffres et retours (1 crédit)."""
    project = await svc.get_project(session, org_id, project_id)
    recording = await _get(session, project, recording_id)
    _require_edit(member, recording)
    if recording.status != RecordingStatus.TRANSCRIBED or not recording.transcript.strip():
        raise HTTPException(
            status.HTTP_409_CONFLICT, "La transcription n'est pas encore disponible"
        )
    if recording.analysis_status in ("pending", "running"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Analyse déjà en cours")
    recording.analysis_status = "pending"
    recording.analysis_error = ""
    job = await _start(session, member, recording, "recording_analysis")
    _log(session, member, "ai.recording_analysis_started", recording)
    await session.commit()
    await enqueue(job)
    await session.refresh(job)
    return job


@router.delete("/recordings/{recording_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_recording(
    org_id: UUID, project_id: UUID, recording_id: UUID, member: Writer, session: SessionDep
) -> Response:
    project = await svc.get_project(session, org_id, project_id)
    recording = await _get(session, project, recording_id)
    _require_edit(member, recording)
    key = recording.storage_key
    _log(session, member, "recording.deleted", recording, {"filename": recording.filename})
    await session.delete(recording)
    await session.commit()
    await get_storage().delete(key)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

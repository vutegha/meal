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
from starlette.datastructures import Headers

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
from app.schemas.recording import (
    RecordingAnalysis,
    RecordingOut,
    RecordingUpdate,
    RecordingValidation,
)
from app.services import audit, transcription, uploads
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
AUDIO_DELETED = "L'audio a été effacé après la validation du compte rendu"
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


async def _get(
    session: SessionDep, project: Project, recording_id: UUID, lock: bool = False
) -> ActivityRecording:
    query = select(ActivityRecording).where(
        ActivityRecording.id == recording_id, ActivityRecording.project_id == project.id
    )
    recording = await session.scalar(query.with_for_update() if lock else query)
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
    ids = {i for r in recordings for i in (r.uploaded_by, r.minutes_validated_by) if i}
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
                minutes_validated_at=r.minutes_validated_at,
                minutes_validated_by_name=(
                    names.get(r.minutes_validated_by) if r.minutes_validated_by else None
                ),
                audio_deleted_at=r.audio_deleted_at,
                client_uuid=r.client_uuid,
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
    response: Response,
    consent_given: Annotated[bool, Form()],
    file: UploadFile | None = None,
    # Fichier envoyé par morceaux (PUT /uploads/{id}) : nom et type d'origine à part.
    upload_id: Annotated[UUID | None, Form()] = None,
    upload_filename: Annotated[str, Form(max_length=300)] = "",
    upload_content_type: Annotated[str, Form(max_length=200)] = "",
    client_uuid: Annotated[UUID | None, Form()] = None,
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
    if client_uuid:
        await svc.lock_client_uuid(session, client_uuid)
        existing = await session.scalar(
            select(ActivityRecording).where(
                ActivityRecording.client_uuid == client_uuid,
                ActivityRecording.project_id == project.id,
            )
        )
        if existing:
            response.status_code = status.HTTP_200_OK
            return (await _out(session, member, [existing]))[0]
    part = None
    if file is None:
        if upload_id is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Fichier manquant")
        part = uploads.part_path(org_id, member.user_id, upload_id)
        if not part.exists():
            raise HTTPException(status.HTTP_409_CONFLICT, "Envoi par morceaux introuvable")
        file = UploadFile(
            file=part.open("rb"),
            filename=upload_filename or "enregistrement",
            headers=Headers({"content-type": upload_content_type or "application/octet-stream"}),
        )
    try:
        recording = await _store(
            session,
            member,
            node,
            file,
            title=title,
            recorded_on=recorded_on,
            language=language,
            analyze_after=analyze_after,
            duration_seconds=duration_seconds,
            client_uuid=client_uuid,
        )
    finally:
        if part is not None:
            await file.close()
            part.unlink(missing_ok=True)
    return (await _out(session, member, [recording]))[0]


async def _store(
    session: SessionDep,
    member: Membership,
    node: LogframeNode,
    file: UploadFile,
    *,
    title: str,
    recorded_on: date | None,
    language: str,
    analyze_after: bool,
    duration_seconds: float | None,
    client_uuid: UUID | None,
) -> ActivityRecording:
    org_id, project_id = member.organization_id, node.project_id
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
    key = f"{org_id}/{project_id}/recordings/{node.id}/{uuid4()}.{EXTENSIONS[mime]}"
    await get_storage().put_file(key, file.file, mime)
    filename = (file.filename or "enregistrement")[:300]
    enabled = bool(settings.transcription_model)
    recording = ActivityRecording(
        organization_id=org_id,
        project_id=project_id,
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
        client_uuid=client_uuid,
    )
    session.add(recording)
    await session.flush()
    _log(session, member, "recording.added", recording, {"activity_id": str(node.id)})
    job = await _start(session, member, recording, "recording_transcription") if enabled else None
    await session.commit()
    if job is not None:
        await enqueue(job)
    await session.refresh(recording)
    return recording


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
    if recording.audio_deleted_at:
        raise HTTPException(status.HTTP_410_GONE, AUDIO_DELETED)
    content_type = served_type(recording.content_type)
    ascii_name = re.sub(r"[^\w. -]", "_", recording.filename, flags=re.ASCII) or "audio"
    headers = {
        "Content-Disposition": f'inline; filename="{ascii_name}"',
        # Rien ne reste dans le navigateur : l'audio peut être effacé.
        "Cache-Control": "private, no-store",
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
        recording.minutes_validated_at = None
        recording.minutes_validated_by = None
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
    recording = await _get(session, project, recording_id, lock=True)
    _require_edit(member, recording)
    if recording.audio_deleted_at:
        raise HTTPException(status.HTTP_409_CONFLICT, AUDIO_DELETED)
    if not get_settings().transcription_model:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "La transcription n'est pas activée sur ce serveur"
        )
    if recording.status in (RecordingStatus.PENDING, RecordingStatus.TRANSCRIBING):
        raise HTTPException(status.HTTP_409_CONFLICT, "Transcription déjà en cours")
    recording.status = RecordingStatus.PENDING
    recording.error = ""
    recording.analysis_status = ""
    recording.minutes_validated_at = None
    recording.minutes_validated_by = None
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
    recording = await _get(session, project, recording_id, lock=True)
    _require_edit(member, recording)
    if recording.status != RecordingStatus.TRANSCRIBED or not recording.transcript.strip():
        raise HTTPException(
            status.HTTP_409_CONFLICT, "La transcription n'est pas encore disponible"
        )
    if recording.analysis_status in ("pending", "running"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Analyse déjà en cours")
    recording.analysis_status = "pending"
    recording.analysis_error = ""
    recording.minutes_validated_at = None
    recording.minutes_validated_by = None
    job = await _start(session, member, recording, "recording_analysis")
    _log(session, member, "ai.recording_analysis_started", recording)
    await session.commit()
    await enqueue(job)
    await session.refresh(job)
    return job


@router.post("/recordings/{recording_id}/validate", response_model=RecordingOut)
async def validate_recording(
    org_id: UUID,
    project_id: UUID,
    recording_id: UUID,
    body: RecordingValidation,
    member: Writer,
    session: SessionDep,
) -> RecordingOut:
    """Valide le compte rendu relu et, si demandé, efface définitivement l'audio."""
    project = await svc.get_project(session, org_id, project_id)
    recording = await _get(session, project, recording_id, lock=True)
    _require_edit(member, recording)
    if (
        recording.status != RecordingStatus.TRANSCRIBED
        or recording.analysis_status in ("pending", "running")
        or not str((recording.analysis or {}).get("minutes", "")).strip()
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "Le compte rendu n'est pas encore prêt")
    if recording.minutes_validated_at is None:
        recording.minutes_validated_at = datetime.now(UTC)
        recording.minutes_validated_by = member.user_id
        _log(session, member, "recording.minutes_validated", recording)
    if body.delete_audio and recording.audio_deleted_at is None:
        # Fichier d'abord : si le stockage échoue, l'audio reste affiché et l'on recommence.
        await get_storage().delete(recording.storage_key)
        recording.audio_deleted_at = datetime.now(UTC)
        _log(session, member, "recording.audio_deleted", recording)
    await session.commit()
    await session.refresh(recording)
    return (await _out(session, member, [recording]))[0]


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

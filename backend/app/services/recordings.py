"""Enregistrements audio des activités : transcription (sur le serveur) puis analyse proposée
par Trasséo dans le contexte de l'activité. Voir app/models/recording.py.
"""

import tempfile
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.documents.filetypes import EXTENSIONS
from app.documents.storage import get_storage
from app.llm.client import LLMError
from app.llm.privacy import pseudonymize
from app.llm.prompts import recording_analysis as prompt
from app.models import (
    ActivityRecording,
    Indicator,
    Job,
    LogframeNode,
    Project,
    RecordingStatus,
)
from app.schemas.recording import RecordingAnalysis
from app.services import transcription
from app.services.ai import call_structured

PURPOSE = "recording_analysis"
# Au-delà, la transcription est coupée avant d'être proposée au modèle.
MAX_TRANSCRIPT_CHARS = 120_000


def clock(seconds: float) -> str:
    total = int(seconds)
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def timed_transcript(recording: ActivityRecording) -> str:
    """Transcription horodatée (« [01:23] … »), ou le texte corrigé à la main."""
    if recording.segments and recording.transcript_edited_at is None:
        return "\n".join(f"[{clock(s['start'])}] {s['text']}" for s in recording.segments)
    return recording.transcript


async def indicators_of(session: AsyncSession, activity: LogframeNode) -> list[Indicator]:
    """Indicateurs de l'activité et des niveaux qu'elle sert (résultat, objectif)."""
    ids: list[UUID] = [activity.id]
    node: LogframeNode | None = activity
    for _ in range(3):
        if node is None or node.parent_id is None:
            break
        node = await session.get(LogframeNode, node.parent_id)
        if node is not None:
            ids.append(node.id)
    return list(
        await session.scalars(
            select(Indicator).where(Indicator.node_id.in_(ids)).order_by(Indicator.code)
        )
    )


async def context(
    session: AsyncSession,
    project: Project,
    activity: LogframeNode,
    recording: ActivityRecording,
    indicators: list[Indicator],
) -> str:
    parent = await session.get(LogframeNode, activity.parent_id) if activity.parent_id else None
    lines = [
        f"Langue du projet (et de l'analyse) : {project.language}",
        f"Projet : {project.code} · {project.title}",
        f"Activité : {activity.code} {activity.title}".strip(),
    ]
    if activity.description:
        lines.append(f"Description de l'activité : {activity.description}")
    if parent is not None:
        lines.append(f"Résultat attendu : {parent.code} {parent.title}".strip())
    if activity.planned_start or activity.planned_end:
        lines.append(
            f"Période prévue : {activity.planned_start or '?'} → {activity.planned_end or '?'}"
        )
    lines.append(f"Enregistrement : {recording.title or recording.filename}")
    lines.append(f"Date de l'enregistrement : {recording.recorded_on.isoformat()}")
    if recording.detected_language or recording.language:
        lines.append(f"Langue parlée : {recording.language or recording.detected_language}")
    if indicators:
        lines.append("Indicateurs liés :")
        for index, indicator in enumerate(indicators, start=1):
            target = f", cible {indicator.target.normalize()}" if indicator.target else ""
            unit = f" ({indicator.unit})" if indicator.unit else ""
            lines.append(f"- I{index} : {indicator.code} {indicator.name}{unit}{target}".strip())
    return "\n".join(lines)


def indicator_refs(indicators: list[Indicator]) -> dict[str, str]:
    return {
        f"I{index}": f"{indicator.code} {indicator.name}".strip()
        for index, indicator in enumerate(indicators, start=1)
    }


async def _download(recording: ActivityRecording, folder: Path) -> Path:
    path = folder / f"audio.{EXTENSIONS.get(recording.content_type, 'bin')}"
    with path.open("wb") as out:
        async for chunk in get_storage().stream(recording.storage_key):
            out.write(chunk)
    return path


async def run_transcription(session: AsyncSession, job: Job) -> dict[str, Any]:
    recording = await session.get_one(ActivityRecording, UUID(job.params["recording_id"]))
    recording.status = RecordingStatus.TRANSCRIBING
    recording.error = ""
    await session.commit()
    try:
        with tempfile.TemporaryDirectory(prefix="trasseo-audio-") as folder:
            path = await _download(recording, Path(folder))
            result = await transcription.transcribe(path, recording.language or None)
    except transcription.TranscriptionError as exc:
        await session.rollback()
        recording = await session.get_one(ActivityRecording, recording.id)
        recording.status = RecordingStatus.FAILED
        recording.error = str(exc)
        recording.analysis_status = (
            "" if recording.analysis_status == "pending" else (recording.analysis_status)
        )
        await session.commit()
        raise LLMError(str(exc)) from exc
    recording = await session.get_one(ActivityRecording, recording.id)
    recording.transcript = result.text.replace("\x00", "")
    recording.segments = result.segments
    recording.detected_language = result.language[:8]
    recording.transcript_edited_at = None
    if result.duration:
        recording.duration_seconds = result.duration
    if not result.text.strip():
        recording.status = RecordingStatus.FAILED
        recording.error = "Aucune parole reconnue dans l'enregistrement."
        if recording.analysis_status == "pending":
            recording.analysis_status = ""
        await session.commit()
        return {"recording_id": str(recording.id), "chars": 0}
    recording.status = RecordingStatus.TRANSCRIBED
    await session.commit()
    if recording.analyze_after and recording.analysis_status == "pending":
        await analyze(session, recording)
    return {"recording_id": str(recording.id), "chars": len(recording.transcript)}


async def analyze(session: AsyncSession, recording: ActivityRecording) -> None:
    """Analyse proposée par Trasséo (1 crédit). Une erreur reste sur l'enregistrement : la
    transcription, elle, est gardée."""
    recording.analysis_status = "running"
    recording.analysis_error = ""
    await session.commit()
    project = await session.get_one(Project, recording.project_id)
    activity = await session.get_one(LogframeNode, recording.activity_id)
    indicators = await indicators_of(session, activity)
    text = pseudonymize(timed_transcript(recording))[:MAX_TRANSCRIPT_CHARS]
    try:
        result = await call_structured(
            session,
            organization_id=recording.organization_id,
            project_id=recording.project_id,
            purpose=PURPOSE,
            prompt_version=prompt.VERSION,
            model=get_settings().llm_model_drafting,
            system=prompt.SYSTEM,
            content=prompt.build_content(
                await context(session, project, activity, recording, indicators), text
            ),
            output_type=RecordingAnalysis,
            effort="medium",
            max_tokens=16000,
        )
    except LLMError as exc:
        await session.rollback()
        recording = await session.get_one(ActivityRecording, recording.id)
        recording.analysis_status = "failed"
        recording.analysis_error = str(exc)
        await session.commit()
        raise
    recording = await session.get_one(ActivityRecording, recording.id)
    recording.analysis = {
        **result.output.model_dump(),
        "indicator_refs": indicator_refs(indicators),
    }
    recording.analysis_status = "done"
    recording.analyzed_at = datetime.now(UTC)
    await session.commit()


async def run_analysis(session: AsyncSession, job: Job) -> dict[str, Any]:
    recording = await session.get_one(ActivityRecording, UUID(job.params["recording_id"]))
    await analyze(session, recording)
    return {"recording_id": str(recording.id)}


async def abandon(session: AsyncSession, job: Job, message: str) -> None:
    """Tâche interrompue : l'enregistrement ne reste pas « en cours »."""
    recording = await session.get(ActivityRecording, UUID(job.params["recording_id"]))
    if recording is None:
        return
    if job.kind == "recording_transcription" and recording.status in (
        RecordingStatus.PENDING,
        RecordingStatus.TRANSCRIBING,
    ):
        recording.status = RecordingStatus.FAILED
        recording.error = message
    if recording.analysis_status in ("pending", "running"):
        recording.analysis_status = "failed"
        recording.analysis_error = message


async def analyses_in(
    session: AsyncSession, project: Project, start: date, end: date
) -> list[tuple[ActivityRecording, LogframeNode]]:
    """Enregistrements analysés de la période, avec leur activité (rapports périodiques)."""
    rows = await session.execute(
        select(ActivityRecording, LogframeNode)
        .join(LogframeNode, LogframeNode.id == ActivityRecording.activity_id)
        .where(
            ActivityRecording.project_id == project.id,
            ActivityRecording.recorded_on >= start,
            ActivityRecording.recorded_on <= end,
            ActivityRecording.analysis_status == "done",
        )
        .order_by(ActivityRecording.recorded_on, ActivityRecording.created_at)
    )
    return [(recording, node) for recording, node in rows.all()]


def report_text(recording: ActivityRecording, activity: LogframeNode) -> str:
    """Ce que l'analyse apporte à un rapport : paragraphe, chiffres, difficultés, retours."""
    data = recording.analysis or {}
    analysis = RecordingAnalysis.model_validate(data)
    refs: dict[str, str] = data.get("indicator_refs", {})
    name = f"{activity.code} {activity.title}".strip()
    lines = [
        f"Activité : {name} — enregistrement du {recording.recorded_on.isoformat()} "
        f"« {recording.title or recording.filename} »",
        analysis.report_paragraph or analysis.summary,
    ]
    if analysis.minutes:
        lines.append("Compte rendu :\n" + analysis.minutes)
    if analysis.figures:
        lines.append(
            "Chiffres cités : "
            + " ; ".join(
                f"{f.label} : {f.value}"
                + (f" ({refs.get(f.indicator_ref, f.indicator_ref)})" if f.indicator_ref else "")
                for f in analysis.figures
            )
        )
    if analysis.decisions:
        lines.append("Décisions : " + " ; ".join(analysis.decisions))
    if analysis.issues:
        lines.append("Difficultés : " + " ; ".join(analysis.issues))
    if analysis.community_feedback:
        lines.append("Retours des participants : " + " ; ".join(analysis.community_feedback))
    return "\n".join(lines)

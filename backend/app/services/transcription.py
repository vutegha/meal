"""Transcription des enregistrements audio, sur le serveur, avec faster-whisper (Whisper).

L'audio ne quitte pas le serveur : seul le texte transcrit est ensuite proposé au modèle
d'analyse, sur demande. Le modèle Whisper est téléchargé au premier usage dans
`transcription_models_dir` puis gardé en mémoire par le worker. Whisper reconnaît le français,
l'anglais, le swahili, le lingala et le portugais, entre autres.
"""

import asyncio
import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, BinaryIO, Protocol

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Langues proposées à l'écran (vide : détectée).
LANGUAGES = ("fr", "en", "sw", "ln", "pt")


class TranscriptionError(Exception):
    """L'enregistrement n'a pas pu être transcrit (message destiné à l'utilisateur)."""


@dataclass
class Transcript:
    text: str
    language: str
    duration: float
    segments: list[dict[str, Any]] = field(default_factory=list)


class Transcriber(Protocol):
    def transcribe(self, path: Path, language: str | None) -> Transcript: ...


class WhisperTranscriber:
    """faster-whisper, chargé une fois par processus et partagé entre les tâches."""

    def __init__(self) -> None:
        self._model: Any = None
        self._lock = threading.Lock()

    def _load(self) -> Any:
        with self._lock:
            if self._model is None:
                from faster_whisper import WhisperModel

                settings = get_settings()
                if not settings.transcription_model:
                    raise TranscriptionError("La transcription n'est pas activée sur ce serveur.")
                Path(settings.transcription_models_dir).mkdir(parents=True, exist_ok=True)
                self._model = WhisperModel(
                    settings.transcription_model,
                    device=settings.transcription_device,
                    compute_type=settings.transcription_compute_type,
                    cpu_threads=settings.transcription_cpu_threads,
                    download_root=settings.transcription_models_dir,
                )
            return self._model

    def transcribe(self, path: Path, language: str | None) -> Transcript:
        try:
            model = self._load()
        except TranscriptionError:
            raise
        except Exception as exc:
            logger.exception("Modèle de transcription indisponible")
            raise TranscriptionError(
                "Le modèle de transcription n'a pas pu être chargé sur le serveur."
            ) from exc
        try:
            parts, info = model.transcribe(
                str(path), language=language or None, vad_filter=True, beam_size=5
            )
            segments = [
                {"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()}
                for s in parts
                if s.text.strip()
            ]
        except Exception as exc:
            logger.exception("Transcription impossible")
            raise TranscriptionError(
                "Enregistrement illisible : format non reconnu ou fichier abîmé."
            ) from exc
        return Transcript(
            text=" ".join(s["text"] for s in segments),
            language=info.language or (language or ""),
            duration=float(info.duration or 0),
            segments=segments,
        )


_transcriber: Transcriber | None = None


def get_transcriber() -> Transcriber:
    global _transcriber
    if _transcriber is None:
        _transcriber = WhisperTranscriber()
    return _transcriber


def set_transcriber(transcriber: Transcriber | None) -> None:
    """Pour les tests : un transcripteur factice."""
    global _transcriber
    _transcriber = transcriber


async def transcribe(path: Path, language: str | None) -> Transcript:
    # Calcul long (plusieurs minutes) : hors de la boucle d'événements du worker.
    return await asyncio.to_thread(get_transcriber().transcribe, path, language)


def duration_of(source: Path | BinaryIO) -> float | None:
    """Durée d'un enregistrement en secondes, lue dans le conteneur (PyAV), ou None."""
    try:
        import av

        with av.open(str(source) if isinstance(source, Path) else source, mode="r") as container:
            if container.duration:
                return container.duration / 1_000_000
            stream = next((s for s in container.streams if s.type == "audio"), None)
            if stream is not None and stream.duration and stream.time_base:
                return float(stream.duration * stream.time_base)
    except Exception:
        return None
    return None

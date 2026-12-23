"""Transcripteur factice : ni modèle Whisper à télécharger ni calcul (tests et bout en bout)."""

from pathlib import Path

from app.services.transcription import Transcript, TranscriptionError

# Réunion type d'une activité AVEC, découpée en passages horodatés.
SEGMENTS = [
    (0.0, 4.0, "Bonjour à toutes, merci d'être venues pour le lancement des AVEC."),
    (4.0, 9.5, "Nous sommes 32 participantes aujourd'hui, dont 5 membres du comité."),
    (9.5, 15.0, "Nous avons décidé de fixer la cotisation à 500 francs par semaine."),
    (15.0, 21.0, "Les kits ne sont pas encore arrivés, l'animateur doit relancer le fournisseur."),
    (21.0, 26.0, "Plusieurs femmes demandent que les réunions aient lieu le samedi."),
    (26.0, 29.0, "Pour me joindre, appelez le 0991234567."),
]


class FakeTranscriber:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str | None, int]] = []
        self.error: str | None = None
        self.segments = list(SEGMENTS)

    def transcribe(self, path: Path, language: str | None) -> Transcript:
        self.calls.append((path.suffix, language, path.stat().st_size))
        if self.error:
            raise TranscriptionError(self.error)
        segments = [{"start": s, "end": e, "text": text} for s, e, text in self.segments]
        return Transcript(
            text=" ".join(str(s["text"]) for s in segments),
            language=language or "fr",
            duration=self.segments[-1][1] if self.segments else 0.0,
            segments=segments,
        )

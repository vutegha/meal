"""Tendances des retours d'un projet : thèmes, signaux faibles et leçons proposées par l'IA.

Tâche longue (`feedback_trends`). Les retours sensibles ne quittent jamais le serveur : seuls
leurs nombres par mois et catégorie sont transmis. Les autres sont envoyés sans contact, numéros
et e-mails masqués, avec le résumé neutre du tri automatique quand il existe.
"""

from collections import Counter, defaultdict
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.llm.privacy import pseudonymize
from app.llm.prompts import feedback_trends as prompt
from app.models import FeedbackEntry, Job, Project
from app.schemas.accountability import FeedbackTrendsDraft
from app.services.ai import call_structured

DEFAULT_DAYS = 90
# Au-delà, seuls les plus récents sont analysés (coût et longueur du contexte).
MAX_ENTRIES = 400
MAX_TEXT = 500


def period(start: date | None, end: date | None, today: date | None = None) -> tuple[date, date]:
    end = end or today or date.today()
    return start or end - timedelta(days=DEFAULT_DAYS), end


def _text(entry: FeedbackEntry) -> str:
    summary = (entry.ai_triage or {}).get("summary") or ""
    return pseudonymize(summary or entry.description)[:MAX_TEXT]


async def run_feedback_trends(session: AsyncSession, job: Job) -> dict[str, Any]:
    project = await session.get_one(Project, job.project_id)
    start, end = date.fromisoformat(job.params["start"]), date.fromisoformat(job.params["end"])
    rows = list(
        await session.scalars(
            select(FeedbackEntry)
            .where(
                FeedbackEntry.project_id == project.id,
                FeedbackEntry.received_on >= start,
                FeedbackEntry.received_on <= end,
            )
            .order_by(FeedbackEntry.received_on.desc())
        )
    )
    sensitive = [e for e in rows if e.sensitive]
    ordinary = [e for e in rows if not e.sensitive][:MAX_ENTRIES]
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    for e in sensitive:
        counts[e.received_on.strftime("%Y-%m")][e.category.value] += 1
    entries = [
        {
            "ref": e.reference,
            "mois": e.received_on.strftime("%Y-%m"),
            "categorie": e.category.value,
            "canal": e.channel.value,
            "lieu": e.location,
            "statut": e.status.value,
            "texte": _text(e),
        }
        for e in reversed(ordinary)
    ]
    base = {
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "analysed": len(ordinary),
        "sensitive": len(sensitive),
    }
    if not ordinary:
        # Rien à analyser : pas d'appel au modèle.
        return {**base, "overview": "", "themes": [], "lessons": []}
    result = await call_structured(
        session,
        organization_id=project.organization_id,
        project_id=project.id,
        purpose="feedback_trends",
        prompt_version=prompt.VERSION,
        model=get_settings().llm_model_light,
        system=prompt.SYSTEM,
        content=prompt.build_content(
            entries,
            {month: dict(c) for month, c in sorted(counts.items())},
            (start.isoformat(), end.isoformat()),
            job.params.get("language", project.language),
        ),
        output_type=FeedbackTrendsDraft,
        effort="low",
        max_tokens=8000,
    )
    return {**base, **checked(result.output, {e.reference: e.location for e in ordinary})}


def checked(draft: FeedbackTrendsDraft, known: dict[str, str]) -> dict[str, Any]:
    """Ne garde que les références réellement transmises ; les lieux viennent des retours."""
    themes = []
    for theme in draft.themes:
        refs = list(dict.fromkeys(r for r in theme.references if r in known))
        if not refs:
            continue
        places = list(dict.fromkeys(known[r].strip() for r in refs if known[r].strip()))
        themes.append(theme.model_copy(update={"references": refs, "locations": places}))
    themes.sort(key=lambda t: len(t.references), reverse=True)
    return {
        "overview": draft.overview,
        "themes": [t.model_dump() for t in themes],
        "lessons": [lesson.model_dump() for lesson in draft.lessons[:3]],
    }

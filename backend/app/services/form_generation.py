"""Générateur de formulaires : une demande en langage courant devient un formulaire à relire.

Envoyé au modèle : la demande, le titre du projet, ses indicateurs et, si une activité est
choisie, son intitulé et le texte de ses TdR. Rien n'est enregistré : la proposition s'ouvre
dans l'éditeur de formulaires.
"""

import re
import unicodedata
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.llm.prompts import form_generation as prompt
from app.models import Indicator, LogframeNode, Project, TermsOfReference
from app.schemas.form import FormDraft, FormField, FormIn
from app.services.ai import call_structured

MAX_FIELDS = 40
# Longueur du texte des TdR transmis.
MAX_TOR = 6000


def field_key(label: str, taken: set[str]) -> str:
    ascii_label = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "_", ascii_label).strip("_")[:34] or "question"
    key, n = base, 2
    while key in taken:
        key, n = f"{base}_{n}", n + 1
    taken.add(key)
    return key


def to_form(draft: FormDraft, activity_id: UUID | None) -> FormIn:
    """Contrôle la proposition : clés uniques, choix réparés, questions invalides écartées."""
    taken: set[str] = set()
    fields: list[FormField] = []
    for item in draft.fields[:MAX_FIELDS]:
        label = item.label.strip()[:300]
        if not label:
            continue
        options = list(dict.fromkeys(o.strip()[:200] for o in item.options if o.strip()))[:50]
        kind = item.type
        if kind in ("select", "multiselect") and len(options) < 2:
            kind = "text"
        try:
            fields.append(
                FormField(
                    key=field_key(label, taken),
                    label=label,
                    type=kind,
                    required=item.required,
                    options=options,
                    hint=item.hint.strip()[:300],
                    personal=item.personal,
                )
            )
        except ValidationError:
            continue
    title = draft.title.strip()[:300]
    return FormIn(
        title=title if len(title) >= 3 else "Formulaire",
        description=draft.description.strip()[:4000],
        activity_id=activity_id,
        fields=fields or [FormField(key="remarques", label="Remarques", type="text")],
    )


async def context(session: AsyncSession, project: Project, activity: LogframeNode | None) -> str:
    lines = [f"Projet : {project.title} ({project.code})"]
    indicators = await session.scalars(
        select(Indicator).where(Indicator.project_id == project.id).order_by(Indicator.code)
    )
    names = [f"- {i.code} {i.name}".strip() for i in indicators]
    if names:
        lines += ["Indicateurs du projet :", *names[:40]]
    if activity:
        lines.append(f"Activité : {activity.code} {activity.title}".strip())
        tor = await session.scalar(
            select(TermsOfReference)
            .where(TermsOfReference.activity_id == activity.id)
            .order_by(TermsOfReference.created_at.desc())
            .limit(1)
        )
        if tor:
            text = "\n\n".join(f"## {s['title']}\n{s['content']}" for s in tor.sections)
            lines += ["Termes de référence de l'activité :", text[:MAX_TOR]]
    return "\n".join(lines)


async def generate(
    session: AsyncSession,
    project: Project,
    request: str,
    activity: LogframeNode | None,
    language: str,
) -> FormIn:
    result = await call_structured(
        session,
        organization_id=project.organization_id,
        project_id=project.id,
        purpose="form_generation",
        prompt_version=prompt.VERSION,
        model=get_settings().llm_model_drafting,
        system=prompt.SYSTEM,
        content=prompt.build_content(request, await context(session, project, activity), language),
        output_type=FormDraft,
        effort="low",
        max_tokens=8000,
    )
    return to_form(result.output, activity.id if activity else None)

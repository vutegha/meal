"""Traduction FR ↔ EN d'un TdR, d'un rapport d'activité ou d'un rapport périodique.

Tâche longue (`document_translation`, 1 crédit). Seul le texte du document part vers le modèle,
jamais les photos. La traduction est gardée avec la tâche et s'exporte en Word ou en PDF avec la
mise en page du modèle d'origine ; le document lui-même n'est pas modifié.
"""

from dataclasses import asdict
from typing import Any, Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.documents.render import RenderedDocument, Section
from app.llm.client import LLMError
from app.llm.prompts import document_translation as prompt
from app.models import Job, Project
from app.schemas.ai import TranslatedDocument
from app.services import periodic as periodic_svc
from app.services import report as report_svc
from app.services import templates
from app.services import tor as tor_svc
from app.services.ai import call_structured

DocumentKind = Literal["tor", "report", "periodic"]


async def source(
    session: AsyncSession, project: Project, kind: str, document_id: UUID
) -> RenderedDocument:
    """Le document tel qu'il s'exporte aujourd'hui (mise en page du modèle comprise)."""
    if kind == "tor":
        tor = await tor_svc.get_tor(session, project, document_id)
        document = await tor_svc.render_document(session, project, tor)
        template_id = tor.template_id
    elif kind == "report":
        report = await report_svc.get_report(session, project, document_id)
        document = await report_svc.render_document(session, project, report)
        template_id = report.template_id
    else:
        periodic = await periodic_svc.get_periodic(session, project, document_id)
        document = periodic_svc.render_document(project, periodic)
        template_id = periodic.template_id
    layout = await templates.layout_for(session, project, kind, template_id)
    if layout:
        document.layout = layout
    return document


def as_text(document: RenderedDocument) -> dict[str, Any]:
    return {
        "title": document.title,
        "subtitle": document.subtitle,
        "meta": [{"label": label, "value": value} for label, value in document.meta],
        "sections": [asdict(section) for section in document.sections],
    }


async def run_translation(session: AsyncSession, job: Job) -> dict[str, Any]:
    project = await session.get_one(Project, job.project_id)
    kind, target = job.params["document"], job.params["target"]
    original = await source(session, project, kind, UUID(job.params["document_id"]))
    text = as_text(original)
    result = await call_structured(
        session,
        organization_id=project.organization_id,
        project_id=project.id,
        purpose="document_translation",
        prompt_version=prompt.VERSION,
        model=get_settings().llm_model_drafting,
        system=prompt.SYSTEM,
        content=prompt.build_content(text, target),
        output_type=TranslatedDocument,
        effort="low",
    )
    translated = result.output
    if len(translated.sections) != len(original.sections) or len(translated.meta) != len(
        original.meta
    ):
        raise LLMError("La traduction ne reprend pas toutes les sections : relancez-la.")
    return {**translated.model_dump(), "document": kind, "target": target}


async def render(session: AsyncSession, project: Project, job: Job) -> RenderedDocument:
    """Le document traduit, avec la mise en page et les photos actuelles de l'original."""
    original = await source(
        session, project, job.params["document"], UUID(job.params["document_id"])
    )
    done = TranslatedDocument.model_validate(job.result)
    return RenderedDocument(
        title=done.title,
        subtitle=done.subtitle,
        meta=[(m.label, m.value) for m in done.meta],
        sections=[Section(s.title, s.content) for s in done.sections],
        figures=original.figures,
        layout=original.layout,
    )

"""« Demander au projet » : questions en langage courant sur un projet, réponses chiffrées.

Pas d'outil ni de SQL écrit par le modèle : le serveur prépare des fiches calculées (celles des
rapports périodiques, sur toute la durée du projet), le décompte des retours (jamais leur texte
ni les contacts) et les pages de documents que la recherche trouve pour la question. Le modèle
répond en citant ces repères ; les repères inconnus sont signalés.
"""

import re
from collections import Counter
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.i18n import tr
from app.llm.prompts import project_question as prompt
from app.models import DocumentPage, FeedbackEntry, Project, SourceDocument
from app.schemas.question import AnswerDraft, AnswerSource, ProjectAnswer
from app.services import feedback as fb
from app.services import search
from app.services.ai import call_structured
from app.services.periodic import computed_sections

PAGES = 6
PAGE_TEXT = 2500
_REF = re.compile(r"\[([DS]\d+)\]")


def _project_sheet(project: Project, language: str) -> str:
    lines = [
        f"{tr('Projet', language)} : {project.title} ({project.code})",
        f"{tr('Bailleur', language)} : {project.donor or '–'}",
    ]
    if project.start_date or project.end_date:
        lines.append(f"Période : {project.start_date or '?'} → {project.end_date or '?'}")
    if project.zones:
        lines.append("Zones : " + ", ".join(project.zones))
    lines.append(f"Date du jour : {date.today().isoformat()}")
    return "\n".join(lines)


async def _feedback_sheet(session: AsyncSession, project: Project) -> str:
    rows = list(
        (
            await session.execute(
                select(
                    FeedbackEntry.status,
                    FeedbackEntry.category,
                    FeedbackEntry.channel,
                    FeedbackEntry.sensitive,
                    FeedbackEntry.received_on,
                    FeedbackEntry.responded_on,
                    FeedbackEntry.created_by,
                    FeedbackEntry.assigned_to,
                ).where(FeedbackEntry.project_id == project.id)
            )
        ).all()
    )
    if not rows:
        return "Aucun retour enregistré."
    stats = fb.stats(rows, hidden=0)  # type: ignore[arg-type]
    months = Counter(r.received_on.strftime("%Y-%m") for r in rows)
    return "\n".join(
        [
            f"Total : {stats.total} ; à traiter : {stats.open} ; hors délai : {stats.overdue}",
            f"Taux de réponse : {round((stats.response_rate or 0) * 100)} %",
            f"Délai moyen de réponse : {stats.average_response_days} jours",
            f"Par type : {stats.by_category}",
            f"Par statut : {stats.by_status}",
            f"Par mois de réception : {dict(sorted(months.items()))}",
            f"Dont sensibles : {sum(1 for r in rows if r.sensitive)}",
        ]
    )


async def answer(
    session: AsyncSession, project: Project, question: str, language: str
) -> ProjectAnswer:
    start = project.start_date or date(2000, 1, 1)
    end = max(date.today(), start)
    computed = await computed_sections(session, project, start, end)
    facts: list[tuple[str, str, str]] = [
        ("D1", "Projet", _project_sheet(project, language)),
        ("D2", "Activités et exécutions", computed["activites"]),
        ("D3", "Indicateurs", computed["indicateurs"]),
        ("D4", "Budget et dépenses", computed["budget"]),
        ("D5", "Plaintes et retours (nombres seulement)", await _feedback_sheet(session, project)),
    ]
    sources: dict[str, AnswerSource] = {
        ref: AnswerSource(ref=ref, kind="data", label=title) for ref, title, _ in facts
    }
    hits = await search.search_pages(session, project, question, limit=PAGES, any_term=True)
    if hits:
        pages = {
            page_id: (document_id, filename, number, text)
            for page_id, document_id, filename, number, text in await session.execute(
                select(
                    DocumentPage.id,
                    DocumentPage.document_id,
                    SourceDocument.filename,
                    DocumentPage.number,
                    DocumentPage.text,
                )
                .join(SourceDocument)
                .where(DocumentPage.id.in_([h.page_id for h in hits]))
            )
        }
        for index, hit in enumerate((h for h in hits if h.page_id in pages), start=1):
            document_id, filename, number, text = pages[hit.page_id]
            ref = f"S{index}"
            facts.append((ref, f"{filename}, page {number}", text[:PAGE_TEXT]))
            sources[ref] = AnswerSource(
                ref=ref,
                kind="document",
                label=f"{filename}, p. {number}",
                document_id=document_id,
                page=number,
            )
    result = await call_structured(
        session,
        organization_id=project.organization_id,
        project_id=project.id,
        purpose="project_question",
        prompt_version=prompt.VERSION,
        model=get_settings().llm_model_drafting,
        system=prompt.SYSTEM,
        content=prompt.build_content(question, facts, language),
        output_type=AnswerDraft,
        effort="low",
        max_tokens=4000,
    )
    draft = result.output
    unknown_marker = tr("[source introuvable]", language)
    text = _REF.sub(lambda m: m[0] if m[1] in sources else unknown_marker, draft.answer)
    cited = list(dict.fromkeys(m for m in _REF.findall(text) if m in sources))
    return ProjectAnswer(
        answer=text.strip(), unknown=draft.unknown, sources=[sources[ref] for ref in cited]
    )

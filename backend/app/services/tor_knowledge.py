"""Apprentissage des TdR : ce que Trasséo retient d'une organisation pour ses prochains TdR.

Quatre sources (voir `TorKnowledge`) :
- les sections que l'équipe améliore ou écrit elle-même (`edit`) ;
- les TdR approuvés (`approved`), exemples complets de ce que l'organisation valide ;
- les TdR existants téléversés (`reference`), comme modèle ou comme contexte ;
- les consignes écrites par l'équipe (`note`).

Tout reste dans l'organisation (RLS) : rien n'est partagé avec une autre organisation, ni
utilisé pour entraîner un modèle. À la génération, Trasséo choisit les éléments les plus proches
de l'activité et les joint au contexte, sous une limite de taille.
"""

import difflib
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from io import BytesIO
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.documents.extract import ExtractionError, extract_pages
from app.documents.filetypes import DOCX, sniff
from app.llm.privacy import pseudonymize
from app.models import (
    DocumentTemplate,
    LogframeNode,
    Organization,
    Project,
    TermsOfReference,
    TorKnowledge,
    TorVersion,
)

GENERATED_NOTE = "Rédigé par Trasséo"
BUDGET_KEY = "budget"

# Une section retenue doit dire quelque chose : en dessous, ce n'est qu'un repère.
MIN_SECTION_CHARS = 60
# Au-dessus de cette ressemblance, la section est restée celle proposée par Trasséo.
SAME_RATIO = 0.97
# Texte gardé d'un document téléversé (le fichier lui-même n'est pas conservé).
MAX_REFERENCE_CHARS = 60_000
MAX_APPROVED_CHARS = 20_000
MAX_NOTE_CHARS = 2_000

# Taille de ce qui est joint à une génération.
MAX_CONTEXT_CHARS = 24_000
MAX_EDITS_PER_SECTION = 2
MAX_EDITS = 12
MAX_EDIT_CHARS = 1_500
MAX_BEFORE_CHARS = 500
MAX_MODEL_CHARS = 15_000
MAX_EXAMPLE_CHARS = 5_000
MAX_NOTES = 15

UPLOAD_TYPES = {"application/pdf": "pdf", DOCX: "docx", "text/plain": "txt"}

WORD = re.compile(r"[a-z0-9]{4,}")
STOPWORDS = {
    "avec",
    "dans",
    "pour",
    "les",
    "des",
    "une",
    "sont",
    "cette",
    "leur",
    "leurs",
    "aux",
    "par",
    "plus",
    "that",
    "with",
    "from",
    "this",
    "will",
    "their",
}


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def words(text: str) -> set[str]:
    return {w for w in WORD.findall(_fold(text)) if w not in STOPWORDS}


def _clean(text: str) -> str:
    return text.replace("\r\n", "\n").strip()


def is_marker(text: str) -> bool:
    """Section vide ou réduite à un repère « [À compléter…] » / « [To be completed…] »."""
    stripped = text.strip()
    return not stripped or (
        stripped.startswith("[") and stripped.endswith("]") and len(stripped) < 300
    )


def is_placeholder(text: str) -> bool:
    """Trop court ou simple repère : rien à apprendre de cette section."""
    return len(text.strip()) < MIN_SECTION_CHARS or is_marker(text)


def similar(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a.strip(), b.strip(), autojunk=False).ratio()


async def learning_enabled(session: AsyncSession, organization_id: UUID) -> bool:
    return bool(
        await session.scalar(
            select(Organization.tor_learning).where(Organization.id == organization_id)
        )
    )


async def generated_sections(session: AsyncSession, tor: TermsOfReference) -> dict[str, str]:
    """Sections de la dernière proposition de Trasséo pour ces TdR (vide s'il n'y en a pas)."""
    version = await session.scalar(
        select(TorVersion)
        .where(TorVersion.tor_id == tor.id, TorVersion.note == GENERATED_NOTE)
        .order_by(TorVersion.version.desc())
        .limit(1)
    )
    if version is None:
        return {}
    return {s["key"]: str(s.get("content", "")) for s in version.sections}


async def capture_edits(
    session: AsyncSession,
    project: Project,
    tor: TermsOfReference,
    previous: list[dict[str, Any]],
    user_id: UUID | None,
    from_traceo: set[str] | None = None,
) -> int:
    """Retient les sections que l'équipe vient d'améliorer ou d'écrire. Renvoie leur nombre.

    Une seule ligne par section et par TdR : la dernière version retenue par l'équipe, avec la
    proposition initiale de Trasséo quand il y en a une.
    """
    if not await learning_enabled(session, tor.organization_id):
        return 0
    before_save = {s["key"]: str(s.get("content", "")) for s in previous}
    proposed = await generated_sections(session, tor)
    existing = {
        row.section_key: row
        for row in await session.scalars(
            select(TorKnowledge).where(
                TorKnowledge.kind == "edit", TorKnowledge.source_tor_id == tor.id
            )
        )
    }
    learned = 0
    for section in tor.sections:
        key, content = section["key"], _clean(str(section.get("content", "")))
        if key == BUDGET_KEY or content == _clean(before_save.get(key, "")):
            continue  # section calculée, ou inchangée par cet enregistrement
        if from_traceo and key in from_traceo:
            continue  # texte approfondi par Trasséo, pas une amélioration de l'équipe
        row = existing.get(key)
        initial = _clean(proposed.get(key, ""))
        if is_placeholder(content) or (initial and similar(initial, content) >= SAME_RATIO):
            # Revenue à la proposition, ou vidée : ce n'est plus une amélioration.
            if row is not None:
                await session.delete(row)
            continue
        if row is None:
            row = TorKnowledge(
                organization_id=tor.organization_id,
                kind="edit",
                section_key=key,
                source_tor_id=tor.id,
                source_project_id=project.id,
                donor=project.donor.strip(),
                before="" if is_marker(initial) else initial,
                created_by=user_id,
            )
            session.add(row)
        row.title = str(section.get("title", key))[:300]
        row.content = content
        learned += 1
    return learned


def tor_markdown(tor: TermsOfReference) -> str:
    parts = [f"# {tor.title}"]
    for section in tor.sections:
        content = str(section.get("content", "")).strip()
        if section["key"] == BUDGET_KEY or not content:
            continue
        parts.append(f"## {section.get('title', section['key'])}\n{content}")
    return "\n\n".join(parts)[:MAX_APPROVED_CHARS]


async def record_approved(
    session: AsyncSession, project: Project, tor: TermsOfReference, user_id: UUID | None
) -> None:
    """Garde des TdR approuvés comme exemple, et marque leurs améliorations comme validées."""
    if not await learning_enabled(session, tor.organization_id):
        return
    rows = list(
        await session.scalars(select(TorKnowledge).where(TorKnowledge.source_tor_id == tor.id))
    )
    for row in rows:
        if row.kind == "edit":
            row.validated = True
    approved = next((r for r in rows if r.kind == "approved"), None)
    if approved is None:
        approved = TorKnowledge(
            organization_id=tor.organization_id,
            kind="approved",
            source_tor_id=tor.id,
            source_project_id=project.id,
            donor=project.donor.strip(),
            created_by=user_id,
        )
        session.add(approved)
    approved.title = tor.title[:300]
    approved.content = tor_markdown(tor)
    approved.validated = True


# --- Documents téléversés ----------------------------------------------------------


def read_upload(data: bytes, filename: str, content_type: str | None) -> tuple[str, str]:
    """Texte d'un TdR téléversé (Word, PDF, texte) et son format ; le fichier n'est pas gardé."""
    limit = get_settings().max_upload_mb
    if len(data) > limit * 1024 * 1024:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            f"Fichier trop volumineux (maximum {limit} Mo)",
        )
    kind = UPLOAD_TYPES.get(sniff(data, filename, content_type) or "")
    if kind is None:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "Format non pris en charge : Word (.docx), PDF ou texte (.txt)",
        )
    try:
        pages = extract_pages(data, kind)
    except ExtractionError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    text = "\n\n".join(p.text.strip() for p in pages if p.text.strip())
    if len(text) < MIN_SECTION_CHARS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Aucun texte lisible : document scanné ? Importez une version Word, PDF texte ou .txt",
        )
    return text[:MAX_REFERENCE_CHARS], kind


HEADING_STYLES = ("heading 1", "heading 2", "titre 1", "titre 2", "title")
NUMBERED = re.compile(r"^\s*(?:\d{1,2}|[IVX]{1,4}|[A-H])\s*[.)–-]\s+(\S.{2,90})$")


def _is_caps_heading(line: str) -> bool:
    letters = [c for c in line if c.isalpha()]
    return (
        4 <= len(line.strip()) <= 90
        and len(letters) >= 4
        and all(c.isupper() for c in letters)
        and not line.strip().endswith((".", ";", ","))
    )


def outline(data: bytes, kind: str, text: str) -> list[tuple[str, str]]:
    """Sections (titre, contenu) repérées dans un TdR : titres Word, puis titres numérotés ou en
    capitales. Liste vide quand le document n'a pas de structure reconnaissable."""
    sections: list[tuple[str, list[str]]] = []
    if kind == "docx":
        import docx

        document = docx.Document(BytesIO(data))
        for paragraph in document.paragraphs:
            style = (paragraph.style.name if paragraph.style is not None else "").lower()
            line = paragraph.text.strip()
            if not line:
                continue
            if style.startswith(HEADING_STYLES) and len(line) <= 120:
                sections.append((line, []))
            elif sections:
                sections[-1][1].append(line)
    if len(sections) < 3:
        sections = []
        for raw in text.splitlines():
            line = raw.strip()
            if not line:
                continue
            match = NUMBERED.match(line)
            if match and not line.endswith((".", ";", ",", ":")):
                sections.append((match.group(1).strip(), []))
            elif _is_caps_heading(line):
                sections.append((line.strip().capitalize(), []))
            elif sections:
                sections[-1][1].append(line)
    if len(sections) < 3:
        return []
    return [(title[:200], "\n".join(body)) for title, body in sections[:30]]


def section_key(title: str, taken: set[str]) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", _fold(title)).strip("_")[:36] or "section"
    if "budget" in slug.split("_"):
        slug = BUDGET_KEY
    key, n = slug, 2
    while key in taken:
        key = f"{slug[:36]}_{n}"
        n += 1
    taken.add(key)
    return key


def builtin_match(title: str, builtin: list[tuple[str, str]], taken: set[str]) -> str | None:
    """Clé de la section intégrée dont l'intitulé ressemble le plus à ce titre (au moins la
    moitié de ses mots), pour garder les sections calculées (budget, participants…)."""
    found = words(title) | {w[:-1] for w in words(title) if w.endswith("s")}
    best, score = None, 0.5
    for key, label in builtin:
        if key in taken:
            continue
        wanted = words(label) or {key}
        overlap = len(wanted & (found | {w + "s" for w in found})) / len(wanted)
        if key in found:
            overlap = max(overlap, 1.0)
        if overlap >= score and (best is None or overlap > score):
            best, score = key, overlap
    return best


def template_sections(
    parts: list[tuple[str, str]],
    builtin: list[tuple[str, str]] | None = None,
    computed: set[str] | None = None,
) -> list[dict[str, str]]:
    """Sections d'un modèle tirées des titres d'un document : clés des sections intégrées quand
    les titres y correspondent, consigne illustrée par le contenu type du document."""
    computed = {BUDGET_KEY} if computed is None else computed
    taken: set[str] = set()
    sections = []
    for title, body in parts:
        key = builtin_match(title, builtin or [], taken)
        if key:
            taken.add(key)
        else:
            key = section_key(title, taken)
        sample = " ".join(body.split())[:600]
        guidance = (
            ""
            if key in computed or not sample
            else f"Suivre le contenu type du document importé, par exemple : {sample}"
        )
        sections.append({"key": key, "title": title, "guidance": guidance[:1000]})
    return sections


async def create_template(
    session: AsyncSession,
    organization_id: UUID,
    name: str,
    donor: str,
    parts: list[tuple[str, str]],
    user_id: UUID,
    builtin: list[tuple[str, str]] | None = None,
    source_name: str = "",
    source_text: str = "",
) -> DocumentTemplate:
    """Modèle de TdR tiré d'un document importé ; par défaut si l'organisation n'en a pas."""
    has_default = await session.scalar(
        select(DocumentTemplate.id).where(
            DocumentTemplate.organization_id == organization_id,
            DocumentTemplate.kind == "tor",
            DocumentTemplate.is_default.is_(True),
            DocumentTemplate.donor == donor,
        )
    )
    template = DocumentTemplate(
        organization_id=organization_id,
        kind="tor",
        name=name[:200],
        donor=donor,
        is_default=has_default is None,
        sections=template_sections(parts, builtin),
        source_name=source_name[:300],
        source_text=source_text,
        layout={},
        created_by=user_id,
    )
    session.add(template)
    await session.flush()
    return template


# --- Contexte joint à une génération --------------------------------------------------


@dataclass
class Knowledge:
    text: str
    used: list[UUID]


def _safe(text: str, limit: int) -> str:
    """Texte de l'organisation, sans balises qui imiteraient celles du contexte."""
    return pseudonymize(text.strip()[:limit]).replace("<", "‹").replace(">", "›")


def _score(row: TorKnowledge, query: set[str], donor: str) -> float:
    found = words(f"{row.title} {row.content}")
    score = len(query & found) / (len(query) or 1)
    if row.validated:
        score += 0.3
    if donor and row.donor.casefold() == donor:
        score += 0.3
    return score


async def for_generation(
    session: AsyncSession,
    project: Project,
    activity: LogframeNode,
    section_keys: list[str],
    template_with_text: UUID | None = None,
) -> Knowledge:
    """Éléments appris les plus utiles pour cette activité, mis en forme pour le modèle."""
    donor = project.donor.strip().casefold()
    learning = await learning_enabled(session, project.organization_id)
    kinds = ["reference", "note"] + (["edit", "approved"] if learning else [])
    rows = list(
        await session.scalars(
            select(TorKnowledge)
            .where(
                TorKnowledge.organization_id == project.organization_id,
                TorKnowledge.active.is_(True),
                TorKnowledge.kind.in_(kinds),
                or_(
                    TorKnowledge.kind.in_(["edit", "approved"]),
                    TorKnowledge.donor == "",
                    func.lower(TorKnowledge.donor) == project.donor.strip().lower(),
                ),
            )
            .order_by(TorKnowledge.updated_at.desc())
        )
    )
    if not rows:
        return Knowledge("", [])
    query = words(f"{activity.title} {project.title} {' '.join(project.target_groups)}")
    ranked = sorted(rows, key=lambda r: _score(r, query, donor), reverse=True)

    parts: list[str] = []
    used: list[UUID] = []
    budget = MAX_CONTEXT_CHARS

    def add(row: TorKnowledge, block: str) -> None:
        nonlocal budget
        if len(block) > budget:
            return
        parts.append(block)
        used.append(row.id)
        budget -= len(block)

    for row in [r for r in rows if r.kind == "note"][:MAX_NOTES]:
        add(row, f"<consigne>{_safe(row.content, MAX_NOTE_CHARS)}</consigne>")
    # Le modèle de sections choisi joint déjà son document : pas de second exemplaire.
    model = next(
        (
            r
            for r in ranked
            if r.kind == "reference"
            and r.use_as == "model"
            and (template_with_text is None or r.template_id != template_with_text)
        ),
        None,
    )
    if model is not None:
        add(
            model,
            f'<modele fichier="{_safe(model.title, 200)}">\n'
            f"{_safe(model.content, MAX_MODEL_CHARS)}\n</modele>",
        )
    wanted = set(section_keys)
    per_section: dict[str, int] = {}
    for row in [r for r in ranked if r.kind == "edit" and r.section_key in wanted]:
        if per_section.get(row.section_key, 0) >= MAX_EDITS_PER_SECTION:
            continue
        if sum(per_section.values()) >= MAX_EDITS:
            break
        before = (
            f"<proposition_initiale>{_safe(row.before, MAX_BEFORE_CHARS)}</proposition_initiale>\n"
            if row.before
            else ""
        )
        add(
            row,
            f'<amelioration section="{row.section_key}" titre="{_safe(row.title, 200)}"'
            f"{' validee' if row.validated else ''}>\n{before}"
            f"<version_retenue>{_safe(row.content, MAX_EDIT_CHARS)}</version_retenue>\n"
            "</amelioration>",
        )
        per_section[row.section_key] = per_section.get(row.section_key, 0) + 1
    examples = [r for r in ranked if r.kind == "approved" or r.kind == "reference"]
    skipped = [r for r in examples if r.template_id and r.template_id == template_with_text]
    for row in [r for r in examples if r is not model and r not in skipped][:2]:
        tag = "tdr_approuve" if row.kind == "approved" else "reference"
        add(
            row,
            f'<{tag} titre="{_safe(row.title, 200)}">\n'
            f"{_safe(row.content, MAX_EXAMPLE_CHARS)}\n</{tag}>",
        )
    if not parts:
        return Knowledge("", [])
    now = datetime.now(UTC)
    for row in rows:
        if row.id in used:
            row.used_count += 1
            row.last_used_at = now
    text = "<savoir_faire_organisation>\n" + "\n".join(parts) + "\n</savoir_faire_organisation>"
    return Knowledge(text, used)

"""Saisie d'une exécution proposée par Trasséo à partir de ses documents de preuve.

Les fichiers envoyés à l'analyse sont gardés le temps de la tâche seulement : une fois la saisie
validée, le formulaire les dépose comme preuves de l'exécution. Rien n'est enregistré dans le
projet par cette tâche ; son résultat est une proposition.
"""

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.documents.extract import SUPPORTED_TYPES, ExtractionError, Page, extract_pages, page_image
from app.documents.filetypes import EXTENSIONS
from app.documents.storage import get_storage
from app.i18n import tr
from app.llm.client import LLMError
from app.llm.privacy import pseudonymize
from app.llm.prompts import evidence_analysis as prompt
from app.models import Aggregation, Indicator, IndicatorValue, Job, LogframeNode, Project
from app.schemas.evidence_analysis import (
    Checked,
    EvidenceProposal,
    EvidenceReading,
    ProposedDocument,
    ProposedField,
    ProposedValue,
    ReadIndicator,
    RecordedValue,
    Sourced,
)
from app.services.ai import call_structured
from app.services.extraction import normalize
from app.services.recordings import indicators_of

PURPOSE = "evidence_analysis"
MAX_FILES = 5
# Pages lues en image (scans, photos), tous documents confondus.
MAX_SCANNED_PAGES = 10
MAX_TEXT_CHARS = 200_000
READABLE = {**SUPPORTED_TYPES, "image/webp": "image"}
PEOPLE = ("women", "men", "girls", "boys")


@dataclass
class Reading:
    """Documents préparés pour le modèle, et ce qu'il faut pour contrôler ses citations."""

    blocks: list[dict[str, Any]] = field(default_factory=list)
    texts: dict[tuple[int, int], str] = field(default_factory=dict)
    scanned: set[tuple[int, int]] = field(default_factory=set)
    warnings: list[str] = field(default_factory=list)


async def store(project: Project, files: list[tuple[str, str, bytes]]) -> list[dict[str, str]]:
    """Garde les fichiers (nom, type, contenu) jusqu'à la fin de l'analyse."""
    stored = []
    for filename, mime, data in files:
        key = f"{project.organization_id}/{project.id}/analyses/{uuid4()}.{EXTENSIONS[mime]}"
        await get_storage().put(key, data, mime)
        stored.append({"filename": filename[:300], "type": mime, "key": key})
    return stored


async def discard(job: Job) -> None:
    for item in job.params.get("files", []):
        await get_storage().delete(item["key"])


async def abandon(session: AsyncSession, job: Job, message: str) -> None:
    await discard(job)


async def read_documents(files: list[dict[str, str]], language: str) -> Reading:
    reading = Reading()
    left = MAX_TEXT_CHARS
    for number, item in enumerate(files, start=1):
        name = item["filename"]
        kind = READABLE[item["type"]]
        data = await get_storage().get(item["key"])
        try:
            pages: list[Page] = await asyncio.to_thread(extract_pages, data, kind)
        except ExtractionError:
            reading.warnings.append(tr("« {name} » n'a pas pu être lu.", language, name=name))
            continue
        cut = False
        reading.blocks.append(
            {"type": "text", "text": f"Document {number} : « {pseudonymize(name)} »"}
        )
        for page in pages:
            label = f"Document {number}, page {page.number}"
            if page.needs_ocr:
                if len(reading.scanned) >= MAX_SCANNED_PAGES:
                    cut = True
                    continue
                try:
                    png = await asyncio.to_thread(page_image, data, kind, page.number)
                except ExtractionError:
                    cut = True
                    continue
                reading.scanned.add((number, page.number))
                reading.blocks += [
                    {"type": "text", "text": f"{label} (image) :"},
                    prompt.image_block(png),
                ]
                continue
            text = pseudonymize(page.text.replace("\x00", "")).strip()
            if not text:
                continue
            if len(text) > left:
                cut = True
                text = text[:left]
            left -= len(text)
            if text:
                reading.texts[(number, page.number)] = normalize(text)
                reading.blocks.append({"type": "text", "text": f"{label} :\n{text}"})
        if cut:
            reading.warnings.append(
                tr("« {name} » est trop long : une partie n'a pas été lue.", language, name=name)
            )
    if not reading.texts and not reading.scanned:
        raise LLMError(tr("Aucun de ces documents n'a pu être lu.", language))
    return reading


def _source(item: Sourced, reading: Reading) -> dict[str, Any]:
    """Contrôle la citation : retrouvée dans le texte (page corrigée au besoin), ou page lue en
    image, que seule la personne peut vérifier."""
    checked = Checked.model_validate(item.model_dump(include=set(Sourced.model_fields)))
    quote = normalize(checked.source_quote)
    place = (checked.source_document or 0, checked.source_page or 0)
    if len(quote) >= 8:
        pages = sorted(reading.texts, key=lambda key: key != place)
        found = next((key for key in pages if quote in reading.texts[key]), None)
        if found:
            checked.source_document, checked.source_page = found
            checked.verified = True
            return checked.model_dump()
    checked.scanned = place in reading.scanned
    if place not in reading.texts and not checked.scanned:
        checked.source_document = checked.source_page = None
    return checked.model_dump()


def _day(value: str) -> date | None:
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def _count(value: str) -> int | None:
    digits = "".join(value.split())
    return int(digits) if digits.isdecimal() and len(digits) <= 7 else None


def _number(value: float) -> str:
    return format(Decimal(str(round(value, 4))).normalize(), "f")


def check_fields(output: EvidenceReading, reading: Reading, language: str) -> list[ProposedField]:
    """Écarte les valeurs que le formulaire refuserait."""
    fields: dict[str, ProposedField] = {}
    for item in output.fields:
        value = item.value.strip()
        if item.field in ("start_date", "end_date"):
            day = _day(value)
            value = day.isoformat() if day else ""
        elif item.field in (*PEOPLE, "with_disability"):
            count = _count(value)
            value = "" if count is None else str(count)
        elif item.field in ("title", "location"):
            value = value[:300]
        else:
            value = value[:20_000]
        if value and item.field not in fields:
            fields[item.field] = ProposedField(
                field=item.field, value=value, **_source(item, reading)
            )
    start, end = fields.get("start_date"), fields.get("end_date")
    if start and end and end.value < start.value:
        del fields["end_date"]
        reading.warnings.append(
            tr("La date de fin lue précède la date de début : elle est écartée.", language)
        )
    disabled = fields.get("with_disability")
    people = sum(int(fields[key].value) for key in PEOPLE if key in fields)
    if disabled and int(disabled.value) > people:
        del fields["with_disability"]
        reading.warnings.append(
            tr(
                "Le nombre de personnes handicapées lu dépasse celui des participants : il est "
                "écarté.",
                language,
            )
        )
    return list(fields.values())


def _breakdown(
    item: ReadIndicator, indicator: Indicator, value: Decimal
) -> tuple[dict[str, dict[str, str]], list[str]]:
    """Ventilations prévues pour l'indicateur ; celles qui ne totalisent pas la valeur d'un
    indicateur cumulé sont écartées et signalées."""
    sums: dict[str, dict[str, Decimal]] = {}
    for part in item.breakdown:
        category = part.category.strip()[:60]
        if part.dimension in indicator.disaggregations and category and part.value >= 0:
            sums.setdefault(part.dimension, {})[category] = Decimal(_number(part.value))
    wrong = [
        dimension
        for dimension, parts in sums.items()
        if indicator.aggregation == Aggregation.SUM and sum(parts.values(), Decimal(0)) != value
    ]
    return (
        {d: {c: str(v) for c, v in p.items()} for d, p in sums.items() if d not in wrong},
        wrong,
    )


async def check_indicators(
    session: AsyncSession,
    output: EvidenceReading,
    indicators: list[Indicator],
    reading: Reading,
    language: str,
    default_period: tuple[str, str],
) -> list[ProposedValue]:
    refs = {f"I{index}": indicator for index, indicator in enumerate(indicators, start=1)}
    proposed: list[ProposedValue] = []
    for item in output.indicators:
        indicator = refs.pop(item.indicator_ref.strip(), None)
        if indicator is None:
            continue  # référence inconnue, ou seconde valeur pour le même indicateur
        ratio: tuple[float, float] | None = None
        if (
            indicator.aggregation == Aggregation.PERCENT
            and item.numerator is not None
            and item.denominator is not None
            and item.numerator >= 0
            and item.denominator > 0
        ):
            ratio = (item.numerator, item.denominator)
        amount = round(ratio[0] * 100 / ratio[1], 2) if ratio else item.value
        if amount is None:
            continue
        value = _number(amount)
        breakdown, wrong = _breakdown(item, indicator, Decimal(value))
        if wrong:
            reading.warnings.append(
                tr(
                    "{indicator} : la ventilation lue ({dimensions}) ne correspond pas au total, "
                    "elle est écartée.",
                    language,
                    indicator=f"{indicator.code} {indicator.name}".strip(),
                    dimensions=", ".join(wrong),
                )
            )
        start, end = _day(item.period_start), _day(item.period_end)
        if start is None or end is None or end < start:
            start, end = _day(default_period[0]), _day(default_period[1])
        recorded: list[IndicatorValue] = []
        if start and end:
            recorded = list(
                await session.scalars(
                    select(IndicatorValue)
                    .where(
                        IndicatorValue.indicator_id == indicator.id,
                        IndicatorValue.disaggregation == {},
                        IndicatorValue.period_start <= end,
                        IndicatorValue.period_end >= start,
                    )
                    .order_by(IndicatorValue.period_end)
                    .limit(5)
                )
            )
        proposed.append(
            ProposedValue(
                indicator_id=indicator.id,
                code=indicator.code,
                name=indicator.name,
                unit=indicator.unit,
                aggregation=indicator.aggregation.value,
                value=value,
                numerator=_number(ratio[0]) if ratio else None,
                denominator=_number(ratio[1]) if ratio else None,
                breakdown=breakdown,
                period_start=start.isoformat() if start else "",
                period_end=end.isoformat() if end else "",
                comment=item.comment.strip()[:1000],
                recorded=[
                    RecordedValue(
                        period_start=row.period_start.isoformat(),
                        period_end=row.period_end.isoformat(),
                        value=format(row.value.normalize(), "f"),
                    )
                    for row in recorded
                ],
                **_source(item, reading),
            )
        )
    return proposed


async def context(
    session: AsyncSession, project: Project, activity: LogframeNode, indicators: list[Indicator]
) -> str:
    parent = await session.get(LogframeNode, activity.parent_id) if activity.parent_id else None
    lines = [
        f"Langue du projet : {project.language}",
        f"Date du jour : {datetime.now(UTC).date().isoformat()}",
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
    modes = {
        Aggregation.SUM: "cumulé",
        Aggregation.LATEST: "dernière mesure",
        Aggregation.MEAN: "moyenne",
        Aggregation.PERCENT: "pourcentage",
    }
    lines.append("Indicateurs liés :" if indicators else "Aucun indicateur lié.")
    for index, indicator in enumerate(indicators, start=1):
        details = [modes[indicator.aggregation]]
        if indicator.unit:
            details.insert(0, f"unité : {indicator.unit}")
        if indicator.disaggregations:
            details.append(f"ventilations : {', '.join(indicator.disaggregations)}")
        if indicator.definition:
            details.append(f"définition : {indicator.definition}")
        lines.append(
            f"- I{index} : {indicator.code} {indicator.name}".rstrip() + f" ({' ; '.join(details)})"
        )
    return "\n".join(lines)


async def run(session: AsyncSession, job: Job) -> dict[str, Any]:
    try:
        return await _analyze(session, job)
    finally:
        await discard(job)


async def _analyze(session: AsyncSession, job: Job) -> dict[str, Any]:
    files: list[dict[str, str]] = job.params["files"]
    activity = await session.get_one(LogframeNode, UUID(job.params["activity_id"]))
    project = await session.get_one(Project, activity.project_id)
    language = job.params.get("language", "fr")
    indicators = await indicators_of(session, activity)
    reading = await read_documents(files, language)
    result = await call_structured(
        session,
        organization_id=project.organization_id,
        project_id=project.id,
        purpose=PURPOSE,
        prompt_version=prompt.VERSION,
        model=get_settings().llm_model_drafting,
        system=prompt.SYSTEM,
        content=prompt.build_content(
            await context(session, project, activity, indicators), reading.blocks
        ),
        output_type=EvidenceReading,
        effort="medium",
        max_tokens=16000,
    )
    output = result.output
    fields = check_fields(output, reading, language)
    dates = {item.field: item.value for item in fields}
    start = dates.get("start_date", "")
    values = await check_indicators(
        session, output, indicators, reading, language, (start, dates.get("end_date", start))
    )
    described = {item.document: item for item in output.documents}
    documents = [
        ProposedDocument(
            filename=item["filename"],
            kind=described[number].kind if number in described else "other",
            caption=described[number].caption.strip()[:300] if number in described else "",
        )
        for number, item in enumerate(files, start=1)
    ]
    return EvidenceProposal(
        summary=output.summary,
        documents=documents,
        fields=fields,
        indicators=values,
        warnings=[*reading.warnings, *output.warnings],
    ).model_dump(mode="json")

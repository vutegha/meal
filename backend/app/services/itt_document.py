"""Tableau de suivi des indicateurs (ITT) en Word et en PDF, pour le lire ou l'imprimer.

Une page A4 ne peut pas porter toutes les périodes côte à côte : le document commence par une vue
d'ensemble (une ligne par indicateur), puis donne le détail par groupes de quelques périodes.
Une période sans cible ni valeur n'est pas affichée ; le document le dit.
"""

import re
import unicodedata
from datetime import date
from decimal import Decimal
from typing import Literal

from app.documents.render import Layout, RenderedDocument, Section, to_docx, to_pdf
from app.i18n import tr
from app.models import Project
from app.schemas.project import IttCell, IttOut, IttStep
from app.services import itt as table
from app.services.tor import fmt

IttFormat = Literal["xlsx", "docx", "pdf"]
MEDIA_TYPES: dict[IttFormat, str] = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}
# Périodes côte à côte dans un tableau de détail.
PER_TABLE = 6
# Lignes sous un même en-tête : au-delà, l'en-tête est répété.
MAX_ROWS = 16
NONE = "–"


def _text(value: str) -> str:
    """Texte placé dans un tableau Markdown : ni barre verticale, ni gras, ni retour à la ligne."""
    return " ".join(value.replace("|", "/").replace("**", "").split()) or NONE


def _num(value: Decimal | None, language: str) -> str:
    return NONE if value is None else fmt(value, language=language)


def _pct(value: float | None, language: str) -> str:
    if value is None:
        return NONE
    return f"{value * 100:.0f}" + ("\u00a0%" if language == "fr" else "%")


def _cell(cell: IttCell, language: str) -> str:
    if cell.actual is None and cell.target is None:
        return NONE
    text = f"**{_num(cell.actual, language)}**"
    if cell.target is None:
        return text
    text += f" / {_num(cell.target, language)}"
    return text if cell.rate is None else f"{text} ({_pct(cell.rate, language)})"


def _table(head: list[str], rows: list[list[str]]) -> str:
    lines = [head, ["---"] * len(head), *rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def filename(project: Project, step: IttStep, kind: IttFormat) -> str:
    code = unicodedata.normalize("NFKD", project.code).encode("ascii", "ignore").decode()
    code = re.sub(r"[^A-Za-z0-9]+", "-", code).strip("-")[:40] or "projet"
    return f"itt-{code}-{step}.{kind}"


def to_document(project: Project, itt: IttOut, organization: str, today: date) -> RenderedDocument:
    lang = project.language

    def say(text: str, **values: object) -> str:
        return tr(text, lang, **values)

    status = table.status_labels(lang)
    names = {
        row.indicator_id: " ".join(
            part for part in (_text(row.code) if row.code else "", _text(row.name)) if part
        )
        + (f" ({_text(row.unit)})" if row.unit else "")
        for row in itt.rows
    }
    overview = [
        [
            names[row.indicator_id],
            _num(row.baseline, lang),
            _num(row.target, lang),
            f"**{_num(row.cumulative, lang)}**",
            _pct(row.rate, lang),
            _num(row.expected_to_date, lang),
            status[row.status],
        ]
        for row in itt.rows
    ]
    sections = [
        Section(
            title=say("Vue d'ensemble"),
            content=_table(
                [
                    say("Indicateur"),
                    say("Référence"),
                    say("Cible finale"),
                    say("Cumul"),
                    say("Taux"),
                    say("Attendu à date"),
                    say("État"),
                ],
                overview,
            )
            if overview
            else say("Aucun indicateur."),
        )
    ]

    filled = [
        index
        for index in range(len(itt.periods))
        if any(
            row.cells[index].target is not None
            or row.cells[index].actual is not None
            or any(part.cells[index] is not None for part in row.breakdown)
            for row in itt.rows
        )
    ]
    if filled:
        content = [
            say(
                "Chaque case donne le réalisé et, si elle est fixée, la cible de la période avec "
                "le taux."
            ),
            "",
        ]
        if len(filled) < len(itt.periods):
            content += [say("Les périodes sans cible ni valeur ne sont pas affichées."), ""]
        if itt.truncated:
            content += [say("Seules les 60 dernières périodes sont affichées."), ""]
        for start in range(0, len(filled), PER_TABLE):
            columns = filled[start : start + PER_TABLE]
            labels = [itt.periods[index].label for index in columns]
            span = labels[0] if len(labels) == 1 else f"{labels[0]} – {labels[-1]}"
            head = [say("Indicateur"), *labels]
            rows: list[list[str]] = []
            title = span
            for row in itt.rows:
                # Un indicateur et sa ventilation restent ensemble.
                group = [
                    [names[row.indicator_id], *(_cell(row.cells[index], lang) for index in columns)]
                ]
                group += [
                    [
                        f"— {_text(part.dimension)} : {_text(part.category)}",
                        *(_num(part.cells[index], lang) for index in columns),
                    ]
                    for part in row.breakdown
                ]
                if rows and len(rows) + len(group) > MAX_ROWS:
                    content += [f"### {title}", "", _table(head, rows), ""]
                    title = say("{period} (suite)", period=span)
                    rows = []
                rows += group
            content += [f"### {title}", "", _table(head, rows), ""]
        sections.append(
            Section(title=say("Détail par période"), content="\n".join(content), new_page=True)
        )

    missing = [
        f"- {names[row.indicator_id]} : {_text(', '.join(row.missing_breakdown))}"
        for row in itt.rows
        if row.missing_breakdown
    ]
    if missing:
        sections.append(Section(title=say("Ventilations non saisies"), content="\n".join(missing)))

    return RenderedDocument(
        title=say("Tableau de suivi des indicateurs (ITT)"),
        subtitle=f"{project.code} · {project.title}",
        meta=[
            (say("Organisation"), organization),
            (say("Date d'édition"), today.strftime("%d/%m/%Y")),
        ],
        sections=sections,
        layout=Layout(header=organization, footer=f"Trasséo · {project.code}"),
        landscape=True,
    )


def export(project: Project, itt: IttOut, organization: str, kind: IttFormat) -> bytes:
    if kind == "xlsx":
        return table.workbook(project, itt)
    document = to_document(project, itt, organization, date.today())
    return to_docx(document) if kind == "docx" else to_pdf(document)

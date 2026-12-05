"""Export Excel, PDF et Word du cadre logique, du budget et des indicateurs."""

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.documents.render import RenderedDocument, Section
from app.documents.spreadsheet import save_as_text
from app.i18n import tr
from app.models import BudgetLine, Project
from app.schemas.project import NodeTree
from app.services import projects as svc
from app.services.periodic import day
from app.services.tor import fmt

LEVEL_LABELS = {
    "goal": "Objectif général",
    "outcome": "Objectif spécifique / effet",
    "output": "Résultat / extrant",
    "activity": "Activité",
    "sub_activity": "Sous-activité",
}


def _translator(language: str) -> Callable[..., str]:
    """`say("Texte")` : texte du catalogue dans la langue du projet."""
    return lambda text, **values: tr(text, language, **values)


HEADER_FILL = PatternFill("solid", fgColor="0F5F58")
HEADER_FONT = Font(bold=True, color="FFFFFF")


def _sheet(ws: Worksheet, headers: list[str], widths: list[int]) -> None:
    ws.append(headers)
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for index, width in enumerate(widths):
        ws.column_dimensions[chr(ord("A") + index)].width = width
    ws.freeze_panes = "A2"


def _wrap(ws: Worksheet) -> None:
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)


async def _budget_sheet(
    session: AsyncSession, project: Project, budget: Any, codes: dict[Any, str], say: Any
) -> None:
    _sheet(
        budget,
        [
            say("Code bailleur"),
            say("Activité"),
            say("Libellé"),
            say("Catégorie"),
            say("Quantité"),
            say("Unité"),
            say("Coût unitaire"),
            say("Fréquence"),
            say("Prévu ({c})", c=project.currency),
            say("Dépensé ({c})", c=project.currency),
            say("Estimation"),
        ],
        [14, 40, 40, 18, 10, 10, 14, 10, 16, 16, 11],
    )
    spent = await svc.spent_by_line(session, project.id)
    lines = await session.scalars(
        select(BudgetLine)
        .where(BudgetLine.project_id == project.id)
        .order_by(BudgetLine.donor_line_code, BudgetLine.created_at)
    )
    for line in lines:
        budget.append(
            [
                line.donor_line_code,
                codes[line.activity_id] if line.activity_id else say("Coûts de support"),
                line.label,
                line.category,
                float(line.quantity),
                line.unit,
                float(line.unit_cost),
                float(line.frequency),
                float(line.planned),
                float(spent.get(line.id, 0)),
                say("oui") if line.is_estimate else "",
            ]
        )
    _wrap(budget)


async def logframe_workbook(
    session: AsyncSession, project: Project, *, include_budget: bool = True
) -> bytes:
    """Classeur du projet ; `include_budget` faux : sans l'onglet Budget (rôles qui ne voient
    pas le budget)."""
    say = _translator(project.language)
    nodes = await svc.list_nodes(session, project.id)
    indicators = await svc.list_indicators(session, project.id)
    by_node: dict[object, list[str]] = {}
    sources: dict[object, list[str]] = {}
    for indicator in indicators:
        by_node.setdefault(indicator.node_id, []).append(
            f"{indicator.code} {indicator.name}".strip()
        )
        if indicator.source_of_verification:
            sources.setdefault(indicator.node_id, []).append(indicator.source_of_verification)

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = say("Cadre logique")
    _sheet(
        ws,
        [
            say("Niveau"),
            "Code",
            say("Intitulé"),
            say("Indicateurs"),
            say("Sources de vérification"),
            say("Hypothèses"),
        ],
        [26, 10, 60, 50, 40, 40],
    )

    def walk(tree: list[NodeTree], depth: int) -> None:
        for node in tree:
            ws.append(
                [
                    say(LEVEL_LABELS[node.level.value]),
                    node.code,
                    "    " * depth + node.title,
                    "\n".join(by_node.get(node.id, [])),
                    "\n".join(sources.get(node.id, [])),
                    node.assumptions,
                ]
            )
            if depth == 0:
                ws.cell(ws.max_row, 3).font = Font(bold=True)
            walk(node.children, depth + 1)

    walk(svc.build_tree(nodes), 0)
    _wrap(ws)

    codes = {n.id: f"{n.code} {n.title}".strip() for n in nodes}
    if include_budget:
        await _budget_sheet(session, project, wb.create_sheet(say("Budget")), codes, say)

    sheet = wb.create_sheet(say("Indicateurs"))

    _sheet(
        sheet,
        [
            "Code",
            say("Indicateur"),
            say("Rattaché à"),
            say("Unité"),
            say("Référence"),
            say("Cible"),
            say("Atteint"),
            say("Taux"),
            say("Désagrégations"),
            say("Source"),
            say("Méthode"),
            say("Fréquence"),
        ],
        [10, 50, 40, 10, 11, 11, 11, 9, 24, 30, 30, 14],
    )
    for out in await svc.indicator_outs(session, indicators):
        sheet.append(
            [
                out.code,
                out.name,
                codes.get(out.node_id, ""),
                out.unit,
                float(out.baseline) if out.baseline is not None else None,
                float(out.target) if out.target is not None else None,
                float(out.achieved) if out.achieved is not None else None,
                out.achievement_rate,
                ", ".join(out.disaggregations),
                out.source_of_verification,
                out.collection_method,
                out.frequency,
            ]
        )
        sheet.cell(sheet.max_row, 8).number_format = "0%"
    _wrap(sheet)

    return save_as_text(wb)


# --- PDF (et Word) ------------------------------------------------------------------------


def _cell(text: str) -> str:
    """Texte sûr pour une cellule de tableau Markdown."""
    return " ".join(text.replace("|", "/").split()) or "–"


def _table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(_cell(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def _percent(value: float | None) -> str:
    return f"{round(value * 100)} %" if value is not None else "–"


def _number(value: Decimal | None, language: str = "fr") -> str:
    return fmt(value, language=language) if value is not None else "–"


async def logframe_document(
    session: AsyncSession, project: Project, *, include_budget: bool = True
) -> RenderedDocument:
    """Cadre logique, indicateurs (avec cibles par période) et budget, en un document."""
    say = _translator(project.language)

    def num(value: Decimal | None) -> str:
        return _number(value, project.language)

    nodes = await svc.list_nodes(session, project.id)
    indicators = await svc.list_indicators(session, project.id)
    by_node: dict[object, list[str]] = {}
    for indicator in indicators:
        by_node.setdefault(indicator.node_id, []).append(
            f"{indicator.code} {indicator.name}".strip()
        )

    rows: list[list[str]] = []

    def walk(tree: list[NodeTree], depth: int) -> None:
        for node in tree:
            rows.append(
                [
                    say(LEVEL_LABELS[node.level.value]),
                    node.code,
                    "– " * depth + node.title,
                    " ; ".join(by_node.get(node.id, [])),
                    node.assumptions,
                ]
            )
            walk(node.children, depth + 1)

    walk(svc.build_tree(nodes), 0)
    logframe = _table(
        [say("Niveau"), "Code", say("Intitulé"), say("Indicateurs"), say("Hypothèses")], rows
    )

    outs = await svc.indicator_outs(session, indicators)
    parts = [
        _table(
            [
                "Code",
                say("Indicateur"),
                say("Référence"),
                say("Cible"),
                say("Atteint"),
                say("Taux"),
            ],
            [
                [
                    o.code,
                    f"{o.name} ({o.unit})" if o.unit else o.name,
                    num(o.baseline),
                    num(o.target),
                    num(o.achieved),
                    _percent(o.achievement_rate),
                ]
                for o in outs
            ],
        )
    ]
    for o in outs:
        if o.period_targets:
            parts.append(say("### Cibles par période : {name}", name=f"{o.code} {o.name}").rstrip())
            parts.append(
                _table(
                    [say("Période"), say("Cible"), say("Atteint"), say("Taux")],
                    [
                        [
                            f"{day(t.period_start)} – {day(t.period_end)}",
                            num(t.target),
                            num(t.achieved),
                            _percent(t.achievement_rate),
                        ]
                        for t in o.period_targets
                    ],
                )
            )

    summary = await svc.budget_summary(session, project)
    c = project.currency
    budget = [
        _table(
            [say("Activité"), say("Prévu ({c})", c=c), say("Dépensé ({c})", c=c), say("Exécution")],
            [
                [a.title if not a.code else f"{a.code} {a.title}", num(a.planned), num(a.spent)]
                + [_percent(a.execution_rate)]
                for a in summary.by_activity
            ]
            + [
                ["**Total**", num(summary.planned), num(summary.spent)]
                + [_percent(summary.execution_rate)]
            ],
        )
    ]
    if project.exchange_rates:
        budget.append(say("### Taux de change"))
        budget.append(
            _table(
                [say("Devise"), say("Valeur en {c}", c=c), say("À partir du")],
                [
                    [
                        r["currency"],
                        fmt(Decimal(str(r["rate"])), 6, project.language).rstrip("0").rstrip(",."),
                        day(date.fromisoformat(str(r["valid_from"]))),
                    ]
                    for r in project.exchange_rates
                ],
            )
        )

    dates = (
        f"{day(project.start_date)} – {day(project.end_date)}"
        if project.start_date and project.end_date
        else ""
    )
    meta = [
        (label, value)
        for label, value in (
            (say("Bailleur"), project.donor),
            (say("Période"), dates),
            (say("Zones"), ", ".join(project.zones)),
            (say("Devise"), c),
            (say("Édité le"), day(date.today())),
        )
        if value
    ]
    return RenderedDocument(
        title=f"{project.code} · {project.title}",
        subtitle=say("Cadre logique, indicateurs et budget")
        if include_budget
        else say("Cadre logique et indicateurs"),
        meta=meta,
        sections=[
            Section(say("Cadre logique"), logframe),
            Section(say("Indicateurs"), "\n\n".join(parts)),
            *([Section(say("Budget"), "\n\n".join(budget))] if include_budget else []),
        ],
    )

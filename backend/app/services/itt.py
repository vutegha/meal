"""Tableau de suivi des indicateurs (ITT) : cibles, réalisés et écarts période par période.

Les colonnes sont des périodes du calendrier (mois, trimestres ou années) qui couvrent le projet.
Pour chaque indicateur et chaque période :

- cible : somme des cibles intermédiaires qui finissent dans la période (agrégation `sum`), ou
  la dernière d'entre elles (agrégation `latest`) ;
- réalisé : valeurs totales (sans ventilation) qui finissent dans la période, additionnées ou
  la dernière, comme pour le taux d'atteinte du projet ;
- écart : réalisé moins cible.

La ventilation (sexe, âge…) reprend les valeurs saisies pour une seule dimension à la fois,
par exemple `{"Sexe": "Femmes"}`, telles que l'écran « Saisir une valeur » les enregistre.
"""

from collections import defaultdict
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.documents.spreadsheet import save_as_text
from app.i18n import tr
from app.models import Aggregation, Indicator, IndicatorValue, LogframeNode, Project
from app.schemas.project import (
    IttBreakdown,
    IttCell,
    IttOut,
    IttPeriod,
    IttRow,
    IttStep,
    PeriodTarget,
)
from app.services import projects as svc

MAX_PERIODS = 60
MONTHS_FR = [
    "janv.",
    "févr.",
    "mars",
    "avr.",
    "mai",
    "juin",
    "juil.",
    "août",
    "sept.",
    "oct.",
    "nov.",
    "déc.",
]
MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _months(step: IttStep) -> int:
    return {"month": 1, "quarter": 3, "year": 12}[step]


def _add_months(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def _label(start: date, step: IttStep, language: str) -> str:
    if step == "year":
        return str(start.year)
    if step == "quarter":
        return (
            f"T{(start.month - 1) // 3 + 1} {start.year}"
            if language == "fr"
            else (f"Q{(start.month - 1) // 3 + 1} {start.year}")
        )
    months = MONTHS_FR if language == "fr" else MONTHS_EN
    return f"{months[start.month - 1]} {start.year}"


def periods(start: date, end: date, step: IttStep, language: str = "fr") -> list[IttPeriod]:
    """Périodes du calendrier qui couvrent [start, end], alignées sur le mois, le trimestre ou
    l'année."""
    size = _months(step)
    first_month = ((start.month - 1) // size) * size + 1 if step != "year" else 1
    current = date(start.year, first_month, 1)
    out: list[IttPeriod] = []
    while current <= end:
        nxt = _add_months(current, size)
        out.append(
            IttPeriod(
                start=current, end=nxt - timedelta(days=1), label=_label(current, step, language)
            )
        )
        current = nxt
    return out


def _span(
    project: Project, indicators: Sequence[Indicator], dates: Sequence[date], today: date
) -> tuple[date, date]:
    starts = [d for d in [project.start_date] if d]
    ends = [d for d in [project.end_date] if d]
    for indicator in indicators:
        for raw in indicator.period_targets or []:
            t = PeriodTarget.model_validate(raw)
            starts.append(t.period_start)
            ends.append(t.period_end)
    starts.extend(dates)
    ends.extend(dates)
    start = min(starts) if starts else today
    end = max(ends) if ends else today
    return start, max(end, start)


# Une valeur datée, avec numérateur et dénominateur pour un indicateur en pourcentage.
Item = tuple[date, Decimal, Decimal | None, Decimal | None]


def _combine(aggregation: Aggregation, items: Sequence[Item]) -> Decimal | None:
    if not items:
        return None
    if aggregation == Aggregation.SUM:
        return sum((item[1] for item in items), Decimal(0))
    if aggregation == Aggregation.MEAN:
        return (sum((item[1] for item in items), Decimal(0)) / len(items)).quantize(svc.CENT)
    if aggregation == Aggregation.PERCENT:
        dens = [item[3] for item in items if item[3] is not None]
        if dens and sum(dens):
            nums = sum((item[2] or Decimal(0) for item in items), Decimal(0))
            return (nums * 100 / sum(dens)).quantize(svc.CENT)
    return max(items, key=lambda item: item[0])[1]


async def build(
    session: AsyncSession,
    project: Project,
    step: IttStep = "quarter",
    today: date | None = None,
) -> IttOut:
    today = today or date.today()
    language = project.language
    indicators = await svc.list_indicators(session, project.id)
    outs = {o.id: o for o in await svc.indicator_outs(session, indicators, today)}
    nodes = {
        n.id: n
        for n in await session.scalars(
            select(LogframeNode).where(LogframeNode.project_id == project.id)
        )
    }
    rows_db = (
        await session.execute(
            select(
                IndicatorValue.indicator_id,
                IndicatorValue.period_end,
                IndicatorValue.created_at,
                IndicatorValue.value,
                IndicatorValue.disaggregation,
                IndicatorValue.numerator,
                IndicatorValue.denominator,
            ).where(IndicatorValue.indicator_id.in_([i.id for i in indicators]))
        )
    ).all()
    start, end = _span(project, indicators, [r.period_end for r in rows_db], today)
    cols = periods(start, end, step, language)
    truncated = len(cols) > MAX_PERIODS
    cols = cols[-MAX_PERIODS:] if truncated else cols

    def column(day: date) -> int | None:
        for index, period in enumerate(cols):
            if period.start <= day <= period.end:
                return index
        return None

    # Valeurs par indicateur : totales et ventilées (une seule dimension), datées pour `latest`.
    totals: dict[object, list[list[Item]]] = defaultdict(lambda: [[] for _ in cols])
    split: dict[object, dict[tuple[str, str], list[list[Item]]]] = defaultdict(dict)
    for row in sorted(rows_db, key=lambda r: (r.period_end, r.created_at)):
        index = column(row.period_end)
        stamp = row.period_end
        if not row.disaggregation:
            if index is not None:
                totals[row.indicator_id][index].append(
                    (stamp, row.value, row.numerator, row.denominator)
                )
            continue
        if len(row.disaggregation) != 1:
            continue
        ((dimension, category),) = row.disaggregation.items()
        key = (str(dimension), str(category))
        buckets = split[row.indicator_id].setdefault(key, [[] for _ in cols])
        if index is not None:
            buckets[index].append((stamp, row.value, None, None))

    out_rows: list[IttRow] = []
    for indicator in indicators:
        out = outs[indicator.id]
        aggregation = indicator.aggregation
        targets = [PeriodTarget.model_validate(raw) for raw in indicator.period_targets or []]
        by_col: list[list[Item]] = [[] for _ in cols]
        for t in targets:
            index = column(t.period_end)
            if index is not None:
                by_col[index].append((t.period_end, t.target, None, None))
        cells: list[IttCell] = []
        for index in range(len(cols)):
            target = _combine(aggregation, by_col[index])
            actual = _combine(aggregation, totals[indicator.id][index])
            if aggregation == Aggregation.SUM or target is None:
                cell_rate = svc.rate(actual, target) if actual is not None and target else None
            else:
                base = indicator.baseline or Decimal(0)
                cell_rate = (
                    svc.rate(actual - base, target - base)
                    if actual is not None and target != base
                    else None
                )
            gap = actual - target if actual is not None and target is not None else None
            cells.append(IttCell(target=target, actual=actual, rate=cell_rate, gap=gap))
        breakdown = []
        seen = set()
        for (dimension, category), parts in sorted(split[indicator.id].items()):
            seen.add(dimension)
            values = [_combine(aggregation, part) for part in parts]
            flat = [item for part in parts for item in part]
            breakdown.append(
                IttBreakdown(
                    dimension=dimension,
                    category=category,
                    cells=values,
                    cumulative=_combine(aggregation, flat),
                )
            )
        node = nodes.get(indicator.node_id)
        out_rows.append(
            IttRow(
                indicator_id=indicator.id,
                code=indicator.code,
                name=indicator.name,
                level=node.level if node else "output",
                node=f"{node.code} {node.title}".strip() if node else "",
                unit=indicator.unit,
                aggregation=aggregation,
                baseline=indicator.baseline,
                target=indicator.target,
                cells=cells,
                cumulative=out.achieved,
                rate=out.achievement_rate,
                expected_to_date=out.expected_to_date,
                status=out.status,
                breakdown=breakdown,
                missing_breakdown=[d for d in indicator.disaggregations if d not in seen],
            )
        )
    return IttOut(step=step, periods=cols, rows=out_rows, truncated=truncated)


# --- Export Excel ------------------------------------------------------------------------

HEADER = PatternFill("solid", fgColor="1F5F4A")
SUB = PatternFill("solid", fgColor="E8F1EC")
STATUS_FILL = {"on_track": "C6EFCE", "watch": "FFEB9C", "late": "FFC7CE"}


THIN = Side(style="thin", color="C9D3D1")
GRID = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def workbook(project: Project, itt: IttOut) -> bytes:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    tracking_sheet(ws, project, itt)
    return save_as_text(wb)


def status_labels(language: str) -> dict[str, str]:
    return {
        "on_track": tr("Sur la bonne voie", language),
        "watch": tr("À surveiller", language),
        "late": tr("En retard", language),
        "no_data": tr("Pas de valeur", language),
        "not_due": tr("Rien d'attendu encore", language),
    }


def tracking_sheet(ws: Worksheet, project: Project, itt: IttOut) -> None:
    """Remplit une feuille avec le tableau de suivi des indicateurs, mis en forme pour
    l'écran et l'impression (bordures, en-têtes répétés, paysage sur une page de large)."""
    language = project.language

    def say(text: str) -> str:
        return tr(text, language)

    status_label = status_labels(language)
    ws.title = say("Suivi des indicateurs")[:31]
    ws.append([f"{project.code} · {project.title}"])
    ws.append([say("Tableau de suivi des indicateurs (ITT)")])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([])
    fixed = [
        "Code",
        say("Indicateur"),
        say("Rattaché à"),
        say("Unité"),
        say("Ventilation"),
        say("Référence"),
        say("Cible finale"),
    ]
    trailing = [
        say("Cumul"),
        say("Taux"),
        say("Attendu à date"),
        say("État"),
        say("Commentaire sur l'écart"),
    ]
    head1: list[str | None] = [*fixed]
    head2: list[str | None] = [None] * len(fixed)
    for period in itt.periods:
        head1 += [period.label, None, None, None]
        head2 += [say("Cible"), say("Réalisé"), say("Taux"), say("Écart")]
    head1 += trailing
    head2 += [None] * len(trailing)
    ws.append(head1)
    ws.append(head2)
    top = ws.max_row - 1
    for header_row in (top, top + 1):
        for head in ws[header_row]:
            head.font = Font(bold=True, color="FFFFFF")
            head.fill = HEADER
            head.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
    for index in range(len(itt.periods)):
        first = len(fixed) + 1 + index * 4
        ws.merge_cells(start_row=top, start_column=first, end_row=top, end_column=first + 3)
    for col in range(1, len(fixed) + 1):
        ws.merge_cells(start_row=top, start_column=col, end_row=top + 1, end_column=col)
    last_fixed = len(fixed) + len(itt.periods) * 4
    for offset in range(len(trailing)):
        col = last_fixed + 1 + offset
        ws.merge_cells(start_row=top, start_column=col, end_row=top + 1, end_column=col)

    def num(value: Decimal | None) -> float | None:
        return float(value) if value is not None else None

    for item in itt.rows:
        line: list[object] = [
            item.code,
            item.name,
            item.node,
            item.unit,
            say("Total"),
            num(item.baseline),
            num(item.target),
        ]
        for value in item.cells:
            line += [num(value.target), num(value.actual), value.rate, num(value.gap)]
        line += [
            num(item.cumulative),
            item.rate,
            num(item.expected_to_date),
            status_label[item.status],
            "",
        ]
        ws.append(line)
        current = ws.max_row
        fill = STATUS_FILL.get(item.status)
        if fill:
            ws.cell(current, last_fixed + 4).fill = PatternFill("solid", fgColor=fill)
        for part in item.breakdown:
            sub: list[object] = [
                "",
                "",
                "",
                item.unit,
                f"{part.dimension} : {part.category}",
                None,
                None,
            ]
            for amount in part.cells:
                sub += [None, num(amount), None, None]
            sub += [num(part.cumulative), None, None, None, ""]
            ws.append(sub)
            for shaded in ws[ws.max_row]:
                shaded.fill = SUB
        if item.missing_breakdown:
            ws.append(
                [
                    "",
                    "",
                    "",
                    "",
                    say("Ventilation non saisie : ") + ", ".join(item.missing_breakdown),
                ]
            )
            ws.cell(ws.max_row, 5).font = Font(italic=True, color="9C5700")
    rate_cols = [len(fixed) + 3 + 4 * i for i in range(len(itt.periods))] + [last_fixed + 2]
    for col in rate_cols:
        for (rate_cell,) in ws.iter_rows(min_row=top + 2, min_col=col, max_col=col):
            rate_cell.number_format = "0%"
    widths = [10, 46, 30, 10, 22, 11, 11]
    for index, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(index)].width = width
    for col in range(len(fixed) + 1, last_fixed + len(trailing) + 1):
        ws.column_dimensions[get_column_letter(col)].width = 11
    ws.column_dimensions[get_column_letter(last_fixed + 4)].width = 18
    ws.column_dimensions[get_column_letter(last_fixed + 5)].width = 40
    for wrapped in ws.iter_rows(min_row=top + 2, max_col=3):
        for wrapped_cell in wrapped:
            wrapped_cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = f"C{top + 2}"
    last_col = last_fixed + len(trailing)
    for bordered in ws.iter_rows(min_row=top, max_row=ws.max_row, max_col=last_col):
        for bordered_cell in bordered:
            bordered_cell.border = GRID
    for numeric in ws.iter_rows(min_row=top + 2, min_col=6, max_col=last_col - 2):
        for numeric_cell in numeric:
            numeric_cell.alignment = Alignment(horizontal="right", vertical="top")
    ws.row_dimensions[top].height = 30
    ws.print_title_rows = f"{top}:{top + 1}"
    # Beaucoup de périodes : on garde une taille lisible et on répète code et indicateur
    # sur chaque page plutôt que de tout réduire sur une seule largeur.
    ws.print_title_cols = "A:B"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.scale = 70
    if itt.truncated:
        ws.append([])
        ws.append([say("Seules les 60 dernières périodes sont affichées.")])

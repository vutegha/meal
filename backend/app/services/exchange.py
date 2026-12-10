"""Échanges avec la coordination humanitaire et les bailleurs (comparaison C7).

- **5W** (qui, quoi, où, quand, pour qui), le tableau que demandent les clusters et OCHA :
  une ligne par projet, activité, lieu et mois, avec les personnes touchées par catégorie.
  Les effectifs sont agrégés : aucune ligne ne décrit une personne.
- **IATI** (norme 2.03) : un fichier `iati-activities` publiable sur le registre IATI ou
  remis au bailleur, avec le projet, ses dates, son budget, ses dépenses mensuelles et ses
  résultats (indicateurs, base, cibles et réalisés par période).
"""

from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal
from io import BytesIO
from typing import Any
from uuid import UUID
from xml.etree import ElementTree as ET

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy import Date, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    ActivityExecution,
    BudgetLine,
    Expense,
    Indicator,
    IndicatorValue,
    LogframeNode,
    NodeLevel,
    Organization,
    Project,
    ProjectLogo,
    ProjectStatus,
)
from app.services import indicator_library as library
from app.services import projects as svc
from app.services.dashboard import CATEGORIES
from app.services.units import normalize

HEADER = PatternFill("solid", fgColor="1F5F4A")
PEOPLE = (*CATEGORIES, "with_disability")

COLUMNS_FR = [
    "Organisation (qui)",
    "Partenaires de mise en œuvre",
    "Bailleur",
    "Secteur (quoi)",
    "Code projet",
    "Projet",
    "Code activité",
    "Activité (quoi)",
    "Zones du projet (où)",
    "Lieu (où)",
    "Latitude (≈1 km)",
    "Longitude (≈1 km)",
    "Mois (quand)",
    "Séances réalisées",
    "Séances en cours",
    "Femmes",
    "Hommes",
    "Filles",
    "Garçons",
    "Total (pour qui)",
    "dont personnes handicapées",
    "Statut du projet",
]
COLUMNS_EN = [
    "Organisation (who)",
    "Implementing partners",
    "Donor",
    "Sector (what)",
    "Project code",
    "Project",
    "Activity code",
    "Activity (what)",
    "Project areas (where)",
    "Location (where)",
    "Latitude (≈1 km)",
    "Longitude (≈1 km)",
    "Month (when)",
    "Sessions completed",
    "Sessions in progress",
    "Women",
    "Men",
    "Girls",
    "Boys",
    "Total (for whom)",
    "of whom persons with disabilities",
    "Project status",
]
STATUS = {
    "fr": {"draft": "En préparation", "active": "En cours", "closed": "Clôturé"},
    "en": {"draft": "Planned", "active": "Ongoing", "closed": "Closed"},
}


async def project_sectors(
    session: AsyncSession, projects: list[Project], lang: str
) -> dict[UUID, str]:
    """Secteur de chaque projet : celui des indicateurs repris de la bibliothèque (le plus
    fréquent d'abord). Vide si le projet n'en a pas : à compléter dans le fichier."""
    rows = await session.execute(
        select(Indicator.project_id, Indicator.common_code).where(
            Indicator.project_id.in_([p.id for p in projects]), Indicator.common_code != ""
        )
    )
    counts: dict[UUID, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for project_id, code in rows:
        item = library.BY_CODE.get(code)
        if item:
            counts[project_id][item.sector] += 1
    index = 1 if lang == "en" else 0
    return {
        pid: ", ".join(
            library.SECTORS[s][index] for s, _ in sorted(c.items(), key=lambda kv: -kv[1])
        )
        for pid, c in counts.items()
    }


async def five_w(
    session: AsyncSession,
    organization: Organization,
    projects: list[Project],
    lang: str = "fr",
    year: int | None = None,
) -> bytes:
    by_id = {p.id: p for p in projects}
    month = func.date_trunc("month", ActivityExecution.start_date).cast(Date)
    people = [
        func.coalesce(func.sum(ActivityExecution.participants[k].as_integer()), 0).label(k)
        for k in PEOPLE
    ]
    query = (
        select(
            ActivityExecution.project_id,
            ActivityExecution.activity_id,
            func.trim(ActivityExecution.location).label("location"),
            month.label("month"),
            func.round(func.avg(ActivityExecution.latitude), 2).label("lat"),
            func.round(func.avg(ActivityExecution.longitude), 2).label("lon"),
            func.count().filter(ActivityExecution.status == "completed").label("done"),
            func.count().filter(ActivityExecution.status != "completed").label("running"),
            *people,
        )
        .where(ActivityExecution.project_id.in_(list(by_id)))
        .group_by(
            ActivityExecution.project_id,
            ActivityExecution.activity_id,
            func.trim(ActivityExecution.location),
            month,
        )
        .order_by(month)
    )
    if year:
        query = query.where(func.extract("year", ActivityExecution.start_date) == year)
    rows = (await session.execute(query)).all()
    nodes = {
        n.id: n
        for n in await session.scalars(
            select(LogframeNode).where(LogframeNode.project_id.in_(list(by_id)))
        )
    }
    partners: dict[UUID, list[str]] = defaultdict(list)
    for project_id, name in await session.execute(
        select(ProjectLogo.project_id, ProjectLogo.name)
        .where(ProjectLogo.project_id.in_(list(by_id)), ProjectLogo.kind == "partner")
        .order_by(ProjectLogo.position)
    ):
        partners[project_id].append(name)
    sectors = await project_sectors(session, projects, lang)
    status = STATUS["en" if lang == "en" else "fr"]

    wb = Workbook()
    sheet = wb.active
    assert sheet is not None
    sheet.title = "5W"
    sheet.append(COLUMNS_EN if lang == "en" else COLUMNS_FR)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER
    for row in sorted(rows, key=lambda r: (by_id[r.project_id].code, r.month, r.location)):
        project = by_id[row.project_id]
        node = nodes.get(row.activity_id)
        total = sum(int(getattr(row, k)) for k in CATEGORIES)
        sheet.append(
            [
                organization.name,
                ", ".join(partners.get(project.id, [])),
                project.donor,
                sectors.get(project.id, ""),
                project.code,
                project.title,
                node.code if node else "",
                node.title if node else "",
                ", ".join(project.zones or []),
                row.location,
                float(row.lat) if row.lat is not None else None,
                float(row.lon) if row.lon is not None else None,
                row.month.strftime("%Y-%m"),
                int(row.done),
                int(row.running),
                *(int(getattr(row, k)) for k in CATEGORIES),
                total,
                int(row.with_disability),
                status.get(str(project.status.value), str(project.status.value)),
            ]
        )
    for letter, width in (("A", 28), ("F", 40), ("H", 40), ("I", 24), ("J", 24)):
        sheet.column_dimensions[letter].width = width
    sheet.freeze_panes = "A2"
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


# --- IATI 2.03 -------------------------------------------------------------------------------

# Pays de l'organisation -> code ISO 3166-1 (repli : RDC).
COUNTRIES = {
    "rdc": "CD",
    "rd congo": "CD",
    "republique democratique du congo": "CD",
    "congo-kinshasa": "CD",
    "drc": "CD",
    "burundi": "BI",
    "rwanda": "RW",
    "ouganda": "UG",
    "uganda": "UG",
    "tanzanie": "TZ",
    "tanzania": "TZ",
    "congo": "CG",
    "cameroun": "CM",
    "senegal": "SN",
    "mali": "ML",
    "burkina faso": "BF",
    "niger": "NE",
    "tchad": "TD",
    "centrafrique": "CF",
    "cote d'ivoire": "CI",
    "kenya": "KE",
}
# Code IATI ActivityStatus : 1 en préparation, 2 en cours, 3 finalisation, 4 clôturé.
ACTIVITY_STATUS = {
    ProjectStatus.DRAFT: "1",
    ProjectStatus.ACTIVE: "2",
    ProjectStatus.CLOSED: "4",
}
# Code IATI ResultType : 1 extrant, 2 effet, 3 impact.
RESULT_TYPE = {NodeLevel.OUTPUT: "1", NodeLevel.OUTCOME: "2", NodeLevel.GOAL: "3"}


def country_code(country: str) -> str:
    name = normalize(country)
    if len(name) == 2 and name.isalpha():
        return name.upper()
    return COUNTRIES.get(name, "CD")


def _narrative(parent: ET.Element, tag: str, text: str, lang: str, **attrs: str) -> ET.Element:
    element = ET.SubElement(parent, tag, attrs)
    narrative = ET.SubElement(element, "narrative")
    narrative.set("xml:lang", lang)
    narrative.text = text
    return element


def _years(start: date, end: date) -> list[tuple[date, date]]:
    """Découpe [start, end] en années civiles."""
    spans = []
    current = start
    while current <= end:
        stop = min(end, date(current.year, 12, 31))
        spans.append((current, stop))
        current = date(current.year + 1, 1, 1)
    return spans


def _num(value: Decimal | None) -> str:
    return format((value or Decimal(0)).normalize(), "f")


async def iati(
    session: AsyncSession,
    organization: Organization,
    projects: list[Project],
    org_ref: str,
    today: date | None = None,
) -> bytes:
    today = today or date.today()
    root = ET.Element(
        "iati-activities",
        {
            "version": "2.03",
            "generated-datetime": datetime.now(UTC).replace(microsecond=0).isoformat(),
        },
    )
    country = country_code(getattr(organization, "country", "") or "")
    for project in sorted(projects, key=lambda p: p.code):
        lang = "en" if project.language.startswith("en") else "fr"
        activity = ET.SubElement(
            root,
            "iati-activity",
            {
                "last-updated-datetime": datetime.now(UTC).replace(microsecond=0).isoformat(),
                "xml:lang": lang,
                "default-currency": project.currency,
            },
        )
        ET.SubElement(activity, "iati-identifier").text = f"{org_ref}-{project.code}"
        _narrative(activity, "reporting-org", organization.name, lang, ref=org_ref, type="22")
        _narrative(activity, "title", project.title, lang)
        if project.description:
            _narrative(activity, "description", project.description, lang, type="1")
        if project.donor:
            _narrative(activity, "participating-org", project.donor, lang, role="1")
        _narrative(
            activity, "participating-org", organization.name, lang, role="4", ref=org_ref, type="22"
        )
        ET.SubElement(
            activity, "activity-status", {"code": ACTIVITY_STATUS.get(project.status, "2")}
        )
        if project.start_date:
            ET.SubElement(
                activity,
                "activity-date",
                {"iso-date": project.start_date.isoformat(), "type": "1"},
            )
        if project.end_date:
            ET.SubElement(
                activity, "activity-date", {"iso-date": project.end_date.isoformat(), "type": "3"}
            )
        ET.SubElement(activity, "recipient-country", {"code": country, "percentage": "100"})
        budget = await svc.budget_summary(session, project)
        if budget.planned and project.start_date and project.end_date:
            # IATI veut des périodes budgétaires d'un an au plus : budget réparti au prorata
            # des jours de chaque année civile.
            spans = _years(project.start_date, project.end_date)
            days = sum((end - start).days + 1 for start, end in spans)
            left = budget.planned
            for index, (start, end) in enumerate(spans):
                share = (
                    left
                    if index == len(spans) - 1
                    else (budget.planned * ((end - start).days + 1) / days).quantize(Decimal("1"))
                )
                left -= share
                element = ET.SubElement(activity, "budget", {"type": "1", "status": "2"})
                ET.SubElement(element, "period-start", {"iso-date": start.isoformat()})
                ET.SubElement(element, "period-end", {"iso-date": end.isoformat()})
                ET.SubElement(
                    element,
                    "value",
                    {"currency": project.currency, "value-date": start.isoformat()},
                ).text = _num(share)
        # Dépenses : une transaction « Dépense » (code 4) par mois, sans détail des pièces.
        spent_month = func.date_trunc("month", Expense.spent_on).cast(Date)
        for month, amount in await session.execute(
            select(spent_month, func.sum(Expense.amount))
            .join(Expense.budget_line)
            .where(BudgetLine.project_id == project.id)
            .group_by(spent_month)
            .order_by(spent_month)
        ):
            transaction = ET.SubElement(activity, "transaction")
            ET.SubElement(transaction, "transaction-type", {"code": "4"})
            ET.SubElement(transaction, "transaction-date", {"iso-date": month.isoformat()})
            ET.SubElement(
                transaction,
                "value",
                {"currency": project.currency, "value-date": month.isoformat()},
            ).text = _num(amount)
        await _results(session, activity, project, lang, today)
    ET.indent(root)
    body: bytes = ET.tostring(root, encoding="utf-8", xml_declaration=False)
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + body


async def _results(
    session: AsyncSession, activity: ET.Element, project: Project, lang: str, today: date
) -> None:
    nodes = {n.id: n for n in await svc.list_nodes(session, project.id)}
    indicators = await svc.list_indicators(session, project.id)
    outs = {o.id: o for o in await svc.indicator_outs(session, indicators, today)}
    values: dict[UUID, list[Any]] = defaultdict(list)
    for value in await session.scalars(
        select(IndicatorValue)
        .where(
            IndicatorValue.indicator_id.in_([i.id for i in indicators]),
            IndicatorValue.disaggregation == text("'{}'::jsonb"),
        )
        .order_by(IndicatorValue.period_start)
    ):
        values[value.indicator_id].append(value)
    by_node: dict[UUID, list[Indicator]] = defaultdict(list)
    for indicator in indicators:
        by_node[indicator.node_id].append(indicator)
    for node_id, items in by_node.items():
        node = nodes.get(node_id)
        if node is None or node.level not in RESULT_TYPE:
            continue
        result = ET.SubElement(
            activity, "result", {"type": RESULT_TYPE[node.level], "aggregation-status": "1"}
        )
        _narrative(result, "title", f"{node.code} {node.title}".strip(), lang)
        for indicator in items:
            percent = indicator.unit.strip() == "%" or indicator.aggregation.value == "percent"
            element = ET.SubElement(
                result,
                "indicator",
                {
                    "measure": "2" if percent else "1",
                    "ascending": "0" if indicator.direction == "decrease" else "1",
                },
            )
            _narrative(element, "title", indicator.name, lang)
            if indicator.definition:
                _narrative(element, "description", indicator.definition, lang)
            if indicator.baseline is not None:
                year = (indicator.baseline_date or project.start_date or today).year
                ET.SubElement(
                    element, "baseline", {"year": str(year), "value": _num(indicator.baseline)}
                )
            for value in values.get(indicator.id, []):
                period = ET.SubElement(element, "period")
                ET.SubElement(period, "period-start", {"iso-date": value.period_start.isoformat()})
                ET.SubElement(period, "period-end", {"iso-date": value.period_end.isoformat()})
                ET.SubElement(period, "actual", {"value": _num(value.value)})
            out = outs.get(indicator.id)
            if indicator.target is not None and project.start_date and project.end_date:
                period = ET.SubElement(element, "period")
                ET.SubElement(period, "period-start", {"iso-date": project.start_date.isoformat()})
                ET.SubElement(period, "period-end", {"iso-date": project.end_date.isoformat()})
                ET.SubElement(period, "target", {"value": _num(indicator.target)})
                if out and out.achieved is not None:
                    ET.SubElement(period, "actual", {"value": _num(out.achieved)})

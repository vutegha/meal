"""Tableau de bord de l'organisation, au-delà des activités : indicateurs du portefeuille,
indicateurs communs, personnes uniques et carte des lieux."""

from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from sqlalchemy import Date, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    ActivityExecution,
    Aggregation,
    Attendance,
    FormSubmission,
    Indicator,
    IndicatorValue,
    Project,
)
from app.schemas.dashboard import (
    CommonBreakdown,
    CommonIndicator,
    CommonMember,
    LateIndicator,
    MapPoint,
    OrgDashboard,
    ProjectIndicators,
)
from app.schemas.project import IndicatorOut
from app.services import indicator_library as library
from app.services import projects as svc
from app.services import units
from app.services.dashboard import Filters, _hidden, place_matches

LATE_SHOWN = 15
# Arrondi des positions : deux décimales, environ 1 km. Une carte ne montre jamais une maison.
GRID = 2
POINTS_MAX = 500


async def indicators_block(
    session: AsyncSession, projects: list[Project], today: date | None = None
) -> tuple[list[ProjectIndicators], list[LateIndicator], list[CommonIndicator]]:
    if not projects:
        return [], [], []
    by_id = {p.id: p for p in projects}
    indicators = list(
        await session.scalars(
            select(Indicator)
            .where(Indicator.project_id.in_(by_id))
            .order_by(Indicator.project_id, Indicator.code)
        )
    )
    outs = await svc.indicator_outs(session, indicators, today)
    rows = {
        p.id: ProjectIndicators(project_id=p.id, code=p.code, title=p.title)
        for p in sorted(projects, key=lambda p: p.code)
    }
    late: list[LateIndicator] = []
    groups: dict[tuple[str, str], list[tuple[Indicator, IndicatorOut]]] = defaultdict(list)
    for indicator, out in zip(indicators, outs, strict=True):
        row = rows[indicator.project_id]
        setattr(row, out.status, getattr(row, out.status) + 1)
        if out.status in ("late", "watch"):
            late.append(
                LateIndicator(
                    project_id=indicator.project_id,
                    project_code=by_id[indicator.project_id].code,
                    indicator_id=indicator.id,
                    code=indicator.code,
                    name=indicator.name,
                    unit=indicator.unit,
                    achieved=out.achieved,
                    expected=out.expected_to_date,
                    target=out.target,
                    status=out.status,
                )
            )
        if indicator.common_code:
            key = (indicator.common_code, units.group_key(indicator.unit))
            groups[key].append((indicator, out))
    late.sort(key=lambda r: (r.status != "late", r.project_code, r.code))

    common = await _common(session, groups, by_id)
    return [r for r in rows.values()], late[:LATE_SHOWN], common


def _rate(achieved: Decimal | None, target: Decimal | None) -> float | None:
    return float(achieved / target) if achieved is not None and target else None


async def _common(
    session: AsyncSession,
    groups: dict[tuple[str, str], list[tuple[Indicator, IndicatorOut]]],
    by_id: dict[UUID, Project],
) -> list[CommonIndicator]:
    """Indicateurs communs (C8) : total converti dans une même unité, pourcentage recalculé sur
    les numérateurs et dénominateurs, désagrégations additionnées, comparaison des projets."""
    if not groups:
        return []
    ids = [i.id for members in groups.values() for i, _ in members]
    ratios = {
        row.indicator_id: (row.num, row.den)
        for row in await session.execute(
            select(
                IndicatorValue.indicator_id,
                func.sum(IndicatorValue.numerator).label("num"),
                func.sum(IndicatorValue.denominator).label("den"),
            )
            .where(
                IndicatorValue.indicator_id.in_(ids),
                IndicatorValue.disaggregation == text("'{}'::jsonb"),
            )
            .group_by(IndicatorValue.indicator_id)
        )
    }
    split_rows = (
        await session.execute(
            select(
                IndicatorValue.indicator_id,
                IndicatorValue.disaggregation,
                IndicatorValue.value,
            ).where(
                IndicatorValue.indicator_id.in_(ids),
                IndicatorValue.disaggregation != text("'{}'::jsonb"),
            )
        )
    ).all()
    splits: dict[UUID, list[tuple[str, str, Decimal]]] = defaultdict(list)
    for indicator_id, dims, value in split_rows:
        if isinstance(dims, dict) and len(dims) == 1:
            ((dimension, category),) = dims.items()
            splits[indicator_id].append((str(dimension), str(category), value))

    out: list[CommonIndicator] = []
    for (code, _), group in sorted(groups.items()):
        # Ordre stable (code du projet) : l'unité commune est celle du premier projet.
        members = sorted(group, key=lambda m: by_id[m[0].project_id].code)
        first = members[0][0]
        unit = first.unit
        kinds = {i.aggregation for i, _ in members}
        mode: Literal["sum", "pooled", "none"] = (
            "sum"
            if kinds == {Aggregation.SUM}
            else "pooled"
            if kinds == {Aggregation.PERCENT}
            else "none"
        )
        shares: list[CommonMember] = []
        for indicator, progress in sorted(members, key=lambda m: by_id[m[0].project_id].code):
            f = units.factor(indicator.unit, unit) if mode == "sum" else Decimal(1)
            achieved = progress.achieved * f if progress.achieved is not None else None
            target = indicator.target * f if indicator.target is not None else None
            shares.append(
                CommonMember(
                    project_id=indicator.project_id,
                    project_code=by_id[indicator.project_id].code,
                    indicator_id=indicator.id,
                    unit=indicator.unit,
                    target=target,
                    achieved=achieved,
                    achievement_rate=progress.achievement_rate,
                    status=progress.status,
                )
            )
        target = achieved = None
        breakdown: list[CommonBreakdown] = []
        if mode == "sum":
            targets = [s.target for s in shares if s.target is not None]
            target = sum(targets, Decimal(0)) if len(targets) == len(shares) else None
            achieved = sum((s.achieved or Decimal(0) for s in shares), Decimal(0))
            totals: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
            labels: dict[tuple[str, str], tuple[str, str]] = {}
            for indicator, _ in members:
                f = units.factor(indicator.unit, unit)
                for dimension, category, value in splits.get(indicator.id, []):
                    key = (units.normalize(dimension), units.normalize(category))
                    labels.setdefault(key, (dimension, category))
                    totals[key] += value * f
            breakdown = [
                CommonBreakdown(dimension=labels[k][0], category=labels[k][1], value=v)
                for k, v in sorted(totals.items())
            ]
        elif mode == "pooled":
            num = sum(
                (ratios.get(i.id, (None, None))[0] or Decimal(0) for i, _ in members), Decimal(0)
            )
            den = sum(
                (ratios.get(i.id, (None, None))[1] or Decimal(0) for i, _ in members), Decimal(0)
            )
            achieved = (num / den * 100).quantize(Decimal("0.01")) if den else None
            targets = [s.target for s in shares if s.target is not None]
            target = (
                (sum(targets, Decimal(0)) / len(targets)).quantize(Decimal("0.01"))
                if targets
                else None
            )
        out.append(
            CommonIndicator(
                common_code=code,
                # Intitulé de la bibliothèque quand le code en vient, sinon celui du 1er projet.
                name=library.BY_CODE[code].name if code in library.BY_CODE else first.name,
                unit=unit,
                projects=sorted({s.project_code for s in shares}),
                target=target,
                achieved=achieved,
                achievement_rate=_rate(achieved, target),
                additive=mode != "none",
                mode=mode,
                converted=any(units.normalize(i.unit) != units.normalize(unit) for i, _ in members),
                members=shares,
                breakdown=breakdown,
            )
        )
    return out


async def unique_people(
    session: AsyncSession, organization_id: UUID, projects: list[Project], filters: Filters
) -> tuple[int, int]:
    """Codes distincts des listes de présence retenues par les filtres, et nombre de lignes."""
    if not projects:
        return 0, 0
    by_id = {p.id: p for p in projects}
    month = func.date_trunc("month", ActivityExecution.start_date).cast(Date)
    query = (
        select(
            Attendance.participant_code,
            Attendance.project_id,
            Attendance.category,
            Attendance.with_disability,
            month.label("month"),
            func.trim(ActivityExecution.location).label("location"),
            func.count().label("n"),
        )
        .join(ActivityExecution, ActivityExecution.id == Attendance.execution_id)
        .where(Attendance.organization_id == organization_id, Attendance.project_id.in_(by_id))
        .group_by(
            Attendance.participant_code,
            Attendance.project_id,
            Attendance.category,
            Attendance.with_disability,
            month,
            func.trim(ActivityExecution.location),
        )
    )
    codes: set[str] = set()
    lines = 0
    for row in await session.execute(query):
        if not filters.in_period(row.month) or not place_matches(
            row.location, by_id[row.project_id], filters
        ):
            continue
        if filters.beneficiary == "with_disability" and not row.with_disability:
            continue
        if filters.beneficiary not in (None, "with_disability") and (
            row.category != filters.beneficiary
        ):
            continue
        codes.add(row.participant_code)
        lines += row.n
    return len(codes), lines


async def map_points(
    session: AsyncSession, organization_id: UUID, projects: list[Project], filters: Filters
) -> list[MapPoint]:
    if not projects:
        return []
    by_id = {p.id: p for p in projects}
    points: dict[tuple[str, float, float], MapPoint] = {}

    def add(kind: str, lat: float, lon: float, count: int, label: str) -> None:
        key = (kind, round(lat, GRID), round(lon, GRID))
        point = points.get(key)
        if point is None:
            points[key] = MapPoint(
                latitude=key[1],
                longitude=key[2],
                kind=kind,
                count=count,
                label=label,
            )
        else:
            point.count += count
            if label and label not in point.label.split(" · ") and len(point.label) < 120:
                point.label = f"{point.label} · {label}" if point.label else label

    month = func.date_trunc("month", ActivityExecution.start_date).cast(Date)
    lat = func.round(ActivityExecution.latitude, GRID)
    lon = func.round(ActivityExecution.longitude, GRID)
    runs = (
        select(
            ActivityExecution.project_id,
            month.label("month"),
            func.trim(ActivityExecution.location).label("location"),
            lat.label("lat"),
            lon.label("lon"),
            func.count().label("n"),
        )
        .where(
            ActivityExecution.organization_id == organization_id,
            ActivityExecution.project_id.in_(by_id),
            ActivityExecution.latitude.is_not(None),
            ActivityExecution.longitude.is_not(None),
        )
        .group_by(
            ActivityExecution.project_id, month, func.trim(ActivityExecution.location), lat, lon
        )
    )
    if filters.beneficiary:
        runs = runs.where(ActivityExecution.participants[filters.beneficiary].as_integer() > 0)
    for row in await session.execute(runs):
        if filters.in_period(row.month) and place_matches(
            row.location, by_id[row.project_id], filters
        ):
            add("execution", float(row.lat), float(row.lon), row.n, row.location)

    # Réponses aux formulaires (hors réponses rejetées) ; pas de filtre de bénéficiaires.
    if not filters.beneficiary:
        day = func.date_trunc("month", FormSubmission.collected_at).cast(Date)
        rlat = func.round(func.cast(FormSubmission.latitude, ActivityExecution.latitude.type), GRID)
        rlon = func.round(
            func.cast(FormSubmission.longitude, ActivityExecution.longitude.type), GRID
        )
        answers = (
            select(
                FormSubmission.project_id,
                day.label("month"),
                func.trim(FormSubmission.location).label("location"),
                rlat.label("lat"),
                rlon.label("lon"),
                func.count().label("n"),
            )
            .where(
                FormSubmission.organization_id == organization_id,
                FormSubmission.project_id.in_(by_id),
                FormSubmission.latitude.is_not(None),
                FormSubmission.longitude.is_not(None),
                FormSubmission.review_status != "rejected",
            )
            .group_by(
                FormSubmission.project_id, day, func.trim(FormSubmission.location), rlat, rlon
            )
        )
        for row in await session.execute(answers):
            if filters.in_period(row.month) and place_matches(
                row.location, by_id[row.project_id], filters
            ):
                add("response", float(row.lat), float(row.lon), row.n, row.location)
    return sorted(points.values(), key=lambda p: -p.count)[:POINTS_MAX]


async def enrich(
    session: AsyncSession,
    board: OrgDashboard,
    organization_id: UUID,
    projects: list[Project],
    filters: Filters,
) -> OrgDashboard:
    board.indicators, board.late_indicators, board.common_indicators = await indicators_block(
        session, projects
    )
    unique, lines = await unique_people(session, organization_id, projects, filters)
    board.listed_participations = lines
    if lines:
        board.unique_people = unique
        if (filters.location or filters.beneficiary) and _hidden(unique):
            board.unique_people, board.unique_masked = 0, True
    board.points = await map_points(session, organization_id, projects, filters)
    return board


def workbook(board: OrgDashboard, organization: str, filters: Filters, language: str) -> bytes:
    """Export Excel du tableau de bord affiché, avec ses filtres. Les effectifs masqués restent
    masqués (cellule « < 5 »)."""
    from io import BytesIO

    from openpyxl import Workbook
    from openpyxl.styles import Font

    from app.i18n import tr

    def say(text: str) -> str:
        return tr(text, language)

    hidden = "< 5"
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = say("Synthèse")
    ws.append([organization])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([say("Tableau de bord de l'organisation")])
    code = next((p.code for p in board.options.projects if p.id == filters.project_id), "")
    for label, value in (
        (say("Année"), filters.year or say("Toutes")),
        (say("Mois"), filters.month or say("Tous")),
        (say("Zone"), filters.zone or say("Toutes")),
        (say("Lieu"), filters.location or say("Tous")),
        (say("Projet"), code or say("Tous")),
        (say("Bénéficiaires"), filters.beneficiary or say("Tous")),
    ):
        ws.append([label, value])
    ws.append([])
    people = board.people
    figures: list[tuple[str, object]] = [
        (say("Projets"), board.projects),
        (say("Projets actifs"), board.active_projects),
        (say("Activités réalisées"), board.executions),
        (say("Activités terminées"), board.completed_executions),
        (say("Participations"), hidden if "total" in people.masked else people.total),
        (
            say("Personnes uniques (listes de présence)"),
            hidden if board.unique_masked else board.unique_people,
        ),
    ]
    for category, label in (
        ("women", "Femmes"),
        ("men", "Hommes"),
        ("girls", "Filles"),
        ("boys", "Garçons"),
        ("with_disability", "Personnes handicapées"),
    ):
        value = getattr(people, category)
        figures.append((say(label), hidden if category in people.masked else value))
    for spend in board.spending:
        figures.append((f"{say('Dépenses')} ({spend.currency})", float(spend.amount)))
    for name, figure in figures:
        ws.append([name, figure])
    ws.column_dimensions["A"].width = 42

    for title, rows in (
        (say("Par mois"), board.by_month),
        (say("Par lieu"), board.by_location),
        (say("Par zone"), board.by_zone),
        (say("Par projet"), board.by_project),
    ):
        sheet = wb.create_sheet(title[:31])
        sheet.append([title, say("Activités"), say("Participations")])
        for row in rows:
            sheet.append([row.label, row.executions, hidden if row.masked else row.people])
        sheet.column_dimensions["A"].width = 40

    sheet = wb.create_sheet(say("Indicateurs")[:31])
    sheet.append(
        [
            say("Projet"),
            say("Sur la bonne voie"),
            say("À surveiller"),
            say("En retard"),
            say("Pas de valeur"),
            say("Rien d'attendu encore"),
        ]
    )
    for item in board.indicators:
        sheet.append(
            [
                f"{item.code} {item.title}",
                item.on_track,
                item.watch,
                item.late,
                item.no_data,
                item.not_due,
            ]
        )
    sheet.append([])
    sheet.append([say("Indicateurs en retard ou à surveiller")])
    sheet.append(
        [
            say("Projet"),
            "Code",
            say("Indicateur"),
            say("Unité"),
            say("Réalisé"),
            say("Attendu à date"),
            say("Cible finale"),
            say("État"),
        ]
    )
    status = {"late": say("En retard"), "watch": say("À surveiller")}
    for late in board.late_indicators:
        sheet.append(
            [
                late.project_code,
                late.code,
                late.name,
                late.unit,
                float(late.achieved) if late.achieved is not None else None,
                float(late.expected) if late.expected is not None else None,
                float(late.target) if late.target is not None else None,
                status.get(late.status, late.status),
            ]
        )
    sheet.column_dimensions["A"].width = 36
    sheet.column_dimensions["C"].width = 40

    if board.common_indicators:
        sheet = wb.create_sheet(say("Indicateurs communs")[:31])
        sheet.append(
            [
                "Code",
                say("Indicateur"),
                say("Unité"),
                say("Projets"),
                say("Cible"),
                say("Réalisé"),
                say("Taux"),
                say("Calcul"),
            ]
        )
        how = {
            "sum": say("Somme des projets"),
            "pooled": say("Pourcentage recalculé"),
            "none": say("Sans total"),
        }
        for common in board.common_indicators:
            sheet.append(
                [
                    common.common_code,
                    common.name,
                    common.unit,
                    ", ".join(common.projects),
                    float(common.target) if common.target is not None else None,
                    float(common.achieved) if common.achieved is not None else None,
                    common.achievement_rate,
                    how[common.mode],
                ]
            )
            # Comparaison des projets, dans l'unité de l'indicateur commun.
            for member in common.members:
                sheet.append(
                    [
                        "",
                        f"  {member.project_code}",
                        common.unit if common.mode == "sum" else member.unit,
                        member.project_code,
                        float(member.target) if member.target is not None else None,
                        float(member.achieved) if member.achieved is not None else None,
                        member.achievement_rate,
                        "",
                    ]
                )
        sheet.column_dimensions["B"].width = 40
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()

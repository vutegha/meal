"""Timesheet mensuel des agents : ce que chaque personne a terminé dans le mois et le temps passé
sur chaque tâche avant sa clôture.

Deux sources, recalculées à chaque lecture (rien n'est stocké) :
- les tâches du projet (onglet « Tâches ») confiées à la personne et terminées dans le mois ;
- les activités du chronogramme dont elle est responsable et terminées dans le mois.

Temps passé, pour chaque ligne :
- la durée, en jours ouvrés (lundi à vendredi), entre le moment où la tâche a été confiée (ou le
  démarrage réel de l'activité, sinon son début prévu) et sa clôture ;
- les heures de travail que la personne a déclarées en terminant la tâche, quand elle l'a fait.
  Rien n'est estimé à sa place : une ligne sans heures déclarées est signalée comme telle.

Les tâches et activités encore ouvertes à la fin du mois sont listées à part.

Cadre (RGPD) : document de suivi du travail, comme le « suivi des engagements » : ni note ni
classement. Chacun voit le sien ; l'administrateur voit ceux de l'espace ; le chef de projet ceux
des membres de ses équipes, limités aux projets de ses équipes.
"""

import calendar
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.documents.render import Layout, RenderedDocument, Section
from app.documents.spreadsheet import save_as_text
from app.i18n import tr
from app.models import (
    LogframeNode,
    Membership,
    NodeLevel,
    Organization,
    Project,
    ProjectTask,
    Role,
    TaskStatus,
    User,
)
from app.services import notifications as notes
from app.services import scoping


@dataclass
class Entry:
    kind: str  # "task" ou "activity"
    project_id: UUID
    project_code: str
    project_title: str
    title: str
    activity_label: str | None
    started_on: date | None
    closed_on: date | None
    due_on: date | None
    working_days: int | None
    hours: float | None
    result: str = ""


@dataclass
class Sheet:
    user_id: UUID
    full_name: str
    role: str
    job_title: str
    closed: list[Entry] = field(default_factory=list)
    still_open: list[Entry] = field(default_factory=list)

    @property
    def hours_declared(self) -> float:
        return round(sum(e.hours or 0 for e in self.closed), 2)

    @property
    def missing_hours(self) -> int:
        return sum(1 for e in self.closed if e.hours is None)

    @property
    def working_days(self) -> int:
        return sum(e.working_days or 0 for e in self.closed)


def month_bounds(month: str) -> tuple[date, date]:
    """« 2026-11 » → (1er novembre, 30 novembre). ValueError si le mois est mal écrit."""
    year, number = (int(part) for part in month.split("-"))
    if not 2000 <= year <= 2100 or not 1 <= number <= 12:
        raise ValueError(month)
    return date(year, number, 1), date(year, number, calendar.monthrange(year, number)[1])


def previous_month(today: date) -> str:
    last = today.replace(day=1) - timedelta(days=1)
    return f"{last.year:04d}-{last.month:02d}"


def working_days(start: date | None, end: date | None) -> int | None:
    """Jours ouvrés (lundi à vendredi) de `start` à `end` inclus ; au moins 1."""
    if end is None:
        return None
    if start is None or start > end:
        start = end
    days = (end - start).days + 1
    weeks, rest = divmod(days, 7)
    count = weeks * 5
    for offset in range(rest):
        if (start + timedelta(days=weeks * 7 + offset)).weekday() < 5:
            count += 1
    return max(count, 1)


def month_working_days(start: date, end: date) -> int:
    return working_days(start, end) or 0


async def visible_people(session: AsyncSession, member: Membership) -> set[UUID]:
    """Soi-même ; tous les membres pour l'administrateur ; pour le chef de projet, les membres
    des équipes de ses projets (tous pour un projet sans équipe définie)."""
    from app.services import commitments

    return await commitments.visible_members(session, member)


async def _project_filter(session: AsyncSession, member: Membership) -> set[UUID] | None:
    """Projets dont la personne peut voir le travail des autres (None : tout l'espace)."""
    if member.role == Role.ADMIN:
        return None
    projects = set(
        await session.scalars(
            select(Project.id).where(Project.organization_id == member.organization_id)
        )
    )
    teams = await notes.project_teams(session, projects)
    allowed = {pid for pid in projects if not teams.get(pid) or member.user_id in teams[pid]}
    limited = await scoping.visible_projects(session, member)
    return allowed if limited is None else allowed & limited


def _day(moment: datetime | None) -> date | None:
    return moment.astimezone(UTC).date() if moment else None


async def build(
    session: AsyncSession,
    member: Membership,
    month: str,
    *,
    user_ids: set[UUID] | None = None,
    project_id: UUID | None = None,
) -> tuple[date, date, list[Sheet]]:
    """Timesheets du mois pour les personnes visibles (filtrées par `user_ids` et `project_id`)."""
    start, end = month_bounds(month)
    org_id = member.organization_id
    people = await visible_people(session, member)
    if user_ids is not None:
        people &= user_ids
    if not people:
        return start, end, []
    others_projects = await _project_filter(session, member)
    since = datetime.combine(start, time.min, tzinfo=UTC)
    until = datetime.combine(end + timedelta(days=1), time.min, tzinfo=UTC)

    def allowed(owner: UUID, pid: UUID) -> bool:
        if project_id is not None and pid != project_id:
            return False
        return owner == member.user_id or others_projects is None or pid in others_projects

    projects = {
        p.id: p
        for p in await session.scalars(select(Project).where(Project.organization_id == org_id))
    }
    closed: dict[UUID, list[Entry]] = defaultdict(list)
    still_open: dict[UUID, list[Entry]] = defaultdict(list)

    # Tâches du projet : confiées à la personne (à défaut, terminées par elle).
    owner = ProjectTask.assignee_id
    tasks = await session.execute(
        select(ProjectTask, LogframeNode.code, LogframeNode.title)
        .outerjoin(LogframeNode, LogframeNode.id == ProjectTask.activity_id)
        .where(
            ProjectTask.organization_id == org_id,
            or_(
                owner.in_(people),
                and_(owner.is_(None), ProjectTask.done_by_id.in_(people)),
            ),
            func.coalesce(ProjectTask.assigned_at, ProjectTask.created_at) < until,
            or_(ProjectTask.done_at.is_(None), ProjectTask.done_at >= since),
        )
        .order_by(ProjectTask.done_at.nulls_last(), ProjectTask.created_at)
    )
    for task, code, activity_title in tasks.all():
        person = task.assignee_id or task.done_by_id
        project = projects.get(task.project_id)
        if person is None or project is None or not allowed(person, project.id):
            continue
        started = _day(task.assigned_at or task.created_at)
        done = _day(task.done_at)
        is_closed = done is not None and done <= end
        entry = Entry(
            kind="task",
            project_id=project.id,
            project_code=project.code,
            project_title=project.title,
            title=task.title,
            activity_label=f"{code} {activity_title}".strip() if activity_title else None,
            started_on=started,
            closed_on=done if is_closed else None,
            due_on=task.due_on,
            working_days=working_days(started, done) if is_closed else None,
            hours=float(task.hours_spent) if is_closed and task.hours_spent is not None else None,
            result=task.result if is_closed else "",
        )
        (closed if is_closed else still_open)[person].append(entry)

    # Activités du chronogramme dont la personne est responsable.
    nodes = await session.scalars(
        select(LogframeNode)
        .where(
            LogframeNode.organization_id == org_id,
            LogframeNode.level.in_((NodeLevel.ACTIVITY, NodeLevel.SUB_ACTIVITY)),
            LogframeNode.responsible_id.in_(people),
            or_(
                and_(
                    LogframeNode.status == TaskStatus.DONE,
                    LogframeNode.actual_end >= start,
                    LogframeNode.actual_end <= end,
                ),
                and_(
                    or_(
                        LogframeNode.status != TaskStatus.DONE,
                        LogframeNode.actual_end > end,
                    ),
                    or_(
                        LogframeNode.actual_start <= end,
                        and_(
                            LogframeNode.actual_start.is_(None),
                            LogframeNode.planned_start <= end,
                            LogframeNode.planned_end >= start,
                        ),
                    ),
                ),
            ),
        )
        .order_by(LogframeNode.actual_end.nulls_last(), LogframeNode.code)
    )
    for node in nodes:
        person = node.responsible_id
        project = projects.get(node.project_id)
        if person is None or project is None or not allowed(person, project.id):
            continue
        started = node.actual_start or node.planned_start
        is_closed = (
            node.status == TaskStatus.DONE
            and node.actual_end is not None
            and start <= node.actual_end <= end
        )
        entry = Entry(
            kind="activity",
            project_id=project.id,
            project_code=project.code,
            project_title=project.title,
            title=f"{node.code} {node.title}".strip(),
            activity_label=None,
            started_on=started,
            closed_on=node.actual_end if is_closed else None,
            due_on=node.planned_end,
            working_days=working_days(started, node.actual_end) if is_closed else None,
            hours=float(node.hours_spent) if is_closed and node.hours_spent is not None else None,
        )
        (closed if is_closed else still_open)[person].append(entry)

    rows = await session.execute(
        select(User.id, User.full_name, Membership.role, Membership.job_title)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.organization_id == org_id, User.id.in_(people))
        .order_by(User.full_name)
    )
    sheets = []
    for user_id, name, role, job_title in rows.all():
        if project_id is not None and not closed[user_id] and not still_open[user_id]:
            continue
        sheets.append(
            Sheet(
                user_id=user_id,
                full_name=name,
                role=role.value,
                job_title=job_title or "",
                closed=sorted(closed[user_id], key=lambda e: (e.closed_on or end, e.title)),
                still_open=sorted(still_open[user_id], key=lambda e: e.started_on or end),
            )
        )
    return start, end, sheets


# --- Exports ------------------------------------------------------------------------------


def _fmt(value: date | None) -> str:
    return value.strftime("%d/%m/%Y") if value else "—"


def _hours(value: float | None, language: str) -> str:
    if value is None:
        return tr("non déclarées", language)
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text.replace(".", ",") if language == "fr" else text


def _month_label(start: date, language: str) -> str:
    names_fr = [
        "janvier",
        "février",
        "mars",
        "avril",
        "mai",
        "juin",
        "juillet",
        "août",
        "septembre",
        "octobre",
        "novembre",
        "décembre",
    ]
    names_en = [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ]
    names = names_en if language == "en" else names_fr
    return f"{names[start.month - 1]} {start.year}"


def _function(sheet: Sheet, language: str) -> str:
    """Fonction de la personne dans l'organisation, à défaut son rôle dans Trasséo."""
    if sheet.job_title:
        return sheet.job_title
    from app.api.organizations import ROLE_LABELS

    return tr(ROLE_LABELS[Role(sheet.role)], language)


def _colon(language: str) -> str:
    return ": " if language == "en" else " : "


def _kind(entry: Entry, language: str) -> str:
    return tr("Activité" if entry.kind == "activity" else "Tâche", language)


def _cell(text: str) -> str:
    """Texte placé dans un tableau Markdown : ni barre verticale ni retour à la ligne."""
    return " ".join(text.replace("|", "/").split()) or "—"


def to_xlsx(
    org: Organization,
    start: date,
    end: date,
    sheets: list[Sheet],
    language: str,
    project: Project | None = None,
) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    bold = Font(bold=True)
    head_fill = PatternFill("solid", fgColor="EEF4F3")
    wb = Workbook()
    summary = wb.active
    assert summary is not None
    summary.title = tr("Synthèse", language)[:31]
    summary.append([tr("Timesheet — {month}", language, month=_month_label(start, language))])
    summary["A1"].font = Font(bold=True, size=14)
    summary.append([org.name])
    summary.append(
        [
            tr(
                "Jours ouvrés du mois : {days}",
                language,
                days=month_working_days(start, end),
            )
        ]
    )
    summary.append([])
    header = [
        tr("Agent", language),
        tr("Fonction", language),
        tr("Tâches et activités terminées", language),
        tr("Heures déclarées", language),
        tr("Lignes sans heures déclarées", language),
        tr("Encore ouvertes en fin de mois", language),
    ]
    summary.append(header)
    for cell in summary[summary.max_row]:
        cell.font = bold
        cell.fill = head_fill
    for sheet in sheets:
        summary.append(
            [
                sheet.full_name,
                _function(sheet, language),
                len(sheet.closed),
                sheet.hours_declared,
                sheet.missing_hours,
                len(sheet.still_open),
            ]
        )
    for column, width in zip("ABCDEF", (28, 24, 18, 16, 18, 18), strict=True):
        summary.column_dimensions[column].width = width

    used: set[str] = {summary.title}
    for sheet in sheets:
        title = "".join(c for c in sheet.full_name if c not in "[]:*?/\\")[:28] or "Agent"
        base, n = title, 2
        while title in used:
            title = f"{base[:26]} {n}"
            n += 1
        used.add(title)
        ws = wb.create_sheet(title)
        ws.append([tr("Timesheet — {month}", language, month=_month_label(start, language))])
        ws["A1"].font = Font(bold=True, size=14)
        ws.append([tr("Agent", language), sheet.full_name])
        ws.append([tr("Fonction", language), _function(sheet, language)])
        ws.append([tr("Organisation", language), org.name])
        ws.append([tr("Projet", language), _projects_label(sheet, project)])
        ws.append([tr("Période cumulée", language), f"{_fmt(start)} – {_fmt(end)}"])
        ws.append([])
        ws.append([tr("Tâches et activités terminées dans le mois", language)])
        ws.cell(ws.max_row, 1).font = bold
        ws.append(
            [
                tr("Projet", language),
                tr("Type", language),
                tr("Tâche ou activité", language),
                tr("Activité liée", language),
                tr("Confiée ou démarrée le", language),
                tr("Clôturée le", language),
                tr("Durée (jours ouvrés)", language),
                tr("Heures déclarées", language),
                tr("Résultat atteint", language),
            ]
        )
        for cell in ws[ws.max_row]:
            cell.font = bold
            cell.fill = head_fill
        for e in sheet.closed:
            ws.append(
                [
                    e.project_code or e.project_title,
                    _kind(e, language),
                    e.title,
                    e.activity_label or "",
                    e.started_on,
                    e.closed_on,
                    e.working_days,
                    e.hours if e.hours is not None else tr("non déclarées", language),
                    e.result,
                ]
            )
            for col in (5, 6):
                ws.cell(ws.max_row, col).number_format = "DD/MM/YYYY"
            ws.cell(ws.max_row, 9).alignment = Alignment(wrap_text=True, vertical="top")
        ws.append(
            [
                tr("Total", language),
                "",
                tr("{count} ligne(s)", language, count=len(sheet.closed)),
                "",
                "",
                "",
                sheet.working_days,
                sheet.hours_declared,
                "",
            ]
        )
        for cell in ws[ws.max_row]:
            cell.font = bold
        if sheet.still_open:
            ws.append([])
            ws.append([tr("Encore ouvertes au {date}", language, date=_fmt(end))])
            ws.cell(ws.max_row, 1).font = bold
            ws.append(
                [
                    tr("Projet", language),
                    tr("Type", language),
                    tr("Tâche ou activité", language),
                    tr("Activité liée", language),
                    tr("Confiée ou démarrée le", language),
                    tr("Échéance", language),
                ]
            )
            for cell in ws[ws.max_row]:
                cell.font = bold
                cell.fill = head_fill
            for e in sheet.still_open:
                ws.append(
                    [
                        e.project_code or e.project_title,
                        _kind(e, language),
                        e.title,
                        e.activity_label or "",
                        e.started_on,
                        e.due_on,
                    ]
                )
                for col in (5, 6):
                    ws.cell(ws.max_row, col).number_format = "DD/MM/YYYY"
        ws.append([])
        ws.append(
            [tr("Signature de l'agent", language), "", "", tr("Visa du superviseur", language)]
        )
        ws.append([tr("Nom", language), sheet.full_name, "", tr("Nom", language)])
        ws.append([tr("Date", language), "", "", tr("Date", language)])
        for column, width in zip("ABCDEFGHI", (14, 10, 40, 28, 14, 14, 12, 12, 50), strict=True):
            ws.column_dimensions[column].width = width
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.sheet_properties.pageSetUpPr.fitToPage = True
    summary.page_setup.orientation = "landscape"
    return save_as_text(wb)


# Au-delà, la bande de logos dépasserait la largeur de la page.
MAX_PDF_LOGOS = 7


def _projects_label(sheet: Sheet, project: Project | None) -> str:
    if project is not None:
        return f"{project.code} — {project.title}" if project.code else project.title
    seen: dict[UUID, str] = {}
    for e in [*sheet.closed, *sheet.still_open]:
        seen.setdefault(
            e.project_id,
            f"{e.project_code} — {e.project_title}" if e.project_code else e.project_title,
        )
    return " ; ".join(seen.values()) or "—"


def to_document(
    org: Organization,
    start: date,
    end: date,
    sheet: Sheet,
    language: str,
    project: Project | None = None,
    logos: list[bytes] | None = None,
) -> RenderedDocument:
    """Timesheet d'une personne : en-tête (organisation, projet, période cumulée), tableau des
    tâches terminées avec le temps passé, tâches encore ouvertes, puis signatures."""
    total = tr(
        "{count} tâche(s) ou activité(s) terminée(s), {hours} heure(s) déclarée(s), "
        "{days} jour(s) ouvré(s) de durée cumulée.",
        language,
        count=len(sheet.closed),
        hours=_hours(sheet.hours_declared, language),
        days=sheet.working_days,
    )
    lines: list[str] = []
    if sheet.closed:
        labels = (
            ("Tâche ou activité", "Période", "Jours ouvrés", "Heures", "Résultat atteint")
            if project is not None
            else (
                "Projet",
                "Tâche ou activité",
                "Période",
                "Jours ouvrés",
                "Heures",
                "Résultat atteint",
            )
        )
        lines.append("| " + " | ".join(tr(label, language) for label in labels) + " |")
        lines.append("|" + "---|" * len(labels))
        for e in sheet.closed:
            title = f"{_kind(e, language)}{_colon(language)}{e.title}"
            if e.activity_label:
                title += f" ({e.activity_label})"
            cells = [
                _cell(title),
                f"{_fmt(e.started_on)} – {_fmt(e.closed_on)}",
                str(e.working_days),
                _hours(e.hours, language),
                _cell(e.result),
            ]
            if project is None:
                cells.insert(0, _cell(e.project_code or e.project_title))
            lines.append("| " + " | ".join(cells) + " |")
        footer = [
            f"**{tr('Total cumulé', language)}**",
            "",
            f"**{sheet.working_days}**",
            f"**{_hours(sheet.hours_declared, language)}**",
            "",
        ]
        if project is None:
            footer.insert(1, "")
        lines.append("| " + " | ".join(footer) + " |")
        if sheet.missing_hours:
            lines += [
                "",
                tr(
                    "{count} ligne(s) sans heures déclarées : la durée en jours ouvrés est "
                    "indiquée, les heures restent à compléter par l'agent.",
                    language,
                    count=sheet.missing_hours,
                ),
            ]
    else:
        lines.append(tr("Aucune tâche terminée ce mois-ci.", language))
    sections = [
        Section(
            title=tr("Tâches et activités terminées dans le mois", language),
            content="\n".join(lines),
        )
    ]
    if sheet.still_open:
        items = []
        for e in sheet.still_open:
            due = tr(" — échéance {date}", language, date=_fmt(e.due_on)) if e.due_on else ""
            where = "" if project is not None else f"{_cell(e.project_code or e.project_title)} · "
            items.append(
                f"- {where}{_kind(e, language)}{_colon(language)}{_cell(e.title)} "
                f"({tr('depuis le {date}', language, date=_fmt(e.started_on))}{due})"
            )
        sections.append(
            Section(
                title=tr("Encore ouvertes au {date}", language, date=_fmt(end)),
                content="\n".join(items),
            )
        )
    blank = "_" * 34
    c = _colon(language)
    sections.append(
        Section(
            title=tr("Signatures", language),
            content="\n".join(
                [
                    tr(
                        "Je certifie que ce timesheet reflète le travail réalisé pendant la "
                        "période.",
                        language,
                    ),
                    "",
                    f"| {tr('Agent', language)} | {tr('Superviseur', language)} |",
                    "|---|---|",
                    f"| {tr('Nom', language)}{c}**{_cell(sheet.full_name)}** "
                    f"| {tr('Nom', language)}{c}{blank} |",
                    f"| {tr('Date', language)}{c}{blank} | {tr('Date', language)}{c}{blank} |",
                    f"| {tr('Signature', language)}{c}{blank} "
                    f"| {tr('Signature et visa', language)}{c}{blank} |",
                ]
            ),
        )
    )
    return RenderedDocument(
        title=tr("Timesheet — {month}", language, month=_month_label(start, language)),
        subtitle=sheet.full_name,
        meta=[
            (tr("Organisation", language), org.name),
            (tr("Projet", language), _projects_label(sheet, project)),
            (tr("Agent", language), sheet.full_name),
            (tr("Fonction", language), _function(sheet, language)),
            (
                tr("Période cumulée", language),
                tr(
                    "du {start} au {end} ({days} jours ouvrés)",
                    language,
                    start=_fmt(start),
                    end=_fmt(end),
                    days=month_working_days(start, end),
                ),
            ),
            (tr("Total cumulé", language), total),
        ],
        sections=sections,
        layout=Layout(header=org.name, footer=f"Trasséo · {sheet.full_name}"),
        logos=logos or [],
        landscape=True,
    )


def to_pdf(
    org: Organization,
    start: date,
    end: date,
    sheets: list[Sheet],
    language: str,
    project: Project | None = None,
    org_logo: bytes | None = None,
    project_logos: dict[UUID, list[bytes]] | None = None,
) -> bytes:
    """Un timesheet par agent, chacun commençant sur sa propre page et finissant par les
    signatures."""
    import pymupdf

    from app.documents.render import to_pdf as render_pdf

    if not sheets:
        empty = RenderedDocument(
            title=tr("Timesheet — {month}", language, month=_month_label(start, language)),
            subtitle=org.name,
            meta=[(tr("Période cumulée", language), f"{_fmt(start)} – {_fmt(end)}")],
            sections=[
                Section(
                    title=tr("Aucune donnée", language),
                    content=tr("Aucune tâche terminée ce mois-ci.", language),
                )
            ],
            layout=Layout(header=org.name, footer="Trasséo"),
            landscape=True,
        )
        return render_pdf(empty)
    merged = pymupdf.open()  # type: ignore[no-untyped-call]
    for sheet in sheets:
        # Logo de l'organisation, puis ceux du bailleur et des partenaires des projets concernés.
        logos = [org_logo] if org_logo else []
        if project_logos:
            projects = (
                [project.id]
                if project is not None
                else list(dict.fromkeys(e.project_id for e in [*sheet.closed, *sheet.still_open]))
            )
            for pid in projects:
                for image in project_logos.get(pid, []):
                    if image not in logos:
                        logos.append(image)
        part = pymupdf.open(  # type: ignore[no-untyped-call]
            stream=render_pdf(
                to_document(org, start, end, sheet, language, project, logos[:MAX_PDF_LOGOS])
            ),
            filetype="pdf",
        )
        merged.insert_pdf(part)  # type: ignore[no-untyped-call]
    return bytes(merged.tobytes(garbage=3, deflate=True))  # type: ignore[no-untyped-call]

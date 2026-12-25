"""« Ma journée » : ce que Trasséo propose à une personne de faire, calculé par des règles à partir
des données des projets (sans appel au modèle, donc sans crédit).

Chaque proposition porte une clé stable (type:élément:échéance) : la personne peut la reporter
d'une semaine ; une proposition faite disparaît d'elle-même puisque la règle ne s'applique plus.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    DaySnooze,
    FeedbackEntry,
    Indicator,
    LogframeNode,
    Membership,
    NarrativeReport,
    NodeLevel,
    PeriodicReport,
    Project,
    ProjectStatus,
    ReportStatus,
    TaskStatus,
    TermsOfReference,
    TorStatus,
)
from app.services import expected_documents, occurrences
from app.services import feedback as fb
from app.services import notifications as notes

# Une activité à démarrer apparaît N jours avant son début.
START_AHEAD_DAYS = 7
# Une activité en cours apparaît N jours avant sa fin prévue.
FINISH_AHEAD_DAYS = 7
# Un retour à traiter apparaît N jours avant son échéance.
FEEDBACK_AHEAD_DAYS = 3
# Une activité sans responsable apparaît aux chefs de projet N jours avant son début.
ASSIGN_AHEAD_DAYS = 14
SNOOZE_DAYS = 7

# Restent affichées jusqu'à ce que ce soit fait : elles ne se reportent pas.
PERMANENT = {"activity_documents"}

ORDER = {"overdue": 0, "today": 1, "soon": 2}


@dataclass
class Item:
    key: str
    kind: str
    urgency: str
    project: Project
    tab: str
    label: str
    due: date | None
    entity_id: UUID | None = None
    # activity_documents : documents qui manquent, et activité concernée.
    missing: list[str] = field(default_factory=list)
    activity_id: UUID | None = None

    def out(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "kind": self.kind,
            "urgency": self.urgency,
            "project_id": self.project.id,
            "project_code": self.project.code,
            "project_title": self.project.title,
            "tab": self.tab,
            "label": self.label,
            "due": self.due,
            "entity_id": self.entity_id,
            "missing": self.missing,
            "activity_id": self.activity_id,
            "can_snooze": self.kind not in PERMANENT,
        }


def _urgency(due: date, today: date) -> str:
    return "overdue" if due < today else "today" if due == today else "soon"


def _label(code: str, title: str) -> str:
    return f"{code} {title}".strip() if code else title


async def projects_of(
    session: AsyncSession, organization_id: UUID, user_id: UUID
) -> tuple[dict[UUID, Project], set[UUID]]:
    """Projets en cours de l'organisation, et ceux dont la personne fait partie de l'équipe (ou
    sans équipe définie)."""
    projects = {
        p.id: p
        for p in await session.scalars(
            select(Project).where(
                Project.organization_id == organization_id,
                Project.status != ProjectStatus.CLOSED,
                Project.archived_at.is_(None),
            )
        )
    }
    teams = await notes.project_teams(session, projects)
    mine = {pid for pid in projects if not teams.get(pid) or user_id in teams[pid]}
    return projects, mine


async def _activities(
    session: AsyncSession,
    projects: dict[UUID, Project],
    mine: set[UUID],
    user_id: UUID,
    manager: bool,
    today: date,
) -> list[Item]:
    if not projects:
        return []
    nodes = list(
        await session.scalars(
            select(LogframeNode).where(
                LogframeNode.project_id.in_(projects),
                LogframeNode.level.in_((NodeLevel.ACTIVITY, NodeLevel.SUB_ACTIVITY)),
                LogframeNode.status != TaskStatus.DONE,
            )
        )
    )
    items: list[Item] = []
    for node in nodes:
        project = projects[node.project_id]
        label = _label(node.code, node.title)
        start, end = occurrences.current_or_next(node, today) or (None, None)
        if node.responsible_id == user_id:
            if end and end < today:
                items.append(
                    Item(
                        f"activity_overdue:{node.id}:{end}",
                        "activity_overdue",
                        "overdue",
                        project,
                        "schedule",
                        label,
                        end,
                        node.id,
                    )
                )
            elif (
                (node.status == TaskStatus.TODO or occurrences.repeated(node))
                and start
                and start <= today + timedelta(days=START_AHEAD_DAYS)
            ):
                items.append(
                    Item(
                        f"activity_start:{node.id}:{start}",
                        "activity_start",
                        _urgency(start, today),
                        project,
                        "schedule",
                        label,
                        start,
                        node.id,
                    )
                )
            elif (
                node.status == TaskStatus.IN_PROGRESS
                and end
                and end <= today + timedelta(days=FINISH_AHEAD_DAYS)
            ):
                items.append(
                    Item(
                        f"activity_finish:{node.id}:{end}",
                        "activity_finish",
                        _urgency(end, today),
                        project,
                        "schedule",
                        label,
                        end,
                        node.id,
                    )
                )
        elif (
            manager
            and node.responsible_id is None
            and project.id in mine
            and start
            and today <= start <= today + timedelta(days=ASSIGN_AHEAD_DAYS)
        ):
            items.append(
                Item(
                    f"assign_responsible:{node.id}:{start}",
                    "assign_responsible",
                    "soon",
                    project,
                    "schedule",
                    label,
                    start,
                    node.id,
                )
            )
    return items


async def _documents(
    session: AsyncSession, projects: dict[UUID, Project], user_id: UUID
) -> list[Item]:
    """Activités réalisées dont le rapport ou un autre document manque encore."""
    return [
        Item(
            f"activity_documents:{(i.execution or i.activity).id}",
            "activity_documents",
            "today",
            projects[i.activity.project_id],
            "execution",
            i.label,
            i.done_on,
            i.execution.id if i.execution else None,
            [str(key) for key in i.missing],
            i.activity.id,
        )
        for i in await expected_documents.pending(session, projects, user_id)
    ]


async def _indicators(
    session: AsyncSession, projects: dict[UUID, Project], user_id: UUID, today: date
) -> list[Item]:
    if not projects:
        return []
    indicators = list(
        await session.scalars(
            select(Indicator).where(
                Indicator.project_id.in_(projects), Indicator.owner_id == user_id
            )
        )
    )
    return [
        Item(
            f"indicator_value:{indicator.id}:{end}",
            "indicator_value",
            "overdue",
            projects[indicator.project_id],
            "indicators",
            _label(indicator.code, indicator.name),
            end,
            indicator.id,
        )
        for indicator, _start, end in await notes.due_indicator_periods(session, indicators, today)
    ]


async def _feedback(
    session: AsyncSession, projects: dict[UUID, Project], user_id: UUID, today: date
) -> list[Item]:
    if not projects:
        return []
    entries = await session.scalars(
        select(FeedbackEntry).where(
            FeedbackEntry.project_id.in_(projects),
            FeedbackEntry.assigned_to == user_id,
            FeedbackEntry.status.not_in(fb.ANSWERED),
            FeedbackEntry.anonymized_at.is_(None),
        )
    )
    items = []
    for entry in entries:
        due = fb.due_on(entry)
        if due > today + timedelta(days=FEEDBACK_AHEAD_DAYS):
            continue
        # Jamais le texte d'une plainte : sa référence seulement.
        items.append(
            Item(
                f"feedback_answer:{entry.id}:{due}",
                "feedback_answer",
                _urgency(due, today),
                projects[entry.project_id],
                "feedback",
                entry.reference,
                due,
                entry.id,
            )
        )
    return items


async def _reviews(
    session: AsyncSession, projects: dict[UUID, Project], mine: set[UUID], user_id: UUID
) -> list[Item]:
    if not mine:
        return []
    items: list[Item] = []
    for kind, model, submitted, tab in (
        ("review_tor", TermsOfReference, TorStatus.SUBMITTED, "tor"),
        ("review_report", NarrativeReport, ReportStatus.SUBMITTED, "execution"),
        ("review_periodic", PeriodicReport, ReportStatus.SUBMITTED, "reports"),
    ):
        docs = await session.scalars(
            select(model).where(model.project_id.in_(mine), model.status == submitted)
        )
        doc: Any
        for doc in docs:
            if doc.submitted_by == user_id:
                continue
            submitted_on = doc.submitted_at.date() if doc.submitted_at else None
            items.append(
                Item(
                    f"{kind}:{doc.id}:v{doc.version}",
                    kind,
                    "today",
                    projects[doc.project_id],
                    tab,
                    doc.title,
                    submitted_on,
                    doc.id,
                )
            )
    return items


async def _periodic(
    session: AsyncSession, projects: dict[UUID, Project], mine: set[UUID], today: date
) -> list[Item]:
    start, end = notes.previous_quarter(today)
    if not notes.QUARTER_GRACE_DAYS <= (today - end).days <= notes.QUARTER_REMINDER_DAYS:
        return []
    concerned = [
        p
        for p in (projects[pid] for pid in mine)
        if (p.start_date is None or p.start_date <= end)
        and (p.end_date is None or p.end_date >= start)
    ]
    if not concerned:
        return []
    covered = set(
        await session.scalars(
            select(PeriodicReport.project_id).where(
                PeriodicReport.project_id.in_([p.id for p in concerned]),
                PeriodicReport.period_end >= start,
                PeriodicReport.period_start <= end,
            )
        )
    )
    return [
        Item(
            f"periodic_report:{project.id}:{end}",
            "periodic_report",
            "soon",
            project,
            "reports",
            f"{start.isoformat()} – {end.isoformat()}",
            end,
        )
        for project in concerned
        if project.id not in covered
    ]


async def build(
    session: AsyncSession, membership: Membership, today: date | None = None
) -> tuple[list[dict[str, Any]], int]:
    """Propositions du jour pour cette personne, les plus pressantes d'abord, et le nombre de
    propositions reportées."""
    today = today or date.today()
    org_id, user_id, role = membership.organization_id, membership.user_id, membership.role
    projects, mine = await projects_of(session, org_id, user_id)
    manager = role in notes.MANAGERS
    items = await _activities(session, projects, mine, user_id, manager, today)
    items += await _documents(session, projects, user_id)
    items += await _indicators(session, projects, user_id, today)
    items += await _feedback(session, projects, user_id, today)
    if manager:
        items += await _reviews(session, projects, mine, user_id)
    if role in notes.PLANNERS:
        items += await _periodic(session, projects, mine, today)
    snoozed = set(
        await session.scalars(
            select(DaySnooze.item_key).where(
                DaySnooze.organization_id == org_id,
                DaySnooze.user_id == user_id,
                DaySnooze.until > today,
            )
        )
    )
    shown = [i for i in items if i.kind in PERMANENT or i.key not in snoozed]
    shown.sort(key=lambda i: (ORDER[i.urgency], i.due or today, i.project.code, i.label))
    return [i.out() for i in shown], len(items) - len(shown)

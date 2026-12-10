"""Planning par e-mail des membres d'une organisation (sans IA, règles simples).

- `send_assignments` : juste après « Planifier et attribuer avec Trasséo » (ou l'attribution
  automatique du jour), chaque personne désignée reçoit la liste de ses activités dans le projet,
  avec leurs dates. Les notifications « activité attribuée » correspondantes sont marquées comme
  envoyées : pas de second e-mail pour la même chose.
- `send_period` : le lundi, le planning de la semaine ; le 1er du mois, celui du mois. Activités
  dont la personne est responsable, pas terminées, prévues sur la période, plus celles en retard.

Seules les personnes actives, membres non suspendus, dont l'adresse est confirmée et qui n'ont pas
décoché « Planning par e-mail » dans Mon compte reçoivent ces messages.
"""

import calendar
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.i18n import normalize, tr
from app.models import (
    LogframeNode,
    Membership,
    Notification,
    Organization,
    Project,
    ProjectStatus,
    TaskStatus,
    User,
)
from app.services import mailer
from app.services.projects import ACTIVITY_LEVELS


@dataclass(frozen=True)
class Line:
    project: str
    code: str
    title: str
    start: date | None
    end: date | None
    status: TaskStatus


def _day(value: date | None, language: str) -> str:
    if value is None:
        return "?"
    return value.strftime("%d/%m/%Y") if language == "fr" else value.isoformat()


def _line(item: Line, language: str) -> str:
    label = f"{item.code} {item.title}".strip()
    when = (
        tr(
            "du {start} au {end}",
            language,
            start=_day(item.start, language),
            end=_day(item.end, language),
        )
        if item.start or item.end
        else tr("dates à fixer", language)
    )
    state = tr(" (en cours)", language) if item.status == TaskStatus.IN_PROGRESS else ""
    return f"- [{item.project}] {label} : {when}{state}"


def week_of(today: date) -> tuple[date, date]:
    start = today - timedelta(days=today.weekday())
    return start, start + timedelta(days=6)


def month_of(today: date) -> tuple[date, date]:
    last = calendar.monthrange(today.year, today.month)[1]
    return today.replace(day=1), today.replace(day=last)


def _can_receive(user: User) -> bool:
    return user.is_active and user.email_planning and user.email_verified_at is not None


def _link(org_id: UUID) -> str:
    return f"{get_settings().public_url.rstrip('/')}/orgs/{org_id}/ma-journee"


def _footer(language: str, org_id: UUID) -> str:
    return tr(
        "Votre journée et vos activités : {link}\n\nVous recevez ce message parce que le "
        "planning par e-mail est activé dans Mon compte (Notifications).",
        language,
        link=_link(org_id),
    )


async def _active_member(session: AsyncSession, org_id: UUID, user_id: UUID) -> bool:
    return (
        await session.scalar(
            select(Membership.id).where(
                Membership.organization_id == org_id,
                Membership.user_id == user_id,
                Membership.suspended_at.is_(None),
            )
        )
    ) is not None


async def _open_lines(session: AsyncSession, project: Project, user_id: UUID) -> list[Line]:
    rows = await session.scalars(
        select(LogframeNode)
        .where(
            LogframeNode.project_id == project.id,
            LogframeNode.level.in_(ACTIVITY_LEVELS),
            LogframeNode.responsible_id == user_id,
            LogframeNode.status != TaskStatus.DONE,
        )
        .order_by(LogframeNode.planned_start.nulls_last(), LogframeNode.code)
    )
    return [
        Line(project.title, n.code, n.title, n.planned_start, n.planned_end, n.status) for n in rows
    ]


async def send_assignments(
    session: AsyncSession, project: Project, user_ids: Iterable[UUID]
) -> int:
    """Planning proposé par Trasséo et retenu : un e-mail par personne désignée."""
    if not mailer.enabled():
        return 0
    org = await session.get(Organization, project.organization_id)
    if org is None:
        return 0
    profile = await mailer.org_profile(session, org.id)
    app = get_settings().app_name
    sent = 0
    now = datetime.now(UTC)
    for user_id in set(user_ids):
        user = await session.get(User, user_id)
        if user is None or not _can_receive(user):
            continue
        if not await _active_member(session, org.id, user_id):
            continue
        lines = await _open_lines(session, project, user_id)
        if not lines:
            continue
        language = normalize(user.language) or org.default_language or "fr"
        body = "\n\n".join(
            [
                tr(
                    "Bonjour {name},\n\n{app} vous propose un planning pour le projet {project} "
                    "(espace {org}), retenu par l'équipe. Vous êtes responsable de ces "
                    "activités :",
                    language,
                    name=user.full_name,
                    app=app,
                    project=project.title,
                    org=org.name,
                ),
                "\n".join(_line(x, language) for x in lines[:40]),
                tr(
                    "Si une date ou une attribution ne vous convient pas, parlez-en au chef de "
                    "projet.",
                    language,
                ),
                _footer(language, org.id),
            ]
        )
        ok = await mailer.send(
            user.email,
            tr(
                "{app} : vos activités planifiées ({project})",
                language,
                app=app,
                project=project.title,
            ),
            body,
            profile=profile,
        )
        if ok:
            sent += 1
            # Les alertes « activité attribuée » de ce projet sont dites dans ce message.
            pending = await session.scalars(
                select(Notification).where(
                    Notification.user_id == user_id,
                    Notification.project_id == project.id,
                    Notification.kind == "activity_assigned",
                    Notification.emailed_at.is_(None),
                )
            )
            for n in pending:
                n.emailed_at = now
                n.sent_channel = "email"
    await session.flush()
    return sent


async def send_period(session: AsyncSession, kind: str, today: date | None = None) -> int:
    """Planning de la semaine (kind="week") ou du mois (kind="month") pour chaque personne
    responsable d'activités ouvertes, par organisation."""
    if not mailer.enabled():
        return 0
    today = today or datetime.now(UTC).date()
    start, end = week_of(today) if kind == "week" else month_of(today)
    rows = await session.execute(
        select(LogframeNode, Project)
        .join(Project, Project.id == LogframeNode.project_id)
        .where(
            LogframeNode.level.in_(ACTIVITY_LEVELS),
            LogframeNode.responsible_id.is_not(None),
            LogframeNode.status != TaskStatus.DONE,
            Project.status == ProjectStatus.ACTIVE,
            Project.archived_at.is_(None),
            LogframeNode.planned_start.is_not(None),
            LogframeNode.planned_start <= end,
        )
        .order_by(LogframeNode.planned_start, LogframeNode.code)
    )
    groups: dict[tuple[UUID, UUID], dict[str, list[Line]]] = defaultdict(
        lambda: {"period": [], "late": []}
    )
    for node, project in rows.all():
        assert node.responsible_id is not None
        line = Line(
            project.title, node.code, node.title, node.planned_start, node.planned_end, node.status
        )
        key = (node.responsible_id, project.organization_id)
        if node.planned_end is not None and node.planned_end < start:
            groups[key]["late"].append(line)
        else:
            groups[key]["period"].append(line)
    app = get_settings().app_name
    sent = 0
    orgs: dict[UUID, Organization | None] = {}
    profiles: dict[UUID, mailer.Profile | None] = {}
    for (user_id, org_id), parts in groups.items():
        if not parts["period"] and not parts["late"]:
            continue
        user = await session.get(User, user_id)
        if user is None or not _can_receive(user):
            continue
        if not await _active_member(session, org_id, user_id):
            continue
        if org_id not in orgs:
            orgs[org_id] = await session.get(Organization, org_id)
            profiles[org_id] = await mailer.org_profile(session, org_id)
        org = orgs[org_id]
        if org is None or org.suspended_at is not None:
            continue
        language = normalize(user.language) or org.default_language or "fr"
        if kind == "week":
            subject = tr(
                "{app} : votre planning de la semaine du {day} ({org})",
                language,
                app=app,
                day=_day(start, language),
                org=org.name,
            )
            intro = tr(
                "Bonjour {name},\n\n{app} vous propose votre planning de la semaine du {start} "
                "au {end} dans l'espace {org}.",
                language,
                name=user.full_name,
                app=app,
                start=_day(start, language),
                end=_day(end, language),
                org=org.name,
            )
            heading = tr("Cette semaine :", language)
        else:
            subject = tr("{app} : votre planning du mois ({org})", language, app=app, org=org.name)
            intro = tr(
                "Bonjour {name},\n\n{app} vous propose votre planning du mois, du {start} au "
                "{end}, dans l'espace {org}.",
                language,
                name=user.full_name,
                app=app,
                start=_day(start, language),
                end=_day(end, language),
                org=org.name,
            )
            heading = tr("Ce mois-ci :", language)
        blocks = [intro]
        if parts["late"]:
            blocks.append(
                tr("En retard, à terminer :", language)
                + "\n"
                + "\n".join(_line(x, language) for x in parts["late"][:20])
            )
        if parts["period"]:
            blocks.append(
                heading + "\n" + "\n".join(_line(x, language) for x in parts["period"][:40])
            )
        blocks.append(_footer(language, org_id))
        if await mailer.send(user.email, subject, "\n\n".join(blocks), profile=profiles[org_id]):
            sent += 1
    return sent

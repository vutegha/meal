"""Notifications, rappels planifiés et résumé hebdomadaire (sans IA).

- `notify` adresse une notification à des personnes, une seule fois par `dedup_key`.
- `run_reminders` (worker, chaque matin) cherche ce qui demande une action : retour qui
  approche ou dépasse son délai, activité qui commence sans TdR approuvé, activité terminée sans
  exécution saisie, valeur d'indicateur attendue, rapport trimestriel à rendre, TdR ou rapport
  soumis qui attend sa validation.
- `send_alert_emails` envoie sans attendre les alertes (retour sensible, délai dépassé) aux
  personnes qui l'ont accepté : sur WhatsApp (repli SMS) pour qui a donné son numéro et son
  accord, sinon par e-mail (app/services/messaging.py) ; `send_weekly_digest` (lundi) résume le
  reste par e-mail.

Une notification ne contient que des références (codes, intitulés, dates), jamais le texte d'un
retour ni le contact d'une personne : elle peut donc partir par e-mail.
"""

from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.i18n import normalize, tr
from app.models import (
    FeedbackEntry,
    Indicator,
    IndicatorValue,
    LogframeNode,
    Membership,
    NarrativeReport,
    NodeLevel,
    Notification,
    Organization,
    OrgMailSettings,
    PeriodicKind,
    PeriodicReport,
    Project,
    ProjectMember,
    ProjectStatus,
    ReportStatus,
    Role,
    TaskStatus,
    TermsOfReference,
    TorStatus,
    User,
)
from app.services import audit, mailer, messaging, occurrences, sms
from app.services import feedback as fb

# Rappel « à rendre bientôt » d'un retour : la veille et le jour de l'échéance.
FEEDBACK_DUE_SOON_DAYS = 1
# Activités qui commencent dans les N jours sans TdR approuvé.
ACTIVITY_LOOKAHEAD_DAYS = 7
# Rappel au responsable N jours avant le début d'une activité.
ACTIVITY_UPCOMING_DAYS = 3
# Activités dont la fin prévue est passée depuis moins de N jours sans être terminées : au-delà,
# on ne relance plus (évite une avalanche au premier passage sur un projet ancien).
LOOKBACK_DAYS = 30
# Activité toujours en retard N jours après sa fin prévue : le chef de projet est prévenu.
OVERDUE_ESCALATION_DAYS = 7
# Valeurs d'indicateur attendues pour une période terminée depuis moins de N jours.
INDICATOR_LOOKBACK_DAYS = 30
# Délai laissé après la fin d'un trimestre avant de rappeler le rapport trimestriel, et durée
# pendant laquelle on le rappelle.
QUARTER_GRACE_DAYS = 5
QUARTER_REMINDER_DAYS = 30
# Validation attendue depuis plus de N jours.
REVIEW_PENDING_DAYS = 3
# Notifications lues gardées N jours, non lues N jours (purge nocturne).
KEEP_READ_DAYS = 90
KEEP_UNREAD_DAYS = 365

MANAGERS = (Role.ADMIN, Role.PROJECT_MANAGER)
PLANNERS = (Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER)

# Type → onglet du projet où agir (repris par l'interface pour le lien).
KINDS: dict[str, str] = {
    "feedback_received": "feedback",
    "feedback_sensitive": "feedback",
    "feedback_due_soon": "feedback",
    "feedback_overdue": "feedback",
    "activity_without_tor": "tor",
    "activity_without_execution": "execution",
    "activity_assigned": "schedule",
    "task_assigned": "tasks",
    "task_done": "tasks",
    # Commentaire : onglet donné par sa cible (data["tab"] : schedule ou tasks).
    "comment_added": "",
    # Cité dans la discussion de l'organisation : la page Discussion, hors projet.
    "chat_mention": "",
    # Message signalé aux administrateurs : même page.
    "chat_reported": "",
    "activity_upcoming": "schedule",
    "activity_overdue": "schedule",
    "activity_overdue_escalated": "schedule",
    "indicator_value_due": "indicators",
    "periodic_report_due": "reports",
    "monthly_report_ready": "reports",
    "tor_review_pending": "tor",
    "report_review_pending": "execution",
    "periodic_review_pending": "reports",
    "donor_report_due": "reports",
    "donor_report_overdue": "reports",
    # Génération longue terminée : onglet donné par la tâche (data["tab"]).
    "job_succeeded": "",
    "job_failed": "",
}
# Envoyées par e-mail sans attendre le résumé du lundi.
URGENT_KINDS = {
    "activity_assigned",
    "task_assigned",
    "comment_added",
    "chat_mention",
    "chat_reported",
    "feedback_sensitive",
    "feedback_overdue",
    "activity_upcoming",
    "activity_overdue",
    "activity_overdue_escalated",
    "donor_report_overdue",
}


# --- Création ------------------------------------------------------------------------------


async def notify(
    session: AsyncSession,
    *,
    organization_id: UUID,
    user_ids: Iterable[UUID],
    kind: str,
    data: dict[str, Any],
    dedup_key: str,
    project_id: UUID | None = None,
    entity_id: UUID | None = None,
) -> int:
    """Crée la notification pour chaque personne qui ne l'a pas déjà reçue ; renvoie le nombre
    de notifications créées."""
    rows = [
        {
            "organization_id": organization_id,
            "user_id": user_id,
            "project_id": project_id,
            "kind": kind,
            "entity_id": entity_id,
            "data": data,
            "dedup_key": dedup_key[:200],
            "urgent": kind in URGENT_KINDS,
        }
        for user_id in set(user_ids)
    ]
    if not rows:
        return 0
    result = await session.execute(
        insert(Notification)
        .values(rows)
        .on_conflict_do_nothing(index_elements=["user_id", "dedup_key"])
        .returning(Notification.id)
    )
    return len(result.all())


async def members_with_roles(
    session: AsyncSession, organization_id: UUID, roles: Sequence[Role]
) -> set[UUID]:
    rows = await session.scalars(
        select(Membership.user_id)
        .join(User, User.id == Membership.user_id)
        .where(
            Membership.organization_id == organization_id,
            Membership.role.in_(roles),
            Membership.suspended_at.is_(None),
            User.is_active.is_(True),
        )
    )
    return set(rows)


async def _members(session: AsyncSession, organization_id: UUID) -> set[UUID]:
    rows = await session.scalars(
        select(Membership.user_id).where(
            Membership.organization_id == organization_id, Membership.suspended_at.is_(None)
        )
    )
    return set(rows)


def feedback_data(entry: FeedbackEntry, project: Project) -> dict[str, Any]:
    """Références d'un retour, sans sa description ni son contact."""
    return {
        "reference": entry.reference,
        "project_code": project.code,
        "due_on": fb.due_on(entry).isoformat(),
    }


async def feedback_recipients(
    session: AsyncSession, entry: FeedbackEntry, *, escalate: bool = False
) -> set[UUID]:
    """Qui doit traiter un retour : la personne attribuée, sinon les responsables (et le chargé
    MEAL pour un retour ordinaire). `escalate` ajoute toujours les responsables."""
    recipients = {entry.assigned_to} if entry.assigned_to else set()
    if escalate or not recipients:
        roles = MANAGERS if entry.sensitive else (*MANAGERS, Role.MEAL_OFFICER)
        recipients |= await members_with_roles(session, entry.organization_id, roles)
    # La personne attribuée a pu quitter l'organisation.
    return recipients & await _members(session, entry.organization_id)


# --- Rappels planifiés ---------------------------------------------------------------------


async def _feedback_reminders(session: AsyncSession, org: Organization, today: date) -> int:
    rows = await session.execute(
        select(FeedbackEntry, Project)
        .join(Project, Project.id == FeedbackEntry.project_id)
        .where(
            FeedbackEntry.organization_id == org.id,
            FeedbackEntry.status.not_in(fb.ANSWERED),
            FeedbackEntry.anonymized_at.is_(None),
        )
    )
    created = 0
    for entry, project in rows.all():
        due = fb.due_on(entry)
        if today > due:
            kind, escalate = "feedback_overdue", True
        elif (due - today).days <= FEEDBACK_DUE_SOON_DAYS:
            kind, escalate = "feedback_due_soon", False
        else:
            continue
        created += await notify(
            session,
            organization_id=org.id,
            user_ids=await feedback_recipients(session, entry, escalate=escalate),
            kind=kind,
            data=feedback_data(entry, project),
            dedup_key=f"{kind}:{entry.id}:{due.isoformat()}",
            project_id=project.id,
            entity_id=entry.id,
        )
    return created


def node_data(node: LogframeNode, project: Project) -> dict[str, Any]:
    return {
        "project_code": project.code,
        "code": node.code,
        "title": node.title[:200],
        "planned_start": node.planned_start.isoformat() if node.planned_start else "",
        "planned_end": node.planned_end.isoformat() if node.planned_end else "",
    }


async def project_teams(
    session: AsyncSession, project_ids: Iterable[UUID]
) -> dict[UUID, set[UUID]]:
    """Équipe de chaque projet (vide : aucune équipe définie, tous les membres comptent)."""
    teams: dict[UUID, set[UUID]] = {}
    rows = await session.execute(
        select(ProjectMember.project_id, ProjectMember.user_id).where(
            ProjectMember.project_id.in_(list(project_ids))
        )
    )
    for project_id, user_id in rows.all():
        teams.setdefault(project_id, set()).add(user_id)
    return teams


def in_team(people: set[UUID], team: set[UUID]) -> set[UUID]:
    """Les personnes de l'équipe du projet ; toutes si l'équipe n'est pas définie ou si aucune
    n'en fait partie (un rappel ne doit jamais rester sans destinataire)."""
    return (people & team) or people


async def _activity_reminders(
    session: AsyncSession, org: Organization, projects: dict[UUID, Project], today: date
) -> int:
    if not projects:
        return 0
    nodes = list(
        await session.scalars(
            select(LogframeNode).where(
                LogframeNode.project_id.in_(projects),
                LogframeNode.level.in_((NodeLevel.ACTIVITY, NodeLevel.SUB_ACTIVITY)),
            )
        )
    )
    if not nodes:
        return 0
    approved = set(
        await session.scalars(
            select(TermsOfReference.activity_id).where(
                TermsOfReference.project_id.in_(projects),
                TermsOfReference.status == TorStatus.APPROVED,
            )
        )
    )
    parents = {n.id: n.parent_id for n in nodes}
    done = {n.id for n in nodes if n.status == TaskStatus.DONE}
    # Une activité dont une sous-activité a un TdR est couverte, et inversement : on ne relance
    # pas les deux niveaux.
    covered_tor = approved | {parents[a] for a in approved if parents.get(a)}
    planners = await members_with_roles(session, org.id, PLANNERS)
    managers = await members_with_roles(session, org.id, MANAGERS)
    active = await members_with_roles(session, org.id, tuple(Role))
    teams = await project_teams(session, projects)
    created = 0
    for node in nodes:
        project = projects[node.project_id]
        team = teams.get(project.id, set())
        # Activité répétée : on suit l'occurrence en cours ou la prochaine.
        start, end = occurrences.current_or_next(node, today) or (None, None)
        data = node_data(node, project)
        if (
            start
            and today <= start <= today + timedelta(days=ACTIVITY_LOOKAHEAD_DAYS)
            and node.id not in covered_tor
            and node.parent_id not in approved
        ):
            created += await notify(
                session,
                organization_id=org.id,
                user_ids=in_team(planners, team),
                kind="activity_without_tor",
                data=data,
                dedup_key=f"activity_without_tor:{node.id}:{start.isoformat()}",
                project_id=project.id,
                entity_id=node.id,
            )
        if node.id in done or node.parent_id in done:
            continue
        responsible = node.responsible_id if node.responsible_id in active else None
        leads = in_team(managers, team)
        assignees = {responsible} if responsible else leads
        if (
            start
            and (node.status == TaskStatus.TODO or occurrences.repeated(node))
            and today
            <= start
            <= today + timedelta(days=org.reminder_upcoming_days or ACTIVITY_UPCOMING_DAYS)
        ):
            created += await notify(
                session,
                organization_id=org.id,
                user_ids=assignees,
                kind="activity_upcoming",
                data=data,
                dedup_key=f"activity_upcoming:{node.id}:{start.isoformat()}",
                project_id=project.id,
                entity_id=node.id,
            )
        if end and today - timedelta(days=LOOKBACK_DAYS) <= end < today:
            created += await notify(
                session,
                organization_id=org.id,
                user_ids=assignees,
                kind="activity_overdue",
                data=data,
                dedup_key=f"activity_overdue:{node.id}:{end.isoformat()}",
                project_id=project.id,
                entity_id=node.id,
            )
            # Toujours en retard une semaine après : le chef de projet est prévenu.
            escalation = org.reminder_escalation_days or OVERDUE_ESCALATION_DAYS
            if responsible and (today - end).days >= escalation:
                created += await notify(
                    session,
                    organization_id=org.id,
                    user_ids=leads - {responsible},
                    kind="activity_overdue_escalated",
                    data={**data, "responsible": await _name(session, responsible)},
                    dedup_key=f"activity_overdue_escalated:{node.id}:{end.isoformat()}",
                    project_id=project.id,
                    entity_id=node.id,
                )
    return created


async def _name(session: AsyncSession, user_id: UUID) -> str:
    return (await session.scalar(select(User.full_name).where(User.id == user_id))) or ""


async def due_indicator_periods(
    session: AsyncSession, indicators: Sequence[Indicator], today: date
) -> list[tuple[Indicator, date, date]]:
    """Périodes cibles terminées depuis moins de INDICATOR_LOOKBACK_DAYS jours et sans valeur
    globale saisie : (indicateur, début, fin)."""
    if not indicators:
        return []
    values: dict[UUID, list[date]] = {}
    rows = await session.execute(
        select(IndicatorValue.indicator_id, IndicatorValue.period_end).where(
            IndicatorValue.indicator_id.in_([i.id for i in indicators]),
            IndicatorValue.disaggregation == {},
        )
    )
    for indicator_id, period_end in rows.all():
        values.setdefault(indicator_id, []).append(period_end)
    due: list[tuple[Indicator, date, date]] = []
    for indicator in indicators:
        for target in indicator.period_targets or []:
            try:
                start = date.fromisoformat(str(target.get("period_start")))
                end = date.fromisoformat(str(target.get("period_end")))
            except ValueError:
                continue
            if not today - timedelta(days=INDICATOR_LOOKBACK_DAYS) <= end < today:
                continue
            if any(start <= v <= end for v in values.get(indicator.id, [])):
                continue
            due.append((indicator, start, end))
    return due


async def _indicator_reminders(
    session: AsyncSession, org: Organization, projects: dict[UUID, Project], today: date
) -> int:
    if not projects:
        return 0
    indicators = list(
        await session.scalars(select(Indicator).where(Indicator.project_id.in_(projects)))
    )
    due = await due_indicator_periods(session, indicators, today)
    if not due:
        return 0
    members = await _members(session, org.id)
    planners = await members_with_roles(session, org.id, PLANNERS)
    created = 0
    for indicator, start, end in due:
        owner = indicator.owner_id if indicator.owner_id in members else None
        project = projects[indicator.project_id]
        created += await notify(
            session,
            organization_id=org.id,
            user_ids={owner} if owner else planners,
            kind="indicator_value_due",
            data={
                "project_code": project.code,
                "code": indicator.code,
                "title": indicator.name[:200],
                "period_start": start.isoformat(),
                "period_end": end.isoformat(),
            },
            dedup_key=f"indicator_value_due:{indicator.id}:{end.isoformat()}",
            project_id=project.id,
            entity_id=indicator.id,
        )
    return created


def previous_quarter(today: date) -> tuple[date, date]:
    first_month = 3 * ((today.month - 1) // 3) + 1
    end = date(today.year, first_month, 1) - timedelta(days=1)
    start = date(end.year, 3 * ((end.month - 1) // 3) + 1, 1)
    return start, end


async def _periodic_reminders(
    session: AsyncSession, org: Organization, projects: dict[UUID, Project], today: date
) -> int:
    start, end = previous_quarter(today)
    days_after = (today - end).days
    if not QUARTER_GRACE_DAYS <= days_after <= QUARTER_REMINDER_DAYS:
        return 0
    # Projets actifs pendant tout ou partie du trimestre écoulé.
    concerned = {
        pid: p
        for pid, p in projects.items()
        if (p.start_date is None or p.start_date <= end)
        and (p.end_date is None or p.end_date >= start)
    }
    if not concerned:
        return 0
    covered = set(
        await session.scalars(
            select(PeriodicReport.project_id).where(
                PeriodicReport.project_id.in_(concerned),
                PeriodicReport.kind != PeriodicKind.MONTHLY,
                PeriodicReport.period_end >= start,
                PeriodicReport.period_start <= end,
            )
        )
    )
    planners = await members_with_roles(session, org.id, PLANNERS)
    created = 0
    for project in concerned.values():
        if project.id in covered:
            continue
        created += await notify(
            session,
            organization_id=org.id,
            user_ids=planners,
            kind="periodic_report_due",
            data={
                "project_code": project.code,
                "period_start": start.isoformat(),
                "period_end": end.isoformat(),
            },
            dedup_key=f"periodic_report_due:{project.id}:{end.isoformat()}",
            project_id=project.id,
        )
    return created


MONTHLY_WINDOW_DAYS = 5


async def _monthly_reports(
    session: AsyncSession, org: Organization, projects: dict[UUID, Project], today: date
) -> int:
    """Du 1er au 5 du mois : prépare en brouillon le rapport mensuel du mois écoulé de chaque
    projet actif (tableaux, contribution aux indicateurs, pièces justificatives) et prévient
    l'équipe de suivi du projet. Trasséo ne rédige le texte qu'à la demande (coût maîtrisé)."""
    from app.services import billing
    from app.services import periodic as periodic_svc

    if today.day > MONTHLY_WINDOW_DAYS or not projects:
        return 0
    sub = await billing.get_subscription(session, org.id)
    if (
        "periodic_reports" not in billing.features_of(sub)
        or billing.effective_status(sub) == "expired"
    ):
        return 0
    start, end = periodic_svc.previous_month(today)
    concerned = {
        pid: p
        for pid, p in projects.items()
        if (p.start_date is None or p.start_date <= end)
        and (p.end_date is None or p.end_date >= start)
    }
    if not concerned:
        return 0
    covered = set(
        await session.scalars(
            select(PeriodicReport.project_id).where(
                PeriodicReport.project_id.in_(concerned),
                PeriodicReport.kind == PeriodicKind.MONTHLY,
                PeriodicReport.period_start <= end,
                PeriodicReport.period_end >= start,
            )
        )
    )
    planners = await members_with_roles(session, org.id, PLANNERS)
    teams = await project_teams(session, concerned)
    created = 0
    for project in concerned.values():
        if project.id in covered:
            continue
        report = await periodic_svc.create_report(
            session,
            project,
            kind=PeriodicKind.MONTHLY,
            start=start,
            end=end,
            created_by=None,
            note="Préparé automatiquement en fin de mois",
        )
        audit.record(
            session,
            organization_id=org.id,
            actor_id=None,
            action="periodic.created",
            entity_type="periodic_report",
            entity_id=report.id,
            data={"title": report.title, "automatic": True},
        )
        created += await notify(
            session,
            organization_id=org.id,
            user_ids=in_team(planners, teams.get(project.id, set())),
            kind="monthly_report_ready",
            data={
                "project_code": project.code,
                "period_start": start.isoformat(),
                "period_end": end.isoformat(),
                "title": report.title[:200],
            },
            dedup_key=f"monthly_report_ready:{project.id}:{end.isoformat()}",
            project_id=project.id,
            entity_id=report.id,
        )
    return created


# Rappels avant l'échéance d'un rapport au bailleur, puis après si rien n'est envoyé.
DEADLINE_NOTICE_DAYS = (14, 7, 3, 0)
DEADLINE_OVERDUE_DAYS = (1, 7, 14, 30)
DEADLINE_DRAFT_DAYS = 14
DEADLINE_KINDS = {
    "monthly": "mensuel",
    "quarterly": "trimestriel",
    "annual": "annuel",
    "donor": "bailleur",
}


async def _deadline_reminders(
    session: AsyncSession, org: Organization, projects: dict[UUID, Project], today: date
) -> int:
    """Calendrier bailleur : prépare le brouillon 14 jours avant l'échéance, rappelle à J-14,
    J-7, J-3 et le jour même, puis signale le retard tant que le rapport n'est pas envoyé."""
    from app.services import billing
    from app.services import periodic as periodic_svc

    scheduled = {pid: p for pid, p in projects.items() if p.reporting_schedule}
    if not scheduled:
        return 0
    sub = await billing.get_subscription(session, org.id)
    can_draft = (
        "periodic_reports" in billing.features_of(sub)
        and billing.effective_status(sub) != "expired"
    )
    reports = list(
        await session.scalars(
            select(PeriodicReport).where(PeriodicReport.project_id.in_(scheduled))
        )
    )
    planners = await members_with_roles(session, org.id, PLANNERS)
    teams = await project_teams(session, scheduled)
    created = 0
    for project in scheduled.values():
        people = in_team(planners, teams.get(project.id, set()))
        for item in project.reporting_schedule:
            try:
                kind = PeriodicKind(item.get("kind", "quarterly"))
                start = date.fromisoformat(item["period_start"])
                end = date.fromisoformat(item["period_end"])
                due = date.fromisoformat(item["due_date"])
            except (KeyError, TypeError, ValueError):
                continue
            left = (due - today).days
            if left > DEADLINE_DRAFT_DAYS or -left > DEADLINE_OVERDUE_DAYS[-1]:
                continue
            same = [
                r
                for r in reports
                if r.project_id == project.id
                and r.kind == kind
                and r.period_start == start
                and r.period_end == end
            ]
            if any(r.sent_at is not None for r in same):
                continue
            report = same[0] if same else None
            if report is None and can_draft and 0 <= left <= DEADLINE_DRAFT_DAYS:
                report = await periodic_svc.create_report(
                    session,
                    project,
                    kind=kind,
                    start=start,
                    end=end,
                    created_by=None,
                    note="Préparé automatiquement avant l'échéance du bailleur",
                )
                reports.append(report)
                audit.record(
                    session,
                    organization_id=org.id,
                    actor_id=None,
                    action="periodic.created",
                    entity_type="periodic_report",
                    entity_id=report.id,
                    data={"title": report.title, "automatic": True},
                )
            if left in DEADLINE_NOTICE_DAYS:
                notice = "donor_report_due"
            elif -left in DEADLINE_OVERDUE_DAYS:
                notice = "donor_report_overdue"
            else:
                continue
            created += await notify(
                session,
                organization_id=org.id,
                user_ids=people,
                kind=notice,
                data={
                    "project_code": project.code,
                    "label": str(item.get("label") or "")[:200],
                    "kind": kind.value,
                    "period_start": start.isoformat(),
                    "period_end": end.isoformat(),
                    "due_on": due.isoformat(),
                    "days": abs(left),
                    "status": report.status if report else "",
                },
                dedup_key=f"{notice}:{project.id}:{start.isoformat()}:{end.isoformat()}:{left}",
                project_id=project.id,
                entity_id=report.id if report else None,
            )
    return created


async def _review_reminders(
    session: AsyncSession, org: Organization, projects: dict[UUID, Project], now: datetime
) -> int:
    if not projects:
        return 0
    limit = now - timedelta(days=REVIEW_PENDING_DAYS)
    managers = await members_with_roles(session, org.id, MANAGERS)
    pending: list[tuple[str, Any]] = []
    for kind, model, submitted in (
        ("tor_review_pending", TermsOfReference, TorStatus.SUBMITTED),
        ("report_review_pending", NarrativeReport, ReportStatus.SUBMITTED),
        ("periodic_review_pending", PeriodicReport, ReportStatus.SUBMITTED),
    ):
        docs = await session.scalars(
            select(model).where(
                model.project_id.in_(projects),
                model.status == submitted,
                model.submitted_at.is_not(None),
                model.submitted_at <= limit,
            )
        )
        pending += [(kind, d) for d in docs]
    created = 0
    for kind, doc in pending:
        project = projects[doc.project_id]
        created += await notify(
            session,
            organization_id=org.id,
            # Celui qui a soumis ne valide pas son propre document.
            user_ids=managers - {doc.submitted_by},
            kind=kind,
            data={
                "project_code": project.code,
                "title": doc.title[:200],
                "submitted_on": doc.submitted_at.date().isoformat(),
            },
            dedup_key=f"{kind}:{doc.id}:v{doc.version}",
            project_id=project.id,
            entity_id=doc.id,
        )
    return created


async def run_reminders(
    session: AsyncSession, today: date | None = None, organization_id: UUID | None = None
) -> int:
    """Crée les rappels du jour pour toutes les organisations (ou une seule) ; renvoie le
    nombre de notifications créées. Sans effet sur un rappel déjà envoyé."""
    today = today or date.today()
    now = datetime.now(UTC)
    query = select(Organization)
    if organization_id:
        query = query.where(Organization.id == organization_id)
    created = 0
    for org in list(await session.scalars(query)):
        projects = {
            p.id: p
            for p in await session.scalars(
                select(Project).where(
                    Project.organization_id == org.id,
                    Project.status != ProjectStatus.CLOSED,
                    Project.archived_at.is_(None),
                )
            )
        }
        # Responsables désignés d'abord : les rappels du jour les visent déjà.
        from app.services.assignment import run_auto_assign

        created += await run_auto_assign(session, today, org.id)
        created += await _feedback_reminders(session, org, today)
        created += await _activity_reminders(session, org, projects, today)
        created += await _indicator_reminders(session, org, projects, today)
        created += await _periodic_reminders(session, org, projects, today)
        created += await _monthly_reports(session, org, projects, today)
        created += await _deadline_reminders(session, org, projects, today)
        created += await _review_reminders(session, org, projects, now)
    return created


async def purge_old(session: AsyncSession, now: datetime | None = None) -> None:
    now = now or datetime.now(UTC)
    await session.execute(
        delete(Notification).where(
            Notification.read_at.is_not(None),
            Notification.read_at < now - timedelta(days=KEEP_READ_DAYS),
        )
    )
    await session.execute(
        delete(Notification).where(Notification.created_at < now - timedelta(days=KEEP_UNREAD_DAYS))
    )


# --- Texte -----------------------------------------------------------------------------------


def _date(value: Any, language: str) -> str:
    try:
        day = date.fromisoformat(str(value))
    except ValueError:
        return str(value or "")
    return day.strftime("%d/%m/%Y") if language == "fr" else day.isoformat()


def _label(code: Any, title: Any) -> str:
    return f"{code} {title}".strip() if code else str(title or "")


def render(kind: str, data: dict[str, Any], language: str) -> str:
    """Texte d'une notification dans la langue de la personne."""
    d = {
        k: _date(v, language) if k.endswith(("_on", "_start", "_end")) else v
        for k, v in data.items()
    }
    project = d.get("project_code", "")
    label = _label(data.get("code"), data.get("title"))
    channel = str(d.get("channel", ""))
    match kind:
        case "feedback_received":
            return tr(
                "{project} : nouveau retour {reference} reçu par {channel}, à qualifier.",
                language,
                project=project,
                reference=d.get("reference", ""),
                channel=channel,
            )
        case "feedback_sensitive" if not channel:
            return tr(
                "{project} : retour sensible {reference} enregistré. À lire en priorité "
                "(réponse attendue avant le {due_on}).",
                language,
                project=project,
                reference=d.get("reference", ""),
                due_on=d.get("due_on", ""),
            )
        case "feedback_sensitive":
            return tr(
                "{project} : retour {reference} reçu par {channel}, probablement sensible. "
                "À lire en priorité (réponse attendue avant le {due_on}).",
                language,
                project=project,
                reference=d.get("reference", ""),
                channel=channel,
                due_on=d.get("due_on", ""),
            )
        case "feedback_due_soon":
            return tr(
                "{project} : le retour {reference} attend une réponse avant le {due_on}.",
                language,
                project=project,
                reference=d.get("reference", ""),
                due_on=d.get("due_on", ""),
            )
        case "feedback_overdue":
            return tr(
                "{project} : le retour {reference} a dépassé son délai de réponse ({due_on}).",
                language,
                project=project,
                reference=d.get("reference", ""),
                due_on=d.get("due_on", ""),
            )
        case "activity_without_tor":
            return tr(
                "{project} : l'activité {activity} commence le {date} et n'a pas de TdR approuvé.",
                language,
                project=project,
                activity=label,
                date=d.get("planned_start", ""),
            )
        case "activity_without_execution":
            return tr(
                "{project} : l'activité {activity} devait se terminer le {date} ; aucune "
                "exécution n'est saisie.",
                language,
                project=project,
                activity=label,
                date=d.get("planned_end", ""),
            )
        case "activity_assigned":
            return tr(
                "{project} : vous êtes responsable de l'activité {activity} ({start} – {end})."
                if d.get("planned_start")
                else "{project} : vous êtes responsable de l'activité {activity}.",
                language,
                project=project,
                activity=label,
                start=d.get("planned_start", ""),
                end=d.get("planned_end", ""),
            )
        case "task_assigned":
            return tr(
                "{project} : {person} vous confie la tâche « {task} » (pour le {date})."
                if d.get("due_on")
                else "{project} : {person} vous confie la tâche « {task} ».",
                language,
                project=project,
                person=d.get("person", ""),
                task=d.get("title", ""),
                date=d.get("due_on", ""),
            )
        case "task_done":
            return tr(
                "{project} : {person} a terminé la tâche « {task} ». Résultat : « {result} »",
                language,
                project=project,
                person=d.get("person", ""),
                task=d.get("title", ""),
                result=d.get("excerpt", ""),
            )
        case "comment_added":
            target = (
                tr("l'activité {activity}", language, activity=label)
                if data.get("target") == "activity"
                else tr("la tâche « {task} »", language, task=d.get("title", ""))
            )
            return tr(
                "{project} : {person} a commenté {target} : « {comment} »",
                language,
                project=project,
                person=d.get("person", ""),
                target=target,
                comment=d.get("excerpt", ""),
            )
        case "chat_mention":
            return tr(
                "{person} vous a cité dans la discussion de l'organisation.",
                language,
                person=d.get("person", ""),
            )
        case "chat_reported":
            return tr(
                "Un message de la discussion a été signalé : à vérifier par un administrateur.",
                language,
            )
        case "activity_upcoming":
            return tr(
                "{project} : votre activité {activity} commence le {date}.",
                language,
                project=project,
                activity=label,
                date=d.get("planned_start", ""),
            )
        case "activity_overdue":
            return tr(
                "{project} : l'activité {activity} devait se terminer le {date} et n'est pas "
                "marquée terminée.",
                language,
                project=project,
                activity=label,
                date=d.get("planned_end", ""),
            )
        case "activity_overdue_escalated":
            return tr(
                "{project} : l'activité {activity} confiée à {person} est en retard depuis le "
                "{date}.",
                language,
                project=project,
                activity=label,
                person=d.get("responsible", ""),
                date=d.get("planned_end", ""),
            )
        case "indicator_value_due":
            return tr(
                "{project} : valeur attendue pour l'indicateur {indicator} (période du {start} "
                "au {end}).",
                language,
                project=project,
                indicator=label,
                start=d.get("period_start", ""),
                end=d.get("period_end", ""),
            )
        case "periodic_report_due":
            return tr(
                "{project} : aucun rapport ne couvre le trimestre du {start} au {end}.",
                language,
                project=project,
                start=d.get("period_start", ""),
                end=d.get("period_end", ""),
            )
        case "donor_report_due" | "donor_report_overdue" if not d.get("label"):
            return render(
                kind,
                {
                    **data,
                    "label": tr(DEADLINE_KINDS.get(str(data.get("kind")), "bailleur"), language),
                },
                language,
            )
        case "donor_report_due":
            days = int(data.get("days") or 0)
            if days == 0:
                return tr(
                    "{project} : le rapport {label} du {start} au {end} est à envoyer au "
                    "bailleur aujourd'hui.",
                    language,
                    project=project,
                    label=d.get("label", ""),
                    start=d.get("period_start", ""),
                    end=d.get("period_end", ""),
                )
            return tr(
                "{project} : le rapport {label} du {start} au {end} est à envoyer au bailleur "
                "le {due_on} (dans {days} jours).",
                language,
                project=project,
                label=d.get("label", ""),
                start=d.get("period_start", ""),
                end=d.get("period_end", ""),
                due_on=d.get("due_on", ""),
                days=days,
            )
        case "donor_report_overdue":
            return tr(
                "{project} : le rapport {label} du {start} au {end} devait être envoyé au "
                "bailleur le {due_on} ({days} jours de retard).",
                language,
                project=project,
                label=d.get("label", ""),
                start=d.get("period_start", ""),
                end=d.get("period_end", ""),
                due_on=d.get("due_on", ""),
                days=d.get("days", 0),
            )
        case "monthly_report_ready":
            return tr(
                "{project} : le rapport mensuel du {start} au {end} est prêt en brouillon, avec "
                "ses tableaux et ses pièces justificatives. Trasséo vous propose d'en rédiger le "
                "texte.",
                language,
                project=project,
                start=d.get("period_start", ""),
                end=d.get("period_end", ""),
            )
        case "job_succeeded" | "job_failed":
            task = {
                "logframe_extraction": tr("l'extraction du cadre logique", language),
                "document_ocr": tr("la lecture du document scanné", language),
                "tor_generation": tr("la rédaction du TdR", language),
                "tor_elaboration": tr("l'approfondissement de la section du TdR", language),
                "report_generation": tr("la rédaction du rapport d'activité", language),
                "periodic_generation": tr("la rédaction du rapport périodique", language),
                "drafting_section": tr("la rédaction de la section", language),
                "feedback_trends": tr("l'analyse des tendances des retours", language),
                "document_translation": tr("la traduction du document", language),
                "meal_plan_generation": tr("la proposition du plan de suivi-évaluation", language),
                "recording_transcription": tr("la transcription de l'enregistrement", language),
                "recording_analysis": tr("l'analyse de l'enregistrement", language),
            }.get(str(data.get("job_kind", "")), tr("la génération", language))
            text = (
                tr("{task} est terminée : le résultat est prêt à relire.", language, task=task)
                if kind == "job_succeeded"
                else tr("{task} a échoué : relancez-la.", language, task=task)
            )
            text = text[:1].upper() + text[1:]
            return f"{project} : {text}" if project else text
        case "tor_review_pending" | "report_review_pending" | "periodic_review_pending":
            document = {
                "tor_review_pending": tr("Le TdR", language),
                "report_review_pending": tr("Le rapport d'activité", language),
                "periodic_review_pending": tr("Le rapport périodique", language),
            }[kind]
            return tr(
                "{project} : {document} « {title} » attend votre validation depuis le {date}.",
                language,
                project=project,
                document=document,
                title=d.get("title", ""),
                date=d.get("submitted_on", ""),
            )
    return kind


# --- E-mails ---------------------------------------------------------------------------------


def _link(organization_id: UUID) -> str:
    return f"{get_settings().public_url.rstrip('/')}/orgs/{organization_id}/notifications"


async def _email(
    user: User,
    org: Organization,
    items: list[Notification],
    digest: bool,
    profile: mailer.Profile | None,
) -> bool:
    language = normalize(user.language) or org.default_language or "fr"
    app = get_settings().app_name
    lines = "\n".join(f"- {render(n.kind, n.data, language)}" for n in items)
    if digest:
        subject = tr("{app} : votre semaine ({org})", language, app=app, org=org.name)
        intro = tr(
            "Bonjour {name},\n\nVoici ce qui attend une action dans l'espace {org} :",
            language,
            name=user.full_name,
            org=org.name,
        )
    else:
        subject = tr("{app} : alerte ({org})", language, app=app, org=org.name)
        intro = tr(
            "Bonjour {name},\n\nUne alerte demande votre attention dans l'espace {org} :",
            language,
            name=user.full_name,
            org=org.name,
        )
    footer = tr(
        "Tout voir : {link}\n\nVous recevez ce message parce que les e-mails de notification "
        "sont activés dans Mon compte. Aucun contenu de plainte ni contact n'est inclus.",
        language,
        link=_link(org.id),
    )
    return await mailer.send(
        user.email, subject, f"{intro}\n\n{lines}\n\n{footer}", profile=profile
    )


def _phone_channels_ready() -> bool:
    return sms.real_gateway("whatsapp") is not None or sms.real_gateway("sms") is not None


async def _email_possible(session: AsyncSession) -> bool:
    """Un serveur d'envoi existe : celui de la plateforme ou celui d'une organisation."""
    if mailer.enabled():
        return True
    return (
        await session.scalar(
            select(OrgMailSettings.id).where(OrgMailSettings.smtp_enabled.is_(True)).limit(1)
        )
    ) is not None


def active_member() -> Any:
    """La personne est encore membre, non suspendue, de l'organisation de la notification."""
    return (
        select(Membership.id)
        .where(
            Membership.user_id == Notification.user_id,
            Membership.organization_id == Notification.organization_id,
            Membership.suspended_at.is_(None),
        )
        .exists()
    )


async def send_alert_emails(session: AsyncSession) -> int:
    """Alertes pas encore envoyées, groupées par personne et organisation : WhatsApp ou SMS
    pour qui l'a accepté, sinon (ou en cas d'échec) e-mail."""
    if not await _email_possible(session) and not _phone_channels_ready():
        return 0
    rows = await session.execute(
        select(Notification, User, Organization)
        .join(User, User.id == Notification.user_id)
        .join(Organization, Organization.id == Notification.organization_id)
        .where(
            Notification.urgent.is_(True),
            Notification.emailed_at.is_(None),
            Notification.read_at.is_(None),
            or_(User.email_alerts.is_(True), User.phone_alerts.is_(True)),
            User.is_active.is_(True),
            active_member(),
        )
        .order_by(Notification.created_at)
    )
    return await _send_grouped(session, list(rows.all()), digest=False)


async def _alert_by_phone(
    session: AsyncSession, user: User, org: Organization, items: list[Notification]
) -> str | None:
    language = normalize(user.language) or org.default_language or "fr"
    text = render(items[0].kind, items[0].data, language)
    if len(items) > 1:
        text += tr(" (+{count} autres alertes)", language, count=len(items) - 1)
    text = f"{org.name} : {text}"
    return await messaging.alert_by_phone(session, user, text, _link(org.id), language)


async def _send_grouped(
    session: AsyncSession,
    rows: list[tuple[Notification, User, Organization]],
    digest: bool,
) -> int:
    groups: dict[tuple[UUID, UUID], list[tuple[Notification, User, Organization]]] = {}
    for row in rows:
        groups.setdefault((row[1].id, row[2].id), []).append(row)
    sent = 0
    now = datetime.now(UTC)
    config = await messaging.load_settings(session) if not digest else None
    profiles: dict[UUID, mailer.Profile | None] = {}
    for group in groups.values():
        items = [n for n, _, _ in group]
        _, user, org = group[0]
        if org.id not in profiles:
            profiles[org.id] = await mailer.org_profile(session, org.id)
        profile = profiles[org.id]
        channel: str | None = None
        if not digest:
            channel = await _alert_by_phone(session, user, org, items)
        wants_email = user.email_digest if digest else user.email_alerts
        # Qui a choisi le téléphone ne reçoit l'e-mail qu'en repli (si le back-office l'admet).
        if channel is None and not digest and user.phone_alerts and user.phone:
            wants_email = wants_email and bool(config and config.fallback_email)
        if (
            channel is None
            and wants_email
            and (mailer.enabled() or (profile is not None and profile.server is not None))
            and await _email(user, org, items[:30], digest, profile)
        ):
            channel = "email"
        if channel is not None:
            sent += 1
            for n in items:
                n.emailed_at = now
                n.sent_channel = channel
    await session.flush()
    return sent


async def send_weekly_digest(session: AsyncSession, now: datetime | None = None) -> int:
    """Lundi : non lues de la semaine écoulée, pour chaque personne qui l'a accepté."""
    if not await _email_possible(session):
        return 0
    now = now or datetime.now(UTC)
    rows = await session.execute(
        select(Notification, User, Organization)
        .join(User, User.id == Notification.user_id)
        .join(Organization, Organization.id == Notification.organization_id)
        .where(
            Notification.read_at.is_(None),
            Notification.created_at >= now - timedelta(days=7),
            User.email_digest.is_(True),
            User.is_active.is_(True),
            active_member(),
        )
        .order_by(Notification.urgent.desc(), Notification.created_at)
    )
    return await _send_grouped(session, list(rows.all()), digest=True)


async def unread_count(session: AsyncSession, organization_id: UUID, user_id: UUID) -> int:
    return (
        await session.scalar(
            select(func.count()).where(
                Notification.organization_id == organization_id,
                Notification.user_id == user_id,
                Notification.read_at.is_(None),
            )
        )
        or 0
    )

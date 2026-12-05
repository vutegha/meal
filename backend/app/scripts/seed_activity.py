"""Données de démonstration complètes : un projet en cours bien avancé, un projet clôturé et un
projet en préparation, pour des captures d'écran et des démonstrations réalistes.

    uv run python -m app.scripts.seed_activity

Complète l'organisation du compte de démonstration (créée par `app.scripts.seed`) : exécutions
terminées avec participants, TdR et rapports approuvés, dépenses, valeurs d'indicateurs, retours
des communautés et leçons apprises. Sans effet si c'est déjà fait (projets reconnus par leur
code, exécutions par leur titre). Toutes les données sont fictives.
"""

import asyncio
from datetime import UTC, date, datetime, time
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import system_session
from app.models import (
    ActivityExecution,
    Aggregation,
    BudgetLine,
    ExecutionStatus,
    Expense,
    FeedbackCategory,
    FeedbackChannel,
    FeedbackEntry,
    FeedbackStatus,
    Indicator,
    IndicatorValue,
    Lesson,
    LogframeNode,
    Membership,
    NarrativeReport,
    NodeLevel,
    Project,
    ProjectStatus,
    ReportStatus,
    TermsOfReference,
    TorStatus,
    User,
)
from app.scripts.seed import DEMO_EMAIL

MAIN_CODE = "RES-NK-01"
CLOSED_CODE = "SAN-RU-24"
DRAFT_CODE = "SEC-MA-27"

# Exécutions du projet en cours : (activité, titre, début, lieu, femmes, hommes, filles, garçons,
# dont handicap, terminée, rapport). Les 390 membres d'AVEC formés correspondent à l'indicateur I2.
MAIN_RUNS = [
    ("A1.1.1", "Formation AVEC, cohorte de Goma", date(2026, 2, 10), "Goma", 96, 44, 0, 0, 6),
    ("A1.1.1", "Formation AVEC, cohorte de Rutshuru", date(2026, 3, 3), "Kiwanja", 84, 46, 0, 0, 4),
    ("A1.1.1", "Formation AVEC, cohorte de Masisi", date(2026, 3, 24), "Masisi", 78, 42, 0, 0, 5),
    ("A1.1.2", "Remise des kits de démarrage", date(2026, 4, 14), "Goma", 22, 8, 0, 0, 1),
    (
        "A1.2.1",
        "Formation professionnelle : couture et coiffure",
        date(2026, 6, 8),
        "Goma",
        48,
        12,
        0,
        0,
        3,
    ),
    (
        "A1.2.1",
        "Formation professionnelle : mécanique et menuiserie",
        date(2026, 8, 3),
        "Kiwanja",
        21,
        69,
        0,
        0,
        2,
    ),
    (
        "A2.1.1",
        "Mise en place des comités de plaintes",
        date(2026, 7, 20),
        "Rutshuru",
        31,
        29,
        0,
        0,
        2,
    ),
    (
        "A2.1.1",
        "Assemblées de restitution communautaire",
        date(2026, 10, 12),
        "Masisi",
        64,
        51,
        23,
        19,
        4,
    ),
]
# Dernière exécution encore en cours, rapport en relecture.
MAIN_IN_PROGRESS = (
    "A2.1.1",
    "Recyclage des comités de plaintes",
    date(2026, 11, 23),
    "Goma",
    18,
    14,
    0,
    0,
    1,
)

FEEDBACK = [
    (
        "hotline",
        "information",
        "Quand commence la prochaine cohorte AVEC à Masisi ?",
        "Masisi",
        "closed",
    ),
    (
        "community_meeting",
        "appreciation",
        "Les kits sont arrivés complets, merci.",
        "Goma",
        "closed",
    ),
    (
        "suggestion_box",
        "suggestion",
        "Prévoir une garderie pendant les formations des mères.",
        "Kiwanja",
        "responded",
    ),
    (
        "sms",
        "complaint",
        "Retard de paiement des frais de transport des participants.",
        "Rutshuru",
        "closed",
    ),
    (
        "field_visit",
        "complaint",
        "Le lieu de formation est trop loin pour certains villages.",
        "Masisi",
        "responded",
    ),
    (
        "hotline",
        "suggestion",
        "Ajouter une formation en élevage de petit bétail.",
        "Rutshuru",
        "in_progress",
    ),
    ("sms", "information", "Comment rejoindre un comité de plaintes ?", "Goma", "closed"),
    (
        "community_meeting",
        "appreciation",
        "Les jeunes formés ont ouvert deux ateliers au marché.",
        "Kiwanja",
        "closed",
    ),
    (
        "suggestion_box",
        "complaint",
        "Liste des bénéficiaires affichée trop tard.",
        "Masisi",
        "received",
    ),
    (
        "field_visit",
        "information",
        "Les AVEC peuvent-elles accueillir de nouveaux membres ?",
        "Goma",
        "responded",
    ),
]

LESSONS = [
    (
        "Former les AVEC au plus près des villages",
        "La participation a chuté quand la formation était à plus de 5 km.",
        "Organiser les sessions dans chaque groupement, avec un formateur itinérant.",
        ["AVEC", "accès", "Masisi"],
    ),
    (
        "Associer les chefs coutumiers aux comités de plaintes",
        "Les plaintes ont doublé après la présentation du comité par le chef de groupement.",
        "Prévoir une rencontre avec les autorités coutumières avant chaque lancement.",
        ["redevabilité", "Rutshuru"],
    ),
    (
        "Prévoir une garderie pendant les formations des mères",
        "Plusieurs mères quittaient la formation avant la fin pour s'occuper des enfants.",
        "Budgéter une garderie et une collation pour les enfants.",
        ["genre", "protection", "Goma"],
    ),
]


def _sections(kind: str, title: str, place: str) -> list[dict[str, Any]]:
    if kind == "tor":
        return [
            {
                "key": "context",
                "title": "Contexte",
                "content": f"Activité « {title} » du projet de démonstration.",
            },
            {
                "key": "objectives",
                "title": "Objectifs",
                "content": "Renforcer les capacités des participants ciblés.",
            },
            {
                "key": "methodology",
                "title": "Méthodologie",
                "content": "Sessions participatives, en petits groupes, en swahili et en français.",
            },
        ]
    return [
        {
            "key": "summary",
            "title": "Résumé",
            "content": f"« {title} » s'est tenue à {place} comme prévu [S1].",
        },
        {
            "key": "results",
            "title": "Résultats",
            "content": "Les participants ont suivi l'ensemble des sessions [S1].",
        },
        {
            "key": "challenges",
            "title": "Difficultés",
            "content": "Pluies et routes difficiles d'accès certains jours [S1].",
        },
    ]


def _at(day: date) -> datetime:
    return datetime.combine(day, time(10), tzinfo=UTC)


async def _nodes(session: AsyncSession, project: Project) -> dict[str, LogframeNode]:
    rows = await session.scalars(select(LogframeNode).where(LogframeNode.project_id == project.id))
    return {node.code: node for node in rows}


async def _approve_tors(
    session: AsyncSession, project: Project, nodes: dict[str, LogframeNode], user: User, day: date
) -> None:
    existing = set(
        await session.scalars(
            select(TermsOfReference.activity_id).where(TermsOfReference.project_id == project.id)
        )
    )
    for node in nodes.values():
        if node.level != NodeLevel.ACTIVITY or node.id in existing:
            continue
        session.add(
            TermsOfReference(
                organization_id=project.organization_id,
                project_id=project.id,
                activity_id=node.id,
                title=f"TdR : {node.title}",
                status=TorStatus.APPROVED,
                sections=_sections("tor", node.title, ""),
                created_by=user.id,
                submitted_by=user.id,
                submitted_at=_at(day),
                approved_by=user.id,
                approved_at=_at(day),
            )
        )


async def _add_run(
    session: AsyncSession,
    project: Project,
    node: LogframeNode,
    user: User,
    run: tuple[str, str, date, str, int, int, int, int, int],
    *,
    completed: bool = True,
    report: ReportStatus | None = ReportStatus.APPROVED,
) -> None:
    _, title, start, place, women, men, girls, boys, disability = run
    if await session.scalar(
        select(ActivityExecution.id).where(
            ActivityExecution.project_id == project.id, ActivityExecution.title == title
        )
    ):
        return
    execution = ActivityExecution(
        organization_id=project.organization_id,
        project_id=project.id,
        activity_id=node.id,
        title=title,
        start_date=start,
        end_date=start if completed else None,
        location=place,
        participants={
            "women": women,
            "men": men,
            "girls": girls,
            "boys": boys,
            "with_disability": disability,
        },
        notes="Données de démonstration.",
        status=ExecutionStatus.COMPLETED if completed else ExecutionStatus.IN_PROGRESS,
        created_by=user.id,
    )
    session.add(execution)
    await session.flush()
    if report is None:
        return
    approved = report == ReportStatus.APPROVED
    session.add(
        NarrativeReport(
            organization_id=project.organization_id,
            project_id=project.id,
            execution_id=execution.id,
            title=f"Rapport : {title}",
            status=report,
            sections=_sections("report", title, place),
            sources=[{"ref": "S1", "kind": "execution", "label": "Fiche d'exécution"}],
            created_by=user.id,
            submitted_by=user.id,
            submitted_at=_at(start),
            approved_by=user.id if approved else None,
            approved_at=_at(start) if approved else None,
        )
    )


async def _indicator_values(
    session: AsyncSession, project: Project, user: User, values: dict[str, list[tuple[date, int]]]
) -> None:
    indicators = {
        i.code: i
        for i in await session.scalars(select(Indicator).where(Indicator.project_id == project.id))
    }
    for code, points in values.items():
        indicator = indicators.get(code)
        if indicator is None:
            continue
        known = set(
            await session.scalars(
                select(IndicatorValue.period_end).where(IndicatorValue.indicator_id == indicator.id)
            )
        )
        for end, value in points:
            if end in known:
                continue
            session.add(
                IndicatorValue(
                    organization_id=project.organization_id,
                    indicator_id=indicator.id,
                    period_start=end.replace(day=1),
                    period_end=end,
                    value=Decimal(value),
                    source=indicator.source_of_verification,
                    recorded_by=user.id,
                )
            )


async def _feedback(session: AsyncSession, project: Project, user: User) -> None:
    if await session.scalar(select(FeedbackEntry.id).where(FeedbackEntry.project_id == project.id)):
        return
    for index, (channel, category, text, place, status) in enumerate(FEEDBACK, start=1):
        received = date(2026, 3 + (index * 8) // 10, 1 + (index * 7) % 27)
        done = status in ("responded", "closed")
        session.add(
            FeedbackEntry(
                organization_id=project.organization_id,
                project_id=project.id,
                reference=f"RET-{index:03d}",
                received_on=received,
                channel=FeedbackChannel(channel),
                category=FeedbackCategory(category),
                description=text,
                location=place,
                anonymous=True,
                status=FeedbackStatus(status),
                response="Réponse transmise lors de la réunion communautaire." if done else "",
                responded_on=received if done else None,
                closed_on=received if status == "closed" else None,
                created_by=user.id,
            )
        )


async def _lessons(session: AsyncSession, project: Project, user: User) -> None:
    if await session.scalar(select(Lesson.id).where(Lesson.project_id == project.id)):
        return
    for title, description, recommendation, tags in LESSONS:
        session.add(
            Lesson(
                organization_id=project.organization_id,
                project_id=project.id,
                title=title,
                description=description,
                recommendation=recommendation,
                tags=tags,
                created_by=user.id,
            )
        )


async def _expenses(
    session: AsyncSession, project: Project, items: list[tuple[str, int, date]]
) -> None:
    lines = {
        line.donor_line_code: line
        for line in await session.scalars(
            select(BudgetLine).where(BudgetLine.project_id == project.id)
        )
    }
    for code, amount, day in items:
        line = lines.get(code)
        reference = f"FAC-{code}-{day:%m%d}"
        if line is None or await session.scalar(
            select(Expense.id).where(
                Expense.budget_line_id == line.id, Expense.reference == reference
            )
        ):
            continue
        session.add(
            Expense(
                organization_id=project.organization_id,
                budget_line_id=line.id,
                amount=Decimal(amount),
                spent_on=day,
                reference=reference,
            )
        )


async def complete_main_project(session: AsyncSession, project: Project, user: User) -> None:
    nodes = await _nodes(session, project)
    await _approve_tors(session, project, nodes, user, date(2026, 1, 20))
    for run in MAIN_RUNS:
        # Le dernier rapport de formation professionnelle attend encore la relecture.
        status = ReportStatus.SUBMITTED if run[1].endswith("menuiserie") else ReportStatus.APPROVED
        await _add_run(session, project, nodes[run[0]], user, run, report=status)
    await _add_run(
        session,
        project,
        nodes[MAIN_IN_PROGRESS[0]],
        user,
        MAIN_IN_PROGRESS,
        completed=False,
        report=ReportStatus.DRAFT,
    )
    await _expenses(
        session,
        project,
        [
            ("1.1", 9600, date(2026, 11, 30)),
            ("2.2", 11800, date(2026, 8, 20)),
            ("3.1", 1750, date(2026, 10, 15)),
            ("9.1", 2700, date(2026, 11, 30)),
        ],
    )
    await _indicator_values(
        session,
        project,
        user,
        {
            "I1": [(date(2026, 9, 30), 49), (date(2026, 11, 30), 52)],
            "I3": [(date(2026, 9, 30), 58), (date(2026, 11, 30), 37)],
            "I4": [(date(2026, 9, 30), 83), (date(2026, 11, 30), 88)],
        },
    )
    await _feedback(session, project, user)
    await _lessons(session, project, user)


async def _project(
    session: AsyncSession, org_id: UUID, code: str, **values: Any
) -> tuple[Project, bool]:
    project = await session.scalar(
        select(Project).where(Project.organization_id == org_id, Project.code == code)
    )
    if project is not None:
        return project, False
    project = Project(organization_id=org_id, code=code, currency="USD", **values)
    session.add(project)
    await session.flush()
    return project, True


async def _tree(
    session: AsyncSession, project: Project, spec: list[tuple[str, NodeLevel, str, str | None]]
) -> dict[str, LogframeNode]:
    nodes: dict[str, LogframeNode] = {}
    for position, (code, level, title, parent) in enumerate(spec):
        node = LogframeNode(
            organization_id=project.organization_id,
            project_id=project.id,
            parent_id=nodes[parent].id if parent else None,
            level=level,
            code=code,
            title=title,
            position=position,
        )
        session.add(node)
        await session.flush()
        nodes[code] = node
    return nodes


async def add_closed_project(session: AsyncSession, org_id: UUID, user: User) -> None:
    project, created = await _project(
        session,
        org_id,
        CLOSED_CODE,
        title="Eau, hygiène et assainissement dans les écoles de Rutshuru",
        description="Projet clôturé de démonstration : toutes les activités sont réalisées.",
        donor="Bailleur de démonstration",
        start_date=date(2024, 9, 1),
        end_date=date(2025, 8, 31),
        status=ProjectStatus.CLOSED,
        zones=["Rutshuru", "Kiwanja"],
        target_groups=["Élèves du primaire", "Enseignants"],
    )
    if not created:
        return
    nodes = await _tree(
        session,
        project,
        [
            (
                "OG",
                NodeLevel.GOAL,
                "Réduire les maladies hydriques chez les élèves de Rutshuru",
                None,
            ),
            ("OS1", NodeLevel.OUTCOME, "Les élèves adoptent les bonnes pratiques d'hygiène", "OG"),
            ("R1", NodeLevel.OUTPUT, "12 écoles disposent de points d'eau et de latrines", "OS1"),
            ("A1.1", NodeLevel.ACTIVITY, "Construire des points d'eau et des latrines", "R1"),
            ("A1.2", NodeLevel.ACTIVITY, "Former les clubs d'hygiène scolaires", "R1"),
        ],
    )
    for activity, start, end in [
        ("A1.1", date(2024, 10, 1), date(2025, 3, 31)),
        ("A1.2", date(2025, 1, 1), date(2025, 6, 30)),
    ]:
        nodes[activity].planned_start, nodes[activity].planned_end = start, end
    lines = []
    for activity, code, label, category, qty, unit, cost in [
        ("A1.1", "1.1", "Points d'eau et latrines", "Travaux", 12, "école", 3500),
        ("A1.2", "1.2", "Formations des clubs d'hygiène", "Activités", 24, "session", 150),
    ]:
        line = BudgetLine(
            organization_id=org_id,
            project_id=project.id,
            activity_id=nodes[activity].id,
            donor_line_code=code,
            label=label,
            category=category,
            quantity=Decimal(qty),
            unit=unit,
            unit_cost=Decimal(cost),
            frequency=Decimal(1),
        )
        session.add(line)
        lines.append(line)
    await session.flush()
    for line, amount, day in [
        (lines[0], 41300, date(2025, 3, 28)),
        (lines[1], 3450, date(2025, 6, 20)),
    ]:
        session.add(
            Expense(
                organization_id=org_id,
                budget_line_id=line.id,
                amount=Decimal(amount),
                spent_on=day,
                reference=f"FAC-{line.donor_line_code}",
            )
        )
    await _approve_tors(session, project, nodes, user, date(2024, 9, 20))
    for run in [
        ("A1.1", "Réception des ouvrages, lot 1", date(2025, 1, 15), "Kiwanja", 0, 0, 640, 610, 18),
        (
            "A1.1",
            "Réception des ouvrages, lot 2",
            date(2025, 3, 25),
            "Rutshuru",
            0,
            0,
            720,
            690,
            22,
        ),
        ("A1.2", "Formation des clubs d'hygiène", date(2025, 5, 12), "Rutshuru", 14, 10, 96, 88, 6),
    ]:
        await _add_run(session, project, nodes[run[0]], user, run)
    for node_code, code, name, unit, base, target, value in [
        ("R1", "I1", "Écoles avec point d'eau et latrines fonctionnels", "écoles", 0, 12, 12),
        ("OS1", "I2", "Élèves qui se lavent les mains aux moments clés", "%", 22, 70, 74),
    ]:
        indicator = Indicator(
            organization_id=org_id,
            project_id=project.id,
            node_id=nodes[node_code].id,
            code=code,
            name=name,
            unit=unit,
            baseline=Decimal(base),
            target=Decimal(target),
            aggregation=Aggregation.LATEST,
            disaggregations=[],
            source_of_verification="Enquête de fin de projet",
            frequency="semestrielle",
        )
        session.add(indicator)
        await session.flush()
        session.add(
            IndicatorValue(
                organization_id=org_id,
                indicator_id=indicator.id,
                period_start=date(2025, 6, 1),
                period_end=date(2025, 8, 31),
                value=Decimal(value),
                source="Enquête de fin de projet",
                recorded_by=user.id,
            )
        )


async def add_draft_project(session: AsyncSession, org_id: UUID) -> None:
    project, created = await _project(
        session,
        org_id,
        DRAFT_CODE,
        title="Sécurité alimentaire et nutrition à Masisi",
        description="Projet en préparation, avant le démarrage.",
        donor="Bailleur de démonstration",
        start_date=date(2027, 2, 1),
        end_date=date(2028, 7, 31),
        status=ProjectStatus.DRAFT,
        zones=["Masisi"],
        target_groups=["Ménages avec enfants de moins de 5 ans"],
    )
    if created:
        await _tree(
            session,
            project,
            [
                ("OG", NodeLevel.GOAL, "Améliorer l'état nutritionnel des enfants de Masisi", None),
                ("OS1", NodeLevel.OUTCOME, "Les ménages diversifient leur alimentation", "OG"),
            ],
        )


async def seed_activity(session: AsyncSession) -> bool:
    """Complète l'organisation de démonstration ; False si le compte n'existe pas encore."""
    user = await session.scalar(select(User).where(User.email == DEMO_EMAIL))
    if user is None:
        return False
    org_id = await session.scalar(
        select(Membership.organization_id).where(Membership.user_id == user.id)
    )
    main = await session.scalar(
        select(Project).where(Project.organization_id == org_id, Project.code == MAIN_CODE)
    )
    if org_id is None or main is None:
        return False
    await complete_main_project(session, main, user)
    await add_closed_project(session, org_id, user)
    await add_draft_project(session, org_id)
    await session.commit()
    return True


async def main() -> None:
    async with system_session() as session:
        done = await seed_activity(session)
    print(
        "Organisation de démonstration complétée : projets en cours, clôturé et en préparation."
        if done
        else f"Lancez d'abord python -m app.scripts.seed (compte {DEMO_EMAIL})."
    )


if __name__ == "__main__":
    asyncio.run(main())

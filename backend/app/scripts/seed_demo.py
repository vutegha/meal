"""Organisation de démonstration LEDINX : dix projets fictifs entièrement renseignés.

    uv run python -m app.scripts.seed_demo

Crée le compte de la démonstration (DEMO_EMAIL, DEMO_PASSWORD), son équipe fictive et l'espace
LEDINX : projets en préparation, en cours et clôturés, chacun avec document de projet (Word)
et budget détaillé (Excel) importés, cadre logique, chronogramme et responsables, indicateurs
et valeurs, budget et dépenses, TdR, exécutions avec preuves (photo, compte rendu), rapports,
rapports trimestriels, formulaire de collecte et réponses, retours des communautés et leçons
apprises. Sans effet si le compte existe déjà.

Réservé à la base de démonstration (services `*-demo` de docker-compose, remise à zéro par
`app.scripts.demo_db`) : les données sont fictives et le mot de passe est public.
"""

import asyncio
import io
import random
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import system_session
from app.core.security import hash_password
from app.documents.storage import get_storage
from app.models import (
    ActivityExecution,
    Aggregation,
    BudgetLine,
    ChatMessage,
    CollectionForm,
    Evidence,
    EvidenceKind,
    ExecutionStatus,
    Expense,
    FeedbackCategory,
    FeedbackChannel,
    FeedbackEntry,
    FeedbackStatus,
    FormSubmission,
    Indicator,
    IndicatorValue,
    Lesson,
    LogframeNode,
    Membership,
    NarrativeReport,
    NodeLevel,
    Organization,
    PeriodicKind,
    PeriodicReport,
    Project,
    ProjectMember,
    ProjectStatus,
    ProjectTask,
    ReportStatus,
    Role,
    TaskStatus,
    TermsOfReference,
    TorStatus,
    User,
)
from app.scripts.demo_data import COMMON_FEEDBACK, DEMO_CHAT, PROJECTS, TEAM, Outcome, Spec
from app.scripts.demo_maps import seed_maps
from app.services import billing, documents, evidence
from app.services.organizations import create_organization
from app.services.proposals import month_end, month_start

ORG_NAME = "LEDINX"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# (tâche, résultat atteint, heures déclarées) : 4 le mois dernier, 2 ce mois-ci.
DEMO_TASKS: list[tuple[str, str, float]] = [
    (
        "Vérifier les listes de présence de la session",
        "Listes vérifiées et signées ; 3 doublons corrigés.",
        4,
    ),
    (
        "Saisir les fiches de collecte dans Trasséo",
        "42 fiches saisies et contrôlées.",
        6.5,
    ),
    (
        "Animer la réunion de restitution communautaire",
        "Réunion tenue avec 35 participants ; PV partagé.",
        5,
    ),
    (
        "Photographier les réalisations pour le rapport",
        "12 photos avec consentement, jointes à l'exécution.",
        2.5,
    ),
    (
        "Mettre à jour le suivi des bénéficiaires",
        "Base à jour : 18 nouveaux ménages enregistrés.",
        3,
    ),
    (
        "Relancer les comités pour les pièces justificatives",
        "4 comités relancés, 3 dossiers reçus.",
        2,
    ),
]


def _at(day: date, hour: int = 10) -> datetime:
    return datetime.combine(day, time(hour), tzinfo=UTC)


def _between(rng: random.Random, start: date, end: date) -> date:
    days = max(0, (end - start).days)
    return start + timedelta(days=rng.randint(0, days))


def _usd(value: float) -> str:
    return f"{value:,.0f}".replace(",", " ") + " USD"


class Builder:
    """Remplit un projet à partir de sa description (demo_data.Spec)."""

    def __init__(
        self,
        session: AsyncSession,
        org: Organization,
        spec: Spec,
        people: list[User],
        demo: User,
        today: date,
    ) -> None:
        self.session, self.org, self.spec, self.people, self.demo = session, org, spec, people, demo
        self.today = today
        self.rng = random.Random(spec.code)
        self.start = month_start(today.replace(day=1), spec.start + 1)
        self.end = month_end(self.start, spec.months)
        self.closed = spec.status == "closed"
        self.draft = spec.status == "draft"
        self.manager = people[spec.manager]
        self.meal = people[spec.meal]
        self.finance = people[4]
        self.field = [people[5], people[6]]
        self.nodes: list[LogframeNode] = []
        self.activities: list[tuple[LogframeNode, tuple[str, str, int, int]]] = []
        self.lines: dict[UUID, BudgetLine] = {}
        self.executions: list[ActivityExecution] = []

    # ------------------------------------------------------------------ état d'avancement

    def progress(self, day: date | None = None) -> float:
        day = day or self.today
        if self.draft or day <= self.start:
            return 0.0
        total = (self.end - self.start).days
        return min(1.0, (day - self.start).days / total)

    def place(self, index: int) -> str:
        return self.spec.zones[index % len(self.spec.zones)]

    # ------------------------------------------------------------------ projet et cadre logique

    async def build(self) -> Project:
        spec = self.spec
        project = Project(
            organization_id=self.org.id,
            code=spec.code,
            title=spec.title,
            description=spec.context,
            donor=spec.donor,
            start_date=self.start,
            end_date=self.end,
            currency="USD",
            status=ProjectStatus(spec.status),
            zones=spec.zones,
            target_groups=spec.targets,
        )
        self.session.add(project)
        await self.session.flush()
        self.project = project
        team = {self.demo.id, self.manager.id, self.meal.id, self.finance.id}
        team |= {person.id for person in self.field}
        for user_id in team:
            self.session.add(
                ProjectMember(organization_id=self.org.id, project_id=project.id, user_id=user_id)
            )
        await self._logframe()
        await self._budget()
        await self._documents()
        await self._tors()
        if not self.draft:
            await self._executions()
            await self._indicator_values()
            await self._expenses()
            await self._periodic_reports()
            await self._form()
            await self._feedback()
            await self._lessons()
        if not self.draft and not self.closed:
            await self._tasks()
        await self.session.flush()
        return project

    async def _tasks(self) -> None:
        """Tâches de l'équipe terminées le mois dernier et ce mois-ci, avec résultat et heures
        déclarées, plus une tâche encore ouverte par personne : alimente le timesheet."""
        last_month = (self.today.replace(day=1) - timedelta(days=1)).replace(day=1)
        people = [*self.field, self.meal]
        activities = [node for node, _ in self.activities]
        for p_index, person in enumerate(people):
            for t_index, (title, result, hours) in enumerate(DEMO_TASKS):
                activity = activities[(p_index + t_index) % len(activities)]
                # Chaque projet n'en garde qu'une partie, à des dates propres.
                if self.rng.random() < 0.6:
                    continue
                month = last_month if t_index < 4 else self.today.replace(day=1)
                assigned = month + timedelta(
                    days=1 + 6 * (t_index % 4) + p_index + self.rng.randint(0, 3)
                )
                if assigned >= self.today:
                    continue
                done = min(assigned + timedelta(days=self.rng.randint(0, 4)), self.today)
                declared = None if (t_index + p_index) % 5 == 4 else Decimal(str(hours))
                self.session.add(
                    ProjectTask(
                        organization_id=self.org.id,
                        project_id=self.project.id,
                        title=title,
                        assignee_id=person.id,
                        created_by_id=self.manager.id,
                        activity_id=activity.id,
                        due_on=assigned + timedelta(days=5),
                        created_at=_at(assigned, 9),
                        assigned_at=_at(assigned, 9),
                        done_at=_at(done, 16),
                        done_by_id=person.id,
                        result=result,
                        hours_spent=declared,
                    )
                )
            self.session.add(
                ProjectTask(
                    organization_id=self.org.id,
                    project_id=self.project.id,
                    title="Préparer la mission de suivi du mois prochain",
                    assignee_id=person.id,
                    created_by_id=self.manager.id,
                    due_on=self.today + timedelta(days=10),
                    assigned_at=_at(self.today - timedelta(days=2), 9),
                )
            )

    async def _node(
        self, level: NodeLevel, code: str, title: str, parent: LogframeNode | None, position: int
    ) -> LogframeNode:
        node = LogframeNode(
            organization_id=self.org.id,
            project_id=self.project.id,
            parent_id=parent.id if parent else None,
            level=level,
            code=code,
            title=title,
            position=position,
        )
        self.session.add(node)
        await self.session.flush()
        self.nodes.append(node)
        return node

    async def _indicator(
        self,
        node: LogframeNode,
        code: str,
        spec: tuple[str, str, int, int],
        aggregation: Aggregation,
        frequency: str,
    ) -> None:
        name, unit, base, target = spec
        self.session.add(
            Indicator(
                organization_id=self.org.id,
                project_id=self.project.id,
                node_id=node.id,
                code=code,
                name=name,
                unit=unit,
                baseline=Decimal(base),
                target=Decimal(target),
                aggregation=aggregation,
                disaggregations=["sexe"] if aggregation == Aggregation.SUM else [],
                source_of_verification=(
                    "Listes de présence et fiches de suivi"
                    if aggregation == Aggregation.SUM
                    else "Enquête de base, enquêtes de suivi et évaluation finale"
                ),
                collection_method=(
                    "Comptage à chaque activité"
                    if aggregation == Aggregation.SUM
                    else "Enquête auprès d'un échantillon de ménages"
                ),
                frequency=frequency,
                owner_id=self.meal.id,
            )
        )

    async def _logframe(self) -> None:
        spec = self.spec
        goal = await self._node(NodeLevel.GOAL, "OG", spec.goal, None, 0)
        count = sum(len(output.activities) for o in spec.outcomes for output in o.outputs)
        index = 0
        for o_index, outcome in enumerate(spec.outcomes, start=1):
            o_node = await self._node(
                NodeLevel.OUTCOME, f"OS{o_index}", outcome.title, goal, o_index
            )
            await self._indicator(
                o_node, f"I{o_index}", outcome.indicator, Aggregation.LATEST, "semestrielle"
            )
            for r_index, output in enumerate(outcome.outputs, start=1):
                code = f"R{o_index}.{r_index}"
                r_node = await self._node(NodeLevel.OUTPUT, code, output.title, o_node, r_index)
                name, unit, target = output.indicator
                await self._indicator(
                    r_node,
                    f"I{code[1:]}",
                    (name, unit, 0, target),
                    Aggregation.SUM,
                    "trimestrielle",
                )
                for a_index, activity in enumerate(output.activities, start=1):
                    a_node = await self._node(
                        NodeLevel.ACTIVITY, f"A{code[1:]}.{a_index}", activity[0], r_node, a_index
                    )
                    self._schedule(a_node, index, count)
                    self.activities.append((a_node, activity))
                    index += 1

    def _schedule(self, node: LogframeNode, index: int, count: int) -> None:
        months = self.spec.months
        first = 1 + index * max(1, months - 4) // count
        last = min(months, first + max(2, months // 4))
        node.planned_start = month_start(self.start, first)
        node.planned_end = month_end(self.start, last)
        # Responsables : agents de terrain, chargé·e MEAL et chef·fe de projet, à tour de rôle.
        owners = [*self.field, self.meal, self.manager]
        node.responsible_id = owners[index % len(owners)].id
        late = (
            not self.closed
            and index % 2 == 0
            and self.today - timedelta(days=75) < node.planned_end < self.today
        )
        if late:
            # Quelques activités en retard : la démonstration montre les rappels et l'escalade.
            node.status = TaskStatus.IN_PROGRESS
        elif self.closed or node.planned_end < self.today:
            node.status, node.actual_end = TaskStatus.DONE, node.planned_end
            # Heures déclarées par le responsable en terminant (timesheet mensuel).
            node.hours_spent = Decimal(8 * (2 + index % 5))
        elif not self.draft and node.planned_start <= self.today:
            node.status = TaskStatus.IN_PROGRESS
        else:
            node.status = TaskStatus.TODO
        if node.status != TaskStatus.TODO:
            node.actual_start = node.planned_start

    # ------------------------------------------------------------------ budget et documents

    async def _budget(self) -> None:
        months = self.spec.months
        for position, (node, (title, unit, qty, cost)) in enumerate(self.activities):
            line = BudgetLine(
                organization_id=self.org.id,
                project_id=self.project.id,
                activity_id=node.id,
                donor_line_code=f"{position // 2 + 1}.{position % 2 + 1}",
                label=title,
                category=["Activités", "Équipements", "Activités", "Travaux"][position % 4]
                if unit not in ("enseignant", "sage-femme", "relais", "technicien", "artisan")
                else "Formation",
                quantity=Decimal(qty),
                unit=unit,
                unit_cost=Decimal(cost),
                frequency=Decimal(1),
            )
            self.session.add(line)
            self.lines[node.id] = line
        for code, label, category, unit, qty, cost in [
            ("9.1", "Coordination et personnel du projet", "Personnel", "mois", months, 3200),
            ("9.2", "Suivi-évaluation et redevabilité", "Suivi-évaluation", "mois", months, 650),
            ("9.3", "Bureau, véhicules et communication", "Support", "mois", months, 900),
        ]:
            line = BudgetLine(
                organization_id=self.org.id,
                project_id=self.project.id,
                donor_line_code=code,
                label=label,
                category=category,
                quantity=Decimal(qty),
                unit=unit,
                unit_cost=Decimal(cost),
                frequency=Decimal(1),
            )
            self.session.add(line)
            self.lines[UUID(int=int(code.replace(".", "")))] = line
        await self.session.flush()

    def _total_budget(self) -> float:
        return sum(float(line.quantity * line.unit_cost) for line in self.lines.values())

    async def _documents(self) -> None:
        for filename, mime, data in [
            (f"Document de projet {self.spec.code}.docx", DOCX, self._project_document()),
            (f"Budget détaillé {self.spec.code}.xlsx", XLSX, self._budget_workbook()),
        ]:
            await documents.ingest(
                self.session,
                project=self.project,
                filename=filename,
                content_type=mime,
                data=data,
                uploaded_by=self.manager.id,
            )

    def _project_document(self) -> bytes:
        from docx import Document

        spec = self.spec
        doc = Document()
        doc.add_heading(spec.title, 0)
        doc.add_paragraph(
            f"Code : {spec.code} · Secteur : {spec.sector} · Bailleur : {spec.donor}\n"
            f"Période : du {self.start:%d/%m/%Y} au {self.end:%d/%m/%Y} ({spec.months} mois) · "
            f"Zones : {', '.join(spec.zones)}\n"
            f"Organisation de mise en œuvre : {ORG_NAME} (organisation fictive de démonstration)"
        )
        doc.add_heading("1. Résumé", 1)
        doc.add_paragraph(
            f"{spec.context} Le projet vise à : {spec.goal.lower()}. Il cible "
            f"{', '.join(t.lower() for t in spec.targets)} dans les zones de "
            f"{', '.join(spec.zones)}, pour un budget total de {_usd(self._total_budget())}."
        )
        doc.add_heading("2. Contexte et justification", 1)
        doc.add_paragraph(spec.context)
        doc.add_paragraph(
            "Les consultations menées avec les communautés, les autorités locales et les services "
            "techniques pendant la phase de conception ont permis d'identifier les besoins "
            "prioritaires et les groupes les plus vulnérables. Le projet s'appuie sur les leçons "
            f"des interventions précédentes de {ORG_NAME} dans la région."
        )
        doc.add_heading("3. Objectifs et résultats attendus", 1)
        doc.add_paragraph(f"Objectif général : {spec.goal}.")
        for o_index, outcome in enumerate(spec.outcomes, start=1):
            doc.add_paragraph(
                f"Objectif spécifique {o_index} : {outcome.title}.", style="List Bullet"
            )
            for r_index, output in enumerate(outcome.outputs, start=1):
                doc.add_paragraph(
                    f"Résultat {o_index}.{r_index} : {output.title}.", style="List Bullet 2"
                )
        doc.add_heading("4. Cadre logique", 1)
        table = doc.add_table(rows=1, cols=4)
        table.style = "Table Grid"
        for cell, text in zip(
            table.rows[0].cells,
            ["Niveau", "Intitulé", "Indicateur", "Base → cible"],
            strict=True,
        ):
            cell.text = text
        for row in self._logframe_rows(spec.outcomes):
            cells = table.add_row().cells
            for cell, text in zip(cells, row, strict=True):
                cell.text = text
        doc.add_heading("5. Activités et approche de mise en œuvre", 1)
        for node, (title, unit, qty, _cost) in self.activities:
            doc.add_paragraph(
                f"{node.code} {title} ({qty} {unit}s), du {node.planned_start:%m/%Y} au "
                f"{node.planned_end:%m/%Y}.",
                style="List Bullet",
            )
        doc.add_paragraph(
            "La mise en œuvre est localisée : les activités sont planifiées avec les comités "
            "locaux, dans les langues locales (swahili, lingala ou mashi selon la zone), et les "
            "horaires tiennent compte des marchés et des travaux des champs."
        )
        doc.add_heading("6. Suivi, évaluation, redevabilité et apprentissage", 1)
        doc.add_paragraph(
            "Les indicateurs sont suivis dans Trasséo : comptages à chaque activité, enquêtes "
            "semestrielles et évaluation finale. Un mécanisme de plaintes et retours (ligne "
            "verte, SMS, boîtes à suggestions, réunions communautaires) est ouvert dès le "
            "démarrage. Les leçons apprises sont revues chaque trimestre avec l'équipe."
        )
        doc.add_heading("7. Budget résumé", 1)
        for line in self.lines.values():
            doc.add_paragraph(
                f"{line.donor_line_code} {line.label} : "
                f"{_usd(float(line.quantity * line.unit_cost))}",
                style="List Bullet",
            )
        doc.add_paragraph(f"Total : {_usd(self._total_budget())}.")
        doc.add_heading("8. Risques et mesures d'atténuation", 1)
        for risk in [
            "Insécurité dans certaines zones : suivi quotidien et plans de contingence.",
            "Hausse des prix : clause de révision avec le bailleur et achats groupés.",
            "Faible participation des femmes : horaires adaptés et animatrices.",
        ]:
            doc.add_paragraph(risk, style="List Bullet")
        buffer = io.BytesIO()
        doc.save(buffer)
        return buffer.getvalue()

    def _logframe_rows(self, outcomes: list[Outcome]) -> list[list[str]]:
        rows = [["Objectif général", self.spec.goal, "", ""]]
        for o_index, outcome in enumerate(outcomes, start=1):
            name, unit, base, target = outcome.indicator
            rows.append([f"OS{o_index}", outcome.title, name, f"{base} → {target} {unit}"])
            for r_index, output in enumerate(outcome.outputs, start=1):
                name, unit, target = output.indicator
                rows.append([f"R{o_index}.{r_index}", output.title, name, f"0 → {target} {unit}"])
        return rows

    def _budget_workbook(self) -> bytes:
        from openpyxl import Workbook

        book = Workbook()
        sheet = book.active
        assert sheet is not None
        sheet.title = "Budget"
        sheet.append(
            ["Code", "Libellé", "Catégorie", "Unité", "Quantité", "Coût unitaire", "Total"]
        )
        for line in self.lines.values():
            sheet.append(
                [
                    line.donor_line_code,
                    line.label,
                    line.category,
                    line.unit,
                    float(line.quantity),
                    float(line.unit_cost),
                    float(line.quantity * line.unit_cost),
                ]
            )
        sheet.append(["", "Total", "", "", "", "", self._total_budget()])
        buffer = io.BytesIO()
        book.save(buffer)
        return buffer.getvalue()

    # ------------------------------------------------------------------ TdR

    def _tor_sections(
        self, node: LogframeNode, activity: tuple[str, str, int, int]
    ) -> list[dict[str, Any]]:
        title, unit, qty, cost = activity
        spec = self.spec
        place = ", ".join(spec.zones)
        content = {
            "contexte": f"{spec.context} L'activité « {title} » contribue au résultat du cadre "
            f"logique auquel elle est rattachée ({node.code}).",
            "objectifs": f"{title} pour {', '.join(t.lower() for t in spec.targets[:2])}.",
            "resultats": f"{qty} {unit}s réalisés, dans le respect du calendrier et du budget.",
            "methodologie": "Approche participative : préparation avec les comités locaux, "
            "sessions en petits groupes dans la langue locale, suivi sur le terrain.",
            "participants": f"Sélection avec les comités locaux selon des critères de "
            f"vulnérabilité ; au moins 50 % de femmes. Groupes visés : {', '.join(spec.targets)}.",
            "lieu_calendrier": f"{place}, du {node.planned_start:%d/%m/%Y} au "
            f"{node.planned_end:%d/%m/%Y}.",
            "budget": f"{qty} × {cost} USD = {_usd(qty * cost)} (ligne budgétaire du projet).",
            "roles": "Le responsable de l'activité organise et rend compte ; la chargée MEAL "
            "vérifie les données ; le service financier contrôle les dépenses.",
            "suivi": "Listes de présence, fiches de suivi et photos versées comme preuves dans "
            "Trasséo ; indicateur du résultat mis à jour après chaque séance.",
            "redevabilite": "Présentation du mécanisme de plaintes à chaque séance ; code de "
            "conduite signé par l'équipe ; consentement avant toute photo.",
            "risques": "Retards liés aux pluies ou à l'insécurité : calendrier ajusté avec les "
            "comités et plans de repli.",
            "livrables": "Rapport d'activité, listes de présence, photos, mise à jour des "
            "indicateurs.",
        }
        from app.services.tor import DEFAULT_SECTIONS

        return [{"key": k, "title": t, "content": content[k]} for k, t in DEFAULT_SECTIONS]

    async def _tors(self) -> None:
        horizon = self.today + timedelta(days=45)
        for index, (node, activity) in enumerate(self.activities):
            assert node.planned_start is not None
            if self.draft:
                status = TorStatus.SUBMITTED if index == 0 else TorStatus.DRAFT
                if index > 2:
                    continue
            elif node.planned_start <= self.today:
                status = TorStatus.APPROVED
            elif node.planned_start <= horizon:
                status = TorStatus.SUBMITTED
            else:
                continue
            approved = status == TorStatus.APPROVED
            submitted = status != TorStatus.DRAFT
            day = node.planned_start - timedelta(days=14)
            self.session.add(
                TermsOfReference(
                    organization_id=self.org.id,
                    project_id=self.project.id,
                    activity_id=node.id,
                    title=f"TdR : {activity[0]}",
                    status=status,
                    sections=self._tor_sections(node, activity),
                    created_by=self.manager.id,
                    submitted_by=self.manager.id if submitted else None,
                    submitted_at=_at(day) if submitted else None,
                    approved_by=self.demo.id if approved else None,
                    approved_at=_at(day + timedelta(days=2)) if approved else None,
                )
            )

    # ------------------------------------------------------------------ exécutions et preuves

    def _participants(self) -> dict[str, int]:
        rng = self.rng
        children = self.spec.sector in ("Éducation", "Protection", "Eau, hygiène et assainissement")
        women, men = rng.randint(25, 110), rng.randint(10, 70)
        girls = rng.randint(30, 120) if children else 0
        boys = rng.randint(25, 100) if children else 0
        return {
            "women": women,
            "men": men,
            "girls": girls,
            "boys": boys,
            "with_disability": max(1, (women + men + girls + boys) // 30),
        }

    async def _executions(self) -> None:
        ongoing_added = False
        for index, (node, activity) in enumerate(self.activities):
            assert node.planned_start is not None and node.planned_end is not None
            if node.planned_start > self.today - timedelta(days=10):
                continue
            last = min(node.planned_end, self.today - timedelta(days=6))
            span = (last - node.planned_start).days
            dates = [node.planned_start + timedelta(days=max(3, span // 5))]
            if node.status == TaskStatus.DONE or span > 120:
                dates.append(node.planned_start + timedelta(days=max(10, span * 7 // 10)))
            for number, day in enumerate(dates, start=1):
                await self._run(
                    node, activity, f"{activity[0]} : session {number}", day, index + number
                )
            if node.status == TaskStatus.IN_PROGRESS and not ongoing_added:
                ongoing_added = True
                await self._run(
                    node,
                    activity,
                    f"{activity[0]} : session en cours",
                    self.today - timedelta(days=2),
                    index + 7,
                    completed=False,
                )

    async def _run(
        self,
        node: LogframeNode,
        activity: tuple[str, str, int, int],
        title: str,
        day: date,
        index: int,
        *,
        completed: bool = True,
    ) -> None:
        place = self.place(index)
        participants = self._participants()
        author = self.field[index % 2]
        execution = ActivityExecution(
            organization_id=self.org.id,
            project_id=self.project.id,
            activity_id=node.id,
            title=title[:300],
            start_date=day,
            end_date=day + timedelta(days=1) if completed else None,
            location=place,
            participants=participants,
            notes=(
                f"Séance animée à {place} avec les comités locaux. Bonne participation des "
                "femmes ; quelques retards dus à l'état des routes."
            ),
            status=ExecutionStatus.COMPLETED if completed else ExecutionStatus.IN_PROGRESS,
            created_by=author.id,
        )
        self.session.add(execution)
        await self.session.flush()
        self.executions.append(execution)
        await self._evidence(execution, activity[0], place, day, author, photo=True)
        if not completed:
            return
        await self._evidence(execution, activity[0], place, day, author, photo=False)
        approved = day < self.today - timedelta(days=30)
        total = sum(v for k, v in participants.items() if k != "with_disability")
        self.session.add(
            NarrativeReport(
                organization_id=self.org.id,
                project_id=self.project.id,
                execution_id=execution.id,
                title=f"Rapport : {title}"[:300],
                status=ReportStatus.APPROVED if approved else ReportStatus.SUBMITTED,
                sections=self._report_sections(activity[0], place, day, participants, total),
                sources=[
                    {"ref": "S1", "label": "Saisie de l'exécution et notes de terrain"},
                    {"ref": "S2", "label": f"Compte rendu {place} {day:%d-%m-%Y}.pdf"},
                ],
                created_by=author.id,
                submitted_by=author.id,
                submitted_at=_at(day + timedelta(days=3)),
                approved_by=self.manager.id if approved else None,
                approved_at=_at(day + timedelta(days=6)) if approved else None,
            )
        )

    def _report_sections(
        self, title: str, place: str, day: date, people: dict[str, int], total: int
    ) -> list[dict[str, Any]]:
        from app.services.report import REPORT_SECTIONS

        content = {
            "resume": f"« {title} » s'est tenue à {place} le {day:%d/%m/%Y} avec {total} "
            "participants [S1].",
            "contexte": f"L'activité s'inscrit dans le projet {self.spec.code} : "
            f"{self.spec.goal.lower()} [S1].",
            "deroulement": "Accueil et rappel des objectifs, travaux en petits groupes, "
            "démonstrations pratiques puis évaluation à chaud [S2].",
            "participants": f"{people['women']} femmes, {people['men']} hommes, "
            f"{people['girls']} filles et {people['boys']} garçons, dont "
            f"{people['with_disability']} personnes en situation de handicap [S1].",
            "resultats": "Les objectifs de la séance ont été atteints ; les participants ont "
            "restitué les messages clés [S2].",
            "ecarts": "Légère baisse de participation des hommes, occupés aux travaux des champs "
            "[S2].",
            "budget": "Dépenses conformes à la ligne budgétaire de l'activité [S1].",
            "difficultes": "Routes difficiles après les pluies : départ avancé d'une heure [S2].",
            "redevabilite": "Le mécanisme de plaintes a été présenté ; deux suggestions reçues "
            "[S2].",
            "lecons": "Prévenir les participants deux jours avant par les relais "
            "communautaires [S2].",
        }
        return [{"key": k, "title": t, "content": content[k]} for k, t in REPORT_SECTIONS]

    async def _evidence(
        self,
        execution: ActivityExecution,
        title: str,
        place: str,
        day: date,
        author: User,
        *,
        photo: bool,
    ) -> None:
        if photo:
            data, kind = _photo(title, place, day, self.rng), EvidenceKind.PHOTO
            filename = f"Photo {place} {day:%d-%m-%Y}.jpg"
            caption = f"{title}, {place}"
        else:
            data = _minutes(self.spec, title, place, day, execution.participants)
            filename, kind = f"Compte rendu {place} {day:%d-%m-%Y}.pdf", EvidenceKind.MINUTES
            caption = "Compte rendu de la séance"
        processed = await evidence.process(data, filename, None)
        prefix = f"{self.org.id}/{self.project.id}/executions/{execution.id}/{execution.id.hex[:8]}"
        key = f"{prefix}-{'photo.jpg' if photo else 'cr.pdf'}"
        stored = processed.stored or data
        storage = get_storage()
        await storage.put(key, stored, processed.content_type)
        thumbnail_key = ""
        if processed.thumbnail:
            thumbnail_key = f"{prefix}-vignette.webp"
            await storage.put(thumbnail_key, processed.thumbnail, "image/webp")
        self.session.add(
            Evidence(
                organization_id=self.org.id,
                project_id=self.project.id,
                execution_id=execution.id,
                kind=kind,
                filename=filename,
                content_type=processed.content_type,
                size_bytes=len(stored),
                sha256=processed.sha256,
                storage_key=key,
                thumbnail_key=thumbnail_key,
                caption=caption,
                taken_at=_at(day, 11),
                consent_given=photo,
                consent_method="community" if photo else "",
                consent_recorded_by=author.id if photo else None,
                consent_recorded_at=_at(day, 11) if photo else None,
                text=processed.text,
                page_count=processed.page_count,
                uploaded_by=author.id,
                extra=processed.extra,
            )
        )

    # ------------------------------------------------------------------ indicateurs et budget

    def _quarters(self) -> list[tuple[date, date]]:
        stop = min(self.today, self.end)
        periods: list[tuple[date, date]] = []
        month = 1
        while True:
            first, last = month_start(self.start, month), month_end(self.start, month + 2)
            if last > stop:
                break
            periods.append((first, last))
            month += 3
        return periods

    async def _indicator_values(self) -> None:
        indicators = list(
            await self.session.scalars(
                select(Indicator).where(Indicator.project_id == self.project.id)
            )
        )
        quarters = self._quarters()
        if not quarters:
            # Projet démarré depuis moins de trois mois : valeur du mois écoulé.
            last = month_end(self.today.replace(day=1), 0)
            if last <= self.start:
                return
            quarters = [(self.start, last)]
        for indicator in indicators:
            base, target = float(indicator.baseline or 0), float(indicator.target or 0)
            factor = self.rng.uniform(0.95, 1.12) if self.closed else self.rng.uniform(0.85, 1.05)
            previous = 0.0
            for position, (first, last) in enumerate(quarters):
                share = self.progress(last)
                if indicator.aggregation == Aggregation.SUM:
                    cumulative = round(target * share * factor)
                    value = max(0, cumulative - previous)
                    previous = cumulative
                else:
                    # Mesure semestrielle (et au dernier trimestre).
                    if position % 2 == 0 and position != len(quarters) - 1:
                        continue
                    value = round(base + (target - base) * share * factor, 1)
                women = round(value * 0.58)
                # Total, puis sa ventilation par sexe (une ligne par catégorie), comme la saisie
                # « Saisir une valeur » : seules les valeurs totales comptent pour l'atteinte.
                parts: list[tuple[dict[str, str], Decimal]] = [({}, Decimal(str(value)))]
                if indicator.aggregation == Aggregation.SUM:
                    parts += [
                        ({"sexe": "Femmes"}, Decimal(women)),
                        ({"sexe": "Hommes"}, Decimal(round(value) - women)),
                    ]
                for disaggregation, amount in parts:
                    self.session.add(
                        IndicatorValue(
                            organization_id=self.org.id,
                            indicator_id=indicator.id,
                            period_start=first,
                            period_end=last,
                            value=amount,
                            disaggregation=disaggregation,
                            source=indicator.source_of_verification,
                            recorded_by=self.meal.id,
                        )
                    )

    async def _expenses(self) -> None:
        number = 0
        for key, line in self.lines.items():
            planned = float(line.quantity * line.unit_cost)
            node = next((n for n, _ in self.activities if n.id == key), None)
            if node is None:
                share = self.progress() * self.rng.uniform(0.9, 1.0)
                window = (self.start, min(self.today, self.end))
            else:
                assert node.planned_start is not None and node.planned_end is not None
                if node.planned_start > self.today:
                    continue
                stop = min(self.today, node.planned_end)
                elapsed = (stop - node.planned_start).days / max(
                    1, (node.planned_end - node.planned_start).days
                )
                share = min(1.0, elapsed) * self.rng.uniform(0.82, 1.04)
                window = (node.planned_start, stop)
            spent = planned * share
            if spent < 1:
                continue
            parts = 3 if spent > 8000 else 2 if spent > 1500 else 1
            for part in range(parts):
                number += 1
                day = _between(self.rng, *window)
                self.session.add(
                    Expense(
                        organization_id=self.org.id,
                        budget_line_id=line.id,
                        amount=Decimal(f"{spent / parts:.2f}"),
                        spent_on=day,
                        reference=f"PC-{self.spec.code[:3]}-{number:04d}",
                        description=f"{line.label} ({part + 1}/{parts})",
                    )
                )

    # ------------------------------------------------------------------ rapports trimestriels

    async def _periodic_reports(self) -> None:
        from app.services.periodic import PERIODIC_SECTIONS

        quarters = self._quarters()[-2:]
        reports: list[tuple[PeriodicKind, date, date, str]] = [
            (PeriodicKind.QUARTERLY, first, last, f"Rapport trimestriel {first:%m/%Y}–{last:%m/%Y}")
            for first, last in quarters
        ]
        if self.closed:
            reports.append((PeriodicKind.DONOR, self.start, self.end, "Rapport final au bailleur"))
        for position, (kind, first, last, title) in enumerate(reports):
            # Dernier rapport en attente de validation dans deux projets seulement.
            latest = (
                position == len(reports) - 1
                and not self.closed
                and self.spec.code in ("FEM-GO-01", "SAN-BE-03")
            )
            share = round(self.progress(last) * 100)
            content = {
                "resume": f"Sur la période, le projet a atteint environ {share} % de son "
                "avancement prévu ; les activités clés se sont tenues dans toutes les zones [S1].",
                "contexte": f"{self.spec.context} [S1]",
                "progres": "Les résultats progressent comme prévu ; les indicateurs de résultats "
                "sont présentés dans le tableau de suivi [S1].",
                "activites": "Séances de formation, distributions et suivis à domicile "
                "réalisés ; voir les rapports d'activité [S2].",
                "indicateurs": "La plupart des indicateurs sont dans la trajectoire prévue ; deux "
                "sont en retard du fait de l'accès aux sites [S1].",
                "budget": f"Taux d'exécution budgétaire d'environ {share} % [S1].",
                "redevabilite": "Les retours reçus ont été traités dans les délais ; un cas "
                "sensible a été référé selon la procédure [S3].",
                "difficultes": "Pluies et insécurité ponctuelle ; activités décalées de deux "
                "semaines dans une zone [S2].",
                "lecons": "Planifier avec les comités locaux améliore la participation [S2].",
                "perspectives": "Poursuite des activités selon le chronogramme et préparation "
                "de l'enquête semestrielle."
                if not self.closed
                else "Clôture et passation aux partenaires locaux.",
            }
            self.session.add(
                PeriodicReport(
                    organization_id=self.org.id,
                    project_id=self.project.id,
                    kind=kind,
                    period_start=first,
                    period_end=last,
                    title=title,
                    status=ReportStatus.SUBMITTED if latest else ReportStatus.APPROVED,
                    sections=[
                        {"key": k, "title": t, "content": content[k]} for k, t in PERIODIC_SECTIONS
                    ],
                    sources=[
                        {"ref": "S1", "label": "Indicateurs et budget du projet"},
                        {"ref": "S2", "label": "Rapports d'activité de la période"},
                        {"ref": "S3", "label": "Registre des plaintes et retours"},
                    ],
                    created_by=self.meal.id,
                    submitted_by=self.meal.id,
                    submitted_at=_at(last + timedelta(days=10)),
                    approved_by=None if latest else self.manager.id,
                    approved_at=None if latest else _at(last + timedelta(days=15)),
                )
            )

    # ------------------------------------------------------------------ collecte, retours, leçons

    async def _form(self) -> None:
        form = CollectionForm(
            organization_id=self.org.id,
            project_id=self.project.id,
            title="Enquête de satisfaction des participants",
            description="Questionnaire court rempli après chaque activité.",
            status="closed" if self.closed else "published",
            fields=[
                {"key": "zone", "label": "Zone", "type": "select", "options": self.spec.zones},
                {"key": "age", "label": "Âge", "type": "integer", "required": True},
                {
                    "key": "sexe",
                    "label": "Sexe",
                    "type": "select",
                    "options": ["Femme", "Homme"],
                    "required": True,
                },
                {"key": "utile", "label": "L'activité vous a-t-elle été utile ?", "type": "yesno"},
                {
                    "key": "note",
                    "label": "Satisfaction",
                    "type": "select",
                    "options": ["Très satisfait", "Satisfait", "Peu satisfait"],
                },
                {"key": "commentaire", "label": "Commentaire", "type": "text"},
            ],
            created_by=self.meal.id,
        )
        self.session.add(form)
        await self.session.flush()
        comments = [
            "Très bonne formation.",
            "Les horaires étaient adaptés.",
            "Il faudrait plus de séances pratiques.",
            "Le lieu était trop loin.",
            "",
        ]
        for number in range(14):
            day = _between(self.rng, self.start, min(self.today, self.end))
            zone = self.place(number)
            self.session.add(
                FormSubmission(
                    organization_id=self.org.id,
                    project_id=self.project.id,
                    form_id=form.id,
                    answers={
                        "zone": zone,
                        "age": self.rng.randint(18, 60),
                        "sexe": "Femme" if self.rng.random() < 0.6 else "Homme",
                        "utile": self.rng.random() < 0.9,
                        "note": self.rng.choice(
                            ["Très satisfait", "Très satisfait", "Satisfait", "Peu satisfait"]
                        ),
                        "commentaire": self.rng.choice(comments),
                    },
                    location=zone,
                    collected_at=_at(day, 14),
                    submitted_by=self.field[number % 2].id,
                )
            )

    async def _feedback(self) -> None:
        entries = [(c, k, t, False) for c, k, t in self.spec.feedback] + COMMON_FEEDBACK
        stop = min(self.today, self.end)
        for number, (channel, category, text, sensitive) in enumerate(entries, start=1):
            received = _between(self.rng, self.start + timedelta(days=20), stop)
            if sensitive:
                received = stop - timedelta(days=4) if not self.closed else received
            age = (self.today - received).days
            if sensitive and not self.closed:
                status = FeedbackStatus.IN_PROGRESS
            elif age > 45 or self.closed:
                status = FeedbackStatus.CLOSED
            elif age > 12:
                status = FeedbackStatus.RESPONDED
            else:
                status = FeedbackStatus.RECEIVED
            done = status in (FeedbackStatus.RESPONDED, FeedbackStatus.CLOSED)
            self.session.add(
                FeedbackEntry(
                    organization_id=self.org.id,
                    project_id=self.project.id,
                    reference=f"RET-{number:04d}",
                    received_on=received,
                    channel=FeedbackChannel(channel),
                    category=FeedbackCategory(category),
                    sensitive=sensitive,
                    description=text,
                    location=self.place(number),
                    anonymous=True,
                    status=status,
                    response=(
                        "Réponse donnée à la personne et présentée à la réunion communautaire."
                        if done
                        else ""
                    ),
                    responded_on=received + timedelta(days=5) if done else None,
                    closed_on=received + timedelta(days=12)
                    if status == FeedbackStatus.CLOSED
                    else None,
                    created_by=self.meal.id,
                )
            )

    async def _lessons(self) -> None:
        for title, description, recommendation, tags in self.spec.lessons:
            self.session.add(
                Lesson(
                    organization_id=self.org.id,
                    project_id=self.project.id,
                    title=title,
                    description=description,
                    recommendation=recommendation,
                    tags=tags,
                    created_by=self.meal.id,
                )
            )


def _photo(title: str, place: str, day: date, rng: random.Random) -> bytes:
    """Image d'illustration (paysage stylisé, sans personne) avec la légende de la séance."""
    from PIL import Image, ImageDraw

    width, height = 960, 640
    image = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(image)
    sky = (rng.randint(120, 170), rng.randint(170, 210), rng.randint(200, 235))
    for y in range(height):
        shade = y / height
        draw.line(
            [(0, y), (width, y)],
            fill=(int(sky[0] * (1 - shade * 0.3)), int(sky[1] * (1 - shade * 0.2)), sky[2]),
        )
    # Collines du Kivu et maisons.
    for layer, color in enumerate([(52, 120, 84), (34, 98, 70), (24, 78, 58)]):
        base = 300 + layer * 70
        points = [(0, height)]
        for x in range(0, width + 80, 80):
            points.append((x, base + rng.randint(-40, 40)))
        points.append((width, height))
        draw.polygon(points, fill=color)
    for _ in range(rng.randint(4, 8)):
        x, y = rng.randint(40, width - 120), rng.randint(430, 540)
        draw.rectangle([x, y, x + 70, y + 45], fill=(196, 160, 120))
        draw.polygon([(x - 8, y), (x + 35, y - 30), (x + 78, y)], fill=(120, 70, 40))
    draw.rectangle([0, height - 70, width, height], fill=(15, 95, 88))
    draw.text((24, height - 58), title[:90], fill=(255, 255, 255))
    draw.text(
        (24, height - 32), f"{place}, {day:%d/%m/%Y} · photo de démonstration", fill=(229, 154, 47)
    )
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=80)
    return buffer.getvalue()


def _minutes(spec: Spec, title: str, place: str, day: date, people: dict[str, int]) -> bytes:
    """Compte rendu d'une séance, en PDF avec du texte (lu par Trasséo pour les rapports)."""
    import pymupdf

    doc = pymupdf.open()  # type: ignore[no-untyped-call]
    page = doc.new_page()
    lines = [
        f"{ORG_NAME} - Compte rendu de séance (document fictif de démonstration)",
        "",
        f"Projet : {spec.code} - {spec.title}",
        f"Activité : {title}",
        f"Lieu et date : {place}, le {day:%d/%m/%Y}",
        "",
        f"Participants : {people['women']} femmes, {people['men']} hommes, "
        f"{people['girls']} filles, {people['boys']} garçons",
        f"Dont personnes en situation de handicap : {people['with_disability']}",
        "",
        "Déroulement : accueil, rappel des objectifs, travaux en groupes, démonstrations",
        "pratiques et évaluation à chaud. Le mécanisme de plaintes a été présenté.",
        "",
        "Points forts : forte participation des femmes, bonne implication des comités locaux.",
        "Difficultés : routes difficiles après les pluies, départ avancé d'une heure.",
        "Retours des participants : deux suggestions (horaires, séances pratiques).",
        "Prochaine étape : séance de suivi dans un mois avec les relais communautaires.",
    ]
    y = 72
    for line in lines:
        page.insert_text((56, y), line, fontsize=10)
        y += 16
    data = doc.tobytes()  # type: ignore[no-untyped-call]
    doc.close()  # type: ignore[no-untyped-call]
    return bytes(data)


async def seed_demo(
    session: AsyncSession, *, password: str | None = None, today: date | None = None
) -> bool:
    """Crée l'espace LEDINX ; False s'il existe déjà (compte de démonstration présent)."""
    settings = get_settings()
    email = settings.demo_email.lower()
    if await session.scalar(select(User.id).where(User.email == email)):
        return False
    password = password or settings.demo_password
    if not password:
        raise ValueError("DEMO_PASSWORD manquant : mot de passe du compte de démonstration")
    today = today or date.today()
    demo = User(
        email=email,
        full_name="Visiteur de la démo",
        password_hash=hash_password(password),
        language="fr",
    )
    session.add(demo)
    await session.flush()
    org = await create_organization(
        session, name=ORG_NAME, owner=demo, plan="institution", cycle="annual"
    )
    org.privacy_contact = "Point focal protection des données (fictif)"
    sub = await billing.get_subscription(session, org.id)
    sub.status, sub.trial_ends_at = "active", None
    sub.current_period_end = datetime.now(UTC) + timedelta(days=365)
    # Démo complète : l'option « Rédaction de projets » est ouverte, même sans prix fixé.
    sub.addons = {
        billing.DRAFTING: {
            "cycle": "annual",
            "current_period_end": sub.current_period_end.isoformat(),
            "cancel_at_period_end": False,
        }
    }

    people: list[User] = []
    unusable = hash_password(f"!{UUID(int=random.getrandbits(128))}")
    for name, address, role, _function in TEAM:
        person = User(email=address, full_name=name, password_hash=unusable, language="fr")
        session.add(person)
        await session.flush()
        session.add(Membership(organization_id=org.id, user_id=person.id, role=Role(role)))
        people.append(person)
    await session.flush()

    for spec in PROJECTS:
        await Builder(session, org, spec, people, demo, today).build()
    ruzizi = await session.scalar(
        select(Project.id).where(Project.organization_id == org.id, Project.code == "PRO-UV-07")
    )
    if ruzizi:
        await seed_maps(session, org.id, ruzizi, people[3].id, [people[5].id, people[6].id], today)
    await _common_codes(session, org.id)
    _chat(session, org.id, people, today)
    await session.commit()
    return True


def _chat(session: AsyncSession, org_id: UUID, people: list[User], today: date) -> None:
    """Quelques jours de discussion de groupe entre les membres (rang dans TEAM)."""
    for days, hour, author, body in DEMO_CHAT:
        session.add(
            ChatMessage(
                organization_id=org_id,
                author_id=people[author].id,
                body=body,
                created_at=_at(today - timedelta(days=days), hour),
            )
        )


# Indicateurs repris de la bibliothèque (C6) : le même code commun dans plusieurs projets
# alimente les indicateurs communs du tableau de bord de l'organisation (C8).
COMMON_CODES = {
    "Enseignants formés": "EDU-ENSEIGN",
    "Enseignants formés à l'éducation à l'hygiène": "EDU-ENSEIGN",
    "Enfants dépistés": "NUT-DEPIST",
    "Accouchements assistés par un personnel qualifié": "ODD-3.1.2",
}


async def _common_codes(session: AsyncSession, org_id: UUID) -> None:
    for name, code in COMMON_CODES.items():
        await session.execute(
            update(Indicator)
            .where(Indicator.organization_id == org_id, Indicator.name == name)
            .values(common_code=code)
        )


async def main() -> None:
    settings = get_settings()
    async with system_session() as session:
        created = await seed_demo(session)
    print(
        f"Démonstration prête : espace {ORG_NAME}, {len(PROJECTS)} projets, compte "
        f"{settings.demo_email}."
        if created
        else f"Le compte {settings.demo_email} existe déjà : rien à faire."
    )


if __name__ == "__main__":
    asyncio.run(main())

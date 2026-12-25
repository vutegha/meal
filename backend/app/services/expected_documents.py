"""Documents attendus après une activité : ce qui est transmis, ce qui manque, ce qui reste à
valider (sans IA).

Une activité peut être réalisée alors que son rapport manque encore. La liste des documents
attendus se choisit sur l'exécution ; tant qu'il en manque un, ou que le rapport d'activité n'est
pas validé par le responsable, l'activité reste dans ses tâches (« Ma journée » et l'onglet Tâches
du projet), sans pouvoir être reportée.

- rapport d'activité : une pièce de type « rapport », ou le rapport narratif de Trasséo ;
- rapport de déroulement : le champ « Déroulement et écarts constatés » ;
- liste de présence : une pièce, ou la liste codée de l'exécution.
"""

from collections import defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models import (
    ActivityExecution,
    Attendance,
    Evidence,
    EvidenceKind,
    ExecutionStatus,
    LogframeNode,
    Membership,
    NarrativeReport,
    NodeLevel,
    ReportStatus,
    Role,
    TaskStatus,
)
from app.models.execution import DocumentKey
from app.schemas.execution import DOCUMENT_KEYS, ExpectedDocumentOut

# Rôles qui valident un rapport à la place du responsable de l'activité.
VALIDATOR_ROLES = (Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER)
_EVIDENCE: dict[DocumentKey, EvidenceKind] = {
    "study_report": EvidenceKind.STUDY,
    "minutes": EvidenceKind.MINUTES,
    "attendance": EvidenceKind.ATTENDANCE,
    "photos": EvidenceKind.PHOTO,
}


async def states(
    session: AsyncSession, executions: Sequence[ActivityExecution]
) -> dict[UUID, list[ExpectedDocumentOut]]:
    """État de chaque document, attendu ou non, pour chaque exécution."""
    ids = [e.id for e in executions]
    if not ids:
        return {}
    kinds: dict[UUID, set[EvidenceKind]] = defaultdict(set)
    for execution_id, kind in await session.execute(
        select(Evidence.execution_id, Evidence.kind)
        .where(Evidence.execution_id.in_(ids))
        .distinct()
    ):
        kinds[execution_id].add(kind)
    reports: dict[UUID, ReportStatus] = {
        execution_id: status
        for execution_id, status in await session.execute(
            select(NarrativeReport.execution_id, NarrativeReport.status).where(
                NarrativeReport.execution_id.in_(ids)
            )
        )
    }
    listed = set(
        await session.scalars(
            select(Attendance.execution_id).where(Attendance.execution_id.in_(ids)).distinct()
        )
    )

    def state(execution: ActivityExecution, key: DocumentKey) -> str:
        found = kinds[execution.id]
        if key == "progress_report":
            return "done" if execution.notes.strip() else "missing"
        if key == "activity_report":
            report = reports.get(execution.id)
            if report == ReportStatus.APPROVED:
                return "done"
            if report is None and EvidenceKind.REPORT not in found:
                return "missing"
            return "done" if execution.report_validated_at else "to_validate"
        if key == "attendance" and execution.id in listed:
            return "done"
        return "done" if _EVIDENCE[key] in found else "missing"

    return {
        execution.id: [
            ExpectedDocumentOut.model_validate(
                {
                    "key": key,
                    "expected": key in execution.expected_documents,
                    "state": state(execution, key),
                }
            )
            for key in DOCUMENT_KEYS
        ]
        for execution in executions
    }


def responsible_of(execution: ActivityExecution, activity: LogframeNode) -> UUID | None:
    """Responsable de l'activité ; sans responsable désigné, la personne qui a saisi."""
    return activity.responsible_id or execution.created_by


async def can_validate(
    session: AsyncSession, execution: ActivityExecution, member: Membership
) -> bool:
    if member.role in VALIDATOR_ROLES:
        return True
    activity = await session.get_one(LogframeNode, execution.activity_id)
    return responsible_of(execution, activity) == member.user_id


def forget_validation(execution: ActivityExecution) -> None:
    """Le rapport d'activité a changé : il est à relire et à valider de nouveau."""
    execution.report_validated_at = None
    execution.report_validated_by = None


async def has_report_file(session: AsyncSession, execution_id: UUID) -> bool:
    return bool(
        await session.scalar(
            select(
                exists().where(
                    Evidence.execution_id == execution_id, Evidence.kind == EvidenceKind.REPORT
                )
            )
        )
    )


@dataclass
class Pending:
    activity: LogframeNode
    execution: ActivityExecution | None
    responsible_id: UUID | None
    done_on: date | None
    missing: list[DocumentKey]
    to_validate: bool

    @property
    def label(self) -> str:
        title = (self.execution.title if self.execution else "") or self.activity.title
        return f"{self.activity.code} {title}".strip()


async def pending(
    session: AsyncSession, project_ids: Collection[UUID], responsible_id: UUID | None = None
) -> list[Pending]:
    """Activités réalisées auxquelles il manque un document, ou dont le rapport n'est pas validé
    (celles d'une personne si `responsible_id` est donné), la plus ancienne d'abord."""
    if not project_ids:
        return []
    accountable = func.coalesce(LogframeNode.responsible_id, ActivityExecution.created_by)
    query = (
        select(ActivityExecution, LogframeNode)
        .join(LogframeNode, LogframeNode.id == ActivityExecution.activity_id)
        .where(
            ActivityExecution.project_id.in_(project_ids),
            ActivityExecution.status == ExecutionStatus.COMPLETED,
            func.jsonb_array_length(ActivityExecution.expected_documents) > 0,
        )
    )
    # Activité marquée terminée au chronogramme sans aucune exécution : rien n'a été transmis.
    # Une activité découpée en sous-activités rend compte par elles.
    child = aliased(LogframeNode)
    closed = select(LogframeNode).where(
        LogframeNode.project_id.in_(project_ids),
        LogframeNode.level.in_((NodeLevel.ACTIVITY, NodeLevel.SUB_ACTIVITY)),
        LogframeNode.status == TaskStatus.DONE,
        ~exists().where(
            ActivityExecution.activity_id.in_([LogframeNode.id, LogframeNode.parent_id])
        ),
        ~exists().where(child.parent_id == LogframeNode.id),
    )
    if responsible_id is not None:
        query = query.where(accountable == responsible_id)
        closed = closed.where(LogframeNode.responsible_id == responsible_id)
    rows = (await session.execute(query)).all()
    documents = await states(session, [execution for execution, _ in rows])
    items = []
    for execution, activity in rows:
        expected = [d for d in documents[execution.id] if d.expected]
        missing = [d.key for d in expected if d.state == "missing"]
        to_validate = any(d.state == "to_validate" for d in expected)
        if missing or to_validate:
            items.append(
                Pending(
                    activity=activity,
                    execution=execution,
                    responsible_id=responsible_of(execution, activity),
                    done_on=execution.end_date or execution.start_date,
                    missing=missing,
                    to_validate=to_validate,
                )
            )
    items += [
        Pending(
            activity=activity,
            execution=None,
            responsible_id=activity.responsible_id,
            done_on=activity.actual_end or activity.planned_end,
            missing=["activity_report"],
            to_validate=False,
        )
        for activity in await session.scalars(closed)
    ]
    items.sort(key=lambda i: (i.done_on or date.max, i.activity.code))
    return items

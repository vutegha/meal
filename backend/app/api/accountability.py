"""Redevabilité et apprentissage : registre des plaintes et retours, leçons apprises."""

from datetime import UTC, date, datetime
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import ColumnElement, Select, func, or_, select, true

from app import i18n
from app.api.deps import AnyMember, SessionDep, plan_feature
from app.api.projects import Collector, LessonReader, Planner, ProjectAdmin, _flush, _log
from app.core.config import get_settings
from app.llm.client import LLMError
from app.models import (
    FeedbackCategory,
    FeedbackEntry,
    FeedbackStatus,
    Job,
    JobStatus,
    Lesson,
    Membership,
    NarrativeReport,
    Project,
    SmsDirection,
    SmsMessage,
)
from app.schemas.accountability import (
    FeedbackClassifyIn,
    FeedbackIn,
    FeedbackOut,
    FeedbackPage,
    FeedbackStats,
    FeedbackSuggestionOut,
    FeedbackTrendsIn,
    FeedbackTrendsOut,
    FeedbackUpdate,
    LessonIn,
    LessonOut,
    LessonUpdate,
    SmsOut,
    SmsSendIn,
    SmsSimulateIn,
)
from app.schemas.ai import JobOut
from app.services import audit, billing, messaging, notifications, sms, trends, triage
from app.services import feedback as fb
from app.services import projects as svc
from app.services.jobs import enqueue

router = APIRouter(prefix="/orgs/{org_id}", tags=["redevabilité"])
PROJECT = "/projects/{project_id}"


# --- Plaintes et retours ------------------------------------------------------------------


async def _get_feedback(
    session: SessionDep, project: Project, member: Membership, feedback_id: UUID
) -> FeedbackEntry:
    entry = await session.scalar(
        select(FeedbackEntry).where(
            FeedbackEntry.id == feedback_id, FeedbackEntry.project_id == project.id
        )
    )
    # Une entrée sensible n'existe pas pour qui n'a pas à la voir.
    if entry is None or not fb.can_see(member, entry):
        raise svc.not_found("Retour")
    return entry


async def _check_activity(session: SessionDep, project: Project, activity_id: UUID | None) -> None:
    if activity_id:
        await svc.get_node(session, project, activity_id)


async def _check_member(session: SessionDep, org_id: UUID, user_id: UUID | None) -> None:
    if user_id and not await session.scalar(
        select(Membership.id).where(
            Membership.organization_id == org_id, Membership.user_id == user_id
        )
    ):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Cette personne n'est pas membre"
        )


def _visible(member: Membership) -> ColumnElement[bool]:
    """Équivalent SQL de `fb.can_see` : les retours sensibles restent aux personnes désignées."""
    if member.role in fb.MANAGERS:
        return true()
    return or_(
        FeedbackEntry.sensitive.is_(False),
        FeedbackEntry.created_by == member.user_id,
        FeedbackEntry.assigned_to == member.user_id,
    )


@router.get(f"{PROJECT}/feedback", response_model=FeedbackPage)
async def list_feedback(
    org_id: UUID,
    project_id: UUID,
    member: Collector,
    session: SessionDep,
    status_filter: Annotated[FeedbackStatus | None, Query(alias="status")] = None,
    open_only: Annotated[bool, Query(alias="open")] = False,
    category: FeedbackCategory | None = None,
    q: Annotated[str, Query(max_length=200)] = "",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> FeedbackPage:
    project = await svc.get_project(session, org_id, project_id)
    where = [FeedbackEntry.project_id == project.id, _visible(member)]
    if status_filter:
        where.append(FeedbackEntry.status == status_filter)
    if open_only:
        where.append(FeedbackEntry.status.not_in(fb.ANSWERED))
    if category:
        where.append(FeedbackEntry.category == category)
    if q.strip():
        pattern = f"%{q.strip()}%"
        where.append(
            or_(
                FeedbackEntry.reference.ilike(pattern),
                FeedbackEntry.description.ilike(pattern),
                FeedbackEntry.location.ilike(pattern),
            )
        )
    total = await session.scalar(select(func.count()).select_from(FeedbackEntry).where(*where))
    rows = await session.scalars(
        select(FeedbackEntry)
        .where(*where)
        .order_by(FeedbackEntry.received_on.desc(), FeedbackEntry.reference.desc())
        .limit(limit)
        .offset(offset)
    )
    threads = await sms.summaries(session, project.id)
    items = []
    sensitive: list[str] = []
    for entry in rows:
        item = fb.out(member, entry)
        if fb.can_read_contact(member, entry) and entry.id in threads:
            count, awaiting = threads[entry.id]
            item = item.model_copy(update={"sms_count": count, "sms_awaiting_reply": awaiting})
        # Le contact n'est donné que sur la fiche, dont chaque ouverture est journalisée.
        items.append(item.model_copy(update={"contact": "", "has_contact": bool(item.contact)}))
        if entry.sensitive:
            sensitive.append(entry.reference)
    # Qui a vu les plaintes sensibles : journalisé (références, pas de contenu).
    if sensitive:
        await audit.record_access(
            session,
            organization_id=org_id,
            actor_id=member.user_id,
            action="feedback.viewed",
            entity_type="project",
            entity_id=project.id,
            data={"sensitive": sensitive, "contacts": 0},
        )
        await session.commit()
    return FeedbackPage(items=items, total=total or 0, limit=limit, offset=offset)


@router.get(f"{PROJECT}/feedback/stats", response_model=FeedbackStats)
async def feedback_stats(
    org_id: UUID, project_id: UUID, member: AnyMember, session: SessionDep
) -> FeedbackStats:
    project = await svc.get_project(session, org_id, project_id)
    # Seules les colonnes utiles aux chiffres : ni description ni contact en mémoire.
    rows = cast(
        list[FeedbackEntry],
        (
            await session.execute(
                select(
                    FeedbackEntry.status,
                    FeedbackEntry.category,
                    FeedbackEntry.channel,
                    FeedbackEntry.sensitive,
                    FeedbackEntry.received_on,
                    FeedbackEntry.responded_on,
                    FeedbackEntry.created_by,
                    FeedbackEntry.assigned_to,
                ).where(FeedbackEntry.project_id == project.id)
            )
        ).all(),
    )
    # Les chiffres couvrent tout le registre ; seul le détail des entrées sensibles est masqué.
    return fb.stats(rows, hidden=sum(1 for e in rows if not fb.can_see(member, e)))


@router.post(f"{PROJECT}/feedback/trends", response_model=JobOut, status_code=202)
async def start_feedback_trends(
    org_id: UUID,
    project_id: UUID,
    body: FeedbackTrendsIn,
    member: Planner,
    session: SessionDep,
) -> Job:
    """Lance l'analyse des tendances des retours de la période (90 derniers jours par défaut).

    Les retours sensibles ne sont pas transmis au modèle : seulement leur nombre.
    """
    project = await svc.get_project(session, org_id, project_id)
    reason = await billing.ai_block_reason(session, org_id, "feedback_trends")
    if reason:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, reason)
    start, end = trends.period(body.period_start, body.period_end)
    job = Job(
        organization_id=org_id,
        project_id=project.id,
        kind="feedback_trends",
        params={"start": start.isoformat(), "end": end.isoformat(), "language": i18n.current()},
        created_by=member.user_id,
    )
    session.add(job)
    await session.flush()
    _log(session, member, "ai.feedback_trends_started", "job", job.id, {})
    await session.commit()
    await enqueue(job)
    await session.refresh(job)
    return job


@router.get(f"{PROJECT}/feedback/trends", response_model=FeedbackTrendsOut | None)
async def latest_feedback_trends(
    org_id: UUID, project_id: UUID, _: Collector, session: SessionDep
) -> FeedbackTrendsOut | None:
    """Dernière analyse des tendances réussie pour le projet."""
    project = await svc.get_project(session, org_id, project_id)
    job = await session.scalar(
        select(Job)
        .where(
            Job.project_id == project.id,
            Job.kind == "feedback_trends",
            Job.status == JobStatus.SUCCEEDED,
        )
        .order_by(Job.finished_at.desc())
        .limit(1)
    )
    if job is None:
        return None
    return FeedbackTrendsOut(job_id=job.id, generated_at=job.finished_at, **job.result)


@router.get(f"{PROJECT}/feedback/{{feedback_id}}", response_model=FeedbackOut)
async def get_feedback(
    org_id: UUID, project_id: UUID, feedback_id: UUID, member: AnyMember, session: SessionDep
) -> FeedbackOut:
    """Fiche d'un retour, avec le contact pour qui peut le lire ; l'ouverture est journalisée."""
    project = await svc.get_project(session, org_id, project_id)
    entry = await _get_feedback(session, project, member, feedback_id)
    item = fb.out(member, entry)
    item = item.model_copy(update={"has_contact": bool(item.contact)})
    if entry.sensitive or item.contact:
        await audit.record_access(
            session,
            organization_id=org_id,
            actor_id=member.user_id,
            action="feedback.viewed",
            entity_type="feedback",
            entity_id=entry.id,
            data={
                "sensitive": [entry.reference] if entry.sensitive else [],
                "contacts": 1 if item.contact else 0,
            },
        )
        await session.commit()
    return item


@router.post(f"{PROJECT}/feedback", response_model=FeedbackOut, status_code=201)
async def create_feedback(
    org_id: UUID,
    project_id: UUID,
    body: FeedbackIn,
    member: Collector,
    session: SessionDep,
    response: Response,
) -> FeedbackOut:
    project = await svc.get_project(session, org_id, project_id)
    if body.client_uuid:
        existing = await session.scalar(
            select(FeedbackEntry).where(
                FeedbackEntry.client_uuid == body.client_uuid,
                FeedbackEntry.project_id == project.id,
            )
        )
        if existing is not None:
            # Renvoi d'une saisie hors ligne : seul qui peut voir l'entrée la récupère.
            if not fb.can_see(member, existing):
                raise HTTPException(status.HTTP_409_CONFLICT, "Identifiant de saisie déjà utilisé")
            response.status_code = status.HTTP_200_OK
            return fb.out(member, existing)
    await _check_activity(session, project, body.activity_id)
    data = body.model_dump()
    # Une catégorie sensible est toujours confidentielle, quoi que demande le client.
    data["sensitive"] = bool(data["sensitive"]) or body.category in fb.SENSITIVE_CATEGORIES
    if body.anonymous:
        data["contact"] = ""
        data["whatsapp_consent"] = ""
    if data["whatsapp_consent"]:
        data["whatsapp_consent_at"] = datetime.now(UTC)
    entry = FeedbackEntry(
        **data,
        organization_id=org_id,
        project_id=project.id,
        reference=await sms.next_reference(session, project.id),
        created_by=member.user_id,
    )
    session.add(entry)
    await _flush(session, "Référence déjà utilisée, réessayez")
    # Pas de détail dans le journal : une plainte peut contenir des informations personnelles.
    _log(session, member, "feedback.recorded", "feedback", entry.id, {"reference": entry.reference})
    if entry.sensitive:
        # Signalement sensible saisi sur le terrain : les responsables sont alertés sans attendre.
        await notifications.notify(
            session,
            organization_id=org_id,
            user_ids=await notifications.members_with_roles(session, org_id, notifications.MANAGERS)
            - {member.user_id},
            kind="feedback_sensitive",
            data={**notifications.feedback_data(entry, project), "channel": ""},
            dedup_key=f"feedback_sensitive:{entry.id}",
            project_id=project.id,
            entity_id=entry.id,
        )
    await session.commit()
    await session.refresh(entry)
    return fb.out(member, entry)


@router.post(f"{PROJECT}/feedback/classify", response_model=FeedbackSuggestionOut)
async def classify_feedback(
    org_id: UUID, project_id: UUID, body: FeedbackClassifyIn, member: Collector, session: SessionDep
) -> FeedbackSuggestionOut:
    """Propose un type, la sensibilité et l'urgence d'un retour avant son enregistrement.

    Seul le texte du retour est envoyé au modèle (numéros et adresses masqués), jamais le
    contact de la personne. Un refus du modèle donne « sensible, urgence haute ».
    """
    project = await svc.get_project(session, org_id, project_id)
    try:
        return await triage.classify(
            session,
            organization_id=org_id,
            project_id=project.id,
            description=body.description,
            channel=body.channel,
            language=i18n.current(),
        )
    except LLMError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc


@router.patch(f"{PROJECT}/feedback/{{feedback_id}}", response_model=FeedbackOut)
async def update_feedback(
    org_id: UUID,
    project_id: UUID,
    feedback_id: UUID,
    body: FeedbackUpdate,
    member: AnyMember,
    session: SessionDep,
) -> FeedbackOut:
    project = await svc.get_project(session, org_id, project_id)
    entry = await _get_feedback(session, project, member, feedback_id)
    if not fb.can_handle(member, entry):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Vous ne traitez pas ce retour")
    changes = body.model_dump(exclude_unset=True)
    if "activity_id" in changes:
        await _check_activity(session, project, changes["activity_id"])
    if "assigned_to" in changes:
        await _check_member(session, org_id, changes["assigned_to"])
    if "category" in changes and "sensitive" not in changes:
        changes["sensitive"] = entry.sensitive or changes["category"] in fb.SENSITIVE_CATEGORIES
    if changes.get("sensitive") is False and entry.sensitive and member.role not in fb.MANAGERS:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Réservé au chef de projet")
    if changes.get("whatsapp_consent", entry.whatsapp_consent) != entry.whatsapp_consent:
        entry.whatsapp_consent_at = datetime.now(UTC)
    for key, value in changes.items():
        if key in ("sensitive", "whatsapp_consent") and value is None:
            continue
        setattr(entry, key, value)
    if entry.category in fb.SENSITIVE_CATEGORIES:
        entry.sensitive = True
    if entry.anonymous:
        entry.contact = ""
        entry.whatsapp_consent = ""

    if entry.status in fb.ANSWERED:
        if not entry.response.strip():
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Indiquez la réponse apportée avant de clore ce retour",
            )
        entry.responded_on = entry.responded_on or date.today()
    if entry.status == FeedbackStatus.CLOSED:
        entry.closed_on = entry.closed_on or date.today()
    else:
        entry.closed_on = None
    if entry.responded_on and entry.responded_on < entry.received_on:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "La réponse précède la réception"
        )
    _log(
        session,
        member,
        "feedback.updated",
        "feedback",
        entry.id,
        {"reference": entry.reference, "status": entry.status.value},
    )
    await session.commit()
    await session.refresh(entry)
    return fb.out(member, entry)


@router.delete(f"{PROJECT}/feedback/{{feedback_id}}", status_code=204)
async def delete_feedback(
    org_id: UUID, project_id: UUID, feedback_id: UUID, member: ProjectAdmin, session: SessionDep
) -> None:
    project = await svc.get_project(session, org_id, project_id)
    entry = await _get_feedback(session, project, member, feedback_id)
    _log(session, member, "feedback.deleted", "feedback", entry.id, {"reference": entry.reference})
    await session.delete(entry)
    await session.commit()


# --- SMS avec la personne à l'origine du retour ------------------------------------------


async def _sms_thread(session: SessionDep, entry: FeedbackEntry) -> list[SmsOut]:
    rows = await session.scalars(
        select(SmsMessage).where(SmsMessage.feedback_id == entry.id).order_by(SmsMessage.created_at)
    )
    return [SmsOut.model_validate(m) for m in rows]


@router.get(f"{PROJECT}/feedback/{{feedback_id}}/sms", response_model=list[SmsOut])
async def list_feedback_sms(
    org_id: UUID, project_id: UUID, feedback_id: UUID, member: AnyMember, session: SessionDep
) -> list[SmsOut]:
    project = await svc.get_project(session, org_id, project_id)
    entry = await _get_feedback(session, project, member, feedback_id)
    if not fb.can_read_contact(member, entry):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Échanges réservés à qui traite ce retour")
    thread = await _sms_thread(session, entry)
    if thread:
        await audit.record_access(
            session,
            organization_id=org_id,
            actor_id=member.user_id,
            action="feedback.messages_viewed",
            entity_type="feedback",
            entity_id=entry.id,
            data={"reference": entry.reference},
        )
        await session.commit()
    return thread


@router.post(
    f"{PROJECT}/feedback/{{feedback_id}}/sms",
    response_model=SmsOut,
    status_code=201,
    dependencies=[plan_feature("messaging")],
)
async def send_feedback_sms(
    org_id: UUID,
    project_id: UUID,
    feedback_id: UUID,
    body: SmsSendIn,
    member: AnyMember,
    session: SessionDep,
) -> SmsOut:
    """Écrit à la personne : WhatsApp par défaut, repli SMS (app/services/messaging.py).

    Un échec du prestataire est enregistré et renvoyé tel quel ; le dernier message de
    l'envoi est renvoyé (l'échange complet se relit avec GET).
    """
    project = await svc.get_project(session, org_id, project_id)
    entry = await _get_feedback(session, project, member, feedback_id)
    if not fb.can_handle(member, entry):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Vous ne traitez pas ce retour")
    if entry.anonymous:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Retour anonyme : aucun numéro à contacter"
        )
    phone = sms.normalize_phone(body.to or entry.contact)
    if phone is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Aucun numéro de téléphone valide pour ce retour (ex. +243990000000)",
        )
    sent = await messaging.send_to_complainant(
        session, entry, body.body.strip(), phone, body.channel, member.user_id
    )
    message = sent[-1]
    # Écrire à la personne, c'est commencer à traiter son retour.
    if message.status != "failed" and entry.status == FeedbackStatus.RECEIVED:
        entry.status = FeedbackStatus.IN_PROGRESS
    # Ni numéro ni texte dans le journal : données personnelles.
    _log(
        session,
        member,
        "feedback.sms_sent",
        "feedback",
        entry.id,
        {"reference": entry.reference, "channel": message.channel, "status": message.status},
    )
    await session.commit()
    await session.refresh(message)
    return SmsOut.model_validate(message)


@router.post(
    f"{PROJECT}/feedback/{{feedback_id}}/sms/simulate",
    response_model=SmsOut,
    status_code=201,
    dependencies=[plan_feature("messaging")],
)
async def simulate_feedback_sms(
    org_id: UUID,
    project_id: UUID,
    feedback_id: UUID,
    body: SmsSimulateIn,
    member: AnyMember,
    session: SessionDep,
) -> SmsOut:
    """Mode simulé seulement : fait comme si la personne avait répondu (SMS ou WhatsApp)."""
    provider = get_settings().sms_provider if body.channel == "sms" else sms.whatsapp_provider()
    if provider != "simulated":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Disponible en mode simulé seulement")
    project = await svc.get_project(session, org_id, project_id)
    entry = await _get_feedback(session, project, member, feedback_id)
    if not fb.can_handle(member, entry):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Vous ne traitez pas ce retour")
    message = SmsMessage(
        organization_id=org_id,
        project_id=project.id,
        feedback_id=entry.id,
        channel=body.channel,
        direction=SmsDirection.INBOUND,
        phone=sms.normalize_phone(entry.contact) or entry.contact[:32],
        body=body.body.strip(),
        status="received",
        provider="simulated",
    )
    session.add(message)
    if body.channel == "whatsapp":
        # Comme une vraie réponse WhatsApp : accord donné, fenêtre de 24 h ouverte.
        entry.whatsapp_consent = "yes"
        entry.whatsapp_consent_at = datetime.now(UTC)
        await session.flush()
        await sms.send_pending(session, entry.id, message.phone)
    await session.commit()
    await session.refresh(message)
    return SmsOut.model_validate(message)


# --- Leçons apprises -----------------------------------------------------------------------


def _lesson_query(org_id: UUID, q: str, tag: str) -> Select[Lesson, str]:
    query = (
        select(Lesson, Project.code)
        .join(Project, Project.id == Lesson.project_id)
        .where(Lesson.organization_id == org_id)
    )
    if q.strip():
        pattern = f"%{q.strip()}%"
        query = query.where(
            or_(
                Lesson.title.ilike(pattern),
                Lesson.description.ilike(pattern),
                Lesson.recommendation.ilike(pattern),
            )
        )
    if tag.strip():
        query = query.where(Lesson.tags.contains([tag.strip().lower()]))
    return query.order_by(Lesson.created_at.desc())


def _lesson_out(lesson: Lesson, code: str) -> LessonOut:
    return LessonOut.model_validate(lesson).model_copy(update={"project_code": code})


@router.get("/lessons", response_model=list[LessonOut])
async def list_org_lessons(
    org_id: UUID, _: LessonReader, session: SessionDep, q: str = "", tag: str = ""
) -> list[LessonOut]:
    """Toutes les leçons de l'organisation, pour apprendre d'un projet à l'autre."""
    await billing.require_feature(session, org_id, "org_lessons")
    rows = await session.execute(_lesson_query(org_id, q, tag))
    return [_lesson_out(lesson, code) for lesson, code in rows]


@router.get(f"{PROJECT}/lessons", response_model=list[LessonOut])
async def list_lessons(
    org_id: UUID,
    project_id: UUID,
    _: LessonReader,
    session: SessionDep,
    q: str = "",
    tag: str = "",
) -> list[LessonOut]:
    project = await svc.get_project(session, org_id, project_id)
    rows = await session.execute(
        _lesson_query(org_id, q, tag).where(Lesson.project_id == project.id)
    )
    return [_lesson_out(lesson, code) for lesson, code in rows]


async def _get_lesson(session: SessionDep, project: Project, lesson_id: UUID) -> Lesson:
    lesson = await session.scalar(
        select(Lesson).where(Lesson.id == lesson_id, Lesson.project_id == project.id)
    )
    if lesson is None:
        raise svc.not_found("Leçon")
    return lesson


@router.post(f"{PROJECT}/lessons", response_model=LessonOut, status_code=201)
async def create_lesson(
    org_id: UUID, project_id: UUID, body: LessonIn, member: Planner, session: SessionDep
) -> LessonOut:
    project = await svc.get_project(session, org_id, project_id)
    await _check_activity(session, project, body.activity_id)
    if body.source_report_id and not await session.scalar(
        select(NarrativeReport.id).where(
            NarrativeReport.id == body.source_report_id, NarrativeReport.project_id == project.id
        )
    ):
        raise svc.not_found("Rapport")
    lesson = Lesson(
        **body.model_dump(),
        organization_id=org_id,
        project_id=project.id,
        created_by=member.user_id,
    )
    session.add(lesson)
    await session.flush()
    _log(session, member, "lesson.created", "lesson", lesson.id, {"title": lesson.title})
    await session.commit()
    await session.refresh(lesson)
    return _lesson_out(lesson, project.code)


@router.patch(f"{PROJECT}/lessons/{{lesson_id}}", response_model=LessonOut)
async def update_lesson(
    org_id: UUID,
    project_id: UUID,
    lesson_id: UUID,
    body: LessonUpdate,
    member: Planner,
    session: SessionDep,
) -> LessonOut:
    project = await svc.get_project(session, org_id, project_id)
    lesson = await _get_lesson(session, project, lesson_id)
    changes = body.model_dump(exclude_unset=True)
    if "activity_id" in changes:
        await _check_activity(session, project, changes["activity_id"])
    for key, value in changes.items():
        if value is not None or key == "activity_id":
            setattr(lesson, key, value)
    _log(session, member, "lesson.updated", "lesson", lesson.id, {"title": lesson.title})
    await session.commit()
    await session.refresh(lesson)
    return _lesson_out(lesson, project.code)


@router.delete(f"{PROJECT}/lessons/{{lesson_id}}", status_code=204)
async def delete_lesson(
    org_id: UUID, project_id: UUID, lesson_id: UUID, member: Planner, session: SessionDep
) -> None:
    project = await svc.get_project(session, org_id, project_id)
    lesson = await _get_lesson(session, project, lesson_id)
    _log(session, member, "lesson.deleted", "lesson", lesson.id, {"title": lesson.title})
    await session.delete(lesson)
    await session.commit()

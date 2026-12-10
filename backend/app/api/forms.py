"""Formulaires de collecte personnalisés : conception, réponses terrain, synthèse, export.

Les réponses acceptent un `client_uuid` : une réponse saisie hors ligne et renvoyée après une
coupure réseau n'est enregistrée qu'une fois.
"""

import asyncio
from datetime import UTC, date, datetime
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Form, HTTPException, Query, Response, UploadFile, status
from openpyxl import Workbook
from sqlalchemy import func, select

from app import i18n
from app.api.deps import SessionDep, plan_feature
from app.api.executions import FACE_ROLES
from app.api.projects import Collector, Planner, ProjectAdmin, _log
from app.core.config import get_settings
from app.documents.spreadsheet import save_as_text
from app.documents.storage import get_storage
from app.i18n import tr
from app.llm.client import LLMError
from app.models import CollectionForm, FormPhoto, FormSubmission, Organization, Project, User
from app.schemas.form import (
    FormField,
    FormGenerateIn,
    FormImport,
    FormIn,
    FormOut,
    FormPhotoOut,
    FormSummary,
    FormUpdate,
    KoboAsset,
    KoboImportIn,
    KoboPullOut,
    ReviewStatus,
    SubmissionIn,
    SubmissionOut,
    SubmissionReview,
)
from app.services import form_generation, kobo, retention, xlsform
from app.services import forms as forms_svc
from app.services import projects as svc
from app.services.audit import record_access
from app.services.evidence import IMAGE_TYPES, UnsupportedFile, process
from app.services.export import _sheet, _wrap

router = APIRouter(prefix="/orgs/{org_id}/projects/{project_id}/forms", tags=["formulaires"])


async def _get(session: SessionDep, project: Project, form_id: UUID) -> CollectionForm:
    form = await session.scalar(
        select(CollectionForm).where(
            CollectionForm.id == form_id, CollectionForm.project_id == project.id
        )
    )
    if form is None:
        raise svc.not_found("Formulaire")
    return form


async def _count(session: SessionDep, form: CollectionForm) -> int:
    return (
        await session.scalar(select(func.count()).where(FormSubmission.form_id == form.id))
    ) or 0


def _out(form: CollectionForm, submissions: int) -> FormOut:
    return FormOut.model_validate(form).model_copy(update={"submissions": submissions})


def _fields(form: CollectionForm, version: int | None = None) -> list[FormField]:
    """Questions de la version courante, ou d'une version précédente."""
    raw = form.fields
    if version is not None and version != form.version:
        snapshot = next((v for v in form.previous_fields or [] if v["version"] == version), None)
        if snapshot is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Version du formulaire inconnue")
        raw = snapshot["fields"]
    return [FormField.model_validate(f) for f in raw]


def all_fields(form: CollectionForm) -> list[FormField]:
    """Questions de la version courante, puis celles retirées depuis (série complète)."""
    fields = _fields(form)
    seen = {f.key for f in fields}
    for snapshot in sorted(form.previous_fields or [], key=lambda v: -v["version"]):
        for raw in snapshot["fields"]:
            field = FormField.model_validate(raw)
            if field.key not in seen:
                seen.add(field.key)
                fields.append(
                    field.model_copy(update={"label": f"{field.label} (v{snapshot['version']})"})
                )
    return fields


def _changed_types(old: list[FormField], new: list[FormField]) -> list[str]:
    """Questions gardées sous la même clé mais dont le type change : leur sens changerait."""
    before = {f.key: f.type for f in old}
    return [f.label for f in new if f.key in before and before[f.key] != f.type]


async def _check_activity(session: SessionDep, project: Project, activity_id: UUID | None) -> None:
    if activity_id:
        await svc.get_node(session, project, activity_id)


@router.get("", response_model=list[FormOut])
async def list_forms(
    org_id: UUID, project_id: UUID, _: Collector, session: SessionDep
) -> list[FormOut]:
    project = await svc.get_project(session, org_id, project_id)
    counts = {
        form_id: count
        for form_id, count in await session.execute(
            select(FormSubmission.form_id, func.count())
            .where(FormSubmission.project_id == project.id)
            .group_by(FormSubmission.form_id)
        )
    }
    forms = await session.scalars(
        select(CollectionForm)
        .where(CollectionForm.project_id == project.id)
        .order_by(CollectionForm.created_at.desc())
    )
    return [_out(f, counts.get(f.id, 0)) for f in forms]


@router.post(
    "",
    response_model=FormOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[plan_feature("forms")],
)
async def create_form(
    org_id: UUID, project_id: UUID, body: FormIn, member: Planner, session: SessionDep
) -> FormOut:
    project = await svc.get_project(session, org_id, project_id)
    await _check_activity(session, project, body.activity_id)
    form = CollectionForm(
        **body.model_dump(),
        organization_id=org_id,
        project_id=project.id,
        created_by=member.user_id,
    )
    session.add(form)
    await session.flush()
    _log(session, member, "form.created", "form", form.id, {"title": form.title})
    await session.commit()
    await session.refresh(form)
    return _out(form, 0)


@router.post("/generate", response_model=FormIn, dependencies=[plan_feature("forms")])
async def generate_form(
    org_id: UUID, project_id: UUID, body: FormGenerateIn, _: Planner, session: SessionDep
) -> FormIn:
    """Propose un formulaire à partir d'une demande en langage courant (et des TdR de
    l'activité choisie). Rien n'est enregistré : la proposition s'ouvre dans l'éditeur."""
    project = await svc.get_project(session, org_id, project_id)
    activity = await svc.get_node(session, project, body.activity_id) if body.activity_id else None
    try:
        return await form_generation.generate(
            session, project, body.request, activity, i18n.current()
        )
    except LLMError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc


# --- XLSForm et KoboToolbox --------------------------------------------------------------------


async def kobo_client(session: SessionDep, org_id: UUID) -> kobo.Client:
    org = await session.get_one(Organization, org_id)
    if not (org.kobo_server and org.kobo_token):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Connectez d'abord KoboToolbox (Organisation > Réglages de l'espace)",
        )
    return kobo.Client(org.kobo_server, org.kobo_token)


def _imported(result: xlsform.Imported, uid: str = "") -> FormImport:
    form = result.form.model_copy(update={"kobo_asset_uid": uid})
    return FormImport(form=form, warnings=result.warnings)


@router.post("/import/xlsform", response_model=FormImport, dependencies=[plan_feature("forms")])
async def import_xlsform(
    org_id: UUID, project_id: UUID, file: UploadFile, _: Planner, session: SessionDep
) -> FormImport:
    """Convertit un fichier XLSForm (ODK, KoboToolbox). Rien n'est enregistré : le formulaire
    s'ouvre dans l'éditeur, avec ce qui n'a pas pu être repris."""
    await svc.get_project(session, org_id, project_id)
    data = await file.read(xlsform.MAX_BYTES + 1)
    try:
        result = await asyncio.to_thread(xlsform.from_xlsx, data, file.filename or "")
    except xlsform.XlsFormError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return _imported(result)


@router.get("/kobo/assets", response_model=list[KoboAsset], dependencies=[plan_feature("forms")])
async def kobo_assets(
    org_id: UUID, project_id: UUID, _: Planner, session: SessionDep
) -> list[dict[str, Any]]:
    await svc.get_project(session, org_id, project_id)
    client = await kobo_client(session, org_id)
    try:
        return await client.assets()
    except kobo.KoboError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc


@router.post("/import/kobo", response_model=FormImport, dependencies=[plan_feature("forms")])
async def import_kobo(
    org_id: UUID, project_id: UUID, body: KoboImportIn, _: Planner, session: SessionDep
) -> FormImport:
    await svc.get_project(session, org_id, project_id)
    client = await kobo_client(session, org_id)
    try:
        result = await client.form(body.asset_uid)
    except kobo.KoboError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc
    except xlsform.XlsFormError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return _imported(result, body.asset_uid)


@router.post(
    "/{form_id}/kobo/pull", response_model=KoboPullOut, dependencies=[plan_feature("forms")]
)
async def kobo_pull(
    org_id: UUID, project_id: UUID, form_id: UUID, member: Planner, session: SessionDep
) -> KoboPullOut:
    """Récupère les réponses du formulaire KoboToolbox d'origine. Une réponse déjà récupérée
    n'est pas reprise ; une réponse qui ne passe pas les contrôles est comptée et expliquée."""
    project = await svc.get_project(session, org_id, project_id)
    form = await _get(session, project, form_id)
    if not form.kobo_asset_uid:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce formulaire n'est pas relié à KoboToolbox")
    client = await kobo_client(session, org_id)
    try:
        imported = await client.form(form.kobo_asset_uid)
        records = await client.records(form.kobo_asset_uid)
    except kobo.KoboError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc
    except xlsform.XlsFormError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    fields = _fields(form)
    converted: list[kobo.Converted] = []
    errors: list[str] = []
    rejected = 0
    for record in records:
        try:
            converted.append(kobo.convert_record(record, fields, imported, form.id))
        except forms_svc.InvalidAnswers as exc:
            rejected += 1
            if len(errors) < 10:
                errors.append(f"{record.get('_id', '?')} : {exc}")
    ids = [c.client_uuid for c in converted]
    existing: set[UUID] = set()
    for start in range(0, len(ids), 1000):
        rows = await session.scalars(
            select(FormSubmission.client_uuid).where(
                FormSubmission.client_uuid.in_(ids[start : start + 1000])
            )
        )
        existing.update(u for u in rows if u is not None)
    added = 0
    for item in converted:
        if item.client_uuid in existing:
            continue
        existing.add(item.client_uuid)
        extra: dict[str, Any] = {}
        if item.collected_at is not None:
            extra["collected_at"] = item.collected_at
        session.add(
            FormSubmission(
                organization_id=org_id,
                project_id=project.id,
                form_id=form.id,
                answers=item.answers,
                form_version=form.version,
                latitude=item.latitude,
                longitude=item.longitude,
                client_uuid=item.client_uuid,
                location="KoboToolbox",
                submitted_by=member.user_id,
                **extra,
            )
        )
        added += 1
    form.kobo_pulled_at = datetime.now(UTC)
    _log(
        session,
        member,
        "form.kobo_pulled",
        "form",
        form.id,
        {"added": added, "rejected": rejected, "asset": form.kobo_asset_uid},
    )
    await session.commit()
    return KoboPullOut(
        added=added,
        already=len(converted) - added,
        rejected=rejected,
        errors=errors,
        pulled_at=form.kobo_pulled_at,
    )


@router.get("/{form_id}", response_model=FormOut)
async def get_form(
    org_id: UUID, project_id: UUID, form_id: UUID, _: Collector, session: SessionDep
) -> FormOut:
    project = await svc.get_project(session, org_id, project_id)
    form = await _get(session, project, form_id)
    return _out(form, await _count(session, form))


def _only_personal_changed(form: CollectionForm, fields: list[FormField]) -> bool:
    """Seuls la mention « personnelle » ou les traductions changent : pas de nouvelle version
    (les réponses gardent les choix d'origine)."""

    def strip(items: list[FormField]) -> list[dict[str, Any]]:
        return [
            {
                **f.model_dump(exclude={"personal", "translations", "fields"}),
                "fields": strip(f.fields),
            }
            for f in items
        ]

    return strip(_fields(form)) == strip(fields)


@router.patch("/{form_id}", response_model=FormOut, dependencies=[plan_feature("forms")])
async def update_form(
    org_id: UUID,
    project_id: UUID,
    form_id: UUID,
    body: FormUpdate,
    member: Planner,
    session: SessionDep,
) -> FormOut:
    project = await svc.get_project(session, org_id, project_id)
    form = await _get(session, project, form_id)
    submissions = await _count(session, form)
    data = body.model_dump(exclude_unset=True)
    new_version = False
    if "fields" in data and submissions and not _only_personal_changed(form, body.fields or []):
        # Les réponses déjà reçues gardent leur sens : une question gardée ne change pas de
        # type. Le reste (ajout, retrait, libellé, choix) crée une nouvelle version, et la série
        # de réponses continue.
        if changed := _changed_types(_fields(form), body.fields or []):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Des réponses ont déjà été reçues : le type de ces questions ne peut plus "
                f"changer ({', '.join(changed)}). Ajoutez plutôt une nouvelle question.",
            )
        form.previous_fields = [
            *(form.previous_fields or []),
            {
                "version": form.version,
                "fields": form.fields,
                "changed_at": datetime.now(UTC).isoformat(),
            },
        ]
        form.version += 1
        new_version = True
    if "activity_id" in data:
        await _check_activity(session, project, body.activity_id)
    if data.get("kobo_asset_uid", "") is None:
        data.pop("kobo_asset_uid")
    for key, value in data.items():
        setattr(form, key, value)
    _log(
        session,
        member,
        "form.updated",
        "form",
        form.id,
        {
            "title": form.title,
            **({"status": body.status} if body.status else {}),
            **({"version": form.version} if new_version else {}),
        },
    )
    await session.commit()
    await session.refresh(form)
    return _out(form, submissions)


@router.delete(
    "/{form_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[plan_feature("forms")]
)
async def delete_form(
    org_id: UUID, project_id: UUID, form_id: UUID, member: Planner, session: SessionDep
) -> None:
    project = await svc.get_project(session, org_id, project_id)
    form = await _get(session, project, form_id)
    if await _count(session, form) and member.role.value not in ("admin", "project_manager"):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Ce formulaire a des réponses : seul un responsable peut le supprimer",
        )
    _log(session, member, "form.deleted", "form", form.id, {"title": form.title})
    keys = await _photo_keys(session, FormPhoto.form_id == form.id)
    await session.delete(form)
    await session.commit()
    await _delete_files(keys)


# --- Photos des questions « photo » ------------------------------------------------------

PHOTO_NOT_FOUND = "Photo introuvable : renvoyez-la avant la réponse"


async def _photo_keys(session: SessionDep, condition: Any) -> list[str]:
    rows = await session.execute(
        select(FormPhoto.storage_key, FormPhoto.thumbnail_key).where(condition)
    )
    return [key for row in rows for key in row if key]


async def _delete_files(keys: list[str]) -> None:
    storage = get_storage()
    for key in keys:
        await storage.delete(key)


async def _claimable_photos(
    session: SessionDep, form: CollectionForm, ids: list[UUID]
) -> list[FormPhoto]:
    """Photos citées par une réponse : déposées pour ce formulaire et pas encore rattachées."""
    if not ids:
        return []
    if len(set(ids)) != len(ids):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "La même photo est citée deux fois"
        )
    photos = list(
        await session.scalars(
            select(FormPhoto).where(
                FormPhoto.id.in_(ids),
                FormPhoto.form_id == form.id,
                FormPhoto.submission_id.is_(None),
            )
        )
    )
    if len(photos) != len(ids):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, PHOTO_NOT_FOUND)
    return photos


@router.post(
    "/{form_id}/photos",
    response_model=FormPhotoOut,
    status_code=201,
    dependencies=[plan_feature("forms")],
)
async def upload_photo(
    org_id: UUID,
    project_id: UUID,
    form_id: UUID,
    file: UploadFile,
    member: Collector,
    session: SessionDep,
    response: Response,
    client_uuid: Annotated[UUID | None, Form()] = None,
    consent_given: Annotated[bool, Form()] = False,
) -> FormPhoto:
    """Photo d'une question « photo », déposée avant la réponse qui la cite (hors ligne, la file
    d'envoi la dépose d'abord). EXIF retiré, visages floutés dans la vignette."""
    project = await svc.get_project(session, org_id, project_id)
    form = await _get(session, project, form_id)
    if client_uuid:
        existing = await session.scalar(
            select(FormPhoto).where(
                FormPhoto.client_uuid == client_uuid, FormPhoto.form_id == form.id
            )
        )
        if existing is not None:
            response.status_code = status.HTTP_200_OK
            return existing
    if form.status != "published":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Ce formulaire n'accepte pas de réponses (brouillon ou clos)",
        )
    limit = get_settings().max_upload_mb
    data = await file.read(limit * 1024 * 1024 + 1)
    if len(data) > limit * 1024 * 1024:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE, f"Fichier trop volumineux (maximum {limit} Mo)"
        )
    try:
        processed = await process(data, file.filename or "photo", file.content_type)
    except UnsupportedFile:
        processed = None
    if processed is None or not processed.is_image:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Photo attendue (JPEG, PNG ou WebP)"
        )
    storage = get_storage()
    photo_id = uuid4()
    prefix = f"{org_id}/{project.id}/forms/{form.id}/{photo_id}"
    key = f"{prefix}.{IMAGE_TYPES[processed.content_type]}"
    stored = processed.stored or data
    await storage.put(key, stored, processed.content_type)
    thumbnail_key = ""
    if processed.thumbnail:
        thumbnail_key = f"{prefix}-vignette.webp"
        await storage.put(thumbnail_key, processed.thumbnail, "image/webp")
    photo = FormPhoto(
        id=photo_id,
        organization_id=org_id,
        project_id=project.id,
        form_id=form.id,
        client_uuid=client_uuid,
        content_type=processed.content_type,
        size_bytes=len(stored),
        sha256=processed.sha256,
        storage_key=key,
        thumbnail_key=thumbnail_key,
        faces=int(processed.extra.get("faces") or 0),
        consent_given=consent_given,
        uploaded_by=member.user_id,
    )
    session.add(photo)
    await session.commit()
    await session.refresh(photo)
    return photo


@router.get("/{form_id}/photos/{photo_id}/{variant}")
async def photo_file(
    org_id: UUID,
    project_id: UUID,
    form_id: UUID,
    photo_id: UUID,
    variant: str,
    member: Planner,
    session: SessionDep,
) -> Response:
    """Vignette (visages floutés) ou original : l'original d'une photo avec visages est réservé
    aux responsables et à son auteur, et sa consultation est journalisée."""
    if variant not in ("file", "thumbnail"):
        raise svc.not_found("Fichier")
    project = await svc.get_project(session, org_id, project_id)
    form = await _get(session, project, form_id)
    photo = await session.scalar(
        select(FormPhoto).where(FormPhoto.id == photo_id, FormPhoto.form_id == form.id)
    )
    if photo is None:
        raise svc.not_found("Photo")
    if variant == "file" and photo.faces:
        if member.role not in FACE_ROLES and photo.uploaded_by != member.user_id:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Photo avec visages : l'original est réservé aux responsables",
            )
        await record_access(
            session,
            organization_id=org_id,
            actor_id=member.user_id,
            action="form.photo_original_viewed",
            entity_type="form",
            entity_id=form.id,
            data={"photo": str(photo.id)},
        )
        await session.commit()
    key = photo.storage_key if variant == "file" else photo.thumbnail_key
    if not key:
        raise svc.not_found("Vignette")
    content = await get_storage().get(key)
    return Response(
        content,
        media_type=photo.content_type if variant == "file" else "image/webp",
        headers={
            "Cache-Control": "private, max-age=3600",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


# --- Réponses ---------------------------------------------------------------------------


@router.post(
    "/{form_id}/submissions",
    response_model=SubmissionOut,
    status_code=201,
    dependencies=[plan_feature("forms")],
)
async def submit(
    org_id: UUID,
    project_id: UUID,
    form_id: UUID,
    body: SubmissionIn,
    member: Collector,
    session: SessionDep,
    response: Response,
) -> FormSubmission:
    project = await svc.get_project(session, org_id, project_id)
    form = await _get(session, project, form_id)
    if body.client_uuid:
        existing = await session.scalar(
            select(FormSubmission).where(
                FormSubmission.client_uuid == body.client_uuid,
                FormSubmission.form_id == form.id,
            )
        )
        if existing is not None:
            response.status_code = status.HTTP_200_OK
            return existing
    if form.status != "published":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Ce formulaire n'accepte pas de réponses (brouillon ou clos)",
        )
    try:
        answers = forms_svc.validate_answers(_fields(form, body.form_version), body.answers)
    except forms_svc.InvalidAnswers as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    photos = await _claimable_photos(
        session, form, forms_svc.photo_ids(_fields(form, body.form_version), answers)
    )
    data = body.model_dump(exclude={"answers"}, exclude_none=True)
    data["form_version"] = body.form_version or form.version
    submission = FormSubmission(
        **data,
        answers=answers,
        organization_id=org_id,
        project_id=project.id,
        form_id=form.id,
        submitted_by=member.user_id,
    )
    session.add(submission)
    await session.flush()
    for photo in photos:
        photo.submission_id = submission.id
    await session.commit()
    await session.refresh(submission)
    return submission


REVIEW_LABELS = {"pending": "À vérifier", "validated": "Validée", "rejected": "Rejetée"}


async def _submissions(
    session: SessionDep, form: CollectionForm, *, with_rejected: bool = True
) -> list[tuple[FormSubmission, str]]:
    query = (
        select(FormSubmission, User.full_name)
        .outerjoin(User, User.id == FormSubmission.submitted_by)
        .where(FormSubmission.form_id == form.id)
        .order_by(FormSubmission.collected_at, FormSubmission.created_at)
    )
    if not with_rejected:
        query = query.where(FormSubmission.review_status != "rejected")
    rows = await session.execute(query)
    return [(s, name or "") for s, name in rows]


async def _duplicates(session: SessionDep, form: CollectionForm) -> set[UUID]:
    """Réponses identiques (mêmes réponses à toutes les questions) à une autre du formulaire."""
    groups = (
        select(FormSubmission.answers)
        .where(FormSubmission.form_id == form.id, FormSubmission.answers != {})
        .group_by(FormSubmission.answers)
        .having(func.count() > 1)
    )
    return set(
        await session.scalars(
            select(FormSubmission.id).where(
                FormSubmission.form_id == form.id, FormSubmission.answers.in_(groups)
            )
        )
    )


@router.get("/{form_id}/submissions", response_model=list[SubmissionOut])
async def list_submissions(
    org_id: UUID,
    project_id: UUID,
    form_id: UUID,
    member: Planner,
    session: SessionDep,
    response: Response,
    review: ReviewStatus | None = None,
    submitted_by: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    duplicates: bool = False,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    personal: Annotated[
        bool, Query(description="Afficher les réponses personnelles (consultation journalisée)")
    ] = False,
) -> list[SubmissionOut]:
    """Réponses filtrées, les plus récentes d'abord ; le total est dans `X-Total-Count`.

    Les réponses aux questions « Donnée personnelle » sont masquées par défaut ; les afficher
    est inscrit au journal des consultations. `X-Personal-Fields` indique s'il y en a."""
    project = await svc.get_project(session, org_id, project_id)
    form = await _get(session, project, form_id)
    top, groups = retention.personal_keys(form)
    response.headers["X-Personal-Fields"] = "1" if top or groups else "0"
    if personal and (top or groups):
        await record_access(
            session,
            organization_id=org_id,
            actor_id=member.user_id,
            action="form.personal_viewed",
            entity_type="form",
            entity_id=form.id,
        )
        await session.commit()
    doubles = await _duplicates(session, form)
    conditions = [FormSubmission.form_id == form.id]
    if review:
        conditions.append(FormSubmission.review_status == review)
    if submitted_by:
        conditions.append(FormSubmission.submitted_by == submitted_by)
    if date_from:
        conditions.append(func.date(FormSubmission.collected_at) >= date_from)
    if date_to:
        conditions.append(func.date(FormSubmission.collected_at) <= date_to)
    if duplicates:
        conditions.append(FormSubmission.id.in_(doubles or {UUID(int=0)}))
    total = await session.scalar(select(func.count()).where(*conditions)) or 0
    rows = await session.execute(
        select(FormSubmission, User.full_name)
        .outerjoin(User, User.id == FormSubmission.submitted_by)
        .where(*conditions)
        .order_by(FormSubmission.collected_at.desc(), FormSubmission.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    response.headers["X-Total-Count"] = str(total)
    hide = not personal and bool(top or groups)
    return [
        SubmissionOut.model_validate(s).model_copy(
            update={
                "submitter_name": name or "",
                "possible_duplicate": s.id in doubles,
                **({"answers": _masked(s.answers or {}, top, groups)} if hide else {}),
            }
        )
        for s, name in rows
    ]


HIDDEN = "•••"


def _masked(answers: dict[str, Any], top: set[str], groups: dict[str, set[str]]) -> dict[str, Any]:
    """Réponses personnelles remplacées par « ••• » (la présence d'une réponse reste visible)."""
    out = {k: (HIDDEN if k in top and v is not None else v) for k, v in answers.items()}
    for key, sub in groups.items():
        entries = out.get(key)
        if isinstance(entries, list):
            out[key] = [
                {k: (HIDDEN if k in sub else v) for k, v in e.items()} if isinstance(e, dict) else e
                for e in entries
            ]
    return out


@router.post("/{form_id}/submissions/{submission_id}/review", response_model=SubmissionOut)
async def review_submission(
    org_id: UUID,
    project_id: UUID,
    form_id: UUID,
    submission_id: UUID,
    body: SubmissionReview,
    member: Planner,
    session: SessionDep,
) -> SubmissionOut:
    """Valider ou rejeter une réponse (motif obligatoire pour un rejet)."""
    project = await svc.get_project(session, org_id, project_id)
    form = await _get(session, project, form_id)
    submission = await session.scalar(
        select(FormSubmission).where(
            FormSubmission.id == submission_id, FormSubmission.form_id == form.id
        )
    )
    if submission is None:
        raise svc.not_found("Réponse")
    comment = body.comment.strip()
    if body.status == "rejected" and not comment:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Expliquez pourquoi la réponse est rejetée"
        )
    submission.review_status = body.status
    submission.review_comment = comment
    reviewed = body.status != "pending"
    submission.reviewed_by = member.user_id if reviewed else None
    submission.reviewed_at = datetime.now(UTC) if reviewed else None
    _log(
        session,
        member,
        f"form.submission_{body.status}",
        "form",
        form.id,
        {"title": form.title, "submission": str(submission.id)},
    )
    await session.commit()
    await session.refresh(submission)
    return SubmissionOut.model_validate(submission)


@router.delete(
    "/{form_id}/submissions/{submission_id}", status_code=204, dependencies=[plan_feature("forms")]
)
async def delete_submission(
    org_id: UUID,
    project_id: UUID,
    form_id: UUID,
    submission_id: UUID,
    member: ProjectAdmin,
    session: SessionDep,
) -> None:
    project = await svc.get_project(session, org_id, project_id)
    form = await _get(session, project, form_id)
    submission = await session.scalar(
        select(FormSubmission).where(
            FormSubmission.id == submission_id, FormSubmission.form_id == form.id
        )
    )
    if submission is None:
        raise svc.not_found("Réponse")
    _log(session, member, "form.submission_deleted", "form", form.id, {"title": form.title})
    keys = await _photo_keys(session, FormPhoto.submission_id == submission.id)
    await session.delete(submission)
    await session.commit()
    await _delete_files(keys)


@router.get("/{form_id}/summary", response_model=FormSummary)
async def summary(
    org_id: UUID, project_id: UUID, form_id: UUID, _: Collector, session: SessionDep
) -> FormSummary:
    project = await svc.get_project(session, org_id, project_id)
    form = await _get(session, project, form_id)
    # Les réponses rejetées à la revue ne comptent pas.
    rows = await session.scalars(
        select(FormSubmission)
        .where(FormSubmission.form_id == form.id, FormSubmission.review_status != "rejected")
        .order_by(FormSubmission.collected_at)
    )
    return forms_svc.summarize(_fields(form), list(rows))


def _cell(value: Any, language: str = "fr") -> Any:
    if isinstance(value, bool):
        return tr("Oui" if value else "Non", language)
    if isinstance(value, dict) and "photo_id" in value:
        return f"photo {value['photo_id']}"
    if isinstance(value, list) and value and isinstance(value[0], dict):
        # Groupe répété : le détail est dans sa feuille.
        return len(value)
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    if isinstance(value, dict) and "latitude" in value:
        return f"{value['latitude']}, {value['longitude']}"
    return value


def _workbook(
    form: CollectionForm,
    rows: list[tuple[FormSubmission, str]],
    personal: bool,
    language: str = "fr",
) -> bytes:
    fields = [f for f in all_fields(form) if (personal or not f.personal) and f.type != "note"]
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = tr("Réponses", language)
    headers = [
        tr(h, language)
        for h in ("Date de collecte", "Saisi par", "Lieu", "Latitude", "Longitude", "Revue")
    ]
    _sheet(ws, headers + [f.label for f in fields], [18, 20, 20, 11, 11, 14] + [24] * len(fields))
    for submission, name in rows:
        ws.append(
            [
                submission.collected_at.strftime("%d/%m/%Y %H:%M"),
                name,
                submission.location,
                submission.latitude,
                submission.longitude,
                tr(REVIEW_LABELS[submission.review_status], language),
                *(_cell(submission.answers.get(f.key), language) for f in fields),
            ]
        )
    _wrap(ws)
    # Une feuille par groupe répété : une ligne par entrée, reliée à sa réponse par son numéro.
    for number, group in enumerate((f for f in fields if f.type == "repeat"), start=1):
        sub = [f for f in group.fields if (personal or not f.personal) and f.type != "note"]
        sheet = wb.create_sheet(f"{number}. {group.label}"[:31].replace("/", "-"))
        heads = [tr(h, language) for h in ("Réponse n°", "Date de collecte", "Entrée n°")]
        _sheet(sheet, heads + [f.label for f in sub], [11, 18, 10] + [24] * len(sub))
        for index, (submission, _) in enumerate(rows, start=1):
            for position, entry in enumerate(submission.answers.get(group.key) or [], start=1):
                sheet.append(
                    [
                        index,
                        submission.collected_at.strftime("%d/%m/%Y %H:%M"),
                        position,
                        *(_cell(entry.get(f.key), language) for f in sub),
                    ]
                )
        _wrap(sheet)
    return save_as_text(wb)


@router.get("/{form_id}/export.xlsx", response_class=Response)
async def export_submissions(
    org_id: UUID,
    project_id: UUID,
    form_id: UUID,
    member: Planner,
    session: SessionDep,
    personal: bool = Query(default=False, description="Inclure les questions personnelles"),
) -> Response:
    project = await svc.get_project(session, org_id, project_id)
    form = await _get(session, project, form_id)
    submissions = await _submissions(session, form)
    content = await asyncio.to_thread(_workbook, form, submissions, personal, project.language)
    # Un export emporte les réponses hors de l'application : il est toujours journalisé.
    _log(
        session,
        member,
        "form.exported",
        "form",
        form.id,
        {"title": form.title, "rows": len(submissions), "personal": personal},
    )
    await session.commit()
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{project.code}-formulaire.xlsx"'},
    )

"""Modèles de documents de l'organisation (TdR, rapports d'activité, rapports périodiques)."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile, status
from sqlalchemy import func, select

from app import i18n
from app.api.deps import AnyMember, SessionDep, require_membership
from app.api.projects import _log
from app.i18n import tr
from app.models import DocumentTemplate, Membership, Role
from app.schemas.template import (
    BuiltinSection,
    BuiltinTemplates,
    DonorFormat,
    TemplateIn,
    TemplateKind,
    TemplateOut,
    TemplateUpdate,
)
from app.services import billing, donor_formats
from app.services import periodic as periodic_svc
from app.services import projects as svc
from app.services import report as report_svc
from app.services import tor as tor_svc
from app.services import tor_knowledge as knowledge

router = APIRouter(prefix="/orgs/{org_id}/templates", tags=["modèles"])

# Modèles communs à l'organisation : l'administrateur, les chefs de projet et les chargés de
# suivi-évaluation les créent et les modifient ; les autres rôles les consultent.
Manager = Annotated[
    Membership,
    Depends(require_membership(Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER)),
]


def _builtin(sections: list[tuple[str, str]], computed: set[str]) -> list[BuiltinSection]:
    return [BuiltinSection(key=k, title=tr(t), computed=k in computed) for k, t in sections]


@router.get("/builtin", response_model=BuiltinTemplates)
async def builtin_templates(org_id: UUID, _: AnyMember) -> BuiltinTemplates:
    """Sections intégrées à l'application, point de départ d'un nouveau modèle."""
    return BuiltinTemplates(
        tor=_builtin(tor_svc.DEFAULT_SECTIONS, {tor_svc.BUDGET_KEY}),
        report=_builtin(report_svc.REPORT_SECTIONS, report_svc.COMPUTED),
        periodic=_builtin(periodic_svc.PERIODIC_SECTIONS, periodic_svc.COMPUTED),
    )


@router.get("/donor-formats", response_model=list[DonorFormat])
async def donor_format_list(org_id: UUID, _: AnyMember) -> list[DonorFormat]:
    """Formats de rapport des principaux bailleurs (UE, Nations unies, IPTT), à relire."""
    return [DonorFormat.model_validate(f) for f in donor_formats.catalog(i18n.current())]


@router.get("", response_model=list[TemplateOut])
async def list_templates(org_id: UUID, _: AnyMember, session: SessionDep) -> list[DocumentTemplate]:
    rows = await session.scalars(
        select(DocumentTemplate)
        .where(DocumentTemplate.organization_id == org_id)
        .order_by(DocumentTemplate.kind, DocumentTemplate.donor, DocumentTemplate.name)
    )
    return list(rows)


async def _get(session: SessionDep, org_id: UUID, template_id: UUID) -> DocumentTemplate:
    template = await session.scalar(
        select(DocumentTemplate).where(
            DocumentTemplate.id == template_id, DocumentTemplate.organization_id == org_id
        )
    )
    if template is None:
        raise svc.not_found("Modèle")
    return template


async def _single_default(session: SessionDep, template: DocumentTemplate) -> None:
    """Un seul modèle par défaut par type de document et par bailleur."""
    if not template.is_default:
        return
    others = await session.scalars(
        select(DocumentTemplate).where(
            DocumentTemplate.organization_id == template.organization_id,
            DocumentTemplate.kind == template.kind,
            func.lower(DocumentTemplate.donor) == template.donor.lower(),
            DocumentTemplate.id != template.id,
        )
    )
    for other in others:
        other.is_default = False


def _dump(body: TemplateIn | TemplateUpdate) -> dict[str, Any]:
    return body.model_dump(exclude_unset=isinstance(body, TemplateUpdate))


def _builtin_sections(kind: str) -> tuple[list[tuple[str, str]], set[str]]:
    if kind == "tor":
        sections, computed = tor_svc.DEFAULT_SECTIONS, {tor_svc.BUDGET_KEY}
    elif kind == "report":
        sections, computed = report_svc.REPORT_SECTIONS, set(report_svc.COMPUTED)
    else:
        sections = periodic_svc.PERIODIC_SECTIONS + periodic_svc.MONTHLY_SECTIONS
        computed = set(periodic_svc.COMPUTED)
    # Intitulés français et anglais : un document en anglais retrouve aussi les sections.
    return [*sections, *((k, tr(t, "en")) for k, t in sections)], computed


@router.post("/import", response_model=TemplateIn)
async def import_template(
    org_id: UUID,
    file: UploadFile,
    member: Manager,
    session: SessionDep,
    kind: Annotated[TemplateKind, Form()] = "tor",
) -> TemplateIn:
    """Modèle proposé à partir d'un document téléversé (Word, PDF texte, .txt) : ses titres
    deviennent les sections, son contenu type la consigne de chacune, et son texte est gardé
    avec le modèle pour que Trasséo en reprenne aussi le fond. Rien n'est enregistré :
    l'équipe relit la proposition, puis l'enregistre comme un modèle saisi à la main."""
    await billing.require_feature(session, org_id, "templates")
    data = await file.read()
    filename = file.filename or "modele"
    text, file_kind = knowledge.read_upload(data, filename, file.content_type)
    parts = knowledge.outline(data, file_kind, text)
    if not parts:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Aucune section repérée dans ce document : donnez des titres à ses parties (styles "
            "Titre 1 ou Titre 2 de Word, ou titres numérotés), puis réessayez",
        )
    builtin, computed = _builtin_sections(kind)
    sections = knowledge.template_sections(parts, builtin, computed)
    _log(session, member, "template.imported", "organization", org_id, {"filename": filename})
    await session.commit()
    name = filename.rsplit(".", 1)[0].strip()[:200]
    return TemplateIn.model_validate(
        {
            "kind": kind,
            "name": name if len(name) >= 2 else "Modèle",
            "sections": sections,
            "source_name": filename[:300],
            "source_text": text,
        }
    )


@router.post("", response_model=TemplateOut, status_code=status.HTTP_201_CREATED)
async def create_template(
    org_id: UUID, body: TemplateIn, member: Manager, session: SessionDep
) -> DocumentTemplate:
    await billing.require_feature(session, org_id, "templates")
    template = DocumentTemplate(**_dump(body), organization_id=org_id, created_by=member.user_id)
    session.add(template)
    await session.flush()
    await _single_default(session, template)
    _log(session, member, "template.created", "template", template.id, {"name": template.name})
    await session.commit()
    await session.refresh(template)
    return template


@router.patch("/{template_id}", response_model=TemplateOut)
async def update_template(
    org_id: UUID, template_id: UUID, body: TemplateUpdate, member: Manager, session: SessionDep
) -> DocumentTemplate:
    await billing.require_feature(session, org_id, "templates")
    template = await _get(session, org_id, template_id)
    for field, value in _dump(body).items():
        setattr(template, field, value.strip() if isinstance(value, str) else value)
    await session.flush()
    await _single_default(session, template)
    _log(session, member, "template.updated", "template", template.id, {"name": template.name})
    await session.commit()
    await session.refresh(template)
    return template


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_template(
    org_id: UUID, template_id: UUID, member: Manager, session: SessionDep
) -> None:
    """Les documents déjà rédigés gardent leurs sections ; seule la mise en page change."""
    template = await _get(session, org_id, template_id)
    _log(session, member, "template.deleted", "template", template.id, {"name": template.name})
    await session.delete(template)
    await session.commit()

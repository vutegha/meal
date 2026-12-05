"""Apprentissage des TdR : ce que Trasséo a retenu pour l'organisation, consignes et TdR importés.

Lecture : les rôles qui voient l'onglet TdR. Écriture (consignes, imports, retrait) : les rôles
qui gèrent les modèles de documents (administrateur, chef de projet, chargé de suivi-évaluation).
Activer ou couper l'apprentissage : l'administrateur.
"""

import re
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile, status
from sqlalchemy import select

from app.api.deps import OrgAdmin, SessionDep, require_membership
from app.api.projects import _log
from app.i18n import tr
from app.models import Membership, Organization, Role, TorKnowledge
from app.schemas.tor import (
    ImportedTemplate,
    KnowledgeDetail,
    KnowledgeList,
    KnowledgeOut,
    KnowledgeUpdate,
    KnowledgeUse,
    LearningIn,
    NoteIn,
    UploadOut,
)
from app.services import billing
from app.services import projects as svc
from app.services import tor as tor_svc
from app.services import tor_knowledge as knowledge

router = APIRouter(prefix="/orgs/{org_id}/tor-knowledge", tags=["TdR"])

Reader = Annotated[
    Membership,
    Depends(require_membership(Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER, Role.FINANCE)),
]
Manager = Annotated[
    Membership,
    Depends(require_membership(Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER)),
]

PREVIEW_CHARS = 280


def _out(row: TorKnowledge, cls: type[KnowledgeOut] = KnowledgeOut) -> KnowledgeOut:
    # Aperçu sur une ligne, sans les marques de titre Markdown des TdR approuvés.
    preview = " ".join(re.sub(r"(?m)^#+\s*", "", row.content).split())
    extra = {"before": row.before, "content": row.content} if cls is KnowledgeDetail else {}
    return cls.model_validate(
        {
            **{f: getattr(row, f) for f in KnowledgeOut.model_fields if hasattr(row, f)},
            "preview": preview[:PREVIEW_CHARS] + ("…" if len(preview) > PREVIEW_CHARS else ""),
            "chars": len(row.content),
            **extra,
        }
    )


async def _get(session: SessionDep, org_id: UUID, item_id: UUID) -> TorKnowledge:
    row = await session.scalar(
        select(TorKnowledge).where(
            TorKnowledge.id == item_id, TorKnowledge.organization_id == org_id
        )
    )
    if row is None:
        raise svc.not_found("Élément")
    return row


@router.get("", response_model=KnowledgeList)
async def list_knowledge(org_id: UUID, _: Reader, session: SessionDep) -> KnowledgeList:
    rows = await session.scalars(
        select(TorKnowledge)
        .where(TorKnowledge.organization_id == org_id)
        .order_by(TorKnowledge.updated_at.desc())
    )
    return KnowledgeList(
        learning=await knowledge.learning_enabled(session, org_id),
        items=[_out(row) for row in rows],
    )


@router.get("/{item_id}", response_model=KnowledgeDetail)
async def get_knowledge(
    org_id: UUID, item_id: UUID, _: Reader, session: SessionDep
) -> KnowledgeOut:
    return _out(await _get(session, org_id, item_id), KnowledgeDetail)


@router.put("/learning", response_model=LearningIn)
async def set_learning(
    org_id: UUID, body: LearningIn, admin: OrgAdmin, session: SessionDep
) -> LearningIn:
    """Couper l'apprentissage n'efface rien : les éléments déjà retenus restent, inutilisés."""
    org = await session.get_one(Organization, org_id)
    org.tor_learning = body.enabled
    _log(session, admin, "tor_knowledge.learning", "organization", org_id, {"on": body.enabled})
    await session.commit()
    return body


@router.post("/notes", response_model=KnowledgeOut, status_code=status.HTTP_201_CREATED)
async def add_note(
    org_id: UUID, body: NoteIn, member: Manager, session: SessionDep
) -> KnowledgeOut:
    content = body.content.strip()
    row = TorKnowledge(
        organization_id=org_id,
        kind="note",
        title=" ".join(content.split())[:120],
        content=content,
        donor=body.donor.strip(),
        created_by=member.user_id,
    )
    session.add(row)
    await session.flush()
    _log(session, member, "tor_knowledge.note_added", "tor_knowledge", row.id, {})
    await session.commit()
    await session.refresh(row)
    return _out(row)


@router.post("/upload", response_model=UploadOut, status_code=status.HTTP_201_CREATED)
async def upload_reference(
    org_id: UUID,
    file: UploadFile,
    member: Manager,
    session: SessionDep,
    use_as: Annotated[KnowledgeUse, Form()] = "context",
    donor: Annotated[str, Form(max_length=200)] = "",
) -> UploadOut:
    """TdR existant (Word, PDF, texte) : comme modèle (structure et style à suivre, et modèle de
    sections quand la formule les permet) ou comme contexte. Seul son texte est gardé."""
    data = await file.read()
    filename = (file.filename or "TdR")[:300]
    text, kind = knowledge.read_upload(data, filename, file.content_type)
    donor = donor.strip()
    row = TorKnowledge(
        organization_id=org_id,
        kind="reference",
        use_as=use_as,
        title=filename,
        content=text,
        donor=donor,
        created_by=member.user_id,
    )
    session.add(row)
    await session.flush()
    template, note = None, ""
    if use_as == "model":
        parts = knowledge.outline(data, kind, text)
        features = billing.features_of(await billing.get_subscription(session, org_id))
        if not parts:
            note = "no_sections"
        elif "templates" not in features:
            note = "plan"
        else:
            org = await session.get_one(Organization, org_id)
            name = tr(
                "Modèle importé : {name}", org.default_language, name=filename.rsplit(".", 1)[0]
            )
            created = await knowledge.create_template(
                session,
                org_id,
                name,
                donor,
                parts,
                member.user_id,
                tor_svc.DEFAULT_SECTIONS,
                filename,
                text,
            )
            row.template_id = created.id
            template = ImportedTemplate(
                id=created.id,
                name=created.name,
                sections=len(created.sections),
                is_default=created.is_default,
            )
    _log(
        session,
        member,
        "tor_knowledge.uploaded",
        "tor_knowledge",
        row.id,
        {"filename": filename, "use_as": use_as, "template": bool(template)},
    )
    await session.commit()
    await session.refresh(row)
    return UploadOut(item=_out(row), template=template, template_note=note)


@router.patch("/{item_id}", response_model=KnowledgeOut)
async def update_knowledge(
    org_id: UUID, item_id: UUID, body: KnowledgeUpdate, member: Manager, session: SessionDep
) -> KnowledgeOut:
    row = await _get(session, org_id, item_id)
    changes = body.model_dump(exclude_unset=True)
    if "use_as" in changes and row.kind != "reference":
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Seul un TdR importé peut servir de modèle",
        )
    for field, value in changes.items():
        if value is not None:
            setattr(row, field, value.strip() if isinstance(value, str) else value)
    _log(
        session, member, "tor_knowledge.updated", "tor_knowledge", row.id, {"fields": list(changes)}
    )
    await session.commit()
    await session.refresh(row)
    return _out(row)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_knowledge(
    org_id: UUID, item_id: UUID, member: Manager, session: SessionDep
) -> None:
    """Oublie l'élément ; un modèle de sections créé depuis un import reste dans les modèles."""
    row = await _get(session, org_id, item_id)
    _log(session, member, "tor_knowledge.deleted", "tor_knowledge", row.id, {"kind": row.kind})
    await session.delete(row)
    await session.commit()

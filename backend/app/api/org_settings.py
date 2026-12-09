"""Réglages de l'espace, logo de l'organisation et ajout de membres en lot.

- `GET/PATCH /orgs/{org}/settings` : langue par défaut et délais des rappels (administrateur).
- `GET/PUT/DELETE /orgs/{org}/logo` : logo PNG ou JPEG, réencodé en PNG sans métadonnées.
- `POST /orgs/{org}/members/import` : liste CSV ou Excel (e-mail, nom, rôle, fonction) ;
  `dry_run=true` montre ce qui serait fait sans rien créer.
"""

import csv
import io
import unicodedata
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response, UploadFile, status
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import undefer

from app.api.deps import AnyMember, OrgAdmin, SessionDep
from app.api.organizations import added_out, invite_member
from app.i18n import tr, translate_message
from app.models import Organization, Role
from app.schemas.form import KoboSettingsIn, KoboSettingsOut
from app.schemas.profile import ImportOut, ImportRow, OrgSettingsOut, OrgSettingsUpdate
from app.services import audit, invoicing, kobo

router = APIRouter(prefix="/orgs/{org_id}", tags=["organizations"])

IMPORT_MAX_BYTES = 1024 * 1024
IMPORT_MAX_ROWS = 200

# En-têtes reconnus (sans accents, en minuscules) et rôles écrits en toutes lettres.
HEADERS = {
    "email": ("email", "e-mail", "courriel", "adresse e-mail", "adresse email", "mail"),
    "full_name": ("nom", "nom complet", "full name", "name", "nom et prenom", "noms"),
    "role": ("role", "profil"),
    "job_title": ("fonction", "poste", "job title", "titre", "position"),
}
ROLE_WORDS = {
    "admin": Role.ADMIN,
    "administrateur": Role.ADMIN,
    "administratrice": Role.ADMIN,
    "chef de projet": Role.PROJECT_MANAGER,
    "project manager": Role.PROJECT_MANAGER,
    "project_manager": Role.PROJECT_MANAGER,
    "charge meal": Role.MEAL_OFFICER,
    "chargee meal": Role.MEAL_OFFICER,
    "meal officer": Role.MEAL_OFFICER,
    "meal_officer": Role.MEAL_OFFICER,
    "meal": Role.MEAL_OFFICER,
    "agent terrain": Role.FIELD_AGENT,
    "agent de terrain": Role.FIELD_AGENT,
    "field agent": Role.FIELD_AGENT,
    "field_agent": Role.FIELD_AGENT,
    "finance": Role.FINANCE,
    "lecteur": Role.VIEWER,
    "lectrice": Role.VIEWER,
    "viewer": Role.VIEWER,
}
_EMAIL = TypeAdapter(EmailStr)


@router.get("/settings", response_model=OrgSettingsOut)
async def get_settings_(org_id: UUID, _: OrgAdmin, session: SessionDep) -> Organization:
    return await session.get_one(Organization, org_id)


@router.patch("/settings", response_model=OrgSettingsOut)
async def update_settings(
    org_id: UUID, body: OrgSettingsUpdate, admin: OrgAdmin, session: SessionDep
) -> Organization:
    org = await session.get_one(Organization, org_id)
    changes: dict[str, Any] = body.model_dump(exclude_unset=True, exclude_none=True)
    for key, value in changes.items():
        setattr(org, key, value)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="organization.settings_updated",
        entity_type="organization",
        entity_id=org_id,
        data=changes,
    )
    await session.commit()
    await session.refresh(org)
    return org


# --- KoboToolbox -----------------------------------------------------------------------------


@router.get("/kobo", response_model=KoboSettingsOut)
async def get_kobo(org_id: UUID, _: OrgAdmin, session: SessionDep) -> KoboSettingsOut:
    org = await session.get_one(Organization, org_id)
    return KoboSettingsOut(server=org.kobo_server, token_set=bool(org.kobo_token))


@router.put("/kobo", response_model=KoboSettingsOut)
async def set_kobo(
    org_id: UUID, body: KoboSettingsIn, admin: OrgAdmin, session: SessionDep
) -> KoboSettingsOut:
    """Enregistre le serveur et le jeton personnel KoboToolbox après un essai de connexion."""
    try:
        server = kobo.normalize_server(body.server)
        await kobo.Client(server, body.token.strip()).assets()
    except kobo.KoboError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    org = await session.get_one(Organization, org_id)
    org.kobo_server, org.kobo_token = server, body.token.strip()
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="organization.kobo_connected",
        entity_type="organization",
        entity_id=org_id,
        data={"server": server},
    )
    await session.commit()
    return KoboSettingsOut(server=server, token_set=True)


@router.delete("/kobo", status_code=status.HTTP_204_NO_CONTENT)
async def delete_kobo(org_id: UUID, admin: OrgAdmin, session: SessionDep) -> None:
    org = await session.get_one(Organization, org_id)
    org.kobo_server, org.kobo_token = "", ""
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="organization.kobo_disconnected",
        entity_type="organization",
        entity_id=org_id,
        data={},
    )
    await session.commit()


# --- Logo -------------------------------------------------------------------------------------


@router.get("/logo")
async def get_logo(org_id: UUID, _: AnyMember, session: SessionDep) -> Response:
    logo = await session.scalar(
        select(Organization.logo).where(Organization.id == org_id).options(undefer("*"))
    )
    if logo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pas de logo")
    return Response(
        logo, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"}
    )


@router.put("/logo", status_code=status.HTTP_204_NO_CONTENT)
async def upload_logo(org_id: UUID, file: UploadFile, admin: OrgAdmin, session: SessionDep) -> None:
    image = invoicing.process_logo(await file.read(invoicing.LOGO_MAX_BYTES + 1))
    org = await session.get_one(Organization, org_id)
    org.logo = image
    org.logo_updated_at = datetime.now(UTC)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="organization.logo_updated",
        entity_type="organization",
        entity_id=org_id,
        data={"bytes": len(image)},
    )
    await session.commit()


@router.delete("/logo", status_code=status.HTTP_204_NO_CONTENT)
async def delete_logo(org_id: UUID, admin: OrgAdmin, session: SessionDep) -> None:
    org = await session.get_one(Organization, org_id)
    org.logo = None
    org.logo_updated_at = None
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="organization.logo_removed",
        entity_type="organization",
        entity_id=org_id,
        data={},
    )
    await session.commit()


# --- Ajout en lot -----------------------------------------------------------------------------


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFD", str(text or "")).encode("ascii", "ignore").decode()
    return " ".join(text.lower().split())


def _table(data: bytes, filename: str) -> list[list[str]]:
    """Lignes du fichier (CSV avec ; ou , ou tabulation, ou première feuille Excel)."""
    if filename.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook

        try:
            sheet = load_workbook(io.BytesIO(data), read_only=True, data_only=True).worksheets[0]
        except Exception as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Fichier Excel illisible"
            ) from exc
        return [
            ["" if cell is None else str(cell).strip() for cell in row]
            for row in sheet.iter_rows(values_only=True)
        ]
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    try:
        dialect: Any = csv.Sniffer().sniff(text[:4096], delimiters=";,\t")
    except csv.Error:
        dialect = csv.excel
    return [[cell.strip() for cell in row] for row in csv.reader(io.StringIO(text), dialect)]


def _columns(header: list[str]) -> dict[str, int]:
    found: dict[str, int] = {}
    for index, cell in enumerate(header):
        name = _norm(cell)
        for field, names in HEADERS.items():
            if name in names and field not in found:
                found[field] = index
    if "email" not in found:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Colonne « E-mail » introuvable : la première ligne doit nommer les colonnes "
            "(E-mail, Nom, Rôle, Fonction)",
        )
    return found


@router.post("/members/import", response_model=ImportOut)
async def import_members(
    org_id: UUID,
    file: UploadFile,
    admin: OrgAdmin,
    session: SessionDep,
    dry_run: bool = Query(default=True),
) -> ImportOut:
    data = await file.read(IMPORT_MAX_BYTES + 1)
    if len(data) > IMPORT_MAX_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Fichier trop lourd (1 Mo au plus)")
    table = [row for row in _table(data, file.filename or "") if any(row)]
    if not table:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Le fichier est vide")
    columns = _columns(table[0])
    if len(table) - 1 > IMPORT_MAX_ROWS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "200 personnes au plus par fichier",
        )

    def cell(row: list[str], field: str) -> str:
        index = columns.get(field)
        return row[index].strip() if index is not None and index < len(row) else ""

    out = ImportOut(dry_run=dry_run, rows=[])
    seen: set[str] = set()
    for line, row in enumerate(table[1:], start=2):
        email, name = cell(row, "email").lower(), cell(row, "full_name")
        role_text, job = cell(row, "role"), cell(row, "job_title")
        item = ImportRow(
            line=line, email=email, full_name=name, role=role_text, job_title=job, status="ok"
        )
        out.rows.append(item)
        role = ROLE_WORDS.get(_norm(role_text)) if role_text else Role.FIELD_AGENT
        try:
            _EMAIL.validate_python(email)
        except ValidationError:
            item.status, item.detail = "error", tr("Adresse e-mail invalide")
            continue
        if role is None:
            item.status, item.detail = "error", tr("Rôle inconnu")
            continue
        item.role = role.value
        if email in seen:
            item.status, item.detail = "error", tr("Adresse en double dans le fichier")
            continue
        seen.add(email)
        nested = await session.begin_nested()
        try:
            membership, invite = await invite_member(
                session,
                org_id,
                admin.user_id,
                email=email,
                role=role,
                full_name=name or None,
                job_title=job,
                source="import",
            )
        except HTTPException as exc:
            await nested.rollback()
            item.status, item.detail = "error", translate_message(str(exc.detail))
            continue
        if dry_run:
            await nested.rollback()
            continue
        await nested.commit()
        await session.commit()
        added = await added_out(session, org_id, admin.user_id, membership, invite)
        item.status, item.invite_emailed = "added", added.invite_emailed
    out.added = sum(row.status == "added" for row in out.rows)
    out.errors = sum(row.status == "error" for row in out.rows)
    if dry_run:
        await session.rollback()
    return out

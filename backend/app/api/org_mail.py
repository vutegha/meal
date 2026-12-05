"""Messagerie d'une organisation : nom d'expéditeur, adresse de réponse et serveur SMTP propre.

Le serveur propre (formule Institution) fait partir les e-mails de l'espace (invitations,
alertes, résumés) depuis l'adresse de l'organisation. Son mot de passe est chiffré en base et
n'est jamais renvoyé ; seules des adresses publiques et les ports SMTP usuels sont acceptés.
"""

import asyncio
import smtplib
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from app import i18n
from app.api.deps import OrgAdmin, SessionDep
from app.core.config import get_settings
from app.core.db import bind_org
from app.i18n import tr
from app.models import Membership, Organization, OrgMailSettings, Role, User
from app.schemas.profile import MailSettingsOut, MailSettingsUpdate, MailTestOut, OAuthStartOut
from app.services import audit, billing, mail_oauth, mailer, oauth

router = APIRouter(prefix="/orgs/{org_id}/mail-settings", tags=["organizations"])

# Champs qui désignent le serveur : les changer revérifie la formule et l'adresse visée.
SERVER_FIELDS = {"smtp_host", "smtp_port", "smtp_security", "smtp_user", "smtp_from"}


async def _row(session: SessionDep, org_id: UUID) -> OrgMailSettings | None:
    return await session.scalar(
        select(OrgMailSettings).where(OrgMailSettings.organization_id == org_id)
    )


async def _out(session: SessionDep, org_id: UUID, row: OrgMailSettings | None) -> MailSettingsOut:
    org = await session.get_one(Organization, org_id)
    available = "own_smtp" in billing.features_of(org.subscription)
    out = MailSettingsOut(
        own_smtp_available=available,
        platform_smtp=mailer.enabled(),
        oauth_providers=mail_oauth.available(),
    )
    if row is not None:
        out = out.model_copy(
            update={
                "sender_name": row.sender_name,
                "reply_to": row.reply_to,
                "smtp_enabled": row.smtp_enabled,
                "smtp_host": row.smtp_host,
                "smtp_port": row.smtp_port,
                "smtp_security": row.smtp_security,
                "smtp_user": row.smtp_user,
                "smtp_from": row.smtp_from,
                "smtp_password_set": bool(row.smtp_password),
                "smtp_auth": row.smtp_auth,
                "oauth_provider": row.oauth_provider,
                "oauth_email": row.oauth_email,
                "oauth_connected_at": row.oauth_connected_at,
                "updated_at": row.updated_at,
            }
        )
    ready = bool(row and (row.oauth_refresh_token if row.smtp_auth == "oauth" else row.smtp_host))
    own = bool(available and row and row.smtp_enabled and ready)
    out.route = "organization" if own else ("platform" if out.platform_smtp else "none")
    return out


@router.get("", response_model=MailSettingsOut)
async def get_mail_settings(org_id: UUID, _: OrgAdmin, session: SessionDep) -> MailSettingsOut:
    return await _out(session, org_id, await _row(session, org_id))


@router.patch("", response_model=MailSettingsOut)
async def update_mail_settings(
    org_id: UUID, body: MailSettingsUpdate, admin: OrgAdmin, session: SessionDep
) -> MailSettingsOut:
    row = await _row(session, org_id)
    if row is None:
        row = OrgMailSettings(organization_id=org_id)
        session.add(row)
    changes: dict[str, Any] = body.model_dump(exclude_unset=True, exclude_none=True)
    for key, value in changes.items():
        setattr(
            row, key, value.strip() if isinstance(value, str) and key != "smtp_password" else value
        )
    if (
        row.smtp_enabled
        and row.smtp_auth == "oauth"
        and (changes.get("smtp_enabled") or "smtp_auth" in changes)
    ):
        await billing.require_feature(session, org_id, "own_smtp")
        if not row.oauth_refresh_token:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Connectez d'abord le compte d'envoi"
            )
    elif changes.get("smtp_enabled") or (row.smtp_enabled and changes.keys() & SERVER_FIELDS):
        await billing.require_feature(session, org_id, "own_smtp")
        if not row.smtp_host:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Indiquez le serveur SMTP")
        if not (row.smtp_from or row.smtp_user):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Indiquez l'adresse d'expédition"
            )
        reason = await asyncio.to_thread(mailer.check_host, row.smtp_host, row.smtp_port)
        if reason:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, reason)
    row.updated_at = datetime.now(UTC)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="organization.mail_updated",
        entity_type="organization",
        entity_id=org_id,
        # Jamais le mot de passe : seulement les champs touchés.
        data={"fields": sorted(changes), "smtp_enabled": row.smtp_enabled},
    )
    await session.commit()
    return await _out(session, org_id, row)


@router.post("/test", response_model=MailTestOut)
async def test_mail(org_id: UUID, admin: OrgAdmin, session: SessionDep) -> MailTestOut:
    """Envoie un e-mail d'essai à l'administrateur, par le chemin qu'emprunteront les e-mails de
    l'espace ; l'erreur du serveur est rendue telle quelle pour l'aider à corriger."""
    user = await session.get_one(User, admin.user_id)
    org = await session.get_one(Organization, org_id)
    profile = await mailer.org_profile(session, org_id)
    server = (profile.server if profile else None) or mailer.platform_server()
    route = "organization" if profile and profile.server else ("platform" if server else "none")
    result = MailTestOut(ok=False, to=user.email, route=route)
    if server is None:
        result.detail = tr("Aucun serveur d'envoi n'est configuré", i18n.resolve(user.language))
    else:
        language = i18n.resolve(user.language)
        app = get_settings().app_name
        message = mailer.build(
            user.email,
            tr("{app} : essai d'envoi ({org})", language, app=app, org=org.name),
            tr(
                "Bonjour {name},\n\nCet e-mail d'essai confirme que l'espace {org} peut envoyer "
                "ses invitations et ses alertes.",
                language,
                name=user.full_name,
                org=org.name,
            ),
            profile,
            server,
        )
        try:
            await asyncio.to_thread(mailer.send_now, message, server)
            result.ok = True
        except (OSError, smtplib.SMTPException, ValueError) as exc:
            result.detail = f"{type(exc).__name__} : {exc}"
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="organization.mail_tested",
        entity_type="organization",
        entity_id=org_id,
        data={"route": route, "ok": result.ok},
    )
    await session.commit()
    return result


# --- Compte Microsoft 365 ou Google Workspace (OAuth) -----------------------------------------


@router.post("/oauth/{name}/start", response_model=OAuthStartOut)
async def oauth_start(
    org_id: UUID, name: str, admin: OrgAdmin, session: SessionDep, login_hint: str = ""
) -> OAuthStartOut:
    """Adresse de la page du fournisseur où l'administrateur connecte le compte d'envoi."""
    await billing.require_feature(session, org_id, "own_smtp")
    p = mail_oauth.provider(name) if name in mail_oauth.available() else None
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fournisseur non configuré")
    return OAuthStartOut(url=mail_oauth.start(p, org_id, admin.user_id, login_hint[:320]))


@router.delete("/oauth", response_model=MailSettingsOut)
async def oauth_disconnect(org_id: UUID, admin: OrgAdmin, session: SessionDep) -> MailSettingsOut:
    row = await _row(session, org_id)
    if row is not None:
        previous = row.oauth_provider
        row.oauth_refresh_token = ""
        row.oauth_email = ""
        row.oauth_provider = ""
        row.oauth_connected_at = None
        if row.smtp_auth == "oauth":
            row.smtp_enabled = False
        row.updated_at = datetime.now(UTC)
        audit.record(
            session,
            organization_id=org_id,
            actor_id=admin.user_id,
            action="organization.mail_oauth_disconnected",
            entity_type="organization",
            entity_id=org_id,
            data={"provider": previous},
        )
        await session.commit()
    return await _out(session, org_id, row)


callback_router = APIRouter(prefix="/mail-oauth", tags=["organizations"])


def _back(org_id: str | None, result: str) -> RedirectResponse:
    base = get_settings().public_url.rstrip("/")
    target = f"/orgs/{org_id}/messagerie" if org_id else "/"
    return RedirectResponse(f"{base}{target}?oauth={result}", status_code=302)


@callback_router.get("/{name}/callback", include_in_schema=False)
async def oauth_callback(
    name: str, session: SessionDep, code: str = "", state: str = "", error: str = ""
) -> RedirectResponse:
    """Retour du fournisseur : le compte d'envoi est enregistré pour l'organisation de la
    demande, si celle qui l'a faite en est toujours administratrice."""
    try:
        data = mail_oauth.read_state(state, name)
    except oauth.OAuthError:
        return _back(None, "failed")
    org_id, user_id = UUID(data["org"]), UUID(data["uid"])
    p = mail_oauth.provider(name) if name in mail_oauth.available() else None
    if p is None:
        return _back(str(org_id), "disabled")
    if error or not code:
        return _back(str(org_id), "cancelled")
    await bind_org(session, org_id)
    admin = await session.scalar(
        select(Membership).where(
            Membership.organization_id == org_id,
            Membership.user_id == user_id,
            Membership.role == Role.ADMIN,
            Membership.suspended_at.is_(None),
        )
    )
    if admin is None:
        return _back(str(org_id), "failed")
    try:
        email, refresh = await mail_oauth.connect(p, code, data)
    except oauth.OAuthError as exc:
        return _back(str(org_id), str(exc))
    except (httpx.HTTPError, ValueError):
        return _back(str(org_id), "failed")
    row = await _row(session, org_id)
    if row is None:
        row = OrgMailSettings(organization_id=org_id)
        session.add(row)
    row.smtp_auth = "oauth"
    row.oauth_provider = name
    row.oauth_email = email
    row.oauth_refresh_token = refresh
    row.oauth_connected_at = datetime.now(UTC)
    row.smtp_enabled = True
    if not row.smtp_from:
        row.smtp_from = email
    row.updated_at = datetime.now(UTC)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=user_id,
        action="organization.mail_oauth_connected",
        entity_type="organization",
        entity_id=org_id,
        data={"provider": name, "email": email},
    )
    await session.commit()
    return _back(str(org_id), "ok")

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

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app import i18n
from app.api.deps import OrgAdmin, SessionDep
from app.core.config import get_settings
from app.i18n import tr
from app.models import Organization, OrgMailSettings, User
from app.schemas.profile import MailSettingsOut, MailSettingsUpdate, MailTestOut
from app.services import audit, billing, mailer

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
    out = MailSettingsOut(own_smtp_available=available, platform_smtp=mailer.enabled())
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
                "updated_at": row.updated_at,
            }
        )
    own = bool(available and row and row.smtp_enabled and row.smtp_host)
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
    if changes.get("smtp_enabled") or (row.smtp_enabled and changes.keys() & SERVER_FIELDS):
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

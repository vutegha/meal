"""Réglage de la connexion unique par l'annuaire de l'organisation (C12, formule Institution).

L'administrateur déclare l'émetteur OpenID Connect, l'identifiant et le secret de l'application
enregistrée chez son fournisseur, et les domaines de messagerie couverts. Chaque domaine doit
être prouvé par un enregistrement DNS TXT avant de servir à la connexion.
"""

import secrets
from typing import Any
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import OrgAdmin, SessionDep, plan_feature
from app.core.db import system_session
from app.models import OrgSso
from app.schemas.org_sso import OrgSsoIn, OrgSsoOut, SsoDomainOut, SsoTestOut
from app.services import audit, org_sso

router = APIRouter(
    prefix="/orgs/{org_id}/sso",
    tags=["connexion unique"],
    dependencies=[plan_feature("sso")],
)

BAD_DOMAIN = (
    "Domaine invalide ou messagerie publique (gmail.com, outlook.com…) : indiquez le domaine "
    "de votre organisation"
)
TAKEN = "Ce domaine est déjà relié à l'annuaire d'une autre organisation"
INCOMPLETE = (
    "Pour activer la connexion unique : émetteur, identifiant, secret et au moins un domaine "
    "vérifié"
)


async def _config(session: AsyncSession, org_id: UUID) -> OrgSso | None:
    found: OrgSso | None = await session.scalar(
        select(OrgSso).where(OrgSso.organization_id == org_id)
    )
    return found


def _out(config: OrgSso | None) -> OrgSsoOut:
    token = config.verification_token if config else ""
    verified = set(config.verified_domains or []) if config else set()
    return OrgSsoOut(
        issuer=config.issuer if config else "",
        client_id=config.client_id if config else "",
        has_secret=bool(config and config.client_secret),
        domains=[
            SsoDomainOut(domain=d, verified=d in verified)
            for d in (config.domains if config else [])
        ],
        enabled=bool(config and config.enabled),
        active=org_sso.active(config),
        enforced=bool(config and config.enforced),
        auto_provision=bool(config and config.auto_provision),
        default_role=config.default_role if config else "viewer",
        redirect_uri=org_sso.redirect_uri(),
        txt_name=org_sso.TXT_NAME,
        txt_value=org_sso.TXT_PREFIX + token if token else "",
        last_login_at=config.last_login_at if config else None,
    )


@router.get("", response_model=OrgSsoOut)
async def get_sso(org_id: UUID, _: OrgAdmin, session: SessionDep) -> OrgSsoOut:
    return _out(await _config(session, org_id))


@router.put("", response_model=OrgSsoOut)
async def save_sso(
    org_id: UUID, body: OrgSsoIn, member: OrgAdmin, session: SessionDep
) -> OrgSsoOut:
    domains: list[str] = []
    for raw in body.domains:
        domain = org_sso.clean_domain(raw)
        if domain is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, BAD_DOMAIN)
        if domain not in domains:
            domains.append(domain)
    # Un domaine n'appartient qu'à un espace (vérifié hors RLS).
    async with system_session() as system:
        others = await system.scalars(select(OrgSso).where(OrgSso.organization_id != org_id))
        for other in others:
            if set(other.domains or []) & set(domains):
                raise HTTPException(status.HTTP_409_CONFLICT, TAKEN)
    issuer = body.issuer.strip().rstrip("/")
    if issuer and not issuer.startswith("https://"):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "L'émetteur doit commencer par https://"
        )
    config = await _config(session, org_id)
    if config is None:
        config = OrgSso(organization_id=org_id, verification_token=secrets.token_urlsafe(24))
        session.add(config)
    config.issuer = issuer
    config.client_id = body.client_id.strip()
    if body.client_secret:
        config.client_secret = body.client_secret.strip()
    config.domains = domains
    config.verified_domains = [d for d in (config.verified_domains or []) if d in domains]
    config.enforced = body.enforced
    config.auto_provision = body.auto_provision
    config.default_role = body.default_role.value
    config.enabled = body.enabled
    if body.enabled and not org_sso.active(config):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, INCOMPLETE)
    data: dict[str, Any] = {
        "issuer": issuer,
        "domains": domains,
        "enabled": body.enabled,
        "enforced": body.enforced,
        "auto_provision": body.auto_provision,
        "default_role": body.default_role.value,
        "secret_changed": bool(body.client_secret),
    }
    audit.record(
        session,
        organization_id=org_id,
        actor_id=member.user_id,
        action="sso.updated",
        entity_type="organization",
        entity_id=org_id,
        data=data,
    )
    await session.commit()
    return _out(config)


@router.post("/verify", response_model=OrgSsoOut)
async def verify_domains(org_id: UUID, member: OrgAdmin, session: SessionDep) -> OrgSsoOut:
    """Cherche l'enregistrement TXT de chaque domaine pas encore prouvé."""
    config = await _config(session, org_id)
    if config is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Configuration introuvable")
    verified = list(config.verified_domains or [])
    for domain in config.domains or []:
        if domain not in verified and await org_sso.verify_domain(
            domain, config.verification_token
        ):
            verified.append(domain)
    if verified != list(config.verified_domains or []):
        config.verified_domains = verified
        audit.record(
            session,
            organization_id=org_id,
            actor_id=member.user_id,
            action="sso.domain_verified",
            entity_type="organization",
            entity_id=org_id,
            data={"domains": verified},
        )
        await session.commit()
    return _out(config)


@router.post("/test", response_model=SsoTestOut)
async def test_issuer(org_id: UUID, _: OrgAdmin, session: SessionDep) -> SsoTestOut:
    """Lit le document de découverte OpenID de l'émetteur enregistré."""
    config = await _config(session, org_id)
    if config is None or not config.issuer:
        return SsoTestOut(ok=False, message="Enregistrez d'abord l'émetteur")
    try:
        meta = await org_sso.discover(config.issuer)
    except (org_sso.SsoError, httpx.HTTPError, ValueError):
        return SsoTestOut(
            ok=False,
            message="Document de découverte OpenID introuvable ou émetteur différent",
        )
    return SsoTestOut(ok=True, authorization_endpoint=str(meta["authorization_endpoint"]))


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def delete_sso(org_id: UUID, member: OrgAdmin, session: SessionDep) -> None:
    config = await _config(session, org_id)
    if config is not None:
        await session.delete(config)
        audit.record(
            session,
            organization_id=org_id,
            actor_id=member.user_id,
            action="sso.deleted",
            entity_type="organization",
            entity_id=org_id,
        )
        await session.commit()

from collections.abc import Awaitable, Callable
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request, params, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import bind_org, get_session, system_session
from app.core.security import Claims, decode_token
from app.models import Membership, Organization, Project, Role, User, UserSession
from app.services import billing, sessions
from app.services import mfa as mfa_service

SessionDep = Annotated[AsyncSession, Depends(get_session)]

_bearer = HTTPBearer(auto_error=False)

SUSPENDED = "Cet espace est suspendu : contactez l'équipe de Trasséo"
MEMBER_SUSPENDED = "Votre accès à cet espace est suspendu : contactez son administrateur"
MFA_REQUIRED = (
    "Activez la double authentification dans Mon compte pour administrer un espace partagé "
    "avec d'autres membres"
)

MFA_POLICY = (
    "Cet espace demande la double authentification : activez-la dans Mon compte (code par "
    "e-mail, application ou clé d'accès)"
)
# Rôles qui voient des données sensibles (retours sensibles, données personnelles des réponses).
SENSITIVE_ROLES = (Role.ADMIN, Role.PROJECT_MANAGER, Role.MEAL_OFFICER)


def mfa_required_by_policy(policy: str, role: Role) -> bool:
    """La règle de l'espace exige-t-elle la double authentification pour ce rôle ?"""
    if policy == "all":
        return True
    if policy == "sensitive":
        return role in SENSITIVE_ROLES
    return False


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentification requise",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _decode(credentials: HTTPAuthorizationCredentials | None) -> Claims:
    if credentials is None:
        raise _unauthorized()
    claims = decode_token(credentials.credentials, "access")
    if claims is None:
        raise _unauthorized()
    return claims


Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]


async def get_claims(session: SessionDep, credentials: Credentials) -> Claims:
    claims = _decode(credentials)
    # Session révoquée (déconnexion, mot de passe changé) : le jeton d'accès ne vaut plus rien.
    if not await sessions.is_active(session, claims):
        raise _unauthorized()
    return claims


CurrentClaims = Annotated[Claims, Depends(get_claims)]


async def get_current_user(session: SessionDep, credentials: Credentials) -> User:
    """Utilisateur actif d'une session ouverte : une seule requête, à chaque appel de l'API."""
    claims = _decode(credentials)
    user = await session.scalar(
        select(User)
        .join(UserSession, UserSession.user_id == User.id)
        .where(
            User.id == claims.user_id,
            User.is_active.is_(True),
            UserSession.id == claims.session_id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > func.now(),
        )
    )
    if user is None:
        raise _unauthorized()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def require_admin_mfa(session: AsyncSession, user: User, org_id: UUID) -> None:
    """En production, administrer un espace partagé avec d'autres membres demande la double
    authentification (la démonstration, compte partagé, en est dispensée)."""
    settings = get_settings()
    if mfa_service.enabled(user) or not settings.is_production or settings.demo_mode:
        return
    members = await session.scalar(
        select(func.count(Membership.id)).where(Membership.organization_id == org_id)
    )
    if (members or 0) > 1:
        raise HTTPException(status.HTTP_403_FORBIDDEN, MFA_REQUIRED)


def require_membership(
    *roles: Role, mfa: bool = False
) -> Callable[[UUID, CurrentUser, AsyncSession], Awaitable[Membership]]:
    """Vérifie que l'utilisateur est membre de `org_id` (404 sinon) et a l'un des rôles.

    `mfa` : en production, l'administrateur d'un espace qui compte d'autres membres doit avoir
    activé la double authentification (il gère leurs comptes, leurs droits et le journal)."""

    async def dependency(org_id: UUID, user: CurrentUser, session: SessionDep) -> Membership:
        row = (
            await session.execute(
                select(Membership, Organization.suspended_at, Organization.mfa_policy)
                .join(Organization, Organization.id == Membership.organization_id)
                .where(Membership.organization_id == org_id, Membership.user_id == user.id)
            )
        ).first()
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Organisation introuvable")
        membership, suspended_at, policy = row
        if suspended_at is not None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, SUSPENDED)
        if membership.suspended_at is not None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, MEMBER_SUSPENDED)
        if roles and membership.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Droits insuffisants")
        if mfa:
            await require_admin_mfa(session, user, org_id)
        settings = get_settings()
        if (
            mfa_required_by_policy(policy, membership.role)
            and not mfa_service.enabled(user)
            and settings.is_production
            and not settings.demo_mode
        ):
            raise HTTPException(status.HTTP_403_FORBIDDEN, MFA_POLICY)
        await bind_org(session, org_id)
        return membership

    return dependency


AnyMember = Annotated[Membership, Depends(require_membership())]
OrgAdmin = Annotated[Membership, Depends(require_membership(Role.ADMIN, mfa=True))]


def plan_feature(feature: str) -> params.Depends:
    """Réserve une route aux formules qui ouvrent `feature` (402 sinon), après le contrôle
    d'appartenance : un non-membre reçoit toujours 404."""

    async def dependency(org_id: UUID, _: AnyMember, session: SessionDep) -> None:
        await billing.require_feature(session, org_id, feature)

    return params.Depends(dependency)


ARCHIVED = "Ce projet est archivé : désarchivez-le pour le modifier"
_READ_METHODS = {"GET", "HEAD", "OPTIONS"}
# Gestes permis sur un projet archivé : le désarchiver, lui poser une question.
_ARCHIVED_ALLOWED = ("/unarchive", "/archive", "/ask")


async def refuse_archived_writes(request: Request) -> None:
    """Un projet archivé est en lecture seule : toute écriture sous /projects/{project_id}
    reçoit 409, avant même le contrôle de rôle de la route (qui reste seul juge pour tout le
    reste). Les identifiants de projet sont aléatoires : ce 409 n'apprend rien à un tiers."""
    if request.method in _READ_METHODS or request.url.path.endswith(_ARCHIVED_ALLOWED):
        return
    raw = request.path_params.get("project_id")
    if not raw:
        return
    try:
        project_id = UUID(str(raw))
    except ValueError:
        return
    async with system_session() as session:
        archived = await session.scalar(select(Project.archived_at).where(Project.id == project_id))
    if archived is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, ARCHIVED)


async def refuse_outside_team(request: Request) -> None:
    """Accès limité aux projets de l'équipe (app/services/scoping.py) : un projet hors de son
    équipe répond 404 comme un projet qui n'existe pas, et 403 pour une modification par un chef
    de projet qui le voit sans en faire partie. Sans effet tant que l'espace ne l'active pas."""
    raw_project = request.path_params.get("project_id")
    raw_org = request.path_params.get("org_id")
    header = request.headers.get("authorization", "")
    if not raw_project or not raw_org or not header.lower().startswith("bearer "):
        return
    claims = decode_token(header[7:].strip(), "access")
    if claims is None:
        return  # la route répondra 401
    try:
        project_id, org_id = UUID(str(raw_project)), UUID(str(raw_org))
    except ValueError:
        return
    from app.services import scoping

    write = request.method not in _READ_METHODS
    async with system_session() as session:
        if not await scoping.allowed(session, org_id, claims.user_id, project_id, write=False):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Projet introuvable")
        if write and not await scoping.allowed(
            session, org_id, claims.user_id, project_id, write=True
        ):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Ce projet n'est pas dans votre équipe : seuls ses membres le modifient",
            )

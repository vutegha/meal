"""Back-office : fiche d'un client, comptes des utilisateurs et journal de la plateforme.

Réservé à l'équipe de la plateforme (`PlatformAdmin`, 404 pour les autres). Aucune donnée de
projet n'est lue ici : seulement l'espace, ses membres, ses paiements et les gestes de l'équipe.
"""

from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.admin import PlatformAdmin, PlatformOwner, payment_rows, rows_for
from app.api.deps import SessionDep
from app.models import (
    AccountEvent,
    Membership,
    Organization,
    Passkey,
    Payment,
    PlatformAuditLog,
    User,
    UserSession,
)
from app.schemas.admin import (
    AdminAudit,
    AdminAuditEntry,
    AdminMember,
    AdminOrganization,
    AdminSubscriptionRow,
    AdminSuspend,
    AdminUser,
    AdminUserAction,
    AdminUserOrg,
    AdminUsers,
)
from app.schemas.auth import AccountEventOut
from app.services import audit, mfa

router = APIRouter(prefix="/admin", tags=["administration"])


async def _journal(session: AsyncSession, query: Any) -> list[AdminAuditEntry]:
    actor = User.__table__.alias("actor")
    rows = await session.execute(
        query.add_columns(actor.c.email, Organization.name)
        .outerjoin(actor, actor.c.id == PlatformAuditLog.actor_id)
        .outerjoin(Organization, Organization.id == PlatformAuditLog.organization_id)
    )
    return [
        AdminAuditEntry(
            id=entry.id,
            created_at=entry.created_at,
            actor_id=entry.actor_id,
            actor_email=email,
            organization_id=entry.organization_id,
            organization_name=name,
            action=entry.action,
            entity_type=entry.entity_type,
            entity_id=entry.entity_id,
            data=entry.data,
        )
        for entry, email, name in rows.all()
    ]


# --- Fiche d'un client ----------------------------------------------------------------------


async def _organization(session: AsyncSession, org_id: UUID) -> Organization:
    org = await session.get(Organization, org_id, with_for_update=True)
    if org is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Espace introuvable")
    return org


@router.get("/organizations/{org_id}", response_model=AdminOrganization)
async def organization_detail(
    org_id: UUID, admin: PlatformAdmin, session: SessionDep
) -> AdminOrganization:
    """L'espace, ses membres, ses paiements et les gestes de l'équipe qui le concernent."""
    if await session.get(Organization, org_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Espace introuvable")
    await audit.platform_view(
        session,
        actor_id=admin.id,
        action="view.organization",
        entity_type="organization",
        entity_id=org_id,
        organization_id=org_id,
    )
    [row] = await rows_for(session, [org_id])
    memberships = await session.scalars(
        select(Membership)
        .where(Membership.organization_id == org_id)
        .options(selectinload(Membership.user))
        .order_by(Membership.created_at)
    )
    members = [
        AdminMember(
            user_id=m.user_id,
            full_name=m.user.full_name,
            email=m.user.email,
            role=m.role,
            joined_at=m.created_at,
            last_login_at=m.user.last_login_at,
            totp_enabled=mfa.enabled(m.user),
            is_active=m.user.is_active,
        )
        for m in memberships
    ]
    payments = await payment_rows(
        session,
        select(Payment)
        .where(Payment.organization_id == org_id)
        .order_by(Payment.created_at.desc(), Payment.id)
        .limit(100),
    )
    journal = await _journal(
        session,
        select(PlatformAuditLog)
        .where(PlatformAuditLog.organization_id == org_id)
        .order_by(PlatformAuditLog.created_at.desc(), PlatformAuditLog.id)
        .limit(50),
    )
    await session.commit()
    return AdminOrganization(subscription=row, members=members, payments=payments, journal=journal)


@router.post("/organizations/{org_id}/suspend", response_model=AdminSubscriptionRow)
async def suspend_organization(
    org_id: UUID, body: AdminSuspend, admin: PlatformOwner, session: SessionDep
) -> AdminSubscriptionRow:
    """Ferme l'espace à ses membres (impayé, abus) sans rien effacer."""
    org = await _organization(session, org_id)
    if org.suspended_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cet espace est déjà suspendu")
    org.suspended_at = datetime.now(UTC)
    # Le client voit la suspension dans son journal ; le motif reste à la plateforme.
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.id,
        action="organization.suspended",
        entity_type="organization",
        entity_id=org_id,
    )
    audit.platform(
        session,
        actor_id=admin.id,
        organization_id=org_id,
        action="organization.suspended",
        entity_type="organization",
        entity_id=org_id,
        data={"reason": body.reason.strip()},
    )
    await session.flush()
    [row] = await rows_for(session, [org_id])
    await session.commit()
    return row


@router.post("/organizations/{org_id}/reactivate", response_model=AdminSubscriptionRow)
async def reactivate_organization(
    org_id: UUID, body: AdminUserAction, admin: PlatformOwner, session: SessionDep
) -> AdminSubscriptionRow:
    org = await _organization(session, org_id)
    if org.suspended_at is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cet espace n'est pas suspendu")
    org.suspended_at = None
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.id,
        action="organization.reactivated",
        entity_type="organization",
        entity_id=org_id,
    )
    audit.platform(
        session,
        actor_id=admin.id,
        organization_id=org_id,
        action="organization.reactivated",
        entity_type="organization",
        entity_id=org_id,
        data={"reason": body.reason.strip()} if body.reason.strip() else {},
    )
    await session.flush()
    [row] = await rows_for(session, [org_id])
    await session.commit()
    return row


# --- Comptes ------------------------------------------------------------------------------


async def _users(session: AsyncSession, users: list[User]) -> list[AdminUser]:
    ids = [u.id for u in users]
    sessions_open = {
        user_id: count
        for user_id, count in (
            await session.execute(
                select(UserSession.user_id, func.count())
                .where(
                    UserSession.user_id.in_(ids),
                    UserSession.revoked_at.is_(None),
                    UserSession.expires_at > func.now(),
                )
                .group_by(UserSession.user_id)
            )
        ).all()
    }
    orgs: dict[UUID, list[AdminUserOrg]] = {}
    for user_id, org_id, name, role in (
        await session.execute(
            select(Membership.user_id, Organization.id, Organization.name, Membership.role)
            .join(Organization, Organization.id == Membership.organization_id)
            .where(Membership.user_id.in_(ids))
            .order_by(Organization.name)
        )
    ).all():
        orgs.setdefault(user_id, []).append(AdminUserOrg(id=org_id, name=name, role=role))
    return [
        AdminUser(
            id=u.id,
            email=u.email,
            full_name=u.full_name,
            is_active=u.is_active,
            is_platform_admin=u.is_platform_admin,
            totp_enabled=mfa.enabled(u),
            recovery_codes_left=len(u.totp_recovery_codes or []),
            created_at=u.created_at,
            last_login_at=u.last_login_at,
            open_sessions=sessions_open.get(u.id, 0),
            organizations=orgs.get(u.id, []),
        )
        for u in users
    ]


@router.get("/users", response_model=AdminUsers)
async def list_users(
    admin: PlatformAdmin,
    session: SessionDep,
    q: Annotated[str | None, Query(max_length=200)] = None,
    kind: Annotated[str | None, Query(pattern="^(platform|inactive|no_mfa)$")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AdminUsers:
    """Comptes de toute la plateforme ; les comptes effacés (anonymisés) n'apparaissent pas."""
    query = select(User).where(~User.email.like("supprime-%@invalid"))
    if q:
        needle = f"%{q.strip()}%"
        query = query.where(or_(User.email.ilike(needle), User.full_name.ilike(needle)))
    if kind == "platform":
        query = query.where(User.is_platform_admin.is_(True))
    elif kind == "inactive":
        query = query.where(User.is_active.is_(False))
    elif kind == "no_mfa":
        query = query.where(
            User.totp_enabled_at.is_(None),
            User.email_otp_enabled_at.is_(None),
            User.has_passkeys.is_(False),
        )
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    users = list(
        await session.scalars(
            query.order_by(User.created_at.desc(), User.id).limit(limit).offset(offset)
        )
    )
    items = await _users(session, users)
    await audit.platform_view(
        session,
        actor_id=admin.id,
        action="view.users",
        entity_type="user",
        data={"q": q.strip()} if q else None,
    )
    await session.commit()
    return AdminUsers(total=total or 0, items=items)


@router.get("/users/{user_id}/security-events", response_model=list[AccountEventOut])
async def user_security_events(
    user_id: UUID, admin: PlatformAdmin, session: SessionDep
) -> list[AccountEvent]:
    """Journal de sécurité d'un compte (connexions, essais refusés, mot de passe, 2FA), pour
    traiter un compte compromis ou une demande d'aide. La consultation est journalisée."""
    if await session.get(User, user_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Compte introuvable")
    rows = list(
        await session.scalars(
            select(AccountEvent)
            .where(AccountEvent.user_id == user_id)
            .order_by(AccountEvent.created_at.desc())
            .limit(100)
        )
    )
    await audit.platform_view(
        session,
        actor_id=admin.id,
        action="view.user_security",
        entity_type="user",
        entity_id=user_id,
    )
    await session.commit()
    return rows


async def _user(session: AsyncSession, user_id: UUID) -> User:
    user = await session.get(User, user_id, with_for_update=True)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Compte introuvable")
    return user


async def _answer(session: AsyncSession, user: User) -> AdminUser:
    await session.flush()
    [row] = await _users(session, [user])
    await session.commit()
    return row


def _require_code(admin: User, code: str | None) -> None:
    """Geste sensible sur le compte d'autrui : le code de double authentification est redemandé."""
    if mfa.asks_code(admin) and not mfa.verify(admin, code):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Code de vérification incorrect")


async def _close_sessions(session: AsyncSession, user_id: UUID) -> None:
    await session.execute(delete(UserSession).where(UserSession.user_id == user_id))


def _log(session: AsyncSession, admin: User, user: User, action: str, reason: str) -> None:
    audit.platform(
        session,
        actor_id=admin.id,
        action=action,
        entity_type="user",
        entity_id=user.id,
        data={"email": user.email, **({"reason": reason.strip()} if reason.strip() else {})},
    )


@router.post("/users/{user_id}/deactivate", response_model=AdminUser)
async def deactivate_user(
    user_id: UUID, body: AdminUserAction, admin: PlatformOwner, session: SessionDep
) -> AdminUser:
    """Bloque la connexion (compte compromis, départ) ; rien n'est effacé."""
    if user_id == admin.id:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Vous ne pouvez pas désactiver votre propre compte"
        )
    _require_code(admin, body.code)
    user = await _user(session, user_id)
    user.is_active = False
    await _close_sessions(session, user.id)
    _log(session, admin, user, "user.deactivated", body.reason)
    return await _answer(session, user)


@router.post("/users/{user_id}/reactivate", response_model=AdminUser)
async def reactivate_user(
    user_id: UUID, body: AdminUserAction, admin: PlatformOwner, session: SessionDep
) -> AdminUser:
    user = await _user(session, user_id)
    user.is_active = True
    _log(session, admin, user, "user.reactivated", body.reason)
    return await _answer(session, user)


@router.post("/users/{user_id}/sessions/revoke", response_model=AdminUser)
async def revoke_user_sessions(
    user_id: UUID, body: AdminUserAction, admin: PlatformAdmin, session: SessionDep
) -> AdminUser:
    """Déconnecte la personne de tous ses appareils."""
    user = await _user(session, user_id)
    await _close_sessions(session, user.id)
    _log(session, admin, user, "user.sessions_revoked", body.reason)
    return await _answer(session, user)


@router.post("/users/{user_id}/mfa/reset", response_model=AdminUser)
async def reset_user_mfa(
    user_id: UUID, body: AdminUserAction, admin: PlatformOwner, session: SessionDep
) -> AdminUser:
    """Téléphone perdu, plus de code de secours : la double authentification est retirée et la
    personne la réactive à la connexion. À faire seulement après avoir vérifié son identité."""
    if user_id == admin.id:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Vous ne pouvez pas désactiver votre propre compte"
        )
    _require_code(admin, body.code)
    user = await _user(session, user_id)
    mfa.reset_all(user)
    await session.execute(delete(Passkey).where(Passkey.user_id == user.id))
    await _close_sessions(session, user.id)
    _log(session, admin, user, "user.mfa_reset", body.reason)
    return await _answer(session, user)


# --- Journal de la plateforme --------------------------------------------------------------


@router.get("/audit", response_model=AdminAudit)
async def platform_audit(
    _: PlatformAdmin,
    session: SessionDep,
    action: Annotated[str | None, Query(max_length=80)] = None,
    organization_id: UUID | None = None,
    actor_id: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AdminAudit:
    """Gestes de l'équipe de la plateforme, les plus récents d'abord. `action` filtre par
    préfixe (ex. « payment. »)."""
    where = []
    if action:
        where.append(PlatformAuditLog.action.startswith(action.strip()))
    if organization_id:
        where.append(PlatformAuditLog.organization_id == organization_id)
    if actor_id:
        where.append(PlatformAuditLog.actor_id == actor_id)
    total = await session.scalar(select(func.count(PlatformAuditLog.id)).where(*where))
    items = await _journal(
        session,
        select(PlatformAuditLog)
        .where(*where)
        .order_by(PlatformAuditLog.created_at.desc(), PlatformAuditLog.id)
        .limit(limit)
        .offset(offset),
    )
    await session.commit()
    return AdminAudit(total=total or 0, items=items)

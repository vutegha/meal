import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import Select, func, select
from sqlalchemy.orm import selectinload

from app import i18n
from app.api import demo
from app.api.deps import AnyMember, CurrentUser, OrgAdmin, SessionDep
from app.core.config import get_settings
from app.core.security import hash_password
from app.i18n import tr
from app.models import AuditLog, Membership, Organization, Role, User, UserSession
from app.schemas.auth import ResetLinkOut
from app.schemas.organization import (
    AppSessionsOut,
    AuditLogOut,
    MemberAddedOut,
    MemberIn,
    MemberOut,
    MemberUpdate,
    MyOrganizationOut,
    OrganizationCloseIn,
    OrganizationIn,
    OrganizationOut,
    OrganizationUpdate,
    PrivacySettings,
    PrivacyUpdate,
    my_organization,
)
from app.services import accounts, audit, billing, mailer, passwords, sessions
from app.services.csv_export import csv_response
from app.services.organizations import PLATFORM_ADMIN_NOT_MEMBER, create_organization

ORG_CREATION_REFUSED = (
    "Vous êtes déjà membre d'une organisation : une nouvelle organisation se crée par "
    "l'inscription, avec un autre compte"
)

router = APIRouter(prefix="/orgs", tags=["organisations"])


@router.get("", response_model=list[MyOrganizationOut])
async def list_my_organizations(user: CurrentUser, session: SessionDep) -> list[MyOrganizationOut]:
    memberships = await session.scalars(
        select(Membership)
        .where(Membership.user_id == user.id)
        .options(selectinload(Membership.organization))
    )
    return sorted((my_organization(m) for m in memberships), key=lambda o: o.name.lower())


@router.post("", response_model=MyOrganizationOut, status_code=status.HTTP_201_CREATED)
async def create(body: OrganizationIn, user: CurrentUser, session: SessionDep) -> MyOrganizationOut:
    """Crée un espace pour une personne qui n'en a aucun (son espace a été fermé, par exemple).
    Depuis l'espace d'une organisation, on ne crée pas une autre organisation : un nouvel espace
    s'ouvre par l'inscription, avec son propre compte administrateur."""
    if await session.scalar(select(Membership.id).where(Membership.user_id == user.id).limit(1)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, ORG_CREATION_REFUSED)
    org = await create_organization(
        session, name=body.name, owner=user, default_language=body.default_language
    )
    await session.commit()
    membership = await session.scalar(
        select(Membership)
        .where(Membership.organization_id == org.id, Membership.user_id == user.id)
        .options(selectinload(Membership.organization))
        .execution_options(populate_existing=True)
    )
    assert membership is not None
    return my_organization(membership)


@router.get("/{org_id}", response_model=MyOrganizationOut)
async def get(membership: AnyMember, session: SessionDep) -> MyOrganizationOut:
    await session.refresh(membership, ["organization"])
    return my_organization(membership)


@router.patch("/{org_id}", response_model=OrganizationOut)
async def update(
    org_id: UUID, body: OrganizationUpdate, admin: OrgAdmin, session: SessionDep
) -> Organization:
    org = await session.get_one(Organization, org_id)
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    for field, value in changes.items():
        setattr(org, field, value)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="organization.updated",
        entity_type="organization",
        entity_id=org_id,
        data=changes,
    )
    await session.commit()
    await session.refresh(org)
    return org


@router.post("/{org_id}/close", status_code=status.HTTP_204_NO_CONTENT)
async def close(
    org_id: UUID, body: OrganizationCloseIn, admin: OrgAdmin, user: CurrentUser, session: SessionDep
) -> None:
    """Ferme l'espace : projets, preuves, retours, réponses, journal et fichiers sont effacés."""
    organization = await session.get_one(Organization, org_id)
    if body.name.strip() != organization.name:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Recopiez exactement le nom de l'espace"
        )
    if error := accounts.confirmation_error(user, body.password, body.code):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, error)
    await accounts.close_organization(session, org_id)
    if body.delete_account and not await accounts.blocking_organizations(session, user):
        await accounts.delete_account(session, user)
        await session.commit()


@router.get("/{org_id}/members", response_model=list[MemberOut])
async def list_members(org_id: UUID, member: AnyMember, session: SessionDep) -> list[MemberOut]:
    members = await session.scalars(
        select(Membership)
        .join(Membership.user)
        .where(Membership.organization_id == org_id)
        .options(selectinload(Membership.user))
        .order_by(User.full_name)
    )
    out = [MemberOut.model_validate(m) for m in members]
    # Minimisation : seuls les administrateurs voient les adresses e-mail des membres.
    if member.role != Role.ADMIN:
        for m in out:
            m.user.email = None
    return out


@router.post(
    "/{org_id}/members", response_model=MemberAddedOut, status_code=status.HTTP_201_CREATED
)
async def add_member(
    org_id: UUID, body: MemberIn, admin: OrgAdmin, session: SessionDep
) -> MemberAddedOut:
    """Ajoute une personne. Sans compte, elle reçoit un lien d'invitation (7 jours) pour choisir
    elle-même son mot de passe : l'administrateur ne le connaît jamais."""
    membership, invite = await invite_member(
        session,
        org_id,
        admin.user_id,
        email=body.email,
        role=body.role,
        full_name=body.full_name,
        initial_password=body.initial_password,
    )
    await session.commit()
    return await added_out(
        session,
        org_id,
        admin.user_id,
        membership,
        invite,
        initial=body.initial_password is not None,
    )


async def invite_member(
    session: SessionDep,
    org_id: UUID,
    actor_id: UUID,
    *,
    email: str,
    role: Role,
    full_name: str | None,
    initial_password: str | None = None,
    job_title: str = "",
    source: str = "form",
) -> tuple[Membership, tuple[str, datetime] | None]:
    """Crée l'adhésion (et le compte s'il n'existe pas), sans valider la transaction."""
    await billing.ensure_can_add_member(session, org_id)
    email = email.lower()
    user = await session.scalar(select(User).where(User.email == email))
    invite: tuple[str, datetime] | None = None
    if user is None:
        if not full_name:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Nom complet requis pour une personne qui n'a pas encore de compte",
            )
        user = User(
            email=email,
            full_name=full_name,
            # Sans mot de passe initial : un secret que personne ne connaît, remplacé par celui
            # que la personne choisit avec le lien d'invitation.
            password_hash=hash_password(initial_password or secrets.token_urlsafe(32)),
            must_change_password=initial_password is not None,
        )
        session.add(user)
        await session.flush()
        if initial_password is None:
            invite = await passwords.create_reset(
                session, user, actor_id, hours=passwords.INVITATION_DAYS * 24
            )
    elif user.is_platform_admin:
        raise HTTPException(status.HTTP_409_CONFLICT, PLATFORM_ADMIN_NOT_MEMBER)
    elif await session.scalar(
        select(Membership.id).where(
            Membership.organization_id == org_id, Membership.user_id == user.id
        )
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette personne est déjà membre")

    membership = Membership(
        organization_id=org_id, user_id=user.id, role=role, job_title=job_title[:120]
    )
    session.add(membership)
    await session.flush()
    data: dict[str, object] = {"email": email, "role": role.value, "invited": invite is not None}
    if source != "form":
        data["source"] = source
    audit.record(
        session,
        organization_id=org_id,
        actor_id=actor_id,
        action="member.added",
        entity_type="membership",
        entity_id=membership.id,
        data=data,
    )
    return membership, invite


async def added_out(
    session: SessionDep,
    org_id: UUID,
    actor_id: UUID,
    membership: Membership,
    invite: tuple[str, datetime] | None,
    *,
    initial: bool = False,
) -> MemberAddedOut:
    """Réponse d'un ajout validé ; prévient la personne par e-mail (invitation ou ajout)."""
    await session.refresh(membership, ["user", "organization"])
    out = MemberAddedOut.model_validate(membership)
    inviter = await session.get(User, actor_id)
    message = MemberMail(
        user=membership.user,
        org=membership.organization,
        role=membership.role,
        inviter=inviter.full_name if inviter else "",
        profile=await mailer.org_profile(session, org_id),
    )
    if invite:
        token, expires = invite
        out.invite_path, out.invite_expires_at = passwords.reset_path(token), expires
        out.invite_emailed = await _send_invitation(message, passwords.reset_path(token))
    else:
        # Compte existant, ou mot de passe initial fixé par l'administrateur (jamais envoyé
        # par e-mail) : la personne est prévenue de son ajout.
        out.invite_emailed = await _send_added(message, initial=initial)
    return out


ROLE_LABELS = {
    Role.ADMIN: "Administrateur",
    Role.PROJECT_MANAGER: "Chef de projet",
    Role.MEAL_OFFICER: "Chargé MEAL",
    Role.FIELD_AGENT: "Agent terrain",
    Role.FINANCE: "Finance",
    Role.VIEWER: "Lecteur",
}


@dataclass(frozen=True)
class MemberMail:
    user: User
    org: Organization
    role: Role
    inviter: str
    profile: mailer.Profile | None

    @property
    def language(self) -> str:
        return i18n.resolve(self.user.language or self.org.default_language)

    def by(self) -> str:
        return tr(" par {inviter}", self.language, inviter=self.inviter) if self.inviter else ""


async def _send_invitation(m: MemberMail, path: str) -> bool:
    settings = get_settings()
    language = m.language
    return await mailer.send(
        m.user.email,
        tr("{app} : invitation à rejoindre {org}", language, app=settings.app_name, org=m.org.name),
        tr(
            "Bonjour {name},\n\nVous êtes invité(e){by} à rejoindre l'espace {org} sur {app}, "
            "avec le rôle « {role} ». {app} sert à suivre les projets de l'équipe : activités "
            "à réaliser, indicateurs, retours des communautés et rapports.\n\nPour activer "
            "votre compte, choisissez votre mot de passe avec ce lien (valable {days} jours, "
            "une seule fois) :\n{link}\n\nVotre identifiant de connexion est cette adresse : "
            "{email}\n\nSi vous ne vous attendiez pas à ce message, ignorez-le.\n\nL'équipe "
            "{app}",
            language,
            name=m.user.full_name,
            by=m.by(),
            org=m.org.name,
            app=settings.app_name,
            role=tr(ROLE_LABELS[m.role], language),
            days=passwords.INVITATION_DAYS,
            link=settings.public_url.rstrip("/") + path,
            email=m.user.email,
        ),
        profile=m.profile,
    )


async def _send_added(m: MemberMail, initial: bool) -> bool:
    settings = get_settings()
    language = m.language
    base = settings.public_url.rstrip("/")
    access = (
        tr(
            "Votre compte vient d'être créé. Connectez-vous avec cette adresse ({email}) et le "
            "mot de passe provisoire que votre administrateur vous a communiqué : il vous sera "
            "demandé d'en choisir un nouveau.",
            language,
            email=m.user.email,
        )
        if initial
        else tr(
            "Connectez-vous avec votre compte habituel ({email}) : le nouvel espace apparaît "
            "dans la liste de vos espaces.",
            language,
            email=m.user.email,
        )
    )
    return await mailer.send(
        m.user.email,
        tr(
            "{app} : vous avez été ajouté(e) à {org}",
            language,
            app=settings.app_name,
            org=m.org.name,
        ),
        tr(
            "Bonjour {name},\n\nVous avez été ajouté(e){by} à l'espace {org} sur {app}, avec "
            "le rôle « {role} ».\n\n{access}\n\n{link}\n\nSi vous pensez qu'il s'agit d'une "
            "erreur, répondez à ce message ou écrivez à l'administrateur de l'espace.\n\n"
            "L'équipe {app}",
            language,
            name=m.user.full_name,
            by=m.by(),
            org=m.org.name,
            app=settings.app_name,
            role=tr(ROLE_LABELS[m.role], language),
            access=access,
            link=f"{base}/login" if initial else f"{base}/orgs/{m.org.id}",
        ),
        profile=m.profile,
    )


async def _get_member(session: SessionDep, org_id: UUID, member_id: UUID) -> Membership:
    membership = await session.scalar(
        select(Membership)
        .where(Membership.id == member_id, Membership.organization_id == org_id)
        .options(selectinload(Membership.user))
    )
    if membership is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Membre introuvable")
    return membership


async def _ensure_other_admin(session: SessionDep, org_id: UUID) -> None:
    admins = await session.scalar(
        select(func.count())
        .select_from(Membership)
        .where(
            Membership.organization_id == org_id,
            Membership.role == Role.ADMIN,
            Membership.suspended_at.is_(None),
        )
    )
    if (admins or 0) <= 1:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "L'organisation doit garder au moins un administrateur"
        )


@router.patch("/{org_id}/members/{member_id}", response_model=MemberOut)
async def update_member(
    org_id: UUID, member_id: UUID, body: MemberUpdate, admin: OrgAdmin, session: SessionDep
) -> Membership:
    membership = await _get_member(session, org_id, member_id)
    demo.protect_demo_account(membership.user.email)
    if membership.role == Role.ADMIN and body.role != Role.ADMIN:
        await _ensure_other_admin(session, org_id)
    previous = membership.role
    membership.role = body.role
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="member.role_changed",
        entity_type="membership",
        entity_id=membership.id,
        data={"email": membership.user.email, "from": previous.value, "to": body.role.value},
    )
    await session.commit()
    return membership


@router.post("/{org_id}/members/{member_id}/suspend", response_model=MemberOut)
async def suspend_member(
    org_id: UUID, member_id: UUID, admin: OrgAdmin, session: SessionDep
) -> Membership:
    """Ferme l'accès d'un membre sans rien effacer : il ne peut plus ouvrir l'espace, ne reçoit
    plus d'alerte et n'est plus proposé comme responsable. Réversible."""
    membership = await _get_member(session, org_id, member_id)
    demo.protect_demo_account(membership.user.email)
    if membership.user_id == admin.user_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Vous ne pouvez pas suspendre votre accès")
    if membership.suspended_at is None:
        if membership.role == Role.ADMIN:
            await _ensure_other_admin(session, org_id)
        membership.suspended_at = datetime.now(UTC)
        audit.record(
            session,
            organization_id=org_id,
            actor_id=admin.user_id,
            action="member.suspended",
            entity_type="membership",
            entity_id=membership.id,
            data={"email": membership.user.email, "role": membership.role.value},
        )
        await session.commit()
    return membership


@router.get("/{org_id}/app-sessions", response_model=list[AppSessionsOut])
async def list_app_sessions(org_id: UUID, _: OrgAdmin, session: SessionDep) -> list[AppSessionsOut]:
    """Membres connectés dans l'application mobile, et leur dernier passage."""
    rows = await session.execute(
        select(
            Membership.id,
            func.count(UserSession.id),
            func.max(func.coalesce(UserSession.rotated_at, UserSession.created_at)),
        )
        .join(UserSession, UserSession.user_id == Membership.user_id)
        .where(
            Membership.organization_id == org_id,
            UserSession.from_app.is_(True),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > datetime.now(UTC),
        )
        .group_by(Membership.id)
    )
    return [
        AppSessionsOut(member_id=mid, sessions=count, last_seen_at=seen)
        for mid, count, seen in rows.all()
    ]


@router.post(
    "/{org_id}/members/{member_id}/app-sessions/revoke", status_code=status.HTTP_204_NO_CONTENT
)
async def revoke_app_sessions(
    org_id: UUID, member_id: UUID, admin: OrgAdmin, session: SessionDep
) -> None:
    """Téléphone perdu ou volé : ferme à distance l'application mobile du membre. Il se reconnecte
    ensuite avec son mot de passe sur un autre téléphone."""
    membership = await _get_member(session, org_id, member_id)
    demo.protect_demo_account(membership.user.email)
    count = await sessions.revoke_app(session, membership.user_id)
    if count:
        audit.record(
            session,
            organization_id=org_id,
            actor_id=admin.user_id,
            action="member.app_sessions_revoked",
            entity_type="membership",
            entity_id=membership.id,
            data={"email": membership.user.email, "sessions": count},
        )
        audit.security(session, membership.user_id, "app_sessions_revoked")
    await session.commit()


@router.post("/{org_id}/members/{member_id}/reactivate", response_model=MemberOut)
async def reactivate_member(
    org_id: UUID, member_id: UUID, admin: OrgAdmin, session: SessionDep
) -> Membership:
    membership = await _get_member(session, org_id, member_id)
    if membership.suspended_at is not None:
        membership.suspended_at = None
        audit.record(
            session,
            organization_id=org_id,
            actor_id=admin.user_id,
            action="member.reactivated",
            entity_type="membership",
            entity_id=membership.id,
            data={"email": membership.user.email, "role": membership.role.value},
        )
        await session.commit()
    return membership


@router.delete("/{org_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    org_id: UUID, member_id: UUID, admin: OrgAdmin, session: SessionDep
) -> None:
    membership = await _get_member(session, org_id, member_id)
    demo.protect_demo_account(membership.user.email)
    if membership.role == Role.ADMIN:
        await _ensure_other_admin(session, org_id)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="member.removed",
        entity_type="membership",
        entity_id=membership.id,
        data={"email": membership.user.email, "role": membership.role.value},
    )
    await session.delete(membership)
    await session.commit()


@router.get("/{org_id}/privacy", response_model=PrivacySettings)
async def get_privacy(org_id: UUID, _: AnyMember, session: SessionDep) -> Organization:
    return await session.get_one(Organization, org_id)


@router.patch("/{org_id}/privacy", response_model=PrivacySettings)
async def update_privacy(
    org_id: UUID, body: PrivacyUpdate, admin: OrgAdmin, session: SessionDep
) -> Organization:
    organization = await session.get_one(Organization, org_id)
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    for field, value in changes.items():
        setattr(organization, field, value)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="organization.privacy_updated",
        entity_type="organization",
        entity_id=org_id,
        data=changes,
    )
    await session.commit()
    await session.refresh(organization)
    return organization


@router.post("/{org_id}/members/{member_id}/reset-link", response_model=ResetLinkOut)
async def member_reset_link(
    org_id: UUID, member_id: UUID, admin: OrgAdmin, session: SessionDep
) -> ResetLinkOut:
    """Lien de réinitialisation à remettre à un membre qui a oublié son mot de passe.

    Seulement pour une personne qui n'appartient qu'à cette organisation : sinon l'administrateur
    pourrait prendre la main sur un compte qui a des droits ailleurs.
    """
    membership = await _get_member(session, org_id, member_id)
    demo.protect_demo_account(membership.user.email)
    others = await session.scalar(
        select(func.count())
        .select_from(Membership)
        .where(Membership.user_id == membership.user_id, Membership.organization_id != org_id)
    )
    if others:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cette personne appartient aussi à un autre espace : elle doit utiliser "
            "« Mot de passe oublié »",
        )
    token, expires = await passwords.create_reset(session, membership.user, admin.user_id)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="member.reset_link_created",
        entity_type="membership",
        entity_id=membership.id,
        data={"email": membership.user.email},
    )
    await session.commit()
    return ResetLinkOut(path=passwords.reset_path(token), expires_at=expires)


def _audit_query(
    org_id: UUID, action: str | None, actor_id: UUID | None
) -> Select[AuditLog, str, str]:
    query = (
        select(AuditLog, User.full_name, User.email)
        .outerjoin(User, User.id == AuditLog.actor_id)
        .where(AuditLog.organization_id == org_id)
    )
    if action:
        query = query.where(AuditLog.action.startswith(action.strip()))
    if actor_id:
        query = query.where(AuditLog.actor_id == actor_id)
    return query.order_by(AuditLog.created_at.desc(), AuditLog.id)


def _audit_out(entry: AuditLog, name: str | None, email: str | None) -> AuditLogOut:
    out = AuditLogOut.model_validate(entry)
    out.actor_name, out.actor_email = name or "", email or ""
    return out


@router.get("/{org_id}/audit", response_model=list[AuditLogOut])
async def list_audit(
    org_id: UUID,
    _: OrgAdmin,
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    action: str | None = Query(default=None, max_length=80),
    actor_id: UUID | None = None,
) -> list[AuditLogOut]:
    """Journal de l'organisation, le plus récent d'abord, avec l'auteur de chaque geste.
    `action` filtre par préfixe (ex. « member. »)."""
    await billing.require_feature(session, org_id, "audit")
    rows = await session.execute(_audit_query(org_id, action, actor_id).limit(limit).offset(offset))
    return [_audit_out(*row) for row in rows]


@router.get("/{org_id}/audit.csv")
async def export_audit(
    org_id: UUID,
    admin: OrgAdmin,
    session: SessionDep,
    action: str | None = Query(default=None, max_length=80),
    actor_id: UUID | None = None,
) -> Response:
    """Tout le journal (filtres compris) en CSV ; l'export est lui-même journalisé."""
    await billing.require_feature(session, org_id, "audit")
    rows = (await session.execute(_audit_query(org_id, action, actor_id).limit(20000))).all()
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="export.audit",
        entity_type="organization",
        entity_id=org_id,
        data={"rows": len(rows)},
    )
    await session.commit()
    return csv_response(
        "journal.csv",
        ["date", "action", "auteur", "e-mail", "objet", "details"],
        [
            [entry.created_at, entry.action, name, email, entry.entity_type, entry.data or ""]
            for entry, name, email in rows
        ],
    )

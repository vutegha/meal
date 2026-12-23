import base64
import io
import re
import secrets
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

import httpx
import segno
from fastapi import APIRouter, Cookie, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app import i18n
from app.api.deps import CurrentClaims, CurrentUser, SessionDep, mfa_required_by_policy
from app.core import crypto
from app.core.config import get_settings
from app.core.db import system_session
from app.core.security import decode_token, hash_password, verify_password
from app.i18n import tr
from app.models import AccountEvent, Membership, OrgSso, Passkey, Role, User, UserSession
from app.schemas.auth import (
    AccountDeleteIn,
    AccountEventOut,
    EmailCodeSent,
    LoginIn,
    MeUpdate,
    OAuthProvidersOut,
    OAuthTicketIn,
    PasskeyCredentialIn,
    PasskeyLoginOptionsIn,
    PasskeyOptionsOut,
    PasskeyOut,
    PasskeyRegisterIn,
    PasswordChangeIn,
    PasswordConfirmIn,
    PasswordForgotIn,
    PasswordResetIn,
    PasswordResetOut,
    RecoveryCodesOut,
    RefreshIn,
    RegisterIn,
    RegisterOut,
    SessionOut,
    SsoLookupOut,
    TokenPair,
    TotpCodeIn,
    TotpSetupOut,
    VerifyEmailIn,
    VerifyEmailResendIn,
)
from app.schemas.organization import MeOut, my_organization
from app.services import (
    accounts,
    audit,
    billing,
    mailer,
    mfa,
    oauth,
    org_sso,
    passkeys,
    passwords,
    ratelimit,
    sessions,
    sms,
    verification,
    welcome,
)
from app.services.organizations import create_organization

router = APIRouter(prefix="/auth", tags=["auth"])

OTP_HEADER = "X-OTP-Required"
# Méthodes actives (email, totp, passkey) et adresse masquée où le code vient de partir.
METHODS_HEADER = "X-MFA-Methods"
EMAIL_HEADER = "X-OTP-Email"
APP_HEADER = "X-Trasseo-App"


# Défi donné par l'application mobile à l'ouverture du navigateur (SHA-256 en base64url) : seul
# le téléphone qui a gardé le secret correspondant peut échanger le ticket du retour.
AppChallenge = Annotated[str, Query(pattern=r"^([A-Za-z0-9_-]{43})?$")]


def _agent(request: Request) -> str:
    return request.headers.get("user-agent", "")


def _from_app(request: Request) -> bool:
    """Connexion depuis l'application mobile des agents : session plus longue."""
    return request.headers.get(APP_HEADER) == "1"


def _ip(request: Request) -> str:
    return request.client.host if request.client else ""


@router.post("/register", response_model=RegisterOut, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterIn, request: Request, session: SessionDep) -> RegisterOut:
    """Crée le compte et son espace. Avec un serveur d'envoi, le compte s'active par le lien
    reçu à l'adresse donnée : pas de session avant."""
    email = body.email.lower()
    plan = body.plan or billing.DEFAULT_PLAN[body.account_type]
    if billing.get_plan(plan).account_type != body.account_type:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Cette formule ne correspond pas au type de compte",
        )
    if await session.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette adresse e-mail est déjà utilisée")
    language = i18n.resolve(body.language)
    user = User(
        email=email,
        full_name=body.full_name,
        password_hash=hash_password(body.password),
        # Langue de l'interface telle que choisie (swahili compris) ; e-mails et espace dans la
        # langue la plus proche que le serveur connaît.
        language=body.language or language,
    )
    must_verify = verification.required()
    session.add(user)
    await session.flush()
    if must_verify:
        # Après l'insertion : la valeur par défaut (compte confirmé) ne doit pas s'appliquer.
        user.email_verified_at = None
    name = body.organization_name or tr("Espace de {name}", language, name=body.full_name)[:200]
    await create_organization(
        session, name=name, owner=user, plan=plan, cycle=body.cycle, default_language=language
    )
    if must_verify:
        await session.commit()
        emailed = await verification.send(user)
        return RegisterOut(verification_required=True, email=user.email, emailed=emailed)
    pair = await sessions.open_session(session, user, _agent(request), _from_app(request))
    await session.commit()
    await welcome.send(session, user)
    return RegisterOut(access_token=pair.access_token, refresh_token=pair.refresh_token)


# Connexion refusée tant que l'adresse n'est pas confirmée : l'interface propose de renvoyer
# le lien.
_DUMMY_HASH = hash_password("compte-inexistant")
UNVERIFIED_HEADER = "X-Email-Unverified"
UNVERIFIED = "Confirmez d'abord votre adresse e-mail : ouvrez le lien reçu à l'inscription"


@router.post("/verify-email", response_model=TokenPair)
async def verify_email(body: VerifyEmailIn, request: Request, session: SessionDep) -> TokenPair:
    """Confirme l'adresse avec le lien reçu et ouvre la session (premier clic seulement)."""
    data = verification.read_token(body.token)
    user = await session.get(User, data[0]) if data else None
    if data is None or user is None or not user.is_active or user.email != data[1]:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Lien invalide ou expiré : demandez-en un nouveau",
        )
    if verification.is_verified(user):
        # Lien déjà utilisé : il n'ouvre pas une seconde session.
        raise HTTPException(status.HTTP_409_CONFLICT, "Adresse déjà confirmée : connectez-vous")
    user.email_verified_at = datetime.now(UTC)
    pair = await sessions.open_session(session, user, _agent(request), _from_app(request))
    await audit.login(session, user.id, _agent(request), "email_link", ip=_ip(request))
    await session.commit()
    # Compte ouvert : la personne reçoit l'e-mail de bienvenue.
    await welcome.send(session, user)
    return pair


@router.post("/verify-email/resend", status_code=status.HTTP_204_NO_CONTENT)
async def resend_verification(
    body: VerifyEmailResendIn, request: Request, session: SessionDep
) -> None:
    """Renvoie le lien de validation ; la réponse ne dit jamais si le compte existe."""
    settings = get_settings()
    key = f"verify:{request.client.host if request.client else 'inconnue'}"
    if await ratelimit.failures(key) >= settings.login_max_failures_per_ip:
        return
    await ratelimit.add_failure(key)
    email_key = f"verify-email:{body.email.lower()}"
    if await ratelimit.failures(email_key) >= 3:
        return
    user = await session.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not user.is_active or verification.is_verified(user):
        return
    await ratelimit.add_failure(email_key)
    await verification.send(user)


@router.post(
    "/login",
    response_model=TokenPair,
    responses={429: {"description": "Trop de tentatives, réessayer plus tard"}},
)
async def login(body: LoginIn, request: Request, session: SessionDep) -> TokenPair:
    settings = get_settings()
    email = body.email.lower()
    keys = {
        f"email:{email}": settings.login_max_failures,
        f"ip:{request.client.host if request.client else 'inconnue'}": (
            settings.login_max_failures_per_ip
        ),
    }
    if settings.demo_mode and email == settings.demo_email.lower():
        # Compte partagé de la démonstration : des essais ratés ne doivent pas le bloquer pour
        # tous les visiteurs ; le plafond par adresse IP reste.
        del keys[f"email:{email}"]
    for key, limit in keys.items():
        if await ratelimit.failures(key) >= limit:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Trop de tentatives de connexion. Réessayez dans "
                f"{settings.login_window_minutes} minutes.",
                headers={"Retry-After": str(settings.login_window_minutes * 60)},
            )
    user = await session.scalar(select(User).where(User.email == email))
    # Le hachage est calculé même sans compte : le temps de réponse ne dit pas si l'adresse
    # existe.
    valid = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not user.is_active or not valid:
        for key in keys:
            await ratelimit.add_failure(key)
        if user is not None:
            # Essai refusé sur un compte existant : la personne le voit dans Mon compte.
            audit.security(
                session,
                user.id,
                "login_failed",
                {"reason": "password" if user.is_active else "inactive"},
                ip=_ip(request),
                user_agent=_agent(request),
            )
            await session.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Identifiants invalides")
    if not verification.is_verified(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, UNVERIFIED, headers={UNVERIFIED_HEADER: "1"})
    if await _sso_enforced(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, SSO_REQUIRED)
    method = "password"
    if mfa.enabled(user):
        method = await _second_factor(body, user, keys, session)
    await ratelimit.reset(f"email:{email}")
    pair = await sessions.open_session(session, user, _agent(request), _from_app(request))
    await audit.login(session, user.id, _agent(request), method, ip=_ip(request))
    await session.commit()
    return pair


def _mask(email: str) -> str:
    """« serge@exemple.org » → « s***@exemple.org » : la personne reconnaît son adresse."""
    local, _, domain = email.partition("@")
    return f"{local[:1]}***@{domain}"


async def _second_factor(
    body: LoginIn, user: User, keys: dict[str, int], session: SessionDep
) -> str:
    """Mot de passe accepté, double authentification active : vérifie le code ou envoie celui
    par e-mail. Renvoie la méthode utilisée (journal)."""
    methods = mfa.methods(user)
    headers = {OTP_HEADER: "1", METHODS_HEADER: ",".join(methods)}
    if not body.otp or body.send_email_code:
        detail = "Code de vérification requis"
        if "email" in methods:
            result = await mfa.send_email_code(user)
            await session.commit()
            if result in (mfa.EmailSend.UNAVAILABLE, mfa.EmailSend.LIMITED):
                headers[EMAIL_HEADER] = result.value
            else:
                headers[EMAIL_HEADER] = _mask(user.email)
        # Mot de passe correct : l'interface demande le code (application, e-mail, secours) ou
        # propose la clé d'accès.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail, headers=headers)
    if user.totp_enabled_at and mfa.accept_totp(user, body.otp):
        return "password+totp"
    if mfa.accept_email_code(user, body.otp):
        return "password+email"
    if mfa.accept_recovery(user, body.otp):
        return "password+recovery"
    # Mot de passe juste, code faux : signe possible d'un mot de passe connu d'un tiers.
    audit.security(session, user.id, "mfa_failed")
    await session.commit()  # essais du code par e-mail
    for key in keys:
        await ratelimit.add_failure(key)
    raise HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Code de vérification incorrect", headers=headers
    )


@router.post("/refresh", response_model=TokenPair)
async def refresh(body: RefreshIn, session: SessionDep) -> TokenPair:
    claims = decode_token(body.refresh_token, "refresh")
    user = await session.get(User, claims.user_id) if claims else None
    pair = (
        await sessions.rotate(session, user, claims) if user and user.is_active and claims else None
    )
    await session.commit()
    if pair is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Jeton de rafraîchissement invalide")
    return pair


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(claims: CurrentClaims, session: SessionDep) -> None:
    """Ferme la session en cours : ses jetons ne sont plus acceptés, même volés."""
    await sessions.revoke(session, claims.session_id)
    await session.commit()


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
async def logout_all(claims: CurrentClaims, session: SessionDep) -> None:
    """Ferme toutes les sessions de la personne, sur tous ses appareils."""
    await sessions.revoke_all(session, claims.user_id)
    await audit.account(session, claims.user_id, "auth.logout_all")
    await session.commit()


@router.get("/sessions", response_model=list[SessionOut])
async def list_sessions(claims: CurrentClaims, session: SessionDep) -> list[SessionOut]:
    rows = await session.scalars(
        select(UserSession)
        .where(
            UserSession.user_id == claims.user_id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > datetime.now(UTC),
        )
        .order_by(UserSession.created_at.desc())
    )
    return [
        SessionOut(
            id=r.id,
            created_at=r.created_at,
            rotated_at=r.rotated_at,
            user_agent=r.user_agent,
            current=r.id == claims.session_id,
        )
        for r in rows
    ]


@router.post("/sessions/{session_id}/revoke", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_session(session_id: UUID, claims: CurrentClaims, session: SessionDep) -> None:
    """Ferme une seule de ses sessions (appareil perdu, ordinateur partagé)."""
    record = await session.get(UserSession, session_id)
    if record is None or record.user_id != claims.user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session introuvable")
    await sessions.revoke(session, session_id)
    await audit.account(
        session, claims.user_id, "auth.session_revoked", {"agent": record.user_agent[:80]}
    )
    await session.commit()


@router.get("/security-events", response_model=list[AccountEventOut])
async def my_security_events(user: CurrentUser, session: SessionDep) -> list[AccountEvent]:
    """Activité de sécurité de son compte (180 derniers jours, 50 plus récentes)."""
    rows = await session.scalars(
        select(AccountEvent)
        .where(AccountEvent.user_id == user.id)
        .order_by(AccountEvent.created_at.desc())
        .limit(50)
    )
    return list(rows)


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    body: PasswordChangeIn, user: CurrentUser, claims: CurrentClaims, session: SessionDep
) -> None:
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Mot de passe actuel incorrect")
    if body.new_password == body.current_password:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Choisissez un mot de passe différent"
        )
    await passwords.set_password(session, user, body.new_password, keep_session=claims.session_id)
    await audit.account(session, user.id, "auth.password_changed")
    await session.commit()
    await passwords.notify_changed(user)


@router.post("/password/forgot", status_code=status.HTTP_204_NO_CONTENT)
async def forgot_password(body: PasswordForgotIn, request: Request, session: SessionDep) -> None:
    """Envoie un lien par e-mail si l'adresse existe ; la réponse ne dit jamais si elle existe."""
    settings = get_settings()
    key = f"forgot:{request.client.host if request.client else 'inconnue'}"
    if await ratelimit.failures(key) >= settings.login_max_failures_per_ip:
        return
    await ratelimit.add_failure(key)
    user = await session.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not user.is_active or not mailer.enabled():
        return
    token, _ = await passwords.create_reset(session, user, created_by=None)
    await session.commit()
    link = settings.public_url.rstrip("/") + passwords.reset_path(token)
    # Langue choisie par la personne, sinon celle de la page d'où vient la demande.
    language = i18n.resolve(user.language)
    await mailer.send(
        user.email,
        tr("{app} : réinitialisation du mot de passe", language, app=settings.app_name),
        tr(
            "Bonjour {name},\n\nPour choisir un nouveau mot de passe, ouvrez ce lien (valable "
            "{hours} heures, une seule fois) :\n{link}\n\nSi vous n'avez rien demandé, ignorez "
            "ce message.\n\nL'équipe {app}",
            language,
            name=user.full_name,
            hours=settings.password_reset_hours,
            link=link,
            app=settings.app_name,
        ),
    )


@router.post("/password/reset", response_model=PasswordResetOut)
async def reset_password(
    body: PasswordResetIn, request: Request, session: SessionDep
) -> PasswordResetOut:
    user = await passwords.use_reset(session, body.token)
    if user is None or not user.is_active:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Lien invalide ou expiré : demandez-en un nouveau",
        )
    await passwords.set_password(session, user, body.new_password)
    if user.email_verified_at is None:
        # Le lien est arrivé dans la boîte : l'adresse est prouvée.
        user.email_verified_at = datetime.now(UTC)
    await audit.account(
        session,
        user.id,
        "auth.password_reset",
        {"agent": _agent(request)[:80]},
        ip=_ip(request),
        user_agent=_agent(request),
    )
    # Double authentification active : qui détient la boîte e-mail ne doit pas entrer sans le
    # second facteur. La personne se connecte avec son nouveau mot de passe et son code.
    if mfa.enabled(user):
        await session.commit()
        await passwords.notify_changed(user)
        return PasswordResetOut(login_required=True)
    pair = await sessions.open_session(session, user, _agent(request), _from_app(request))
    await session.commit()
    await passwords.notify_changed(user)
    return PasswordResetOut(**pair.model_dump())


# --- Double authentification -------------------------------------------------------------


@router.post("/totp/setup", response_model=TotpSetupOut)
async def totp_setup(user: CurrentUser, session: SessionDep) -> TotpSetupOut:
    """Prépare un nouveau secret ; il n'est actif qu'une fois confirmé par un code."""
    if user.totp_enabled_at:
        raise HTTPException(status.HTTP_409_CONFLICT, "La double authentification est déjà active")
    secret = crypto.new_totp_secret()
    user.totp_secret = crypto.encrypt(secret)
    await session.commit()
    uri = crypto.totp_uri(secret, user.email, get_settings().app_name)
    # SVG complet (avec son espace de noms) : svg_inline() en est dépourvu et une balise <img>
    # ne l'affiche pas. Fond blanc et marge pour que les applications le lisent bien.
    buffer = io.BytesIO()
    segno.make(uri, error="m").save(buffer, kind="svg", scale=5, border=2, light="#fff")
    return TotpSetupOut(
        secret=secret,
        uri=uri,
        qr_svg="data:image/svg+xml;base64," + base64.b64encode(buffer.getvalue()).decode(),
    )


@router.post("/totp/enable", response_model=RecoveryCodesOut)
async def totp_enable(body: TotpCodeIn, user: CurrentUser, session: SessionDep) -> RecoveryCodesOut:
    """Active la double authentification et remet les codes de secours, montrés une fois."""
    if not mfa.accept_totp(user, body.code):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Code incorrect")
    user.totp_enabled_at = user.totp_enabled_at or datetime.now(UTC)
    codes = mfa.new_recovery_codes(user)
    await audit.account(session, user.id, "auth.mfa_enabled", {"method": "totp"})
    await session.commit()
    return RecoveryCodesOut(recovery_codes=codes)


@router.post("/totp/recovery-codes", response_model=RecoveryCodesOut)
async def totp_recovery_codes(
    body: TotpCodeIn, user: CurrentUser, session: SessionDep
) -> RecoveryCodesOut:
    """Remplace les codes de secours (les anciens ne valent plus rien)."""
    if not mfa.enabled(user) or not mfa.verify(user, body.code):
        await session.commit()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Code incorrect")
    codes = mfa.new_recovery_codes(user)
    await session.commit()
    return RecoveryCodesOut(recovery_codes=codes)


@router.post("/totp/disable", status_code=status.HTTP_204_NO_CONTENT)
async def totp_disable(body: TotpCodeIn, user: CurrentUser, session: SessionDep) -> None:
    if not user.totp_enabled_at or not mfa.verify(user, body.code):
        await session.commit()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Code incorrect")
    user.totp_secret = None
    user.totp_enabled_at = None
    user.totp_last_step = None
    mfa.drop_recovery_codes_if_unused(user)
    await audit.account(session, user.id, "auth.mfa_disabled", {"method": "totp"})
    await session.commit()


# --- Code par e-mail ---------------------------------------------------------------------


def _email_answer(user: User, result: "mfa.EmailSend") -> EmailCodeSent:
    if result == mfa.EmailSend.UNAVAILABLE:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "L'envoi d'e-mails n'est pas configuré sur ce serveur : le code ne peut pas partir.",
        )
    if result == mfa.EmailSend.LIMITED:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Trop de codes demandés. Réessayez dans quelques minutes.",
        )
    return EmailCodeSent(
        sent=result == mfa.EmailSend.SENT,
        email_hint=_mask(user.email),
        minutes=mfa.EMAIL_CODE_MINUTES,
    )


@router.post("/email-code", response_model=EmailCodeSent)
async def email_code(user: CurrentUser, session: SessionDep) -> EmailCodeSent:
    """Envoie un code à l'adresse du compte : pour activer la méthode, ou pour confirmer un
    geste sensible (désactivation, suppression du compte, gestes du back-office)."""
    result = await mfa.send_email_code(user, purpose="confirm")
    await session.commit()
    return _email_answer(user, result)


@router.post("/email-otp/enable", response_model=RecoveryCodesOut)
async def email_otp_enable(
    body: TotpCodeIn, user: CurrentUser, session: SessionDep
) -> RecoveryCodesOut:
    """Active le code par e-mail à chaque connexion, une fois prouvé que les e-mails arrivent.
    Première méthode activée : les codes de secours sont remis (montrés une fois)."""
    if user.email_otp_enabled_at:
        raise HTTPException(status.HTTP_409_CONFLICT, "Le code par e-mail est déjà actif")
    if not mfa.accept_email_code(user, body.code):
        await session.commit()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Code incorrect")
    user.email_otp_enabled_at = datetime.now(UTC)
    codes = mfa.ensure_recovery_codes(user)
    await audit.account(session, user.id, "auth.mfa_enabled", {"method": "email"})
    await session.commit()
    return RecoveryCodesOut(recovery_codes=codes)


@router.post("/email-otp/disable", status_code=status.HTTP_204_NO_CONTENT)
async def email_otp_disable(body: TotpCodeIn, user: CurrentUser, session: SessionDep) -> None:
    if not user.email_otp_enabled_at or not mfa.verify(user, body.code):
        await session.commit()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Code incorrect")
    user.email_otp_enabled_at = None
    mfa.clear_email_code(user)
    mfa.drop_recovery_codes_if_unused(user)
    await audit.account(session, user.id, "auth.mfa_disabled", {"method": "email"})
    await session.commit()


# --- Clés d'accès (passkeys) ---------------------------------------------------------------


def _passkey_out(p: Passkey) -> PasskeyOut:
    return PasskeyOut(id=p.id, name=p.name, created_at=p.created_at, last_used_at=p.last_used_at)


@router.get("/passkeys", response_model=list[PasskeyOut])
async def list_passkeys(user: CurrentUser, session: SessionDep) -> list[PasskeyOut]:
    return [_passkey_out(p) for p in await passkeys.user_passkeys(session, user.id)]


@router.post("/passkeys/options", response_model=PasskeyOptionsOut)
async def passkey_register_options(user: CurrentUser, session: SessionDep) -> PasskeyOptionsOut:
    """Défi pour créer une clé d'accès sur cet appareil (navigator.credentials.create)."""
    challenge_id, options = await passkeys.registration_options(session, user)
    return PasskeyOptionsOut(challenge_id=challenge_id, options=options)


@router.post("/passkeys", response_model=RecoveryCodesOut, status_code=status.HTTP_201_CREATED)
async def passkey_register(
    body: PasskeyRegisterIn, request: Request, user: CurrentUser, session: SessionDep
) -> RecoveryCodesOut:
    """Enregistre la clé créée par l'appareil. Première méthode activée : codes de secours."""
    try:
        passkey = await passkeys.register(
            session,
            user,
            body.challenge_id,
            body.credential,
            body.name or tr("Clé d'accès", i18n.current()),
            request.headers.get("origin"),
        )
    except passkeys.PasskeyError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    codes = mfa.ensure_recovery_codes(user)
    await audit.account(
        session, user.id, "auth.mfa_enabled", {"method": "passkey", "name": passkey.name}
    )
    await session.commit()
    return RecoveryCodesOut(recovery_codes=codes)


@router.post("/passkeys/{passkey_id}/delete", status_code=status.HTTP_204_NO_CONTENT)
async def passkey_delete(
    passkey_id: UUID, body: PasswordConfirmIn, user: CurrentUser, session: SessionDep
) -> None:
    """Retire une clé d'accès (appareil perdu, remplacé) ; le mot de passe est redemandé."""
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Mot de passe incorrect")
    if not await passkeys.remove(session, user, passkey_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Clé d'accès introuvable")
    mfa.drop_recovery_codes_if_unused(user)
    await audit.account(session, user.id, "auth.mfa_disabled", {"method": "passkey"})
    await session.commit()


@router.post("/passkey/login/options", response_model=PasskeyOptionsOut)
async def passkey_login_options(
    body: PasskeyLoginOptionsIn, session: SessionDep
) -> PasskeyOptionsOut:
    """Défi de connexion par clé d'accès (navigator.credentials.get)."""
    challenge_id, options = await passkeys.login_options(session, body.email)
    return PasskeyOptionsOut(challenge_id=challenge_id, options=options)


@router.post(
    "/passkey/login",
    response_model=TokenPair,
    responses={429: {"description": "Trop de tentatives, réessayer plus tard"}},
)
async def passkey_login(
    body: PasskeyCredentialIn, request: Request, session: SessionDep
) -> TokenPair:
    """Connexion par clé d'accès : l'appareil prouve la clé et la personne (empreinte, visage
    ou code de l'appareil). Vaut connexion complète, sans mot de passe ni autre code."""
    settings = get_settings()
    key = f"ip:{request.client.host if request.client else 'inconnue'}"
    if await ratelimit.failures(key) >= settings.login_max_failures_per_ip:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Trop de tentatives de connexion. Réessayez dans "
            f"{settings.login_window_minutes} minutes.",
            headers={"Retry-After": str(settings.login_window_minutes * 60)},
        )
    try:
        user = await passkeys.authenticate(
            session, body.challenge_id, body.credential, request.headers.get("origin")
        )
    except passkeys.PasskeyError as error:
        await ratelimit.add_failure(key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(error)) from error
    if not verification.is_verified(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, UNVERIFIED, headers={UNVERIFIED_HEADER: "1"})
    pair = await sessions.open_session(session, user, _agent(request), _from_app(request))
    await audit.login(session, user.id, _agent(request), "passkey", ip=_ip(request))
    await session.commit()
    return pair


# --- Connexion avec Google ou Microsoft ----------------------------------------------------


@router.get("/oauth/providers", response_model=OAuthProvidersOut)
async def oauth_providers() -> OAuthProvidersOut:
    """Fournisseurs configurés : la page de connexion n'affiche que leurs boutons."""
    return OAuthProvidersOut(providers=oauth.enabled())


def _login_page(challenge: str) -> str:
    """Où revenir après le fournisseur : l'application mobile (qui a donné un défi) ou le site."""
    if challenge:
        return oauth.APP_LOGIN
    return f"{get_settings().public_url.rstrip('/')}/login"


def _back_to_login(reason: str, challenge: str = "") -> RedirectResponse:
    response = RedirectResponse(f"{_login_page(challenge)}?sso_error={reason}", status_code=302)
    response.delete_cookie(oauth.COOKIE, path=oauth.COOKIE_PATH)
    return response


@router.get("/oauth/{name}/start", include_in_schema=False)
async def oauth_start(
    name: str, login_hint: str = "", app_challenge: AppChallenge = ""
) -> RedirectResponse:
    """Envoie le navigateur chez le fournisseur, qui reconnaît le compte déjà ouvert."""
    p = oauth.provider(name) if name in oauth.enabled() else None
    if p is None:
        return _back_to_login("disabled", app_challenge)
    url, cookie = oauth.start(p, login_hint[:320], app_challenge)
    response = RedirectResponse(url, status_code=302)
    response.set_cookie(
        oauth.COOKIE,
        cookie,
        max_age=oauth.STATE_SECONDS,
        path=oauth.COOKIE_PATH,
        httponly=True,
        secure=get_settings().public_url.startswith("https://"),
        samesite="lax",
    )
    return response


@router.get("/oauth/{name}/callback", include_in_schema=False)
async def oauth_callback(
    name: str,
    session: SessionDep,
    code: str = "",
    state: str = "",
    error: str = "",
    traceo_oauth: str | None = Cookie(default=None),
) -> RedirectResponse:
    """Retour du fournisseur : l'adresse prouvée doit être celle d'un compte Trasséo actif."""
    p = oauth.provider(name) if name in oauth.enabled() else None
    if p is None:
        return _back_to_login("disabled")
    challenge = oauth.app_challenge(traceo_oauth)
    if error or not code:
        return _back_to_login("cancelled", challenge)
    try:
        data = oauth.read_cookie(traceo_oauth, name, state)
        emails = await oauth.verified_emails(p, code, data)
    except oauth.OAuthError as exc:
        return _back_to_login(str(exc), challenge)
    except (httpx.HTTPError, ValueError):
        return _back_to_login("failed", challenge)
    user = await session.scalar(select(User).where(User.email.in_(emails)))
    if user is None or not user.is_active:
        return _back_to_login("unknown", challenge)
    if mfa.enabled(user):
        # Le compte demande un second facteur : mot de passe et code, ou clé d'accès.
        return _back_to_login("mfa", challenge)
    if user.email_verified_at is None:
        user.email_verified_at = datetime.now(UTC)
        await session.commit()
    ticket = oauth.make_ticket(user.id, name, challenge)
    response = RedirectResponse(f"{_login_page(challenge)}#sso={ticket}", status_code=302)
    response.delete_cookie(oauth.COOKIE, path=oauth.COOKIE_PATH)
    return response


@router.post("/oauth/exchange", response_model=TokenPair)
async def oauth_exchange(body: OAuthTicketIn, request: Request, session: SessionDep) -> TokenPair:
    """Échange le ticket remis au retour du fournisseur (60 s, une fois) contre une session."""
    data = oauth.read_ticket(body.ticket, body.verifier)
    used = f"sso-ticket:{data[2]}" if data else ""
    if data is None or await ratelimit.failures(used) > 0:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Lien invalide ou expiré : demandez-en un nouveau"
        )
    await ratelimit.add_failure(used, oauth.TICKET_SECONDS * 2)
    user = await session.get(User, data[0])
    if user is None or not user.is_active or mfa.enabled(user):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Identifiants invalides")
    pair = await sessions.open_session(session, user, _agent(request), _from_app(request))
    await audit.login(session, user.id, _agent(request), data[1], ip=_ip(request))
    await session.commit()
    return pair


# --- Connexion unique par l'annuaire de l'organisation (C12) ------------------------------

SSO_REQUIRED = (
    "Votre organisation demande la connexion par son annuaire : utilisez « Continuer avec "
    "l'annuaire de mon organisation »."
)


async def _sso_enforced(user: User) -> bool:
    """Mot de passe refusé : domaine couvert par un annuaire imposé, sauf pour les
    administrateurs de cet espace (accès de secours)."""
    async with system_session() as system:
        config = await org_sso.for_email(system, user.email)
        if config is None or not config.enforced:
            return False
        role = await system.scalar(
            select(Membership.role).where(
                Membership.organization_id == config.organization_id,
                Membership.user_id == user.id,
            )
        )
    return role != Role.ADMIN


@router.get("/sso/lookup", response_model=SsoLookupOut)
async def sso_lookup(email: str) -> SsoLookupOut:
    """L'adresse relève-t-elle de l'annuaire d'une organisation ?"""
    async with system_session() as system:
        config = await org_sso.for_email(system, email[:320])
    return SsoLookupOut(sso=config is not None, enforced=bool(config and config.enforced))


def _sso_back(reason: str, challenge: str = "") -> RedirectResponse:
    response = RedirectResponse(f"{_login_page(challenge)}?sso_error={reason}", status_code=302)
    response.delete_cookie(org_sso.COOKIE, path=org_sso.COOKIE_PATH)
    return response


@router.get("/sso/start", include_in_schema=False)
async def sso_start(email: str = "", app_challenge: AppChallenge = "") -> RedirectResponse:
    """Envoie le navigateur vers l'annuaire de l'organisation de cette adresse."""
    async with system_session() as system:
        config = await org_sso.for_email(system, email[:320])
    if config is None or get_settings().demo_mode:
        return _sso_back("disabled", app_challenge)
    try:
        url, cookie = await org_sso.start(config, email[:320].strip().lower(), app_challenge)
    except (org_sso.SsoError, httpx.HTTPError, ValueError):
        return _sso_back("failed", app_challenge)
    response = RedirectResponse(url, status_code=302)
    response.set_cookie(
        org_sso.COOKIE,
        cookie,
        max_age=org_sso.STATE_SECONDS,
        path=org_sso.COOKIE_PATH,
        httponly=True,
        secure=get_settings().public_url.startswith("https://"),
        samesite="lax",
    )
    return response


@router.get("/sso/callback", include_in_schema=False)
async def sso_callback(
    code: str = "",
    state: str = "",
    error: str = "",
    trasseo_sso: str | None = Cookie(default=None),
) -> RedirectResponse:
    """Retour de l'annuaire : membre de l'espace, ou compte créé si l'espace l'a choisi."""
    challenge = oauth.app_challenge(trasseo_sso)
    if error or not code:
        return _sso_back("cancelled", challenge)
    try:
        data = org_sso.read_cookie(trasseo_sso, state)
    except org_sso.SsoError as exc:
        return _sso_back(str(exc), challenge)
    async with system_session() as system:
        config = await system.scalar(
            select(OrgSso).where(OrgSso.organization_id == UUID(str(data["org"])))
        )
        if config is None or not org_sso.active(config):
            return _sso_back("disabled", challenge)
        try:
            email = await org_sso.verified_email(config, code, data)
        except org_sso.SsoError as exc:
            return _sso_back(str(exc), challenge)
        except (httpx.HTTPError, ValueError):
            return _sso_back("failed", challenge)
        user = await system.scalar(select(User).where(User.email == email))
        member = None
        if user is not None:
            member = await system.scalar(
                select(Membership).where(
                    Membership.organization_id == config.organization_id,
                    Membership.user_id == user.id,
                )
            )
        if member is None:
            if not config.auto_provision:
                return _sso_back("unknown", challenge)
            if user is None:
                user = User(
                    email=email,
                    full_name=email.split("@")[0][:200],
                    # Mot de passe inconnu de tous : l'entrée se fait par l'annuaire.
                    password_hash=hash_password(secrets.token_urlsafe(32)),
                )
                system.add(user)
                await system.flush()
            role = config.default_role if config.default_role in Role else Role.VIEWER.value
            system.add(
                Membership(organization_id=config.organization_id, user_id=user.id, role=role)
            )
            audit.record(
                system,
                organization_id=config.organization_id,
                actor_id=user.id,
                action="member.sso_provisioned",
                entity_type="user",
                entity_id=user.id,
                data={"email": email, "role": role},
            )
        elif member.suspended_at is not None:
            return _sso_back("unknown", challenge)
        if user is None or not user.is_active:
            return _sso_back("unknown", challenge)
        if mfa.enabled(user):
            return _sso_back("mfa", challenge)
        if user.email_verified_at is None:
            user.email_verified_at = datetime.now(UTC)
        config.last_login_at = datetime.now(UTC)
        await system.commit()
        ticket = oauth.make_ticket(user.id, "sso", challenge)
    response = RedirectResponse(f"{_login_page(challenge)}#sso={ticket}", status_code=302)
    response.delete_cookie(org_sso.COOKIE, path=org_sso.COOKIE_PATH)
    return response


@router.post("/me/delete", status_code=status.HTTP_204_NO_CONTENT)
async def delete_me(body: AccountDeleteIn, user: CurrentUser, session: SessionDep) -> None:
    """Supprime son propre compte : il est anonymisé et ne peut plus se connecter."""
    if error := accounts.confirmation_error(user, body.password, body.code):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, error)
    if blocking := await accounts.blocking_organizations(session, user):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Vous êtes le seul administrateur de : "
            + ", ".join(blocking)
            + ". Nommez un autre administrateur ou fermez l'espace avant de supprimer "
            "votre compte.",
        )
    await accounts.delete_account(session, user)
    await session.commit()


@router.patch("/me", response_model=MeOut)
async def update_me(body: MeUpdate, user: CurrentUser, session: SessionDep) -> MeOut:
    """Préférences de la personne connectée : langue de l'interface, des e-mails et reçus."""
    if "language" in body.model_fields_set:
        user.language = body.language
    if body.email_alerts is not None:
        user.email_alerts = body.email_alerts
    if body.email_digest is not None:
        user.email_digest = body.email_digest
    if body.email_planning is not None:
        user.email_planning = body.email_planning
    if body.phone is not None:
        phone = sms.normalize_phone(body.phone) if body.phone.strip() else ""
        # Numéro congolais écrit sans indicatif (0992405948) : WhatsApp exige l'indicatif.
        if phone and re.fullmatch(r"0[89]\d{8}", phone):
            phone = "+243" + phone[1:]
        elif phone and not phone.startswith("+"):
            phone = None
        if phone is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Numéro de téléphone invalide : indiquez-le avec l'indicatif du pays "
                "(ex. +243990000000)",
            )
        if phone != user.phone:
            user.phone = phone
            # Nouveau numéro : l'accord donné pour l'ancien ne vaut pas pour lui.
            user.phone_alerts = False
            user.phone_alerts_consent_at = None
    if body.phone_alerts is not None:
        if body.phone_alerts and not user.phone:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Indiquez d'abord votre numéro de téléphone",
            )
        if body.phone_alerts != user.phone_alerts:
            user.phone_alerts = body.phone_alerts
            user.phone_alerts_consent_at = datetime.now(UTC) if body.phone_alerts else None
    await session.commit()
    return await me(user, session)


@router.get("/me", response_model=MeOut)
async def me(user: CurrentUser, session: SessionDep) -> MeOut:
    memberships = list(
        await session.scalars(
            select(Membership)
            .where(Membership.user_id == user.id)
            .options(selectinload(Membership.organization))
        )
    )
    admin = any(m.role == Role.ADMIN for m in memberships)
    return MeOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        language=user.language,
        email_alerts=user.email_alerts,
        email_digest=user.email_digest,
        email_planning=user.email_planning,
        phone=user.phone or "",
        phone_alerts=user.phone_alerts,
        is_platform_admin=user.is_platform_admin,
        platform_role=user.platform_role,
        must_change_password=user.must_change_password,
        totp_enabled=user.totp_enabled_at is not None,
        recovery_codes_left=len(user.totp_recovery_codes or []),
        email_otp_enabled=user.email_otp_enabled_at is not None,
        passkeys=len(await passkeys.user_passkeys(session, user.id)),
        mfa_enabled=mfa.enabled(user),
        # Administrateur sans double authentification : l'interface le lui recommande.
        # Démonstration : compte partagé, la double authentification n'y est pas proposée.
        mfa_recommended=(
            admin
            or user.is_platform_admin
            or any(mfa_required_by_policy(m.organization.mfa_policy, m.role) for m in memberships)
        )
        and not mfa.enabled(user)
        and not get_settings().demo_mode,
        organizations=[
            my_organization(m)
            for m in sorted(memberships, key=lambda m: m.organization.name.lower())
        ],
    )

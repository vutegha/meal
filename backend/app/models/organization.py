import enum
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, IdMixin, TimestampMixin
from app.models.types import EncryptedText

if TYPE_CHECKING:
    from app.models.billing import Subscription


class Role(enum.StrEnum):
    ADMIN = "admin"
    PROJECT_MANAGER = "project_manager"
    MEAL_OFFICER = "meal_officer"
    FIELD_AGENT = "field_agent"
    FINANCE = "finance"
    VIEWER = "viewer"


class Organization(IdMixin, TimestampMixin, Base):
    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    default_language: Mapped[str] = mapped_column(String(8), default="fr")
    # Protection des données (page Données personnelles de l'espace).
    # Désactivée : aucun texte de l'espace n'est envoyé aux fournisseurs d'IA.
    ai_enabled: Mapped[bool] = mapped_column(default=True, server_default=true())
    # Retours clôturés depuis plus de N mois : contact, description et SMS effacés (0 = jamais).
    feedback_retention_months: Mapped[int] = mapped_column(default=36, server_default="36")
    # Accusé de réception envoyé à qui écrit par SMS ou WhatsApp, avec la notice d'information.
    sms_acknowledgement: Mapped[bool] = mapped_column(default=True, server_default=true())
    # Personne ou service à contacter pour exercer ses droits (repris dans l'accusé).
    privacy_contact: Mapped[str] = mapped_column(String(200), default="", server_default="")
    # Suivi des engagements des membres (activités, valeurs, retours tenus à temps), sans note
    # ni classement. Désactivé : la page n'affiche rien.
    member_tracking: Mapped[bool] = mapped_column(default=True, server_default=true())
    # Réponses aux formulaires collectées depuis plus de N mois : réponses aux questions
    # « Donnée personnelle » effacées et originaux des photos avec visages supprimés (0 = jamais).
    form_personal_retention_months: Mapped[int] = mapped_column(default=0, server_default="0")
    # Messages de la discussion de groupe effacés après N mois (0 = jamais).
    chat_retention_months: Mapped[int] = mapped_column(default=12, server_default="12")
    # Double authentification exigée : administrateurs (défaut), rôles qui voient des données
    # sensibles (administrateur, chef de projet, chargé MEAL) ou tous les membres.
    mfa_policy: Mapped[str] = mapped_column(String(20), default="admins", server_default="admins")
    # Profil public de l'organisation, visible de tous ses membres.
    acronym: Mapped[str] = mapped_column(String(40), default="", server_default="")
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    country: Mapped[str] = mapped_column(String(80), default="", server_default="")
    city: Mapped[str] = mapped_column(String(120), default="", server_default="")
    address: Mapped[str] = mapped_column(String(300), default="", server_default="")
    phone: Mapped[str] = mapped_column(String(40), default="", server_default="")
    email: Mapped[str] = mapped_column(String(200), default="", server_default="")
    website: Mapped[str] = mapped_column(String(200), default="", server_default="")
    # Espace suspendu par l'équipe de la plateforme (impayé, abus) : ses membres ne peuvent plus
    # l'ouvrir ; rien n'est effacé. Le motif est au journal de la plateforme.
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Logo (PNG réencodé, sans métadonnées) ; différé : l'organisation est lue à chaque requête.
    logo: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    logo_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Rappels de l'espace (jours) : activité qui commence bientôt, retard signalé aux chefs de
    # projet, attribution automatique avant le début.
    reminder_upcoming_days: Mapped[int] = mapped_column(default=3, server_default="3")
    reminder_escalation_days: Mapped[int] = mapped_column(default=7, server_default="7")
    auto_assign_days: Mapped[int] = mapped_column(default=14, server_default="14")
    # Accès limité aux projets de l'équipe : l'agent de terrain, le lecteur et la finance ne
    # voient que les projets dont ils sont membres (ou sans équipe définie), le chef de projet ne
    # modifie que ceux-là. Désactivé par défaut : tout membre voit tous les projets.
    project_scoping: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Rapports périodiques : revue technique MEAL obligatoire avant l'approbation.
    report_review_required: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Trasséo retient les améliorations apportées aux TdR pour les prochains (voir TorKnowledge).
    tor_learning: Mapped[bool] = mapped_column(default=True, server_default=true())
    # KoboToolbox : serveur et jeton personnel (chiffré) pour importer formulaires et réponses.
    kobo_server: Mapped[str] = mapped_column(String(200), default="", server_default="")
    kobo_token: Mapped[str] = mapped_column(EncryptedText, default="", server_default="")

    memberships: Mapped[list["Membership"]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )
    # Chargé avec l'organisation : le type de compte et les fonctions ouvertes en dépendent.
    subscription: Mapped["Subscription | None"] = relationship(
        lazy="selectin", passive_deletes=True
    )


class User(IdMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True)
    full_name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True)
    # Équipe qui exploite la plateforme : gère les abonnements de tous les espaces (/admin).
    is_platform_admin: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Rôle dans l'équipe de la plateforme : « admin » (tout le back-office) ou « support »
    # (consulter, aider les comptes, traiter les demandes ; ni paiements, ni remboursements, ni
    # réglages, ni suspension, ni retrait de la double authentification d'autrui).
    platform_role: Mapped[str] = mapped_column(String(20), default="admin", server_default="admin")
    # Mot de passe fixé par un administrateur : à changer à la première connexion.
    must_change_password: Mapped[bool] = mapped_column(default=False, server_default=false())
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Double authentification (TOTP) : secret chiffré (core/crypto.py), actif une fois confirmé.
    totp_secret: Mapped[str | None] = mapped_column(String(255))
    totp_enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Dernière période TOTP acceptée : un même code ne sert qu'une fois.
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger)
    # Codes de secours (empreintes HMAC), chacun utilisable une fois si le téléphone est perdu.
    totp_recovery_codes: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    # Code à 6 chiffres envoyé par e-mail après le mot de passe (deuxième méthode de double
    # authentification). Seule l'empreinte du code en cours est gardée ; il expire vite, ne sert
    # qu'une fois et n'accepte que quelques essais.
    email_otp_enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_otp_hash: Mapped[str | None] = mapped_column(String(64))
    email_otp_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_otp_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_otp_attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    # Au moins une clé d'accès (passkey) enregistrée : tenu à jour avec la table `passkeys`.
    has_passkeys: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Langue de l'interface choisie par la personne (fr, en) ; vide : celle de l'appareil.
    language: Mapped[str | None] = mapped_column(String(8))
    # E-mails de notification : alertes sans attendre (retour sensible, délai dépassé) et
    # résumé du lundi. Sans serveur SMTP configuré, rien ne part.
    email_alerts: Mapped[bool] = mapped_column(default=True, server_default=true())
    email_digest: Mapped[bool] = mapped_column(default=True, server_default=true())
    # Planning de la semaine (lundi) et du mois (1er) : activités dont la personne est
    # responsable, par e-mail.
    email_planning: Mapped[bool] = mapped_column(default=True, server_default=true())
    # Adresse confirmée par le lien de validation. Vide : compte créé par inscription et pas
    # encore confirmé, la connexion est refusée. Les comptes créés autrement (invitation,
    # administrateur, scripts) sont tenus pour confirmés.
    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), server_default=func.now()
    )
    # Téléphone pour les alertes (WhatsApp, repli SMS), chiffré en base. Rien n'y part sans
    # l'accord de la personne (`phone_alerts`, cochée par elle dans Mon compte).
    phone: Mapped[str] = mapped_column(EncryptedText, default="", server_default="")
    phone_alerts: Mapped[bool] = mapped_column(default=False, server_default=false())
    phone_alerts_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    memberships: Mapped[list["Membership"]] = relationship(back_populates="user")


class UserSession(IdMixin, TimestampMixin, Base):
    """Session ouverte par une connexion, révocable (déconnexion, mot de passe changé).

    Le jeton de rafraîchissement porte l'identifiant de la session et sa génération : chaque
    rafraîchissement passe à la génération suivante. Rejouer un jeton déjà remplacé (vol
    probable) révoque la session.
    """

    __tablename__ = "user_sessions"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    generation: Mapped[int] = mapped_column(default=0)
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_agent: Mapped[str] = mapped_column(String(200), default="")
    # Ouverte dans l'application mobile : dure plus longtemps, un administrateur peut la fermer.
    from_app: Mapped[bool] = mapped_column(default=False, server_default=text("false"))


class Passkey(IdMixin, TimestampMixin, Base):
    """Clé d'accès (WebAuthn) créée par la personne sur son ordinateur ou son téléphone.

    La clé privée ne quitte jamais l'appareil (Windows Hello, Touch ID, téléphone, clé USB) :
    la plateforme ne garde que la clé publique et un compteur."""

    __tablename__ = "passkeys"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    credential_id: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    public_key: Mapped[bytes] = mapped_column(LargeBinary)
    sign_count: Mapped[int] = mapped_column(BigInteger, default=0)
    transports: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    name: Mapped[str] = mapped_column(String(100))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PasswordReset(IdMixin, TimestampMixin, Base):
    """Lien de réinitialisation à usage unique ; seule l'empreinte du jeton est gardée."""

    __tablename__ = "password_resets"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )


class Membership(IdMixin, TimestampMixin, Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("organization_id", "user_id"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[Role] = mapped_column(
        Enum(Role, name="role", values_callable=lambda e: [m.value for m in e])
    )
    # Profil professionnel dans cette organisation (fonction, lieu d'affectation, compétences).
    job_title: Mapped[str] = mapped_column(String(120), default="", server_default="")
    duty_station: Mapped[str] = mapped_column(String(120), default="", server_default="")
    skills: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    # Accès suspendu par un administrateur de l'espace (départ, congé, compte compromis) : la
    # personne ne l'ouvre plus et ne reçoit plus rien ; son historique reste.
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organization: Mapped[Organization] = relationship(back_populates="memberships")
    user: Mapped[User] = relationship(back_populates="memberships")


class OrgMailSettings(IdMixin, TimestampMixin, Base):
    """Messagerie d'un espace : nom d'expéditeur, adresse de réponse et, pour la formule
    Institution, serveur SMTP de l'organisation (mot de passe chiffré, jamais renvoyé)."""

    __tablename__ = "org_mail_settings"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), unique=True
    )
    sender_name: Mapped[str] = mapped_column(String(120), default="", server_default="")
    reply_to: Mapped[str] = mapped_column(String(200), default="", server_default="")
    smtp_enabled: Mapped[bool] = mapped_column(default=False, server_default=false())
    smtp_host: Mapped[str] = mapped_column(String(200), default="", server_default="")
    smtp_port: Mapped[int] = mapped_column(default=587, server_default="587")
    smtp_security: Mapped[str] = mapped_column(String(10), default="auto", server_default="auto")
    smtp_user: Mapped[str] = mapped_column(String(200), default="", server_default="")
    smtp_password: Mapped[str] = mapped_column(EncryptedText, default="", server_default="")
    smtp_from: Mapped[str] = mapped_column(String(200), default="", server_default="")
    # « password » : identifiant et mot de passe ; « oauth » : compte Microsoft 365 ou Google
    # Workspace connecté (jeton de rafraîchissement chiffré, voir services/mail_oauth.py).
    smtp_auth: Mapped[str] = mapped_column(
        String(10), default="password", server_default="password"
    )
    oauth_provider: Mapped[str] = mapped_column(String(20), default="", server_default="")
    oauth_email: Mapped[str] = mapped_column(String(320), default="", server_default="")
    oauth_refresh_token: Mapped[str] = mapped_column(EncryptedText, default="", server_default="")
    oauth_connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(IdMixin, Base):
    __tablename__ = "audit_logs"
    # Journal d'une organisation, le plus récent d'abord.
    __table_args__ = (Index("ix_audit_logs_org_recent", "organization_id", "created_at"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    actor_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(80))
    entity_type: Mapped[str] = mapped_column(String(80))
    entity_id: Mapped[UUID | None]
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

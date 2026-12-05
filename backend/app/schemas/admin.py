from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.models import AccountType, Role
from app.schemas.billing import Cycle, PaymentMethod, PaymentOut

Status = Literal["trialing", "active", "canceled", "expired"]


class AdminSubscriptionRow(BaseModel):
    organization_id: UUID
    organization_name: str
    organization_created_at: datetime
    # Premier administrateur de l'espace : la personne à contacter.
    contact_email: str | None
    contact_name: str | None
    plan: str
    account_type: AccountType
    cycle: Cycle
    status: Status
    trial_ends_at: datetime | None
    current_period_end: datetime | None
    cancel_at_period_end: bool
    credits: int
    members: int
    projects: int
    credits_used_this_month: int
    last_payment_at: datetime | None
    total_paid: Decimal
    # Espace suspendu par l'équipe de la plateforme.
    suspended_at: datetime | None = None


class AdminSummary(BaseModel):
    organizations: int
    by_status: dict[str, int]
    by_plan: dict[str, int]
    # Revenu mensuel récurrent : abonnements actifs et payés, l'annuel compté pour un douzième.
    monthly_recurring: Decimal
    # Abonnements actifs sans aucun paiement encaissé (offerts) : hors revenu récurrent.
    complimentary: int = 0
    suspended: int = 0
    revenue_last_30_days: Decimal
    currency: str
    # Environnement du serveur : hors « production », la double authentification n'est pas
    # exigée (back-office, administrateurs d'espaces partagés).
    environment: str = "production"
    demo_mode: bool = False


class AdminSubscriptions(BaseModel):
    summary: AdminSummary
    items: list[AdminSubscriptionRow]


class AdminSubscriptionUpdate(BaseModel):
    plan: str | None = None
    cycle: Cycle | None = None
    # Statut enregistré : « résilié » et « expiré » découlent des dates et du renouvellement.
    status: Literal["trialing", "active"] | None = None
    trial_ends_at: datetime | None = None
    current_period_end: datetime | None = None
    # Prolonge l'essai ou la période en cours de N jours (à partir d'aujourd'hui si échue).
    extend_days: int | None = Field(default=None, ge=1, le=3660)
    # Crédits ajoutés (ou retirés si négatif) au solde des formules à l'usage.
    add_credits: int | None = Field(default=None, ge=-100_000, le=100_000)
    cancel_at_period_end: bool | None = None
    note: str = Field(default="", max_length=500)


class AdminPaymentRow(PaymentOut):
    organization_id: UUID
    organization_name: str
    paid_by_email: str | None


class AdminPaymentsSummary(BaseModel):
    pending: int
    pending_amount: Decimal
    paid_last_30_days: Decimal
    refunded_last_30_days: Decimal
    currency: str


class AdminPayments(BaseModel):
    summary: AdminPaymentsSummary
    items: list[AdminPaymentRow]
    # Nombre de paiements qui répondent aux filtres (pagination).
    total: int = 0


class AdminPaymentConfirm(BaseModel):
    # Moyen effectivement utilisé, s'il diffère de celui annoncé.
    method: PaymentMethod | None = None
    note: str = Field(default="", max_length=500)


class AdminPaymentRefund(BaseModel):
    note: str = Field(min_length=3, max_length=500)
    # Code de double authentification (ou de secours), redemandé avant de rembourser.
    code: str | None = Field(default=None, max_length=16)


class AdminPaymentRecord(BaseModel):
    """Paiement reçu hors de l'application (virement, mobile money, espèces)."""

    plan: str
    cycle: Cycle
    pack: int | None = None
    # Montant réellement reçu ; par défaut, le prix du catalogue.
    amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    method: Literal["mobile_money", "bank_transfer", "cash", "other"]
    # Référence du virement ou de la transaction mobile money.
    reference: str = Field(default="", max_length=80)
    note: str = Field(default="", max_length=500)


# --- Fiche d'un client, comptes et journal de la plateforme -------------------------------


class AdminMember(BaseModel):
    user_id: UUID
    full_name: str
    email: str
    role: Role
    joined_at: datetime
    last_login_at: datetime | None
    totp_enabled: bool
    is_active: bool


class AdminAuditEntry(BaseModel):
    id: UUID
    created_at: datetime
    actor_id: UUID | None
    actor_email: str | None
    organization_id: UUID | None
    organization_name: str | None
    action: str
    entity_type: str
    entity_id: UUID | None
    data: dict[str, Any]


class AdminOrganization(BaseModel):
    subscription: AdminSubscriptionRow
    members: list[AdminMember]
    payments: list[AdminPaymentRow]
    journal: list[AdminAuditEntry]


class AdminSuspend(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class AdminUserOrg(BaseModel):
    id: UUID
    name: str
    role: Role


class AdminUser(BaseModel):
    id: UUID
    email: str
    full_name: str
    is_active: bool
    is_platform_admin: bool
    totp_enabled: bool
    recovery_codes_left: int
    created_at: datetime
    last_login_at: datetime | None
    open_sessions: int
    organizations: list[AdminUserOrg]


class AdminUsers(BaseModel):
    total: int
    items: list[AdminUser]


class AdminUserAction(BaseModel):
    # Motif, gardé au journal de la plateforme.
    reason: str = Field(default="", max_length=500)
    # Code de double authentification de la personne qui agit (gestes sensibles).
    code: str | None = Field(default=None, max_length=16)


class AdminAudit(BaseModel):
    total: int
    items: list[AdminAuditEntry]

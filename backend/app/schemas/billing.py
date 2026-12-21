from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models import AccountType

Cycle = Literal["monthly", "annual", "usage"]
PaymentStatus = Literal["pending", "paid", "canceled", "failed", "refunded"]
PaymentMethod = Literal["online", "mobile_money", "bank_transfer", "cash", "other"]
# Ce qu'un client peut choisir : en ligne, ou annoncer un virement ou un envoi mobile money.
CheckoutMethod = Literal["online", "mobile_money", "bank_transfer"]


class PlanLimits(BaseModel):
    projects: int | None
    members: int | None
    # Crédits IA compris chaque mois (formules mensuelles et annuelles).
    monthly_credits: int


class PlanPrices(BaseModel):
    monthly: Decimal
    annual: Decimal
    credit: Decimal


class PlanOut(BaseModel):
    id: str
    account_type: AccountType
    # Vide pendant le lancement gratuit : aucun prix n'est publié.
    prices: PlanPrices | None
    limits: PlanLimits
    features: list[str]


AddonCycle = Literal["monthly", "annual"]


class AddonPrices(BaseModel):
    monthly: Decimal | None
    annual: Decimal | None


class AddonOut(BaseModel):
    # Option vendue à part de la formule, sur toutes les formules.
    id: str
    # Vides tant que le prix n'est pas fixé : l'option est annoncée mais ne s'achète pas.
    prices: AddonPrices
    monthly_credits: int | None
    features: list[str]
    available: bool


class Catalog(BaseModel):
    currency: str
    trial_days: int
    welcome_credits: int
    credit_packs: list[int]
    plans: list[PlanOut]
    addons: list[AddonOut]
    # Coordonnées de paiement par virement ou mobile money.
    payment_instructions: str
    # Mobile money payé en ligne (demande envoyée sur le téléphone) plutôt qu'annoncé.
    mobile_money_online: bool = False
    # Lancement gratuit : prix et paiements masqués, toutes les fonctions ouvertes.
    free_launch: bool = False


class BillingUsage(BaseModel):
    projects: int
    members: int
    credits_used_this_month: int


class SubscriptionAddonOut(BaseModel):
    # Option prise par l'espace, en cours ou passée.
    id: str
    cycle: AddonCycle
    # suspended : la formule de l'espace a expiré, l'option reprend à son renouvellement.
    status: Literal["active", "canceled", "suspended", "expired"]
    current_period_end: datetime
    cancel_at_period_end: bool
    monthly_credits: int | None
    credits_used_this_month: int


class SubscriptionOut(BaseModel):
    plan: str
    account_type: AccountType
    cycle: Cycle
    status: Literal["trialing", "active", "canceled", "expired"]
    trial_ends_at: datetime | None
    current_period_end: datetime | None
    credits: int
    cancel_at_period_end: bool
    limits: PlanLimits
    # Fonctions de la formule et des options en cours.
    features: list[str]
    usage: BillingUsage
    addons: list[SubscriptionAddonOut]
    free_launch: bool = False


class LaunchSettings(BaseModel):
    # Lancement gratuit en cours, et sa valeur par défaut (variable FREE_LAUNCH).
    free: bool
    default: bool = True


class LaunchSettingsIn(BaseModel):
    free: bool


MobileOperator = Literal["mpesa", "airtel", "orange"]


class AddonCheckoutIn(BaseModel):
    cycle: AddonCycle
    method: CheckoutMethod = "online"
    # Mobile money en ligne (pawaPay) : opérateur et numéro qui reçoit la demande de paiement.
    operator: MobileOperator | None = None
    phone: str | None = Field(default=None, max_length=30)


class CheckoutIn(BaseModel):
    plan: str
    cycle: Cycle
    # Nombre de crédits achetés (formules à l'usage) : l'un des packs du catalogue.
    pack: int | None = None
    method: CheckoutMethod = "online"
    operator: MobileOperator | None = None
    phone: str | None = Field(default=None, max_length=30)


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    plan: str
    # Option payée ; vide pour le paiement d'une formule.
    addon: str | None
    cycle: Cycle
    amount: Decimal
    currency: str
    credits: int
    description: str
    provider: str
    reference: str
    status: PaymentStatus
    method: PaymentMethod
    receipt_number: str | None
    paid_at: datetime | None
    refunded_at: datetime | None
    note: str
    created_at: datetime


class CheckoutOut(BaseModel):
    payment: PaymentOut
    subscription: SubscriptionOut


class AddonPricesIO(BaseModel):
    """Prix d'une option fixés dans le back-office ; vides = option annoncée mais pas en vente."""

    monthly: Decimal | None = Field(default=None, ge=0, le=100000)
    annual: Decimal | None = Field(default=None, ge=0, le=1000000)
    monthly_credits: int | None = Field(default=None, ge=0, le=100000)


class AdminAddonOut(AddonPricesIO):
    id: str
    available: bool
    # Valeurs des variables d'environnement, rappelées comme valeurs par défaut.
    defaults: AddonPricesIO

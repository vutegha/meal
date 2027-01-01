"""Formules, abonnements et droits de chaque espace.

Un espace est soit un **compte individuel** (une personne, sans équipe), soit une
**organisation** (membres, rôles, modèles et leçons partagés). La formule choisie fixe le type de
compte, les limites (projets, membres, budget IA) et les fonctions ouvertes. Elle se paie au mois,
à l'année, ou à l'usage : des crédits achetés à l'unité, une génération IA (extraction, TdR,
rapport) consommant un crédit.

Les tarifs sont indicatifs et se modifient ici : l'interface publique les lit depuis
`GET /api/v1/billing/plans`. Le paiement en ligne passe par un prestataire simulé (`PROVIDER`) qui
encaisse immédiatement : c'est l'unique point à remplacer pour brancher un vrai prestataire.
Un client peut aussi annoncer un virement ou un envoi mobile money : le paiement reste en attente
jusqu'à ce que l'équipe de la plateforme le confirme depuis /admin (`mark_paid`). Chaque paiement
encaissé reçoit un numéro de reçu continu (TR-2026-000042, WM- avant décembre 2026) et un reçu
PDF (`services/receipts.py`).

Une **option** (`ADDONS`) s'ajoute à n'importe quelle formule et se paie à part, au mois ou à
l'année, avec sa propre période et ses propres crédits. Elle ouvre ses fonctions tant que sa
période court et que la formule de l'espace n'a pas expiré.

**Lancement gratuit** (`free_launch`, décision de Serge du 21 décembre 2026) : tant qu'il est
actif, aucun prix n'est affiché ni demandé. Chaque espace a toutes les fonctions de son type de
compte et toutes les options, sans limite de projets ni de membres et sans échéance ; seuls les
plafonds IA du mois restent (ceux de la formule Équipe, ou d'Organisation pour un espace
Organisation) pour protéger le budget. Les prix restent dans le code et le back-office : couper le
lancement gratuit les rétablit tels quels.
"""

import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import case, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import (
    AccountType,
    AiCall,
    Membership,
    Organization,
    Payment,
    PaymentStatus,
    Project,
    Subscription,
)
from app.models.billing import RECEIPT_SEQUENCE
from app.models.platform import PlatformSetting

CURRENCY = "USD"
TRIAL_DAYS = 14
# Crédits offerts à l'ouverture d'un espace à l'usage, pour essayer l'IA.
WELCOME_CREDITS = 5
CREDIT_PACKS = (10, 50, 200)
PROVIDER = "simulation"
# Coordonnées de paiement hors ligne tant que PAYMENT_INSTRUCTIONS n'est pas renseigné.
DEFAULT_PAYMENT_INSTRUCTIONS = (
    "Virement : banque et numéro de compte à préciser. Mobile money : numéro à préciser. "
    "Indiquez la référence du paiement dans le motif."
)


def payment_instructions() -> str:
    return get_settings().payment_instructions.strip() or DEFAULT_PAYMENT_INSTRUCTIONS


# Appels IA décomptés en crédits sur les formules à l'usage. La lecture de pages scannées, la
# classification d'un retour et la recherche sont incluses.
CREDIT_PURPOSES = frozenset(
    {
        "logframe_extraction",
        "tor_generation",
        "report_generation",
        "periodic_generation",
        "document_translation",
        "meal_plan_generation",
        "recording_analysis",
        "evidence_analysis",
    }
)
# Crédits par appel quand ce n'est pas 1. L'extraction du cadre logique coûte bien plus que les
# autres générations (mesure du lot 0, 2026-12-11 : 1,67 $ contre 0,02 à 0,06 $) : 2 crédits.
CREDIT_COSTS: dict[str, int] = {"logframe_extraction": 2}


def credit_cost(purpose: str) -> int:
    """Crédits consommés par un appel réussi de cet usage (0 s'il n'est pas décompté)."""
    if purpose not in CREDIT_PURPOSES:
        return 0
    return CREDIT_COSTS.get(purpose, 1)


def credits_expression() -> Any:
    """Crédits d'un appel IA, en SQL, pour additionner les crédits consommés."""
    return case(
        *((AiCall.purpose == purpose, cost) for purpose, cost in CREDIT_COSTS.items()),
        else_=1,
    )


# Appels courts à l'assistant, comptés à part des crédits de génération (voir Plan).
ASSISTANT_PURPOSES = frozenset(
    {
        "dashboard_summary",
        "project_question",
        "feedback_classification",
        "feedback_trends",
        "form_generation",
        "tor_elaboration",
        "execution_narrative",
    }
)


# Fonctions ouvertes à toutes les formules.
CORE_FEATURES = (
    "projects",
    "ai_extraction",
    "tor",
    "offline_collection",
    "reports",
    "dashboard",
    "accountability",
    "exports",
)
# Ajoutées par la formule Pro : un indépendant qui suit plusieurs missions, sans équipe.
PRO_FEATURES = ("forms", "periodic_reports", "templates")
# Ajoutées par la formule Équipe : travail à plusieurs et suivi dans la durée.
TEAM_FEATURES = (
    "forms",
    "periodic_reports",
    "team",
    "templates",
    "org_lessons",
    "audit",
)
# Ajoutées par la formule Organisation (identifiant « institution ») : SMS et WhatsApp vers les
# communautés, e-mails envoyés par le serveur de l'organisation, accès API pour Power BI et Excel
# (choix de Serge, 2026-12-10).
INSTITUTION_FEATURES = ("messaging", "own_smtp", "data_api", "sso")
ALL_FEATURES = CORE_FEATURES + TEAM_FEATURES + INSTITUTION_FEATURES


@dataclass(frozen=True)
class Plan:
    id: str
    account_type: AccountType
    monthly: Decimal
    annual: Decimal
    credit: Decimal
    max_projects: int | None
    max_members: int | None
    # Générations IA comprises chaque mois dans les formules mensuelles et annuelles. C'est ce
    # que voient les clients ; le plafond en dollars, interne, protège des appels très coûteux.
    monthly_credits: int
    ai_monthly_budget_usd: Decimal
    features: tuple[str, ...]
    # Appels courts à l'assistant (synthèse du tableau de bord, questions au projet, tri des
    # plaintes, tendances, formulaires proposés) compris chaque mois : la limite tient à la
    # formule de l'espace, pas à la personne (règle de Serge, 2026-12-05).
    monthly_assistant_calls: int = 100

    def price(self, cycle: str) -> Decimal:
        return {"monthly": self.monthly, "annual": self.annual, "usage": self.credit}[cycle]


PLANS: dict[str, Plan] = {
    plan.id: plan
    for plan in (
        Plan(
            id="solo",
            account_type=AccountType.INDIVIDUAL,
            monthly=Decimal("12"),
            annual=Decimal("120"),
            credit=Decimal("2.00"),
            max_projects=3,
            max_members=1,
            monthly_credits=20,
            monthly_assistant_calls=100,
            ai_monthly_budget_usd=Decimal("10"),
            features=CORE_FEATURES,
        ),
        # Prix et limites proposés le 2027-01-01, à valider avant la fin du lancement gratuit.
        Plan(
            id="pro",
            account_type=AccountType.INDIVIDUAL,
            monthly=Decimal("29"),
            annual=Decimal("290"),
            credit=Decimal("1.75"),
            max_projects=10,
            max_members=1,
            monthly_credits=50,
            monthly_assistant_calls=250,
            ai_monthly_budget_usd=Decimal("25"),
            features=CORE_FEATURES + PRO_FEATURES,
        ),
        Plan(
            id="team",
            account_type=AccountType.ORGANIZATION,
            monthly=Decimal("59"),
            annual=Decimal("590"),
            credit=Decimal("1.50"),
            max_projects=15,
            max_members=15,
            monthly_credits=100,
            monthly_assistant_calls=500,
            ai_monthly_budget_usd=Decimal("50"),
            features=CORE_FEATURES + TEAM_FEATURES,
        ),
        Plan(
            id="institution",
            account_type=AccountType.ORGANIZATION,
            monthly=Decimal("249"),
            annual=Decimal("2490"),
            credit=Decimal("1.00"),
            max_projects=None,
            max_members=None,
            monthly_credits=500,
            monthly_assistant_calls=2000,
            ai_monthly_budget_usd=Decimal("250"),
            features=ALL_FEATURES,
        ),
    )
}

DEFAULT_PLAN = {AccountType.INDIVIDUAL: "solo", AccountType.ORGANIZATION: "team"}


# --- Lancement gratuit -------------------------------------------------------------------------

LAUNCH_SETTINGS_KEY = "launch"
# Fonctions sans objet pour un compte individuel (une seule personne).
ORGANIZATION_ONLY_FEATURES = ("team", "sso")
# Relecture du réglage par chaque processus (API, tâches de fond) au plus toutes les 30 s.
LAUNCH_REFRESH_SECONDS = 30.0
_launch: dict[str, Any] = {}


def free_launch() -> bool:
    """Lancement gratuit en cours : réglage du back-office, sinon de la configuration."""
    value = _launch.get("free")
    return get_settings().free_launch if value is None else bool(value)


async def load_launch_mode(session: AsyncSession) -> bool:
    row = await session.scalar(
        select(PlatformSetting).where(PlatformSetting.key == LAUNCH_SETTINGS_KEY)
    )
    stored = (row.value or {}).get("free") if row is not None else None
    _launch["free"] = None if stored is None else bool(stored)
    _launch["loaded_at"] = time.monotonic()
    return free_launch()


async def refresh_launch_mode() -> None:
    """Relit le réglage s'il date de plus de 30 s (appelé à chaque requête de l'API)."""
    loaded_at = _launch.get("loaded_at")
    if loaded_at is not None and time.monotonic() - loaded_at < LAUNCH_REFRESH_SECONDS:
        return
    async with SessionLocal() as session:
        await load_launch_mode(session)


async def save_launch_mode(session: AsyncSession, free: bool) -> bool:
    row = await session.scalar(
        select(PlatformSetting).where(PlatformSetting.key == LAUNCH_SETTINGS_KEY)
    )
    if row is None:
        row = PlatformSetting(key=LAUNCH_SETTINGS_KEY, value={})
        session.add(row)
    row.value = {**(row.value or {}), "free": free}
    await session.flush()
    _launch["free"] = free
    _launch["loaded_at"] = time.monotonic()
    return free


def reset_launch_cache() -> None:
    """Oublie le réglage lu (tests)."""
    _launch.clear()


def free_features(account_type: AccountType) -> tuple[str, ...]:
    """Fonctions ouvertes pendant le lancement gratuit : toutes celles du type de compte."""
    if account_type == AccountType.INDIVIDUAL:
        return tuple(f for f in ALL_FEATURES if f not in ORGANIZATION_ONLY_FEATURES)
    return ALL_FEATURES


def quota_plan(plan_id: str) -> Plan:
    """Formule dont les plafonds IA s'appliquent : pendant le lancement gratuit, au moins ceux
    de la formule Équipe."""
    plan = PLANS[plan_id]
    if free_launch() and plan.monthly_credits < PLANS["team"].monthly_credits:
        return PLANS["team"]
    return plan


def max_projects(plan_id: str) -> int | None:
    return None if free_launch() else PLANS[plan_id].max_projects


def max_members(plan_id: str) -> int | None:
    plan = PLANS[plan_id]
    if free_launch() and plan.account_type == AccountType.ORGANIZATION:
        return None
    return plan.max_members


def free_launch_refusal() -> HTTPException:
    return HTTPException(
        status.HTTP_409_CONFLICT,
        "Pendant le lancement, toutes les formules sont gratuites : aucun paiement n'est demandé.",
    )


# --- Options -----------------------------------------------------------------------------------

DRAFTING = "project_drafting"
ADDON_NAMES = {DRAFTING: "Rédaction de projets"}
ADDON_CYCLES = ("monthly", "annual")
# Appels IA du module de rédaction : décomptés sur les crédits de l'option, jamais sur ceux de la
# formule (`CREDIT_PURPOSES`).
DRAFTING_PURPOSES = frozenset({"drafting_ideas", "drafting_section", "drafting_check"})


@dataclass(frozen=True)
class Addon:
    id: str
    monthly: Decimal | None
    annual: Decimal | None
    # Générations comprises chaque mois, comptées à part de celles de la formule.
    monthly_credits: int | None
    features: tuple[str, ...]
    purposes: frozenset[str]

    @property
    def available(self) -> bool:
        """En vente : son prix et ses crédits sont fixés dans la configuration."""
        return None not in (self.monthly, self.annual, self.monthly_credits)

    def price(self, cycle: str) -> Decimal | None:
        return self.annual if cycle == "annual" else self.monthly


# Prix et crédits des options fixés dans le back-office (platform_settings, clé « addons ») :
# {"project_drafting": {"monthly": "29", "annual": "290", "monthly_credits": 40}}. Sans valeur
# en base, ceux des variables d'environnement s'appliquent.
ADDON_SETTINGS_KEY = "addons"
_addon_prices: dict[str, dict[str, Any]] = {}


def _env_addon_prices() -> dict[str, dict[str, Any]]:
    settings = get_settings()
    return {
        DRAFTING: {
            "monthly": settings.drafting_addon_monthly_usd,
            "annual": settings.drafting_addon_annual_usd,
            "monthly_credits": settings.drafting_addon_monthly_credits,
        }
    }


def _decimal(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def addons() -> dict[str, Addon]:
    """Catalogue des options : prix et crédits du back-office, sinon de la configuration.

    Les valeurs du back-office sont lues par `load_addon_prices` aux endroits où le prix compte
    (catalogue, achat, crédits de l'assistant)."""
    env = _env_addon_prices()
    out = {}
    for addon_id, defaults in env.items():
        values = {**defaults, **_addon_prices.get(addon_id, {})}
        out[addon_id] = Addon(
            id=addon_id,
            monthly=_decimal(values["monthly"]),
            annual=_decimal(values["annual"]),
            monthly_credits=None
            if values["monthly_credits"] is None
            else int(values["monthly_credits"]),
            features=(addon_id,),
            purposes=DRAFTING_PURPOSES if addon_id == DRAFTING else frozenset(),
        )
    return out


async def load_addon_prices(session: AsyncSession) -> None:
    row = await session.scalar(
        select(PlatformSetting).where(PlatformSetting.key == ADDON_SETTINGS_KEY)
    )
    _addon_prices.clear()
    if row is not None:
        _addon_prices.update(row.value or {})


async def save_addon_prices(
    session: AsyncSession,
    addon_id: str,
    *,
    monthly: Decimal | None,
    annual: Decimal | None,
    monthly_credits: int | None,
) -> Addon:
    get_addon(addon_id)
    row = await session.scalar(
        select(PlatformSetting).where(PlatformSetting.key == ADDON_SETTINGS_KEY)
    )
    if row is None:
        row = PlatformSetting(key=ADDON_SETTINGS_KEY, value={})
        session.add(row)
    row.value = {
        **(row.value or {}),
        addon_id: {
            "monthly": None if monthly is None else str(monthly),
            "annual": None if annual is None else str(annual),
            "monthly_credits": monthly_credits,
        },
    }
    await session.flush()
    _addon_prices.clear()
    _addon_prices.update(row.value)
    return get_addon(addon_id)


def env_addon(addon_id: str) -> dict[str, Any]:
    """Valeurs de la configuration, rappelées dans le back-office comme valeurs par défaut."""
    return _env_addon_prices().get(addon_id, {})


def get_addon(addon_id: str) -> Addon:
    addon = addons().get(addon_id)
    if addon is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Option inconnue")
    return addon


def addon_with(feature: str) -> Addon | None:
    return next((addon for addon in addons().values() if feature in addon.features), None)


def payment_required(message: str) -> HTTPException:
    return HTTPException(status.HTTP_402_PAYMENT_REQUIRED, message)


def get_plan(plan_id: str) -> Plan:
    plan = PLANS.get(plan_id)
    if plan is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Formule inconnue")
    return plan


def new_subscription(organization_id: UUID, plan_id: str, cycle: str) -> Subscription:
    """Essai gratuit au mois ou à l'année ; crédits de bienvenue à l'usage."""
    get_plan(plan_id)
    if cycle == "usage":
        return Subscription(
            organization_id=organization_id,
            plan=plan_id,
            cycle=cycle,
            status="active",
            credits=WELCOME_CREDITS,
            cancel_at_period_end=False,
        )
    return Subscription(
        organization_id=organization_id,
        plan=plan_id,
        cycle=cycle,
        status="trialing",
        trial_ends_at=datetime.now(UTC) + timedelta(days=TRIAL_DAYS),
        credits=0,
        cancel_at_period_end=False,
    )


def effective_status(sub: Subscription, now: datetime | None = None) -> str:
    """trialing, active, canceled (jusqu'à la fin de la période payée) ou expired.

    Pendant le lancement gratuit, tout espace est actif."""
    if free_launch():
        return "active"
    now = now or datetime.now(UTC)
    if sub.cycle == "usage" and sub.status != "trialing":
        return "active"
    end = sub.trial_ends_at if sub.status == "trialing" else sub.current_period_end
    if end is None or end <= now:
        return "expired"
    return "canceled" if sub.cancel_at_period_end else sub.status


def addon_period_end(sub: Subscription, addon_id: str) -> datetime | None:
    state = (sub.addons or {}).get(addon_id)
    return datetime.fromisoformat(state["current_period_end"]) if state else None


def addon_status(sub: Subscription, addon_id: str, now: datetime | None = None) -> str | None:
    """active, canceled (jusqu'à la fin de la période payée), suspended (la formule de l'espace a
    expiré), expired, ou None si l'option n'a jamais été prise."""
    now = now or datetime.now(UTC)
    end = addon_period_end(sub, addon_id)
    if end is None:
        return None
    if end <= now:
        return "expired"
    if effective_status(sub, now) == "expired":
        return "suspended"
    return "canceled" if sub.addons[addon_id].get("cancel_at_period_end") else "active"


def active_addons(sub: Subscription, now: datetime | None = None) -> list[str]:
    if free_launch():
        return list(addons())
    return [
        addon_id
        for addon_id in addons()
        if addon_status(sub, addon_id, now) in ("active", "canceled")
    ]


def features_of(sub: Subscription | None) -> list[str]:
    """Fonctions de la formule, plus celles des options en cours."""
    if sub is None:
        return []
    catalog = addons()
    plan_features = (
        free_features(PLANS[sub.plan].account_type) if free_launch() else PLANS[sub.plan].features
    )
    return [
        *plan_features,
        *(feature for addon_id in active_addons(sub) for feature in catalog[addon_id].features),
    ]


def account_type_of(sub: Subscription | None) -> AccountType:
    return PLANS[sub.plan].account_type if sub else AccountType.ORGANIZATION


async def get_subscription(
    session: AsyncSession, org_id: UUID, *, for_update: bool = False
) -> Subscription:
    """`for_update` : abonnement verrouillé jusqu'à la fin de la transaction (crédits ou échéance
    modifiés), pour que deux encaissements simultanés s'additionnent au lieu de s'écraser."""
    await load_launch_mode(session)
    query = select(Subscription).where(Subscription.organization_id == org_id)
    sub = await session.scalar(query.with_for_update() if for_update else query)
    if sub is None:
        # Espace créé hors des parcours d'inscription : il démarre un essai de la formule équipe.
        sub = new_subscription(org_id, DEFAULT_PLAN[AccountType.ORGANIZATION], "monthly")
        session.add(sub)
        await session.flush()
    return sub


PLAN_NAMES = {"solo": "Solo", "pro": "Pro", "team": "Équipe", "institution": "Organisation"}


def lowest_plan_with(feature: str) -> Plan | None:
    """La formule la moins chère qui ouvre cette fonction (les formules sont classées par prix)."""
    return next((plan for plan in PLANS.values() if feature in plan.features), None)


async def require_feature(session: AsyncSession, org_id: UUID, feature: str) -> Subscription:
    sub = await get_subscription(session, org_id)
    if feature not in features_of(sub):
        addon = addon_with(feature)
        if addon is not None:
            raise payment_required(
                f"Cette fonction fait partie de l'option « {ADDON_NAMES[addon.id]} ». "
                "Ajoutez-la depuis la page Abonnement."
            )
        plan = lowest_plan_with(feature)
        name = PLAN_NAMES.get(plan.id, plan.id) if plan else "supérieure"
        raise payment_required(
            f"Cette fonction est disponible à partir de la formule {name}. "
            "Changez de formule depuis la page Abonnement."
        )
    return sub


async def require_active(session: AsyncSession, org_id: UUID) -> Subscription:
    sub = await get_subscription(session, org_id)
    if effective_status(sub) == "expired":
        raise payment_required(
            "L'abonnement de cet espace a expiré : vos données restent consultables, "
            "renouvelez-le depuis la page Abonnement pour continuer."
        )
    return sub


async def count_projects(session: AsyncSession, org_id: UUID) -> int:
    return (
        await session.scalar(
            select(func.count()).select_from(Project).where(Project.organization_id == org_id)
        )
        or 0
    )


async def count_members(session: AsyncSession, org_id: UUID) -> int:
    return (
        await session.scalar(
            select(func.count()).select_from(Membership).where(Membership.organization_id == org_id)
        )
        or 0
    )


async def ensure_can_create_project(session: AsyncSession, org_id: UUID) -> None:
    sub = await require_active(session, org_id)
    limit = max_projects(sub.plan)
    if limit is not None and await count_projects(session, org_id) >= limit:
        raise payment_required(
            f"Votre formule permet {limit} projets. Passez à une formule supérieure pour en "
            "créer davantage."
        )


async def ensure_can_add_member(session: AsyncSession, org_id: UUID) -> None:
    sub = await require_feature(session, org_id, "team")
    await require_active(session, org_id)
    limit = max_members(sub.plan)
    if limit is not None and await count_members(session, org_id) >= limit:
        raise payment_required(
            f"Votre formule permet {limit} membres. Passez à une formule supérieure pour en "
            "ajouter davantage."
        )


async def ai_cap(session: AsyncSession, org_id: UUID) -> Decimal | None:
    """Plafond mensuel de dépense IA : celui de la formule, borné par celui du serveur."""
    caps = []
    server_cap = Decimal(str(get_settings().ai_monthly_budget_usd))
    if server_cap > 0:
        caps.append(server_cap)
    sub = await session.scalar(select(Subscription).where(Subscription.organization_id == org_id))
    if sub is not None:
        await load_launch_mode(session)
        caps.append(quota_plan(sub.plan).ai_monthly_budget_usd)
    return min(caps) if caps else None


def month_start() -> datetime:
    return datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def credits_used_this_month(session: AsyncSession, org_id: UUID) -> int:
    """Crédits consommés depuis le début du mois par les générations IA réussies."""
    return (
        await session.scalar(
            select(func.coalesce(func.sum(credits_expression()), 0))
            .select_from(AiCall)
            .where(
                AiCall.organization_id == org_id,
                AiCall.status == "ok",
                AiCall.purpose.in_(CREDIT_PURPOSES),
                AiCall.created_at >= month_start(),
            )
        )
        or 0
    )


async def assistant_calls_this_month(session: AsyncSession, org_id: UUID) -> int:
    """Appels courts à l'assistant réussis depuis le début du mois, pour tout l'espace."""
    return (
        await session.scalar(
            select(func.count())
            .select_from(AiCall)
            .where(
                AiCall.organization_id == org_id,
                AiCall.status == "ok",
                AiCall.purpose.in_(ASSISTANT_PURPOSES),
                AiCall.created_at >= month_start(),
            )
        )
        or 0
    )


async def addon_credits_used_this_month(session: AsyncSession, org_id: UUID, addon: Addon) -> int:
    """Générations réussies de l'option depuis le début du mois, comptées à part de la formule."""
    return (
        await session.scalar(
            select(func.count())
            .select_from(AiCall)
            .where(
                AiCall.organization_id == org_id,
                AiCall.status == "ok",
                AiCall.purpose.in_(addon.purposes),
                AiCall.created_at >= month_start(),
            )
        )
        or 0
    )


async def ai_block_reason(session: AsyncSession, org_id: UUID, purpose: str) -> str | None:
    """Pourquoi un appel IA n'est pas permis (IA désactivée, abonnement expiré, plus de
    crédits), sinon None."""
    if (
        await session.scalar(select(Organization.ai_enabled).where(Organization.id == org_id))
        is False
    ):
        return (
            "L'assistant Trasséo est désactivé pour cet espace (page Données personnelles) : aucun "
            "texte n'est envoyé aux fournisseurs d'IA."
        )
    sub = await session.scalar(select(Subscription).where(Subscription.organization_id == org_id))
    if sub is None:
        return None
    await load_launch_mode(session)
    if effective_status(sub) == "expired":
        return (
            "L'abonnement de cet espace a expiré : renouvelez-le depuis la page Abonnement "
            "pour utiliser l'assistant Trasséo."
        )
    await load_addon_prices(session)
    addon = next((a for a in addons().values() if purpose in a.purposes), None)
    if addon is not None:
        name = ADDON_NAMES[addon.id]
        if addon.id not in active_addons(sub):
            return (
                f"L'option « {name} » n'est pas active pour cet espace : ajoutez-la depuis la "
                "page Abonnement."
            )
        included = addon.monthly_credits
        used = await addon_credits_used_this_month(session, org_id, addon)
        if included is not None and used >= included:
            return (
                f"Les {included} crédits du mois de l'option « {name} » sont utilisés : ils se "
                "renouvellent le 1er du mois."
            )
        return None
    if purpose in ASSISTANT_PURPOSES:
        allowed = quota_plan(sub.plan).monthly_assistant_calls
        if await assistant_calls_this_month(session, org_id) >= allowed:
            if free_launch():
                return (
                    f"Les {allowed} appels à l'assistant Trasséo du mois sont utilisés : ils se "
                    "renouvellent le 1er du mois."
                )
            return (
                f"Les {allowed} appels à l'assistant Trasséo compris ce mois dans votre formule "
                "sont utilisés : ils se renouvellent le 1er du mois, ou passez à une formule "
                "supérieure depuis la page Abonnement."
            )
        return None
    if purpose not in CREDIT_PURPOSES:
        return None
    cost = credit_cost(purpose)
    if sub.cycle == "usage" and not free_launch():
        if sub.credits <= 0:
            return "Plus de crédits disponibles : achetez un pack depuis la page Abonnement."
        if sub.credits < cost:
            return (
                f"L'extraction du cadre logique demande {cost} crédits : achetez un pack depuis "
                "la page Abonnement."
            )
        return None
    quota = quota_plan(sub.plan).monthly_credits
    used = await credits_used_this_month(session, org_id)
    left = quota - used
    if free_launch() and left < cost:
        return (
            f"Les {quota} crédits Trasséo du mois sont utilisés : ils se renouvellent le 1er du "
            "mois."
        )
    if 0 < left < cost:
        return (
            f"L'extraction du cadre logique demande {cost} crédits et il en reste {left} "
            "ce mois : ils se renouvellent le 1er du mois, ou passez à une formule supérieure "
            "depuis la page Abonnement."
        )
    if left <= 0:
        return (
            f"Les {quota} crédits Trasséo du mois sont utilisés : ils se renouvellent le 1er du "
            "mois, ou passez à une formule supérieure depuis la page Abonnement."
        )
    return None


async def spend_credit(org_id: UUID, purpose: str) -> None:
    """Décompte les crédits de l'usage après une génération réussie, dans sa propre
    transaction : ils restent consommés même si la suite du traitement échoue (l'appel au
    modèle, lui, a eu lieu)."""
    cost = credit_cost(purpose)
    if not cost or free_launch():
        return
    async with SessionLocal() as session:
        await session.execute(
            update(Subscription)
            .where(
                Subscription.organization_id == org_id,
                Subscription.cycle == "usage",
                Subscription.credits > 0,
            )
            .values(credits=func.greatest(Subscription.credits - cost, 0))
        )
        await session.commit()


def period(cycle: str) -> timedelta:
    return timedelta(days=365) if cycle == "annual" else timedelta(days=30)


def _plan_and_amount(plan: Plan, cycle: str, pack: int | None) -> tuple[Decimal, str, int]:
    """Montant, libellé et crédits d'un achat ; un pack doit être l'un de ceux du catalogue."""
    if cycle == "usage":
        if pack not in CREDIT_PACKS:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Pack de crédits inconnu")
        return plan.credit * pack, f"{pack} crédits, formule {plan.id}", pack
    return plan.price(cycle), f"Formule {plan.id}, {'1 an' if cycle == 'annual' else '1 mois'}", 0


async def _ensure_members_fit(session: AsyncSession, org_id: UUID, plan: Plan) -> None:
    if plan.max_members is not None and await count_members(session, org_id) > plan.max_members:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Cette formule est limitée à {plan.max_members} membre(s) : retirez d'abord des "
            "membres de l'espace.",
        )


def new_payment(
    org_id: UUID,
    *,
    plan_id: str,
    cycle: str,
    pack: int | None,
    method: str,
    user_id: UUID | None,
    amount: Decimal | None = None,
) -> Payment:
    """Paiement en attente pour la formule choisie, au prix du catalogue sauf montant donné."""
    plan = get_plan(plan_id)
    price, description, credits = _plan_and_amount(plan, cycle, pack)
    prefix = "SIM" if method == "online" else "TR"
    return Payment(
        organization_id=org_id,
        plan=plan.id,
        cycle=cycle,
        amount=(price if amount is None else amount).quantize(Decimal("0.01")),
        currency=CURRENCY,
        credits=credits,
        description=description,
        provider=PROVIDER if method == "online" else "manual",
        reference=f"{prefix}-{secrets.token_hex(4 if prefix == 'TR' else 6).upper()}",
        paid_by=user_id,
        status=PaymentStatus.PENDING,
        method=method,
        note="",
        created_at=datetime.now(UTC),
    )


async def mark_paid(
    session: AsyncSession, sub: Subscription, payment: Payment, *, recorded_by: UUID | None = None
) -> None:
    """Encaisse : numéro de reçu, puis la formule payée s'applique à l'espace."""
    if payment.status != PaymentStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce paiement n'est plus en attente")
    if payment.addon is None:
        await _ensure_members_fit(session, sub.organization_id, get_plan(payment.plan))
    now = datetime.now(UTC)
    number = await session.scalar(RECEIPT_SEQUENCE.next_value())
    payment.status = PaymentStatus.PAID
    payment.paid_at = now
    # Préfixe Trasséo ; la séquence reste continue (les reçus WM- antérieurs gardent leur numéro).
    payment.receipt_number = f"TR-{now:%Y}-{number:06d}"
    if recorded_by is not None:
        payment.recorded_by = recorded_by
    if payment.addon is None:
        _apply(sub, payment, now)
    else:
        _apply_addon(sub, payment, now)
    await session.flush()


def _apply(sub: Subscription, payment: Payment, now: datetime) -> None:
    if payment.cycle == "usage":
        sub.credits += payment.credits
        sub.current_period_end = None
    else:
        # Un renouvellement de la même formule prolonge la période en cours.
        renewing = (
            sub.plan == payment.plan
            and sub.cycle == payment.cycle
            and sub.status == "active"
            and sub.current_period_end is not None
            and sub.current_period_end > now
        )
        start = sub.current_period_end if renewing and sub.current_period_end else now
        sub.current_period_end = start + period(payment.cycle)
    sub.plan, sub.cycle, sub.status = payment.plan, payment.cycle, "active"
    sub.trial_ends_at = None
    sub.cancel_at_period_end = False


def _apply_addon(sub: Subscription, payment: Payment, now: datetime) -> None:
    """L'option payée court à partir d'aujourd'hui, ou prolonge sa période si elle court encore.
    La formule de l'espace n'est pas modifiée."""
    assert payment.addon is not None
    end = addon_period_end(sub, payment.addon)
    start = end if end is not None and end > now else now
    # Nouveau dictionnaire : une modification en place ne serait pas enregistrée.
    sub.addons = {
        **(sub.addons or {}),
        payment.addon: {
            "cycle": payment.cycle,
            "current_period_end": (start + period(payment.cycle)).isoformat(),
            "cancel_at_period_end": False,
        },
    }


async def checkout_addon(
    session: AsyncSession,
    sub: Subscription,
    *,
    addon_id: str,
    cycle: str,
    user_id: UUID,
    method: str = "online",
) -> Payment:
    """Achat ou renouvellement d'une option, par les mêmes moyens de paiement qu'une formule."""
    if free_launch():
        raise free_launch_refusal()
    await load_addon_prices(session)
    addon = get_addon(addon_id)
    if cycle not in ADDON_CYCLES:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Une option se paie au mois ou à l'année"
        )
    price = addon.price(cycle)
    if not addon.available or price is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cette option n'est pas encore en vente : son prix reste à fixer",
        )
    # Pendant l'essai aussi : l'option s'ajoute à la formule en cours sans la changer, et se paie
    # à part (sa période court depuis son paiement).
    if effective_status(sub) == "expired":
        raise payment_required(
            "L'abonnement de cet espace a expiré : renouvelez-le avant d'ajouter une option."
        )
    payment = new_payment(
        sub.organization_id,
        plan_id=sub.plan,
        cycle=cycle,
        pack=None,
        method=method,
        user_id=user_id,
        amount=price,
    )
    payment.addon = addon.id
    payment.description = (
        f"Option {ADDON_NAMES[addon.id]}, {'1 an' if cycle == 'annual' else '1 mois'}"
    )
    session.add(payment)
    await session.flush()
    if method == "online":
        await mark_paid(session, sub, payment)
    return payment


def cancel_addon(sub: Subscription, addon_id: str) -> None:
    """Arrête l'option à la fin de sa période payée."""
    get_addon(addon_id)
    if addon_status(sub, addon_id) != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette option n'est pas en cours")
    sub.addons = {**sub.addons, addon_id: {**sub.addons[addon_id], "cancel_at_period_end": True}}


async def checkout(
    session: AsyncSession,
    sub: Subscription,
    *,
    plan_id: str,
    cycle: str,
    pack: int | None,
    user_id: UUID,
    method: str = "online",
) -> Payment:
    """Paiement en ligne (prestataire simulé, encaissé tout de suite) ou annonce d'un virement
    ou d'un envoi mobile money, qui reste en attente jusqu'à sa confirmation."""
    if free_launch():
        raise free_launch_refusal()
    plan = get_plan(plan_id)
    await _ensure_members_fit(session, sub.organization_id, plan)
    payment = new_payment(
        sub.organization_id, plan_id=plan.id, cycle=cycle, pack=pack, method=method, user_id=user_id
    )
    session.add(payment)
    await session.flush()
    if method == "online":
        await mark_paid(session, sub, payment)
    return payment


async def refund(
    session: AsyncSession, sub: Subscription, payment: Payment, *, recorded_by: UUID, note: str
) -> None:
    """Rembourse un paiement encaissé ; les crédits achetés non consommés sont retirés. La
    formule n'est pas retirée d'office : l'administration ajuste l'abonnement si besoin."""
    if payment.status != PaymentStatus.PAID:
        raise HTTPException(status.HTTP_409_CONFLICT, "Seul un paiement encaissé se rembourse")
    payment.status = PaymentStatus.REFUNDED
    payment.refunded_at = datetime.now(UTC)
    payment.recorded_by = recorded_by
    payment.note = note[:500]
    if payment.credits:
        sub.credits = max(0, sub.credits - payment.credits)
    await session.flush()

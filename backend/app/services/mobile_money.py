"""Paiement mobile money en ligne (recommandation C9) : FlexPay (RDC) ou pawaPay (API v2).

Le prestataire se choisit par `MOBILE_MONEY_PROVIDER` (FlexPay par défaut, choix de Serge).
La personne choisit son opérateur (M-Pesa, Airtel Money, Orange Money) et son numéro ; le
prestataire lui envoie une demande de confirmation sur son téléphone (code PIN). Le paiement
reste « en attente » jusqu'à ce que le prestataire le déclare terminé.

L'état n'est jamais lu dans un message reçu : à chaque notification (callback) ou vérification,
Trasséo redemande l'état au prestataire, avec son propre jeton (pawaPay : GET
/v2/deposits/{id} ; FlexPay : GET /check/{orderNumber}).
"""

import re
import uuid
from decimal import Decimal
from typing import Any

import httpx

from app.core.config import get_settings

PAWAPAY = "pawapay"
FLEXPAY = "flexpay"
PROVIDERS = (FLEXPAY, PAWAPAY)
# Opérateurs de RDC (codes pawaPay).
OPERATORS = {
    "mpesa": "VODACOM_MPESA_COD",
    "airtel": "AIRTEL_COD",
    "orange": "ORANGE_COD",
}
TIMEOUT = httpx.Timeout(20.0)
# Remplacé par les tests (httpx.MockTransport).
transport: httpx.AsyncBaseTransport | None = None


class MobileMoneyError(Exception):
    """Message lisible pour la personne qui paie."""


def provider() -> str | None:
    """Prestataire actif, ou None si son jeton manque (mobile money confirmé à la main)."""
    settings = get_settings()
    if settings.mobile_money_provider == FLEXPAY:
        return FLEXPAY if settings.flexpay_token and settings.flexpay_merchant else None
    if settings.mobile_money_provider == PAWAPAY:
        return PAWAPAY if settings.pawapay_api_token else None
    return None


def enabled() -> bool:
    return provider() is not None


def normalize_phone(raw: str) -> str | None:
    """Numéro de RDC au format international sans « + » : 243 suivi de 9 chiffres."""
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("00"):
        digits = digits[2:]
    if digits.startswith("0") and len(digits) == 10:
        digits = "243" + digits[1:]
    if len(digits) == 9:
        digits = "243" + digits
    return digits if re.fullmatch(r"243[89]\d{8}", digits) else None


def _client() -> httpx.AsyncClient:
    settings = get_settings()
    return httpx.AsyncClient(
        base_url=settings.pawapay_base_url.rstrip("/"),
        transport=transport,
        timeout=TIMEOUT,
        headers={"Authorization": f"Bearer {settings.pawapay_api_token}"},
    )


def _amount(amount: Decimal) -> str:
    return f"{amount:.2f}".rstrip("0").rstrip(".")


async def initiate(
    *, amount: Decimal, currency: str, phone: str, operator: str, reference: str
) -> tuple[str, str]:
    """Demande le paiement sur le téléphone ; renvoie (prestataire, identifiant chez lui)."""
    if operator not in OPERATORS:
        raise MobileMoneyError("Opérateur inconnu : M-Pesa, Airtel Money ou Orange Money")
    active = provider()
    if active == FLEXPAY:
        return FLEXPAY, await _flexpay_initiate(amount, currency, phone, reference)
    return PAWAPAY, await _pawapay_initiate(amount, currency, phone, operator, reference)


async def status(name: str, external_id: str) -> str:
    """État chez le prestataire : COMPLETED, FAILED, ou autre chose (en cours, inconnu)."""
    if name == FLEXPAY:
        return await _flexpay_status(external_id)
    return await deposit_status(external_id)


# --- FlexPay ------------------------------------------------------------------------------


def _flexpay_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=transport,
        timeout=TIMEOUT,
        headers={"Authorization": f"Bearer {get_settings().flexpay_token}"},
    )


async def _flexpay_initiate(amount: Decimal, currency: str, phone: str, reference: str) -> str:
    settings = get_settings()
    body = {
        "merchant": settings.flexpay_merchant,
        "type": "1",  # mobile money
        "phone": phone,
        "reference": reference,
        "amount": _amount(amount),
        "currency": currency,
        "callbackUrl": f"{settings.public_url.rstrip('/')}/api/v1/billing/flexpay/callback",
    }
    async with _flexpay_client() as client:
        response = await client.post(settings.flexpay_payment_url, json=body)
    if response.status_code >= 500:
        raise MobileMoneyError("Le service de paiement ne répond pas : réessayez plus tard")
    try:
        data: dict[str, Any] = response.json() if response.content else {}
    except ValueError:
        data = {}
    order = data.get("orderNumber")
    if str(data.get("code")) != "0" or not order:
        raise MobileMoneyError(
            "Paiement refusé par l'opérateur : vérifiez le numéro et l'opérateur choisis"
        )
    return str(order)


async def _flexpay_status(order_number: str) -> str:
    url = f"{get_settings().flexpay_check_url.rstrip('/')}/{order_number}"
    async with _flexpay_client() as client:
        response = await client.get(url)
    if response.status_code != 200:
        return "UNKNOWN"
    try:
        data = response.json()
    except ValueError:
        return "UNKNOWN"
    transaction = data.get("transaction") if isinstance(data, dict) else None
    if str(data.get("code")) != "0" or not isinstance(transaction, dict):
        return "UNKNOWN"
    state = str(transaction.get("status"))
    return {"0": "COMPLETED", "1": "FAILED"}.get(state, "PROCESSING")


# --- pawaPay ------------------------------------------------------------------------------


async def _pawapay_initiate(
    amount: Decimal, currency: str, phone: str, operator: str, reference: str
) -> str:
    provider = OPERATORS.get(operator)
    if provider is None:
        raise MobileMoneyError("Opérateur inconnu : M-Pesa, Airtel Money ou Orange Money")
    deposit_id = str(uuid.uuid4())
    body = {
        "depositId": deposit_id,
        "amount": _amount(amount),
        "currency": currency,
        "payer": {
            "type": "MMO",
            "accountDetails": {"phoneNumber": phone, "provider": provider},
        },
        "customerMessage": "Trasseo abonnement",
        "metadata": [{"reference": reference}],
    }
    async with _client() as client:
        response = await client.post("/v2/deposits", json=body)
    data: dict[str, Any] = response.json() if response.content else {}
    if response.status_code >= 500:
        raise MobileMoneyError("Le service de paiement ne répond pas : réessayez plus tard")
    if data.get("status") not in ("ACCEPTED", "DUPLICATE_IGNORED"):
        raise MobileMoneyError(
            "Paiement refusé par l'opérateur : vérifiez le numéro et l'opérateur choisis"
        )
    return deposit_id


async def deposit_status(deposit_id: str) -> str:
    """État du dépôt chez pawaPay : COMPLETED, FAILED, ou en cours (ACCEPTED, PROCESSING…)."""
    async with _client() as client:
        response = await client.get(f"/v2/deposits/{deposit_id}")
    if response.status_code != 200:
        return "UNKNOWN"
    data = response.json()
    if not isinstance(data, dict) or data.get("status") != "FOUND":
        return "NOT_FOUND"
    return str((data.get("data") or {}).get("status", "UNKNOWN"))

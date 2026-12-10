"""Paiement mobile money en ligne (recommandation C9) : pawaPay, API v2.

La personne choisit son opérateur (M-Pesa, Airtel Money, Orange Money) et son numéro ; pawaPay
lui envoie une demande de confirmation sur son téléphone (code PIN). Le paiement reste « en
attente » jusqu'à ce que pawaPay le déclare terminé.

L'état n'est jamais lu dans un message reçu : à chaque notification (callback) ou vérification,
Trasséo redemande à pawaPay l'état du dépôt (GET /v2/deposits/{id}), avec son propre jeton.
"""

import re
import uuid
from decimal import Decimal
from typing import Any

import httpx

from app.core.config import get_settings

PROVIDER = "pawapay"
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


def enabled() -> bool:
    return bool(get_settings().pawapay_api_token)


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


async def initiate(
    *, amount: Decimal, currency: str, phone: str, operator: str, reference: str
) -> str:
    """Demande le paiement sur le téléphone ; renvoie l'identifiant du dépôt."""
    provider = OPERATORS.get(operator)
    if provider is None:
        raise MobileMoneyError("Opérateur inconnu : M-Pesa, Airtel Money ou Orange Money")
    deposit_id = str(uuid.uuid4())
    body = {
        "depositId": deposit_id,
        "amount": f"{amount:.2f}".rstrip("0").rstrip("."),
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

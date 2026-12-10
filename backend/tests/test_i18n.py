"""Langues : français par défaut, anglais sur demande (en-tête Accept-Language, préférence)."""

import ast
import pathlib
import re

import pytest
from httpx import AsyncClient

from app.i18n import from_accept_language, tr, translate_message
from app.i18n.en import EN
from app.services import receipts
from tests.conftest import TEST_PASSWORD, register

EN_HEADERS = {"Accept-Language": "en-GB,en;q=0.9"}


def test_accept_language() -> None:
    assert from_accept_language(None) == "fr"
    assert from_accept_language("en-US,en;q=0.9") == "en"
    assert from_accept_language("de-DE,en;q=0.5,fr;q=0.8") == "fr"
    assert from_accept_language("de, es") == "fr"
    assert from_accept_language("en;q=0") == "fr"


def test_translate_message() -> None:
    assert translate_message("Identifiants invalides", "en") == "Invalid credentials"
    assert translate_message("Identifiants invalides", "fr") == "Identifiants invalides"
    # Message composé : reconnu grâce au modèle, valeurs traduites quand elles sont connues.
    assert translate_message("Projet introuvable", "en") == "Project not found"
    assert (
        translate_message(
            "Votre formule permet 3 projets. Passez à une formule supérieure pour "
            "en créer davantage.",
            "en",
        )
        == "Your plan allows 3 projects. Upgrade to a higher plan to create more."
    )
    assert (
        translate_message(
            "Cette fonction est disponible à partir de la formule Équipe. Changez de formule "
            "depuis la page Abonnement.",
            "en",
        )
        == "This feature is available from the Team plan. Change plans from the Subscription page."
    )
    # Inconnu : inchangé plutôt qu'à moitié traduit.
    assert translate_message("Message inconnu", "en") == "Message inconnu"


def test_tr_fills_values() -> None:
    assert tr("TdR : {title}", "fr", title="Atelier") == "TdR : Atelier"
    assert tr("TdR : {title}", "en", title="Atelier") == "ToR: Atelier"


def test_catalog_placeholders_match() -> None:
    names = re.compile(r"\{(\w+)\}")
    for source, target in EN.items():
        assert sorted(names.findall(source)) == sorted(names.findall(target)), source


# Appels qui portent un message destiné à la personne : premier argument texte (ou celui indiqué).
_MESSAGE_CALLS = {
    "HTTPException": 1,
    "not_found": 0,
    "payment_required": 0,
    "_conflict": 0,
    "_invalid": 0,
    "_require": 2,
    "_flush": 1,
    "LLMError": 0,
    "SmsError": 0,
    "ExtractionError": 0,
    "InvalidAnswers": 0,
    "RangeError": 0,
    "UnsupportedFile": 0,
}
# Erreurs techniques, jamais montrées à l'interface.
_SKIP = {"app/core/config.py", "app/core/db.py", "app/documents/storage.py"}


def _sample(node: ast.expr) -> str | None:
    """Texte du message, avec « X » à la place des valeurs d'une f-string."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "X" for v in node.values)
    return None


def test_every_error_message_is_translated() -> None:
    """Un nouveau message d'erreur en français doit avoir sa traduction dans app/i18n/en.py."""
    untranslated = []
    for path in sorted(pathlib.Path("app").rglob("*.py")):
        if str(path) in _SKIP:
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name not in _MESSAGE_CALLS:
                continue
            index = _MESSAGE_CALLS[name]
            args = list(node.args) + [k.value for k in node.keywords if k.arg == "detail"]
            if name == "HTTPException" and any(k.arg == "detail" for k in node.keywords):
                index = len(node.args)
            if index >= len(args):
                continue
            text = _sample(args[index])
            if text is None and isinstance(args[index], ast.BinOp):
                continue  # message assemblé : couvert par un modèle du catalogue
            if text and name == "not_found":
                text += " introuvable"
            if text and text not in EN and translate_message(text, "en") == text:
                untranslated.append(f"{path}:{node.lineno} {text!r}")
    assert untranslated == [], "\n".join(untranslated)


async def test_api_errors_follow_accept_language(client: AsyncClient) -> None:
    r = await client.get("/api/v1/auth/me")
    assert r.json()["detail"] == "Authentification requise"
    r = await client.get("/api/v1/auth/me", headers=EN_HEADERS)
    assert r.json()["detail"] == "Authentication required"
    r = await client.get("/api/v1/auth/me?lang=en")
    assert r.json()["detail"] == "Authentication required"
    bad = {"email": "x@example.org", "password": "mauvais"}
    r = await client.post("/api/v1/auth/login", json=bad, headers=EN_HEADERS)
    assert r.json()["detail"] == "Invalid credentials"


async def test_validation_errors_are_translated(client: AsyncClient) -> None:
    body = {"email": "a@example.org", "full_name": "A", "password": TEST_PASSWORD}
    r = await client.post("/api/v1/auth/register", json=body, headers=EN_HEADERS)
    assert r.status_code == 422
    assert r.json()["detail"][0]["msg"] == "Value error, The organisation's name is required"


async def test_language_preference(client: AsyncClient) -> None:
    ctx = await register(client, "a@example.org")
    me = (await client.get("/api/v1/auth/me", headers=ctx["headers"])).json()
    # Inscription depuis une page en français (sans en-tête) : français.
    assert me["language"] == "fr"
    r = await client.patch("/api/v1/auth/me", json={"language": "en"}, headers=ctx["headers"])
    assert r.status_code == 200 and r.json()["language"] == "en"
    r = await client.patch("/api/v1/auth/me", json={"language": "de"}, headers=ctx["headers"])
    assert r.status_code == 422
    # C11 : swahili, lingala, portugais pour l'interface ; le serveur répond en français
    # (swahili, lingala) ou en anglais (portugais).
    r = await client.patch("/api/v1/auth/me", json={"language": "sw"}, headers=ctx["headers"])
    assert r.status_code == 200 and r.json()["language"] == "sw"
    assert from_accept_language("sw-CD") == "fr" and from_accept_language("pt-AO") == "en"
    assert tr("Projet", "pt") == EN["Projet"] and tr("Projet", "ln") == "Projet"
    r = await client.patch("/api/v1/auth/me", json={"language": None}, headers=ctx["headers"])
    assert r.json()["language"] is None


async def test_register_in_english(client: AsyncClient) -> None:
    r = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "solo@example.org",
            "full_name": "Jane",
            "password": TEST_PASSWORD,
            "account_type": "individual",
            "language": "en",
        },
    )
    assert r.status_code == 201, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    assert me["language"] == "en"
    assert me["organizations"][0]["name"] == "Jane's workspace"
    org = (await client.get(f"/api/v1/orgs/{me['organizations'][0]['id']}", headers=headers)).json()
    assert org["default_language"] == "en"


async def test_reset_email_in_user_language(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import get_settings
    from app.services import mailer

    ctx = await register(client, "a@example.org")
    await client.patch("/api/v1/auth/me", json={"language": "en"}, headers=ctx["headers"])
    sent: list[tuple[str, str]] = []

    async def fake_send(to: str, subject: str, body: str, **_: object) -> bool:
        sent.append((subject, body))
        return True

    monkeypatch.setattr(mailer, "send", fake_send)
    monkeypatch.setattr(get_settings(), "smtp_host", "smtp.example.org")
    await client.post("/api/v1/auth/password/forgot", json={"email": "a@example.org"})
    subject, body = sent[0]
    assert subject.endswith(": password reset")
    assert body.startswith("Hello a,") and "token=" in body


def test_receipt_in_english() -> None:
    from datetime import UTC, datetime
    from decimal import Decimal

    from app.models import Organization, Payment, PaymentStatus

    payment = Payment(
        plan="team",
        cycle="annual",
        amount=Decimal("1234.5"),
        currency="USD",
        method="bank_transfer",
        reference="VIR-42",
        status=PaymentStatus.PAID,
        receipt_number="2026-0001",
        paid_at=datetime(2026, 12, 1, tzinfo=UTC),
        credits=0,
    )
    doc = receipts.document(payment, Organization(name="Kivu"), "en")
    assert doc.title == "Receipt 2026-0001"
    assert ("Payment method", "Bank transfer") in doc.meta
    assert "Team plan, annual billing" in doc.sections[0].content
    assert "1,234.50 USD" in doc.sections[0].content
    french = receipts.document(payment, Organization(name="Kivu"), "fr")
    assert "Formule Équipe, facturation annuelle" in french.sections[0].content
    assert "1 234,50 USD" in french.sections[0].content

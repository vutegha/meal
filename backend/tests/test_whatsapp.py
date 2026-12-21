"""WhatsApp canal par défaut : WhatsApp Cloud API de Meta, repli SMS puis e-mail."""

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select, text, update

from app.core.config import Settings, get_settings
from app.core.db import system_session
from app.models import FeedbackEntry, Notification, SmsMessage
from app.services import mailer, messaging, notifications, sms
from tests.conftest import owner_engine
from tests.test_admin import platform_admin
from tests.test_notifications import run
from tests.test_notifications import setup as notification_setup
from tests.test_sms import setup

APP_SECRET = "secret-app"


class FakeMeta:
    """Remplace les appels HTTP à la Graph API ; garde chaque requête."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.fail = False
        self.count = 0

    async def request(
        self,
        gateway: sms.MetaWhatsAppGateway,
        method: str,
        path: str,
        json: dict[str, Any] | None = None,
        **params: str,
    ) -> dict[str, Any]:
        self.calls.append({"method": method, "path": path, "json": json, "params": params})
        if self.fail:
            raise sms.SmsError("WhatsApp (Meta) a refusé la demande : test (code 131047)")
        if path.endswith("/messages"):
            self.count += 1
            return {"messages": [{"id": f"wamid.out{self.count}"}]}
        if path.endswith("/message_templates"):
            return {"data": [{"name": "suivi_retour", "language": "fr", "status": "APPROVED"}]}
        return {"display_phone_number": "+243 81 000 0000", "verified_name": "Trasséo"}

    @property
    def sent(self) -> list[dict[str, Any]]:
        return [c["json"] for c in self.calls if c["path"].endswith("/messages")]


@pytest.fixture
def meta(monkeypatch: pytest.MonkeyPatch) -> FakeMeta:
    settings = get_settings()
    monkeypatch.setattr(settings, "whatsapp_provider", "auto")
    monkeypatch.setattr(settings, "whatsapp_token", "jeton")
    monkeypatch.setattr(settings, "whatsapp_phone_number_id", "123")
    monkeypatch.setattr(settings, "whatsapp_business_account_id", "999")
    monkeypatch.setattr(settings, "whatsapp_app_secret", APP_SECRET)
    monkeypatch.setattr(settings, "whatsapp_verify_token", "verif")
    fake = FakeMeta()

    async def request(self: sms.MetaWhatsAppGateway, *args: Any, **kwargs: Any) -> Any:
        return await fake.request(self, *args, **kwargs)

    monkeypatch.setattr(sms.MetaWhatsAppGateway, "_request", request)
    return fake


def _signed(payload: dict[str, Any]) -> tuple[bytes, dict[str, str]]:
    raw = json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(APP_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    return raw, {"content-type": "application/json", "x-hub-signature-256": signature}


def _messages(*items: dict[str, Any]) -> dict[str, Any]:
    return {"entry": [{"changes": [{"value": {"messages": list(items)}}]}]}


def _statuses(*items: dict[str, Any]) -> dict[str, Any]:
    return {"entry": [{"changes": [{"value": {"statuses": list(items)}}]}]}


async def _thread(client: AsyncClient, ctx: dict[str, Any], url: str) -> list[dict[str, Any]]:
    r = await client.get(url, headers=ctx["headers"])
    assert r.status_code == 200, r.text
    return list(r.json())


def test_auto_provider_and_legacy_names(monkeypatch: pytest.MonkeyPatch) -> None:
    assert sms.whatsapp_provider(Settings()) == "simulated"
    settings = Settings(whatsapp_token="t", whatsapp_phone_number_id="1")
    assert sms.whatsapp_provider(settings) == "meta"
    # Anciens noms des variables (META_*) toujours lus ; un nom vide ne compte pas.
    monkeypatch.setenv("META_WHATSAPP_TOKEN", "ancien")
    monkeypatch.setenv("META_APP_SECRET", "s")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", " ")
    legacy = Settings()
    assert legacy.whatsapp_token == "ancien" and legacy.whatsapp_app_secret == "s"
    assert legacy.whatsapp_phone_number_id is None


async def test_template_payload() -> None:
    sent: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        sent["url"] = str(request.url)
        sent["json"] = json.loads(request.content)
        return httpx.Response(200, json={"messages": [{"id": "wamid.T"}]})

    gateway = sms.MetaWhatsAppGateway(
        "jeton", "123", transport=httpx.MockTransport(handler), api_version="v23.0"
    )
    result = await gateway.send_template("+243990000001", "suivi_retour", "fr", ["Org", "R\nET"])
    assert result.provider_message_id == "wamid.T"
    assert sent["url"] == "https://graph.facebook.com/v23.0/123/messages"
    assert sent["json"]["to"] == "243990000001"
    assert sent["json"]["template"] == {
        "name": "suivi_retour",
        "language": {"code": "fr"},
        "components": [
            {
                "type": "body",
                "parameters": [{"type": "text", "text": "Org"}, {"type": "text", "text": "R ET"}],
            }
        ],
    }

    def refused(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"message": "Template absent", "code": 132001}})

    gateway.transport = httpx.MockTransport(refused)
    with pytest.raises(sms.SmsError, match="Template absent \\(code 132001\\)"):
        await gateway.send("+243990000001", "x")


async def test_meta_webhook_messages_statuses_and_consent(
    client: AsyncClient, meta: FakeMeta
) -> None:
    ctx, base, entry = await setup(client)
    hook = "/api/v1/whatsapp/webhook"
    params = {"hub.mode": "subscribe", "hub.verify_token": "verif", "hub.challenge": "77"}
    r = await client.get(hook, params=params)
    assert r.status_code == 200 and r.text == "77"
    assert (await client.get(hook, params={**params, "hub.verify_token": "x"})).status_code == 403

    payload = _messages(
        {"from": "243830000000", "id": "wamid.in1", "type": "text", "text": {"body": "KIW Eau"}}
    )
    raw, headers = _signed(payload)
    unsigned = {"content-type": "application/json"}
    assert (await client.post(hook, content=raw, headers=unsigned)).status_code == 403
    r = await client.post(hook, content=raw, headers=headers)
    assert r.status_code == 200
    # Meta renvoie parfois la même notification : un seul message gardé.
    assert (await client.post(hook, content=raw, headers=headers)).status_code == 200

    items = (await client.get(f"{base}/feedback", headers=ctx["headers"])).json()["items"]
    created = next(e for e in items if e["description"] == "Eau")
    detail = (await client.get(f"{base}/feedback/{created['id']}", headers=ctx["headers"])).json()
    assert detail["whatsapp_consent"] == "yes"
    url = f"{base}/feedback/{created['id']}/sms"

    # Fenêtre de 24 h ouverte : réponse libre par WhatsApp, canal par défaut.
    r = await client.post(url, headers=ctx["headers"], json={"body": "Merci, nous venons."})
    assert r.status_code == 201, r.text
    reply = r.json()
    assert (reply["channel"], reply["provider"], reply["status"]) == ("whatsapp", "meta", "sent")
    assert meta.sent[-1]["type"] == "text"
    reply_id = f"wamid.out{meta.count}"

    # Accusés : remis puis lu ; un « remis » tardif ne fait pas reculer le statut.
    for status in ("delivered", "read", "delivered"):
        raw, headers = _signed(_statuses({"id": reply_id, "status": status}))
        assert (await client.post(hook, content=raw, headers=headers)).status_code == 200
    read = next(m for m in await _thread(client, ctx, url) if m["body"] == "Merci, nous venons.")
    assert read["status"] == "read" and read["status_at"]

    # Numéro chiffré en base, retrouvé par son empreinte.
    async with owner_engine.connect() as conn:
        stored = (await conn.execute(text("SELECT phone, phone_index FROM sms_messages"))).all()
    assert all(phone.startswith("enc1:") and index for phone, index in stored)

    # STOP : l'accord est retiré, la personne reçoit une confirmation, puis on passe au SMS.
    raw, headers = _signed(
        _messages(
            {"from": "243830000000", "id": "wamid.in2", "type": "text", "text": {"body": "Stop"}}
        )
    )
    assert (await client.post(hook, content=raw, headers=headers)).status_code == 200
    detail = (await client.get(f"{base}/feedback/{created['id']}", headers=ctx["headers"])).json()
    assert detail["whatsapp_consent"] == "no"
    assert "plus de messages WhatsApp" in meta.sent[-1]["text"]["body"]
    r = await client.post(url, headers=ctx["headers"], json={"body": "Autre nouvelle"})
    assert (r.json()["channel"], r.json()["provider"]) == ("sms", "simulated")

    # Échec annoncé par Meta après coup.
    raw, headers = _signed(
        _statuses(
            {
                "id": reply_id,
                "status": "failed",
                "errors": [{"code": 131026, "title": "Message undeliverable"}],
            }
        )
    )
    assert (await client.post(hook, content=raw, headers=headers)).status_code == 200
    failed = next(m for m in await _thread(client, ctx, url) if m["body"] == "Merci, nous venons.")
    assert failed["status"] == "failed" and "131026" in failed["error"]
    del entry


async def test_webhook_requires_app_secret(
    client: AsyncClient, meta: FakeMeta, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "whatsapp_app_secret", None)
    raw, headers = _signed(_messages())
    r = await client.post("/api/v1/whatsapp/webhook", content=raw, headers=headers)
    assert r.status_code == 503 and "WHATSAPP_APP_SECRET" in r.json()["detail"]


async def test_outside_window_template_then_pending(client: AsyncClient, meta: FakeMeta) -> None:
    ctx, base, entry = await setup(client)
    h = ctx["headers"]
    url = f"{base}/feedback/{entry['id']}/sms"

    # Contact saisi par l'équipe, sans accord WhatsApp : repli SMS.
    r = await client.post(url, headers=h, json={"body": "Bonjour"})
    assert (r.json()["channel"], r.json()["provider"]) == ("sms", "simulated")
    assert meta.sent == []
    # WhatsApp demandé explicitement : refus clair, rien n'est envoyé à Meta.
    r = await client.post(url, headers=h, json={"body": "Bonjour", "channel": "whatsapp"})
    assert r.json()["status"] == "failed" and "accord" in r.json()["error"]

    # Accord noté sur la fiche ; sans modèle de relance défini : toujours le SMS.
    r = await client.patch(
        f"{base}/feedback/{entry['id']}", headers=h, json={"whatsapp_consent": "yes"}
    )
    assert r.status_code == 200 and r.json()["whatsapp_consent"] == "yes"
    r = await client.post(url, headers=h, json={"body": "Bonjour"})
    assert r.json()["channel"] == "sms"

    async with system_session() as session:
        await messaging.save_settings(
            session, messaging.MessagingSettings(template_followup="suivi_retour")
        )
        await session.commit()
    r = await client.post(url, headers=h, json={"body": "Votre kit est prêt."})
    pending = r.json()
    assert (pending["channel"], pending["status"]) == ("whatsapp", "pending")
    template = meta.sent[-1]["template"]
    assert template["name"] == "suivi_retour"
    assert [p["text"] for p in template["components"][0]["parameters"]] == ["Org", "RET-0001"]
    thread = await _thread(client, ctx, url)
    assert thread[-2]["template"] == "suivi_retour" and thread[-1]["status"] == "pending"

    # La personne répond : le texte en attente part aussitôt, en message libre.
    raw, headers = _signed(
        _messages(
            {"from": "243990000001", "id": "wamid.in9", "type": "button", "button": {"text": "Oui"}}
        )
    )
    assert (
        await client.post("/api/v1/whatsapp/webhook", content=raw, headers=headers)
    ).status_code == 200
    assert meta.sent[-1] == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": "243990000001",
        "type": "text",
        "text": {"preview_url": False, "body": "Votre kit est prêt."},
    }
    thread = await _thread(client, ctx, url)
    sent = next(m for m in thread if m["body"] == "Votre kit est prêt.")
    assert sent["status"] == "sent"
    assert thread[-1]["direction"] == "inbound" or thread[-1]["body"] == "Votre kit est prêt."

    # Meta refuse : repli SMS automatique, l'échec WhatsApp reste visible.
    async with system_session() as session:
        await session.execute(
            update(SmsMessage).values(created_at=datetime.now(UTC) - timedelta(days=2))
        )
        await session.commit()
    meta.fail = True
    r = await client.post(url, headers=h, json={"body": "Rappel"})
    assert r.json()["channel"] == "sms" and r.json()["status"] == "sent"
    rappel = [m for m in await _thread(client, ctx, url) if m["body"] == "Rappel"]
    assert [(m["channel"], m["status"]) for m in rappel] == [
        ("whatsapp", "failed"),
        ("sms", "sent"),
    ]


async def test_user_phone_alerts(client: AsyncClient, meta: FakeMeta) -> None:
    ctx, base, _ = await notification_setup(client)
    h = ctx["headers"]
    r = await client.patch("/api/v1/auth/me", headers=h, json={"phone_alerts": True})
    assert r.status_code == 422
    r = await client.patch("/api/v1/auth/me", headers=h, json={"phone": "pas un numéro"})
    assert r.status_code == 422
    # Numéro congolais sans indicatif : complété ; autre numéro sans indicatif : refusé.
    r = await client.patch("/api/v1/auth/me", headers=h, json={"phone": "0992 405 948"})
    assert r.status_code == 200 and r.json()["phone"] == "+243992405948"
    r = await client.patch("/api/v1/auth/me", headers=h, json={"phone": "612345678"})
    assert r.status_code == 422 and "indicatif" in r.json()["detail"]
    r = await client.patch(
        "/api/v1/auth/me", headers=h, json={"phone": "+243 81 222 3333", "phone_alerts": True}
    )
    assert r.status_code == 200, r.text
    assert r.json()["phone"] == "+243812223333" and r.json()["phone_alerts"] is True
    async with owner_engine.connect() as conn:
        stored = await conn.scalar(text("SELECT phone FROM users WHERE phone <> ''"))
    assert stored is not None and stored.startswith("enc1:")

    async with system_session() as session:
        await messaging.save_settings(
            session, messaging.MessagingSettings(template_alert="alerte_traceo")
        )
        await session.commit()

    r = await client.post(
        f"{base}/feedback",
        headers=h,
        json={
            "received_on": str((datetime.now(UTC) - timedelta(days=20)).date()),
            "channel": "hotline",
            "category": "complaint",
            "description": "Vivres avariés",
            "contact": "+243 811 111 111",
        },
    )
    assert r.status_code == 201, r.text
    await run()
    email = AsyncMock(return_value=True)
    with patch.object(mailer, "enabled", return_value=True), patch.object(mailer, "send", email):
        async with system_session() as session:
            assert await notifications.send_alert_emails(session) == 1
            await session.commit()
    template = meta.sent[-1]["template"]
    assert template["name"] == "alerte_traceo"
    alert_text, link = (p["text"] for p in template["components"][0]["parameters"])
    assert "RET-" in alert_text and "avariés" not in alert_text and "811" not in alert_text
    assert link.endswith("/notifications")
    email.assert_not_awaited()
    async with system_session() as session:
        channels = set(await session.scalars(select(Notification.sent_channel)))
    assert "whatsapp" in channels

    # WhatsApp et SMS indisponibles : l'e-mail prend le relais.
    meta.fail = True
    async with system_session() as session:
        for n in await session.scalars(select(Notification)):
            n.emailed_at = None
        await session.commit()
    with patch.object(mailer, "enabled", return_value=True), patch.object(mailer, "send", email):
        async with system_session() as session:
            assert await notifications.send_alert_emails(session) == 1
            await session.commit()
    email.assert_awaited()

    # Nouveau numéro : l'accord est à redonner.
    r = await client.patch("/api/v1/auth/me", headers=h, json={"phone": "+243990000009"})
    assert r.json()["phone_alerts"] is False


async def test_back_office_messaging(
    client: AsyncClient, meta: FakeMeta, monkeypatch: pytest.MonkeyPatch
) -> None:
    admin = await platform_admin(client)
    h = admin["headers"]
    url = "/api/v1/admin/messaging"
    overview = (await client.get(url, headers=h)).json()
    assert overview["whatsapp"]["provider"] == "meta"
    assert overview["whatsapp"]["webhook_ready"] is True
    assert overview["whatsapp"]["webhook_url"].endswith("/api/v1/whatsapp/webhook")
    assert overview["settings"]["default_channel"] == "whatsapp"
    assert overview["meta_status_url"] == "https://metastatus.com/"
    assert "jeton" not in json.dumps(overview) and APP_SECRET not in json.dumps(overview)

    body = {**overview["settings"], "template_followup": "Mauvais Nom"}
    assert (await client.put(f"{url}/settings", headers=h, json=body)).status_code == 422
    body = {**overview["settings"], "template_followup": "suivi_retour", "default_channel": "sms"}
    r = await client.put(f"{url}/settings", headers=h, json=body)
    assert r.status_code == 200 and r.json()["default_channel"] == "sms"
    assert (await client.get(url, headers=h)).json()["settings"]["template_followup"] == (
        "suivi_retour"
    )

    check = (await client.post(f"{url}/check", headers=h)).json()
    assert check["ok"] is True and check["phone"]["verified_name"] == "Trasséo"
    assert check["templates"][0]["name"] == "suivi_retour"

    r = await client.post(
        f"{url}/test", headers=h, json={"channel": "whatsapp", "to": "+243 99 000 0001"}
    )
    assert r.json() == {"ok": True, "detail": "", "provider_message_id": "wamid.out1"}
    assert meta.sent[-1]["template"]["name"] == "hello_world"
    r = await client.post(f"{url}/test", headers=h, json={"channel": "email", "to": "a@b.org"})
    assert r.json()["ok"] is False and "SMTP_HOST" in r.json()["detail"]

    # Réservé à l'équipe de la plateforme.
    other = await setup(client)
    assert (await client.get(url, headers=other[0]["headers"])).status_code == 404

    # Canal par défaut SMS : un retour reçu par WhatsApp reçoit la réponse par SMS.
    ctx, base, entry = other
    r = await client.post(
        f"{base}/feedback/{entry['id']}/sms", headers=ctx["headers"], json={"body": "x"}
    )
    assert r.json()["channel"] == "sms"
    async with system_session() as session:
        assert (await messaging.load_settings(session)).default_channel == "sms"
        assert await session.scalar(select(FeedbackEntry.whatsapp_consent)) == ""


def test_smtp_security(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "smtp_security", "auto")
    monkeypatch.setattr(settings, "smtp_port", 465)
    assert mailer.security() == "ssl"
    monkeypatch.setattr(settings, "smtp_port", 587)
    assert mailer.security() == "starttls"
    monkeypatch.setattr(settings, "smtp_security", "none")
    assert mailer.security() == "none"
    monkeypatch.setattr(settings, "smtp_user", "compte@exemple.org")
    monkeypatch.setattr(settings, "smtp_from", "")
    assert mailer.build("a@b.org", "s", "b")["From"] == "Trasséo <compte@exemple.org>"

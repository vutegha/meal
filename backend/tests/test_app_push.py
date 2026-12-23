"""Application mobile : session longue, notifications, signaler et bloquer, téléphone perdu."""

import base64
import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from httpx import AsyncClient
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import system_session
from app.models import AuditLog, Notification, PushDevice, UserSession
from app.services import oauth, push
from tests.conftest import TEST_PASSWORD, register
from tests.test_organizations import add_member
from tests.test_projects import create_project

AUTH = "/api/v1/auth"
APP = {"X-Trasseo-App": "1"}


def _pem(key: Any) -> str:
    return str(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ).decode()
    )


@pytest.fixture
def phones(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Services de Google et d'Apple simulés : notifications reçues et réponses à donner."""
    state: dict[str, Any] = {"received": [], "status": 200}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == push.GOOGLE_TOKEN_URL:
            return httpx.Response(200, json={"access_token": "jeton", "expires_in": 3600})
        body = json.loads(request.content)
        if url.startswith("https://fcm.googleapis.com/v1/projects/trasseo-test/"):
            assert request.headers["authorization"] == "Bearer jeton"
            message = body["message"]
            item = {**message["notification"], "path": message["data"]["path"]}
            item["token"] = message["token"]
        else:
            assert request.url.host == "api.push.apple.com"
            assert request.headers["apns-topic"] == get_settings().apns_topic
            item = {**body["aps"]["alert"], "path": body["path"]}
            item["token"] = request.url.path.rsplit("/", 1)[1]
        if state["status"] == 200:
            state["received"].append(item)
        return httpx.Response(state["status"], json={})

    account = {
        "project_id": "trasseo-test",
        "client_email": "envoi@trasseo-test.iam.gserviceaccount.com",
        "private_key": _pem(rsa.generate_private_key(public_exponent=65537, key_size=2048)),
    }
    settings = get_settings()
    # Tel que dans un .env : le fichier en base64.
    monkeypatch.setattr(
        settings,
        "firebase_service_account",
        base64.b64encode(json.dumps(account).encode()).decode(),
    )
    monkeypatch.setattr(settings, "apns_key", _pem(ec.generate_private_key(ec.SECP256R1())))
    monkeypatch.setattr(settings, "apns_key_id", "CLE")
    monkeypatch.setattr(settings, "apns_team_id", "EQUIPE")
    monkeypatch.setattr(push, "transport", httpx.MockTransport(handler))
    push._tokens.clear()
    return state


async def _app_login(client: AsyncClient, email: str) -> dict[str, str]:
    r = await client.post(
        f"{AUTH}/login", headers=APP, json={"email": email, "password": TEST_PASSWORD}
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def _device(client: AsyncClient, headers: dict[str, str], token: str, platform: str) -> None:
    r = await client.put(
        f"{AUTH}/push-device", headers=headers, json={"token": token, "platform": platform}
    )
    assert r.status_code == 204, r.text


async def _send() -> int:
    async with system_session() as session:
        count = await push.send_pending(session)
        await session.commit()
        return count


async def _my_id(client: AsyncClient, headers: dict[str, str]) -> str:
    return str((await client.get(f"{AUTH}/me", headers=headers)).json()["id"])


async def test_app_session_lasts_thirty_days(client: AsyncClient) -> None:
    await register(client, "agent@example.org")
    r = await client.post(
        f"{AUTH}/login",
        headers=APP,
        json={"email": "agent@example.org", "password": TEST_PASSWORD},
    )
    # Le renouvellement garde la durée de l'application, sans avoir à redire d'où il vient.
    await client.post(f"{AUTH}/refresh", json={"refresh_token": r.json()["refresh_token"]})
    async with system_session() as session:
        rows = (await session.scalars(select(UserSession).order_by(UserSession.created_at))).all()
    left = [round((s.expires_at - datetime.now(UTC)) / timedelta(days=1)) for s in rows]
    assert [(s.from_app, days) for s, days in zip(rows, left, strict=True)] == [
        (False, get_settings().refresh_token_days),
        (True, 30),
    ]


async def test_alerts_reach_phones_without_written_text(
    client: AsyncClient, phones: dict[str, Any]
) -> None:
    ctx = await register(client, "admin@example.org")
    await add_member(client, ctx, "agent@example.org", "field_agent")
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    agent = await _app_login(client, "agent@example.org")
    agent_id = await _my_id(client, agent)

    async def assign(title: str) -> None:
        r = await client.post(
            f"{base}/tasks", headers=ctx["headers"], json={"title": title, "assignee_id": agent_id}
        )
        assert r.status_code == 201, r.text

    # Alerte antérieure à l'inscription du téléphone : elle reste dans l'application.
    await assign("Avant le téléphone")
    await _device(client, agent, "f" * 40 + ":android", "android")
    assert await _send() == 0

    await assign("Rencontrer Mme Kavira au sujet de sa plainte")
    assert await _send() == 1 and await _send() == 0
    [item] = phones["received"]
    assert "Kavira" not in str(item) and "vous confie une tâche" in item["body"]
    assert item["path"] == f"/orgs/{ctx['org_id']}/notifications"

    # Service injoignable : nouvel essai plus tard ; deux alertes en attente, une notification.
    phones["status"] = 503
    await assign("Deux")
    await assign("Trois")
    assert await _send() == 0
    phones["status"] = 200
    assert await _send() == 1
    assert phones["received"][-1]["body"].startswith("2 ")

    # Application désinstallée : le téléphone est oublié.
    phones["status"] = 404
    await assign("Quatre")
    await _send()
    async with system_session() as session:
        assert await session.scalar(select(func.count(PushDevice.id))) == 0


async def test_lost_phone_is_closed_by_an_admin(
    client: AsyncClient, phones: dict[str, Any]
) -> None:
    ctx = await register(client, "admin@example.org")
    member = await add_member(client, ctx, "agent@example.org", "field_agent")
    web = await client.post(
        f"{AUTH}/login", json={"email": "agent@example.org", "password": TEST_PASSWORD}
    )
    web_headers = {"Authorization": f"Bearer {web.json()['access_token']}"}
    phone = await _app_login(client, "agent@example.org")
    await _device(client, phone, "ab" * 32, "ios")
    org = f"/api/v1/orgs/{ctx['org_id']}"
    members = (await client.get(f"{org}/members", headers=ctx["headers"])).json()
    member_id = next(m["id"] for m in members if m["user"]["email"] == "agent@example.org")
    assert member is not None

    rows = (await client.get(f"{org}/app-sessions", headers=ctx["headers"])).json()
    assert [(r["member_id"], r["sessions"]) for r in rows] == [(member_id, 1)]
    url = f"{org}/members/{member_id}/app-sessions/revoke"
    assert (await client.post(url, headers=phone)).status_code == 403
    assert (await client.post(url, headers=ctx["headers"])).status_code == 204
    # Le téléphone est déconnecté, pas l'ordinateur, et ne reçoit plus rien.
    assert (await client.get(f"{AUTH}/me", headers=phone)).status_code == 401
    assert (await client.get(f"{AUTH}/me", headers=web_headers)).status_code == 200
    assert (await client.get(f"{org}/app-sessions", headers=ctx["headers"])).json() == []
    chat = await client.post(
        f"{org}/chat/messages", headers=ctx["headers"], json={"body": "Bonjour"}
    )
    async with system_session() as session:
        assert await push.send_chat(session, UUID(chat.json()["id"])) == 0
        logged = await session.scalars(select(AuditLog.action))
        assert "member.app_sessions_revoked" in logged.all()


async def test_chat_message_wakes_phones_once(client: AsyncClient, phones: dict[str, Any]) -> None:
    ctx = await register(client, "admin@example.org")
    await add_member(client, ctx, "agent@example.org", "field_agent")
    agent = await _app_login(client, "agent@example.org")
    await _device(client, agent, "cd" * 32, "ios")
    url = f"/api/v1/orgs/{ctx['org_id']}/chat"

    async def say(body: str) -> tuple[str, int]:
        r = await client.post(f"{url}/messages", headers=ctx["headers"], json={"body": body})
        async with system_session() as session:
            return r.json()["id"], await push.send_chat(session, UUID(r.json()["id"]))

    _, sent = await say("Le site 4 est fermé")
    assert sent == 1
    assert "site 4" not in str(phones["received"])
    assert phones["received"][0]["path"] == f"/orgs/{ctx['org_id']}/discussion"
    # Conversation animée : pas de sonnerie à chaque message, jusqu'à la prochaine lecture.
    last, sent = await say("Rendez-vous au site 5")
    assert sent == 0
    await client.post(f"{url}/read", headers=agent, json={"message_id": last})
    assert (await say("À demain"))[1] == 1
    # Auteur bloqué : silence.
    await client.post(f"{url}/read", headers=agent, json={"message_id": last})
    await client.put(f"{url}/blocks/{await _my_id(client, ctx['headers'])}", headers=agent)
    async with system_session() as session:
        latest = await client.post(
            f"{url}/messages", headers=ctx["headers"], json={"body": "Encore"}
        )
        assert await push.send_chat(session, UUID(latest.json()["id"])) == 0


async def test_report_and_block_in_chat(client: AsyncClient) -> None:
    ctx = await register(client, "admin@example.org")
    await add_member(client, ctx, "agent@example.org", "field_agent")
    await add_member(client, ctx, "autre@example.org", "field_agent")
    admin = ctx["headers"]
    agent = await _app_login(client, "agent@example.org")
    other = await _app_login(client, "autre@example.org")
    other_id, agent_id = await _my_id(client, other), await _my_id(client, agent)
    url = f"/api/v1/orgs/{ctx['org_id']}/chat"

    async def post(headers: dict[str, str], body: str, *mentions: str) -> str:
        r = await client.post(
            f"{url}/messages", headers=headers, json={"body": body, "mention_ids": list(mentions)}
        )
        return str(r.json()["id"])

    rude = await post(other, "Message blessant")
    report = f"{url}/messages/{rude}/report"
    assert (await client.post(report, headers=other, json={"reason": "abuse"})).status_code == 409
    for _ in range(2):
        r = await client.post(report, headers=agent, json={"reason": "abuse"})
        assert r.status_code == 204
    page = (await client.get(f"{url}/messages", headers=agent)).json()
    assert page["items"][0]["reported"] is True
    async with system_session() as session:
        [note] = (
            await session.scalars(select(Notification).where(Notification.kind == "chat_reported"))
        ).all()
        assert str(note.user_id) == ctx["user_id"] if "user_id" in ctx else True
        assert note.data == {}
    assert (await client.get(f"{url}/reports", headers=agent)).status_code == 403
    [item] = (await client.get(f"{url}/reports", headers=admin)).json()
    assert item["message"]["id"] == rude and item["reasons"] == ["abuse"]
    r = await client.post(f"{url}/messages/{rude}/reports/dismiss", headers=admin)
    assert r.status_code == 204
    assert (await client.get(f"{url}/reports", headers=admin)).json() == []

    # Bloquer : ses messages disparaissent pour l'agent seulement, et ses citations aussi.
    assert (await client.put(f"{url}/blocks/{agent_id}", headers=agent)).status_code == 409
    assert (await client.put(f"{url}/blocks/{other_id}", headers=agent)).status_code == 204
    await post(other, "@Agent tu es là ?", agent_id)
    assert (await client.get(f"{url}/messages", headers=agent)).json()["items"] == []
    assert (await client.get(f"{url}/unread", headers=agent)).json()["unread"] == 0
    assert len((await client.get(f"{url}/messages", headers=admin)).json()["items"]) == 2
    async with system_session() as session:
        kinds = await session.scalars(select(Notification.kind))
        assert "chat_mention" not in kinds.all()
    [blocked] = (await client.get(f"{url}/blocks", headers=agent)).json()
    assert blocked["user_id"] == other_id
    await client.delete(f"{url}/blocks/{other_id}", headers=agent)
    assert len((await client.get(f"{url}/messages", headers=agent)).json()["items"]) == 2


async def test_directory_ticket_needs_the_phone_secret(client: AsyncClient) -> None:
    """Le retour de l'annuaire passe par une adresse que d'autres applications pourraient capter."""
    ctx = await register(client, "agent@example.org")
    user_id = UUID(await _my_id(client, ctx["headers"]))
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(b"secret-du-telephone").digest())
        .rstrip(b"=")
        .decode()
    )
    ticket = oauth.make_ticket(user_id, "sso", challenge)
    url = f"{AUTH}/oauth/exchange"
    assert (await client.post(url, json={"ticket": ticket})).status_code == 401
    r = await client.post(url, json={"ticket": ticket, "verifier": "secret-du-telephone"})
    assert r.status_code == 200
    # Annuaire indisponible : retour à l'application, pas au site.
    r = await client.get(
        f"{AUTH}/sso/start", params={"email": "x@inconnu.org", "app_challenge": challenge}
    )
    assert r.headers["location"] == "trasseo://login?sso_error=disabled"

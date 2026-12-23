"""Discussion de groupe de l'organisation."""

from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID

from httpx import AsyncClient
from sqlalchemy import func, select

from app.core.db import system_session
from app.models import AuditLog, ChatMessage, Notification
from app.scripts.replay_erasures import replay
from app.services import notifications
from app.services.retention import purge
from tests.conftest import register
from tests.test_organizations import add_member, login


async def _me(client: AsyncClient, headers: dict[str, str]) -> str:
    return str((await client.get("/api/v1/auth/me", headers=headers)).json()["id"])


async def _post(
    client: AsyncClient, url: str, headers: dict[str, str], body: str, *mentions: str
) -> dict[str, Any]:
    r = await client.post(
        f"{url}/messages", headers=headers, json={"body": body, "mention_ids": list(mentions)}
    )
    assert r.status_code == 201, r.text
    return dict(r.json())


async def test_members_share_one_conversation(client: AsyncClient) -> None:
    ctx = await register(client, "admin@example.org")
    admin, url = ctx["headers"], f"/api/v1/orgs/{ctx['org_id']}/chat"
    await add_member(client, ctx, "agent@example.org", "field_agent")
    await add_member(client, ctx, "lecteur@example.org", "viewer")
    agent = await login(client, "agent@example.org")
    viewer = await login(client, "lecteur@example.org")
    agent_id = await _me(client, agent)

    async def unread(headers: dict[str, str]) -> int:
        return int((await client.get(f"{url}/unread", headers=headers)).json()["unread"])

    people = (await client.get(f"{url}/people", headers=agent)).json()
    assert len(people) == 3 and agent_id in {p["user_id"] for p in people}

    first = await _post(client, url, admin, "  Réunion à 9 h  ")
    assert first["body"] == "Réunion à 9 h"
    second = await _post(client, url, admin, "@Agent apporte les listes", agent_id)
    assert await unread(agent) == 2 and await unread(viewer) == 2 and await unread(admin) == 0

    # Le message cité ne figure pas dans la notification, qui peut partir par e-mail.
    async with system_session() as session:
        note = (await session.scalars(select(Notification))).one()
        assert str(note.user_id) == agent_id and note.kind == "chat_mention" and note.urgent
        assert "listes" not in str(note.data)
        assert "vous a cité" in notifications.render(note.kind, note.data, "fr")

    # Lire avance le repère, jamais en arrière, et marque la citation comme lue.
    r = await client.post(f"{url}/read", headers=agent, json={"message_id": second["id"]})
    assert r.status_code == 204
    await client.post(f"{url}/read", headers=agent, json={"message_id": first["id"]})
    assert await unread(agent) == 0 and await unread(viewer) == 2
    async with system_session() as session:
        assert (await session.scalars(select(Notification))).one().read_at is not None

    # Le lecteur lit sans écrire ; un message vide ou une personne étrangère sont refusés.
    page = (await client.get(f"{url}/messages", headers=viewer)).json()
    assert [m["body"] for m in page["items"]] == ["Réunion à 9 h", "@Agent apporte les listes"]
    assert page["has_more"] is False and page["retention_months"] == 12
    r = await client.post(f"{url}/messages", headers=viewer, json={"body": "x"})
    assert r.status_code == 403
    r = await client.post(f"{url}/messages", headers=agent, json={"body": "   "})
    assert r.status_code == 422
    r = await client.post(
        f"{url}/messages",
        headers=agent,
        json={"body": "x", "mention_ids": ["00000000-0000-4000-8000-000000000000"]},
    )
    assert r.status_code == 422

    # Un agent ne supprime que ses messages ; l'administrateur modère, avec trace au journal.
    mine = await _post(client, url, agent, "D'accord")
    message = f"{url}/messages"
    assert (await client.delete(f"{message}/{second['id']}", headers=agent)).status_code == 403
    assert (await client.delete(f"{message}/{second['id']}", headers=admin)).status_code == 204
    assert (await client.delete(f"{message}/{mine['id']}", headers=admin)).status_code == 204
    async with system_session() as session:
        logs = list(
            await session.scalars(select(AuditLog).where(AuditLog.action == "chat.message_deleted"))
        )
        assert len(logs) == 1 and logs[0].data == {"author_id": agent_id}
        # La citation du message supprimé disparaît avec lui.
        assert not (await session.scalars(select(Notification))).all()


async def test_pages_and_isolation(client: AsyncClient) -> None:
    ctx = await register(client, "admin@example.org")
    h, url = ctx["headers"], f"/api/v1/orgs/{ctx['org_id']}/chat/messages"
    async with system_session() as session:
        same = datetime.now(UTC) - timedelta(days=1)
        for i in range(7):
            # Deux dates seulement : l'ordre reste stable entre messages de même date.
            session.add(
                ChatMessage(
                    organization_id=UUID(ctx["org_id"]),
                    body=str(i),
                    created_at=same + timedelta(minutes=i // 4),
                )
            )
        await session.commit()
    seen: list[str] = []
    params: dict[str, Any] = {"limit": 3}
    for expected in (True, True, False):
        page = (await client.get(url, headers=h, params=params)).json()
        assert page["has_more"] is expected
        seen = [m["id"] for m in page["items"]] + seen
        params["before"] = seen[0]
    assert len(seen) == len(set(seen)) == 7

    # Une autre organisation ne lit rien, ni par la route ni par un identifiant de message.
    other = await register(client, "autre@example.org", org="Autre")
    assert (await client.get(url, headers=other["headers"])).status_code == 404
    foreign = f"/api/v1/orgs/{other['org_id']}/chat"
    assert (await client.get(f"{foreign}/messages", headers=other["headers"])).json()["items"] == []
    r = await client.post(f"{foreign}/read", headers=other["headers"], json={"message_id": seen[0]})
    assert r.status_code == 404


async def test_retention_and_personal_data(client: AsyncClient) -> None:
    ctx = await register(client, "admin@example.org")
    h, base = ctx["headers"], f"/api/v1/orgs/{ctx['org_id']}"
    recent = await _post(client, f"{base}/chat", h, "Amina Kahindo a appelé")
    async with system_session() as session:
        session.add(
            ChatMessage(
                organization_id=UUID(ctx["org_id"]),
                body="ancien",
                created_at=datetime.now(UTC) - timedelta(days=400),
            )
        )
        await session.commit()

    async def count() -> int:
        async with system_session() as session:
            return await session.scalar(select(func.count(ChatMessage.id))) or 0

    async def run_purge() -> int:
        async with system_session() as session:
            deleted = (await purge(session, date.today()))["chat_messages"]
            await session.commit()
            return int(deleted)

    # 0 : jamais ; sinon les messages plus anciens que la durée partent.
    r = await client.patch(f"{base}/privacy", headers=h, json={"chat_retention_months": 0})
    assert r.status_code == 200, r.text
    assert await run_purge() == 0
    await client.patch(f"{base}/privacy", headers=h, json={"chat_retention_months": 12})
    assert await run_purge() == 1 and await count() == 1

    found = (await client.get(f"{base}/personal-data", headers=h, params={"q": "amina"})).json()
    assert [m["id"] for m in found["chat"]] == [recent["id"]]
    r = await client.post(
        f"{base}/personal-data/erase",
        headers=h,
        json={"chat_ids": [recent["id"]], "reason": "Demande de la personne"},
    )
    assert r.json()["chat"] == 1 and await count() == 0

    # Une sauvegarde restaurée ramène le message : le registre l'efface de nouveau.
    async with system_session() as session:
        session.add(
            ChatMessage(
                id=UUID(recent["id"]), organization_id=UUID(ctx["org_id"]), body="Amina Kahindo"
            )
        )
        await session.commit()
    assert (await replay())["chat"] == 1 and await count() == 0

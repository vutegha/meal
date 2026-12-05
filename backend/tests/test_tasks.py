import io
import zipfile
from datetime import date
from unittest.mock import AsyncMock, patch

from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select

from app.core.db import system_session
from app.models import Notification
from app.services import notifications
from app.services import periodic as periodic_svc
from tests.conftest import register
from tests.test_organizations import add_member, login
from tests.test_projects import build_logframe, create_project


async def _me(client: AsyncClient, headers: dict[str, str]) -> str:
    return str((await client.get("/api/v1/auth/me", headers=headers)).json()["id"])


async def test_tasks_assigned_with_mentions_and_notified(client: AsyncClient) -> None:
    ctx = await register(client, "pm@example.org")
    h = ctx["headers"]
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    nodes = await build_logframe(client, ctx, base)
    await add_member(client, ctx, "agent@example.org", "field_agent")
    await add_member(client, ctx, "agent2@example.org", "field_agent")
    await add_member(client, ctx, "lecteur@example.org", "viewer")
    agent = await login(client, "agent@example.org")
    agent2 = await login(client, "agent2@example.org")
    viewer = await login(client, "lecteur@example.org")
    agent_id, agent2_id = await _me(client, agent), await _me(client, agent2)
    viewer_id = await _me(client, viewer)

    # Personnes que l'on peut citer : tout le monde sauf le lecteur.
    people = {p["user_id"] for p in (await client.get(f"{base}/people", headers=agent)).json()}
    assert agent_id in people and agent2_id in people and viewer_id not in people

    # Un agent confie une tâche à un collègue.
    r = await client.post(
        f"{base}/tasks",
        headers=agent,
        json={
            "title": "@Agent vérifier les listes de présence",
            "assignee_id": agent2_id,
            "due_on": "2027-01-15",
            "activity_id": nodes["activity"]["id"],
        },
    )
    assert r.status_code == 201, r.text
    task = r.json()
    assert task["assignee_id"] == agent2_id and task["can_edit"] and task["can_delete"]
    assert task["activity_label"].startswith("A1.1.1")

    # Le lecteur ne crée rien et ne reçoit rien.
    r = await client.post(f"{base}/tasks", headers=viewer, json={"title": "x"})
    assert r.status_code == 403
    r = await client.post(
        f"{base}/tasks", headers=agent, json={"title": "x", "assignee_id": viewer_id}
    )
    assert r.status_code == 422

    async with system_session() as session:
        rows = list(
            await session.scalars(select(Notification).where(Notification.kind == "task_assigned"))
        )
    assert len(rows) == 1 and str(rows[0].user_id) == agent2_id and rows[0].urgent
    text = notifications.render(rows[0].kind, rows[0].data, "fr")
    assert "vous confie la tâche" in text and "15/01/2027" in text

    # La personne désignée coche la tâche ; un autre agent ne peut pas la modifier.
    tid = task["id"]
    # Terminer demande le résultat atteint.
    r = await client.patch(f"{base}/tasks/{tid}", headers=agent2, json={"done": True})
    assert r.status_code == 422
    r = await client.post(
        f"{base}/tasks/{tid}/complete", headers=agent2, data={"result": "60 listes prêtes"}
    )
    assert r.status_code == 200 and r.json()["done_at"] and r.json()["result"] == "60 listes prêtes"
    await add_member(client, ctx, "agent3@example.org", "field_agent")
    agent3 = await login(client, "agent3@example.org")
    r = await client.patch(f"{base}/tasks/{tid}", headers=agent3, json={"done": False})
    assert r.status_code == 403
    assert (await client.delete(f"{base}/tasks/{tid}", headers=agent2)).status_code == 403

    # Commentaire d'un collègue sur la tâche : transmis à la personne désignée.
    r = await client.post(
        f"{base}/comments",
        headers=agent,
        json={"task_id": tid, "body": "Les listes sont dans le classeur bleu."},
    )
    assert r.status_code == 201, r.text
    assert r.json()["notified"] == 1
    listed = (await client.get(f"{base}/tasks", headers=h)).json()
    assert listed[0]["comments"] == 1

    # Commentaire sur une activité : à son responsable et aux personnes citées.
    activity = nodes["activity"]["id"]
    pm_id = await _me(client, h)
    r = await client.patch(
        f"{base}/logframe/nodes/{activity}", headers=h, json={"responsible_id": agent_id}
    )
    assert r.status_code == 200
    r = await client.post(
        f"{base}/comments",
        headers=agent2,
        json={"activity_id": activity, "body": "Salle réservée.", "mention_ids": [pm_id]},
    )
    assert r.status_code == 201 and r.json()["notified"] == 2
    comments = (await client.get(f"{base}/comments?activity_id={activity}", headers=viewer)).json()
    assert [c["body"] for c in comments] == ["Salle réservée."]
    assert comments[0]["can_delete"] is False
    # L'auteur ne s'envoie rien à lui-même.
    r = await client.post(
        f"{base}/comments", headers=agent, json={"activity_id": activity, "body": "Merci"}
    )
    assert r.json()["notified"] == 0
    assert (
        await client.post(f"{base}/comments", headers=viewer, json={"task_id": tid, "body": "x"})
    ).status_code == 403

    send = AsyncMock(return_value=True)
    with (
        patch("app.services.mailer.enabled", return_value=True),
        patch("app.services.mailer.send", send),
    ):
        async with system_session() as session:
            assert await notifications.send_alert_emails(session) == 3
            await session.commit()
    bodies = {call.args[0]: call.args[2] for call in send.await_args_list}
    assert "classeur bleu" in bodies["agent2@example.org"]
    assert "Salle réservée" in bodies["agent@example.org"]
    assert "a commenté l'activité A1.1.1" in bodies["pm@example.org"]

    # Suppression : l'auteur du commentaire, puis la tâche par le chef de projet.
    cid = comments[0]["id"]
    assert (await client.delete(f"{base}/comments/{cid}", headers=agent)).status_code == 403
    assert (await client.delete(f"{base}/comments/{cid}", headers=agent2)).status_code == 204
    assert (await client.delete(f"{base}/tasks/{tid}", headers=h)).status_code == 204
    assert (await client.get(f"{base}/tasks", headers=h)).json() == []


async def test_team_limits_who_can_be_assigned(client: AsyncClient) -> None:
    ctx = await register(client, "pm@example.org")
    h = ctx["headers"]
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    await add_member(client, ctx, "dans@example.org", "meal_officer")
    await add_member(client, ctx, "hors@example.org", "meal_officer")
    inside = await _me(client, await login(client, "dans@example.org"))
    outside = await _me(client, await login(client, "hors@example.org"))
    r = await client.put(f"{base}/team", headers=h, json={"user_ids": [inside]})
    assert r.status_code == 200
    people = {p["user_id"] for p in (await client.get(f"{base}/people", headers=h)).json()}
    assert people == {inside}
    r = await client.post(f"{base}/tasks", headers=h, json={"title": "t", "assignee_id": outside})
    assert r.status_code == 422
    r = await client.post(f"{base}/tasks", headers=h, json={"title": "t", "assignee_id": inside})
    assert r.status_code == 201


async def test_completed_task_feeds_the_monthly_report(client: AsyncClient) -> None:
    ctx = await register(client, "pm@example.org")
    h = ctx["headers"]
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    await add_member(client, ctx, "agent@example.org", "field_agent")
    await add_member(client, ctx, "agent2@example.org", "field_agent")
    agent = await login(client, "agent@example.org")
    agent2 = await login(client, "agent2@example.org")
    agent_id = await _me(client, agent)
    task = (
        await client.post(
            f"{base}/tasks",
            headers=h,
            json={"title": "@Agent distribuer les kits", "assignee_id": agent_id},
        )
    ).json()
    photo = io.BytesIO()
    Image.new("RGB", (64, 48), "green").save(photo, "JPEG")
    r = await client.post(
        f"{base}/tasks/{task['id']}/complete",
        headers=agent,
        data={"result": "120 kits remis à 4 écoles"},
        files=[
            ("files", ("pv.txt", b"Proces-verbal de remise\n", "text/plain")),
            ("files", ("remise.jpg", photo.getvalue(), "image/jpeg")),
        ],
    )
    assert r.status_code == 200, r.text
    done = r.json()
    assert done["done_by_name"] and [f["filename"] for f in done["files"]] == [
        "pv.txt",
        "remise.jpg",
    ]
    photo_file = next(f for f in done["files"] if f["is_photo"])
    assert photo_file["consent_given"] is False
    url = f"{base}/tasks/{task['id']}/files/{photo_file['id']}"
    # Photo sans consentement : un autre agent ne l'ouvre pas, le chef de projet si.
    assert (await client.get(url, headers=agent2)).status_code == 403
    assert (await client.get(url, headers=h)).status_code == 200
    assert (await client.get(url, headers=agent)).status_code == 200
    async with system_session() as session:
        kinds = {n.kind for n in await session.scalars(select(Notification))}
    assert "task_done" in kinds

    start = date.today().replace(day=1)
    end = periodic_svc.month_bounds(start)[1]
    r = await client.post(
        f"{base}/periodic-reports",
        headers=h,
        json={"kind": "monthly", "period_start": str(start), "period_end": str(end)},
    )
    assert r.status_code == 201, r.text
    sections = {s["key"]: s["content"] for s in r.json()["sections"]}
    assert "120 kits remis à 4 écoles" in sections["activites"]
    assert "distribuer les kits" in sections["activites"] and "@" not in sections["activites"]
    assert "pv.txt" in sections["preuves"]
    archive = await client.get(f"{base}/periodic-reports/{r.json()['id']}/evidence.zip", headers=h)
    assert archive.status_code == 200, archive.text
    with zipfile.ZipFile(io.BytesIO(archive.content)) as z:
        names = z.namelist()
        readme = z.read("LISEZ-MOI.txt").decode()
    assert any(n.startswith("Tâches/") and n.endswith("pv.txt") for n in names)
    assert "remise.jpg" in readme and not any(n.endswith("remise.jpg") for n in names)

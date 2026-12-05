from datetime import UTC, date, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.db import system_session
from app.models import Notification, TermsOfReference, TorStatus, User
from app.services import notifications
from tests.conftest import register
from tests.test_organizations import add_member, login
from tests.test_projects import build_logframe, create_project

EN = {"Accept-Language": "en"}


@pytest.fixture(autouse=True)
def _no_monthly_reports(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ces tests comptent les rappels du jour réel : la préparation des rapports mensuels
    (du 1er au 5 du mois) est testée à part, dans test_monthly_report.py."""
    monkeypatch.setattr(notifications, "MONTHLY_WINDOW_DAYS", 0)


async def setup(client: AsyncClient) -> tuple[dict[str, Any], str, dict[str, Any]]:
    ctx = await register(client, "pm@example.org")
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    return ctx, base, await build_logframe(client, ctx, base)


async def run(today: date | None = None) -> int:
    async with system_session() as session:
        created = await notifications.run_reminders(session, today)
        await session.commit()
        return created


async def test_feedback_reminders_respect_confidentiality(client: AsyncClient) -> None:
    ctx, base, _ = await setup(client)
    org = ctx["org_id"]
    await add_member(client, ctx, "meal@example.org", "meal_officer")
    meal = await login(client, "meal@example.org")
    today = date.today()

    late = await client.post(
        f"{base}/feedback",
        headers=ctx["headers"],
        json={
            "received_on": str(today - timedelta(days=20)),
            "channel": "hotline",
            "category": "complaint",
            "description": "Kits incomplets, appeler Mama Furaha au +243 990 000 000",
            "contact": "+243 990 000 000",
        },
    )
    assert late.status_code == 201, late.text
    sensitive = await client.post(
        f"{base}/feedback",
        headers=ctx["headers"],
        json={
            "received_on": str(today - timedelta(days=2)),
            "channel": "hotline",
            "category": "sexual_exploitation",
            "description": "Un distributeur a demandé des faveurs.",
        },
    )
    assert sensitive.json()["sensitive"] is True

    assert await run() == 3  # en retard : responsable + chargé MEAL ; sensible : responsable
    assert await run() == 0  # pas de doublon

    page = (await client.get(f"/api/v1/orgs/{org}/notifications", headers=ctx["headers"])).json()
    assert page["unread"] == 2 and page["total"] == 2
    # Alerte (délai dépassé) en tête, avec l'onglet où agir.
    first = page["items"][0]
    assert first["kind"] == "feedback_overdue" and first["urgent"] is True
    assert first["tab"] == "feedback" and first["project_code"] == "P1"
    assert first["text"].startswith("P1 : le retour RET-0001 a dépassé son délai")
    # Jamais le texte du retour ni le contact.
    assert all("Furaha" not in n["text"] and "990" not in n["text"] for n in page["items"])

    # Le chargé MEAL ne reçoit rien sur le retour sensible.
    page = (await client.get(f"/api/v1/orgs/{org}/notifications", headers=meal)).json()
    assert [n["kind"] for n in page["items"]] == ["feedback_overdue"]

    english = (await client.get(f"/api/v1/orgs/{org}/notifications", headers=meal | EN)).json()
    assert "is past its response deadline" in english["items"][0]["text"]


async def test_activity_indicator_and_review_reminders(client: AsyncClient) -> None:
    ctx, base, nodes = await setup(client)
    h = ctx["headers"]
    org = ctx["org_id"]
    today = date.today()
    activity = nodes["activity"]
    # Commence dans 3 jours, sans TdR approuvé.
    r = await client.patch(
        f"{base}/logframe/nodes/{activity['id']}",
        headers=h,
        json={
            "planned_start": str(today + timedelta(days=3)),
            "planned_end": str(today + timedelta(days=40)),
        },
    )
    assert r.status_code == 200, r.text
    # Une autre activité terminée hier, sans exécution.
    r = await client.post(
        f"{base}/logframe/nodes",
        headers=h,
        json={
            "level": "activity",
            "parent_id": nodes["output"]["id"],
            "code": "A1.1.2",
            "title": "Distribuer des kits",
            "planned_start": str(today - timedelta(days=30)),
            "planned_end": str(today - timedelta(days=1)),
        },
    )
    assert r.status_code == 201, r.text
    # Valeur attendue pour une période terminée la semaine dernière.
    r = await client.post(
        f"{base}/indicators",
        headers=h,
        json={
            "node_id": nodes["output"]["id"],
            "code": "I1",
            "name": "Membres formés",
            "period_targets": [
                {
                    "period_start": str(today - timedelta(days=60)),
                    "period_end": str(today - timedelta(days=7)),
                    "target": 100,
                }
            ],
        },
    )
    assert r.status_code == 201, r.text
    indicator = r.json()

    await run()
    page = (await client.get(f"/api/v1/orgs/{org}/notifications", headers=h)).json()
    kinds = {n["kind"]: n for n in page["items"]}
    assert set(kinds) >= {
        "activity_without_tor",
        "activity_upcoming",
        "activity_overdue",
        "indicator_value_due",
    }
    assert "activity_without_execution" not in kinds
    assert "A1.1.1 Former 30 AVEC" in kinds["activity_without_tor"]["text"]
    assert kinds["activity_overdue"]["tab"] == "schedule"
    assert kinds["activity_overdue"]["urgent"] is True
    assert kinds["indicator_value_due"]["entity_id"] == indicator["id"]

    # Une valeur saisie pour la période : plus de rappel pour la période suivante non plus.
    r = await client.post(
        f"{base}/indicators/{indicator['id']}/values",
        headers=h,
        json={
            "period_start": str(today - timedelta(days=60)),
            "period_end": str(today - timedelta(days=7)),
            "value": 80,
        },
    )
    assert r.status_code == 201, r.text

    # TdR soumis il y a 5 jours par un chargé MEAL : le responsable doit valider.
    await add_member(client, ctx, "meal@example.org", "meal_officer")
    async with system_session() as session:
        meal_id = await session.scalar(select(User.id).where(User.email == "meal@example.org"))
        session.add(
            TermsOfReference(
                organization_id=UUID(org),
                project_id=UUID(base.rsplit("/", 1)[1]),
                activity_id=UUID(activity["id"]),
                title="TdR formation AVEC",
                status=TorStatus.SUBMITTED,
                submitted_by=meal_id,
                submitted_at=datetime.now(UTC) - timedelta(days=5),
            )
        )
        await session.commit()
    await run()
    page = (await client.get(f"/api/v1/orgs/{org}/notifications", headers=h)).json()
    review = [n for n in page["items"] if n["kind"] == "tor_review_pending"]
    assert len(review) == 1 and "« TdR formation AVEC »" in review[0]["text"]
    # Le TdR soumis n'est pas approuvé : l'activité reste signalée, une seule fois.
    assert sum(n["kind"] == "activity_without_tor" for n in page["items"]) == 1


async def test_quarterly_report_reminder() -> None:
    assert notifications.previous_quarter(date(2026, 10, 8)) == (
        date(2026, 7, 1),
        date(2026, 9, 30),
    )
    assert notifications.previous_quarter(date(2026, 1, 3)) == (
        date(2025, 10, 1),
        date(2025, 12, 31),
    )


async def test_periodic_report_due(client: AsyncClient) -> None:
    ctx, base, _ = await setup(client)
    created = await run(date(2026, 10, 8))
    assert created >= 1
    page = (
        await client.get(f"/api/v1/orgs/{ctx['org_id']}/notifications", headers=ctx["headers"])
    ).json()
    due = [n for n in page["items"] if n["kind"] == "periodic_report_due"]
    assert due and "01/07/2026" in due[0]["text"] and "30/09/2026" in due[0]["text"]


async def test_read_and_isolation(client: AsyncClient) -> None:
    ctx, base, _ = await setup(client)
    other = await register(client, "autre@example.org", org="Autre")
    org = ctx["org_id"]
    await client.post(
        f"{base}/feedback",
        headers=ctx["headers"],
        json={
            "received_on": str(date.today() - timedelta(days=20)),
            "channel": "hotline",
            "category": "complaint",
            "description": "Retard",
        },
    )
    # Lancé à la main par l'administrateur.
    r = await client.post(f"/api/v1/orgs/{org}/notifications/run", headers=ctx["headers"])
    assert r.status_code == 200 and r.json()["created"] == 1
    url = f"/api/v1/orgs/{org}/notifications"
    item = (await client.get(url, headers=ctx["headers"])).json()["items"][0]

    # Une autre organisation ne voit ni ne lit rien.
    assert (await client.get(url, headers=other["headers"])).status_code == 404
    r = await client.post(
        f"/api/v1/orgs/{other['org_id']}/notifications/{item['id']}/read",
        headers=other["headers"],
    )
    assert r.status_code == 404

    r = await client.post(f"{url}/{item['id']}/read", headers=ctx["headers"])
    assert r.status_code == 204
    assert (await client.get(f"{url}/count", headers=ctx["headers"])).json() == {"unread": 0}
    unread = (await client.get(f"{url}?unread=true", headers=ctx["headers"])).json()
    assert unread["items"] == []
    assert (await client.post(f"{url}/read-all", headers=ctx["headers"])).status_code == 204


async def test_email_alerts_and_digest(client: AsyncClient) -> None:
    ctx, base, _ = await setup(client)
    await client.post(
        f"{base}/feedback",
        headers=ctx["headers"],
        json={
            "received_on": str(date.today() - timedelta(days=20)),
            "channel": "hotline",
            "category": "complaint",
            "description": "Les vivres sont avariés, appeler le +243 811 111 111",
            "contact": "+243 811 111 111",
        },
    )
    await run()
    send = AsyncMock(return_value=True)
    with (
        patch("app.services.mailer.enabled", return_value=True),
        patch("app.services.mailer.send", send),
    ):
        async with system_session() as session:
            assert await notifications.send_alert_emails(session) == 1
            await session.commit()
            # Déjà envoyée : pas de second e-mail.
            assert await notifications.send_alert_emails(session) == 0
            assert await notifications.send_weekly_digest(session) == 1
    to, subject, body = send.await_args_list[0].args
    assert to == "pm@example.org" and "alerte" in subject
    assert "RET-0001" in body and "811" not in body and "avariés" not in body

    # Préférence : plus d'e-mails.
    r = await client.patch(
        "/api/v1/auth/me",
        headers=ctx["headers"],
        json={"email_alerts": False, "email_digest": False},
    )
    assert r.json()["email_alerts"] is False and r.json()["email_digest"] is False
    async with system_session() as session:
        for n in await session.scalars(select(Notification)):
            n.emailed_at = None
        await session.commit()
    with (
        patch("app.services.mailer.enabled", return_value=True),
        patch("app.services.mailer.send", send),
    ):
        async with system_session() as session:
            assert await notifications.send_alert_emails(session) == 0
            assert await notifications.send_weekly_digest(session) == 0


async def test_tasks_go_to_their_responsible_and_escalate(client: AsyncClient) -> None:
    ctx, base, nodes = await setup(client)
    h = ctx["headers"]
    org = ctx["org_id"]
    today = date.today()
    await add_member(client, ctx, "agent@example.org", "field_agent")
    await add_member(client, ctx, "pm2@example.org", "project_manager")
    agent = await login(client, "agent@example.org")
    pm2 = await login(client, "pm2@example.org")
    me = (await client.get("/api/v1/auth/me", headers=agent)).json()["id"]

    # Équipe du projet : le créateur et l'agent ; pm2 n'en fait pas partie.
    team = (await client.get(f"{base}/team", headers=h)).json()
    assert team["defined"] is False and len(team["members"]) == 3
    owner = next(m["user_id"] for m in team["members"] if m["role"] == "admin")
    r = await client.put(f"{base}/team", headers=h, json={"user_ids": [owner, me]})
    assert r.status_code == 200, r.text
    assert r.json()["defined"] is True
    assert (
        await client.put(f"{base}/team", headers=agent, json={"user_ids": []})
    ).status_code == 403

    # Activité confiée à l'agent, qui commence dans 2 jours ; une autre en retard de 10 jours.
    activity = nodes["activity"]
    r = await client.patch(
        f"{base}/logframe/nodes/{activity['id']}",
        headers=h,
        json={
            "responsible_id": me,
            "planned_start": str(today + timedelta(days=2)),
            "planned_end": str(today + timedelta(days=20)),
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["responsible_id"] == me and r.json()["status"] == "todo"
    r = await client.post(
        f"{base}/logframe/nodes",
        headers=h,
        json={
            "level": "activity",
            "parent_id": nodes["output"]["id"],
            "code": "A1.1.2",
            "title": "Distribuer des kits",
            "responsible_id": me,
            "planned_start": str(today - timedelta(days=40)),
            "planned_end": str(today - timedelta(days=10)),
        },
    )
    assert r.status_code == 201, r.text
    late = r.json()
    # Un résultat n'a pas de responsable.
    r = await client.patch(
        f"{base}/logframe/nodes/{nodes['output']['id']}", headers=h, json={"responsible_id": me}
    )
    assert r.status_code == 422

    await run()
    mine = (await client.get(f"/api/v1/orgs/{org}/notifications", headers=agent)).json()
    kinds = sorted(n["kind"] for n in mine["items"])
    # Chaque désignation est annoncée à la personne, puis viennent les rappels.
    assert kinds == [
        "activity_assigned",
        "activity_assigned",
        "activity_overdue",
        "activity_upcoming",
    ]
    upcoming = next(n for n in mine["items"] if n["kind"] == "activity_upcoming")
    assert upcoming["text"].startswith("P1 : votre activité A1.1.1 Former 30 AVEC commence le")
    # Le chef de projet de l'équipe est prévenu du retard d'une semaine, pas pm2 (hors équipe).
    lead = (await client.get(f"/api/v1/orgs/{org}/notifications", headers=h)).json()
    escalated = [n for n in lead["items"] if n["kind"] == "activity_overdue_escalated"]
    assert len(escalated) == 1 and "confiée à" in escalated[0]["text"]
    assert "activity_upcoming" not in {n["kind"] for n in lead["items"]}
    other = (await client.get(f"/api/v1/orgs/{org}/notifications", headers=pm2)).json()
    assert not any(n["kind"].startswith("activity_") for n in other["items"])

    # L'agent marque l'activité terminée : plus de relance.
    r = await client.patch(
        f"{base}/activities/{late['id']}/progress", headers=agent, json={"status": "done"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "done" and r.json()["actual_end"] == str(today)
    # Il ne peut pas changer l'état d'une activité qui ne lui est pas confiée.
    r = await client.post(
        f"{base}/logframe/nodes",
        headers=h,
        json={"level": "activity", "parent_id": nodes["output"]["id"], "title": "Suivi"},
    )
    r = await client.patch(
        f"{base}/activities/{r.json()['id']}/progress", headers=agent, json={"status": "done"}
    )
    assert r.status_code == 403
    async with system_session() as session:
        await session.execute(
            Notification.__table__.delete().where(Notification.entity_id == UUID(late["id"]))
        )
        await session.commit()
    await run()
    mine = (await client.get(f"/api/v1/orgs/{org}/notifications", headers=agent)).json()
    # Une activité terminée n'est plus rappelée (reste l'annonce de l'autre désignation).
    assert sorted(n["kind"] for n in mine["items"]) == ["activity_assigned", "activity_upcoming"]

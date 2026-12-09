"""Lot 3 de l'évaluation MEAL : revue technique, envoi au bailleur, calendrier des échéances."""

from datetime import date

from httpx import AsyncClient

from app.core.db import system_session
from app.services import notifications
from tests.fake_llm import FakeLLM
from tests.test_organizations import add_member, login
from tests.test_reports import prepare
from tests.test_tor import fake_llm  # noqa: F401

__all__ = ["fake_llm"]

QUARTER = {"kind": "quarterly", "period_start": "2026-01-01", "period_end": "2026-03-31"}


async def test_review_send_and_donor_feedback(client: AsyncClient, fake_llm: FakeLLM) -> None:
    ctx, base, _, _ = await prepare(client)
    h, org = ctx["headers"], ctx["org_id"]
    await add_member(client, ctx, "meal@example.org", "meal_officer")
    await add_member(client, ctx, "meal2@example.org", "meal_officer")
    meal, meal2 = await login(client, "meal@example.org"), await login(client, "meal2@example.org")
    r = await client.patch(
        f"/api/v1/orgs/{org}/settings", headers=h, json={"report_review_required": True}
    )
    assert r.json()["report_review_required"] is True

    report = (await client.post(f"{base}/periodic-reports", headers=meal, json=QUARTER)).json()
    url = f"{base}/periodic-reports/{report['id']}"
    # Pas de revue d'un brouillon, pas d'envoi avant approbation.
    assert (await client.post(f"{url}/check", headers=meal2)).status_code == 409
    assert (await client.post(f"{url}/send", headers=h, json={})).status_code == 409
    assert (await client.post(f"{url}/submit", headers=meal)).status_code == 200
    # Revue obligatoire : l'approbation attend le chargé MEAL.
    r = await client.post(f"{url}/approve", headers=h, json={})
    assert r.status_code == 409 and "revue technique" in r.json()["detail"]
    # Le chef de projet ne fait pas la revue technique, ni l'auteur du rapport.
    await add_member(client, ctx, "pm7@example.org", "project_manager")
    pm = await login(client, "pm7@example.org")
    assert (await client.post(f"{url}/check", headers=pm)).status_code == 403
    assert (await client.post(f"{url}/check", headers=meal)).status_code == 403
    r = await client.post(f"{url}/check", headers=meal2)
    assert r.status_code == 200 and r.json()["reviewed_at"]
    r = await client.post(f"{url}/approve", headers=h, json={})
    assert r.status_code == 200 and r.json()["status"] == "approved"

    # Le chargé MEAL ne peut pas enregistrer l'envoi ; le chef de projet, oui.
    send = {"to": "Bailleur X (programme@bailleur.org)", "note": "Envoyé par e-mail"}
    assert (await client.post(f"{url}/send", headers=meal, json=send)).status_code == 403
    r = await client.post(f"{url}/feedback", headers=h, json={"comment": "trop tôt"})
    assert r.status_code == 409
    r = await client.post(f"{url}/send", headers=h, json=send)
    body = r.json()
    assert r.status_code == 200 and body["sent_at"] and body["sent_version"] == body["version"]
    assert body["sent_to"].startswith("Bailleur X")
    r = await client.post(f"{url}/feedback", headers=meal, json={"comment": "Préciser l'IR2"})
    assert r.status_code == 200 and r.json()["donor_feedback"] == "Préciser l'IR2"
    summary = (await client.get(f"{base}/periodic-reports", headers=h)).json()[0]
    assert summary["reviewed_at"] and summary["sent_at"]

    # Rouvrir pour corriger : la revue et l'envoi sont à refaire, le retour reste.
    r = await client.post(f"{url}/reopen", headers=h, json={})
    body = r.json()
    assert body["status"] == "draft" and body["reviewed_at"] is None and body["sent_at"] is None
    assert body["donor_feedback"] == "Préciser l'IR2"
    audit = (await client.get(f"/api/v1/orgs/{org}/audit", headers=h)).json()
    items = audit["items"] if isinstance(audit, dict) else audit
    actions = {e["action"] for e in items}
    assert {"periodic.checked", "periodic.sent", "periodic.feedback"} <= actions


async def test_reporting_calendar_and_deadline_reminders(
    client: AsyncClient, fake_llm: FakeLLM
) -> None:
    ctx, base, _, _ = await prepare(client)
    h, org = ctx["headers"], ctx["org_id"]
    schedule = [
        {**QUARTER, "due_date": "2026-04-30", "label": "T1"},
        {
            "kind": "quarterly",
            "period_start": "2026-04-01",
            "period_end": "2026-06-30",
            "due_date": "2026-07-31",
        },
    ]
    r = await client.put(f"{base}/reporting-schedule", headers=h, json=schedule[::-1])
    assert r.status_code == 200, r.text
    assert [d["due_date"] for d in r.json()["reporting_schedule"]] == ["2026-04-30", "2026-07-31"]
    bad = [{**QUARTER, "due_date": "2025-12-01"}]
    assert (await client.put(f"{base}/reporting-schedule", headers=h, json=bad)).status_code == 422
    twice = [schedule[0], schedule[0]]
    r = await client.put(f"{base}/reporting-schedule", headers=h, json=twice)
    assert r.status_code == 422

    async def run(today: date) -> None:
        async with system_session() as session:
            await notifications.run_reminders(session, today)
            await session.commit()

    async def kinds() -> list[str]:
        page = (await client.get(f"/api/v1/orgs/{org}/notifications", headers=h)).json()
        return [n["kind"] for n in page["items"]]

    # À J-14 : brouillon préparé et rappel.
    await run(date(2026, 4, 16))
    reports = (await client.get(f"{base}/periodic-reports", headers=h)).json()
    quarterly = [r for r in reports if r["kind"] == "quarterly"]
    assert [(r["period_start"], r["period_end"]) for r in quarterly] == [
        ("2026-01-01", "2026-03-31")
    ]
    page = (await client.get(f"/api/v1/orgs/{org}/notifications", headers=h)).json()
    due = [n for n in page["items"] if n["kind"] == "donor_report_due"]
    assert len(due) == 1 and "30/04/2026" in due[0]["text"] and "T1" in due[0]["text"]
    # Le lendemain : ni second brouillon ni second rappel.
    await run(date(2026, 4, 17))
    assert (await kinds()).count("donor_report_due") == 1
    # En retard : signalé tant que rien n'est envoyé.
    await run(date(2026, 5, 1))
    assert "donor_report_overdue" in await kinds()

    # Une fois envoyé, plus aucun rappel pour cette échéance.
    url = f"{base}/periodic-reports/{quarterly[0]['id']}"
    await client.post(f"{url}/submit", headers=h)
    await client.post(f"{url}/approve", headers=h, json={})
    assert (await client.post(f"{url}/send", headers=h, json={})).status_code == 200
    await run(date(2026, 5, 7))
    assert (await kinds()).count("donor_report_overdue") == 1

    en = await client.get(
        f"/api/v1/orgs/{org}/notifications", headers={**h, "Accept-Language": "en"}
    )
    texts = [n["text"] for n in en.json()["items"] if n["kind"] == "donor_report_overdue"]
    assert "days late" in texts[0]

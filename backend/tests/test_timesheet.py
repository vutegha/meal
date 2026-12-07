import io
from datetime import UTC, date, datetime, timedelta

from httpx import AsyncClient
from openpyxl import load_workbook
from sqlalchemy import select, update

from app.core.db import system_session
from app.models import AuditLog, ProjectTask
from app.services import timesheet
from tests.conftest import register
from tests.test_organizations import add_member, login
from tests.test_projects import build_logframe, create_project

EN = {"Accept-Language": "en"}


def test_working_days_and_month() -> None:
    # Du lundi 2 au vendredi 13 novembre 2026 : 10 jours ouvrés.
    assert timesheet.working_days(date(2026, 11, 2), date(2026, 11, 13)) == 10
    # Commencée et terminée le même samedi : au moins un jour.
    assert timesheet.working_days(date(2026, 11, 7), date(2026, 11, 7)) == 1
    assert timesheet.working_days(None, date(2026, 11, 10)) == 1
    assert timesheet.working_days(date(2026, 11, 2), None) is None
    assert timesheet.month_bounds("2026-02") == (date(2026, 2, 1), date(2026, 2, 28))
    assert timesheet.month_working_days(*timesheet.month_bounds("2026-11")) == 21
    assert timesheet.previous_month(date(2026, 1, 5)) == "2025-12"


async def _me(client: AsyncClient, headers: dict[str, str]) -> str:
    return str((await client.get("/api/v1/auth/me", headers=headers)).json()["id"])


async def test_monthly_timesheet_per_agent(client: AsyncClient) -> None:
    ctx = await register(client, "admin@example.org")
    h, org = ctx["headers"], ctx["org_id"]
    pid = await create_project(client, ctx)
    base = f"/api/v1/orgs/{org}/projects/{pid}"
    nodes = await build_logframe(client, ctx, base)
    await add_member(client, ctx, "agent@example.org", "field_agent")
    await add_member(client, ctx, "agent2@example.org", "field_agent")
    agent = await login(client, "agent@example.org")
    agent2 = await login(client, "agent2@example.org")
    agent_id = await _me(client, agent)
    today = date.today()
    month = f"{today.year:04d}-{today.month:02d}"
    url = f"/api/v1/orgs/{org}/timesheets"

    # Deux tâches confiées à l'agent : l'une avec ses heures, l'autre sans.
    ids = []
    for title in ("Vérifier les listes de présence", "Saisir les fiches"):
        r = await client.post(
            f"{base}/tasks",
            headers=h,
            json={"title": title, "assignee_id": agent_id, "activity_id": nodes["activity"]["id"]},
        )
        assert r.status_code == 201, r.text
        assert r.json()["assigned_at"] is not None
        ids.append(r.json()["id"])
    r = await client.post(
        f"{base}/tasks/{ids[0]}/complete",
        headers=agent,
        data={"result": "60 listes vérifiées", "hours_spent": "6.5"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["hours_spent"] == 6.5
    r = await client.post(
        f"{base}/tasks/{ids[1]}/complete", headers=agent, data={"result": "Fiches saisies"}
    )
    assert r.status_code == 200 and r.json()["hours_spent"] is None
    # Heures hors limites refusées.
    r = await client.patch(f"{base}/tasks/{ids[1]}", headers=agent, json={"hours_spent": 5000})
    assert r.status_code == 422
    # La première tâche avait été confiée plus tôt dans le mois.
    async with system_session() as session:
        await session.execute(
            update(ProjectTask)
            .where(ProjectTask.title.like("Vérifier%"))
            .values(assigned_at=datetime.combine(today.replace(day=1), datetime.min.time(), UTC))
        )
        await session.commit()

    # Une activité du chronogramme, démarrée puis terminée par l'agent avec ses heures.
    act = nodes["activity"]["id"]
    r = await client.patch(
        f"{base}/logframe/nodes/{act}",
        headers=h,
        json={
            "responsible_id": agent_id,
            "planned_start": str(today.replace(day=1)),
            "planned_end": str(today + timedelta(days=30)),
        },
    )
    assert r.status_code == 200, r.text
    r = await client.patch(
        f"{base}/activities/{act}/progress", headers=agent, json={"status": "in_progress"}
    )
    assert r.status_code == 200 and r.json()["actual_start"] == str(today)
    r = await client.patch(
        f"{base}/activities/{act}/progress",
        headers=agent,
        json={"status": "done", "hours_spent": 12},
    )
    assert r.status_code == 200, r.text
    assert r.json()["hours_spent"] == 12 and r.json()["actual_end"] == str(today)

    # Une tâche encore ouverte.
    r = await client.post(
        f"{base}/tasks", headers=h, json={"title": "Rapport de mission", "assignee_id": agent_id}
    )
    assert r.status_code == 201

    # L'agent ne voit que son timesheet.
    mine = (await client.get(url, headers=agent, params={"month": month})).json()
    assert [s["user_id"] for s in mine["sheets"]] == [agent_id]
    assert [p["user_id"] for p in mine["people"]] == [agent_id]
    sheet = mine["sheets"][0]
    assert len(sheet["closed"]) == 3
    assert sheet["hours_declared"] == 18.5 and sheet["missing_hours"] == 1
    kinds = sorted(e["kind"] for e in sheet["closed"])
    assert kinds == ["activity", "task", "task"]
    first = next(e for e in sheet["closed"] if e["title"].startswith("Vérifier"))
    assert first["result"] == "60 listes vérifiées" and first["hours"] == 6.5
    assert first["working_days"] == timesheet.working_days(today.replace(day=1), today)
    assert first["activity_label"].startswith("A1.1.1")
    assert [e["title"] for e in sheet["still_open"]] == ["Rapport de mission"]

    # Un autre agent ne voit pas celui de son collègue, même en le demandant.
    other = (
        await client.get(url, headers=agent2, params={"month": month, "user_id": agent_id})
    ).json()
    assert other["sheets"] == []

    # L'administrateur voit tout le monde ; la consultation est tracée.
    everyone = (await client.get(url, headers=h, params={"month": month})).json()
    assert len(everyone["sheets"]) == 3
    async with system_session() as session:
        logged = list(
            await session.scalars(select(AuditLog).where(AuditLog.action == "timesheet.viewed"))
        )
    assert len(logged) == 1

    # Filtre par projet : seules les personnes qui y ont travaillé.
    by_project = (
        await client.get(url, headers=h, params={"month": month, "project_id": pid})
    ).json()
    assert [s["user_id"] for s in by_project["sheets"]] == [agent_id]

    # Mois écoulé : rien de terminé.
    previous = timesheet.previous_month(today)
    r = await client.get(url, headers=agent, params={"month": previous})
    assert r.json()["sheets"][0]["closed"] == []
    assert (await client.get(url, headers=agent, params={"month": "2026-13"})).status_code == 422

    # Exports Excel et PDF, en français et en anglais.
    r = await client.get(
        f"{url}/export", headers=h, params={"month": month, "user_id": agent_id, "format": "xlsx"}
    )
    assert r.status_code == 200, r.text
    assert r.headers["content-disposition"].startswith(f'attachment; filename="timesheet-{month}-')
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames[0] == "Synthèse" and len(wb.sheetnames) == 2
    values = [c for row in wb.worksheets[1].iter_rows(values_only=True) for c in row if c]
    assert "60 listes vérifiées" in values and "Visa du superviseur" in values
    assert "non déclarées" in values
    r = await client.get(
        f"{url}/export",
        headers={**h, **EN},
        params={"month": month, "format": "xlsx", "project_id": pid},
    )
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames[0] == "Summary"
    r = await client.get(f"{url}/export", headers=agent, params={"month": month, "format": "pdf"})
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    r = await client.get(
        f"{url}/export", headers={**agent, **EN}, params={"month": month, "format": "pdf"}
    )
    assert r.status_code == 200 and r.content.startswith(b"%PDF")


async def test_project_manager_sees_only_team_projects(client: AsyncClient) -> None:
    ctx = await register(client, "admin@example.org")
    h, org = ctx["headers"], ctx["org_id"]
    p1 = await create_project(client, ctx, code="P1")
    p2 = await create_project(client, ctx, code="P2")
    await add_member(client, ctx, "pm@example.org", "project_manager")
    await add_member(client, ctx, "agent@example.org", "field_agent")
    pm = await login(client, "pm@example.org")
    agent = await login(client, "agent@example.org")
    pm_id, agent_id = await _me(client, pm), await _me(client, agent)
    # Le chef de projet et l'agent forment l'équipe de P1 ; P2 a une équipe sans le chef.
    admin_id = await _me(client, h)
    for pid, members in ((p1, [pm_id, agent_id]), (p2, [agent_id, admin_id])):
        r = await client.put(
            f"/api/v1/orgs/{org}/projects/{pid}/team", headers=h, json={"user_ids": members}
        )
        assert r.status_code == 200, r.text
    for pid, title in ((p1, "Tâche P1"), (p2, "Tâche P2")):
        base = f"/api/v1/orgs/{org}/projects/{pid}"
        r = await client.post(
            f"{base}/tasks", headers=h, json={"title": title, "assignee_id": agent_id}
        )
        tid = r.json()["id"]
        r = await client.post(
            f"{base}/tasks/{tid}/complete", headers=agent, data={"result": "Fait"}
        )
        assert r.status_code == 200, r.text
    today = date.today()
    month = f"{today.year:04d}-{today.month:02d}"
    url = f"/api/v1/orgs/{org}/timesheets"

    seen = (await client.get(url, headers=pm, params={"month": month})).json()
    agent_sheet = next(s for s in seen["sheets"] if s["user_id"] == agent_id)
    assert [e["title"] for e in agent_sheet["closed"]] == ["Tâche P1"]
    # L'agent voit tout son travail.
    own = (await client.get(url, headers=agent, params={"month": month})).json()
    assert sorted(e["title"] for e in own["sheets"][0]["closed"]) == ["Tâche P1", "Tâche P2"]


def _png(color: str) -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (120, 60), color).save(buffer, format="PNG")
    return buffer.getvalue()


async def test_pdf_header_logos_and_signature(client: AsyncClient) -> None:
    import pymupdf

    ctx = await register(client, "admin@example.org", org="ONG Kivu Espoir")
    h, org = ctx["headers"], ctx["org_id"]
    pid = await create_project(client, ctx)
    base = f"/api/v1/orgs/{org}/projects/{pid}"
    await add_member(client, ctx, "agent@example.org", "field_agent")
    agent = await login(client, "agent@example.org")
    agent_id = await _me(client, agent)

    # Logos du bailleur et d'un partenaire : ajoutés par un planificateur, pas par l'agent.
    r = await client.post(
        f"{base}/logos",
        headers=agent,
        data={"name": "Bailleur", "kind": "donor"},
        files={"file": ("b.png", _png("red"), "image/png")},
    )
    assert r.status_code == 403
    for name, kind, color in (("Fonds Enfance", "donor", "red"), ("Partenaire", "partner", "blue")):
        r = await client.post(
            f"{base}/logos",
            headers=h,
            data={"name": name, "kind": kind},
            files={"file": (f"{name}.png", _png(color), "image/png")},
        )
        assert r.status_code == 201, r.text
    r = await client.post(
        f"{base}/logos",
        headers=h,
        data={"name": "X", "kind": "autre"},
        files={"file": ("x.png", _png("green"), "image/png")},
    )
    assert r.status_code == 422
    logos = (await client.get(f"{base}/logos", headers=agent)).json()
    assert [logo["kind"] for logo in logos] == ["donor", "partner"]
    r = await client.get(f"{base}/logos/{logos[0]['id']}", headers=agent)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"

    r = await client.post(
        f"{base}/tasks", headers=h, json={"title": "Former", "assignee_id": agent_id}
    )
    tid = r.json()["id"]
    await client.post(
        f"{base}/tasks/{tid}/complete", headers=agent, data={"result": "Fait", "hours_spent": "3"}
    )
    today = date.today()
    month = f"{today.year:04d}-{today.month:02d}"
    r = await client.get(
        f"/api/v1/orgs/{org}/timesheets/export",
        headers=h,
        params={"month": month, "format": "pdf", "project_id": pid},
    )
    assert r.status_code == 200
    pdf = pymupdf.open(stream=r.content, filetype="pdf")
    text = " ".join(" ".join(page.get_text().split()) for page in pdf)
    for expected in ("ONG Kivu Espoir", "Projet", "Période cumulée", "Signature", "Former"):
        assert expected in text, expected
    assert len(pdf[0].get_images()) == 2
    # Format paysage.
    assert pdf[0].rect.width > pdf[0].rect.height
    # La signature de l'agent termine le document.
    assert "Signature" in pdf[pdf.page_count - 1].get_text()

    r = await client.delete(f"{base}/logos/{logos[1]['id']}", headers=h)
    assert r.status_code == 204
    assert len((await client.get(f"{base}/logos", headers=h)).json()) == 1

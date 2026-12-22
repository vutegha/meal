"""Plan de suivi-évaluation proposé par Trasséo après la validation du chronogramme."""

import io
from datetime import date, datetime
from typing import Any

from httpx import AsyncClient
from openpyxl import load_workbook
from sqlalchemy import select

from app.core.db import system_session
from app.models import AiCall, Project
from app.services import meal_plan
from tests.conftest import register
from tests.fake_llm import FakeLLM
from tests.test_organizations import add_member, login
from tests.test_projects import build_logframe, create_project
from tests.test_tor import fake_llm  # noqa: F401

__all__ = ["fake_llm"]


async def setup(client: AsyncClient) -> tuple[dict[str, Any], str, dict[str, Any]]:
    ctx = await register(client, "pm@example.org")
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    nodes = await build_logframe(client, ctx, base)
    h = ctx["headers"]
    # Indicateur de produit sans fiche, indicateur d'effet avec sa source.
    for body in (
        {"node_id": nodes["output"]["id"], "code": "IR1", "name": "AVEC fonctionnelles"},
        {
            "node_id": nodes["outcome"]["id"],
            "code": "IOS1",
            "name": "Ménages à revenus diversifiés",
            "unit": "%",
            "baseline": "20",
            "target": "60",
            "source_of_verification": "Enquête ménages",
            "disaggregations": ["sexe"],
        },
    ):
        r = await client.post(f"{base}/indicators", headers=h, json=body)
        assert r.status_code == 201, r.text
    r = await client.put(
        f"{base}/reporting-schedule",
        headers=h,
        json=[
            {
                "kind": "annual",
                "period_start": "2026-01-01",
                "period_end": "2026-12-31",
                "due_date": "2027-01-31",
            }
        ],
    )
    assert r.status_code == 200, r.text
    return ctx, base, nodes


async def test_validation_proposes_plan_then_completion_and_approval(
    client: AsyncClient,
    fake_llm: FakeLLM,  # noqa: F811
) -> None:
    ctx, base, nodes = await setup(client)
    h = ctx["headers"]

    # Pas de plan avant le chronogramme validé.
    assert (await client.get(f"{base}/meal-plan", headers=h)).json() is None
    r = await client.post(f"{base}/meal-plan/propose", headers=h)
    assert r.status_code == 409
    r = await client.post(f"{base}/schedule/validate", headers=h)
    assert r.status_code == 422  # aucune activité au chronogramme

    activity = nodes["activity"]["id"]
    r = await client.patch(
        f"{base}/logframe/nodes/{activity}",
        headers=h,
        json={"planned_start": "2026-03-01", "planned_end": "2026-05-31"},
    )
    assert r.status_code == 200, r.text

    r = await client.post(f"{base}/schedule/validate", headers=h)
    assert r.status_code == 200, r.text
    validation = r.json()
    assert validation["plan_proposed"] is True and validation["schedule_validated_at"]
    assert validation["schedule_validated_by_name"] == "pm"
    project = (await client.get(base, headers=h)).json()
    assert project["schedule_validated_at"]
    # Revalider ne propose pas un second plan.
    again = (await client.post(f"{base}/schedule/validate", headers=h)).json()
    assert again["plan_proposed"] is False and again["plan_id"] == validation["plan_id"]

    plan = (await client.get(f"{base}/meal-plan", headers=h)).json()
    assert plan["status"] == "draft"
    rows = {row["code"]: row for row in plan["indicators"]}
    assert rows["IR1"]["frequency"] == "Trimestrielle"
    assert rows["IR1"]["source"] == "[À compléter]"
    assert rows["IOS1"]["source"] == "Enquête ménages"
    assert rows["IOS1"]["frequency"] == "Semestrielle"
    assert rows["IOS1"]["baseline"] == "20" and rows["IOS1"]["disaggregations"] == ["sexe"]
    kinds = [m["kind"] for m in plan["calendar"]]
    keys = {m["key"]: m for m in plan["calendar"]}
    assert keys["baseline"]["date"] == "2026-02-01"
    assert keys["review-1"]["date"] == "2026-03-31"
    assert keys["mid-term"]["kind"] == "evaluation"
    assert keys["final"]["date"] == "2027-12-17"
    assert "endline" in keys  # indicateur d'effet : enquête finale
    assert keys[f"check-{activity}"]["date"] == "2026-06-07"
    assert keys["report-1"] == {
        "key": "report-1",
        "kind": "report",
        "title": "Rapport annuel au bailleur",
        "date": "2027-01-31",
        "responsible": "Chef·fe de projet",
        "activity_id": None,
    }
    assert "data_quality" in kinds and "learning" in kinds
    assert [m["date"] for m in plan["calendar"]] == sorted(m["date"] for m in plan["calendar"])
    sections = {s["key"]: s for s in plan["sections"]}
    assert sections["objectifs"]["content"].startswith("Suivre l'avancement des 2 indicateurs")
    # Parties rédigées pré-remplies par règles, à partir des données du projet.
    assert sections["approche"]["content"].startswith(
        "Les 2 indicateurs sont suivis avec les méthodes suivantes"
    )
    assert "Enquête ménages" in sections["approche"]["content"]
    assert "ventilées par sexe" in sections["approche"]["content"]
    assert all(
        "[À compléter]" not in sections[key]["content"]
        for key in ("qualite", "redevabilite", "apprentissage", "roles", "ethique")
    )
    assert "Évaluation à mi-parcours" in sections["apprentissage"]["content"]
    assert "proposed" not in sections["approche"]

    # L'équipe modifie : objectifs réécrits, outil d'un indicateur, moment ajouté à la main.
    sections["objectifs"]["content"] = "Nos objectifs."
    rows["IR1"]["tools"] = "Registre papier"
    calendar = [
        *plan["calendar"],
        {"key": "manual-1", "kind": "other", "title": "Visite conjointe", "date": "2026-09-10"},
    ]
    r = await client.put(
        f"{base}/meal-plan",
        headers=h,
        json={
            "indicators": list(rows.values()),
            "calendar": calendar,
            "sections": list(sections.values()),
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 2

    # « Compléter avec Trasséo ».
    r = await client.post(
        f"{base}/meal-plan/complete", headers=h, json={"instructions": "Pas d'enquête par SMS"}
    )
    assert r.status_code == 202, r.text
    job = (
        await client.get(f"/api/v1/orgs/{ctx['org_id']}/jobs/{r.json()['id']}", headers=h)
    ).json()
    assert job["status"] == "succeeded", job["error"]
    assert job["result"]["milestones_added"] == 1
    context = fake_llm.calls[0]["content"][0]["text"]
    assert "I2 [output] IR1 AVEC fonctionnelles" in context
    assert "Pas d'enquête par SMS" in context
    assert "- objectifs : Objectifs du suivi-évaluation" in fake_llm.calls[0]["content"][1]["text"]

    plan = (await client.get(f"{base}/meal-plan", headers=h)).json()
    sections = {s["key"]: s["content"] for s in plan["sections"]}
    assert sections["objectifs"] == "Nos objectifs."  # texte de l'équipe gardé
    assert sections["approche"].startswith("- Enquêtes auprès des ménages")
    rows = {row["code"]: row for row in plan["indicators"]}
    assert rows["IR1"]["source"] == "Registres des AVEC"
    assert rows["IR1"]["responsible"] == "Agent de terrain"
    assert rows["IOS1"]["source"] == "Enquête ménages"  # fiche de l'indicateur gardée
    titles = [m["title"] for m in plan["calendar"]]
    assert "Suivi post-formation" in titles and "Visite conjointe" in titles
    assert "Hors période" not in titles and "Date illisible" not in titles
    assert plan["missing_information"] == ["Taille de l'échantillon"]
    assert plan["completed_by_traceo_at"]
    async with system_session() as session:
        purposes = list(await session.scalars(select(AiCall.purpose)))
    assert purposes == ["meal_plan_generation"]

    # Réactualiser depuis le chronogramme garde les textes et les moments ajoutés.
    r = await client.post(f"{base}/meal-plan/propose", headers=h)
    assert r.status_code == 200
    refreshed = r.json()
    titles = [m["title"] for m in refreshed["calendar"]]
    assert "Visite conjointe" in titles and "Suivi post-formation" in titles
    assert {s["key"]: s["content"] for s in refreshed["sections"]} == sections
    assert {r["code"]: r for r in refreshed["indicators"]}["IR1"][
        "tools"
    ] == "Fiche de suivi des AVEC"

    # Validation : les fiches vides des indicateurs sont complétées.
    r = await client.post(f"{base}/meal-plan/approve", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["indicators_updated"] == 2  # IR1 : source, méthode… ; IOS1 : méthode
    assert r.json()["plan"]["approved_by_name"] == "pm"
    indicators = {i["code"]: i for i in (await client.get(f"{base}/indicators", headers=h)).json()}
    assert indicators["IR1"]["source_of_verification"] == "Registres des AVEC"
    assert indicators["IR1"]["frequency"] == "Mensuelle"
    assert indicators["IOS1"]["source_of_verification"] == "Enquête ménages"

    # Plan validé : plus de modification ni de proposition.
    assert (await client.post(f"{base}/meal-plan/complete", headers=h, json={})).status_code == 409
    assert (await client.post(f"{base}/meal-plan/propose", headers=h)).status_code == 409

    # Repère des rapports périodiques : sources et moments prévus sur la période.
    async with system_session() as session:
        project_row = await session.get_one(Project, project["id"])
        block = await meal_plan.periodic_block(
            session, project_row, date(2026, 6, 1), date(2026, 6, 30)
        )
    assert block.startswith("<plan_suivi_evaluation>")
    assert "IR1 AVEC fonctionnelles : source Registres des AVEC" in block
    assert "Revue trimestrielle du suivi n° 2" in block
    assert "Étude de référence" not in block

    for fmt in ("docx", "pdf", "xlsx"):
        r = await client.get(f"{base}/meal-plan/export.{fmt}", headers=h)
        assert r.status_code == 200, r.text
        assert "plan-suivi-evaluation-P1-v" in r.headers["content-disposition"]
    # Excel : le tableau des indicateurs, le calendrier en vraies dates, les parties rédigées.
    book = load_workbook(io.BytesIO(r.content))
    assert book.sheetnames == [
        "Indicateurs",
        "Suivi des indicateurs",
        "Calendrier",
        "Parties rédigées",
    ]
    tracking = list(book["Suivi des indicateurs"].iter_rows(values_only=True))
    assert tracking[1][0] == "Tableau de suivi des indicateurs (ITT)"
    assert any(row[0] == "IR1" for row in tracking)
    assert book["Suivi des indicateurs"].print_title_rows
    table = list(book["Indicateurs"].iter_rows(values_only=True))
    assert table[0][:3] == ("Niveau", "Code", "Indicateur")
    assert any(row[1] == "IR1" and row[6] == "Registres des AVEC" for row in table[1:])
    first_date = book["Calendrier"]["A2"].value
    assert isinstance(first_date, datetime)

    r = await client.post(f"{base}/meal-plan/reopen", headers=h)
    assert r.json()["status"] == "draft" and r.json()["approved_at"] is None

    # Rouvrir le chronogramme garde le plan.
    r = await client.delete(f"{base}/schedule/validate", headers=h)
    assert r.json()["schedule_validated_at"] is None and r.json()["plan_id"]


async def test_roles_and_isolation(client: AsyncClient) -> None:
    ctx, base, nodes = await setup(client)
    h = ctx["headers"]
    await client.patch(
        f"{base}/logframe/nodes/{nodes['activity']['id']}",
        headers=h,
        json={"planned_start": "2026-03-01", "planned_end": "2026-03-31"},
    )
    for role in ("meal_officer", "viewer", "field_agent"):
        await add_member(client, ctx, f"{role}@example.org", role)
    meal = await login(client, "meal_officer@example.org")
    viewer = await login(client, "viewer@example.org")
    agent = await login(client, "field_agent@example.org")

    # Le chronogramme est validé par l'administrateur ou le chef de projet.
    assert (await client.post(f"{base}/schedule/validate", headers=meal)).status_code == 403
    assert (await client.post(f"{base}/schedule/validate", headers=h)).status_code == 200

    plan = (await client.get(f"{base}/meal-plan", headers=meal)).json()
    body = {k: plan[k] for k in ("indicators", "calendar", "sections")}
    assert (await client.put(f"{base}/meal-plan", headers=meal, json=body)).status_code == 200
    assert (await client.post(f"{base}/meal-plan/approve", headers=meal)).status_code == 403
    assert (await client.get(f"{base}/meal-plan", headers=viewer)).status_code == 200
    assert (await client.put(f"{base}/meal-plan", headers=viewer, json=body)).status_code == 403
    assert (await client.get(f"{base}/meal-plan", headers=agent)).status_code == 403

    other = await register(client, "autre@example.org", org="Autre")
    assert (await client.get(f"{base}/meal-plan", headers=other["headers"])).status_code in (
        403,
        404,
    )


def test_calendar_of_a_short_project_has_no_mid_term() -> None:
    project = Project(
        title="Court",
        code="C",
        language="en",
        start_date=date(2026, 1, 15),
        end_date=date(2026, 6, 30),
        reporting_schedule=[],
    )
    items = meal_plan.build_calendar(project, [], [], {})
    keys = [m["key"] for m in items]
    assert "mid-term" not in keys and "final" in keys and "endline" not in keys
    assert items[0]["title"] == "Baseline study (starting values of the indicators)"
    assert meal_plan.add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)

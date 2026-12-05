"""Lot 2 de l'évaluation des rôles (docs/evaluation/roles-et-droits.md) : l'API ne donne pas à
un rôle ce que son menu ne lui montre pas, l'archive des preuves floute les visages, l'assistant
est limité par formule, la fiche d'autrui demande la double authentification de l'admin."""

import zipfile
from io import BytesIO
from typing import Any

import openpyxl
import pytest
from httpx import AsyncClient
from sqlalchemy import update

from app.core.config import get_settings
from app.core.db import system_session
from app.models import Evidence
from app.services import billing
from tests.fake_llm import FakeLLM
from tests.test_organizations import add_member, login
from tests.test_reports import prepare
from tests.test_tor import fake_llm  # noqa: F401

__all__ = ["fake_llm"]
ROLES = ("project_manager", "meal_officer", "finance", "viewer", "field_agent")


async def team(client: AsyncClient, ctx: dict[str, Any]) -> dict[str, dict[str, str]]:
    for role in ROLES:
        await add_member(client, ctx, f"{role}@example.org", role)
    return {role: await login(client, f"{role}@example.org") for role in ROLES}


async def test_reads_follow_the_menu(client: AsyncClient) -> None:
    ctx, base, _, _ = await prepare(client)
    org = f"/api/v1/orgs/{ctx['org_id']}"
    hd = await team(client, ctx)

    async def code(role: str, url: str) -> int:
        return (await client.get(url, headers=hd[role])).status_code

    # Tableau de bord de l'organisation : pas pour l'agent de terrain.
    assert await code("field_agent", f"{org}/dashboard") == 403
    assert await code("viewer", f"{org}/dashboard") == 200
    # Plaintes : liste pour qui voit l'onglet ; chiffres pour tous.
    assert await code("viewer", f"{base}/feedback") == 403
    assert await code("finance", f"{base}/feedback") == 403
    assert await code("field_agent", f"{base}/feedback") == 200
    assert await code("viewer", f"{base}/feedback/stats") == 200
    # Formulaires, documents, leçons.
    assert await code("viewer", f"{base}/forms") == 403
    assert await code("field_agent", f"{base}/forms") == 200
    assert await code("field_agent", f"{base}/documents") == 403
    assert await code("meal_officer", f"{base}/documents") == 200
    assert await code("finance", f"{org}/lessons") == 403
    assert await code("viewer", f"{org}/lessons") == 200
    # Dépenses détaillées : direction, finance, lecteur.
    lines = (await client.get(f"{base}/budget/lines", headers=hd["field_agent"])).json()
    assert lines and all(float(line["planned"]) == 0 for line in lines)
    assert lines[0]["label"]  # la ligne reste choisissable pour rattacher une dépense
    full = (await client.get(f"{base}/budget/lines", headers=hd["finance"])).json()
    assert float(full[0]["planned"]) > 0
    expenses = f"{base}/budget/lines/{lines[0]['id']}/expenses"
    assert await code("meal_officer", expenses) == 403
    assert await code("viewer", expenses) == 200
    # Export du projet : pas pour l'agent ; sans budget pour le chargé MEAL.
    assert await code("field_agent", f"{base}/export.xlsx") == 403
    meal = await client.get(f"{base}/export.xlsx", headers=hd["meal_officer"])
    assert "Budget" not in openpyxl.load_workbook(BytesIO(meal.content)).sheetnames
    finance = await client.get(f"{base}/export.xlsx", headers=hd["finance"])
    assert "Budget" in openpyxl.load_workbook(BytesIO(finance.content)).sheetnames


async def test_evidence_archive_blurs_faces_for_other_roles(
    client: AsyncClient, fake_llm: FakeLLM
) -> None:
    ctx, base, _, _ = await prepare(client)
    hd = await team(client, ctx)
    async with system_session() as session:
        await session.execute(update(Evidence).values(extra={"faces": 2, "blur_faces": True}))
        await session.commit()
    report = await client.post(
        f"{base}/periodic-reports",
        headers=ctx["headers"],
        json={"kind": "monthly", "period_start": "2026-03-01", "period_end": "2026-03-31"},
    )
    url = f"{base}/periodic-reports/{report.json()['id']}/evidence.zip"

    def names(content: bytes) -> list[str]:
        return zipfile.ZipFile(BytesIO(content)).namelist()

    viewer = await client.get(url, headers=hd["viewer"])
    assert viewer.status_code == 200
    assert any(n.endswith("seance-floutee.jpg") for n in names(viewer.content))
    assert not any(n.endswith("/seance.jpg") for n in names(viewer.content))
    meal = await client.get(url, headers=hd["meal_officer"])
    assert any(n.endswith("/seance.jpg") for n in names(meal.content))
    audit = (
        await client.get(
            f"/api/v1/orgs/{ctx['org_id']}/audit?action=export.periodic_evidence",
            headers=ctx["headers"],
        )
    ).json()
    assert {a["data"]["originals_with_faces"] for a in audit} == {0, 1}


async def test_assistant_is_limited_by_plan(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch, fake_llm: FakeLLM
) -> None:
    ctx, _, _, _ = await prepare(client)
    org = f"/api/v1/orgs/{ctx['org_id']}"
    sub = (await client.get(f"{org}/billing", headers=ctx["headers"])).json()
    plan = billing.PLANS[sub["plan"]]
    monkeypatch.setattr(
        billing,
        "PLANS",
        {
            **billing.PLANS,
            plan.id: plan.__class__(**{**plan.__dict__, "monthly_assistant_calls": 1}),
        },
    )
    first = await client.post(f"{org}/dashboard/summary", headers=ctx["headers"])
    assert first.status_code == 200, first.text
    second = await client.post(f"{org}/dashboard/summary", headers=ctx["headers"])
    # Même réponse que les autres plafonds de l'assistant (crédits, budget du mois).
    assert second.status_code == 503, second.text
    assert "appels à l'assistant" in second.text


async def test_admin_needs_2fa_to_edit_someone_else_and_workload_is_private(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx, _, _, _ = await prepare(client)
    hd = await team(client, ctx)
    org = f"/api/v1/orgs/{ctx['org_id']}"
    me = (await client.get("/api/v1/auth/me", headers=hd["field_agent"])).json()["id"]
    url = f"{org}/people/{me}"
    seen = (await client.get(url, headers=hd["viewer"])).json()
    assert seen["activities"] == [] and seen["activities_done"] == 0

    monkeypatch.setattr(get_settings(), "environment", "production")
    r = await client.patch(url, headers=ctx["headers"], json={"job_title": "Superviseur"})
    assert r.status_code == 403 and "double authentification" in r.json()["detail"]
    # La personne modifie toujours sa propre fiche.
    r = await client.patch(url, headers=hd["field_agent"], json={"skills": ["Kobo"]})
    assert r.status_code == 200, r.text

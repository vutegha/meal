"""Lot 1 de l'évaluation MEAL : ITT par période, ventilation, état à date, quatre yeux, verrou."""

from datetime import date
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace
from typing import Any

import docx
import pymupdf
from httpx import AsyncClient
from openpyxl import load_workbook

from app.models import Aggregation
from app.services import itt
from app.services.projects import expected_to_date, progress_status
from tests.conftest import register
from tests.fake_llm import FakeLLM
from tests.test_organizations import add_member, login
from tests.test_projects import build_logframe, create_project
from tests.test_reports import prepare
from tests.test_tor import fake_llm  # noqa: F401

__all__ = ["fake_llm"]


def _indicator(**kw: Any) -> Any:
    base = {
        "target": Decimal(100),
        "baseline": None,
        "aggregation": Aggregation.SUM,
        "period_targets": [],
        "direction": "increase",
    }
    return SimpleNamespace(**{**base, **kw})


def test_periods_follow_the_calendar() -> None:
    quarters = itt.periods(date(2026, 2, 10), date(2026, 8, 1), "quarter")
    assert [(p.start.isoformat(), p.end.isoformat(), p.label) for p in quarters] == [
        ("2026-01-01", "2026-03-31", "T1 2026"),
        ("2026-04-01", "2026-06-30", "T2 2026"),
        ("2026-07-01", "2026-09-30", "T3 2026"),
    ]
    assert [p.label for p in itt.periods(date(2026, 11, 5), date(2027, 1, 2), "month", "en")] == [
        "Nov 2026",
        "Dec 2026",
        "Jan 2027",
    ]


def test_expected_to_date_and_status() -> None:
    project = SimpleNamespace(start_date=date(2026, 1, 1), end_date=date(2026, 12, 31))
    # Prorata de la durée du projet : à mi-année, la moitié de la cible est attendue.
    expected = expected_to_date(_indicator(), project, date(2026, 7, 2))
    assert expected is not None and abs(expected - 50) < 1
    # Avant le début, rien n'est attendu : pas de « retard » artificiel.
    assert expected_to_date(_indicator(), project, date(2025, 12, 1)) is None
    # Ancienne règle : 55 % de la cible finale passait pour bon en fin de projet.
    late = _indicator()
    assert progress_status(
        late, Decimal(55), expected_to_date(late, project, date(2026, 12, 31))
    ) == ("late")
    assert progress_status(late, Decimal(45), Decimal(50)) == "on_track"
    assert progress_status(late, Decimal(40), Decimal(50)) == "watch"
    assert progress_status(late, None, Decimal(50)) == "no_data"
    # Cibles par période : cumul des périodes échues et prorata de la période en cours.
    staged = _indicator(
        period_targets=[
            {"period_start": "2026-01-01", "period_end": "2026-03-31", "target": "30"},
            {"period_start": "2026-04-01", "period_end": "2026-06-30", "target": "70"},
        ]
    )
    assert expected_to_date(staged, None, date(2026, 3, 31)) == 30
    assert expected_to_date(staged, None, date(2026, 8, 1)) == 100
    # Dernière valeur (taux, revenu) : on compare le chemin parcouru depuis la référence.
    income = _indicator(aggregation=Aggregation.LATEST, baseline=Decimal(40), target=Decimal(60))
    assert progress_status(income, Decimal(49), Decimal(50)) == "on_track"
    assert progress_status(income, Decimal(46), Decimal(50)) == "late"


async def _setup(client: AsyncClient) -> tuple[dict[str, Any], str, dict[str, Any]]:
    ctx = await register(client, "pm@example.org")
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    nodes = await build_logframe(client, ctx, base)
    r = await client.post(
        f"{base}/indicators",
        headers=ctx["headers"],
        json={
            "node_id": nodes["output"]["id"],
            "code": "I1",
            "name": "Membres d'AVEC formés",
            "unit": "personnes",
            "target": 600,
            "disaggregations": ["Sexe", "Âge"],
        },
    )
    indicator = r.json()
    r = await client.patch(
        f"{base}/indicators/{indicator['id']}",
        headers=ctx["headers"],
        json={
            "period_targets": [
                {"period_start": "2026-01-01", "period_end": "2026-03-31", "target": 100},
                {"period_start": "2026-04-01", "period_end": "2026-06-30", "target": 200},
            ]
        },
    )
    assert r.status_code == 200, r.text
    return ctx, base, indicator


async def test_entry_with_breakdown_and_itt(client: AsyncClient) -> None:
    ctx, base, indicator = await _setup(client)
    url = f"{base}/indicators/{indicator['id']}/entries"
    entry = {"period_start": "2026-01-01", "period_end": "2026-03-31", "value": 90}

    # La ventilation d'un indicateur cumulé doit retomber sur le total.
    r = await client.post(
        url,
        headers=ctx["headers"],
        json={**entry, "breakdown": {"Sexe": {"Femmes": 50, "Hommes": 30}}},
    )
    assert r.status_code == 422 and "Sexe" in r.json()["detail"]
    r = await client.post(
        url, headers=ctx["headers"], json={**entry, "breakdown": {"Province": {"Goma": 90}}}
    )
    assert r.status_code == 422
    r = await client.post(
        url,
        headers=ctx["headers"],
        json={**entry, "breakdown": {"Sexe": {"Femmes": 60, "Hommes": 30}}},
    )
    assert r.status_code == 201, r.text
    assert len(r.json()) == 3
    r = await client.post(
        url,
        headers=ctx["headers"],
        json={
            "period_start": "2026-04-01",
            "period_end": "2026-06-30",
            "value": 150,
            "breakdown": {"Sexe": {"Femmes": 100, "Hommes": 50}},
        },
    )
    assert r.status_code == 201

    # Le total ne compte qu'une fois : les lignes ventilées n'entrent pas dans l'atteinte.
    listed = (await client.get(f"{base}/indicators", headers=ctx["headers"])).json()[0]
    assert listed["achieved"] == "240.0000"
    assert listed["status"] in {"on_track", "watch", "late", "no_data", "not_due"}

    table = (await client.get(f"{base}/itt?step=quarter", headers=ctx["headers"])).json()
    labels = [p["label"] for p in table["periods"]]
    assert labels[:2] == ["T1 2026", "T2 2026"] and labels[-1] == "T4 2027"
    row = table["rows"][0]
    q1, q2 = row["cells"][0], row["cells"][1]
    assert (q1["target"], q1["actual"], q1["rate"], q1["gap"]) == (
        "100",
        "90.0000",
        0.9,
        "-10.0000",
    )
    assert (q2["target"], q2["actual"], q2["rate"]) == ("200", "150.0000", 0.75)
    women = next(b for b in row["breakdown"] if b["category"] == "Femmes")
    assert women["dimension"] == "Sexe" and women["cells"][:2] == ["60.0000", "100.0000"]
    assert women["cumulative"] == "160.0000"
    assert row["missing_breakdown"] == ["Âge"]

    r = await client.get(f"{base}/itt.xlsx?step=year", headers=ctx["headers"])
    assert r.status_code == 200
    sheet = load_workbook(BytesIO(r.content)).active
    assert sheet is not None
    cells = [str(c) for line in sheet.iter_rows(values_only=True) for c in line if c is not None]
    assert "2026" in cells and "Sexe : Femmes" in cells
    assert any(c.startswith("Ventilation non saisie") for c in cells)

    # Le même tableau en Word et en PDF, avec les seules périodes renseignées.
    r = await client.get(f"{base}/itt.docx?step=quarter", headers=ctx["headers"])
    assert r.status_code == 200 and "itt-" in r.headers["content-disposition"]
    word = docx.Document(BytesIO(r.content))
    written = [c.text for t in word.tables for line in t.rows for c in line.cells]
    assert "T1 2026" in written and "T4 2027" not in written
    assert "90 / 100 (90\u00a0%)" in written and "— Sexe : Femmes" in written

    r = await client.get(f"{base}/itt.pdf?step=quarter", headers=ctx["headers"])
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    with pymupdf.open(stream=r.content, filetype="pdf") as pdf:  # type: ignore[no-untyped-call]
        assert pdf[0].rect.width > pdf[0].rect.height
        text = "".join(page.get_text() for page in pdf)
    assert "Sur la bonne voie" in text or "En retard" in text or "surveiller" in text

    assert (await client.get(f"{base}/itt.odt", headers=ctx["headers"])).status_code == 422


async def test_values_lock_once_the_period_report_is_approved(
    client: AsyncClient, fake_llm: FakeLLM
) -> None:
    ctx, base, _, _ = await prepare(client)
    h = ctx["headers"]
    indicator = (await client.get(f"{base}/indicators", headers=h)).json()[0]["id"]
    await add_member(client, ctx, "meal@example.org", "meal_officer")
    meal = await login(client, "meal@example.org")
    value = (
        await client.post(
            f"{base}/indicators/{indicator}/values",
            headers=meal,
            json={"period_start": "2026-02-01", "period_end": "2026-02-28", "value": 5},
        )
    ).json()
    quarter = {"kind": "quarterly", "period_start": "2026-01-01", "period_end": "2026-03-31"}
    periodic = (await client.post(f"{base}/periodic-reports", headers=meal, json=quarter)).json()
    url = f"{base}/periodic-reports/{periodic['id']}"
    assert (await client.post(f"{url}/submit", headers=meal)).status_code == 200
    assert (await client.post(f"{url}/approve", headers=h, json={})).status_code == 200

    entry = {"period_start": "2026-03-01", "period_end": "2026-03-31", "value": 1}
    r = await client.post(f"{base}/indicators/{indicator}/values", headers=meal, json=entry)
    assert r.status_code == 409 and "approuvé" in r.json()["detail"]
    r = await client.delete(f"{base}/indicators/{indicator}/values/{value['id']}", headers=meal)
    assert r.status_code == 409
    # Hors de la période approuvée, la saisie reste libre.
    later = {**entry, "period_start": "2026-04-01", "period_end": "2026-04-30"}
    r = await client.post(f"{base}/indicators/{indicator}/values", headers=meal, json=later)
    assert r.status_code == 201
    # L'administrateur peut corriger ; le geste est journalisé avec le rapport concerné.
    r = await client.post(f"{base}/indicators/{indicator}/values", headers=h, json=entry)
    assert r.status_code == 201
    audit = (await client.get(f"/api/v1/orgs/{ctx['org_id']}/audit", headers=h)).json()
    items = audit["items"] if isinstance(audit, dict) else audit
    assert any((e.get("data") or {}).get("approved_report") for e in items)


async def test_no_self_approval_when_someone_else_can_approve(
    client: AsyncClient, fake_llm: FakeLLM
) -> None:
    ctx, base, _, _ = await prepare(client)
    h = ctx["headers"]
    quarter = {"kind": "quarterly", "period_start": "2026-01-01", "period_end": "2026-03-31"}
    periodic = (await client.post(f"{base}/periodic-reports", headers=h, json=quarter)).json()
    url = f"{base}/periodic-reports/{periodic['id']}"
    await client.post(f"{url}/submit", headers=h)
    # Un autre chef de projet existe : on ne valide pas son propre rapport.
    await add_member(client, ctx, "pm2@example.org", "project_manager")
    pm2 = await login(client, "pm2@example.org")
    r = await client.post(f"{url}/approve", headers=h, json={})
    assert r.status_code == 403 and "autre responsable" in r.json()["detail"]
    r = await client.post(f"{url}/approve", headers=pm2, json={})
    assert r.status_code == 200 and r.json()["status"] == "approved"

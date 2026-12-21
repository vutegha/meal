"""Rapport mensuel : ce qui a été fait, résultats, contribution aux indicateurs, pièces
justificatives ; préparé automatiquement en début de mois suivant."""

import zipfile
from datetime import date
from io import BytesIO

from httpx import AsyncClient
from sqlalchemy import select

from app.core.db import system_session
from app.models import PeriodicKind, PeriodicReport
from app.services import notifications
from app.services import periodic as periodic_svc
from tests.fake_llm import FakeLLM
from tests.test_reports import prepare
from tests.test_tor import fake_llm  # noqa: F401

__all__ = ["fake_llm"]

MARCH = {"kind": "monthly", "period_start": "2026-03-01", "period_end": "2026-03-31"}


def test_month_helpers() -> None:
    assert periodic_svc.previous_month(date(2026, 1, 3)) == (date(2025, 12, 1), date(2025, 12, 31))
    assert periodic_svc.month_bounds(date(2028, 2, 10)) == (date(2028, 2, 1), date(2028, 2, 29))
    assert (
        periodic_svc.default_title(PeriodicKind.MONTHLY, date(2026, 3, 1), date(2026, 3, 31))
        == "Rapport mensuel de mars 2026"
    )
    assert (
        periodic_svc.default_title(PeriodicKind.MONTHLY, date(2026, 3, 1), date(2026, 3, 31), "en")
        == "Monthly report for March 2026"
    )


async def test_monthly_report_links_results_indicators_and_evidence(
    client: AsyncClient, fake_llm: FakeLLM
) -> None:
    ctx, base, _, execution = await prepare(client)
    h = ctx["headers"]
    await client.post(
        f"{base}/executions/{execution}/evidence",
        headers=h,
        files={"file": ("presence.txt", b"Liste de presence\nAmani\nZawadi\n", "text/plain")},
        data={"kind": "attendance"},
    )
    r = await client.post(
        f"{base}/executions/{execution}/links",
        headers=h,
        json={"url": "https://drive.google.com/drive/folders/kiwanja", "label": "Album  photos"},
    )
    assert r.status_code == 201, r.text
    indicator = (await client.get(f"{base}/indicators", headers=h)).json()[0]["id"]
    await client.post(
        f"{base}/indicators/{indicator}/values",
        headers=h,
        json={
            "period_start": "2026-03-14",
            "period_end": "2026-03-16",
            "value": 36,
            "source": "Listes de présence de Kiwanja",
        },
    )

    r = await client.post(f"{base}/periodic-reports", headers=h, json=MARCH)
    assert r.status_code == 201, r.text
    report = r.json()
    assert report["title"] == "Rapport mensuel de mars 2026"
    sections = {s["key"]: s["content"] for s in report["sections"]}
    assert list(sections) == [
        "resume",
        "activites",
        "resultats",
        "indicateurs",
        "budget",
        "redevabilite",
        "difficultes",
        "preuves",
        "perspectives",
    ]
    assert "Formation AVEC de Kiwanja" in sections["activites"]
    assert "Apport du mois" in sections["indicateurs"]
    assert "| 36 |" in sections["indicateurs"]
    assert "Listes de présence de Kiwanja" in sections["indicateurs"]
    preuves = sections["preuves"]
    assert "presence.txt" in preuves and "compte-rendu.txt" in preuves
    # Deux photos dont une seule avec consentement.
    assert "(dont 1 diffusable(s))" in preuves
    assert "4 fichier(s) justificatif(s)" in preuves
    assert "Liens externes vers les sources de vérification" in preuves
    assert "Album photos – https://drive.google.com/drive/folders/kiwanja" in preuves

    url = f"{base}/periodic-reports/{report['id']}"
    r = await client.post(f"{url}/generate", headers=h)
    assert r.status_code == 202, r.text
    prompt = fake_llm.calls[-1]
    text = str(prompt)
    assert "Rapport mensuel" in text and "presence.txt" in text

    pdf = await client.get(f"{url}/export.pdf", headers=h)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    word = await client.get(f"{url}/export.docx", headers=h)
    assert word.status_code == 200

    archive = await client.get(f"{url}/evidence.zip", headers=h)
    assert archive.status_code == 200, archive.text
    assert archive.headers["content-type"] == "application/zip"
    names = zipfile.ZipFile(BytesIO(archive.content)).namelist()
    assert any(n.endswith(".pdf") and "/" not in n for n in names)
    assert any(n.endswith("/presence.txt") for n in names)
    assert any(n.endswith("/seance.jpg") for n in names)
    # La photo sans consentement ne sort pas de Trasséo.
    assert not any(n.endswith("visage.jpg") for n in names)
    readme = zipfile.ZipFile(BytesIO(archive.content)).read("LISEZ-MOI.txt").decode()
    assert "sans consentement" in readme and "visage.jpg" in readme
    assert "Lien externe" in readme and "drive.google.com/drive/folders/kiwanja" in readme

    en = await client.get(f"{url}/evidence.zip", headers={**h, "Accept-Language": "en"})
    assert en.status_code == 200


async def test_monthly_report_is_prepared_at_month_start(client: AsyncClient) -> None:
    ctx, base, _, _ = await prepare(client)
    h = ctx["headers"]

    async def run(today: date) -> int:
        async with system_session() as session:
            created = await notifications.run_reminders(session, today)
            await session.commit()
            return created

    # Après le 5 du mois : rien n'est préparé.
    await run(date(2026, 5, 9))
    async with system_session() as session:
        assert not list(await session.scalars(select(PeriodicReport)))

    await run(date(2026, 4, 2))
    reports = (await client.get(f"{base}/periodic-reports", headers=h)).json()
    assert [(r["kind"], r["period_start"], r["period_end"]) for r in reports] == [
        ("monthly", "2026-03-01", "2026-03-31")
    ]
    assert reports[0]["title"] == "Rapport mensuel de mars 2026"
    detail = (await client.get(f"{base}/periodic-reports/{reports[0]['id']}", headers=h)).json()
    assert (
        "Formation AVEC de Kiwanja"
        in {s["key"]: s["content"] for s in detail["sections"]}["activites"]
    )
    page = (await client.get(f"/api/v1/orgs/{ctx['org_id']}/notifications", headers=h)).json()
    ready = [n for n in page["items"] if n["kind"] == "monthly_report_ready"]
    assert len(ready) == 1
    assert "01/03/2026" in ready[0]["text"] and "Trasséo vous propose" in ready[0]["text"]
    assert ready[0]["tab"] == "reports"

    # Le lendemain : pas de second rapport ni de seconde notification.
    await run(date(2026, 4, 3))
    assert len((await client.get(f"{base}/periodic-reports", headers=h)).json()) == 1
    # Le rapport mensuel ne dispense pas du rapport trimestriel.
    await run(date(2026, 4, 9))
    page = (await client.get(f"/api/v1/orgs/{ctx['org_id']}/notifications", headers=h)).json()
    kinds = [n["kind"] for n in page["items"]]
    assert kinds.count("monthly_report_ready") == 1
    assert "periodic_report_due" in kinds

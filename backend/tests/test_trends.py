from datetime import date, timedelta

from httpx import AsyncClient

from tests.conftest import register
from tests.fake_llm import FakeLLM
from tests.test_organizations import add_member, login
from tests.test_projects import create_project
from tests.test_tor import fake_llm  # noqa: F401

__all__ = ["fake_llm"]


async def test_feedback_trends_keep_sensitive_text_on_the_server(
    client: AsyncClient, fake_llm: FakeLLM
) -> None:
    ctx = await register(client, "pm@example.org")
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    h = ctx["headers"]
    today = date.today()
    for i, place in enumerate(("Kitchanga", "Mweso", "Kibabi")):
        r = await client.post(
            f"{base}/feedback",
            headers=h,
            json={
                "received_on": str(today - timedelta(days=10 + i)),
                "channel": "hotline",
                "category": "complaint",
                "description": f"Kit incomplet, rappeler au +243 990 000 00{i}",
                "location": place,
                "contact": "+243 990 000 000",
            },
        )
        assert r.status_code == 201, r.text
    r = await client.post(
        f"{base}/feedback",
        headers=h,
        json={
            "received_on": str(today - timedelta(days=3)),
            "channel": "hotline",
            "category": "sexual_exploitation",
            "description": "Secret : un distributeur demande des faveurs.",
        },
    )
    assert r.status_code == 201
    # Hors période : ignoré.
    await client.post(
        f"{base}/feedback",
        headers=h,
        json={
            "received_on": str(today - timedelta(days=200)),
            "channel": "hotline",
            "category": "suggestion",
            "description": "Ancien retour",
        },
    )

    assert (await client.get(f"{base}/feedback/trends", headers=h)).json() is None
    calls = len(fake_llm.calls)
    r = await client.post(f"{base}/feedback/trends", headers=h, json={})
    assert r.status_code == 202, r.text
    assert len(fake_llm.calls) == calls + 1
    sent = fake_llm.calls[-1]["content"][0]["text"]
    assert "Kitchanga" in sent and "RET-0001" in sent
    assert "faveurs" not in sent and "990" not in sent and "Ancien" not in sent
    assert '"sexual_exploitation": 1' in sent

    trends = (await client.get(f"{base}/feedback/trends", headers=h)).json()
    assert trends["analysed"] == 3 and trends["sensitive"] == 1
    [theme] = trends["themes"]
    assert theme["references"] == ["RET-0001", "RET-0002", "RET-0003"]
    assert theme["locations"] == ["Kitchanga", "Mweso", "Kibabi"] and theme["weak_signal"]
    assert trends["lessons"][0]["title"].startswith("Vérifier")

    # Un agent de terrain lit l'analyse mais ne la lance pas.
    await add_member(client, ctx, "terrain@example.org", "field_agent")
    field = await login(client, "terrain@example.org")
    assert (await client.get(f"{base}/feedback/trends", headers=field)).status_code == 200
    r = await client.post(f"{base}/feedback/trends", headers=field, json={})
    assert r.status_code == 403


async def test_trends_without_feedback_do_not_call_the_model(
    client: AsyncClient, fake_llm: FakeLLM
) -> None:
    ctx = await register(client, "pm@example.org")
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    calls = len(fake_llm.calls)
    r = await client.post(
        f"{base}/feedback/trends",
        headers=ctx["headers"],
        json={"period_start": "2026-01-01", "period_end": "2026-03-31"},
    )
    assert r.status_code == 202 and len(fake_llm.calls) == calls
    trends = (await client.get(f"{base}/feedback/trends", headers=ctx["headers"])).json()
    assert trends["analysed"] == 0 and trends["themes"] == []
    assert trends["period_start"] == "2026-01-01"
    bad = {"period_start": "2026-04-01", "period_end": "2026-03-31"}
    r = await client.post(f"{base}/feedback/trends", headers=ctx["headers"], json=bad)
    assert r.status_code == 422


async def test_dashboard_summary_sends_only_figures(client: AsyncClient, fake_llm: FakeLLM) -> None:
    ctx = await register(client, "pm@example.org")
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    await client.post(
        f"{base}/feedback",
        headers=ctx["headers"],
        json={
            "received_on": str(date.today() - timedelta(days=20)),
            "channel": "hotline",
            "category": "complaint",
            "description": "Texte confidentiel du retour",
            "contact": "+243 990 000 000",
        },
    )
    r = await client.post(
        f"/api/v1/orgs/{ctx['org_id']}/dashboard/summary?year=2026", headers=ctx["headers"]
    )
    assert r.status_code == 200, r.text
    assert r.json()["concerns"] == ["2 retours sont en retard de réponse."]
    sent = fake_llm.calls[-1]["content"][0]["text"]
    assert '"en_retard": 1' in sent and '"annee": 2026' in sent
    assert "confidentiel" not in sent and "990" not in sent

    # IA désactivée : réponse claire, rien n'est envoyé.
    await client.patch(
        f"/api/v1/orgs/{ctx['org_id']}/privacy", headers=ctx["headers"], json={"ai_enabled": False}
    )
    calls = len(fake_llm.calls)
    r = await client.post(f"/api/v1/orgs/{ctx['org_id']}/dashboard/summary", headers=ctx["headers"])
    assert r.status_code == 503 and len(fake_llm.calls) == calls

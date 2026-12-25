"""Déroulement d'une exécution : rapport proposé à partir des notes ou d'une synthèse dictée."""

from httpx import AsyncClient

from tests.fake_llm import FakeLLM
from tests.test_evidence_analysis import result_of, setup
from tests.test_organizations import add_member, login
from tests.test_tor import fake_llm  # noqa: F401

__all__ = ["fake_llm"]


async def test_notes_become_a_proposed_report(
    client: AsyncClient,
    fake_llm: FakeLLM,  # noqa: F811
) -> None:
    ctx, base, activity, _ = await setup(client)
    url = f"{base}/activities/{activity}/narrative"
    body = {
        "notes": "euh la formation, 32 femmes, trois jours, appeler le +243 990 000 000",
        "start_date": "2026-03-10",
        "end_date": "2026-03-12",
        "location": "Kiwanja",
        "participants": {"women": 32},
    }
    r = await client.post(url, headers=ctx["headers"], json=body)
    assert r.status_code == 202, r.text
    job = await result_of(client, ctx, r.json()["id"])
    assert job["status"] == "succeeded", job["error"]
    assert job["result"]["content"].startswith("Déroulement")
    assert job["result"]["missing_information"] == ["Suites prévues"]
    sent = str(fake_llm.calls[-1]["content"])
    assert "Lieu : Kiwanja" in sent and "32 femmes" in sent
    assert "990 000 000" not in sent

    # Rien n'est enregistré : la liste des exécutions reste vide.
    r = await client.get(f"{base}/executions", headers=ctx["headers"])
    assert r.json()["total"] == 0

    r = await client.post(url, headers=ctx["headers"], json={"notes": "   "})
    assert r.status_code == 422
    await add_member(client, ctx, "viewer@example.org", "viewer")
    viewer = await login(client, "viewer@example.org")
    assert (await client.post(url, headers=viewer, json=body)).status_code == 403

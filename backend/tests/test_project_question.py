from datetime import date, timedelta

from httpx import AsyncClient

from tests.fake_llm import FakeLLM
from tests.test_ai import project_with_document
from tests.test_organizations import add_member, login
from tests.test_tor import fake_llm  # noqa: F401

__all__ = ["fake_llm"]


async def test_ask_the_project_cites_figures_and_documents(
    client: AsyncClient, fake_llm: FakeLLM
) -> None:
    ctx, base = await project_with_document(client)
    h = ctx["headers"]
    await client.post(
        f"{base}/feedback",
        headers=h,
        json={
            "received_on": str(date.today() - timedelta(days=5)),
            "channel": "hotline",
            "category": "complaint",
            "description": "Texte privé du retour",
            "contact": "+243 990 000 000",
        },
    )
    r = await client.post(
        f"{base}/ask", headers=h, json={"question": "Quel est le budget des formations AVEC ?"}
    )
    assert r.status_code == 200, r.text
    answer = r.json()
    sent = fake_llm.calls[-1]["content"][0]["text"]
    assert '<fiche ref="D4" titre="Budget et dépenses">' in sent
    assert '<fiche ref="S1"' in sent and "proposition.txt" in sent
    assert "Total : 1 ; à traiter : 1" in sent
    assert "Texte privé" not in sent and "990" not in sent
    # La source inventée est signalée ; seules les sources réelles sont listées.
    assert "[S9]" not in answer["answer"] and "[source introuvable]" in answer["answer"]
    assert [s["ref"] for s in answer["sources"]] == ["D4", "S1"]
    assert answer["sources"][1]["kind"] == "document" and answer["sources"][1]["page"] == 1

    await add_member(client, ctx, "terrain@example.org", "field_agent")
    field = await login(client, "terrain@example.org")
    r = await client.post(f"{base}/ask", headers=field, json={"question": "Quel budget ?"})
    assert r.status_code == 403
    r = await client.post(f"{base}/ask", headers=h, json={"question": "?"})
    assert r.status_code == 422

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


async def test_activities_in_progress_follow_the_schedule(
    client: AsyncClient, fake_llm: FakeLLM
) -> None:
    """« Combien d'activités sont en cours ? » : même sans exécution saisie, une activité dont la
    période couvre aujourd'hui est en cours selon le chronogramme."""
    from tests.conftest import register
    from tests.test_projects import add_node, build_logframe, create_project

    ctx = await register(client, "pm@example.org")
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    nodes = await build_logframe(client, ctx, base)
    h = ctx["headers"]
    today = date.today()
    output = nodes["output"]["id"]
    late = await add_node(client, ctx, base, "activity", "Distribuer les kits", output, "A1.1.2")
    started = await add_node(client, ctx, base, "activity", "Étude de base", output, "A1.1.3")
    for node, start, end in (
        (nodes["activity"], today - timedelta(days=10), today + timedelta(days=10)),
        (late, today - timedelta(days=60), today - timedelta(days=30)),
        (started, today + timedelta(days=30), today + timedelta(days=60)),
    ):
        r = await client.patch(
            f"{base}/logframe/nodes/{node['id']}",
            headers=h,
            json={"planned_start": str(start), "planned_end": str(end)},
        )
        assert r.status_code == 200, r.text
    r = await client.patch(
        f"{base}/activities/{started['id']}/progress", headers=h, json={"status": "in_progress"}
    )
    assert r.status_code == 200, r.text

    r = await client.post(
        f"{base}/ask", headers=h, json={"question": "Combien d'activités sont en cours ?"}
    )
    assert r.status_code == 200, r.text
    sent = fake_llm.calls[-1]["content"][0]["text"]
    assert '<fiche ref="D6"' in sent
    assert "en cours selon le chronogramme : 1" in sent
    assert "en cours : 1" in sent and "en retard : 1" in sent
    assert "A1.1.1 ; Former 30 AVEC ; en cours selon le chronogramme" in sent

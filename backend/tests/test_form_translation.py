from io import BytesIO

import docx
from httpx import AsyncClient

from tests.fake_llm import FakeLLM
from tests.test_organizations import add_member, login
from tests.test_tor import fake_llm, setup  # noqa: F401

__all__ = ["fake_llm"]


async def test_form_generator_proposes_a_valid_form(client: AsyncClient, fake_llm: FakeLLM) -> None:
    ctx, base, nodes = await setup(client)
    h = ctx["headers"]
    activity = nodes["activity"]["id"]
    tor = (await client.post(f"{base}/activities/{activity}/tor", headers=h)).json()
    tor["sections"][1]["content"] = "Former 600 membres des AVEC à la gestion de l'épargne."
    await client.put(
        f"{base}/tors/{tor['id']}",
        headers=h,
        json={"title": tor["title"], "sections": tor["sections"]},
    )

    r = await client.post(
        f"{base}/forms/generate",
        headers=h,
        json={"request": "Suivi post-distribution des kits NFI", "activity_id": activity},
    )
    assert r.status_code == 200, r.text
    form = r.json()
    sent = fake_llm.calls[-1]["content"][0]["text"]
    assert "Suivi post-distribution" in sent and "Former 600 membres" in sent
    keys = [f["key"] for f in form["fields"]]
    assert keys == [
        "le_menage_a_t_il_recu_le_kit_compl",
        "articles_manquants",
        "articles_manquants_2",
        "telephone_du_chef_de_menage",
    ]
    assert form["fields"][1]["options"] == ["Bâche", "Jerrican", "Savon", "Autre"]
    assert form["fields"][2]["type"] == "text" and form["fields"][2]["options"] == []
    assert form["fields"][3]["personal"] is True and form["activity_id"] == activity
    # Rien n'est enregistré : la proposition s'enregistre telle quelle si on la garde.
    assert (await client.get(f"{base}/forms", headers=h)).json() == []
    assert (await client.post(f"{base}/forms", headers=h, json=form)).status_code == 201

    await add_member(client, ctx, "terrain@example.org", "field_agent")
    field = await login(client, "terrain@example.org")
    r = await client.post(f"{base}/forms/generate", headers=field, json={"request": "Une enquête"})
    assert r.status_code == 403


async def test_translation_keeps_the_original_and_exports(
    client: AsyncClient, fake_llm: FakeLLM
) -> None:
    ctx, base, nodes = await setup(client)
    h = ctx["headers"]
    tor = (await client.post(f"{base}/activities/{nodes['activity']['id']}/tor", headers=h)).json()

    r = await client.post(
        f"{base}/translations",
        headers=h,
        json={"document": "tor", "document_id": tor["id"], "target": "en"},
    )
    assert r.status_code == 202, r.text
    job = r.json()
    assert job["status"] == "succeeded", job
    assert "Langue cible : anglais" in fake_llm.calls[-1]["content"][0]["text"]

    r = await client.get(f"{base}/translations/{job['id']}/export.docx", headers=h)
    assert r.status_code == 200
    assert r.headers["content-disposition"].endswith('-EN.docx"')
    text = "\n".join(p.text for p in docx.Document(BytesIO(r.content)).paragraphs)
    assert "EN Termes de référence" in text and "EN Objectifs de l'activité" in text
    # L'original n'a pas changé.
    again = (await client.get(f"{base}/tors/{tor['id']}", headers=h)).json()
    assert again["sections"] == tor["sections"] and again["title"] == tor["title"]

    # Un document d'un autre projet ou inconnu : rien n'est lancé.
    r = await client.post(
        f"{base}/translations",
        headers=h,
        json={"document": "report", "document_id": tor["id"], "target": "en"},
    )
    assert r.status_code == 404
    r = await client.get(f"{base}/translations/{tor['id']}/export.pdf", headers=h)
    assert r.status_code == 404

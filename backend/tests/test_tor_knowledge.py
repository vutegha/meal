"""Apprentissage des TdR : améliorations retenues, TdR approuvés, imports, consignes, isolation."""

from io import BytesIO
from typing import Any

import docx
from httpx import AsyncClient

from app.services import tor_knowledge
from tests.conftest import register
from tests.fake_llm import FakeLLM
from tests.test_organizations import add_member, login
from tests.test_tor import fake_llm, setup  # noqa: F401  (fixture)

RICHER = (
    "Les ménages ciblés ont un revenu moyen de 38 USD. L'activité applique la politique PSEA "
    "de l'organisation et le code de conduite signé par chaque facilitateur, conformément aux "
    "exigences du bailleur."
)


async def generate(client: AsyncClient, ctx: dict[str, Any], base: str, activity: str) -> Any:
    r = await client.post(
        f"{base}/activities/{activity}/tor/generate", headers=ctx["headers"], json={}
    )
    assert r.status_code == 202, r.text
    job = (
        await client.get(
            f"/api/v1/orgs/{ctx['org_id']}/jobs/{r.json()['id']}", headers=ctx["headers"]
        )
    ).json()
    assert job["status"] == "succeeded", job["error"]
    return job


def word_file(paragraphs: list[tuple[str, str]]) -> bytes:
    document = docx.Document()
    for style, text in paragraphs:
        document.add_paragraph(text, style=style)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


async def test_edits_are_learned_and_reused(client: AsyncClient, fake_llm: FakeLLM) -> None:  # noqa: F811
    ctx, base, nodes = await setup(client)
    h, knowledge = ctx["headers"], f"/api/v1/orgs/{ctx['org_id']}/tor-knowledge"
    activity = nodes["activity"]["id"]
    job = await generate(client, ctx, base, activity)
    assert job["result"]["knowledge"] == 0
    assert "<savoir_faire_organisation>" not in fake_llm.calls[0]["content"][0]["text"]

    url = f"{base}/tors/{job['result']['tor_id']}"
    tor = (await client.get(url, headers=h)).json()
    sections = tor["sections"]
    for section in sections:
        if section["key"] == "contexte":
            section["content"] = RICHER
        if section["key"] == "risques":
            section["content"] = "[À compléter]"  # repère inchangé : rien à apprendre
    r = await client.put(url, headers=h, json={"title": tor["title"], "sections": sections})
    assert r.status_code == 200, r.text

    items = (await client.get(knowledge, headers=h)).json()
    assert items["learning"] is True
    [edit] = items["items"]
    assert edit["kind"] == "edit" and edit["section_key"] == "contexte"
    assert edit["validated"] is False and "PSEA" in edit["preview"]
    detail = (await client.get(f"{knowledge}/{edit['id']}", headers=h)).json()
    assert detail["before"].startswith("Les ménages ciblés ont un revenu moyen de 38 USD.")
    assert detail["content"] == RICHER

    # Une nouvelle amélioration de la même section remplace la précédente.
    sections[0]["content"] = RICHER + " Les sessions ont lieu en langue locale."
    await client.put(url, headers=h, json={"title": tor["title"], "sections": sections})
    assert len((await client.get(knowledge, headers=h)).json()["items"]) == 1

    # Approuvés : exemple complet, et l'amélioration devient validée.
    assert (await client.post(f"{url}/submit", headers=h)).status_code == 200
    assert (await client.post(f"{url}/approve", headers=h, json={})).status_code == 200
    items = {i["kind"]: i for i in (await client.get(knowledge, headers=h)).json()["items"]}
    assert items["edit"]["validated"] is True
    assert items["approved"]["title"] == tor["title"]
    approved = (await client.get(f"{knowledge}/{items['approved']['id']}", headers=h)).json()
    assert "langue locale" in approved["content"] and "19 200" not in approved["content"]

    # Prochaine génération, pour une autre activité : Trasséo en tient compte.
    other = await client.post(
        f"{base}/logframe/nodes",
        headers=h,
        json={
            "parent_id": nodes["output"]["id"],
            "level": "activity",
            "code": "A1.1.2",
            "title": "Former les comités",
        },
    )
    assert other.status_code == 201, other.text
    job = await generate(client, ctx, base, other.json()["id"])
    assert job["result"]["knowledge"] == 2
    context = fake_llm.calls[-1]["content"][0]["text"]
    assert "<savoir_faire_organisation>" in context
    assert '<amelioration section="contexte"' in context and "validee" in context
    assert "<proposition_initiale>Les ménages" in context and "politique PSEA" in context
    assert "<tdr_approuve" in context
    assert "savoir_faire_organisation" in fake_llm.calls[-1]["system"]
    used = {
        i["kind"]: i["used_count"] for i in (await client.get(knowledge, headers=h)).json()["items"]
    }
    assert used == {"edit": 1, "approved": 1}


async def test_upload_model_and_context_notes_and_switch(
    client: AsyncClient,
    fake_llm: FakeLLM,  # noqa: F811
) -> None:
    ctx, base, nodes = await setup(client)
    h, knowledge = ctx["headers"], f"/api/v1/orgs/{ctx['org_id']}/tor-knowledge"
    model = word_file(
        [
            ("Heading 1", "Contexte et justification"),
            ("Normal", "Rappeler le problème, les zones et les groupes cibles."),
            ("Heading 1", "Objectifs"),
            ("Normal", "Un objectif général et trois objectifs spécifiques."),
            ("Heading 1", "Budget détaillé"),
            ("Normal", "Tableau des coûts."),
            ("Heading 1", "Mesures de sauvegarde"),
            ("Normal", "Politique PSEA, consentement éclairé, mécanisme de plainte."),
        ]
    )
    r = await client.post(
        f"{knowledge}/upload",
        headers=h,
        files={"file": ("TdR type ECHO.docx", model, "application/octet-stream")},
        data={"use_as": "model"},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["item"]["kind"] == "reference" and body["item"]["use_as"] == "model"
    assert body["template"]["sections"] == 4 and body["template"]["is_default"] is True
    template = next(
        t
        for t in (await client.get(f"/api/v1/orgs/{ctx['org_id']}/templates", headers=h)).json()
        if t["id"] == body["template"]["id"]
    )
    assert [s["key"] for s in template["sections"]] == [
        "contexte",
        "objectifs",
        "budget",
        "mesures_de_sauvegarde",
    ]
    assert "Politique PSEA" in template["sections"][3]["guidance"]

    text = "Leçons de la phase 1 : les AVEC préfèrent des sessions le samedi.\n" * 3
    r = await client.post(
        f"{knowledge}/upload",
        headers=h,
        files={"file": ("ancien TdR.txt", text.encode(), "text/plain")},
    )
    assert r.status_code == 201 and r.json()["item"]["use_as"] == "context"
    r = await client.post(
        f"{knowledge}/notes", headers=h, json={"content": "Toujours citer la politique PSEA."}
    )
    assert r.status_code == 201
    r = await client.post(
        f"{knowledge}/notes",
        headers=h,
        json={"content": "Format exigé par USAID.", "donor": "USAID"},
    )
    assert r.status_code == 201

    # Image : refusée ; document vide : refusé.
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    r = await client.post(f"{knowledge}/upload", headers=h, files={"file": ("a.png", png)})
    assert r.status_code == 415
    r = await client.post(
        f"{knowledge}/upload", headers=h, files={"file": ("vide.txt", b"court", "text/plain")}
    )
    assert r.status_code == 422

    job = await generate(client, ctx, base, nodes["activity"]["id"])
    context = fake_llm.calls[-1]["content"][0]["text"]
    # Le modèle de sections créé garde le texte du document : joint une seule fois.
    assert '<document_modele fichier="TdR type ECHO.docx">' in context
    assert "<modele " not in context and "Politique PSEA, consentement" in context
    assert "<consigne>Toujours citer la politique PSEA.</consigne>" in context
    assert "USAID" not in context  # consigne réservée aux projets d'un autre bailleur
    assert '<reference titre="ancien TdR.txt">' in context
    assert job["result"]["knowledge"] == 2
    # Le modèle importé est devenu le modèle par défaut : ses sections sont demandées.
    assert (
        "- mesures_de_sauvegarde : Mesures de sauvegarde"
        in fake_llm.calls[-1]["content"][1]["text"]
    )

    # Couper l'apprentissage : les améliorations ne sont plus retenues, les imports restent.
    assert (
        await client.put(f"{knowledge}/learning", headers=h, json={"enabled": False})
    ).status_code == 200
    tor = (await client.get(f"{base}/tors/{job['result']['tor_id']}", headers=h)).json()
    tor["sections"][0]["content"] = RICHER
    await client.put(
        f"{base}/tors/{tor['id']}",
        headers=h,
        json={"title": tor["title"], "sections": tor["sections"]},
    )
    items = (await client.get(knowledge, headers=h)).json()
    assert items["learning"] is False
    assert {i["kind"] for i in items["items"]} == {"reference", "note"}

    # Retirer un élément de l'usage, puis l'oublier.
    note = next(i for i in items["items"] if i["kind"] == "note" and not i["donor"])
    r = await client.patch(f"{knowledge}/{note['id']}", headers=h, json={"active": False})
    assert r.json()["active"] is False
    r = await client.patch(f"{knowledge}/{note['id']}", headers=h, json={"use_as": "model"})
    assert r.status_code == 422
    await generate(client, ctx, base, nodes["activity"]["id"])
    assert "Toujours citer" not in fake_llm.calls[-1]["content"][0]["text"]
    assert (await client.delete(f"{knowledge}/{note['id']}", headers=h)).status_code == 204


async def test_rights_and_isolation(client: AsyncClient) -> None:
    ctx, _, _ = await setup(client)
    knowledge = f"/api/v1/orgs/{ctx['org_id']}/tor-knowledge"
    r = await client.post(f"{knowledge}/notes", headers=ctx["headers"], json={"content": "Note A"})
    note = r.json()

    await add_member(client, ctx, "meal@example.org", "meal_officer")
    meal = await login(client, "meal@example.org")
    assert (
        await client.post(f"{knowledge}/notes", headers=meal, json={"content": "Bien noté"})
    ).status_code == 201
    assert (
        await client.put(f"{knowledge}/learning", headers=meal, json={"enabled": False})
    ).status_code == 403

    await add_member(client, ctx, "finance@example.org", "finance")
    finance = await login(client, "finance@example.org")
    assert (await client.get(knowledge, headers=finance)).status_code == 200
    assert (
        await client.post(f"{knowledge}/notes", headers=finance, json={"content": "Non"})
    ).status_code == 403
    assert (await client.delete(f"{knowledge}/{note['id']}", headers=finance)).status_code == 403

    await add_member(client, ctx, "terrain@example.org", "field_agent")
    field = await login(client, "terrain@example.org")
    assert (await client.get(knowledge, headers=field)).status_code == 403

    other = await register(client, "autre@example.org")
    foreign = f"/api/v1/orgs/{other['org_id']}/tor-knowledge"
    assert (await client.get(foreign, headers=other["headers"])).json()["items"] == []
    assert (
        await client.get(f"{foreign}/{note['id']}", headers=other["headers"])
    ).status_code == 404
    assert (
        await client.get(f"{knowledge}/{note['id']}", headers=other["headers"])
    ).status_code == 404


def test_outline_from_plain_text() -> None:
    text = (
        "TERMES DE RÉFÉRENCE\n1. Contexte\nLe projet couvre Rutshuru.\n2. Objectifs\n- former\n"
        "3) Budget\nVoir tableau.\nII. Livrables\nRapport final.\n"
    )
    parts = tor_knowledge.outline(text.encode(), "txt", text)
    assert [title for title, _ in parts] == [
        "Termes de référence",
        "Contexte",
        "Objectifs",
        "Budget",
        "Livrables",
    ]
    assert [s["key"] for s in tor_knowledge.template_sections(parts)][-2:] == [
        "budget",
        "livrables",
    ]
    assert tor_knowledge.outline(b"", "txt", "Un paragraphe sans titres.") == []


async def test_import_template_for_every_kind(client: AsyncClient) -> None:
    ctx = await register(client, "modeles@example.org")
    h, url = ctx["headers"], f"/api/v1/orgs/{ctx['org_id']}/templates/import"
    report = word_file(
        [
            ("Heading 1", "Résumé"),
            ("Normal", "Une demi-page pour le comité de pilotage."),
            ("Heading 1", "Participants"),
            ("Normal", "Tableau."),
            ("Heading 1", "Exécution budgétaire"),
            ("Normal", "Tableau."),
            ("Heading 1", "Leçons apprises"),
            ("Normal", "Trois leçons au plus, chacune avec sa recommandation."),
            ("Heading 1", "Photos"),
            ("Normal", "Deux photos légendées."),
        ]
    )
    r = await client.post(
        url,
        headers=h,
        files={"file": ("Rapport bailleur.docx", report, "application/octet-stream")},
        data={"kind": "report"},
    )
    assert r.status_code == 200, r.text
    proposal = r.json()
    assert proposal["kind"] == "report" and proposal["name"] == "Rapport bailleur"
    sections = {s["key"]: s for s in proposal["sections"]}
    assert list(sections) == ["resume", "participants", "budget", "lecons", "photos"]
    assert sections["participants"]["guidance"] == "" and sections["budget"]["guidance"] == ""
    assert "Trois leçons" in sections["lecons"]["guidance"]
    # Rien n'est enregistré tant que l'équipe n'a pas validé la proposition.
    assert (await client.get(f"/api/v1/orgs/{ctx['org_id']}/templates", headers=h)).json() == []
    r = await client.post(f"/api/v1/orgs/{ctx['org_id']}/templates", headers=h, json=proposal)
    assert r.status_code == 201, r.text

    text = "1. Summary\nShort.\n2. Indicator tracking\nTable.\n3. Budget execution\nTable.\n"
    r = await client.post(
        url,
        headers=h,
        files={"file": ("Quarterly.txt", text.encode() * 2, "text/plain")},
        data={"kind": "periodic"},
    )
    assert r.status_code == 200, r.text
    assert [s["key"] for s in r.json()["sections"]][:3] == ["resume", "indicateurs", "budget"]

    flat = "Un texte sans aucun titre, sur plusieurs lignes, qui ne dit rien de sa structure.\n" * 3
    r = await client.post(url, headers=h, files={"file": ("plat.txt", flat.encode(), "text/plain")})
    assert r.status_code == 422

    await add_member(client, ctx, "finance@example.org", "finance")
    finance = await login(client, "finance@example.org")
    r = await client.post(
        url, headers=finance, files={"file": ("Quarterly.txt", text.encode() * 2, "text/plain")}
    )
    assert r.status_code == 403


async def test_elaborate_section(client: AsyncClient, fake_llm: FakeLLM) -> None:  # noqa: F811
    ctx, base, nodes = await setup(client)
    h, knowledge = ctx["headers"], f"/api/v1/orgs/{ctx['org_id']}/tor-knowledge"
    job = await generate(client, ctx, base, nodes["activity"]["id"])
    url = f"{base}/tors/{job['result']['tor_id']}"

    r = await client.post(f"{url}/elaborate", headers=h, json={"section_key": "budget"})
    assert r.status_code == 422
    r = await client.post(
        f"{url}/elaborate",
        headers=h,
        json={"section_key": "methodologie", "instructions": "détailler le pré et post-test"},
    )
    assert r.status_code == 202, r.text
    done = (
        await client.get(f"/api/v1/orgs/{ctx['org_id']}/jobs/{r.json()['id']}", headers=h)
    ).json()
    assert done["status"] == "succeeded", done["error"]
    assert done["result"]["section_key"] == "methodologie"
    assert done["result"]["content"].startswith("### Démarche")
    call = fake_llm.calls[-1]
    assert "Section à approfondir : « Méthodologie et déroulement »" in call["content"][1]["text"]
    assert "détailler le pré et post-test" in call["content"][1]["text"]
    assert "A1.1.1 : Former 30 AVEC" in call["content"][0]["text"]
    # Rien n'est enregistré avant que la personne garde la proposition.
    tor = (await client.get(url, headers=h)).json()
    assert tor["version"] == 1

    # Gardée telle quelle : nouvelle version notée, mais pas apprise comme amélioration.
    for section in tor["sections"]:
        if section["key"] == "methodologie":
            section["content"] = done["result"]["content"]
    r = await client.put(
        url,
        headers=h,
        json={"title": tor["title"], "sections": tor["sections"], "from_traceo": ["methodologie"]},
    )
    assert r.status_code == 200 and r.json()["version"] == 2
    assert (await client.get(knowledge, headers=h)).json()["items"] == []
    versions = (await client.get(f"{url}/versions", headers=h)).json()
    assert versions[0]["note"] == "Section approfondie par Trasséo"

    await client.post(f"{url}/submit", headers=h)
    r = await client.post(f"{url}/elaborate", headers=h, json={"section_key": "methodologie"})
    assert r.status_code == 409


async def test_model_document_content_is_used(client: AsyncClient, fake_llm: FakeLLM) -> None:  # noqa: F811
    ctx, base, nodes = await setup(client)
    h = ctx["headers"]
    text = (
        "1. Contexte\nNotre paragraphe standard sur la cohésion sociale au Nord-Kivu.\n"
        "2. Objectifs\nUn objectif général, trois spécifiques.\n"
        "3. Méthodologie\nApproche Do No Harm et pré/post-test systématique.\n"
    )
    r = await client.post(
        f"/api/v1/orgs/{ctx['org_id']}/templates/import",
        headers=h,
        files={"file": ("TdR maison.txt", text.encode(), "text/plain")},
        data={"kind": "tor"},
    )
    assert r.status_code == 200, r.text
    proposal = r.json()
    assert proposal["source_name"] == "TdR maison.txt" and "Do No Harm" in proposal["source_text"]
    proposal["is_default"] = True
    r = await client.post(f"/api/v1/orgs/{ctx['org_id']}/templates", headers=h, json=proposal)
    assert r.status_code == 201, r.text
    saved = r.json()
    assert saved["source_name"] == "TdR maison.txt" and saved["source_chars"] == len(
        proposal["source_text"]
    )
    assert "source_text" not in saved

    await generate(client, ctx, base, nodes["activity"]["id"])
    context = fake_llm.calls[-1]["content"][0]["text"]
    assert '<document_modele fichier="TdR maison.txt">' in context and "Do No Harm" in context
    assert "son fond" in fake_llm.calls[-1]["system"]

    # Retirer le document : le modèle garde ses sections, Trasséo n'en reprend plus le fond.
    r = await client.patch(
        f"/api/v1/orgs/{ctx['org_id']}/templates/{saved['id']}",
        headers=h,
        json={"source_name": "", "source_text": ""},
    )
    assert r.json()["source_chars"] == 0
    await generate(client, ctx, base, nodes["activity"]["id"])
    assert "<document_modele" not in fake_llm.calls[-1]["content"][0]["text"]

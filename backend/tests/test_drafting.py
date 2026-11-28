"""Module Rédaction de projets (ticket #21, étape 2) : brouillons par sections, rédaction d'une
section par l'IA avec validation humaine, accès par l'option, isolement des données MEAL."""

import importlib
import pkgutil
from collections.abc import Iterator
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text

import app.llm.prompts as prompts_pkg
from app.core.db import Base
from app.llm.client import set_llm
from app.llm.prompts import common
from tests.conftest import owner_engine, register
from tests.fake_llm import FakeLLM
from tests.test_addons import buy, pay_plan
from tests.test_organizations import add_member, login

# Tables que le module peut écrire : les siennes, et la trace commune (tâches, IA, audit).
MODULE_TABLES = {"drafts", "draft_sections", "draft_section_versions"}
SHARED_TABLES = {"jobs", "ai_calls", "audit_logs"}


@pytest.fixture
def fake_llm() -> Iterator[FakeLLM]:
    llm = FakeLLM()
    set_llm(llm)
    yield llm
    set_llm(None)


def url(ctx: dict[str, Any], path: str = "") -> str:
    return f"/api/v1/orgs/{ctx['org_id']}/drafting/drafts{path}"


async def with_option(client: AsyncClient, email: str = "redac@x.org") -> dict[str, Any]:
    ctx = await register(client, email)
    await pay_plan(client, ctx, "team")
    r = await buy(client, ctx)
    assert r.status_code == 200, r.text
    return ctx


async def new_draft(client: AsyncClient, ctx: dict[str, Any], **body: Any) -> dict[str, Any]:
    r = await client.post(
        url(ctx),
        headers=ctx["headers"],
        json={
            "title": "Relance agricole à Rutshuru",
            "donor": "Fonds X",
            "zones": ["Rutshuru", " "],
            "target_groups": ["Ménages déplacés"],
            "budget_indicative": "250000",
            "duration_months": 18,
            "idea": "Semences et AVEC pour les ménages déplacés.",
            **body,
        },
    )
    assert r.status_code == 201, r.text
    return dict(r.json())


async def write(
    client: AsyncClient, ctx: dict[str, Any], draft: dict[str, Any], key: str, **body: Any
) -> dict[str, Any]:
    h = ctx["headers"]
    r = await client.post(url(ctx, f"/{draft['id']}/sections/{key}/write"), headers=h, json=body)
    assert r.status_code == 202, r.text
    job = (
        await client.get(f"/api/v1/orgs/{ctx['org_id']}/jobs/{r.json()['id']}", headers=h)
    ).json()
    assert job["status"] == "succeeded", job["error"]
    return dict(job)


async def row_counts() -> dict[str, int]:
    async with owner_engine.connect() as conn:
        return {
            t.name: int((await conn.execute(text(f"SELECT count(*) FROM {t.name}"))).scalar_one())
            for t in Base.metadata.sorted_tables
        }


async def test_module_needs_the_option_on_every_plan(client: AsyncClient) -> None:
    ctx = await register(client, "essai@x.org")
    body = {"title": "Projet"}
    # Pendant l'essai, puis avec une formule payée sans l'option : 402 partout.
    for _ in range(2):
        assert (await client.get(url(ctx), headers=ctx["headers"])).status_code == 402
        r = await client.post(url(ctx), headers=ctx["headers"], json=body)
        assert r.status_code == 402 and "Rédaction de projets" in r.json()["detail"]
        await pay_plan(client, ctx, "team")
    assert (await buy(client, ctx)).status_code == 200
    assert (await client.get(url(ctx), headers=ctx["headers"])).json() == []
    assert (await client.post(url(ctx), headers=ctx["headers"], json=body)).status_code == 201


async def test_draft_starts_from_the_template(client: AsyncClient) -> None:
    ctx = await with_option(client)
    draft = await new_draft(client, ctx)
    assert draft["zones"] == ["Rutshuru"] and draft["editable"] is True
    keys = [s["key"] for s in draft["sections"]]
    assert keys[0] == "contexte" and "cadre_logique" in keys and len(keys) == 11
    assert {s["state"] for s in draft["sections"]} == {"to_write"}

    note = await new_draft(client, ctx, kind="concept_note", language="en", title="Note")
    assert [s["title"] for s in note["sections"]][0] == "Context and rationale"
    assert len(note["sections"]) == 6

    listed = (await client.get(url(ctx), headers=ctx["headers"])).json()
    assert {d["title"] for d in listed} == {"Note", "Relance agricole à Rutshuru"}


async def test_ai_proposes_and_a_human_decides(client: AsyncClient, fake_llm: FakeLLM) -> None:
    ctx = await with_option(client)
    h = ctx["headers"]
    draft = await new_draft(client, ctx)
    before = await row_counts()

    await write(client, ctx, draft, "contexte", instructions="Insister sur la saison sèche")
    call = fake_llm.calls[0]
    assert common.UNTRUSTED_DATA in call["system"]
    context, ask = call["content"][0]["text"], call["content"][1]["text"]
    assert "Bailleur visé : Fonds X" in context and "Semences et AVEC" in context
    assert "- cadre_logique : Cadre logique" in context
    assert "Insister sur la saison sèche" in ask and "contexte" in ask

    section = (await client.get(url(ctx, f"/{draft['id']}"), headers=h)).json()["sections"][0]
    assert section["state"] == "proposed" and section["content"] == ""
    proposal = section["proposal"]
    assert "[à vérifier" in proposal["content"] and proposal["origin"] == "ai"
    assert proposal["to_verify"] == ["Nombre de ménages déplacés en 2026"]
    assert len(proposal["questions"]) == 3

    # Acceptée retouchée : le texte devient la version 1, d'origine « ai_edited ».
    r = await client.post(
        url(ctx, f"/{draft['id']}/sections/contexte/accept"),
        headers=h,
        json={"content": "Texte retouché."},
    )
    assert r.status_code == 200, r.text
    section = r.json()["sections"][0]
    assert (section["state"], section["content"], section["version"]) == (
        "validated",
        "Texte retouché.",
        1,
    )
    assert section["proposal"] is None

    # La section validée sert de contexte aux suivantes.
    await write(client, ctx, draft, "probleme")
    assert '<section_validee key="contexte"' in fake_llm.calls[1]["content"][0]["text"]

    # Une réécriture rejetée laisse le texte validé en place.
    await write(client, ctx, draft, "contexte")
    assert "<version_actuelle>\nTexte retouché." in fake_llm.calls[2]["content"][0]["text"]
    r = await client.post(url(ctx, f"/{draft['id']}/sections/contexte/reject"), headers=h)
    section = r.json()["sections"][0]
    assert (section["state"], section["content"]) == ("validated", "Texte retouché.")
    r = await client.post(url(ctx, f"/{draft['id']}/sections/contexte/reject"), headers=h)
    assert r.status_code == 409

    # Texte écrit à la main par un responsable : validé d'emblée.
    r = await client.put(
        url(ctx, f"/{draft['id']}/sections/contexte"), headers=h, json={"content": "À la main."}
    )
    assert r.json()["sections"][0]["version"] == 2
    versions = (
        await client.get(url(ctx, f"/{draft['id']}/sections/contexte/versions"), headers=h)
    ).json()
    assert [(v["version"], v["origin"]) for v in versions] == [(2, "human"), (1, "ai_edited")]

    # Le module n'écrit dans aucune table MEAL.
    after = await row_counts()
    changed = {t for t in after if after[t] != before[t]}
    assert changed <= MODULE_TABLES | SHARED_TABLES, changed - MODULE_TABLES - SHARED_TABLES


async def test_one_credit_per_section(client: AsyncClient, fake_llm: FakeLLM) -> None:
    ctx = await with_option(client)
    draft = await new_draft(client, ctx)
    for key in ("contexte", "probleme", "contexte"):  # l'option de test inclut 3 crédits
        await write(client, ctx, draft, key)
    r = await client.post(
        url(ctx, f"/{draft['id']}/sections/objectifs/write"), headers=ctx["headers"], json={}
    )
    assert r.status_code == 402 and "3 crédits" in r.json()["detail"]
    assert len(fake_llm.calls) == 3


async def test_roles(client: AsyncClient, fake_llm: FakeLLM) -> None:
    ctx = await with_option(client)
    draft = await new_draft(client, ctx)
    section = url(ctx, f"/{draft['id']}/sections/contexte")

    await add_member(client, ctx, "terrain@x.org", "field_agent")
    field = await login(client, "terrain@x.org")
    assert (await client.get(url(ctx), headers=field)).status_code == 403

    for email, role in (("lecteur@x.org", "viewer"), ("finance@x.org", "finance")):
        await add_member(client, ctx, email, role)
        reader = await login(client, email)
        assert (await client.get(url(ctx, f"/{draft['id']}"), headers=reader)).status_code == 200
        r = await client.put(section, headers=reader, json={"content": "x"})
        assert r.status_code == 403

    # Le chargé MEAL rédige ; ses textes attendent la validation d'un responsable.
    await add_member(client, ctx, "meal@x.org", "meal_officer")
    meal = await login(client, "meal@x.org")
    assert (await client.post(url(ctx), headers=meal, json={"title": "Sien"})).status_code == 201
    r = await client.put(section, headers=meal, json={"content": "Proposé par le MEAL."})
    proposed = r.json()["sections"][0]
    assert (proposed["state"], proposed["proposal"]["origin"]) == ("proposed", "human")
    r = await client.post(f"{section}/write", headers=meal, json={})
    assert r.status_code == 202
    assert (await client.post(f"{section}/accept", headers=meal, json={})).status_code == 403
    assert (await client.delete(url(ctx, f"/{draft['id']}"), headers=meal)).status_code == 403
    r = await client.patch(url(ctx, f"/{draft['id']}"), headers=meal, json={"status": "archived"})
    assert r.status_code == 403

    # Archivé par un responsable : plus rien ne s'écrit avant réouverture.
    h = ctx["headers"]
    r = await client.patch(url(ctx, f"/{draft['id']}"), headers=h, json={"status": "archived"})
    assert r.json()["status"] == "archived"
    assert (await client.put(section, headers=h, json={"content": "x"})).status_code == 409
    r = await client.patch(url(ctx, f"/{draft['id']}"), headers=h, json={"status": "in_progress"})
    assert r.status_code == 200
    assert (await client.delete(url(ctx, f"/{draft['id']}"), headers=h)).status_code == 204


async def test_isolation(client: AsyncClient) -> None:
    ctx = await with_option(client)
    draft = await new_draft(client, ctx)
    other = await with_option(client, "autre@x.org")
    assert (
        await client.get(url(ctx, f"/{draft['id']}"), headers=other["headers"])
    ).status_code == 404
    foreign = url(other, f"/{draft['id']}")
    assert (await client.get(foreign, headers=other["headers"])).status_code == 404
    assert (await client.get(url(other), headers=other["headers"])).json() == []


async def test_drafts_stay_readable_after_the_option_is_withdrawn(client: AsyncClient) -> None:
    ctx = await with_option(client)
    h = ctx["headers"]
    draft = await new_draft(client, ctx)
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("UPDATE subscriptions SET addons = '{}'::jsonb WHERE organization_id = :org"),
            {"org": ctx["org_id"]},
        )
    assert len((await client.get(url(ctx), headers=h)).json()) == 1
    read = (await client.get(url(ctx, f"/{draft['id']}"), headers=h)).json()
    assert read["editable"] is False and len(read["sections"]) == 11
    r = await client.put(
        url(ctx, f"/{draft['id']}/sections/contexte"), headers=h, json={"content": "x"}
    )
    assert r.status_code == 402
    assert (await client.post(url(ctx), headers=h, json={"title": "x"})).status_code == 402
    assert (await client.delete(url(ctx, f"/{draft['id']}"), headers=h)).status_code == 402


def test_every_prompt_carries_the_anti_injection_rule() -> None:
    for module in pkgutil.iter_modules(prompts_pkg.__path__):
        if module.name == "common":
            continue
        prompt = importlib.import_module(f"app.llm.prompts.{module.name}")
        assert common.UNTRUSTED_DATA in prompt.SYSTEM, module.name

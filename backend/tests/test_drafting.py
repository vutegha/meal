"""Rédaction de projets : brouillons par sections, propositions et validation humaine."""

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import SessionLocal, bind_org
from app.llm.client import set_llm
from app.llm.prompts import drafting_section
from app.services import billing
from app.services.ai import budget_reached, month_cost
from tests.conftest import owner_engine, register
from tests.fake_llm import SECTION_TEXT, FakeLLM
from tests.test_addons import ADDON, buy, pay_plan
from tests.test_billing import billing_of
from tests.test_organizations import add_member, login
from tests.test_tor import fake_llm  # noqa: F401

__all__ = ["fake_llm"]

DRAFT = {
    "title": "Eau potable à Kiwanja",
    "donor": "Union européenne",
    "language": "fr",
    "brief": "Réhabiliter les points d'eau de Kiwanja et former les comités de gestion.",
}


async def with_option(client: AsyncClient, email: str = "pm@example.org") -> dict[str, Any]:
    """Une organisation en formule payée, avec l'option de rédaction."""
    ctx = await register(client, email)
    await pay_plan(client, ctx, "team")
    assert (await buy(client, ctx)).status_code == 200
    return ctx


def drafts_url(ctx: dict[str, Any], path: str = "") -> str:
    return f"/api/v1/orgs/{ctx['org_id']}/drafting/drafts{path}"


async def create_draft(client: AsyncClient, ctx: dict[str, Any], **changes: Any) -> dict[str, Any]:
    r = await client.post(drafts_url(ctx), headers=ctx["headers"], json={**DRAFT, **changes})
    assert r.status_code == 201, r.text
    return dict(r.json())


async def read_draft(client: AsyncClient, ctx: dict[str, Any], draft_id: str) -> dict[str, Any]:
    r = await client.get(drafts_url(ctx, f"/{draft_id}"), headers=ctx["headers"])
    assert r.status_code == 200, r.text
    return dict(r.json())


async def generate(
    client: AsyncClient, ctx: dict[str, Any], section_url: str, instructions: str = ""
) -> dict[str, Any]:
    """Lance la rédaction d'une section par l'IA et renvoie la tâche terminée."""
    r = await client.post(
        f"{section_url}/generate", headers=ctx["headers"], json={"instructions": instructions}
    )
    assert r.status_code == 202, r.text
    job = await client.get(
        f"/api/v1/orgs/{ctx['org_id']}/jobs/{r.json()['id']}", headers=ctx["headers"]
    )
    return dict(job.json())


async def test_draft_is_written_and_validated_by_sections(client: AsyncClient) -> None:
    ctx = await with_option(client)
    h = ctx["headers"]
    draft = await create_draft(client, ctx)
    assert (draft["title"], draft["donor"], draft["language"]) == (
        "Eau potable à Kiwanja",
        "Union européenne",
        "fr",
    )
    sections = draft["sections"]
    assert len(sections) == 11
    assert [s["position"] for s in sections] == list(range(1, 12))
    assert sections[0]["key"] == "context"
    assert sections[0]["title"] == "Contexte et justification"
    assert sections[0]["guidance"].startswith("Situation de la zone")
    assert {s["status"] for s in sections} == {"todo"}
    assert all(s["content"] == "" and s["proposal"] is None for s in sections)

    [summary] = (await client.get(drafts_url(ctx), headers=h)).json()
    assert (summary["id"], summary["sections"], summary["validated"], summary["proposed"]) == (
        draft["id"],
        11,
        0,
        0,
    )

    section_url = drafts_url(ctx, f"/{draft['id']}/sections/{sections[0]['id']}")
    # Rien à valider ni à écarter tant qu'il n'y a pas de proposition.
    assert (await client.post(f"{section_url}/accept", headers=h)).status_code == 409
    assert (await client.post(f"{section_url}/reject", headers=h)).status_code == 409
    for empty in ("", "   \n"):
        r = await client.put(f"{section_url}/proposal", headers=h, json={"content": empty})
        assert r.status_code == 422

    # Un texte écrit à la main est une proposition : il n'entre dans le document qu'une fois validé.
    r = await client.put(
        f"{section_url}/proposal", headers=h, json={"content": "  Kiwanja manque d'eau potable.  "}
    )
    assert r.status_code == 200, r.text
    section = r.json()
    assert (section["status"], section["content"]) == ("proposed", "")
    proposal = section["proposal"]
    assert (proposal["number"], proposal["origin"], proposal["state"]) == (1, "user", "proposed")
    assert proposal["content"] == "Kiwanja manque d'eau potable."
    assert (proposal["to_verify"], proposal["questions"], proposal["instructions"]) == ([], [], "")
    [summary] = (await client.get(drafts_url(ctx), headers=h)).json()
    assert (summary["validated"], summary["proposed"]) == (0, 1)

    r = await client.post(f"{section_url}/accept", headers=h)
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["content"], r.json()["proposal"]) == (
        "validated",
        "Kiwanja manque d'eau potable.",
        None,
    )

    # Une nouvelle proposition écartée laisse le texte validé en place.
    r = await client.put(f"{section_url}/proposal", headers=h, json={"content": "Autre version."})
    assert (r.json()["status"], r.json()["content"]) == (
        "proposed",
        "Kiwanja manque d'eau potable.",
    )
    r = await client.post(f"{section_url}/reject", headers=h)
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["content"], r.json()["proposal"]) == (
        "validated",
        "Kiwanja manque d'eau potable.",
        None,
    )

    # Une proposition restée sans réponse est remplacée par la suivante : remplacée, pas écartée.
    await client.put(f"{section_url}/proposal", headers=h, json={"content": "Troisième version."})
    await client.put(f"{section_url}/proposal", headers=h, json={"content": "Quatrième version."})
    versions = (await client.get(f"{section_url}/versions", headers=h)).json()
    assert [(v["number"], v["state"]) for v in versions] == [
        (4, "proposed"),
        (3, "superseded"),
        (2, "rejected"),
        (1, "accepted"),
    ]
    assert versions[0]["content"] == "Quatrième version."

    current = await read_draft(client, ctx, draft["id"])
    assert current["sections"][0]["proposal"]["number"] == 4
    assert [s["status"] for s in current["sections"]][:2] == ["proposed", "todo"]
    [summary] = (await client.get(drafts_url(ctx), headers=h)).json()
    assert (summary["validated"], summary["proposed"]) == (0, 1)

    # Le cadrage se corrige ; les sections gardent leur texte.
    r = await client.put(
        drafts_url(ctx, f"/{draft['id']}"),
        headers=h,
        json={**DRAFT, "title": "Eau et assainissement à Kiwanja", "donor": ""},
    )
    assert r.status_code == 200, r.text
    assert (r.json()["title"], r.json()["donor"]) == ("Eau et assainissement à Kiwanja", "")
    assert r.json()["sections"][0]["content"] == "Kiwanja manque d'eau potable."

    # Un document en anglais reçoit le gabarit anglais.
    english = await create_draft(client, ctx, title="Safe water in Kiwanja", language="en")
    assert english["sections"][0]["title"] == "Context and rationale"
    listed = (await client.get(drafts_url(ctx), headers=h)).json()
    assert [d["id"] for d in listed] == [english["id"], draft["id"]]

    unknown = "00000000-0000-0000-0000-000000000000"
    assert (await client.get(drafts_url(ctx, f"/{unknown}"), headers=h)).status_code == 404
    r = await client.get(drafts_url(ctx, f"/{draft['id']}/sections/{unknown}/versions"), headers=h)
    assert r.status_code == 404
    r = await client.post(drafts_url(ctx, f"/{draft['id']}/sections/{unknown}/accept"), headers=h)
    assert r.status_code == 404

    assert (await client.delete(drafts_url(ctx, f"/{draft['id']}"), headers=h)).status_code == 204
    assert (await client.get(drafts_url(ctx, f"/{draft['id']}"), headers=h)).status_code == 404
    audit = (await client.get(f"/api/v1/orgs/{ctx['org_id']}/audit", headers=h)).json()
    actions = [entry["action"] for entry in audit]
    for expected in (
        "drafting.draft_created",
        "drafting.section_validated",
        "drafting.section_rejected",
        "drafting.draft_updated",
        "drafting.draft_deleted",
    ):
        assert expected in actions


async def test_section_is_drafted_by_ai_then_validated(
    client: AsyncClient,
    fake_llm: FakeLLM,  # noqa: F811
) -> None:
    ctx = await with_option(client)
    h = ctx["headers"]
    org_id = UUID(ctx["org_id"])
    draft = await create_draft(client, ctx)
    first, second = draft["sections"][0], draft["sections"][1]
    first_url = drafts_url(ctx, f"/{draft['id']}/sections/{first['id']}")
    second_url = drafts_url(ctx, f"/{draft['id']}/sections/{second['id']}")

    job = await generate(client, ctx, first_url, "Insister sur les femmes cheffes de ménage")
    assert job["status"] == "succeeded", job["error"]
    assert job["result"]["section_id"] == first["id"]

    call = fake_llm.calls[0]
    assert call["system"] == drafting_section.SYSTEM
    assert call["model"] == get_settings().llm_model_drafting
    context, request = call["content"][0]["text"], call["content"][1]["text"]
    assert "Réhabiliter les points d'eau de Kiwanja" in context
    assert "Bailleur visé : Union européenne" in context
    assert "1. Contexte et justification" in context and "11. Capacité de l'organisation" in context
    assert "Sections déjà validées" not in context
    assert "Rédige la section « Contexte et justification »" in request
    assert "Insister sur les femmes cheffes de ménage" in request

    section = (await read_draft(client, ctx, draft["id"]))["sections"][0]
    assert (section["status"], section["content"]) == ("proposed", "")
    proposal = section["proposal"]
    assert (proposal["number"], proposal["origin"], proposal["state"]) == (1, "ai", "proposed")
    assert proposal["content"] == SECTION_TEXT.content
    assert proposal["to_verify"] == ["État des sources en 2026"]
    assert proposal["questions"] == ["Combien de ménages sont ciblés ?"]
    assert proposal["instructions"] == "Insister sur les femmes cheffes de ménage"

    # La rédaction est comptée sur les crédits de l'option, pas sur ceux de la formule.
    current = await billing_of(client, ctx)
    assert current["usage"]["credits_used_this_month"] == 0
    assert current["addons"][0]["credits_used_this_month"] == 1

    # Rien n'entre dans le document sans validation humaine.
    r = await client.post(f"{first_url}/accept", headers=h)
    assert (r.json()["status"], r.json()["content"]) == ("validated", SECTION_TEXT.content)

    # La section suivante est rédigée en cohérence avec ce qui est déjà validé.
    job = await generate(client, ctx, second_url)
    assert job["status"] == "succeeded", job["error"]
    context = fake_llm.calls[1]["content"][0]["text"]
    assert "## Sections déjà validées" in context
    assert "### Contexte et justification\nLes ménages de Kiwanja" in context
    assert "Consigne de la personne" not in fake_llm.calls[1]["content"][1]["text"]

    # Réécrire : la proposition en attente sert de point de départ et est remplacée.
    job = await generate(client, ctx, second_url, "Plus court")
    assert job["status"] == "succeeded", job["error"]
    request = fake_llm.calls[2]["content"][1]["text"]
    assert "Texte actuel de cette section" in request and "Plus court" in request
    versions = (await client.get(f"{second_url}/versions", headers=h)).json()
    assert [(v["number"], v["origin"], v["state"]) for v in versions] == [
        (2, "ai", "proposed"),
        (1, "ai", "superseded"),
    ]

    # Les crédits de l'option du mois sont épuisés (3 dans les tests) : l'appel n'est pas tenté.
    job = await generate(client, ctx, second_url)
    assert job["status"] == "failed"
    assert "3 crédits du mois de l'option" in job["error"]
    assert len(fake_llm.calls) == 3
    async with SessionLocal() as session:
        await bind_org(session, org_id)
        # La formule garde ses propres crédits.
        assert await billing.ai_block_reason(session, org_id, "tor_generation") is None
    audit = (await client.get(f"/api/v1/orgs/{ctx['org_id']}/audit", headers=h)).json()
    actions = [entry["action"] for entry in audit]
    assert "ai.drafting_section_started" in actions and "drafting.section_generated" in actions


async def test_ai_failures_leave_the_section_untouched(client: AsyncClient) -> None:
    ctx = await with_option(client)
    h = ctx["headers"]
    draft = await create_draft(client, ctx)
    section_url = drafts_url(ctx, f"/{draft['id']}/sections/{draft['sections'][0]['id']}")

    set_llm(FakeLLM(error="Service IA injoignable. Vérifiez la connexion réseau."))
    try:
        job = await generate(client, ctx, section_url)
    finally:
        set_llm(None)
    assert job["status"] == "failed"
    assert job["error"] == "Service IA injoignable. Vérifiez la connexion réseau."

    # IA désactivée pour l'espace : aucun texte ne part chez le fournisseur.
    llm = FakeLLM()
    set_llm(llm)
    try:
        await client.patch(
            f"/api/v1/orgs/{ctx['org_id']}/privacy", headers=h, json={"ai_enabled": False}
        )
        job = await generate(client, ctx, section_url)
    finally:
        set_llm(None)
    assert job["status"] == "failed" and "désactivée" in job["error"]
    assert llm.calls == []

    section = (await read_draft(client, ctx, draft["id"]))["sections"][0]
    assert (section["status"], section["proposal"]) == ("todo", None)
    assert (await client.get(f"{section_url}/versions", headers=h)).json() == []
    # Un appel en échec ne consomme pas de crédit.
    assert (await billing_of(client, ctx))["addons"][0]["credits_used_this_month"] == 0


async def test_option_has_its_own_spending_cap(
    client: AsyncClient,
    fake_llm: FakeLLM,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = await with_option(client)
    org_id = UUID(ctx["org_id"])
    draft = await create_draft(client, ctx)
    section_url = drafts_url(ctx, f"/{draft['id']}/sections/{draft['sections'][0]['id']}")
    monkeypatch.setattr(get_settings(), "drafting_addon_monthly_budget_usd", Decimal("0.05"))

    assert (await generate(client, ctx, section_url))["status"] == "succeeded"
    async with SessionLocal() as session:
        await bind_org(session, org_id)
        # Le coût de la rédaction ne pèse que sur le plafond de l'option.
        assert await month_cost(session, org_id) == Decimal("0.079")
        assert await month_cost(session, org_id, only=billing.DRAFTING_PURPOSES) == Decimal("0.079")
        assert await month_cost(session, org_id, excluding=billing.ADDON_PURPOSES) == 0
        assert await billing.ai_cap(session, org_id, "drafting_section") == Decimal("0.05")
        assert await billing.ai_cap(session, org_id, "tor_generation") == Decimal("50")
        assert await billing.ai_cap(session, org_id) == Decimal("50")
        assert await budget_reached(session, org_id, "drafting_section") == Decimal("0.05")
        assert await budget_reached(session, org_id, "tor_generation") is None

        # Le plafond du serveur, lui, compte toute la dépense IA de l'espace, rédaction comprise.
        monkeypatch.setattr(get_settings(), "ai_monthly_budget_usd", 0.06)
        assert await budget_reached(session, org_id, "tor_generation") == Decimal("0.06")
        monkeypatch.setattr(get_settings(), "ai_monthly_budget_usd", 0)

    # Plafond de l'option atteint : l'appel suivant n'est pas tenté.
    job = await generate(client, ctx, section_url)
    assert job["status"] == "failed" and "plafond" in job["error"]
    assert len(fake_llm.calls) == 1

    # Consommation IA de l'espace : la rédaction figure dans le détail par usage, pas dans la
    # dépense rapportée au plafond de la formule.
    usage = (
        await client.get(f"/api/v1/orgs/{ctx['org_id']}/ai/usage", headers=ctx["headers"])
    ).json()
    assert (Decimal(usage["month_cost_usd"]), usage["calls_this_month"]) == (0, 0)
    assert Decimal(usage["monthly_budget_usd"]) == 50
    assert [(row["key"], row["calls"]) for row in usage["by_purpose"]] == [("drafting_section", 1)]


async def test_writing_requires_the_option_but_reading_does_not(client: AsyncClient) -> None:
    ctx = await register(client, "sans-option@example.org")
    h = ctx["headers"]
    await pay_plan(client, ctx, "team")
    assert (await client.get(drafts_url(ctx), headers=h)).json() == []
    r = await client.post(drafts_url(ctx), headers=h, json=DRAFT)
    assert r.status_code == 402
    assert "option « Rédaction de projets »" in r.json()["detail"]

    assert (await buy(client, ctx)).status_code == 200
    draft = await create_draft(client, ctx)
    section_url = drafts_url(ctx, f"/{draft['id']}/sections/{draft['sections'][0]['id']}")
    r = await client.put(f"{section_url}/proposal", headers=h, json={"content": "Texte."})
    assert r.status_code == 200

    # L'option arrive à son terme : les brouillons restent lisibles, plus rien ne s'écrit.
    ended = {
        ADDON: {
            "cycle": "monthly",
            "current_period_end": (datetime.now(UTC) - timedelta(days=1)).isoformat(),
            "cancel_at_period_end": False,
        }
    }
    async with owner_engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE subscriptions SET addons = CAST(:addons AS jsonb) "
                "WHERE organization_id = :org"
            ),
            {"addons": json.dumps(ended), "org": ctx["org_id"]},
        )
    assert (await billing_of(client, ctx))["addons"][0]["status"] == "expired"
    assert len((await client.get(drafts_url(ctx), headers=h)).json()) == 1
    assert (await read_draft(client, ctx, draft["id"]))["sections"][0]["status"] == "proposed"
    assert (await client.get(f"{section_url}/versions", headers=h)).status_code == 200
    blocked = [
        await client.post(drafts_url(ctx), headers=h, json=DRAFT),
        await client.put(drafts_url(ctx, f"/{draft['id']}"), headers=h, json=DRAFT),
        await client.put(f"{section_url}/proposal", headers=h, json={"content": "Suite."}),
        await client.post(f"{section_url}/generate", headers=h, json={"instructions": ""}),
        await client.post(f"{section_url}/accept", headers=h),
        await client.post(f"{section_url}/reject", headers=h),
    ]
    assert [r.status_code for r in blocked] == [402] * 6
    # Supprimer ses brouillons reste possible sans l'option.
    assert (await client.delete(drafts_url(ctx, f"/{draft['id']}"), headers=h)).status_code == 204


async def test_roles_and_isolation(client: AsyncClient) -> None:
    ctx = await with_option(client, "admin@example.org")
    h = ctx["headers"]
    for email, role in (
        ("pm@example.org", "project_manager"),
        ("meal@example.org", "meal_officer"),
        ("finance@example.org", "finance"),
        ("lecteur@example.org", "viewer"),
        ("terrain@example.org", "field_agent"),
    ):
        await add_member(client, ctx, email, role)
    pm = await login(client, "pm@example.org")
    meal = await login(client, "meal@example.org")
    finance = await login(client, "finance@example.org")
    viewer = await login(client, "lecteur@example.org")
    field = await login(client, "terrain@example.org")

    # Le chargé MEAL rédige mais ne valide pas.
    r = await client.post(drafts_url(ctx), headers=meal, json=DRAFT)
    assert r.status_code == 201, r.text
    draft = r.json()
    draft_url = drafts_url(ctx, f"/{draft['id']}")
    section_url = f"{draft_url}/sections/{draft['sections'][0]['id']}"
    r = await client.put(f"{section_url}/proposal", headers=meal, json={"content": "Texte."})
    assert r.status_code == 200
    assert (await client.post(f"{section_url}/accept", headers=meal)).status_code == 403
    assert (await client.delete(draft_url, headers=meal)).status_code == 403

    # Finance et lecteur : lecture seule.
    for reader in (finance, viewer):
        assert (await client.get(drafts_url(ctx), headers=reader)).status_code == 200
        assert (await client.get(draft_url, headers=reader)).status_code == 200
        assert (await client.get(f"{section_url}/versions", headers=reader)).status_code == 200
        assert (await client.post(drafts_url(ctx), headers=reader, json=DRAFT)).status_code == 403
        r = await client.put(f"{section_url}/proposal", headers=reader, json={"content": "Non."})
        assert r.status_code == 403
        r = await client.post(f"{section_url}/generate", headers=reader, json={"instructions": ""})
        assert r.status_code == 403
        assert (await client.post(f"{section_url}/accept", headers=reader)).status_code == 403
        assert (await client.post(f"{section_url}/reject", headers=reader)).status_code == 403

    # L'agent de terrain n'a pas accès au module.
    assert (await client.get(drafts_url(ctx), headers=field)).status_code == 403
    assert (await client.get(draft_url, headers=field)).status_code == 403

    # Le chef de projet valide.
    r = await client.post(f"{section_url}/accept", headers=pm)
    assert r.status_code == 200 and r.json()["status"] == "validated"

    # Une autre organisation ne voit ni ne touche ce brouillon, même avec l'option.
    other = await with_option(client, "autre@example.org")
    assert (await client.get(drafts_url(other), headers=other["headers"])).json() == []
    foreign = drafts_url(other, f"/{draft['id']}")
    foreign_section = f"{foreign}/sections/{draft['sections'][0]['id']}"
    assert (await client.get(foreign, headers=other["headers"])).status_code == 404
    assert (await client.delete(foreign, headers=other["headers"])).status_code == 404
    r = await client.put(
        f"{foreign_section}/proposal", headers=other["headers"], json={"content": "Intrus."}
    )
    assert r.status_code == 404
    assert (await client.get(draft_url, headers=other["headers"])).status_code == 404
    assert (await client.get(draft_url, headers=h)).status_code == 200
    assert (await client.delete(draft_url, headers=pm)).status_code == 204

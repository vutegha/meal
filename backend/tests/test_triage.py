from typing import Any

from httpx import AsyncClient

from app.llm.privacy import pseudonymize
from app.models import FeedbackCategory
from app.schemas.accountability import FeedbackSuggestion
from tests.conftest import register
from tests.fake_llm import FakeLLM
from tests.test_organizations import add_member, login
from tests.test_sms import setup, webhook  # noqa: F401
from tests.test_tor import fake_llm  # noqa: F401

__all__ = ["fake_llm", "webhook"]


async def _notifications(client: AsyncClient, ctx: dict[str, Any], headers: Any) -> list[Any]:
    r = await client.get(f"/api/v1/orgs/{ctx['org_id']}/notifications", headers=headers)
    return list(r.json()["items"])


async def _sms_entry(client: AsyncClient, base: str, headers: Any) -> dict[str, Any]:
    entries = (await client.get(f"{base}/feedback", headers=headers)).json()["items"]
    return next(e for e in entries if e["channel"] == "sms")


def test_pseudonymize() -> None:
    text = "Appelez Mama au +243 99 000 0000 ou 0810000000, ou a.b@ong.org ; 5 000 FC en 2026."
    assert pseudonymize(text) == (
        "Appelez Mama au [téléphone] ou [téléphone], ou [e-mail] ; 5 000 FC en 2026."
    )


async def test_inbound_sms_is_triaged_and_alerts_managers(
    client: AsyncClient, webhook: str, fake_llm: FakeLLM
) -> None:
    ctx, base, _ = await setup(client)
    await add_member(client, ctx, "suivi@example.org", "meal_officer")
    officer = await login(client, "suivi@example.org")
    body = {
        "from": "+243810000000",
        "text": "KIW Le relais demande 5000 FC pour la liste, rappelez-moi au 0990000000",
        "id": "m1",
    }
    assert (await client.post(webhook, json=body)).status_code == 204

    # Numéro masqué avant l'envoi, et jamais le contact de la personne.
    sent = fake_llm.calls[-1]["content"][0]["text"]
    assert "0990000000" not in sent and "810000000" not in sent and "[téléphone]" in sent

    entry = await _sms_entry(client, base, ctx["headers"])
    # Une proposition seulement : la catégorie reste à qualifier, le retour confidentiel.
    assert entry["category"] == "other" and entry["sensitive"] is True
    triage = entry["ai_triage"]
    assert triage["category"] == "fraud" and triage["urgency"] == "high"
    assert triage["sensitive"] is True and triage["prompt_version"] == "feedback-v3"

    [alert] = await _notifications(client, ctx, ctx["headers"])
    assert alert["kind"] == "feedback_sensitive" and alert["urgent"] is True
    assert "reçu par SMS, probablement sensible" in alert["text"]
    assert "0990000000" not in alert["text"] and "relais" not in alert["text"]
    # Le chargé MEAL ne voit pas le retour confidentiel : il n'est pas prévenu.
    assert await _notifications(client, ctx, officer) == []

    # La réponse de la personne rejoint l'échange sans nouveau tri.
    calls = len(fake_llm.calls)
    reply = {"from": "+243810000000", "text": "Merci", "id": "m2"}
    assert (await client.post(webhook, json=reply)).status_code == 204
    assert len(fake_llm.calls) == calls


async def test_refusal_is_treated_as_sensitive(
    client: AsyncClient, webhook: str, fake_llm: FakeLLM
) -> None:
    ctx, base, _ = await setup(client)
    fake_llm.refuse = True
    body = {"from": "+243810000001", "text": "KIW (description de violences)", "id": "r1"}
    assert (await client.post(webhook, json=body)).status_code == 204
    entry = await _sms_entry(client, base, ctx["headers"])
    assert entry["ai_triage"]["refused"] is True and entry["ai_triage"]["urgency"] == "high"
    [alert] = await _notifications(client, ctx, ctx["headers"])
    assert alert["kind"] == "feedback_sensitive"

    # Même règle pour le bouton « ✨ » à la saisie : plus d'erreur 503.
    r = await client.post(
        f"{base}/feedback/classify",
        json={"description": "Description de violences"},
        headers=ctx["headers"],
    )
    assert r.status_code == 200
    assert r.json()["refused"] is True and r.json()["sensitive"] is True


async def test_ordinary_or_untriaged_feedback(
    client: AsyncClient, webhook: str, fake_llm: FakeLLM
) -> None:
    ctx, base, _ = await setup(client)
    fake_llm.outputs[FeedbackSuggestion] = FeedbackSuggestion(
        category=FeedbackCategory.SUGGESTION,
        sensitive=False,
        urgency="low",
        summary="Propose de distribuer le matin.",
        justification="Idée d'amélioration.",
    )
    body = {"from": "+243810000002", "text": "KIW Distribuez le matin svp", "id": "o1"}
    assert (await client.post(webhook, json=body)).status_code == 204
    [notice] = await _notifications(client, ctx, ctx["headers"])
    assert notice["kind"] == "feedback_received" and notice["urgent"] is False

    # IA désactivée par l'organisation : rien n'est envoyé, les responsables sont prévenus.
    r = await client.patch(
        f"/api/v1/orgs/{ctx['org_id']}/privacy",
        headers=ctx["headers"],
        json={"ai_enabled": False},
    )
    assert r.status_code == 200
    calls = len(fake_llm.calls)
    body = {"from": "+243810000003", "text": "KIW Autre message", "id": "o2"}
    assert (await client.post(webhook, json=body)).status_code == 204
    assert len(fake_llm.calls) == calls
    kinds = [n["kind"] for n in await _notifications(client, ctx, ctx["headers"])]
    assert kinds == ["feedback_received", "feedback_received"]


async def test_sensitive_feedback_recorded_in_the_field_alerts_managers(
    client: AsyncClient,
) -> None:
    ctx = await register(client, "pm@example.org")
    from tests.test_projects import create_project

    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    await add_member(client, ctx, "terrain@example.org", "field_agent")
    field = await login(client, "terrain@example.org")
    r = await client.post(
        f"{base}/feedback",
        headers=field,
        json={
            "channel": "field_visit",
            "category": "sexual_exploitation",
            "description": "Signalement recueilli lors de la visite.",
        },
    )
    assert r.status_code == 201, r.text
    [alert] = await _notifications(client, ctx, ctx["headers"])
    assert alert["kind"] == "feedback_sensitive"
    assert alert["text"].startswith("P1 : retour sensible RET-0001 enregistré")
    assert await _notifications(client, ctx, field) == []

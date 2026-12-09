"""Lot 2 MEAL : conditions, bornes, nouveaux types, revue, formulaire → indicateur."""

from typing import Any

from httpx import AsyncClient

from tests.conftest import register
from tests.test_projects import build_logframe, create_project

SURVEY: dict[str, Any] = {
    "title": "Enquête ménage AVEC",
    "fields": [
        {"key": "intro", "label": "Lisez le consentement à voix haute", "type": "note"},
        {
            "key": "sexe",
            "label": "Sexe du membre",
            "type": "select",
            "options": ["Femme", "Homme"],
            "required": True,
        },
        {"key": "membre", "label": "Membre d'une AVEC ?", "type": "yesno", "required": True},
        {
            "key": "epargne",
            "label": "Épargne du mois (USD)",
            "type": "number",
            "required": True,
            "min": 0,
            "max": 500,
            "show_if": [{"key": "membre", "op": "equals", "value": True}],
        },
        {"key": "heure", "label": "Heure de l'entretien", "type": "time"},
        {"key": "lieu", "label": "Position du ménage", "type": "geopoint"},
        {"key": "nom", "label": "Prénom", "type": "text", "min": 2, "max": 30},
    ],
}


async def _setup(client: AsyncClient) -> tuple[dict[str, Any], str, str, dict[str, Any]]:
    ctx = await register(client, "meal@lot2.org", "ONG Lot 2")
    project = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    form = (await client.post(f"{project}/forms", headers=ctx["headers"], json=SURVEY)).json()
    url = f"{project}/forms/{form['id']}"
    await client.patch(url, headers=ctx["headers"], json={"status": "published"})
    return ctx, project, url, form


async def test_conditions_bounds_and_new_types(client: AsyncClient) -> None:
    ctx, _, url, _ = await _setup(client)
    h = ctx["headers"]
    bad = {
        **SURVEY,
        "fields": [
            {
                "key": "a",
                "label": "A",
                "type": "text",
                "show_if": [{"key": "b", "op": "answered"}],
            },
            {"key": "b", "label": "B", "type": "text"},
        ],
    }
    r = await client.post(url.rsplit("/", 1)[0], headers=h, json=bad)
    assert r.status_code == 422 and "question précédente" in r.text

    async def send(answers: dict[str, Any]) -> Any:
        return await client.post(f"{url}/submissions", headers=h, json={"answers": answers})

    # Non-membre : la question d'épargne est masquée, donc ni exigée ni gardée.
    r = await send({"sexe": "Femme", "membre": False, "epargne": 99})
    assert r.status_code == 201, r.text
    assert "epargne" not in r.json()["answers"]
    # Membre : la question s'affiche et devient obligatoire, avec ses bornes.
    assert (await send({"sexe": "Femme", "membre": True})).status_code == 422
    r = await send({"sexe": "Femme", "membre": True, "epargne": 900})
    assert r.status_code == 422 and "maximale" in r.json()["detail"]
    r = await send({"sexe": "Femme", "membre": True, "epargne": 20, "nom": "A"})
    assert r.status_code == 422 and "caractères" in r.json()["detail"]
    r = await send({"sexe": "Homme", "membre": True, "epargne": 20, "heure": "25:00"})
    assert r.status_code == 422
    r = await send(
        {
            "sexe": "Homme",
            "membre": True,
            "epargne": 20,
            "heure": "09:30",
            "lieu": {"latitude": -1.6789, "longitude": 29.2345},
        }
    )
    assert r.status_code == 201, r.text
    assert r.json()["answers"]["lieu"] == {"latitude": -1.6789, "longitude": 29.2345}
    summary = (await client.get(f"{url}/summary", headers=h)).json()
    assert "intro" not in [f["key"] for f in summary["fields"]]


async def test_review_filters_duplicates_and_form_rule(client: AsyncClient) -> None:
    ctx, project, url, form = await _setup(client)
    h = ctx["headers"]
    ids = []
    for sexe, epargne in [("Femme", 10), ("Femme", 30), ("Homme", 5), ("Homme", 5)]:
        answers = {"sexe": sexe, "membre": True, "epargne": epargne}
        r = await client.post(
            f"{url}/submissions",
            headers=h,
            json={"answers": answers, "collected_at": "2026-03-10T10:00:00Z"},
        )
        ids.append(r.json()["id"])
    await client.post(
        f"{url}/submissions",
        headers=h,
        json={
            "answers": {"sexe": "Femme", "membre": False},
            "collected_at": "2026-03-11T10:00:00Z",
        },
    )

    r = await client.get(f"{url}/submissions?limit=2", headers=h)
    assert r.headers["x-total-count"] == "5" and len(r.json()) == 2
    doubles = (await client.get(f"{url}/submissions?duplicates=true", headers=h)).json()
    assert sorted(s["id"] for s in doubles) == sorted(ids[2:])
    assert all(s["possible_duplicate"] for s in doubles)

    review = f"{url}/submissions/{ids[3]}/review"
    assert (await client.post(review, headers=h, json={"status": "rejected"})).status_code == 422
    r = await client.post(review, headers=h, json={"status": "rejected", "comment": "Doublon"})
    assert r.json()["review_status"] == "rejected" and r.json()["reviewed_at"]
    r = await client.post(
        f"{url}/submissions/{ids[0]}/review", headers=h, json={"status": "validated"}
    )
    assert r.json()["review_status"] == "validated"
    rejected = (await client.get(f"{url}/submissions?review=rejected", headers=h)).json()
    assert [s["id"] for s in rejected] == [ids[3]]

    # Indicateur calculé depuis le formulaire : épargne totale des membres, ventilée par sexe.
    nodes = await build_logframe(client, ctx, project)
    indicator = (
        await client.post(
            f"{project}/indicators",
            headers=h,
            json={
                "node_id": nodes["output"]["id"],
                "name": "Épargne mobilisée",
                "disaggregations": ["Sexe"],
            },
        )
    ).json()
    rule = {
        "form_id": form["id"],
        "mode": "sum",
        "field": "epargne",
        "where": [{"key": "membre", "op": "equals", "value": True}],
        "split_by": "sexe",
        "dimension": "Sexe",
    }
    bad = {**rule, "field": "sexe"}
    r = await client.patch(
        f"{project}/indicators/{indicator['id']}", headers=h, json={"form_rule": bad}
    )
    assert r.status_code == 422
    r = await client.patch(
        f"{project}/indicators/{indicator['id']}", headers=h, json={"form_rule": rule}
    )
    assert r.status_code == 200 and r.json()["form_rule"]["field"] == "epargne"

    proposal_url = (
        f"{project}/indicators/{indicator['id']}/form-proposal"
        "?period_start=2026-03-01&period_end=2026-03-31"
    )
    proposal = (await client.get(proposal_url, headers=h)).json()
    # La réponse rejetée (Homme, 5) ne compte pas ; le non-membre est écarté par la condition.
    assert proposal["value"] == "45"
    assert proposal["breakdown"] == {"Sexe": {"Femme": "40", "Homme": "5"}}
    assert proposal["submissions"] == 3 and proposal["pending"] == 2
    # La proposition s'enregistre comme une saisie ordinaire, ventilation comprise.
    r = await client.post(
        f"{project}/indicators/{indicator['id']}/entries",
        headers=h,
        json={
            "period_start": "2026-03-01",
            "period_end": "2026-03-31",
            "value": proposal["value"],
            "source": proposal["source"],
            "breakdown": proposal["breakdown"],
        },
    )
    assert r.status_code == 201, r.text

    count_rule = {"form_id": form["id"], "mode": "count", "only_validated": True}
    await client.patch(
        f"{project}/indicators/{indicator['id']}", headers=h, json={"form_rule": count_rule}
    )
    assert (await client.get(proposal_url, headers=h)).json()["value"] == "1"

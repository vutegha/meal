from typing import Any

from httpx import AsyncClient

from tests.conftest import register
from tests.test_admin import platform_admin
from tests.test_showcase import png

ADMIN = "/api/v1/admin/showcase/case-studies"
PUBLIC = "/api/v1/public/case-studies"


def case(**extra: Any) -> dict[str, Any]:
    return {
        "organization": "ONG Exemple",
        "sector_fr": "Éducation",
        "location": "Beni, Nord-Kivu",
        "title_fr": "Un ITT trimestriel prêt en une matinée",
        "challenge_fr": "Le défi.",
        "solution_fr": "Ce qu'ils ont fait.",
        "metrics": [
            {
                "label_fr": " Préparation de l'ITT trimestriel ",
                "label_en": "Quarterly ITT preparation",
                "before": "3 jours",
                "after": "2 heures",
            }
        ],
        **extra,
    }


async def test_case_study_needs_consent_and_a_result(client: AsyncClient) -> None:
    h = (await platform_admin(client))["headers"]
    r = await client.post(ADMIN, headers=h, json=case(published=True))
    assert r.status_code == 201
    # Sans l'accord écrit de l'organisation, l'étude reste en brouillon.
    assert r.json()["published"] is False
    item = r.json()
    assert item["metrics"][0]["label_fr"] == "Préparation de l'ITT trimestriel"
    r = await client.put(
        f"{ADMIN}/{item['id']}", headers=h, json=case(consent=True, published=True, metrics=[])
    )
    assert r.status_code == 422
    assert (await client.get(PUBLIC)).json() == []

    r = await client.put(
        f"{ADMIN}/{item['id']}", headers=h, json=case(consent=True, published=True)
    )
    assert r.status_code == 200
    r = await client.put(
        f"{ADMIN}/{item['id']}/logo", headers=h, files={"file": ("l.png", png(), "image/png")}
    )
    assert r.json()["has_logo"] is True
    public = (await client.get(PUBLIC)).json()
    assert [c["title_fr"] for c in public] == ["Un ITT trimestriel prêt en une matinée"]
    assert (await client.get("/api/v1" + public[0]["logo_url"])).status_code == 200

    # Retirer l'accord dépublie l'étude.
    r = await client.put(f"{ADMIN}/{item['id']}", headers=h, json=case(published=True))
    assert r.json()["published"] is False
    assert (await client.get(PUBLIC)).json() == []
    assert (await client.delete(f"{ADMIN}/{item['id']}", headers=h)).status_code == 204


async def test_case_studies_admin_is_reserved(client: AsyncClient) -> None:
    ctx = await register(client, "cas@x.org")
    assert (await client.get(ADMIN, headers=ctx["headers"])).status_code == 404
    assert (await client.post(ADMIN, headers=ctx["headers"], json=case())).status_code == 404


async def test_usage_report_for_the_space_admin(client: AsyncClient) -> None:
    ctx = await register(client, "bilan@x.org")
    url = f"/api/v1/orgs/{ctx['org_id']}/usage-report"
    r = await client.get(url, headers=ctx["headers"], params={"months": 6})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["months"] == 6
    assert body["reports_approved"] == 0
    assert body["days_period_end_to_approval"] is None
    other = await register(client, "autre@x.org")
    assert (await client.get(url, headers=other["headers"])).status_code == 404
    r = await client.get(url, headers=ctx["headers"], params={"months": 40})
    assert r.status_code == 422

"""Lot « protection des données » : réponses personnelles masquées, conservation des réponses,
double authentification exigée par l'espace, mots de passe faibles refusés."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import system_session
from app.models import FormSubmission
from app.services import password_policy, retention
from tests.conftest import TEST_PASSWORD, register
from tests.test_organizations import add_member, login
from tests.test_projects import create_project

FORM: dict[str, Any] = {
    "title": "Enquête ménage",
    "fields": [
        {"key": "nom", "label": "Nom du chef de ménage", "type": "text", "personal": True},
        {"key": "taille", "label": "Taille du ménage", "type": "integer"},
        {
            "key": "membres",
            "label": "Membres",
            "type": "repeat",
            "fields": [
                {"key": "prenom", "label": "Prénom", "type": "text", "personal": True},
                {"key": "age", "label": "Âge", "type": "integer"},
            ],
        },
    ],
}


def test_weak_passwords() -> None:
    for weak in ["motdepasse1", "Azerty123", "12345678", "aaaaaaaa", "Password!", "abcdefgh"]:
        assert password_policy.is_weak(weak), weak
    for strong in [TEST_PASSWORD, " ".join(["le", "manguier", "de", "Kalehe"])]:
        assert not password_policy.is_weak(strong), strong
    assert password_policy.is_weak("serge2026!", "serge")


# Mot de passe trop courant, construit à l'exécution pour les scanners de secrets.
WEAK = "".join(["aze", "rty", "123"])


async def test_weak_password_refused(client: AsyncClient) -> None:
    r = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "faible@ong.org",
            "full_name": "Awa",
            "password": WEAK,
            "organization_name": "ONG",
        },
    )
    assert r.status_code == 422 and "trop facile" in r.text


async def test_personal_answers_masked_and_purged(client: AsyncClient) -> None:
    ctx = await register(client, "protection@ong.org", "ONG Protection")
    h = ctx["headers"]
    project = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    form = (await client.post(f"{project}/forms", headers=h, json=FORM)).json()
    url = f"{project}/forms/{form['id']}"
    await client.patch(url, headers=h, json={"status": "published"})
    answers = {"nom": "Aline M.", "taille": 4, "membres": [{"prenom": "Josué", "age": 9}]}
    old = (datetime.now(UTC) - timedelta(days=800)).isoformat()
    for collected in (old, None):
        r = await client.post(
            f"{url}/submissions", headers=h, json={"answers": answers, "collected_at": collected}
        )
        assert r.status_code == 201, r.text

    r = await client.get(f"{url}/submissions", headers=h)
    assert r.headers["X-Personal-Fields"] == "1"
    first = r.json()[0]["answers"]
    assert first["nom"] == "•••" and first["taille"] == 4
    assert first["membres"][0] == {"prenom": "•••", "age": 9}
    r = await client.get(f"{url}/submissions", headers=h, params={"personal": True})
    assert r.json()[0]["answers"]["nom"] == "Aline M."
    journal = (await client.get(f"/api/v1/orgs/{ctx['org_id']}/audit", headers=h)).json()
    items = journal["items"] if isinstance(journal, dict) else journal
    assert any(e["action"] == "form.personal_viewed" for e in items)

    # Conservation : 24 mois ; seule la réponse ancienne perd ses réponses personnelles.
    r = await client.patch(
        f"/api/v1/orgs/{ctx['org_id']}/privacy",
        headers=h,
        json={"form_personal_retention_months": 24},
    )
    assert r.status_code == 200 and r.json()["form_personal_retention_months"] == 24
    async with system_session() as session:
        counts = await retention.purge(session, date.today())
        assert counts["form_personal"] == {ctx["org_id"]: 1}
        rows = list(
            await session.scalars(select(FormSubmission).order_by(FormSubmission.collected_at))
        )
        assert rows[0].answers == {"taille": 4, "membres": [{"age": 9}]}
        assert rows[0].personal_purged_at is not None
        assert rows[1].answers["nom"] == "Aline M."
        assert (await retention.purge(session, date.today()))["form_personal"] == {}


async def test_mfa_policy(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = await register(client, "deuxfacteurs@ong.org", "ONG 2FA")
    h = ctx["headers"]
    org = f"/api/v1/orgs/{ctx['org_id']}"
    await add_member(client, ctx, "meal@deuxfacteurs.org", "meal_officer")
    await add_member(client, ctx, "agent@deuxfacteurs.org", "field_agent")
    meal = await login(client, "meal@deuxfacteurs.org")
    agent = await login(client, "agent@deuxfacteurs.org")
    r = await client.patch(f"{org}/privacy", headers=h, json={"mfa_policy": "sensitive"})
    assert r.status_code == 200
    me = (await client.get("/api/v1/auth/me", headers=meal)).json()
    assert me["mfa_recommended"] is True
    monkeypatch.setattr(get_settings(), "environment", "production")
    r = await client.get(f"{org}/projects", headers=meal)
    assert r.status_code == 403 and "double authentification" in r.json()["detail"]
    assert (await client.get(f"{org}/projects", headers=agent)).status_code == 200


async def test_refused_password_says_why_under_the_field(client: AsyncClient) -> None:
    """Mot de passe reprenant le nom : la raison précise, rattachée au champ, dans la langue."""
    body = {
        "email": "serge.vutegha@ong.org",
        "full_name": "Serge Vutegha",
        "organization_name": "ONG",
    }
    # Le nom de famille suivi de l'année, construit à l'exécution (scanners de secrets).
    body["password"] = body["full_name"].split()[1] + str(2026) + "!"
    r = await client.post("/api/v1/auth/register", json=body)
    assert r.status_code == 422
    [error] = r.json()["detail"]
    assert error["loc"] == ["body", "password"]
    assert "reprend presque tel quel votre nom" in error["msg"]
    r = await client.post("/api/v1/auth/register", json=body, headers={"Accept-Language": "en"})
    assert "almost exactly your name" in r.json()["detail"][0]["msg"]

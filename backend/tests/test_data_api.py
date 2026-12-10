"""API de lecture par jeton pour Power BI et Excel (comparaison C5)."""

import csv
import io

from httpx import AsyncClient
from sqlalchemy import select

from app.core.db import system_session
from app.models import ApiToken, AuditLog
from app.services import ratelimit
from tests.conftest import register
from tests.test_billing import set_subscription
from tests.test_data_protection import FORM
from tests.test_organizations import add_member, login
from tests.test_projects import create_project

DATA = "/api/v1/data"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_token_reads_flat_tables_without_personal_data(client: AsyncClient) -> None:
    ratelimit.clear_memory()
    ctx = await register(client, "api@ong.org", "ONG API")
    h = ctx["headers"]
    org = f"/api/v1/orgs/{ctx['org_id']}"
    # Formule Équipe (essai) : l'accès API est réservé à la formule Institution.
    assert (await client.get(f"{org}/api-tokens", headers=h)).status_code == 402
    await set_subscription(ctx["org_id"], plan="institution")
    p1 = await create_project(client, ctx, "P1")
    p2 = await create_project(client, ctx, "P2")
    project = f"{org}/projects/{p1}"
    form = (await client.post(f"{project}/forms", headers=h, json=FORM)).json()
    url = f"{project}/forms/{form['id']}"
    await client.patch(url, headers=h, json={"status": "published"})
    answers = {"nom": "Aline M.", "taille": 4, "membres": [{"prenom": "Josué", "age": 9}]}
    r = await client.post(
        f"{url}/submissions",
        headers=h,
        json={"answers": answers, "latitude": -3.391234, "longitude": 29.137456},
    )
    assert r.status_code == 201, r.text

    # Seul l'administrateur gère les jetons.
    await add_member(client, ctx, "pm@ong.org", "project_manager")
    pm = await login(client, "pm@ong.org")
    body = {"name": "Power BI siège", "project_ids": [p1], "include_submissions": True}
    assert (await client.post(f"{org}/api-tokens", headers=pm, json=body)).status_code == 403

    r = await client.post(f"{org}/api-tokens", headers=h, json=body)
    assert r.status_code == 201, r.text
    created = r.json()
    token = created["token"]
    assert token.startswith("trs_") and created["prefix"] == token[:8]
    listed = (await client.get(f"{org}/api-tokens", headers=h)).json()
    assert len(listed) == 1 and "token" not in listed[0]
    async with system_session() as session:
        stored = await session.scalar(select(ApiToken))
        assert stored is not None and token not in stored.token_hash

    # Sans jeton ou avec un faux jeton : 401.
    assert (await client.get(f"{DATA}/projects")).status_code == 401
    assert (await client.get(f"{DATA}/projects", headers=bearer("trs_faux"))).status_code == 401

    catalog = (await client.get(DATA, headers=bearer(token))).json()
    assert "forms/{form_id}/submissions" in catalog["tables"]
    projects = (await client.get(f"{DATA}/projects", headers=bearer(token))).json()["value"]
    assert [p["code"] for p in projects] == ["P1"]
    for table in ("indicators", "itt", "indicator_values"):
        r = await client.get(f"{DATA}/{table}", headers=bearer(token))
        assert r.status_code == 200 and "value" in r.json(), table
    forms = (await client.get(f"{DATA}/forms", headers=bearer(token))).json()["value"]
    assert forms[0]["form_id"] == form["id"] and forms[0]["submissions_url"]

    r = await client.get(f"{DATA}/forms/{form['id']}/submissions", headers=bearer(token))
    assert r.status_code == 200, r.text
    (row,) = r.json()["value"]
    assert "nom" not in row and "Aline" not in r.text and "Josué" not in r.text
    assert row["taille"] == 4 and row["membres__nombre"] == 1
    assert row["latitude"] == -3.39 and row["longitude"] == 29.14

    # CSV lisible par Excel (BOM UTF-8).
    r = await client.get(
        f"{DATA}/forms/{form['id']}/submissions", headers=bearer(token), params={"format": "csv"}
    )
    assert r.headers["content-type"].startswith("text/csv")
    text = r.content.decode("utf-8-sig")
    assert next(csv.DictReader(io.StringIO(text)))["taille"] == "4"

    # Un formulaire d'un projet hors du jeton : introuvable.
    other = (await client.post(f"{org}/projects/{p2}/forms", headers=h, json=FORM)).json()
    r = await client.get(f"{DATA}/forms/{other['id']}/submissions", headers=bearer(token))
    assert r.status_code == 404

    # Jeton sans les réponses : 403 sur les réponses.
    limited = (
        await client.post(f"{org}/api-tokens", headers=h, json={"name": "Lecture simple"})
    ).json()
    r = await client.get(f"{DATA}/forms/{form['id']}/submissions", headers=bearer(limited["token"]))
    assert r.status_code == 403
    codes = (await client.get(f"{DATA}/projects", headers=bearer(limited["token"]))).json()
    assert [p["code"] for p in codes["value"]] == ["P1", "P2"]

    # Usage journalisé, compteur à jour ; un jeton retiré ne marche plus.
    listed = {t["id"]: t for t in (await client.get(f"{org}/api-tokens", headers=h)).json()}
    assert listed[created["id"]]["use_count"] >= 7 and listed[created["id"]]["last_used_at"]
    assert (await client.delete(f"{org}/api-tokens/{created['id']}", headers=h)).status_code == 204
    assert (await client.get(f"{DATA}/projects", headers=bearer(token))).status_code == 401
    async with system_session() as session:
        actions = set(
            await session.scalars(
                select(AuditLog.action).where(AuditLog.action.like("api_token.%"))
            )
        )
    assert {"api_token.created", "api_token.used", "api_token.revoked"} <= actions


async def test_token_for_another_org_project_refused(client: AsyncClient) -> None:
    a = await register(client, "a-api@ong.org", "ONG A")
    b = await register(client, "b-api@ong.org", "ONG B")
    other = await create_project(client, b, "B1")
    await set_subscription(a["org_id"], plan="institution")
    r = await client.post(
        f"/api/v1/orgs/{a['org_id']}/api-tokens",
        headers=a["headers"],
        json={"name": "x", "project_ids": [other]},
    )
    assert r.status_code == 404

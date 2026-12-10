"""Lot 4 de l'évaluation des rôles (docs/evaluation/roles-et-droits.md) : accès limité aux
projets de l'équipe (réglage de l'espace) et rôle Support du back-office."""

from httpx import AsyncClient

from app.scripts.platform_admin import create as create_admin
from tests.conftest import TEST_PASSWORD, register
from tests.test_organizations import add_member, login
from tests.test_projects import create_project


async def test_project_scoping_limits_reads_and_writes(client: AsyncClient) -> None:
    ctx = await register(client, "admin@example.org", org="Espace")
    org = f"/api/v1/orgs/{ctx['org_id']}"
    mine = await create_project(client, ctx, "P1")
    other = await create_project(client, ctx, "P2")
    open_project = await create_project(client, ctx, "P3")
    agent = await add_member(client, ctx, "agent@example.org", "field_agent")
    pm = await add_member(client, ctx, "pm@example.org", "project_manager")
    colleague = await add_member(client, ctx, "meal@example.org", "meal_officer")
    for project, team in ((mine, [agent, pm]), (other, [colleague])):
        r = await client.put(
            f"{org}/projects/{project}/team",
            headers=ctx["headers"],
            json={"user_ids": [m["user"]["id"] for m in team]},
        )
        assert r.status_code == 200, r.text
    ha = await login(client, "agent@example.org")
    hp = await login(client, "pm@example.org")

    async def codes(headers: dict[str, str]) -> set[str]:
        return {p["code"] for p in (await client.get(f"{org}/projects", headers=headers)).json()}

    # Désactivé par défaut : chacun voit tout l'espace.
    assert await codes(ha) == {"P1", "P2", "P3"}

    r = await client.patch(
        f"{org}/settings", headers=ctx["headers"], json={"project_scoping": True}
    )
    assert r.status_code == 200 and r.json()["project_scoping"] is True
    # Un membre ne peut pas activer le réglage.
    r = await client.patch(f"{org}/settings", headers=hp, json={"project_scoping": False})
    assert r.status_code == 403

    # Son projet et celui sans équipe ; pas celui d'une autre équipe.
    assert await codes(ha) == {"P1", "P3"}
    assert (await client.get(f"{org}/projects/{other}", headers=ha)).status_code == 404
    assert (await client.get(f"{org}/projects/{mine}", headers=ha)).status_code == 200
    assert (await client.get(f"{org}/projects/{open_project}", headers=ha)).status_code == 200
    # Le chef de projet lit tout mais ne modifie que les projets de son équipe.
    assert (await client.get(f"{org}/projects/{other}", headers=hp)).status_code == 200
    r = await client.put(f"{org}/projects/{other}/team", headers=hp, json={"user_ids": []})
    assert r.status_code == 403
    r = await client.put(
        f"{org}/projects/{mine}/team",
        headers=hp,
        json={"user_ids": [agent["user"]["id"], pm["user"]["id"]]},
    )
    assert r.status_code == 200, r.text
    # L'administrateur garde tout l'espace.
    assert await codes(ctx["headers"]) == {"P1", "P2", "P3"}


async def test_support_role_reads_but_cannot_change_billing(client: AsyncClient) -> None:
    org = await register(client, "client@example.org", org="Client")
    assert await create_admin("support@wemeal.org", "Support", TEST_PASSWORD, "support") == 0
    r = await client.post(
        "/api/v1/auth/login", json={"email": "support@wemeal.org", "password": TEST_PASSWORD}
    )
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    assert me["is_platform_admin"] is True and me["platform_role"] == "support"
    # Consultation : oui.
    assert (await client.get("/api/v1/admin/subscriptions", headers=headers)).status_code == 200
    # Gestes sensibles : non.
    r = await client.patch(
        f"/api/v1/admin/subscriptions/{org['org_id']}",
        headers=headers,
        json={"plan": "institution"},
    )
    assert r.status_code == 403 and "Support" in r.json()["detail"]
    r = await client.post(
        f"/api/v1/admin/organizations/{org['org_id']}/suspend",
        headers=headers,
        json={"reason": "test"},
    )
    assert r.status_code == 403

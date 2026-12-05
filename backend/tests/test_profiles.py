from httpx import AsyncClient

from tests.conftest import register
from tests.test_organizations import add_member, login
from tests.test_projects import build_logframe, create_project


async def _me(client: AsyncClient, headers: dict[str, str]) -> str:
    return str((await client.get("/api/v1/auth/me", headers=headers)).json()["id"])


async def test_organization_profile(client: AsyncClient) -> None:
    ctx = await register(client, "pm@example.org")
    h, org = ctx["headers"], ctx["org_id"]
    await create_project(client, ctx)
    await add_member(client, ctx, "agent@example.org", "field_agent")
    agent = await login(client, "agent@example.org")
    url = f"/api/v1/orgs/{org}/profile"

    profile = (await client.get(url, headers=agent)).json()
    assert profile["members"] == 2 and profile["projects_total"] == 1
    assert profile["zones"] == ["Goma", "Rutshuru"]

    # Seul l'administrateur modifie le profil de l'organisation.
    assert (await client.patch(url, headers=agent, json={"city": "Goma"})).status_code == 403
    r = await client.patch(
        url,
        headers=h,
        json={
            "acronym": " ODK ",
            "description": "ONG de développement communautaire.",
            "country": "RD Congo",
            "city": "Goma",
            "website": "https://exemple.org",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["acronym"] == "ODK" and r.json()["city"] == "Goma"
    assert (await client.get(url, headers=agent)).json()["website"] == "https://exemple.org"


async def test_member_profile(client: AsyncClient) -> None:
    ctx = await register(client, "pm@example.org")
    h, org = ctx["headers"], ctx["org_id"]
    base = f"/api/v1/orgs/{org}/projects/{await create_project(client, ctx)}"
    nodes = await build_logframe(client, ctx, base)
    await add_member(client, ctx, "agent@example.org", "field_agent")
    await add_member(client, ctx, "collegue@example.org", "meal_officer")
    agent = await login(client, "agent@example.org")
    colleague = await login(client, "collegue@example.org")
    me = await _me(client, agent)
    await client.patch(
        f"{base}/logframe/nodes/{nodes['activity']['id']}",
        headers=h,
        json={"responsible_id": me, "planned_start": "2027-01-10", "planned_end": "2027-02-10"},
    )
    url = f"/api/v1/orgs/{org}/people/{me}"

    # La fonction et le lieu d'affectation sont fixés par l'administrateur.
    r = await client.patch(url, headers=agent, json={"job_title": "Coordinateur"})
    assert r.status_code == 403
    r = await client.patch(
        url, headers=h, json={"job_title": "Agent de terrain", "duty_station": "Rutshuru"}
    )
    assert r.status_code == 200 and r.json()["can_edit_position"] is True
    # La personne complète ses compétences.
    r = await client.patch(url, headers=agent, json={"skills": ["Kobo", "Swahili", "Kobo"]})
    assert r.status_code == 200, r.text
    mine = r.json()
    assert mine["skills"] == ["Kobo", "Swahili"] and mine["can_edit"] is True
    assert mine["can_edit_position"] is False
    assert mine["email"] == "agent@example.org"
    assert [p["code"] for p in mine["projects"]] == ["P1"]
    assert [a["code"] for a in mine["activities"]] == ["A1.1.1"]

    # Un collègue voit la fiche sans l'adresse e-mail et ne peut pas la modifier.
    seen = (await client.get(url, headers=colleague)).json()
    assert seen["email"] is None and seen["can_edit"] is False
    assert seen["job_title"] == "Agent de terrain"
    r = await client.patch(url, headers=colleague, json={"job_title": "Autre"})
    assert r.status_code == 403
    # L'administrateur peut la compléter.
    r = await client.patch(url, headers=h, json={"duty_station": "Goma"})
    assert r.status_code == 200 and r.json()["duty_station"] == "Goma"
    assert r.json()["email"] == "agent@example.org"
    # Une personne d'un autre espace est introuvable.
    other = await register(client, "autre@example.org")
    r = await client.get(
        f"/api/v1/orgs/{org}/people/{await _me(client, other['headers'])}", headers=h
    )
    assert r.status_code == 404

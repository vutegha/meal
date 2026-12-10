from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.core.config import get_settings
from app.services import mailer
from tests.conftest import owner_engine, register


async def add_member(client: AsyncClient, ctx: dict[str, Any], email: str, role: str) -> Any:
    r = await client.post(
        f"/api/v1/orgs/{ctx['org_id']}/members",
        headers=ctx["headers"],
        json={
            "email": email,
            "role": role,
            "full_name": "Agent",
            "initial_password": "Ruzizi-Plaine-2026",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


async def login(client: AsyncClient, email: str) -> dict[str, str]:
    r = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": "Ruzizi-Plaine-2026"}
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def test_create_and_list_organizations(client: AsyncClient) -> None:
    ctx = await register(client, "a@example.org", org="Zeta")
    # Depuis l'espace d'une organisation, pas de seconde organisation.
    r = await client.post("/api/v1/orgs", headers=ctx["headers"], json={"name": "Alpha"})
    assert r.status_code == 403
    # Membre d'un autre espace (invitation) : les deux apparaissent.
    other = await register(client, "b@example.org", org="Alpha")
    r = await client.post(
        f"/api/v1/orgs/{other['org_id']}/members",
        headers=other["headers"],
        json={"email": "a@example.org", "role": "viewer"},
    )
    assert r.status_code == 201, r.text
    orgs = (await client.get("/api/v1/orgs", headers=ctx["headers"])).json()
    assert [o["name"] for o in orgs] == ["Alpha", "Zeta"]


async def test_duplicate_names_get_unique_slugs(client: AsyncClient) -> None:
    a = await register(client, "a@example.org", org="Même Nom")
    b = await register(client, "b@example.org", org="Même Nom")
    slug_a = (await client.get(f"/api/v1/orgs/{a['org_id']}", headers=a["headers"])).json()
    slug_b = (await client.get(f"/api/v1/orgs/{b['org_id']}", headers=b["headers"])).json()
    assert slug_a["slug"] == "meme-nom"
    assert slug_b["slug"].startswith("meme-nom-")


async def test_member_management_and_roles(client: AsyncClient) -> None:
    admin = await register(client, "admin@example.org")
    member = await add_member(client, admin, "terrain@example.org", "field_agent")
    field_headers = await login(client, "terrain@example.org")
    org_url = f"/api/v1/orgs/{admin['org_id']}"

    # Un agent terrain voit l'organisation et ses membres, sans leurs adresses e-mail…
    assert (await client.get(org_url, headers=field_headers)).json()["role"] == "field_agent"
    members = (await client.get(f"{org_url}/members", headers=field_headers)).json()
    assert len(members) == 2
    assert {m["user"]["email"] for m in members} == {None}
    assert all(m["user"]["full_name"] for m in members)
    # …que seul l'administrateur voit.
    members = (await client.get(f"{org_url}/members", headers=admin["headers"])).json()
    assert {m["user"]["email"] for m in members} == {"admin@example.org", "terrain@example.org"}
    # Le détail de l'abonnement est réservé à l'administrateur ; le membre en connaît l'état.
    assert (await client.get(f"{org_url}/billing", headers=field_headers)).status_code == 403
    me = (await client.get("/api/v1/auth/me", headers=field_headers)).json()
    assert me["organizations"][0]["subscription_status"] == "trialing"
    # …mais ne peut ni modifier l'organisation, ni gérer les membres, ni lire l'audit.
    assert (
        await client.patch(org_url, headers=field_headers, json={"name": "Piratée"})
    ).status_code == 403
    assert (
        await client.post(
            f"{org_url}/members",
            headers=field_headers,
            json={"email": "x@example.org", "role": "admin"},
        )
    ).status_code == 403
    assert (await client.get(f"{org_url}/audit", headers=field_headers)).status_code == 403

    # L'administrateur change le rôle puis retire le membre.
    r = await client.patch(
        f"{org_url}/members/{member['id']}", headers=admin["headers"], json={"role": "meal_officer"}
    )
    assert r.json()["role"] == "meal_officer"
    dup = await client.post(
        f"{org_url}/members",
        headers=admin["headers"],
        json={"email": "terrain@example.org", "role": "viewer"},
    )
    assert dup.status_code == 409
    r = await client.delete(f"{org_url}/members/{member['id']}", headers=admin["headers"])
    assert r.status_code == 204
    assert (await client.get(org_url, headers=field_headers)).status_code == 404

    actions = [
        e["action"] for e in (await client.get(f"{org_url}/audit", headers=admin["headers"])).json()
    ]
    assert set(actions) == {
        "auth.login",
        "organization.created",
        "member.added",
        "member.role_changed",
        "member.removed",
    }


async def test_new_member_is_invited_by_link(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    admin = await register(client, "admin@example.org")
    url = f"/api/v1/orgs/{admin['org_id']}/members"
    r = await client.post(
        url, headers=admin["headers"], json={"email": "nouveau@example.org", "role": "viewer"}
    )
    assert r.status_code == 422  # nom requis pour une personne sans compte

    sent: list[tuple[str, str, str]] = []

    async def fake_send(to: str, subject: str, body: str, **_: object) -> bool:
        sent.append((to, subject, body))
        return True

    monkeypatch.setattr(mailer, "send", fake_send)
    r = await client.post(
        url,
        headers=admin["headers"],
        json={"email": "nouveau@example.org", "role": "viewer", "full_name": "Nouvelle"},
    )
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["invite_path"].startswith("/reset-password?token=") and data["invite_emailed"]
    assert sent and sent[0][0] == "nouveau@example.org" and data["invite_path"] in sent[0][2]
    # Personne ne connaît de mot de passe : la personne choisit le sien avec le lien.
    token = data["invite_path"].split("token=")[1]
    r = await client.post(
        "/api/v1/auth/password/reset", json={"token": token, "new_password": "choisi-par-moi"}
    )
    assert r.status_code == 200, r.text
    r = await client.post(
        "/api/v1/auth/login", json={"email": "nouveau@example.org", "password": "choisi-par-moi"}
    )
    assert r.status_code == 200
    # Un compte existant rejoint l'espace sans lien.
    other = await register(client, "existant@example.org", org="Autre")
    r = await client.post(
        url, headers=admin["headers"], json={"email": "existant@example.org", "role": "viewer"}
    )
    assert r.status_code == 201 and r.json()["invite_path"] is None
    assert other


async def test_admin_of_shared_space_needs_mfa_in_production(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    admin = await register(client, "admin@example.org")
    org_url = f"/api/v1/orgs/{admin['org_id']}"
    monkeypatch.setattr(get_settings(), "environment", "production")
    # Seul dans son espace : pas d'obligation.
    assert (await client.get(f"{org_url}/audit", headers=admin["headers"])).status_code == 200
    await add_member(client, admin, "agent@example.org", "field_agent")
    r = await client.get(f"{org_url}/audit", headers=admin["headers"])
    assert r.status_code == 403 and "double authentification" in r.json()["detail"]
    # Les pages de tous les membres restent ouvertes.
    assert (await client.get(f"{org_url}/members", headers=admin["headers"])).status_code == 200
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("UPDATE users SET totp_enabled_at = now() WHERE email = 'admin@example.org'")
        )
    assert (await client.get(f"{org_url}/audit", headers=admin["headers"])).status_code == 200


async def test_audit_shows_actor_logins_and_exports(client: AsyncClient) -> None:
    admin = await register(client, "admin@example.org")
    org_url = f"/api/v1/orgs/{admin['org_id']}"
    await add_member(client, admin, "agent@example.org", "field_agent")
    await login(client, "agent@example.org")
    entries = (await client.get(f"{org_url}/audit", headers=admin["headers"])).json()
    logins = [e for e in entries if e["action"] == "auth.login"]
    assert logins and logins[0]["actor_email"] == "agent@example.org"
    assert logins[0]["actor_name"] == "Agent"
    added = next(e for e in entries if e["action"] == "member.added")
    assert added["actor_email"] == "admin@example.org"
    only = (
        await client.get(f"{org_url}/audit", headers=admin["headers"], params={"action": "auth."})
    ).json()
    assert {e["action"] for e in only} == {"auth.login"}
    r = await client.get(f"{org_url}/audit.csv", headers=admin["headers"])
    assert r.status_code == 200 and r.text.startswith("\ufeffdate;action;auteur")
    assert "agent@example.org" in r.text
    entries = (await client.get(f"{org_url}/audit", headers=admin["headers"])).json()
    assert entries[0]["action"] == "export.audit"


async def test_existing_user_can_join_another_org(client: AsyncClient) -> None:
    a = await register(client, "a@example.org", org="Org A")
    b = await register(client, "b@example.org", org="Org B")
    r = await client.post(
        f"/api/v1/orgs/{b['org_id']}/members",
        headers=b["headers"],
        json={"email": "a@example.org", "role": "viewer"},
    )
    assert r.status_code == 201
    orgs = (await client.get("/api/v1/orgs", headers=a["headers"])).json()
    assert {(o["name"], o["role"]) for o in orgs} == {("Org A", "admin"), ("Org B", "viewer")}


async def test_last_admin_cannot_be_removed_or_demoted(client: AsyncClient) -> None:
    admin = await register(client, "admin@example.org")
    org_url = f"/api/v1/orgs/{admin['org_id']}"
    me = (await client.get(f"{org_url}/members", headers=admin["headers"])).json()[0]
    r = await client.patch(
        f"{org_url}/members/{me['id']}", headers=admin["headers"], json={"role": "viewer"}
    )
    assert r.status_code == 409
    r = await client.delete(f"{org_url}/members/{me['id']}", headers=admin["headers"])
    assert r.status_code == 409


async def test_organizations_are_isolated(client: AsyncClient) -> None:
    a = await register(client, "a@example.org", org="Org A")
    b = await register(client, "b@example.org", org="Org B")
    b_member = await add_member(client, b, "agent-b@example.org", "field_agent")
    org_b = f"/api/v1/orgs/{b['org_id']}"

    # L'admin de A ne voit ni ne modifie rien dans B : 404 partout.
    assert (await client.get(org_b, headers=a["headers"])).status_code == 404
    assert (await client.get(f"{org_b}/members", headers=a["headers"])).status_code == 404
    assert (await client.get(f"{org_b}/audit", headers=a["headers"])).status_code == 404
    assert (await client.patch(org_b, headers=a["headers"], json={"name": "X"})).status_code == 404
    assert (
        await client.delete(f"{org_b}/members/{b_member['id']}", headers=a["headers"])
    ).status_code == 404

    # Un membre de B ne peut pas être manipulé via l'organisation A.
    org_a = f"/api/v1/orgs/{a['org_id']}"
    r = await client.patch(
        f"{org_a}/members/{b_member['id']}", headers=a["headers"], json={"role": "admin"}
    )
    assert r.status_code == 404
    r = await client.delete(f"{org_a}/members/{b_member['id']}", headers=a["headers"])
    assert r.status_code == 404

    # A ne voit que son organisation.
    orgs = (await client.get("/api/v1/orgs", headers=a["headers"])).json()
    assert [o["name"] for o in orgs] == ["Org A"]

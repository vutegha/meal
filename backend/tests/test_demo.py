import secrets
from datetime import date

import pytest
from httpx import AsyncClient

from app.api.demo import is_blocked
from app.core.config import get_settings
from app.core.db import system_session
from app.scripts.demo_data import DEMO_CHAT, PROJECTS, TEAM
from app.scripts.seed_demo import ORG_NAME, seed_demo


async def test_demo_space_has_ten_filled_projects(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "demo_password", secrets.token_urlsafe(12))
    async with system_session() as session:
        assert await seed_demo(session, today=date(2026, 12, 5)) is True
    async with system_session() as session:
        assert await seed_demo(session) is False  # déjà créée : rien en double

    settings = get_settings()
    login = {"email": settings.demo_email, "password": settings.demo_password}
    tokens = (await client.post("/api/v1/auth/login", json=login)).json()
    h = {"Authorization": f"Bearer {tokens['access_token']}"}
    orgs = (await client.get("/api/v1/orgs", headers=h)).json()
    assert [o["name"] for o in orgs] == [ORG_NAME]
    org = f"/api/v1/orgs/{orgs[0]['id']}"
    members = (await client.get(f"{org}/members", headers=h)).json()
    chat = (await client.get(f"{org}/chat/messages", headers=h)).json()
    assert len(chat["items"]) == len(DEMO_CHAT)
    assert len(members) == len(TEAM) + 1

    projects = (await client.get(f"{org}/projects", headers=h)).json()
    assert len(projects) == len(PROJECTS) == 10
    assert {p["status"] for p in projects} == {"draft", "active", "closed"}
    for project in projects:
        base = f"{org}/projects/{project['id']}"
        docs = (await client.get(f"{base}/documents", headers=h)).json()
        assert {d["status"] for d in docs} == {"extracted"} and len(docs) == 2
        tree = (await client.get(f"{base}/logframe", headers=h)).json()
        assert tree[0]["code"] == "OG" and len(tree[0]["children"]) == 2
        indicators = (await client.get(f"{base}/indicators", headers=h)).json()
        assert len(indicators) == 6
        budget = (await client.get(f"{base}/budget/summary", headers=h)).json()
        assert float(budget["planned"]) > 0
        if project["status"] == "draft":
            continue
        runs = (await client.get(f"{base}/executions/summary", headers=h)).json()
        assert sum(run["count"] for run in runs) >= 3
        assert any(float(i["achieved"] or 0) > 0 for i in indicators)
        feedback = (await client.get(f"{base}/feedback", headers=h)).json()
        assert feedback["total"] >= 7


def test_demo_blocks_account_wide_actions_only() -> None:
    org, member = "/api/v1/orgs/0b1c", "/members/9f2e"
    for method, path in [
        ("POST", "/api/v1/auth/password"),
        ("POST", "/api/v1/auth/password/forgot"),
        ("POST", "/api/v1/auth/totp/setup"),
        ("POST", "/api/v1/auth/logout-all"),
        ("POST", "/api/v1/auth/me/delete"),
        ("POST", "/api/v1/auth/register"),
        ("POST", f"{org}/close"),
        ("PATCH", "/api/v1/admin/subscriptions/0b1c"),
    ]:
        assert is_blocked(method, path), (method, path)
    # Démo complète : tout le reste est ouvert (e-mails et messages y sont simulés).
    for method, path in [
        ("POST", "/api/v1/auth/login"),
        ("POST", "/api/v1/auth/refresh"),
        ("PATCH", "/api/v1/auth/me"),
        ("GET", f"{org}/billing/subscription"),
        ("POST", f"{org}/projects"),
        ("PATCH", f"{org}/projects/1"),
        ("POST", f"{org}/members"),
        ("POST", "/api/v1/orgs"),
        ("PATCH", org),
        ("PATCH", f"{org}{member}"),
        ("DELETE", f"{org}{member}"),
        ("POST", f"{org}{member}/suspend"),
        ("POST", f"{org}/billing/checkout"),
        ("POST", f"{org}/personal-data/erase"),
        ("PATCH", f"{org}/mail-settings"),
        ("PATCH", f"{org}/settings"),
    ]:
        assert not is_blocked(method, path), (method, path)


async def test_demo_account_keeps_its_role(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "demo_password", secrets.token_urlsafe(12))
    async with system_session() as session:
        assert await seed_demo(session, today=date(2026, 12, 5)) is True
    monkeypatch.setattr(get_settings(), "demo_mode", True)
    settings = get_settings()
    login = {"email": settings.demo_email, "password": settings.demo_password}
    tokens = (await client.post("/api/v1/auth/login", json=login)).json()
    h = {"Authorization": f"Bearer {tokens['access_token']}"}
    me = (await client.get("/api/v1/auth/me", headers=h)).json()
    org_id = me["organizations"][0]["id"]
    assert "project_drafting" in me["organizations"][0]["features"]
    org = f"/api/v1/orgs/{org_id}"
    members = (await client.get(f"{org}/members", headers=h)).json()
    chat = (await client.get(f"{org}/chat/messages", headers=h)).json()
    assert len(chat["items"]) == len(DEMO_CHAT)
    mine = next(m for m in members if m["user"]["email"] == settings.demo_email)
    other = next(m for m in members if m["role"] != "admin")
    for method, url, body in [
        ("PATCH", f"{org}/members/{mine['id']}", {"role": "viewer"}),
        ("DELETE", f"{org}/members/{mine['id']}", None),
        ("POST", f"{org}/members/{mine['id']}/reset-link", None),
    ]:
        r = await client.request(method, url, headers=h, json=body)
        assert r.status_code == 403, (method, url, r.text)
    # Les autres membres se gèrent comme dans la version commerciale.
    r = await client.patch(f"{org}/members/{other['id']}", headers=h, json={"role": "viewer"})
    assert r.status_code == 200, r.text
    r = await client.post(f"{org}/members/{other['id']}/suspend", headers=h)
    assert r.status_code == 200, r.text


async def test_demo_info(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    info = (await client.get("/api/v1/public/demo")).json()
    assert info["enabled"] is False and info["password"] is None
    monkeypatch.setattr(get_settings(), "demo_mode", True)
    monkeypatch.setattr(get_settings(), "demo_password", secrets.token_urlsafe(12))
    info = (await client.get("/api/v1/public/demo")).json()
    assert info["enabled"] is True and info["email"] == "demo@traceo.com"


async def test_shared_demo_account_is_not_locked_by_failed_logins(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "demo_mode", True)
    monkeypatch.setattr(get_settings(), "login_max_failures_per_ip", 100)
    wrong = {"email": "demo@traceo.com", "password": secrets.token_urlsafe(12)}
    for _ in range(get_settings().login_max_failures + 1):
        assert (await client.post("/api/v1/auth/login", json=wrong)).status_code == 401

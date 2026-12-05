"""Projets archivés (jamais supprimés), réinitialisation avec double authentification,
sessions fermées une à une, avis de changement de mot de passe."""

import secrets
import time

import pytest
from httpx import AsyncClient

from app.core import crypto
from app.core.config import get_settings
from tests.conftest import register
from tests.test_organizations import add_member, login
from tests.test_projects import create_project
from tests.test_sessions import PASSWORD

AUTH = "/api/v1/auth"


async def test_project_is_archived_never_deleted(client: AsyncClient) -> None:
    ctx = await register(client, "admin@example.org")
    h, org = ctx["headers"], ctx["org_id"]
    project_id = await create_project(client, ctx)
    base = f"/api/v1/orgs/{org}/projects"
    url = f"{base}/{project_id}"
    await add_member(client, ctx, "pm@example.org", "project_manager")
    await add_member(client, ctx, "lecteur@example.org", "viewer")
    pm = await login(client, "pm@example.org")
    viewer = await login(client, "lecteur@example.org")

    # Plus de suppression.
    assert (await client.delete(url, headers=h)).status_code == 405
    assert (await client.post(f"{url}/archive", headers=viewer)).status_code == 403

    r = await client.post(f"{url}/archive", headers=pm)
    assert r.status_code == 200 and r.json()["archived_at"]
    # Hors de la liste, toujours lisible, en lecture seule.
    assert (await client.get(base, headers=h)).json() == []
    assert [p["id"] for p in (await client.get(f"{base}?archived=true", headers=h)).json()] == [
        project_id
    ]
    assert (await client.get(url, headers=viewer)).status_code == 200
    r = await client.patch(url, headers=h, json={"title": "Autre"})
    assert r.status_code == 409 and "archivé" in r.json()["detail"]
    r = await client.post(
        f"{url}/indicators", headers=h, json={"code": "I1", "name": "Ménages", "unit": "ménages"}
    )
    assert r.status_code == 409

    r = await client.post(f"{url}/unarchive", headers=pm)
    assert r.status_code == 200 and r.json()["archived_at"] is None
    assert (await client.patch(url, headers=h, json={"title": "Autre"})).status_code == 200
    audit = (await client.get(f"/api/v1/orgs/{org}/audit?action=project.", headers=h)).json()
    assert {"project.archived", "project.unarchived"} <= {a["action"] for a in audit}


async def test_reset_link_does_not_skip_second_factor(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = await register(client, "a@example.org")
    h = ctx["headers"]
    secret = (await client.post(f"{AUTH}/totp/setup", headers=h)).json()["secret"]
    code = crypto.totp_now(secret, at=time.time() - 30)
    assert (await client.post(f"{AUTH}/totp/enable", headers=h, json={"code": code})).is_success

    sent: list[tuple[str, str]] = []

    async def fake_send(to: str, subject: str, body: str, **_: object) -> bool:
        sent.append((to, subject))
        return True

    from app.services import mailer

    monkeypatch.setattr(mailer, "send", fake_send)
    monkeypatch.setattr(get_settings(), "smtp_host", "smtp.example.org")
    await client.post(f"{AUTH}/password/forgot", json={"email": "a@example.org"})
    from sqlalchemy import select

    from app.core.db import system_session
    from app.models import PasswordReset
    from app.services import passwords

    # Le jeton envoyé par e-mail n'est pas lisible ici : un lien neuf fait la même chose.
    async with system_session() as session:
        from app.models import User

        user = await session.scalar(select(User).where(User.email == "a@example.org"))
        assert user is not None
        token, _ = await passwords.create_reset(session, user, None)
        await session.commit()
        assert await session.scalar(select(PasswordReset.id).limit(1))

    new = secrets.token_urlsafe(12)
    r = await client.post(f"{AUTH}/password/reset", json={"token": token, "new_password": new})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["login_required"] is True and body["access_token"] is None
    # La connexion demande toujours le code.
    r = await client.post(f"{AUTH}/login", json={"email": "a@example.org", "password": new})
    assert r.status_code == 401 and r.headers["x-otp-required"] == "1"
    assert any("modifié" in subject for _, subject in sent)


async def test_close_one_session_and_password_notice(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = await register(client, "a@example.org")
    other = await client.post(
        f"{AUTH}/login", json={"email": "a@example.org", "password": PASSWORD}
    )
    other_h = {"Authorization": f"Bearer {other.json()['access_token']}"}
    listed = (await client.get(f"{AUTH}/sessions", headers=ctx["headers"])).json()
    assert len(listed) == 2
    target = next(s for s in listed if not s["current"])
    intruder = await register(client, "b@example.org")
    r = await client.post(f"{AUTH}/sessions/{target['id']}/revoke", headers=intruder["headers"])
    assert r.status_code == 404
    r = await client.post(f"{AUTH}/sessions/{target['id']}/revoke", headers=ctx["headers"])
    assert r.status_code == 204
    assert (await client.get(f"{AUTH}/me", headers=other_h)).status_code == 401
    assert (await client.get(f"{AUTH}/me", headers=ctx["headers"])).status_code == 200

    sent: list[str] = []

    async def fake_send(to: str, subject: str, body: str, **_: object) -> bool:
        sent.append(subject)
        return True

    from app.services import mailer

    monkeypatch.setattr(mailer, "send", fake_send)
    r = await client.post(
        f"{AUTH}/password",
        headers=ctx["headers"],
        json={"current_password": PASSWORD, "new_password": secrets.token_urlsafe(12)},
    )
    assert r.status_code == 204
    assert sent and "modifié" in sent[0]
    audit = (
        await client.get(f"/api/v1/orgs/{ctx['org_id']}/audit?action=auth.", headers=ctx["headers"])
    ).json()
    assert {"auth.session_revoked", "auth.password_changed"} <= {a["action"] for a in audit}

"""E-mails : validation de l'adresse à l'inscription, ajout d'un membre, planning, connexion
avec Google ou Microsoft."""

import base64
import json
import time
from datetime import date, timedelta
from typing import Any
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import system_session
from app.services import oauth, planning_mail
from tests.conftest import owner_engine, register
from tests.test_organizations import add_member, login
from tests.test_projects import build_logframe, create_project

AUTH = "/api/v1/auth"


class Mailbox:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    async def send(self, to: str, subject: str, body: str, profile: Any = None) -> bool:
        self.sent.append((to, subject, body))
        return True

    def to(self, address: str) -> list[tuple[str, str, str]]:
        return [m for m in self.sent if m[0] == address]


@pytest.fixture
def mailbox() -> Any:
    box = Mailbox()
    with (
        patch("app.services.mailer.enabled", return_value=True),
        patch("app.services.mailer.send", box.send),
    ):
        yield box


@pytest.fixture
def verification_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "email_verification", "auto")


REGISTER = {
    "email": "Nouveau@Example.org",
    "full_name": "Amani",
    "password": "Ruzizi-Plaine-2026",
    "organization_name": "ONG Kivu",
}


def _token(body: str) -> str:
    return body.split("verify-email?token=")[1].split()[0]


async def test_registration_needs_email_confirmation(
    client: AsyncClient, mailbox: Mailbox, verification_on: None
) -> None:
    r = await client.post(f"{AUTH}/register", json=REGISTER)
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["verification_required"] is True and out["access_token"] is None
    assert out["email"] == "nouveau@example.org" and out["emailed"] is True
    [(to, subject, body)] = mailbox.sent
    assert to == "nouveau@example.org" and "confirmez votre adresse" in subject

    # Pas de connexion avant la confirmation.
    r = await client.post(
        f"{AUTH}/login", json={"email": "nouveau@example.org", "password": "Ruzizi-Plaine-2026"}
    )
    assert r.status_code == 403 and r.headers["X-Email-Unverified"] == "1"

    # Renvoi du lien : même réponse que le compte existe ou non.
    for email in ("nouveau@example.org", "inconnu@example.org"):
        r = await client.post(f"{AUTH}/verify-email/resend", json={"email": email})
        assert r.status_code == 204
    assert [m[0] for m in mailbox.sent] == ["nouveau@example.org"] * 2

    assert (await client.post(f"{AUTH}/verify-email", json={"token": "faux"})).status_code == 422
    r = await client.post(f"{AUTH}/verify-email", json={"token": _token(body)})
    assert r.status_code == 200, r.text
    me = (
        await client.get(
            f"{AUTH}/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}
        )
    ).json()
    assert me["organizations"][0]["name"] == "ONG Kivu"
    # Compte ouvert : e-mail de bienvenue signé par l'équipe Trasséo.
    to, subject, welcome = mailbox.sent[-1]
    assert to == "nouveau@example.org" and subject == "Bienvenue sur Trasséo"
    assert "« ONG Kivu » est prêt" in welcome and "essai de la formule" in welcome
    assert welcome.endswith("L'équipe Trasséo")
    assert len(mailbox.to("nouveau@example.org")) == 3
    # Le lien ne sert qu'une fois ; la connexion par mot de passe marche.
    assert (
        await client.post(f"{AUTH}/verify-email", json={"token": _token(body)})
    ).status_code == 409
    r = await client.post(
        f"{AUTH}/login", json={"email": "nouveau@example.org", "password": "Ruzizi-Plaine-2026"}
    )
    assert r.status_code == 200


async def test_registration_without_mail_server_is_immediate(
    client: AsyncClient, verification_on: None
) -> None:
    r = await client.post(f"{AUTH}/register", json=REGISTER)
    assert r.status_code == 201
    assert r.json()["verification_required"] is False and r.json()["access_token"]


async def test_password_reset_confirms_the_address(
    client: AsyncClient, mailbox: Mailbox, verification_on: None
) -> None:
    await client.post(f"{AUTH}/register", json=REGISTER)
    await client.post(f"{AUTH}/password/forgot", json={"email": "nouveau@example.org"})
    token = mailbox.sent[-1][2].split("token=")[1].split()[0]
    r = await client.post(
        f"{AUTH}/password/reset", json={"token": token, "new_password": "autremotdepasse"}
    )
    assert r.status_code == 200
    r = await client.post(
        f"{AUTH}/login", json={"email": "nouveau@example.org", "password": "autremotdepasse"}
    )
    assert r.status_code == 200


async def test_added_members_are_emailed(client: AsyncClient, mailbox: Mailbox) -> None:
    ctx = await register(client, "admin@example.org", org="ONG Kivu")
    other = await register(client, "deja@example.org", org="Autre")
    assert other
    base = f"/api/v1/orgs/{ctx['org_id']}/members"
    # Nouvelle personne sans mot de passe : invitation avec le lien.
    r = await client.post(
        base,
        headers=ctx["headers"],
        json={"email": "invite@example.org", "role": "field_agent", "full_name": "Neema"},
    )
    assert r.status_code == 201 and r.json()["invite_emailed"] is True
    [(_, subject, body)] = mailbox.to("invite@example.org")
    assert "invitation à rejoindre ONG Kivu" in subject
    assert "« Agent terrain »" in body and "par admin" in body and "reset-password" in body
    # Compte existant : prévenu de son ajout, avec le lien vers l'espace.
    r = await client.post(
        base, headers=ctx["headers"], json={"email": "deja@example.org", "role": "viewer"}
    )
    assert r.status_code == 201 and r.json()["invite_emailed"] is True
    # Le premier e-mail est la bienvenue reçue à son inscription.
    [_welcome, (_, subject, body)] = mailbox.to("deja@example.org")
    assert "ajouté(e) à ONG Kivu" in subject and f"/orgs/{ctx['org_id']}" in body
    # Mot de passe provisoire : jamais dans l'e-mail.
    await add_member(client, ctx, "provisoire@example.org", "meal_officer")
    [(_, _, body)] = mailbox.to("provisoire@example.org")
    assert "Ruzizi-Plaine-2026" not in body and "provisoire" in body


async def test_member_email_in_english(client: AsyncClient, mailbox: Mailbox) -> None:
    ctx = await register(client, "admin@example.org", org="Kivu NGO")
    await client.patch(f"{AUTH}/me", headers=ctx["headers"], json={"language": "en"})
    await register(client, "en@example.org", org="Other")
    h = await login(client, "en@example.org")
    await client.patch(f"{AUTH}/me", headers=h, json={"language": "en"})
    r = await client.post(
        f"/api/v1/orgs/{ctx['org_id']}/members",
        headers=ctx["headers"],
        json={"email": "en@example.org", "role": "field_agent"},
    )
    assert r.status_code == 201
    # Le premier e-mail est la bienvenue reçue à son inscription.
    [_welcome, (_, subject, body)] = mailbox.to("en@example.org")
    assert subject == "Trasséo: you have been added to Kivu NGO"
    assert "“Field agent”" in body


async def _project_with_agent(client: AsyncClient) -> tuple[dict[str, Any], str, str]:
    ctx = await register(client, "pm@example.org")
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    await build_logframe(client, ctx, base)
    await add_member(client, ctx, "agent@example.org", "field_agent")
    return ctx, base, "agent@example.org"


async def test_planning_emails_after_auto_plan(client: AsyncClient, mailbox: Mailbox) -> None:
    ctx, base, agent = await _project_with_agent(client)
    mailbox.sent.clear()
    items = (await client.get(f"{base}/auto-plan", headers=ctx["headers"])).json()["items"]
    me = (await client.get(f"{AUTH}/me", headers=ctx["headers"])).json()["id"]
    choice = [
        {
            "node_id": i["node_id"],
            "planned_start": i["planned_start"],
            "planned_end": i["planned_end"],
            "responsible_id": i["responsible_id"],
        }
        for i in items
    ]
    assert choice and all(c["responsible_id"] != me for c in choice)
    r = await client.post(f"{base}/auto-plan", headers=ctx["headers"], json={"items": choice})
    assert r.status_code == 200
    [(_, subject, body)] = mailbox.to(agent)
    assert "vos activités planifiées" in subject and "Trasséo vous propose un planning" in body
    assert "A1.1.1" in body
    # L'alerte « activité attribuée » n'est pas renvoyée une seconde fois.
    async with owner_engine.begin() as conn:
        pending = await conn.scalar(
            text(
                "SELECT count(*) FROM notifications WHERE kind = 'activity_assigned' "
                "AND emailed_at IS NULL"
            )
        )
    assert pending == 0


async def test_weekly_and_monthly_planning(client: AsyncClient, mailbox: Mailbox) -> None:
    ctx, base, agent = await _project_with_agent(client)
    agent_h = await login(client, agent)
    agent_id = (await client.get(f"{AUTH}/me", headers=agent_h)).json()["id"]
    today = date(2026, 12, 7)  # lundi
    async with owner_engine.begin() as conn:
        await conn.execute(text("UPDATE projects SET status = 'active'"))
        await conn.execute(
            text(
                "UPDATE logframe_nodes SET responsible_id = :u, planned_start = :s, "
                "planned_end = :e WHERE level = 'activity'"
            ),
            {"u": agent_id, "s": today + timedelta(days=2), "e": today + timedelta(days=4)},
        )
    mailbox.sent.clear()
    async with system_session() as session:
        assert await planning_mail.send_period(session, "week", today) == 1
        assert await planning_mail.send_period(session, "month", today) == 1
    week, month = mailbox.to(agent)
    assert "planning de la semaine du 07/12/2026" in week[1]
    assert "Cette semaine :" in week[2] and "A1.1.1" in week[2] and "09/12/2026" in week[2]
    assert "planning du mois" in month[1] and "du 01/12/2026 au 31/12/2026" in month[2]

    # Désactivé dans Mon compte : plus rien.
    r = await client.patch(f"{AUTH}/me", headers=agent_h, json={"email_planning": False})
    assert r.json()["email_planning"] is False
    async with system_session() as session:
        assert await planning_mail.send_period(session, "week", today) == 0


# --- Connexion avec Google / Microsoft ------------------------------------------------------


def _jwt(claims: dict[str, Any]) -> str:
    def part(data: dict[str, Any]) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()

    return f"{part({'alg': 'RS256', 'typ': 'JWT'})}.{part(claims)}.c2ln"


@pytest.fixture
def google(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(get_settings(), "google_client_id", "client-google")
    monkeypatch.setattr(get_settings(), "google_client_secret", "secret")
    state: dict[str, Any] = {"email": "agent@example.org", "verified": True}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "oauth2.googleapis.com"
        form = parse_qs(request.content.decode())
        assert form["code"] == ["le-code"] and form["code_verifier"][0]
        claims = {
            "iss": "https://accounts.google.com",
            "aud": "client-google",
            "exp": int(time.time()) + 300,
            "nonce": state["nonce"],
            "email": state["email"],
            "email_verified": state["verified"],
        }
        return httpx.Response(200, json={"id_token": _jwt(claims), "access_token": "x"})

    monkeypatch.setattr(oauth, "transport", httpx.MockTransport(handler))
    return state


async def _google_round(
    client: AsyncClient, state: dict[str, Any], *, tamper: bool = False
) -> httpx.Response:
    r = await client.get(f"{AUTH}/oauth/google/start")
    assert r.status_code == 302
    params = parse_qs(urlparse(r.headers["location"]).query)
    assert params["code_challenge_method"] == ["S256"]
    assert params["redirect_uri"] == [
        f"{get_settings().public_url}/api/v1/auth/oauth/google/callback"
    ]
    state["nonce"] = params["nonce"][0]
    cookie = r.cookies.get(oauth.COOKIE)
    assert cookie
    client.cookies.set(oauth.COOKIE, cookie)
    return await client.get(
        f"{AUTH}/oauth/google/callback",
        params={"code": "le-code", "state": "autre" if tamper else params["state"][0]},
    )


async def test_google_sign_in(client: AsyncClient, google: dict[str, Any]) -> None:
    assert (await client.get(f"{AUTH}/oauth/providers")).json() == {"providers": ["google"]}
    # Aucun compte Trasséo à cette adresse : refus, pas de création.
    r = await _google_round(client, google)
    assert r.headers["location"].endswith("/login?sso_error=unknown")
    await register(client, "agent@example.org")

    # État falsifié, adresse non confirmée par Google : refus.
    r = await _google_round(client, google, tamper=True)
    assert r.headers["location"].endswith("sso_error=failed")
    google["verified"] = False
    r = await _google_round(client, google)
    assert r.headers["location"].endswith("sso_error=unverified")
    google["verified"] = True

    r = await _google_round(client, google)
    location = r.headers["location"]
    assert "/login#sso=" in location
    ticket = location.split("#sso=")[1]
    r = await client.post(f"{AUTH}/oauth/exchange", json={"ticket": ticket})
    assert r.status_code == 200, r.text
    me = await client.get(
        f"{AUTH}/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}
    )
    assert me.json()["email"] == "agent@example.org"
    # Le ticket ne sert qu'une fois.
    assert (await client.post(f"{AUTH}/oauth/exchange", json={"ticket": ticket})).status_code == 401


async def test_google_sign_in_confirms_pending_address(
    client: AsyncClient, google: dict[str, Any], mailbox: Mailbox, verification_on: None
) -> None:
    await client.post(f"{AUTH}/register", json={**REGISTER, "email": "agent@example.org"})
    r = await _google_round(client, google)
    assert "/login#sso=" in r.headers["location"]
    r = await client.post(
        f"{AUTH}/login", json={"email": "agent@example.org", "password": "Ruzizi-Plaine-2026"}
    )
    assert r.status_code == 200


async def test_providers_hidden_without_configuration(client: AsyncClient) -> None:
    assert (await client.get(f"{AUTH}/oauth/providers")).json() == {"providers": []}
    r = await client.get(f"{AUTH}/oauth/microsoft/start")
    assert r.headers["location"].endswith("sso_error=disabled")


async def test_welcome_email_without_confirmation(client: AsyncClient, mailbox: Mailbox) -> None:
    """Confirmation désactivée : la bienvenue part dès l'inscription, en anglais si demandé."""
    r = await client.post(f"{AUTH}/register", json={**REGISTER, "language": "en"})
    assert r.status_code == 201, r.text
    [(to, subject, body)] = mailbox.sent
    assert subject == "Welcome to Trasséo" and body.endswith("The Trasséo team")
    assert "/orgs/" in body


async def test_password_emails_are_signed(client: AsyncClient, mailbox: Mailbox) -> None:
    ctx = await register(client, "sig@example.org")
    r = await client.post(f"{AUTH}/password/forgot", json={"email": "sig@example.org"})
    assert r.status_code == 204
    reset = mailbox.to("sig@example.org")[-1]
    assert "réinitialisation" in reset[1] and reset[2].endswith("L'équipe Trasséo")
    r = await client.post(
        f"{AUTH}/password",
        headers=ctx["headers"],
        json={"current_password": "Ruzizi-Plaine-2026", "new_password": "autremotdepasse2"},
    )
    assert r.status_code == 204, r.text
    changed = mailbox.to("sig@example.org")[-1]
    assert "mot de passe a été modifié" in changed[1] and changed[2].endswith("L'équipe Trasséo")

"""Connexion unique par l'annuaire de l'organisation (OpenID Connect, comparaison C12)."""

import base64
import hashlib
import json
import time
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.services import org_sso, ratelimit
from tests.conftest import TEST_PASSWORD, register
from tests.test_billing import set_subscription
from tests.test_organizations import add_member

AUTH = "/api/v1/auth"
ISSUER = "https://login.ong-kivu.org/realms/ong"


def _jwt(claims: dict[str, Any]) -> str:
    def part(data: dict[str, Any]) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()

    return f"{part({'alg': 'RS256', 'typ': 'JWT'})}.{part(claims)}.c2ln"


@pytest.fixture
def idp(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Annuaire (Keycloak fictif) et DNS sur HTTPS simulés."""
    state: dict[str, Any] = {"email": "awa@ong-kivu.org", "txt": "", "iss": ISSUER}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.startswith(org_sso.DOH_URL):
            assert request.url.params["name"] == "_trasseo.ong-kivu.org"
            answers = [{"type": 16, "data": f'"{state["txt"]}"'}] if state["txt"] else []
            return httpx.Response(200, json={"Status": 0, "Answer": answers})
        if url == f"{ISSUER}/.well-known/openid-configuration":
            return httpx.Response(
                200,
                json={
                    "issuer": ISSUER,
                    "authorization_endpoint": f"{ISSUER}/protocol/openid-connect/auth",
                    "token_endpoint": f"{ISSUER}/protocol/openid-connect/token",
                },
            )
        if url == f"{ISSUER}/protocol/openid-connect/token":
            form = parse_qs(request.content.decode())
            assert form["client_secret"] == ["le-secret"] and form["code_verifier"][0]
            claims = {
                "iss": state["iss"],
                "aud": "trasseo",
                "exp": int(time.time()) + 300,
                "nonce": state["nonce"],
                "email": state["email"],
                "email_verified": True,
            }
            return httpx.Response(200, json={"id_token": _jwt(claims)})
        return httpx.Response(404)

    monkeypatch.setattr(org_sso, "transport", httpx.MockTransport(handler))
    return state


async def _round(
    client: AsyncClient, state: dict[str, Any], email: str, **extra: str
) -> httpx.Response:
    r = await client.get(f"{AUTH}/sso/start", params={"email": email, **extra})
    assert r.status_code == 302, r.text
    location = r.headers["location"]
    if "sso_error" in location:
        return r
    params = parse_qs(urlparse(location).query)
    assert params["redirect_uri"] == [f"{get_settings().public_url}/api/v1/auth/sso/callback"]
    assert params["login_hint"] == [email]
    state["nonce"] = params["nonce"][0]
    client.cookies.set(org_sso.COOKIE, r.cookies[org_sso.COOKIE])
    return await client.get(
        f"{AUTH}/sso/callback", params={"code": "le-code", "state": params["state"][0]}
    )


async def _exchange(client: AsyncClient, response: httpx.Response) -> dict[str, Any]:
    location = response.headers["location"]
    assert "/login#sso=" in location, location
    r = await client.post(f"{AUTH}/oauth/exchange", json={"ticket": location.split("#sso=")[1]})
    assert r.status_code == 200, r.text
    me = await client.get(
        f"{AUTH}/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}
    )
    result: dict[str, Any] = me.json()
    return result


async def test_org_directory_sign_in(client: AsyncClient, idp: dict[str, Any]) -> None:
    ratelimit.clear_memory()
    ctx = await register(client, "admin@ong-kivu.org", "ONG Kivu")
    h = ctx["headers"]
    sso = f"/api/v1/orgs/{ctx['org_id']}/sso"
    # Réservé à la formule Institution.
    assert (await client.get(sso, headers=h)).status_code == 402
    await set_subscription(ctx["org_id"], plan="institution")

    body = {
        "issuer": ISSUER + "/",
        "client_id": "trasseo",
        "client_secret": "le-secret",
        "domains": ["@ONG-Kivu.org"],
        "auto_provision": True,
        "default_role": "field_agent",
    }
    for bad in (["gmail.com"], ["pas un domaine"]):
        r = await client.put(sso, headers=h, json={**body, "domains": bad})
        assert r.status_code == 422
    r = await client.put(sso, headers=h, json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["domains"] == [{"domain": "ong-kivu.org", "verified": False}]
    assert out["has_secret"] and "client_secret" not in out and not out["active"]
    assert out["txt_value"].startswith("trasseo-verification=")
    # Activer sans domaine prouvé : refusé.
    assert (await client.put(sso, headers=h, json={**body, "enabled": True})).status_code == 422
    assert (await client.post(f"{sso}/test", headers=h)).json()["ok"] is True

    # Un autre espace ne peut pas réclamer le même domaine.
    other = await register(client, "boss@autre.org", "Autre ONG")
    await set_subscription(other["org_id"], plan="institution")
    r = await client.put(f"/api/v1/orgs/{other['org_id']}/sso", headers=other["headers"], json=body)
    assert r.status_code == 409

    idp["txt"] = "trasseo-verification=faux"
    assert not (await client.post(f"{sso}/verify", headers=h)).json()["domains"][0]["verified"]
    idp["txt"] = out["txt_value"]
    assert (await client.post(f"{sso}/verify", headers=h)).json()["domains"][0]["verified"]
    # Le secret n'est pas renvoyé : un enregistrement sans secret le garde.
    r = await client.put(sso, headers=h, json={**body, "client_secret": None, "enabled": True})
    assert r.status_code == 200 and r.json()["active"], r.text

    lookup = await client.get(f"{AUTH}/sso/lookup", params={"email": "x@ong-kivu.org"})
    assert lookup.json() == {"sso": True, "enforced": False}
    lookup = await client.get(f"{AUTH}/sso/lookup", params={"email": "x@autre.org"})
    assert lookup.json() == {"sso": False, "enforced": False}

    # Première connexion : compte créé et ajouté à l'espace comme agent de terrain.
    me = await _exchange(client, await _round(client, idp, "awa@ong-kivu.org"))
    assert me["email"] == "awa@ong-kivu.org"
    assert [(o["id"], o["role"]) for o in me["organizations"]] == [(ctx["org_id"], "field_agent")]
    # Depuis l'application mobile : retour à l'application, ticket lié au secret du téléphone.
    challenge = base64.urlsafe_b64encode(hashlib.sha256(b"secret").digest()).rstrip(b"=").decode()
    r = await _round(client, idp, "awa@ong-kivu.org", app_challenge=challenge)
    assert r.headers["location"].startswith("trasseo://login#sso=")
    ticket = {"ticket": r.headers["location"].split("#sso=")[1]}
    assert (await client.post(f"{AUTH}/oauth/exchange", json=ticket)).status_code == 401
    r = await client.post(f"{AUTH}/oauth/exchange", json={**ticket, "verifier": "secret"})
    assert r.status_code == 200, r.text
    # Émetteur différent dans le jeton : refusé.
    idp["iss"] = "https://ailleurs.example/realms/x"
    r = await _round(client, idp, "awa@ong-kivu.org")
    assert r.headers["location"].endswith("sso_error=failed")
    idp["iss"] = ISSUER
    # Personne inscrite ailleurs, hors de l'espace, sans création automatique : refusée.
    await client.put(
        sso,
        headers=h,
        json={**body, "client_secret": None, "enabled": True, "auto_provision": False},
    )
    await register(client, "jean@ong-kivu.org", "Espace de Jean")
    idp["email"] = "jean@ong-kivu.org"
    r = await _round(client, idp, "jean@ong-kivu.org")
    assert r.headers["location"].endswith("sso_error=unknown")

    # Connexion imposée : mot de passe refusé pour les membres, pas pour l'administrateur.
    await client.put(
        sso,
        headers=h,
        json={**body, "client_secret": None, "enabled": True, "enforced": True},
    )
    await add_member(client, ctx, "paul@ong-kivu.org", "project_manager")
    r = await client.post(
        f"{AUTH}/login", json={"email": "paul@ong-kivu.org", "password": TEST_PASSWORD}
    )
    assert r.status_code == 403 and "annuaire" in r.json()["detail"]
    r = await client.post(
        f"{AUTH}/login", json={"email": "admin@ong-kivu.org", "password": TEST_PASSWORD}
    )
    assert r.status_code == 200, r.text

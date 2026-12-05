"""Double authentification : code à 6 chiffres par e-mail et clés d'accès (passkeys)."""

import hashlib
import json
import secrets
import struct
from typing import Any
from unittest.mock import patch

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from httpx import AsyncClient
from sqlalchemy import text
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url, encode_cbor

from app.core.config import get_settings
from app.services import mfa
from tests.conftest import owner_engine, register
from tests.test_sessions import AUTH, PASSWORD

ORIGIN = "https://localhost"


class Mailbox:
    """Remplace l'envoi SMTP : garde les messages envoyés."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    async def send(self, to: str, subject: str, body: str) -> bool:
        self.sent.append((to, subject, body))
        return True

    def last_code(self) -> str:
        body = self.sent[-1][2]
        return next(line for line in body.splitlines() if line.isdigit() and len(line) == 6)


@pytest.fixture
def mailbox() -> Any:
    box = Mailbox()
    with (
        patch("app.services.mailer.enabled", return_value=True),
        patch("app.services.mailer.send", box.send),
    ):
        yield box


async def _allow_resend() -> None:
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("UPDATE users SET email_otp_sent_at = now() - interval '2 minutes'")
        )


async def _enable_email(client: AsyncClient, h: dict[str, str], mailbox: Mailbox) -> list[str]:
    r = await client.post(f"{AUTH}/email-code", headers=h)
    assert r.status_code == 200 and r.json()["email_hint"] == "a***@example.org"
    r = await client.post(f"{AUTH}/email-otp/enable", headers=h, json={"code": "000000"})
    assert r.status_code == 422 or mailbox.last_code() == "000000"
    r = await client.post(f"{AUTH}/email-otp/enable", headers=h, json={"code": mailbox.last_code()})
    assert r.status_code == 200, r.text
    return list(r.json()["recovery_codes"])


async def test_email_code_login(client: AsyncClient, mailbox: Mailbox) -> None:
    ctx = await register(client, "a@example.org")
    h = ctx["headers"]
    recovery = await _enable_email(client, h, mailbox)
    assert len(recovery) == 10
    me = (await client.get(f"{AUTH}/me", headers=h)).json()
    assert me["email_otp_enabled"] and me["mfa_enabled"] and not me["mfa_recommended"]
    assert me["totp_enabled"] is False

    creds = {"email": "a@example.org", "password": PASSWORD}
    await _allow_resend()
    r = await client.post(f"{AUTH}/login", json=creds)
    # Mot de passe accepté : le code part par e-mail, l'interface le demande.
    assert r.status_code == 401 and r.headers["x-otp-required"] == "1"
    assert r.headers["x-mfa-methods"] == "email"
    assert r.headers["x-otp-email"] == "a***@example.org"
    # Bienvenue à l'inscription, code d'activation, puis code de connexion.
    assert len(mailbox.sent) == 3 and mailbox.sent[-1][0] == "a@example.org"
    code = mailbox.last_code()
    # Nouvelle tentative tout de suite : pas de second e-mail, le premier code reste valable.
    r = await client.post(f"{AUTH}/login", json=creds)
    assert r.status_code == 401 and len(mailbox.sent) == 3
    wrong = "123456" if code != "123456" else "654321"
    assert (await client.post(f"{AUTH}/login", json={**creds, "otp": wrong})).status_code == 401
    r = await client.post(f"{AUTH}/login", json={**creds, "otp": code})
    assert r.status_code == 200, r.text
    # Un code ne sert qu'une fois.
    assert (await client.post(f"{AUTH}/login", json={**creds, "otp": code})).status_code == 401

    # Le code de secours ouvre aussi la session.
    r = await client.post(f"{AUTH}/login", json={**creds, "otp": recovery[0]})
    assert r.status_code == 200

    # Journal : la méthode de connexion est inscrite.
    async with owner_engine.begin() as conn:
        methods = (
            await conn.execute(
                text("SELECT data->>'method' FROM audit_logs WHERE action = 'auth.login'")
            )
        ).scalars()
        assert {"password+email", "password+recovery"} <= set(methods)


async def test_email_code_expires_and_limits_attempts(
    client: AsyncClient, mailbox: Mailbox
) -> None:
    ctx = await register(client, "a@example.org")
    await _enable_email(client, ctx["headers"], mailbox)
    creds = {"email": "a@example.org", "password": PASSWORD}
    await _allow_resend()
    await client.post(f"{AUTH}/login", json=creds)
    code = mailbox.last_code()
    wrong = "123456" if code != "123456" else "654321"
    for _ in range(mfa.EMAIL_CODE_ATTEMPTS):
        await client.post(f"{AUTH}/login", json={**creds, "otp": wrong})
    # Trop d'essais : le bon code ne vaut plus rien.
    from app.services import ratelimit

    ratelimit.clear_memory()
    assert (await client.post(f"{AUTH}/login", json={**creds, "otp": code})).status_code == 401

    await _allow_resend()
    await client.post(f"{AUTH}/login", json={**creds, "send_email_code": True})
    code = mailbox.last_code()
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("UPDATE users SET email_otp_expires_at = now() - interval '1 second'")
        )
    assert (await client.post(f"{AUTH}/login", json={**creds, "otp": code})).status_code == 401


async def test_email_code_without_smtp(client: AsyncClient, mailbox: Mailbox) -> None:
    ctx = await register(client, "a@example.org")
    await _enable_email(client, ctx["headers"], mailbox)
    await _allow_resend()
    with patch("app.services.mailer.enabled", return_value=False):
        r = await client.post(
            f"{AUTH}/login", json={"email": "a@example.org", "password": PASSWORD}
        )
        assert r.status_code == 401 and r.headers["x-otp-email"] == "unavailable"
        r = await client.post(f"{AUTH}/email-code", headers=ctx["headers"])
        assert r.status_code == 409


async def test_email_code_disable_and_account_deletion(
    client: AsyncClient, mailbox: Mailbox
) -> None:
    ctx = await register(client, "a@example.org")
    h = ctx["headers"]
    await _enable_email(client, h, mailbox)
    # Supprimer son compte demande alors un code : sans lui, refusé.
    r = await client.post(f"{AUTH}/me/delete", headers=h, json={"password": PASSWORD})
    assert r.status_code == 422
    await _allow_resend()
    await client.post(f"{AUTH}/email-code", headers=h)
    r = await client.post(f"{AUTH}/email-otp/disable", headers=h, json={"code": "999999x"})
    assert r.status_code == 422
    r = await client.post(
        f"{AUTH}/email-otp/disable", headers=h, json={"code": mailbox.last_code()}
    )
    assert r.status_code == 204
    me = (await client.get(f"{AUTH}/me", headers=h)).json()
    # Plus aucune méthode : les codes de secours sont retirés.
    assert not me["mfa_enabled"] and me["recovery_codes_left"] == 0
    r = await client.post(f"{AUTH}/login", json={"email": "a@example.org", "password": PASSWORD})
    assert r.status_code == 200


# --- Clés d'accès --------------------------------------------------------------------------


class Authenticator:
    """Authentificateur logiciel (comme Windows Hello ou Touch ID), clé ECDSA P-256."""

    def __init__(self) -> None:
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.credential_id = secrets.token_bytes(16)
        self.count = 0
        self.user_handle = b""

    def _rp_hash(self) -> bytes:
        return hashlib.sha256(b"localhost").digest()

    def _client_data(self, kind: str, challenge: str, origin: str) -> bytes:
        return json.dumps(
            {"type": kind, "challenge": challenge, "origin": origin, "crossOrigin": False}
        ).encode()

    def create(self, options: dict[str, Any], origin: str = ORIGIN) -> dict[str, Any]:
        numbers = self.key.public_key().public_numbers()
        cose = encode_cbor(
            {
                1: 2,
                3: -7,
                -1: 1,
                -2: numbers.x.to_bytes(32, "big"),
                -3: numbers.y.to_bytes(32, "big"),
            }
        )
        auth_data = (
            self._rp_hash()
            + bytes([0x45])  # présence, vérification de la personne, données de la clé
            + struct.pack(">I", 0)
            + bytes(16)
            + struct.pack(">H", len(self.credential_id))
            + self.credential_id
            + cose
        )
        self.user_handle = base64url_to_bytes(options["user"]["id"])
        attestation = encode_cbor({"fmt": "none", "attStmt": {}, "authData": auth_data})
        raw = bytes_to_base64url(self.credential_id)
        return {
            "id": raw,
            "rawId": raw,
            "type": "public-key",
            "response": {
                "clientDataJSON": bytes_to_base64url(
                    self._client_data("webauthn.create", options["challenge"], origin)
                ),
                "attestationObject": bytes_to_base64url(attestation),
                "transports": ["internal"],
            },
        }

    def get(self, options: dict[str, Any], origin: str = ORIGIN) -> dict[str, Any]:
        self.count += 1
        auth_data = self._rp_hash() + bytes([0x05]) + struct.pack(">I", self.count)
        client_data = self._client_data("webauthn.get", options["challenge"], origin)
        signature = self.key.sign(
            auth_data + hashlib.sha256(client_data).digest(), ec.ECDSA(hashes.SHA256())
        )
        raw = bytes_to_base64url(self.credential_id)
        return {
            "id": raw,
            "rawId": raw,
            "type": "public-key",
            "response": {
                "clientDataJSON": bytes_to_base64url(client_data),
                "authenticatorData": bytes_to_base64url(auth_data),
                "signature": bytes_to_base64url(signature),
                "userHandle": bytes_to_base64url(self.user_handle),
            },
        }


async def _register_passkey(
    client: AsyncClient, h: dict[str, str], device: Authenticator
) -> dict[str, Any]:
    r = await client.post(f"{AUTH}/passkeys/options", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["options"]["rp"]["id"] == "localhost"
    assert body["options"]["authenticatorSelection"]["residentKey"] == "required"
    r = await client.post(
        f"{AUTH}/passkeys",
        headers=h,
        json={
            "challenge_id": body["challenge_id"],
            "credential": device.create(body["options"]),
            "name": "Ordinateur du bureau",
        },
    )
    assert r.status_code == 201, r.text
    return dict(r.json())


async def _passkey_login(
    client: AsyncClient, device: Authenticator, email: str | None = None, origin: str = ORIGIN
) -> Any:
    r = await client.post(f"{AUTH}/passkey/login/options", json={"email": email})
    assert r.status_code == 200
    body = r.json()
    return await client.post(
        f"{AUTH}/passkey/login",
        json={
            "challenge_id": body["challenge_id"],
            "credential": device.get(body["options"], origin),
        },
    )


async def test_passkey_register_and_login(client: AsyncClient) -> None:
    assert get_settings().public_url.startswith(ORIGIN)
    ctx = await register(client, "a@example.org")
    h = ctx["headers"]
    device = Authenticator()
    answer = await _register_passkey(client, h, device)
    assert len(answer["recovery_codes"]) == 10
    keys = (await client.get(f"{AUTH}/passkeys", headers=h)).json()
    assert [k["name"] for k in keys] == ["Ordinateur du bureau"]
    me = (await client.get(f"{AUTH}/me", headers=h)).json()
    assert me["passkeys"] == 1 and me["mfa_enabled"] and not me["mfa_recommended"]

    # Connexion sans mot de passe, avec ou sans l'adresse.
    r = await _passkey_login(client, device)
    assert r.status_code == 200, r.text
    tokens = r.json()
    me = (
        await client.get(
            f"{AUTH}/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}
        )
    ).json()
    assert me["email"] == "a@example.org"
    assert (await _passkey_login(client, device, "a@example.org")).status_code == 200

    # Mot de passe seul : la clé d'accès (ou un code de secours) est demandée.
    creds = {"email": "a@example.org", "password": PASSWORD}
    r = await client.post(f"{AUTH}/login", json=creds)
    assert r.status_code == 401 and r.headers["x-mfa-methods"] == "passkey"
    r = await client.post(f"{AUTH}/login", json={**creds, "otp": answer["recovery_codes"][0]})
    assert r.status_code == 200

    # Autre site, défi rejoué, clé inconnue : refusés.
    assert (
        await _passkey_login(client, device, origin="https://pirate.example")
    ).status_code == 401
    r = await client.post(f"{AUTH}/passkey/login/options", json={})
    body = r.json()
    credential = device.get(body["options"])
    payload = {"challenge_id": body["challenge_id"], "credential": credential}
    assert (await client.post(f"{AUTH}/passkey/login", json=payload)).status_code == 200
    assert (await client.post(f"{AUTH}/passkey/login", json=payload)).status_code == 401
    assert (await _passkey_login(client, Authenticator())).status_code == 401

    # Retirer la clé : mot de passe redemandé ; plus aucune méthode, plus de codes de secours.
    key_id = keys[0]["id"]
    r = await client.post(f"{AUTH}/passkeys/{key_id}/delete", headers=h, json={"password": "x"})
    assert r.status_code == 422
    r = await client.post(
        f"{AUTH}/passkeys/{key_id}/delete", headers=h, json={"password": PASSWORD}
    )
    assert r.status_code == 204
    me = (await client.get(f"{AUTH}/me", headers=h)).json()
    assert me["passkeys"] == 0 and not me["mfa_enabled"] and me["recovery_codes_left"] == 0
    assert (await _passkey_login(client, device)).status_code == 401


async def test_passkey_is_per_user(client: AsyncClient) -> None:
    a = await register(client, "a@example.org", org="Org A")
    b = await register(client, "b@example.org", org="Org B")
    device = Authenticator()
    keys_before = await _register_passkey(client, a["headers"], device)
    assert keys_before["recovery_codes"]
    # B ne voit ni ne supprime la clé de A.
    assert (await client.get(f"{AUTH}/passkeys", headers=b["headers"])).json() == []
    key_id = (await client.get(f"{AUTH}/passkeys", headers=a["headers"])).json()[0]["id"]
    r = await client.post(
        f"{AUTH}/passkeys/{key_id}/delete", headers=b["headers"], json={"password": PASSWORD}
    )
    assert r.status_code == 404
    # Défi créé pour A, réponse envoyée par B : refusé.
    r = await client.post(f"{AUTH}/passkeys/options", headers=a["headers"])
    body = r.json()
    r = await client.post(
        f"{AUTH}/passkeys",
        headers=b["headers"],
        json={
            "challenge_id": body["challenge_id"],
            "credential": Authenticator().create(body["options"]),
        },
    )
    assert r.status_code == 422

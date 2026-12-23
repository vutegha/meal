"""Application mobile des agents : appels depuis les pages gardées dans le téléphone."""

import pytest
from httpx import AsyncClient

from tests.conftest import TEST_PASSWORD


@pytest.mark.parametrize("origin", ["https://localhost", "capacitor://localhost"])
async def test_mobile_origins_are_allowed(client: AsyncClient, origin: str) -> None:
    r = await client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == origin


async def test_login_headers_are_readable_by_the_app(client: AsyncClient) -> None:
    """Sans eux, l'application ne saurait pas qu'un code de double authentification est attendu."""
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": "inconnu@ong.org", "password": TEST_PASSWORD},
        headers={"Origin": "https://localhost"},
    )
    exposed = r.headers["access-control-expose-headers"]
    for name in ("X-OTP-Required", "X-MFA-Methods", "X-OTP-Email", "X-Email-Unverified"):
        assert name in exposed


async def test_other_origins_stay_refused(client: AsyncClient) -> None:
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": "inconnu@ong.org", "password": TEST_PASSWORD},
        headers={"Origin": "https://exemple-malveillant.org"},
    )
    assert "access-control-allow-origin" not in r.headers

"""Application Android (Trusted Web Activity) : fichier de lien avec le site."""

from httpx import AsyncClient
from pytest import MonkeyPatch

from app.main import settings


async def test_asset_links_empty_without_fingerprint(client: AsyncClient) -> None:
    r = await client.get("/.well-known/assetlinks.json")
    assert r.status_code == 200
    assert r.json() == []


async def test_asset_links_lists_package_and_fingerprints(
    client: AsyncClient, monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "android_package", "com.ledinitiatives.trasseo")
    monkeypatch.setattr(settings, "android_sha256_fingerprints", " ab:cd , EF:01 ,")
    r = await client.get("/.well-known/assetlinks.json")
    assert r.json() == [
        {
            "relation": ["delegate_permission/common.handle_all_urls"],
            "target": {
                "namespace": "android_app",
                "package_name": "com.ledinitiatives.trasseo",
                "sha256_cert_fingerprints": ["AB:CD", "EF:01"],
            },
        }
    ]

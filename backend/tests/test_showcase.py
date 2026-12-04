from io import BytesIO
from typing import Any

from httpx import AsyncClient
from PIL import Image

from tests.conftest import register
from tests.test_admin import platform_admin

ADMIN = "/api/v1/admin/showcase"
PUBLIC = "/api/v1/public/showcase"


def png() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (60, 20), (20, 120, 90)).save(buffer, format="PNG")
    return buffer.getvalue()


def sample(**extra: Any) -> dict[str, Any]:
    return {
        "author_name": "Exemple Expert",
        "role_fr": "Responsable MEAL",
        "role_en": "MEAL lead",
        "organization": "ONG Exemple",
        "quote_fr": "Un avis d'exemple.",
        "quote_en": "A sample quote.",
        **extra,
    }


async def test_references_are_managed_and_published(client: AsyncClient) -> None:
    admin = await platform_admin(client)
    h = admin["headers"]
    r = await client.post(
        f"{ADMIN}/references",
        headers=h,
        json={"name": " UCBC ", "website": "https://ucbc.org", "position": 1},
    )
    assert r.status_code == 201
    ref = r.json()
    assert ref["name"] == "UCBC" and ref["published"] is False and ref["has_logo"] is False
    # Brouillon : rien sur le site public.
    assert (await client.get(PUBLIC)).json()["references"] == []

    r = await client.put(
        f"{ADMIN}/references/{ref['id']}/logo",
        headers=h,
        files={"file": ("logo.png", png(), "image/png")},
    )
    assert r.json()["has_logo"] is True
    assert (await client.get(f"/api/v1/public/references/{ref['id']}/logo")).status_code == 404

    body = {"name": "UCBC", "website": "https://ucbc.org", "position": 1, "published": True}
    assert (await client.put(f"{ADMIN}/references/{ref['id']}", headers=h, json=body)).is_success
    public = (await client.get(PUBLIC)).json()["references"]
    assert [item["name"] for item in public] == ["UCBC"]
    logo = await client.get("/api/v1" + public[0]["logo_url"])
    assert logo.status_code == 200 and logo.headers["content-type"] == "image/png"

    bad = await client.put(
        f"{ADMIN}/references/{ref['id']}/logo",
        headers=h,
        files={"file": ("logo.txt", b"pas une image", "image/png")},
    )
    assert bad.status_code == 422
    assert (await client.delete(f"{ADMIN}/references/{ref['id']}", headers=h)).status_code == 204
    assert (await client.get(PUBLIC)).json()["references"] == []


async def test_testimonial_needs_consent_to_be_published(client: AsyncClient) -> None:
    admin = await platform_admin(client)
    h = admin["headers"]
    r = await client.post(f"{ADMIN}/testimonials", headers=h, json=sample(published=True))
    assert r.status_code == 422
    r = await client.post(f"{ADMIN}/testimonials", headers=h, json=sample())
    assert r.status_code == 201
    item = r.json()
    body = sample(consent=True, published=True, quote_fr=" ")
    r = await client.put(f"{ADMIN}/testimonials/{item['id']}", headers=h, json=body)
    assert r.status_code == 422
    body = sample(consent=True, published=True)
    r = await client.put(f"{ADMIN}/testimonials/{item['id']}", headers=h, json=body)
    assert r.status_code == 200
    r = await client.put(
        f"{ADMIN}/testimonials/{item['id']}/photo",
        headers=h,
        files={"file": ("photo.png", png(), "image/png")},
    )
    assert r.json()["has_photo"] is True
    public = (await client.get(PUBLIC)).json()["testimonials"]
    assert public[0]["quote_en"] == "A sample quote."
    assert (await client.get("/api/v1" + public[0]["photo_url"])).status_code == 200


async def test_showcase_admin_is_reserved_to_the_platform_team(client: AsyncClient) -> None:
    ctx = await register(client, "user@x.org")
    assert (await client.get(ADMIN, headers=ctx["headers"])).status_code == 404
    assert (await client.get(ADMIN)).status_code == 401
    r = await client.post(f"{ADMIN}/references", headers=ctx["headers"], json={"name": "X Y"})
    assert r.status_code == 404


async def test_sample_testimonials_script(client: AsyncClient) -> None:
    from app.scripts import showcase_demo

    await showcase_demo.main(remove=False)
    await showcase_demo.main(remove=False)
    public = (await client.get(PUBLIC)).json()["testimonials"]
    assert len(public) == 3 and all("(Exemple)" in item["author_name"] for item in public)
    assert (await client.get("/api/v1" + public[0]["photo_url"])).status_code == 200
    await showcase_demo.main(remove=True)
    assert (await client.get(PUBLIC)).json()["testimonials"] == []

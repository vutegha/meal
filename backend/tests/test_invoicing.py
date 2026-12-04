import unicodedata
from io import BytesIO
from typing import Any

import pymupdf
from httpx import AsyncClient
from PIL import Image

from tests.conftest import register
from tests.test_admin import platform_admin
from tests.test_payments import announce


def pdf_text(content: bytes) -> str:
    text = "".join(page.get_text() for page in pymupdf.open(stream=content, filetype="pdf"))
    return unicodedata.normalize("NFKC", text)


async def receipt(client: AsyncClient, ctx: dict[str, Any], payment_id: str) -> str:
    r = await client.get(
        f"/api/v1/orgs/{ctx['org_id']}/billing/payments/{payment_id}/receipt.pdf",
        headers=ctx["headers"],
    )
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    return pdf_text(r.content)


def png() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (40, 20), (200, 30, 30)).save(buffer, format="PNG")
    return buffer.getvalue()


async def test_invoice_uses_default_issuer(client: AsyncClient) -> None:
    ctx = await register(client, "default@x.org", org="ONG Espoir")
    payment = (await announce(client, ctx, plan="team", cycle="annual"))["payment"]
    text = await receipt(client, ctx, payment["id"])
    for expected in (
        "FACTURE",
        "LED Initiatives SARL",
        "20-B-00343",
        "01-932-N59916D",
        "A2032445P",
        "Kinshasa",
        "Complexe VISSO",
        "info@ledinitiatives.com",
        "RAWBANK",
        "01067212001-07",
        "RAWBCDKI",
        "Nous vous remercions de votre confiance.",
        "Sous-total",
        "Admin & Fin",
        "ONG Espoir",
        "default@x.org",
        payment["receipt_number"],
    ):
        assert expected in text, expected


async def test_platform_and_client_settings_are_layered(client: AsyncClient) -> None:
    admin = await platform_admin(client)
    ctx = await register(client, "client@x.org", org="Client A")
    other = await register(client, "other@x.org", org="Client B")

    r = await client.get("/api/v1/admin/invoicing", headers=admin["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["effective"]["rccm"] == "20-B-00343"
    assert r.json()["issuer"]["rccm"] is None

    # Valeurs de la plateforme : la banque change pour tous les clients.
    r = await client.put(
        "/api/v1/admin/invoicing",
        headers=admin["headers"],
        json={"bank_name": "EQUITY BCDC", "vat_rate": "16", "rccm": "  "},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["issuer"]["bank_name"] == "EQUITY BCDC"
    assert data["issuer"]["rccm"] is None  # vide : la valeur par défaut reste
    assert data["effective"]["rccm"] == "20-B-00343"

    # Valeurs propres au client A : signataire et coordonnées du client.
    r = await client.put(
        f"/api/v1/admin/invoicing/orgs/{ctx['org_id']}",
        headers=admin["headers"],
        json={
            "issuer": {"signatory_name": "Marie Kahindo", "vat_rate": "0"},
            "customer": {"name": "Association A asbl", "tax_number": "A9999999Z"},
        },
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["effective"]["bank_name"] == "EQUITY BCDC"
    assert data["effective"]["signatory_name"] == "Marie Kahindo"
    assert data["platform"]["vat_rate"] == "16"

    a = (await announce(client, ctx, plan="team", cycle="annual"))["payment"]
    text = await receipt(client, ctx, a["id"])
    assert "EQUITY BCDC" in text and "Marie Kahindo" in text
    assert "Association A asbl" in text and "A9999999Z" in text
    assert "T.V.A. (0 %)" in text

    b = (await announce(client, other, plan="team", cycle="annual"))["payment"]
    text = await receipt(client, other, b["id"])
    assert "EQUITY BCDC" in text and "Marie Kahindo" not in text
    assert "Client B" in text and "T.V.A. (16 %)" in text

    # Aperçu du back-office.
    r = await client.get(
        "/api/v1/admin/invoicing/preview.pdf",
        headers=admin["headers"],
        params={"organization_id": ctx["org_id"]},
    )
    assert r.status_code == 200
    assert "Association A asbl" in pdf_text(r.content)


async def test_client_admin_edits_only_its_own_details(client: AsyncClient) -> None:
    ctx = await register(client, "self@x.org", org="Client C")
    other = await register(client, "nosy@x.org", org="Client D")
    url = f"/api/v1/orgs/{ctx['org_id']}/billing/invoice-details"

    r = await client.put(
        url,
        headers=ctx["headers"],
        json={"name": "Client C SARL", "address": "Av. Kasa-Vubu 10, Kinshasa", "phone": ""},
    )
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Client C SARL"
    assert r.json()["phone"] is None
    assert (await client.get(url, headers=ctx["headers"])).json()["address"].startswith("Av.")

    # Un autre espace ne lit ni n'écrit ces coordonnées ; le back-office lui reste fermé.
    assert (await client.get(url, headers=other["headers"])).status_code == 404
    assert (await client.put(url, headers=other["headers"], json={})).status_code == 404
    assert (await client.get("/api/v1/admin/invoicing", headers=ctx["headers"])).status_code == 404

    payment = (await announce(client, ctx, plan="team", cycle="monthly"))["payment"]
    assert "Client C SARL" in await receipt(client, ctx, payment["id"])


async def test_logos(client: AsyncClient) -> None:
    admin = await platform_admin(client)
    ctx = await register(client, "logo@x.org")

    r = await client.get("/api/v1/admin/invoicing/logo", headers=admin["headers"])
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    default = r.content

    r = await client.put(
        "/api/v1/admin/invoicing/logo",
        headers=admin["headers"],
        files={"file": ("logo.png", png(), "image/png")},
    )
    assert r.status_code == 200, r.text
    assert r.json()["has_logo"] is True
    assert (await client.get("/api/v1/admin/invoicing/logo", headers=admin["headers"])).content != (
        default
    )

    r = await client.put(
        "/api/v1/admin/invoicing/logo",
        headers=admin["headers"],
        files={"file": ("logo.txt", b"pas une image", "image/png")},
    )
    assert r.status_code == 422

    org_logo = f"/api/v1/admin/invoicing/orgs/{ctx['org_id']}/logo"
    assert (await client.get(org_logo, headers=admin["headers"])).status_code == 404
    r = await client.put(
        org_logo, headers=admin["headers"], files={"file": ("l.png", png(), "image/png")}
    )
    assert r.status_code == 200 and r.json()["has_logo"] is True
    r = await client.delete(org_logo, headers=admin["headers"])
    assert r.status_code == 200 and r.json()["has_logo"] is False

    r = await client.delete("/api/v1/admin/invoicing/logo", headers=admin["headers"])
    assert r.json()["has_logo"] is False


async def test_publisher_is_public_and_follows_the_back_office(client: AsyncClient) -> None:
    r = await client.get("/api/v1/legal/publisher")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["company_name"] == "LED Initiatives SARL"
    assert data["head_office"].startswith("Kinshasa")
    assert any("Complexe VISSO" in office for office in data["offices"])
    assert data["platform_url"] == "www.traceo.com"
    assert data["head_office_history"] == []
    # Jamais de coordonnées bancaires sur le site public.
    assert "RAWBANK" not in r.text and "01067212001" not in r.text

    admin = await platform_admin(client)
    r = await client.put(
        "/api/v1/admin/invoicing",
        json={
            "head_office": "Av. de la Justice 10, Gombe, Kinshasa",
            "office_address": (
                "Bureau de Goma, Av. du Port 12\nBureau de Lubumbashi, Av. Mama Yemo 5"
            ),
            "share_capital": "10 000 USD",
            "legal_representative": "Jean Exemple, gérant",
        },
        headers=admin["headers"],
    )
    assert r.status_code == 200, r.text
    assert [h["address"] for h in r.json()["head_office_history"]] == [
        "Kinshasa, République Démocratique du Congo"
    ]

    data = (await client.get("/api/v1/legal/publisher")).json()
    assert data["head_office"] == "Av. de la Justice 10, Gombe, Kinshasa"
    assert data["offices"] == [
        "Bureau de Goma, Av. du Port 12",
        "Bureau de Lubumbashi, Av. Mama Yemo 5",
    ]
    assert data["share_capital"] == "10 000 USD"
    assert data["legal_representative"] == "Jean Exemple, gérant"
    assert len(data["head_office_history"]) == 1

    # Enregistrer sans changer le siège n'ajoute rien à l'historique.
    r = await client.put(
        "/api/v1/admin/invoicing",
        json={"head_office": "Av. de la Justice 10, Gombe, Kinshasa"},
        headers=admin["headers"],
    )
    assert len(r.json()["head_office_history"]) == 1


async def test_invoice_lists_every_office(client: AsyncClient) -> None:
    admin = await platform_admin(client)
    await client.put(
        "/api/v1/admin/invoicing",
        json={"office_address": "Goma, Complexe VISSO\nBukavu, Av. Kabare 3"},
        headers=admin["headers"],
    )
    ctx = await register(client, "offices@x.org", org="ONG Bureaux")
    payment = (await announce(client, ctx, plan="team", cycle="annual"))["payment"]
    text = await receipt(client, ctx, payment["id"])
    assert "Goma, Complexe VISSO" in text and "Bukavu, Av. Kabare 3" in text

from io import BytesIO

from httpx import AsyncClient
from openpyxl import Workbook
from PIL import Image

from tests.conftest import register
from tests.test_organizations import add_member, login


async def test_settings_and_logo(client: AsyncClient) -> None:
    ctx = await register(client, "admin@example.org")
    h, org = ctx["headers"], ctx["org_id"]
    await add_member(client, ctx, "agent@example.org", "field_agent")
    agent = await login(client, "agent@example.org")

    url = f"/api/v1/orgs/{org}/settings"
    assert (await client.get(url, headers=agent)).status_code == 403
    r = await client.patch(
        url, headers=h, json={"default_language": "en", "reminder_upcoming_days": 5}
    )
    assert r.status_code == 200, r.text
    assert r.json() == {
        "default_language": "en",
        "reminder_upcoming_days": 5,
        "reminder_escalation_days": 7,
        "auto_assign_days": 14,
        "project_scoping": False,
        "report_review_required": False,
    }
    assert (await client.patch(url, headers=h, json={"auto_assign_days": 0})).status_code == 422

    logo = f"/api/v1/orgs/{org}/logo"
    assert (await client.get(logo, headers=agent)).status_code == 404
    buffer = BytesIO()
    Image.new("RGB", (800, 400), "teal").save(buffer, format="JPEG")
    files = {"file": ("logo.jpg", buffer.getvalue(), "image/jpeg")}
    assert (await client.put(logo, headers=agent, files=files)).status_code == 403
    assert (await client.put(logo, headers=h, files=files)).status_code == 204
    r = await client.get(logo, headers=agent)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    profile = (await client.get(f"/api/v1/orgs/{org}/profile", headers=agent)).json()
    assert profile["logo_version"]
    bad = {"file": ("logo.txt", b"pas une image", "text/plain")}
    assert (await client.put(logo, headers=h, files=bad)).status_code == 422
    assert (await client.delete(logo, headers=h)).status_code == 204
    assert (await client.get(logo, headers=agent)).status_code == 404


async def test_import_members(client: AsyncClient) -> None:
    ctx = await register(client, "admin@example.org")
    h, org = ctx["headers"], ctx["org_id"]
    await add_member(client, ctx, "deja@example.org", "viewer")
    url = f"/api/v1/orgs/{org}/members/import"
    csv_text = (
        "E-mail;Nom complet;Rôle;Fonction\n"
        "amani@example.org;Amani K.;Agent terrain;Animateur\n"
        "neema@example.org;Neema B.;Chargé MEAL;Chargée de suivi-évaluation\n"
        "deja@example.org;Déjà là;Lecteur;\n"
        "pas-une-adresse;X;Lecteur;\n"
        "amani@example.org;Doublon;;\n"
        "zawadi@example.org;Zawadi;Astronaute;\n"
        "sans-nom@example.org;;;\n"
    )
    files = {"file": ("equipe.csv", csv_text.encode(), "text/csv")}

    r = await client.post(url, headers=h, files=files)
    assert r.status_code == 200, r.text
    preview = r.json()
    assert preview["dry_run"] is True and preview["added"] == 0
    status = [(row["email"], row["status"]) for row in preview["rows"]]
    assert status == [
        ("amani@example.org", "ok"),
        ("neema@example.org", "ok"),
        ("deja@example.org", "error"),
        ("pas-une-adresse", "error"),
        ("amani@example.org", "error"),
        ("zawadi@example.org", "error"),
        ("sans-nom@example.org", "error"),
    ]
    members = (await client.get(f"/api/v1/orgs/{org}/members", headers=h)).json()
    assert len(members) == 2  # rien n'a été créé

    r = await client.post(f"{url}?dry_run=false", headers=h, files=files)
    assert r.json()["added"] == 2 and r.json()["errors"] == 5
    members = {
        m["user"]["email"]: m
        for m in (await client.get(f"/api/v1/orgs/{org}/members", headers=h)).json()
    }
    assert members["neema@example.org"]["role"] == "meal_officer"
    assert members["neema@example.org"]["job_title"] == "Chargée de suivi-évaluation"
    assert members["amani@example.org"]["role"] == "field_agent"

    # Excel, avec des en-têtes en anglais.
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.append(["Email", "Name", "Role", "Job title"])
    sheet.append(["baraka@example.org", "Baraka", "finance", "Comptable"])
    buffer = BytesIO()
    book.save(buffer)
    xlsx = {"file": ("team.xlsx", buffer.getvalue(), "application/octet-stream")}
    r = await client.post(f"{url}?dry_run=false", headers=h, files=xlsx)
    assert r.json()["added"] == 1, r.text

    no_email = {"file": ("x.csv", b"Nom;Role\nA;Lecteur\n", "text/csv")}
    assert (await client.post(url, headers=h, files=no_email)).status_code == 422

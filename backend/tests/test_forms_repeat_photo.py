"""Comparaison C2 : groupes répétés et questions photo dans les formulaires."""

from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4

from httpx import AsyncClient
from openpyxl import Workbook, load_workbook

from app.services import xlsform
from tests.conftest import register
from tests.test_organizations import add_member, login
from tests.test_projects import create_project

PHOTO = (Path(__file__).parent / "fixtures" / "visage.jpg").read_bytes()

SURVEY: dict[str, Any] = {
    "title": "Enquête ménage",
    "fields": [
        {"key": "village", "label": "Village", "type": "text", "required": True},
        {
            "key": "membres",
            "label": "Membres du ménage",
            "type": "repeat",
            "required": True,
            "min": 1,
            "max": 10,
            "fields": [
                {"key": "prenom", "label": "Prénom", "type": "text", "personal": True},
                {
                    "key": "sexe",
                    "label": "Sexe",
                    "type": "select",
                    "options": ["Femme", "Homme"],
                    "required": True,
                },
                {"key": "age", "label": "Âge", "type": "integer", "min": 0, "max": 120},
                {
                    "key": "enceinte",
                    "label": "Enceinte ?",
                    "type": "yesno",
                    "show_if": [{"key": "sexe", "op": "equals", "value": "Femme"}],
                },
            ],
        },
        {"key": "abri", "label": "Photo de l'abri", "type": "photo"},
    ],
}


async def _setup(client: AsyncClient) -> tuple[dict[str, Any], str, dict[str, Any]]:
    ctx = await register(client, "meal@c2.org", "ONG C2")
    project = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    r = await client.post(f"{project}/forms", headers=ctx["headers"], json=SURVEY)
    assert r.status_code == 201, r.text
    form = r.json()
    url = f"{project}/forms/{form['id']}"
    await client.patch(url, headers=ctx["headers"], json={"status": "published"})
    return ctx, url, form


async def test_form_definition_rules(client: AsyncClient) -> None:
    ctx, url, form = await _setup(client)
    assert form["fields"][1]["fields"][3]["show_if"][0]["key"] == "sexe"
    h = ctx["headers"]
    bad_cases = [
        {"key": "g", "label": "Groupe", "type": "repeat"},
        {
            "key": "g",
            "label": "Groupe",
            "type": "repeat",
            "fields": [
                {
                    "key": "h",
                    "label": "Sous-groupe",
                    "type": "repeat",
                    "fields": [{"key": "x", "label": "X", "type": "text"}],
                }
            ],
        },
        {
            "key": "g",
            "label": "Groupe",
            "type": "repeat",
            "fields": [
                {"key": "x", "label": "X", "type": "text"},
                {"key": "x", "label": "Y", "type": "text"},
            ],
        },
    ]
    for bad in bad_cases:
        r = await client.post(
            url.rsplit("/", 1)[0], headers=h, json={"title": "Test", "fields": [bad]}
        )
        assert r.status_code == 422, bad


async def test_repeat_and_photo_answers(client: AsyncClient) -> None:
    ctx, url, _ = await _setup(client)
    h = ctx["headers"]
    member = {"prenom": "Aline", "sexe": "Femme", "age": 34, "enceinte": False}
    # Au moins une entrée, chacune contrôlée (message avec son numéro).
    r = await client.post(f"{url}/submissions", headers=h, json={"answers": {"village": "Kalehe"}})
    assert r.status_code == 422 and "Membres du ménage" in r.json()["detail"]
    r = await client.post(
        f"{url}/submissions",
        headers=h,
        json={"answers": {"village": "K", "membres": [member, {"sexe": "Autre"}]}},
    )
    assert r.status_code == 422 and "n° 2" in r.json()["detail"]
    # La question masquée d'une entrée n'est pas gardée.
    man = {"prenom": "Paul", "sexe": "Homme", "age": 40, "enceinte": True}

    # Photo : déposée d'abord (renvoi idempotent), puis citée par la réponse.
    client_uuid = str(uuid4())
    files = {"file": ("abri.jpg", PHOTO, "image/jpeg")}
    data = {"client_uuid": client_uuid, "consent_given": "true"}
    r = await client.post(f"{url}/photos", headers=h, files=files, data=data)
    assert r.status_code == 201, r.text
    photo = r.json()
    again = await client.post(f"{url}/photos", headers=h, files=files, data=data)
    assert again.status_code == 200 and again.json()["id"] == photo["id"]
    r = await client.post(
        f"{url}/photos", headers=h, files={"file": ("a.txt", b"bonjour", "text/plain")}
    )
    assert r.status_code == 415
    r = await client.post(
        f"{url}/submissions",
        headers=h,
        json={"answers": {"village": "K", "membres": [member], "abri": {"photo_id": str(uuid4())}}},
    )
    assert r.status_code == 422 and "Photo introuvable" in r.json()["detail"]
    answers = {"village": "Kalehe", "membres": [member, man], "abri": {"photo_id": photo["id"]}}
    r = await client.post(f"{url}/submissions", headers=h, json={"answers": answers})
    assert r.status_code == 201, r.text
    saved = r.json()["answers"]
    assert saved["membres"][1] == {"prenom": "Paul", "sexe": "Homme", "age": 40}
    assert saved["abri"] == {"photo_id": photo["id"]}
    # Une photo ne sert qu'à une réponse.
    r = await client.post(f"{url}/submissions", headers=h, json={"answers": answers})
    assert r.status_code == 422

    # Vignette floutée pour les lecteurs des réponses ; original réservé (visages).
    r = await client.get(f"{url}/photos/{photo['id']}/thumbnail", headers=h)
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    await add_member(client, ctx, "fin@c2.org", "finance")
    fin = await login(client, "fin@c2.org")
    assert (await client.get(f"{url}/photos/{photo['id']}/file", headers=fin)).status_code == 403
    assert (await client.get(f"{url}/photos/{photo['id']}/file", headers=h)).status_code == 200

    summary = (await client.get(f"{url}/summary", headers=h)).json()
    by_key = {f["key"]: f for f in summary["fields"]}
    assert by_key["membres"]["entries"] == 2 and by_key["abri"]["answered"] == 1

    # Export : une feuille par groupe répété, une ligne par entrée.
    r = await client.get(f"{url}/export.xlsx", headers=h)
    book = load_workbook(BytesIO(r.content))
    assert len(book.sheetnames) == 2
    rows = list(book.worksheets[1].iter_rows(values_only=True))
    assert len(rows) == 3 and rows[1][3] == "Femme"
    assert "Prénom" not in rows[0]  # question personnelle hors export simple

    # Supprimer la réponse supprime la photo.
    submissions = (await client.get(f"{url}/submissions", headers=h)).json()
    r = await client.delete(f"{url}/submissions/{submissions[0]['id']}", headers=h)
    assert r.status_code == 204
    assert (await client.get(f"{url}/photos/{photo['id']}/thumbnail", headers=h)).status_code == 404


def _xlsx(survey: list[dict[str, Any]], choices: list[dict[str, Any]]) -> bytes:
    book = Workbook()
    for title, rows in (("survey", survey), ("choices", choices)):
        sheet = book.active if title == "survey" else book.create_sheet()
        assert sheet is not None
        sheet.title = title
        header = list(dict.fromkeys(k for r in rows for k in r))
        sheet.append(header)
        for row in rows:
            sheet.append([row.get(k) for k in header])
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def test_xlsform_repeat_is_kept() -> None:
    survey = [
        {"type": "text", "name": "village", "label": "Village"},
        {"type": "begin_repeat", "name": "membre", "label": "Membres", "repeat_count": "${n}"},
        {"type": "text", "name": "prenom", "label": "Prénom"},
        {"type": "select_one sexe", "name": "sexe", "label": "Sexe"},
        {"type": "integer", "name": "age", "label": "Âge", "relevant": "${sexe} = 'f'"},
        {"type": "text", "name": "x", "label": "X", "relevant": "${village} = 'a'"},
        {"type": "end_repeat"},
        {"type": "image", "name": "photo", "label": "Photo", "required": "yes"},
    ]
    choices = [
        {"list_name": "sexe", "name": "f", "label": "Femme"},
        {"list_name": "sexe", "name": "m", "label": "Homme"},
    ]
    result = xlsform.from_xlsx(_xlsx(survey, choices), "menage.xlsx")
    fields = {f.key: f for f in result.form.fields}
    assert list(fields) == ["village", "membre", "photo"]
    group = fields["membre"]
    assert group.type == "repeat" and [f.key for f in group.fields] == [
        "prenom",
        "sexe",
        "age",
        "x",
    ]
    assert group.fields[2].show_if[0].value == "Femme"
    assert group.fields[3].show_if == []  # condition sur une question hors du groupe
    assert fields["photo"].type == "photo" and not fields["photo"].required
    assert result.repeat_names["membre"]["sexe"] == "sexe"
    assert result.choices["membre.sexe"]["f"] == "Femme"
    text = " | ".join(result.warnings)
    assert "${n}" in text and "${village} = 'a'" in text

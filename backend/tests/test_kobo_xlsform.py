"""Lot 5b MEAL : import XLSForm, connexion KoboToolbox et récupération des réponses."""

from io import BytesIO
from typing import Any

import pytest
from httpx import AsyncClient
from openpyxl import Workbook
from sqlalchemy import text

from app.core.db import SessionLocal
from app.services import kobo, xlsform
from tests.conftest import register
from tests.test_projects import create_project

SURVEY = [
    {"type": "start", "name": "start"},
    {"type": "note", "name": "intro", "label::Français (fr)": "Lisez le consentement"},
    {
        "type": "select_one sexe",
        "name": "sexe",
        "label::English (en)": "Sex",
        "label::Français (fr)": "Sexe du membre",
        "label::Kiswahili (sw)": "Jinsia ya mwanachama",
        "required": "yes",
    },
    {"type": "begin_group", "name": "eco", "label::Français (fr)": "Économie"},
    {"type": "acknowledge", "name": "membre", "label::Français (fr)": "Membre d'une AVEC"},
    {
        "type": "decimal",
        "name": "epargne",
        "label::Français (fr)": "Épargne du mois",
        "constraint": ". >= 0 and . <= 500",
        "relevant": "${membre} = 'OK'",
    },
    {"type": "end_group"},
    {"type": "select_multiple activites", "name": "activites", "label": "Activités"},
    {
        "type": "integer",
        "name": "nb_enfants",
        "label": "Enfants",
        "relevant": "selected(${activites}, 'agri') and ${sexe} = 'f'",
        "constraint": ". < 20",
    },
    {"type": "image", "name": "photo", "label": "Photo"},
    {"type": "calculate", "name": "total", "calculation": "${epargne} * 2"},
    {"type": "text", "name": "remarque", "label": "Remarque", "relevant": "${epargne} >= 10"},
    {"type": "geopoint", "name": "gps", "label": "Position"},
]
CHOICES = [
    {
        "list_name": "sexe",
        "name": "f",
        "label::Français (fr)": "Femme",
        "label::Kiswahili (sw)": "Mwanamke",
        "label::English (en)": "Female",
    },
    {
        "list_name": "sexe",
        "name": "m",
        "label::Français (fr)": "Homme",
        "label::Kiswahili (sw)": "Mwanaume",
    },
    {"list_name": "activites", "name": "agri", "label": "Agriculture"},
    {"list_name": "activites", "name": "comm", "label": "Commerce"},
]


def _xlsx() -> bytes:
    book = Workbook()
    for title, rows in (("survey", SURVEY), ("choices", CHOICES)):
        sheet = book.active if title == "survey" else book.create_sheet()
        assert sheet is not None
        sheet.title = title
        header = list(dict.fromkeys(k for r in rows for k in r))
        sheet.append(header)
        for row in rows:
            sheet.append([row.get(k) for k in header])
    settings = book.create_sheet("settings")
    settings.append(["form_title", "form_id"])
    settings.append(["Enquête AVEC", "avec"])
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def test_convert_xlsform() -> None:
    result = xlsform.from_xlsx(_xlsx(), "enquete.xlsx")
    form = result.form
    assert form.title == "Enquête AVEC"
    by_key = {f.key: f for f in form.fields}
    assert list(by_key) == [
        "intro",
        "sexe",
        "membre",
        "epargne",
        "activites",
        "nb_enfants",
        "photo",
        "remarque",
        "gps",
    ]
    assert by_key["photo"].type == "photo" and not by_key["photo"].required
    assert by_key["sexe"].label == "Sexe du membre" and by_key["sexe"].required
    assert by_key["sexe"].options == ["Femme", "Homme"]
    # C11 : les colonnes label::Langue deviennent des traductions (choix dans le même ordre).
    sexe_tr = {k: v.model_dump() for k, v in by_key["sexe"].translations.items()}
    assert sexe_tr == {
        "en": {"label": "Sex", "hint": "", "options": ["Female", ""]},
        "sw": {"label": "Jinsia ya mwanachama", "hint": "", "options": ["Mwanamke", "Mwanaume"]},
    }
    assert by_key["intro"].translations == {}
    assert by_key["membre"].type == "yesno" and by_key["membre"].hint == "Économie"
    epargne = by_key["epargne"]
    assert (epargne.type, epargne.min, epargne.max) == ("number", 0, 500)
    assert [c.model_dump() for c in epargne.show_if] == [
        {"key": "membre", "op": "equals", "value": True}
    ]
    enfants = by_key["nb_enfants"]
    assert enfants.max == 19
    assert [(c.key, c.op, c.value) for c in enfants.show_if] == [
        ("activites", "includes", "Agriculture"),
        ("sexe", "equals", "Femme"),
    ]
    assert by_key["remarque"].show_if == []
    text = " | ".join(result.warnings)
    assert "photo" in text and "calcul" in text and "${epargne} >= 10" in text
    assert result.names["sexe"] == "sexe" and result.choices["sexe"]["f"] == "Femme"


def test_field_translations_cleaned() -> None:
    from app.schemas.form import FormField

    field = FormField.model_validate(
        {
            "key": "q",
            "label": "Sexe",
            "type": "select",
            "options": ["Femme", "Homme"],
            "translations": {
                "ln": {"label": " Mwasi to mobali ", "options": ["Mwasi", "Mobali", "Trop"]},
                "pt": {"label": "", "hint": "", "options": ["", ""]},
            },
        }
    )
    assert {k: v.model_dump() for k, v in field.translations.items()} == {
        "ln": {"label": "Mwasi to mobali", "hint": "", "options": ["Mwasi", "Mobali"]}
    }


def test_bad_files() -> None:
    with pytest.raises(xlsform.XlsFormError):
        xlsform.from_xlsx(b"pas un classeur")
    with pytest.raises(xlsform.XlsFormError):
        xlsform.convert([{"type": "calculate", "name": "x"}], [], "Titre")


def test_server_rules() -> None:
    assert kobo.normalize_server("https://KF.kobotoolbox.org/") == "https://kf.kobotoolbox.org"
    for bad in ("http://kf.kobotoolbox.org", "https://x.org/api", "https://x.org:8443", "ftp://x"):
        with pytest.raises(kobo.KoboError):
            kobo.normalize_server(bad)


def _fake_kobo(monkeypatch: pytest.MonkeyPatch, calls: list[str]) -> None:
    content = {
        "survey": [
            {**r, "label": [r.get("label::Français (fr)") or r.get("label")]}
            for r in SURVEY
            if "name" in r or r["type"].startswith("end")
        ],
        "choices": [{**c, "label": [c.get("label::Français (fr)") or c["label"]]} for c in CHOICES],
        "settings": {"form_title": "Enquête AVEC"},
    }
    records = [
        {
            "_id": 1,
            "_uuid": "aaa",
            "_submission_time": "2026-11-02T08:30:00",
            "_geolocation": [-1.68, 29.22],
            "sexe": "f",
            "eco/membre": "OK",
            "eco/epargne": "25.5",
            "activites": "agri comm",
            "nb_enfants": "3",
            "gps": "-1.68 29.22 1500 5",
        },
        {"_id": 2, "_uuid": "bbb", "sexe": "m", "eco/epargne": "800", "eco/membre": "OK"},
        {"_id": 3, "_uuid": "ccc", "sexe": "m"},
    ]

    async def get(self: kobo.Client, path: str, params: dict[str, Any] | None = None) -> Any:
        assert self.token == "jeton-secret-123"
        calls.append(path)
        if path == "/api/v2/assets/":
            return {"results": [{"uid": "aBc123", "name": "Enquête AVEC", "has_deployment": True}]}
        if path == "/api/v2/assets/aBc123/":
            return {"name": "Enquête AVEC", "content": content}
        if path == "/api/v2/assets/aBc123/data/":
            return {"count": 3, "next": None, "results": records}
        raise kobo.KoboError("Formulaire KoboToolbox introuvable")

    monkeypatch.setattr(kobo.Client, "get", get)


async def test_kobo_flow(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    _fake_kobo(monkeypatch, calls)
    ctx = await register(client, "kobo@example.org")
    h, org = ctx["headers"], ctx["org_id"]
    base = f"/api/v1/orgs/{org}/projects/{await create_project(client, ctx)}/forms"

    r = await client.post(
        f"{base}/import/xlsform",
        headers=h,
        files={"file": ("enquete.xlsx", _xlsx(), "application/octet-stream")},
    )
    assert r.status_code == 200, r.text
    assert len(r.json()["form"]["fields"]) == 9 and r.json()["warnings"]
    r = await client.post(
        f"{base}/import/xlsform", headers=h, files={"file": ("x.xlsx", b"nope", "text/plain")}
    )
    assert r.status_code == 422

    assert (await client.get(f"{base}/kobo/assets", headers=h)).status_code == 409
    settings = f"/api/v1/orgs/{org}/kobo"
    bad = {"server": "http://10.0.0.1", "token": "jeton-secret-123"}
    assert (await client.put(settings, headers=h, json=bad)).status_code == 422
    good = {"server": "https://kf.kobotoolbox.org", "token": "jeton-secret-123"}
    r = await client.put(settings, headers=h, json=good)
    assert r.json() == {"server": "https://kf.kobotoolbox.org", "token_set": True}
    assert "jeton" not in (await client.get(settings, headers=h)).text
    async with SessionLocal() as session:
        stored = await session.scalar(
            text("select kobo_token from organizations where id = :id"), {"id": org}
        )
    assert stored and "jeton-secret-123" not in stored

    assets = (await client.get(f"{base}/kobo/assets", headers=h)).json()
    assert assets[0]["uid"] == "aBc123"
    draft = (
        await client.post(f"{base}/import/kobo", headers=h, json={"asset_uid": "aBc123"})
    ).json()
    assert draft["form"]["kobo_asset_uid"] == "aBc123"
    form = (await client.post(base, headers=h, json=draft["form"])).json()
    assert form["kobo_asset_uid"] == "aBc123"

    pull = f"{base}/{form['id']}/kobo/pull"
    r = await client.post(pull, headers=h)
    assert r.status_code == 200, r.text
    out = r.json()
    assert (out["added"], out["already"], out["rejected"]) == (2, 0, 1)
    assert "maximale 500" in out["errors"][0]
    again = (await client.post(pull, headers=h)).json()
    assert (again["added"], again["already"]) == (0, 2)

    subs = (await client.get(f"{base}/{form['id']}/submissions", headers=h)).json()
    first = next(s for s in subs if s["answers"].get("epargne") == 25.5)
    assert first["answers"]["sexe"] == "Femme"
    assert first["answers"]["activites"] == ["Agriculture", "Commerce"]
    assert first["answers"]["membre"] is True and first["answers"]["nb_enfants"] == 3
    assert first["answers"]["gps"] == {"latitude": -1.68, "longitude": 29.22}
    assert first["collected_at"].startswith("2026-11-02")
    assert (await client.delete(settings, headers=h)).status_code == 204
    assert (await client.post(pull, headers=h)).status_code == 409

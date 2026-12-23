from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4

from httpx import AsyncClient
from PIL import Image

from app.services.faces import detect_faces
from tests.conftest import register
from tests.test_organizations import add_member, login
from tests.test_projects import build_logframe, create_project


def photo() -> bytes:
    image = Image.new("RGB", (1600, 1200), "green")
    exif = image.getexif()
    exif.get_ifd(0x8769)[0x9003] = "2026:03:14 10:30:00"
    exif[0x8825] = {1: "S", 2: (1.0, 40.0, 30.0), 3: "E", 4: (29.0, 15.0, 0.0)}
    buffer = BytesIO()
    image.save(buffer, "JPEG", exif=exif)
    return buffer.getvalue()


async def setup(client: AsyncClient) -> tuple[dict[str, Any], str, dict[str, Any], str]:
    ctx = await register(client, "pm@example.org")
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    nodes = await build_logframe(client, ctx, base)
    r = await client.post(
        f"{base}/budget/lines",
        headers=ctx["headers"],
        json={
            "label": "Formateurs",
            "activity_id": nodes["activity"]["id"],
            "quantity": "4",
            "unit": "",
            "unit_cost": "800",
            "frequency": "6",
            "donor_line_code": "1.1",
        },
    )
    return ctx, base, nodes, r.json()["id"]


def execution_body(activity_id: str, **extra: Any) -> dict[str, Any]:
    return {
        "activity_id": activity_id,
        "title": "Formation AVEC de Kiwanja",
        "start_date": "2026-03-14",
        "end_date": "2026-03-16",
        "location": "Kiwanja",
        "participants": {"women": 22, "men": 14, "girls": 0, "boys": 0, "with_disability": 3},
        "notes": "Deux groupes au lieu d'un, faute de salle assez grande.",
        **extra,
    }


async def test_execution_is_idempotent_and_validated(client: AsyncClient) -> None:
    ctx, base, nodes, _ = await setup(client)
    await add_member(client, ctx, "terrain@example.org", "field_agent")
    field = await login(client, "terrain@example.org")
    activity = nodes["activity"]["id"]

    body = execution_body(activity, client_uuid=str(uuid4()))
    r = await client.post(f"{base}/executions", headers=field, json=body)
    assert r.status_code == 201, r.text
    execution = r.json()
    assert execution["participants_total"] == 36
    assert execution["planned"] == "19200.00" and execution["spent"] == "0"

    # Renvoi de la même saisie après une coupure réseau : pas de doublon.
    again = await client.post(f"{base}/executions", headers=field, json=body)
    assert again.status_code == 200 and again.json()["id"] == execution["id"]

    bad = execution_body(nodes["output"]["id"])
    assert (await client.post(f"{base}/executions", headers=field, json=bad)).status_code == 422
    bad = execution_body(activity, participants={"women": 1, "with_disability": 2})
    assert (await client.post(f"{base}/executions", headers=field, json=bad)).status_code == 422
    bad = execution_body(activity, end_date="2026-03-01")
    assert (await client.post(f"{base}/executions", headers=field, json=bad)).status_code == 422

    r = await client.patch(
        f"{base}/executions/{execution['id']}", headers=field, json={"status": "completed"}
    )
    assert r.json()["status"] == "completed" and r.json()["title"] == "Formation AVEC de Kiwanja"

    listed = (await client.get(f"{base}/executions?activity_id={activity}", headers=field)).json()[
        "items"
    ]
    assert [e["id"] for e in listed] == [execution["id"]]
    # Recherche par le titre, le code ou le numéro de l'activité.
    for q in ("Former 30", "A1.1.1", "1.1.1"):
        found = (await client.get(f"{base}/executions", headers=field, params={"q": q})).json()
        assert [e["id"] for e in found["items"]] == [execution["id"]], q
    none = (await client.get(f"{base}/executions", headers=field, params={"q": "9.9.9"})).json()
    assert none["items"] == []


async def test_evidence_photo_and_document(client: AsyncClient) -> None:
    ctx, base, nodes, _ = await setup(client)
    h = ctx["headers"]
    execution = (
        await client.post(
            f"{base}/executions", headers=h, json=execution_body(nodes["activity"]["id"])
        )
    ).json()
    url = f"{base}/executions/{execution['id']}/evidence"

    token = str(uuid4())
    r = await client.post(
        url,
        headers=h,
        files={"file": ("seance.jpg", photo(), "image/jpeg")},
        data={"caption": "Séance de formation", "consent_given": "true", "client_uuid": token},
    )
    assert r.status_code == 201, r.text
    picture = r.json()
    assert picture["kind"] == "photo" and picture["has_thumbnail"]
    assert picture["taken_at"].startswith("2026-03-14T10:30")
    assert picture["latitude"] == "-1.675000" and picture["longitude"] == "29.250000"
    assert picture["consent_given"] is True
    assert picture["faces"] == 0 and picture["blur_faces"] is True
    again = await client.post(
        url,
        headers=h,
        files={"file": ("seance.jpg", photo(), "image/jpeg")},
        data={"client_uuid": token},
    )
    assert again.status_code == 200 and again.json()["id"] == picture["id"]

    thumb = await client.get(f"{base}/evidence/{picture['id']}/thumbnail", headers=h)
    assert thumb.headers["content-type"] == "image/webp"
    assert max(Image.open(BytesIO(thumb.content)).size) == 800
    assert not Image.open(BytesIO(thumb.content)).getexif()  # aucune métadonnée GPS
    original = await client.get(f"{base}/evidence/{picture['id']}/file", headers=h)
    # L'original garde ses pixels mais plus sa date ni sa position, gardées en base.
    kept = Image.open(BytesIO(original.content))
    assert not kept.getexif() and kept.tobytes() == Image.open(BytesIO(photo())).tobytes()
    assert int(original.headers["content-length"]) == picture["size_bytes"]

    minutes = "Compte rendu : 36 participants, dont 22 femmes. Les AVEC ont élu leurs comités."
    r = await client.post(
        url,
        headers=h,
        files={"file": ("compte-rendu.txt", minutes.encode(), "text/plain")},
        data={"kind": "minutes"},
    )
    assert r.json()["kind"] == "minutes" and r.json()["page_count"] == 1
    assert (
        await client.get(f"{base}/evidence/{r.json()['id']}/thumbnail", headers=h)
    ).status_code == 404

    bad = await client.post(
        url, headers=h, files={"file": ("virus.exe", b"MZ", "application/x-msdownload")}
    )
    assert bad.status_code == 415
    r = await client.patch(
        f"{base}/evidence/{picture['id']}", headers=h, json={"consent_given": False}
    )
    assert r.json()["consent_given"] is False

    detail = (await client.get(f"{base}/executions/{execution['id']}", headers=h)).json()
    assert [e["kind"] for e in detail["evidence"]] == ["photo", "minutes"]
    assert detail["evidence_count"] == 2


async def test_expenses_roles_and_isolation(client: AsyncClient) -> None:
    ctx, base, nodes, line = await setup(client)
    h = ctx["headers"]
    execution = (
        await client.post(
            f"{base}/executions", headers=h, json=execution_body(nodes["activity"]["id"])
        )
    ).json()
    exe = f"{base}/executions/{execution['id']}"

    await add_member(client, ctx, "finance@example.org", "finance")
    finance = await login(client, "finance@example.org")
    r = await client.post(
        f"{exe}/expenses",
        headers=finance,
        json={
            "budget_line_id": line,
            "amount": "3200",
            "spent_on": "2026-03-16",
            "reference": "PC-12",
        },
    )
    assert r.status_code == 201, r.text
    detail = (await client.get(exe, headers=h)).json()
    assert detail["spent"] == "3200.00" and len(detail["expenses"]) == 1
    summary = (await client.get(f"{base}/budget/summary", headers=h)).json()
    assert summary["spent"] == "3200.00"

    other_project = await create_project(client, ctx, code="P2")
    other_line = (
        await client.post(
            f"/api/v1/orgs/{ctx['org_id']}/projects/{other_project}/budget/lines",
            headers=h,
            json={
                "label": "X",
                "activity_id": None,
                "quantity": "1",
                "unit": "",
                "unit_cost": "1",
                "frequency": "1",
                "donor_line_code": "",
            },
        )
    ).json()["id"]
    r = await client.post(
        f"{exe}/expenses",
        headers=h,
        json={"budget_line_id": other_line, "amount": "1", "spent_on": "2026-03-16"},
    )
    assert r.status_code == 404

    # Retrait d'une pièce : par son auteur ou un responsable, pas par un autre agent.
    await add_member(client, ctx, "agent1@example.org", "field_agent")
    await add_member(client, ctx, "agent2@example.org", "field_agent")
    agent1, agent2 = (
        await login(client, "agent1@example.org"),
        await login(client, "agent2@example.org"),
    )
    piece = (
        await client.post(
            f"{exe}/evidence", headers=agent1, files={"file": ("p.jpg", photo(), "image/jpeg")}
        )
    ).json()
    assert (
        await client.delete(f"{base}/evidence/{piece['id']}", headers=agent2)
    ).status_code == 403
    assert (
        await client.delete(f"{base}/evidence/{piece['id']}", headers=agent1)
    ).status_code == 204

    await add_member(client, ctx, "lecteur@example.org", "viewer")
    viewer = await login(client, "lecteur@example.org")
    assert (await client.get(exe, headers=viewer)).status_code == 200
    body = execution_body(nodes["activity"]["id"])
    assert (await client.post(f"{base}/executions", headers=viewer, json=body)).status_code == 403
    assert (await client.delete(exe, headers=agent1)).status_code == 403

    other = await register(client, "autre@example.org")
    assert (await client.get(exe, headers=other["headers"])).status_code == 404

    assert (await client.delete(exe, headers=h)).status_code == 204
    summary = (await client.get(f"{base}/budget/summary", headers=h)).json()
    assert summary["spent"] == "3200.00"  # la dépense reste, détachée de l'exécution


FACE = Path(__file__).parent / "fixtures" / "visage.jpg"  # photo NASA, domaine public


def visible_faces(data: bytes) -> list[tuple[int, int, int, int]]:
    """Visages de la photo d'essai encore reconnaissables sur une vignette."""
    faces = detect_faces(Image.open(FACE))
    return [
        box
        for box in detect_faces(Image.open(BytesIO(data)))
        if any(abs(box[0] - x) < w and abs(box[1] - y) < h for x, y, w, h in faces)
    ]


async def test_faces_are_blurred(client: AsyncClient) -> None:
    ctx, base, nodes, _ = await setup(client)
    h = ctx["headers"]
    execution = (
        await client.post(
            f"{base}/executions", headers=h, json=execution_body(nodes["activity"]["id"])
        )
    ).json()
    await add_member(client, ctx, "agent@example.org", "field_agent")
    await add_member(client, ctx, "agent2@example.org", "field_agent")
    agent = await login(client, "agent@example.org")
    other_agent = await login(client, "agent2@example.org")

    r = await client.post(
        f"{base}/executions/{execution['id']}/evidence",
        headers=agent,
        files={"file": ("groupe.jpg", FACE.read_bytes(), "image/jpeg")},
    )
    assert r.status_code == 201, r.text
    picture = r.json()
    assert picture["faces"] >= 1 and picture["blur_faces"] is True
    url = f"{base}/evidence/{picture['id']}"

    thumb = await client.get(f"{url}/thumbnail", headers=other_agent)
    assert visible_faces(thumb.content) == []
    # L'original n'est pas flouté : l'auteur et les responsables seulement.
    assert (await client.get(f"{url}/file", headers=other_agent)).status_code == 403
    assert (await client.get(f"{url}/file", headers=agent)).status_code == 200
    assert (await client.get(f"{url}/file", headers=h)).status_code == 200
    # Chaque personne qui a vu l'original non flouté est inscrite au journal.
    audit = (await client.get(f"/api/v1/orgs/{ctx['org_id']}/audit", headers=h)).json()
    assert len([e for e in audit if e["action"] == "evidence.original_viewed"]) == 2

    # Montrer les visages : un responsable, et seulement avec le consentement.
    r = await client.patch(url, headers=agent, json={"blur_faces": False})
    assert r.status_code == 403
    r = await client.patch(url, headers=h, json={"blur_faces": False})
    assert r.status_code == 409
    r = await client.patch(url, headers=h, json={"blur_faces": False, "consent_given": True})
    assert r.status_code == 200 and r.json()["blur_faces"] is False
    thumb = await client.get(f"{url}/thumbnail", headers=h)
    assert visible_faces(thumb.content)

    # Consentement retiré : les visages sont de nouveau floutés.
    r = await client.patch(url, headers=agent, json={"consent_given": False})
    assert r.status_code == 200 and r.json()["blur_faces"] is True
    thumb = await client.get(f"{url}/thumbnail", headers=h)
    assert visible_faces(thumb.content) == []


async def test_audio_video_and_phone_metadata(client: AsyncClient) -> None:
    ctx, base, nodes, _ = await setup(client)
    h = ctx["headers"]
    execution = (
        await client.post(
            f"{base}/executions", headers=h, json=execution_body(nodes["activity"]["id"])
        )
    ).json()
    url = f"{base}/executions/{execution['id']}/evidence"
    phone = {"taken_at": "2026-03-15T09:00:00Z", "latitude": "-1.2", "longitude": "29.4"}

    # Mémo vocal enregistré par le navigateur : type avec codec, date et position du téléphone.
    r = await client.post(
        url,
        headers=h,
        files={"file": ("temoignage.webm", b"\x1aE\xdf\xa3audio", "audio/webm;codecs=opus")},
        data={"caption": "Témoignage d'une participante", **phone},
    )
    assert r.status_code == 201, r.text
    audio = r.json()
    assert audio["kind"] == "audio" and audio["content_type"] == "audio/webm"
    assert audio["taken_at"].startswith("2026-03-15T09:00")
    assert audio["latitude"] == "-1.200000" and not audio["has_thumbnail"]
    played = await client.get(f"{base}/evidence/{audio['id']}/file", headers=h)
    assert played.headers["content-type"] == "audio/webm"

    r = await client.post(
        url,
        headers=h,
        files={"file": ("seance.MOV", b"\x00\x00\x00\x08wide\x00\x00\x00\x10moov", "")},
    )
    assert r.json()["kind"] == "video" and r.json()["content_type"] == "video/quicktime"

    # Photo compressée sur le téléphone (sans EXIF) : on garde la date et la position envoyées.
    plain = BytesIO()
    Image.new("RGB", (64, 48), "blue").save(plain, "JPEG")
    r = await client.post(
        url, headers=h, files={"file": ("p.jpg", plain.getvalue(), "image/jpeg")}, data=phone
    )
    assert r.json()["kind"] == "photo" and r.json()["longitude"] == "29.400000"
    # Photo avec EXIF : celles du fichier priment.
    r = await client.post(
        url, headers=h, files={"file": ("e.jpg", photo(), "image/jpeg")}, data=phone
    )
    assert r.json()["latitude"] == "-1.675000"
    assert r.json()["taken_at"].startswith("2026-03-14T10:30")


async def test_chunked_upload_resumes_after_a_cut(client: AsyncClient) -> None:
    """Une vidéo envoyée par morceaux : un morceau renvoyé est ignoré, un trou est refusé avec
    la position où reprendre, et l'envoi complet devient une preuve."""
    ctx, base, nodes, _ = await setup(client)
    h = ctx["headers"]
    body = execution_body(nodes["activity"]["id"])
    execution = (await client.post(f"{base}/executions", headers=h, json=body)).json()["id"]
    data = b"\x1aE\xdf\xa3" + bytes(range(256)) * 40  # 10 244 octets
    upload = f"{base}/uploads/{uuid4()}"
    total = len(data)

    def chunk(start: int, end: int) -> dict[str, str]:
        return {**h, "Content-Range": f"bytes {start}-{end - 1}/{total}"}

    assert (await client.get(upload, headers=h)).json() == {"received": 0}
    r = await client.put(upload, headers=chunk(0, 4000), content=data[:4000])
    assert r.status_code == 200 and r.json() == {"received": 4000}
    # Le même morceau renvoyé après une coupure ne double rien.
    r = await client.put(upload, headers=chunk(0, 4000), content=data[:4000])
    assert r.json() == {"received": 4000}
    # Un morceau qui laisserait un trou : refusé, avec la position attendue.
    r = await client.put(upload, headers=chunk(8000, total), content=data[8000:])
    assert r.status_code == 409 and r.json()["received"] == 4000
    r = await client.put(upload, headers=chunk(4000, total), content=data[4000:])
    assert r.json() == {"received": total}
    # Une autre personne ne voit pas cet envoi.
    other = await register(client, "autre@example.org")
    assert (await client.get(upload, headers=other["headers"])).status_code == 404

    r = await client.post(
        f"{base}/executions/{execution}/evidence",
        headers=h,
        data={
            "upload_id": upload.rsplit("/", 1)[1],
            "upload_filename": "temoignage.webm",
            "upload_content_type": "video/webm",
            "caption": "Témoignage",
        },
    )
    assert r.status_code == 201, r.text
    evidence = r.json()
    assert evidence["kind"] == "video" and evidence["size_bytes"] == total
    played = await client.get(f"{base}/evidence/{evidence['id']}/file", headers=h)
    assert played.content == data
    # Le fichier partiel a servi : il n'existe plus.
    assert (await client.get(upload, headers=h)).json() == {"received": 0}


async def test_external_links_to_sources_of_verification(client: AsyncClient) -> None:
    ctx, base, nodes, _ = await setup(client)
    h = ctx["headers"]
    r = await client.post(
        f"{base}/executions",
        headers=h,
        json=execution_body(
            nodes["activity"]["id"],
            links=[
                {
                    "url": "https://drive.google.com/drive/folders/abc123",
                    "label": "Photos de la formation",
                }
            ],
        ),
    )
    assert r.status_code == 201, r.text
    execution = r.json()
    assert execution["link_count"] == 1
    assert execution["links"][0]["kind"] == "google_drive"
    exe = f"{base}/executions/{execution['id']}"

    # Adresse sans « https:// » complétée ; service reconnu.
    r = await client.post(
        f"{exe}/links", headers=h, json={"url": "photos.app.goo.gl/xyz", "label": ""}
    )
    assert r.status_code == 201, r.text
    assert r.json()["url"] == "https://photos.app.goo.gl/xyz"
    assert r.json()["kind"] == "google_photos"
    # Pas de javascript:, de fichier local ni de doublon.
    for bad in ("javascript:alert(1)", "file:///etc/passwd", "ftp://example.org/x", "https://"):
        r = await client.post(f"{exe}/links", headers=h, json={"url": bad})
        assert r.status_code == 422, bad
    r = await client.post(f"{exe}/links", headers=h, json={"url": "https://photos.app.goo.gl/xyz"})
    assert r.status_code == 409

    # Un agent terrain ajoute son lien et peut le retirer, pas celui d'un autre.
    await add_member(client, ctx, "terrain@example.org", "field_agent")
    agent = await login(client, "terrain@example.org")
    r = await client.post(
        f"{exe}/links", headers=agent, json={"url": "https://youtu.be/v1", "label": "Vidéo"}
    )
    assert r.status_code == 201 and r.json()["kind"] == "youtube"
    own = r.json()["id"]
    detail = (await client.get(exe, headers=agent)).json()
    assert [link["kind"] for link in detail["links"]] == [
        "google_drive",
        "google_photos",
        "youtube",
    ]
    first = detail["links"][0]["id"]
    assert (
        await client.delete(f"{base}/execution-links/{first}", headers=agent)
    ).status_code == 403
    assert (await client.delete(f"{base}/execution-links/{own}", headers=agent)).status_code == 204

    # Lecture seule : un lecteur voit les liens mais n'en ajoute pas.
    await add_member(client, ctx, "lecteur@example.org", "viewer")
    viewer = await login(client, "lecteur@example.org")
    r = await client.post(f"{exe}/links", headers=viewer, json={"url": "https://example.org"})
    assert r.status_code == 403
    page = (await client.get(f"{base}/executions", headers=viewer)).json()
    assert page["items"][0]["link_count"] == 2

    # Le responsable retire n'importe quel lien ; une autre organisation ne voit rien.
    assert (await client.delete(f"{base}/execution-links/{first}", headers=h)).status_code == 204
    other = await register(client, "autre@example.org", org="Autre")
    r = await client.get(exe, headers=other["headers"])
    assert r.status_code in (403, 404)

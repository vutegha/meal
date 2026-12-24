"""Enregistrements audio des activités : dépôt, transcription sur le serveur, analyse par
Trasséo dans le contexte de l'activité, reprise dans les rapports."""

import io
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import system_session
from app.models import ActivityRecording, AiCall, Job, JobStatus, Project
from app.services import billing, jobs, periodic, transcription
from tests.fake_llm import FakeLLM
from tests.fake_transcriber import FakeTranscriber
from tests.test_organizations import add_member, login
from tests.test_projects import build_logframe, create_project
from tests.test_tor import fake_llm  # noqa: F401

__all__ = ["fake_llm"]


@pytest.fixture
def transcriber() -> Iterator[FakeTranscriber]:
    fake = FakeTranscriber()
    transcription.set_transcriber(fake)
    yield fake
    transcription.set_transcriber(None)


@pytest.fixture(scope="module")
def audio() -> bytes:
    """7 secondes de son en WebM/Opus, comme un enregistrement fait dans le navigateur."""
    import av
    import numpy as np

    buffer = io.BytesIO()
    with av.open(buffer, mode="w", format="webm") as out:
        stream = out.add_stream("libopus", rate=48000)
        stream.layout = "mono"
        t = np.arange(48000 * 7) / 48000
        samples = (np.sin(2 * np.pi * 440 * t) * 0.3).astype(np.float32)
        for i in range(0, len(samples), 960):
            frame = av.AudioFrame.from_ndarray(
                samples[i : i + 960].reshape(1, -1), format="flt", layout="mono"
            )
            frame.sample_rate = 48000
            for packet in stream.encode(frame):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)
    return buffer.getvalue()


def test_duration_is_read_from_the_file(audio: bytes, tmp_path: Path) -> None:
    path = tmp_path / "a.webm"
    path.write_bytes(audio)
    assert transcription.duration_of(path) == pytest.approx(7.0, abs=0.1)
    with path.open("rb") as source:
        assert transcription.duration_of(source) == pytest.approx(7.0, abs=0.1)
    assert transcription.duration_of(tmp_path / "absent.webm") is None


async def setup(client: AsyncClient) -> tuple[dict[str, Any], str, dict[str, Any]]:
    from tests.conftest import register

    ctx = await register(client, "pm@example.org")
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    nodes = await build_logframe(client, ctx, base)
    r = await client.post(
        f"{base}/indicators",
        headers=ctx["headers"],
        json={"node_id": nodes["output"]["id"], "code": "IR1", "name": "AVEC fonctionnelles"},
    )
    assert r.status_code == 201, r.text
    return ctx, base, nodes


def upload(
    audio: bytes, consent: bool = True, analyze: bool = True, **extra: str
) -> dict[str, Any]:
    return {
        "files": {"file": ("Réunion AVEC.webm", audio, "audio/webm;codecs=opus")},
        "data": {
            "consent_given": str(consent).lower(),
            "analyze_after": str(analyze).lower(),
            "title": "Réunion de lancement",
            "recorded_on": "2026-03-10",
            **extra,
        },
    }


async def test_record_transcribe_analyze_and_feed_reports(
    client: AsyncClient,
    audio: bytes,
    transcriber: FakeTranscriber,
    fake_llm: FakeLLM,  # noqa: F811
) -> None:
    ctx, base, nodes = await setup(client)
    h = ctx["headers"]
    activity = nodes["activity"]["id"]
    url = f"{base}/activities/{activity}/recordings"

    # Le consentement des personnes enregistrées est obligatoire.
    r = await client.post(url, headers=h, **upload(audio, consent=False))
    assert r.status_code == 422
    # Seules les activités ont des enregistrements ; un fichier qui n'est pas un audio est refusé.
    r = await client.post(
        f"{base}/activities/{nodes['output']['id']}/recordings", headers=h, **upload(audio)
    )
    assert r.status_code == 422
    r = await client.post(
        url,
        headers=h,
        files={"file": ("notes.txt", b"pas un audio", "text/plain")},
        data={"consent_given": "true"},
    )
    assert r.status_code == 415

    r = await client.post(url, headers=h, **upload(audio, language="fr"))
    assert r.status_code == 201, r.text
    created = r.json()
    # Transcrit puis analysé (tâches exécutées dans la requête pendant les tests).
    assert transcriber.calls == [(".webm", "fr", len(audio))]
    assert created["content_type"] == "audio/webm"
    assert created["duration_seconds"] == 29.0  # durée donnée par la transcription
    listed = (await client.get(url, headers=h)).json()
    assert len(listed) == 1
    rec = listed[0]
    assert rec["status"] == "transcribed" and rec["detected_language"] == "fr"
    assert rec["segments"][1]["start"] == 4.0
    assert rec["segments"][1]["text"].startswith("Nous sommes 32 participantes")
    assert rec["analysis_status"] == "done"
    assert rec["analysis"]["action_items"][0]["title"] == "Acheter les kits AVEC"
    assert rec["indicator_refs"] == {"I1": "IR1 AVEC fonctionnelles"}
    assert rec["uploaded_by_name"] == "pm" and rec["can_edit"] is True
    # La transcription devient un compte rendu rédigé, que l'équipe peut corriger.
    assert rec["analysis"]["minutes"].startswith("## Objet de la rencontre")
    assert rec["minutes_edited"] is False
    r = await client.patch(
        f"{base}/recordings/{rec['id']}",
        headers=h,
        json={"minutes": "## Objet de la rencontre\nLancement corrigé."},
    )
    assert r.status_code == 200, r.text
    assert r.json()["analysis"]["minutes"] == "## Objet de la rencontre\nLancement corrigé."
    assert r.json()["minutes_edited"] is True
    assert "compte rendu" in fake_llm.calls[0]["system"]

    # Contexte de l'activité envoyé au modèle ; numéro de téléphone masqué.
    context = fake_llm.calls[0]["content"][0]["text"]
    assert "Activité : A1.1.1 Former 30 AVEC" in context
    assert "I1 : IR1 AVEC fonctionnelles" in context
    assert "Date de l'enregistrement : 2026-03-10" in context
    sent = fake_llm.calls[0]["content"][1]["text"]
    assert "[00:04] Nous sommes 32 participantes" in sent
    assert "0991234567" not in sent and "[téléphone]" in sent
    async with system_session() as session:
        call = await session.scalar(select(AiCall).where(AiCall.purpose == "recording_analysis"))
        assert call is not None
    assert "recording_analysis" in billing.CREDIT_PURPOSES
    assert billing.credit_cost("recording_analysis") == 1

    # L'audio s'écoute dans la fiche.
    r = await client.get(f"{base}/recordings/{rec['id']}/file", headers=h)
    assert r.status_code == 200 and r.content == audio
    assert r.headers["content-type"] == "audio/webm"
    assert "sandbox" in r.headers["content-security-policy"]

    # Transcription corrigée à la main, puis nouvelle analyse sur le texte corrigé.
    r = await client.patch(
        f"{base}/recordings/{rec['id']}",
        headers=h,
        json={"transcript": "Texte corrigé : 35 participantes."},
    )
    assert r.status_code == 200 and r.json()["transcript_edited_at"]
    r = await client.post(f"{base}/recordings/{rec['id']}/analyze", headers=h)
    assert r.status_code == 202 and r.json()["status"] == "succeeded"
    assert fake_llm.calls[-1]["content"][1]["text"] == (
        "<transcription>\nTexte corrigé : 35 participantes.\n</transcription>"
    )

    # Repris dans les rapports de la période.
    async with system_session() as session:
        project = await session.get_one(Project, created_id(base))
        computed = await periodic.computed_sections(
            session, project, date(2026, 3, 1), date(2026, 3, 31)
        )
        assert "Enregistrements audio analysés" in computed["activites"]
        assert "Réunion de lancement" in computed["activites"]
        _, blocks = await periodic.build_sources(
            session, project, date(2026, 3, 1), date(2026, 3, 31)
        )
        source = next(b for b in blocks if 'type="enregistrement"' in b)
        assert "La réunion de lancement a réuni 32 participantes" in source
        assert "Participantes : 32 (IR1 AVEC fonctionnelles)" in source
        assert "Difficultés : Les kits ne sont pas encore arrivés" in source
        assert "Compte rendu :\n## Objet de la rencontre" in source
        # Hors période : rien.
        computed = await periodic.computed_sections(
            session, project, date(2026, 4, 1), date(2026, 4, 30)
        )
        assert "Enregistrements audio" not in computed["activites"]

    r = await client.delete(f"{base}/recordings/{rec['id']}", headers=h)
    assert r.status_code == 204
    assert (await client.get(url, headers=h)).json() == []


def created_id(base: str, sep: str = "/") -> UUID:
    return UUID(base.rsplit(sep, 1)[1] if sep else base)


async def test_failed_transcription_keeps_recording_and_can_retry(
    client: AsyncClient,
    audio: bytes,
    transcriber: FakeTranscriber,
    fake_llm: FakeLLM,  # noqa: F811
) -> None:
    ctx, base, nodes = await setup(client)
    h = ctx["headers"]
    url = f"{base}/activities/{nodes['activity']['id']}/recordings"
    transcriber.error = "Enregistrement illisible : format non reconnu ou fichier abîmé."
    r = await client.post(url, headers=h, **upload(audio))
    assert r.status_code == 201, r.text
    rec = (await client.get(url, headers=h)).json()[0]
    assert rec["status"] == "failed" and "illisible" in rec["error"]
    assert rec["analysis_status"] == "" and fake_llm.calls == []
    # Analyse impossible sans transcription.
    r = await client.post(f"{base}/recordings/{rec['id']}/analyze", headers=h)
    assert r.status_code == 409

    transcriber.error = None
    r = await client.post(f"{base}/recordings/{rec['id']}/transcribe", headers=h)
    assert r.status_code == 202 and r.json()["status"] == "succeeded"
    rec = (await client.get(url, headers=h)).json()[0]
    assert rec["status"] == "transcribed" and rec["analysis_status"] == ""

    # Rien d'audible : pas d'analyse.
    transcriber.segments = []
    r = await client.post(url, headers=h, **upload(audio))
    silent = r.json()
    assert silent["status"] == "failed" and "Aucune parole" in silent["error"]


async def test_roles(
    client: AsyncClient,
    audio: bytes,
    transcriber: FakeTranscriber,
    fake_llm: FakeLLM,  # noqa: F811
) -> None:
    ctx, base, nodes = await setup(client)
    h = ctx["headers"]
    url = f"{base}/activities/{nodes['activity']['id']}/recordings"
    await add_member(client, ctx, "agent@example.org", "field_agent")
    await add_member(client, ctx, "agent2@example.org", "field_agent")
    await add_member(client, ctx, "viewer@example.org", "viewer")
    agent = await login(client, "agent@example.org")
    other = await login(client, "agent2@example.org")
    viewer = await login(client, "viewer@example.org")

    assert (await client.post(url, headers=viewer, **upload(audio))).status_code == 403
    r = await client.post(url, headers=agent, **upload(audio, analyze=False))
    assert r.status_code == 201, r.text
    rec = r.json()
    assert rec["can_edit"] is True and fake_llm.calls == []
    # Le lecteur écoute et lit ; un autre agent ne modifie pas ; le chef de projet, si.
    assert (
        await client.get(f"{base}/recordings/{rec['id']}/file", headers=viewer)
    ).status_code == 200
    listed = (await client.get(url, headers=other)).json()
    assert listed[0]["can_edit"] is False
    r = await client.patch(f"{base}/recordings/{rec['id']}", headers=other, json={"title": "x"})
    assert r.status_code == 403
    assert (await client.delete(f"{base}/recordings/{rec['id']}", headers=other)).status_code == 403
    r = await client.patch(f"{base}/recordings/{rec['id']}", headers=h, json={"title": "Atelier"})
    assert r.status_code == 200 and r.json()["title"] == "Atelier"

    # Autre organisation : introuvable.
    from tests.conftest import register

    intruder = await register(client, "autre@example.org", org="Autre")
    r = await client.get(url, headers=intruder["headers"])
    assert r.status_code in (403, 404)


async def test_validated_minutes_let_the_audio_be_erased(
    client: AsyncClient,
    audio: bytes,
    transcriber: FakeTranscriber,
    fake_llm: FakeLLM,  # noqa: F811
) -> None:
    ctx, base, nodes = await setup(client)
    h = ctx["headers"]
    url = f"{base}/activities/{nodes['activity']['id']}/recordings"
    await add_member(client, ctx, "agent2@example.org", "field_agent")
    other = await login(client, "agent2@example.org")

    # Sans compte rendu, rien à valider : l'audio reste.
    raw = (await client.post(url, headers=h, **upload(audio, analyze=False))).json()
    r = await client.post(
        f"{base}/recordings/{raw['id']}/validate", headers=h, json={"delete_audio": True}
    )
    assert r.status_code == 409
    assert (await client.get(f"{base}/recordings/{raw['id']}/file", headers=h)).status_code == 200

    rec = (await client.post(url, headers=h, **upload(audio))).json()
    one = f"{base}/recordings/{rec['id']}"
    async with system_session() as session:
        key = (await session.get_one(ActivityRecording, created_id(rec["id"], ""))).storage_key
    stored = Path(get_settings().storage_local_path) / key
    assert stored.exists()
    r = await client.post(f"{one}/validate", headers=other, json={"delete_audio": True})
    assert r.status_code == 403 and stored.exists()

    # Valider sans effacer, puis corriger : à valider de nouveau.
    r = await client.post(f"{one}/validate", headers=h, json={})
    assert r.status_code == 200 and r.json()["minutes_validated_by_name"] == "pm"
    assert r.json()["audio_deleted_at"] is None and stored.exists()
    r = await client.patch(one, headers=h, json={"minutes": "## Objet\nCorrigé."})
    assert r.json()["minutes_validated_at"] is None

    r = await client.post(f"{one}/validate", headers=h, json={"delete_audio": True})
    done = r.json()
    assert done["minutes_validated_at"] and done["audio_deleted_at"] and not stored.exists()
    assert done["transcript"] and done["analysis"]["minutes"] == "## Objet\nCorrigé."
    assert (await client.get(f"{one}/file", headers=h)).status_code == 410
    assert (await client.post(f"{one}/transcribe", headers=h)).status_code == 409
    # Le texte, lui, sert encore ; supprimer l'enregistrement reste possible.
    r = await client.post(f"{one}/analyze", headers=h)
    assert r.status_code == 202
    assert (await client.delete(one, headers=h)).status_code == 204


async def test_phone_sends_in_chunks_without_duplicates(
    client: AsyncClient,
    audio: bytes,
    transcriber: FakeTranscriber,
    fake_llm: FakeLLM,  # noqa: F811
) -> None:
    ctx, base, nodes = await setup(client)
    h = ctx["headers"]
    url = f"{base}/activities/{nodes['activity']['id']}/recordings"
    ident = str(uuid4())
    data = {
        "consent_given": "true",
        "client_uuid": ident,
        "upload_id": ident,
        "upload_filename": "Terrain.webm",
        "upload_content_type": "audio/webm",
    }
    assert (await client.post(url, headers=h, data=data)).status_code == 409
    half = len(audio) // 2
    for start, end in ((0, half), (half, len(audio))):
        r = await client.put(
            f"{base}/uploads/{ident}",
            headers={**h, "Content-Range": f"bytes {start}-{end - 1}/{len(audio)}"},
            content=audio[start:end],
        )
        assert r.status_code == 200, r.text
    r = await client.post(url, headers=h, data=data)
    assert r.status_code == 201, r.text
    assert r.json()["filename"] == "Terrain.webm"
    # Réponse perdue en route : le téléphone renvoie, rien n'est créé en double.
    again = await client.post(url, headers=h, data=data)
    assert again.status_code == 200 and again.json()["id"] == r.json()["id"]
    assert len((await client.get(url, headers=h)).json()) == 1
    r = await client.get(f"{base}/recordings/{r.json()['id']}/file", headers=h)
    assert r.content == audio


async def test_interrupted_transcription_does_not_stay_running(
    client: AsyncClient,
    audio: bytes,
    transcriber: FakeTranscriber,
    fake_llm: FakeLLM,  # noqa: F811
) -> None:
    ctx, base, nodes = await setup(client)
    url = f"{base}/activities/{nodes['activity']['id']}/recordings"
    rec = (await client.post(url, headers=ctx["headers"], **upload(audio))).json()
    async with system_session() as session:
        recording = await session.get_one(ActivityRecording, created_id(rec["id"], ""))
        recording.status = "transcribing"
        recording.analysis_status = "pending"
        job = Job(
            organization_id=ctx["org_id"],
            project_id=created_id(base),
            kind="recording_transcription",
            params={"recording_id": rec["id"]},
            status=JobStatus.RUNNING,
        )
        session.add(job)
        await session.commit()
        job_id = job.id
    assert await jobs.abandon(job_id, jobs.INTERRUPTED)
    rec = (await client.get(url, headers=ctx["headers"])).json()[0]
    assert rec["status"] == "failed" and rec["error"] == jobs.INTERRUPTED
    assert rec["analysis_status"] == "failed"
    # Une transcription a droit à plus de temps que les autres tâches.
    assert jobs.timeout_of("recording_transcription") > jobs.timeout_of("tor_generation")
    assert jobs.timeout_of("recording_transcription") == jobs.MAX_JOB_TIMEOUT

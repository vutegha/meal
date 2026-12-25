"""Documents attendus après une activité : manques, tâche du responsable, validation, rapport."""

from datetime import date
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.db import system_session
from app.models import ActivityRecording, Evidence
from tests.fake_llm import FakeLLM
from tests.fake_transcriber import FakeTranscriber
from tests.test_executions import execution_body, setup
from tests.test_organizations import add_member, login
from tests.test_recordings import transcriber  # noqa: F401
from tests.test_reports import generate
from tests.test_tor import fake_llm  # noqa: F401

__all__ = ["fake_llm", "transcriber"]


def by_key(execution: dict[str, Any]) -> dict[str, str]:
    return {d["key"]: d["state"] for d in execution["documents"] if d["expected"]}


async def with_agent(client: AsyncClient) -> tuple[Any, ...]:
    """Activité confiée à un agent de terrain, réalisée, sans aucun document."""
    ctx, base, nodes, _ = await setup(client)
    await add_member(client, ctx, "agent@example.org", "field_agent")
    agent = await login(client, "agent@example.org")
    me = (await client.get("/api/v1/auth/me", headers=agent)).json()["id"]
    activity = nodes["activity"]["id"]
    r = await client.patch(
        f"{base}/logframe/nodes/{activity}", headers=ctx["headers"], json={"responsible_id": me}
    )
    assert r.status_code == 200, r.text
    r = await client.post(
        f"{base}/executions",
        headers=ctx["headers"],
        json=execution_body(activity) | {"notes": "", "status": "completed"},
    )
    assert r.status_code == 201, r.text
    return ctx, base, activity, r.json(), agent


async def tasks(client: AsyncClient, ctx: dict[str, Any], headers: dict[str, str]) -> list[Any]:
    items = (await client.get(f"/api/v1/orgs/{ctx['org_id']}/my-day", headers=headers)).json()
    return [i for i in items["items"] if i["kind"] == "activity_documents"]


async def send(
    client: AsyncClient, base: str, execution: str, headers: dict[str, str], kind: str
) -> str:
    r = await client.post(
        f"{base}/executions/{execution}/evidence",
        headers=headers,
        files={"file": (f"{kind}.txt", b"Contenu du document", "text/plain")},
        data={"kind": kind},
    )
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


async def test_task_stays_until_report_is_validated(client: AsyncClient) -> None:
    ctx, base, _, execution, agent = await with_agent(client)
    h = ctx["headers"]
    eid = execution["id"]
    # Réalisée, mais les deux documents attendus par défaut manquent.
    assert by_key(execution) == {"activity_report": "missing", "progress_report": "missing"}
    [task] = await tasks(client, ctx, agent)
    assert task["missing"] == ["activity_report", "progress_report"]
    assert task["entity_id"] == eid and task["tab"] == "execution"
    assert task["can_snooze"] is False
    # Pas dans les tâches du chef de projet, mais visible dans la liste du projet.
    assert await tasks(client, ctx, h) == []
    [pending] = (await client.get(f"{base}/pending-documents", headers=h)).json()
    assert pending["execution_id"] == eid and pending["responsible_name"]

    # Permanente : la reporter ne la masque pas.
    await client.post(
        f"/api/v1/orgs/{ctx['org_id']}/my-day/snooze", headers=agent, json={"key": task["key"]}
    )
    assert len(await tasks(client, ctx, agent)) == 1

    # Rien à valider tant que le rapport n'est pas transmis.
    validation = f"{base}/executions/{eid}/report-validation"
    r = await client.put(validation, headers=agent, json={"validated": True})
    assert r.status_code == 409

    # Déroulement écrit et rapport transmis : il reste à le valider.
    await client.patch(f"{base}/executions/{eid}", headers=agent, json={"notes": "Tout est fait."})
    report = await send(client, base, eid, agent, "report")
    [task] = await tasks(client, ctx, agent)
    assert task["missing"] == []
    r = await client.put(validation, headers=agent, json={"validated": True})
    assert r.status_code == 200, r.text
    assert by_key(r.json()) == {"activity_report": "done", "progress_report": "done"}
    assert await tasks(client, ctx, agent) == []

    # Un rapport remplacé ou retiré est à valider de nouveau.
    await send(client, base, eid, agent, "report")
    [task] = await tasks(client, ctx, agent)
    assert task["missing"] == []
    await client.put(validation, headers=agent, json={"validated": True})
    r = await client.patch(f"{base}/evidence/{report}", headers=agent, json={"kind": "study"})
    assert r.status_code == 200 and r.json()["kind"] == "study"
    assert len(await tasks(client, ctx, agent)) == 1


async def test_checklist_is_chosen_on_the_form(client: AsyncClient) -> None:
    ctx, base, activity, execution, agent = await with_agent(client)
    url = f"{base}/executions/{execution['id']}"
    r = await client.patch(
        url, headers=agent, json={"expected_documents": ["attendance", "study_report"]}
    )
    assert by_key(r.json()) == {"study_report": "missing", "attendance": "missing"}
    # La liste codée vaut liste de présence.
    await client.put(
        f"{url}/attendance", headers=agent, json={"items": [{"code": "K1", "category": "women"}]}
    )
    await send(client, base, execution["id"], agent, "study")
    assert await tasks(client, ctx, agent) == []

    # Aucun document attendu : aucune tâche. Une valeur inconnue est refusée.
    r = await client.post(
        f"{base}/executions",
        headers=agent,
        json=execution_body(activity) | {"status": "completed", "expected_documents": []},
    )
    assert r.status_code == 201 and by_key(r.json()) == {}
    assert await tasks(client, ctx, agent) == []
    for wrong in (["inconnu"], None):
        r = await client.patch(url, headers=agent, json={"expected_documents": wrong})
        assert r.status_code == 422


async def test_closed_activity_without_any_entry(client: AsyncClient) -> None:
    ctx, base, activity, execution, agent = await with_agent(client)
    h = ctx["headers"]
    await client.delete(f"{base}/executions/{execution['id']}", headers=h)
    assert await tasks(client, ctx, agent) == []
    r = await client.patch(
        f"{base}/activities/{activity}/progress", headers=agent, json={"status": "done"}
    )
    assert r.status_code == 200, r.text
    [task] = await tasks(client, ctx, agent)
    assert task["entity_id"] is None and task["activity_id"] == activity
    assert task["missing"] == ["activity_report"]


async def test_only_the_responsible_or_a_planner_validates(client: AsyncClient) -> None:
    ctx, base, _, execution, agent = await with_agent(client)
    await add_member(client, ctx, "autre@example.org", "field_agent")
    other = await login(client, "autre@example.org")
    url = f"{base}/executions/{execution['id']}"
    await send(client, base, execution["id"], other, "report")
    r = await client.put(f"{url}/report-validation", headers=other, json={"validated": True})
    assert r.status_code == 403
    assert (await client.post(f"{url}/report/generate", headers=other)).status_code == 403
    assert (await client.get(url, headers=other)).json()["can_validate_report"] is False
    assert (await client.get(url, headers=agent)).json()["can_validate_report"] is True
    r = await client.put(
        f"{url}/report-validation", headers=ctx["headers"], json={"validated": True}
    )
    assert r.status_code == 200


async def test_responsible_writes_and_validates_the_proposed_report(
    client: AsyncClient,
    fake_llm: FakeLLM,  # noqa: F811
) -> None:
    ctx, base, _, execution, agent = await with_agent(client)
    h = ctx["headers"]
    eid = execution["id"]
    await client.patch(f"{base}/executions/{eid}", headers=agent, json={"notes": "Tout est fait."})
    job = await generate(client, {**ctx, "headers": agent}, base, eid)
    report = f"{base}/reports/{job['result']['report_id']}"
    # Le brouillon proposé est transmis, pas encore validé.
    [task] = await tasks(client, ctx, agent)
    assert task["missing"] == []
    # Valider le brouillon le soumet au chef de projet.
    r = await client.put(
        f"{base}/executions/{eid}/report-validation", headers=agent, json={"validated": True}
    )
    assert r.status_code == 200, r.text
    assert (await client.get(report, headers=h)).json()["status"] == "submitted"
    assert await tasks(client, ctx, agent) == []
    # Renvoyé avec un commentaire : la tâche revient chez le responsable.
    assert (await client.post(f"{report}/approve", headers=agent)).status_code == 403
    r = await client.post(f"{report}/return", headers=h, json={"comment": "Préciser les écarts"})
    assert r.status_code == 200, r.text
    assert len(await tasks(client, ctx, agent)) == 1
    # Soumettre depuis le rapport vaut validation ; approuvé, plus rien n'est attendu.
    assert (await client.post(f"{report}/submit", headers=agent)).status_code == 200
    assert await tasks(client, ctx, agent) == []
    assert (await client.post(f"{report}/approve", headers=h)).status_code == 200
    assert await tasks(client, ctx, agent) == []


@pytest.mark.parametrize("error", [None, "Enregistrement illisible"])
async def test_audio_feeds_the_report(
    client: AsyncClient,
    fake_llm: FakeLLM,  # noqa: F811
    transcriber: FakeTranscriber,  # noqa: F811
    error: str | None,
) -> None:
    ctx, base, activity, execution, _ = await with_agent(client)
    h = ctx["headers"]
    eid = execution["id"]
    wav = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 200
    for name, agreed in (("reunion.wav", "true"), ("sans-accord.wav", "false")):
        r = await client.post(
            f"{base}/executions/{eid}/evidence",
            headers=h,
            files={"file": (name, wav, "audio/wav")},
            data={"kind": "audio", "consent_given": agreed},
        )
        assert r.status_code == 201, r.text
    async with system_session() as session:
        project = (await session.scalars(select(Evidence))).first()
        assert project is not None
        for title, day in (("Synthèse", execution["start_date"]), ("Ancien", "2020-01-01")):
            session.add(
                ActivityRecording(
                    organization_id=project.organization_id,
                    project_id=project.project_id,
                    activity_id=UUID(activity),
                    title=title,
                    recorded_on=date.fromisoformat(day),
                    filename="s.wav",
                    content_type="audio/wav",
                    size_bytes=1,
                    sha256="0" * 64,
                    storage_key="x",
                    consent_given=True,
                    status="transcribed",
                    transcript=f"{title} : les kits sont arrivés en retard.",
                )
            )
        await session.commit()
    transcriber.error = error
    job = await generate(client, ctx, base, eid)
    context = fake_llm.calls[0]["content"][0]["text"]
    assert "Synthèse : les kits sont arrivés" in context and "Ancien" not in context
    report = (await client.get(f"{base}/reports/{job['result']['report_id']}", headers=h)).json()
    missing = " ".join(report["missing_information"])
    assert "sans-accord.wav" in missing and "sans-accord.wav" not in context
    assert len(transcriber.calls) == 1
    if error:
        assert "reunion.wav" in missing
        return
    assert "cotisation à 500 francs" in context and "0991234567" not in context
    # Déjà transcrite : la pièce n'est pas retranscrite à la rédaction suivante.
    await generate(client, ctx, base, eid)
    assert len(transcriber.calls) == 1

"""Documents de preuve : Trasséo propose la saisie de l'exécution et les valeurs d'indicateurs."""

import io
from pathlib import Path
from typing import Any

from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import system_session
from app.models import ActivityExecution, IndicatorValue
from app.schemas.evidence_analysis import EvidenceReading
from tests.conftest import register
from tests.fake_llm import FakeLLM
from tests.test_organizations import add_member, login
from tests.test_projects import build_logframe, create_project
from tests.test_tor import fake_llm  # noqa: F401

__all__ = ["fake_llm"]

REPORT = """Rapport d'activité
Formation des AVEC de Kiwanja, du 10 au 12 mars 2026.
Participants : 32 femmes et 8 hommes. Contact : +243 990 000 000.
Deux nouvelles AVEC sont fonctionnelles à l'issue de la formation.
"""


async def setup(client: AsyncClient) -> tuple[dict[str, Any], str, str, str]:
    ctx = await register(client, "pm@example.org")
    base = f"/api/v1/orgs/{ctx['org_id']}/projects/{await create_project(client, ctx)}"
    nodes = await build_logframe(client, ctx, base)
    r = await client.post(
        f"{base}/indicators",
        headers=ctx["headers"],
        json={
            "node_id": nodes["output"]["id"],
            "code": "IR1",
            "name": "AVEC fonctionnelles",
            "disaggregations": ["Zone", "Âge"],
        },
    )
    assert r.status_code == 201, r.text
    return ctx, base, nodes["activity"]["id"], r.json()["id"]


def text_file(name: str = "rapport.txt", text: str = REPORT) -> tuple[str, tuple[str, bytes, str]]:
    return ("files", (name, text.encode(), "text/plain"))


def leftovers() -> list[Path]:
    root = Path(get_settings().storage_local_path)
    return [p for p in root.rglob("*") if p.is_file() and "analyses" in p.parts]


async def result_of(client: AsyncClient, ctx: dict[str, Any], job_id: str) -> dict[str, Any]:
    r = await client.get(f"/api/v1/orgs/{ctx['org_id']}/jobs/{job_id}", headers=ctx["headers"])
    job: dict[str, Any] = r.json()
    return job


async def test_documents_propose_the_entry_and_indicator_values(
    client: AsyncClient,
    fake_llm: FakeLLM,  # noqa: F811
) -> None:
    ctx, base, activity, indicator = await setup(client)
    # Une valeur existe déjà sur la période : signalée, pour ne pas compter deux fois.
    r = await client.post(
        f"{base}/indicators/{indicator}/entries",
        headers=ctx["headers"],
        json={"period_start": "2026-03-01", "period_end": "2026-03-31", "value": "4"},
    )
    assert r.status_code == 201, r.text

    r = await client.post(
        f"{base}/activities/{activity}/evidence-analysis",
        headers=ctx["headers"],
        files=[text_file()],
    )
    assert r.status_code == 202, r.text
    job = await result_of(client, ctx, r.json()["id"])
    assert job["status"] == "succeeded", job["error"]
    proposal = job["result"]

    assert proposal["documents"] == [
        {"filename": "rapport.txt", "kind": "report", "caption": "Rapport de la formation"}
    ]
    fields = {f["field"]: f for f in proposal["fields"]}
    assert (fields["women"]["value"], fields["men"]["value"]) == ("32", "8")
    assert fields["start_date"]["value"] == "2026-03-10"
    assert fields["women"]["verified"] is True
    # Citation absente du document : la proposition reste, marquée à vérifier.
    assert fields["location"]["verified"] is False

    [value] = proposal["indicators"]
    assert value["indicator_id"] == indicator
    assert value["value"] == "2"
    assert value["breakdown"] == {"Zone": {"Kiwanja": "2"}}
    assert (value["period_start"], value["period_end"]) == ("2026-03-10", "2026-03-12")
    assert [row["value"] for row in value["recorded"]] == ["4"]
    assert any("Âge" in warning for warning in proposal["warnings"])
    assert "La liste de présence n'est pas jointe." in proposal["warnings"]

    # Le modèle ne reçoit pas les numéros de téléphone, et les fichiers ne sont pas gardés.
    sent = str(fake_llm.calls[-1]["content"])
    assert "990 000 000" not in sent and "[téléphone]" in sent
    assert "I1 : IR1 AVEC fonctionnelles" in sent
    assert leftovers() == []
    # Une proposition n'écrit rien dans le projet.
    async with system_session() as session:
        assert await session.scalar(select(ActivityExecution.id)) is None
        assert len(list(await session.scalars(select(IndicatorValue.id)))) == 1


async def test_photographed_list_is_read_as_an_image(
    client: AsyncClient,
    fake_llm: FakeLLM,  # noqa: F811
) -> None:
    ctx, base, activity, _ = await setup(client)
    photo = io.BytesIO()
    Image.new("RGB", (400, 300), "white").save(photo, format="WEBP")
    fake_llm.outputs[EvidenceReading] = EvidenceReading.model_validate(
        {
            "summary": "Liste de présence.",
            "documents": [{"document": 1, "kind": "attendance"}],
            "fields": [
                {
                    "field": "women",
                    "value": "12",
                    "source_document": 1,
                    "source_page": 1,
                    "source_quote": "Colonne Sexe : F",
                },
                {"field": "with_disability", "value": "15"},
                {"field": "start_date", "value": "mars"},
            ],
        }
    )
    r = await client.post(
        f"{base}/activities/{activity}/evidence-analysis",
        headers=ctx["headers"],
        files=[("files", ("liste.webp", photo.getvalue(), "image/webp"))],
    )
    job = await result_of(client, ctx, r.json()["id"])
    [women] = job["result"]["fields"]
    assert (women["field"], women["scanned"], women["verified"]) == ("women", True, False)
    assert any(block["type"] == "image" for block in fake_llm.calls[-1]["content"])


async def test_analysis_refusals_and_failure(
    client: AsyncClient,
    fake_llm: FakeLLM,  # noqa: F811
) -> None:
    ctx, base, activity, _ = await setup(client)
    url = f"{base}/activities/{activity}/evidence-analysis"
    h = ctx["headers"]
    r = await client.post(url, headers=h, files=[("files", ("a.zip", b"PK\x03\x04xx", "x/y"))])
    assert r.status_code == 415
    r = await client.post(url, headers=h, files=[text_file(f"{i}.txt") for i in range(6)])
    assert r.status_code == 422

    await add_member(client, ctx, "viewer@example.org", "viewer")
    viewer = await login(client, "viewer@example.org")
    assert (await client.post(url, headers=viewer, files=[text_file()])).status_code == 403
    assert fake_llm.calls == []

    fake_llm.error = "Service indisponible"
    r = await client.post(url, headers=h, files=[text_file()])
    job = await result_of(client, ctx, r.json()["id"])
    assert (job["status"], job["error"]) == ("failed", "Service indisponible")
    assert leftovers() == []

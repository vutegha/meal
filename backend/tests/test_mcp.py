"""Serveur MCP en lecture seule avec un jeton « Accès API » (comparaison C10)."""

import json
from typing import Any

from httpx import AsyncClient

from app.services import ratelimit
from tests.conftest import register
from tests.test_billing import set_subscription
from tests.test_data_protection import FORM
from tests.test_projects import create_project

MCP = "/api/v1/mcp"


async def rpc(
    client: AsyncClient, token: str, method: str, params: dict[str, Any] | None = None
) -> dict[str, Any]:
    r = await client.post(
        MCP,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
        },
        json={"jsonrpc": "2.0", "id": 7, "method": method, "params": params or {}},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["id"] == 7
    return body


async def test_mcp_tools_read_without_personal_data(client: AsyncClient) -> None:
    ratelimit.clear_memory()
    ctx = await register(client, "mcp@ong.org", "ONG MCP")
    h = ctx["headers"]
    org = f"/api/v1/orgs/{ctx['org_id']}"
    await set_subscription(ctx["org_id"], plan="institution")
    p1 = await create_project(client, ctx, "P1")
    await create_project(client, ctx, "P2")
    project = f"{org}/projects/{p1}"
    form = (await client.post(f"{project}/forms", headers=h, json=FORM)).json()
    url = f"{project}/forms/{form['id']}"
    await client.patch(url, headers=h, json={"status": "published"})
    answers = {"nom": "Aline M.", "taille": 4, "membres": [{"prenom": "Josué", "age": 9}]}
    await client.post(f"{url}/submissions", headers=h, json={"answers": answers})

    # Sans jeton : refusé.
    r = await client.post(MCP, json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
    assert r.status_code == 401

    body = {"name": "Assistant", "include_submissions": False}
    token = (await client.post(f"{org}/api-tokens", headers=h, json=body)).json()["token"]

    init = await rpc(client, token, "initialize", {"protocolVersion": "2025-06-18"})
    assert init["result"]["protocolVersion"] == "2025-06-18"
    assert init["result"]["capabilities"]["tools"] is not None
    r = await client.post(
        MCP,
        headers={"Authorization": f"Bearer {token}"},
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
    )
    assert r.status_code == 202

    tools = {t["name"] for t in (await rpc(client, token, "tools/list"))["result"]["tools"]}
    # Le jeton n'autorise pas les réponses : l'outil n'est pas proposé.
    assert tools == {
        "list_projects",
        "list_indicators",
        "get_itt",
        "list_indicator_values",
        "list_forms",
    }
    result = (await rpc(client, token, "tools/call", {"name": "list_projects"}))["result"]
    assert not result["isError"]
    assert [p["code"] for p in result["structuredContent"]["rows"]] == ["P1", "P2"]
    forms = (
        await rpc(
            client, token, "tools/call", {"name": "list_forms", "arguments": {"project_code": "p1"}}
        )
    )["result"]["structuredContent"]["rows"]
    assert len(forms) == 1 and forms[0]["form_id"] == form["id"]
    denied = await rpc(
        client,
        token,
        "tools/call",
        {"name": "get_form_submissions", "arguments": {"form_id": form["id"]}},
    )
    assert denied["error"]["code"] == -32602
    unknown = await rpc(client, token, "resources/list")
    assert unknown["error"]["code"] == -32601

    # Avec les réponses : pas de question personnelle.
    body = {"name": "Assistant 2", "include_submissions": True}
    token2 = (await client.post(f"{org}/api-tokens", headers=h, json=body)).json()["token"]
    call = await rpc(
        client,
        token2,
        "tools/call",
        {"name": "get_form_submissions", "arguments": {"form_id": form["id"]}},
    )
    text = call["result"]["content"][0]["text"]
    rows = json.loads(text)["rows"]
    assert rows[0]["taille"] == 4 and rows[0]["membres__nombre"] == 1
    assert "Aline" not in text and "Josué" not in text
    bad = await rpc(
        client, token2, "tools/call", {"name": "get_itt", "arguments": {"step": "week"}}
    )
    assert bad["result"]["isError"]

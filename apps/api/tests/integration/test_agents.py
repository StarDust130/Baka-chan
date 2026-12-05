import asyncio
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import event, insert, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from baka_chan.persistence.models import AgentVersion

pytestmark = [pytest.mark.asyncio, pytest.mark.postgres]
AGENTS = "/api/v1/agents"
ALICE = {"Authorization": "Bearer alice"}
BOB = {"Authorization": "Bearer bob"}
DEFINITION = {"name": "Example", "instructions": "Say hello."}


async def create_agent(client: httpx.AsyncClient) -> str:
    response = await client.post(AGENTS, json=DEFINITION, headers=ALICE)
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def test_crud_and_organization_isolation(client: httpx.AsyncClient) -> None:
    assert (await client.get("/api/v1/ready")).status_code == 200
    invalid = await client.post(
        AGENTS, json={**DEFINITION, "organization_id": "org_other"}, headers=ALICE
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["issues"][0]["type"] == "extra_forbidden"
    agent_id = await create_agent(client)
    url = f"{AGENTS}/{agent_id}"
    revision = {"expected_revision": 1}
    assert (
        await client.post(f"{url}/publish", json=revision, headers=ALICE)
    ).status_code == 200
    assert (await client.get(AGENTS, headers=BOB)).json() == []
    overview = (await client.get(f"{AGENTS}/overview", headers=ALICE)).json()
    assert [agent["id"] for agent in overview["agents"]] == [agent_id]
    assert overview["versions"][0]["agent_id"] == agent_id
    assert overview["usage"]["used"] == 1
    assert (await client.get(f"{AGENTS}/overview", headers=BOB)).json()[
        "versions"
    ] == []

    member = {"Authorization": "Bearer member"}
    assert (await client.get(url, headers=member)).status_code == 200
    assert (await client.delete(url, headers=member)).status_code == 403
    assert (
        await client.post(
            AGENTS, json=DEFINITION, headers={"Authorization": "Bearer manager"}
        )
    ).status_code == 201
    for method, path, body in (
        ("GET", url, None),
        ("PUT", url, {**revision, "definition": DEFINITION}),
        ("DELETE", url, None),
        ("POST", f"{url}/publish", revision),
        ("GET", f"{url}/versions", None),
        ("GET", f"{url}/versions/1", None),
    ):
        response = await client.request(method, path, json=body, headers=BOB)
        assert response.status_code == 404, (method, path, response.text)
    assert agent_id in {
        row["id"] for row in (await client.get(AGENTS, headers=ALICE)).json()
    }
    assert (await client.delete(url, headers=ALICE)).status_code == 204
    assert (await client.get(url, headers=ALICE)).status_code == 404


async def test_overview_returns_versions_and_usage_in_one_statement(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    agent_id = await create_agent(client)
    url = f"{AGENTS}/{agent_id}"
    assert (
        await client.post(
            f"{url}/publish", json={"expected_revision": 1}, headers=ALICE
        )
    ).status_code == 200
    assert (
        await client.put(
            url,
            headers=ALICE,
            json={
                "expected_revision": 1,
                "definition": {**DEFINITION, "name": "Second release"},
            },
        )
    ).status_code == 200
    assert (
        await client.post(
            f"{url}/publish", json={"expected_revision": 2}, headers=ALICE
        )
    ).status_code == 200

    statements: list[str] = []
    engine = app.state.engine

    def record(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", record)
    try:
        response = await client.get(f"{AGENTS}/overview", headers=ALICE)
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", record)
    assert response.status_code == 200, response.text
    assert len(statements) == 1, statements
    overview = response.json()
    published = [
        version["version"]
        for version in overview["versions"]
        if version["agent_id"] == agent_id
    ]
    assert published == [2, 1]
    assert overview["usage"]["used"] >= 1
    assert (await client.delete(url, headers=ALICE)).status_code == 204


async def test_publication_is_atomic_and_preserves_old_snapshots(
    client: httpx.AsyncClient,
) -> None:
    url = f"{AGENTS}/{await create_agent(client)}"
    publish_url = f"{url}/publish"

    async def publish(revision: int) -> httpx.Response:
        return await client.post(
            publish_url, headers=ALICE, json={"expected_revision": revision}
        )

    first, retry = await asyncio.gather(publish(1), publish(1))
    assert first.status_code == retry.status_code == 200
    assert first.json() == retry.json()

    async def edit(name: str) -> httpx.Response:
        return await client.put(
            url,
            headers=ALICE,
            json={"expected_revision": 1, "definition": {**DEFINITION, "name": name}},
        )

    edits = await asyncio.gather(edit("First update"), edit("Second update"))
    assert sorted(response.status_code for response in edits) == [200, 409]
    saved = next(response.json() for response in edits if response.status_code == 200)
    assert saved["draft_revision"] == 2
    assert (await publish(3)).status_code == 409
    assert (await publish(1)).json() == first.json()
    second = await publish(2)
    assert second.status_code == 200
    assert second.json()["definition"]["name"] == saved["draft"]["name"]
    versions = await client.get(f"{url}/versions", headers=ALICE)
    assert [item["version"] for item in versions.json()] == [2, 1]
    assert (await client.get(f"{url}/versions/1", headers=ALICE)).json() == first.json()


async def test_database_rejects_mutation_and_keeps_snapshot_after_archive(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    agent_id = UUID(await create_agent(client))
    url = f"{AGENTS}/{agent_id}"
    assert (
        await client.post(
            f"{url}/publish", json={"expected_revision": 1}, headers=ALICE
        )
    ).status_code == 200
    assert (await client.delete(url, headers=ALICE)).status_code == 204
    engine: AsyncEngine = app.state.engine
    for action in (
        "UPDATE baka_chan.agent_versions SET version = 2 WHERE agent_id = :agent_id",
        "DELETE FROM baka_chan.agent_versions WHERE agent_id = :agent_id",
        "TRUNCATE baka_chan.agent_versions",
    ):
        async with engine.connect() as connection:
            with pytest.raises(
                IntegrityError, match="Published agent versions are immutable"
            ):
                await connection.execute(text(action), {"agent_id": agent_id})
    async with engine.connect() as connection:
        with pytest.raises(IntegrityError):
            await connection.execute(
                insert(AgentVersion).values(
                    agent_id=agent_id,
                    organization_id="org_wrong",
                    version=2,
                    definition={},
                )
            )
    async with engine.connect() as connection:
        snapshot = await connection.scalar(
            select(AgentVersion.definition).where(AgentVersion.agent_id == agent_id)
        )
    assert snapshot is not None
    assert snapshot["name"] == "Example"


async def test_scoped_knowledge_versions(client: httpx.AsyncClient):
    url = f"{AGENTS}/{await create_agent(client)}"
    other = f"{AGENTS}/{await create_agent(client)}"
    body = {"documents": [{"source": "FAQ", "text": "Maximum amount ₹75 lakh."}]}
    response = await client.post(url + "/knowledge", headers=ALICE, json=body)
    assert response.status_code == 201, response.text
    pin = response.json()["revision"]
    assert (await client.get(url + "/knowledge", headers=ALICE)).json() == [pin]
    member = {"Authorization": "Bearer member"}
    assert (
        await client.post(url + "/knowledge", headers=member, json=body)
    ).status_code == 403
    assert (await client.get(url + "/knowledge/" + pin, headers=member)).json() == body
    assert (
        await client.get(other + "/knowledge/" + pin, headers=ALICE)
    ).status_code == 404
    draft = {
        "definition": {**DEFINITION, "knowledge_revision": pin},
        "expected_revision": 1,
    }
    for path in [url, other]:
        assert (await client.put(path, headers=ALICE, json=draft)).status_code == 200
    for path, expected in [(url, 200), (other, 422)]:
        assert (
            await client.post(
                path + "/publish", headers=ALICE, json={"expected_revision": 2}
            )
        ).status_code == expected
    newer = {"documents": [{"source": "FAQ", "text": "Updated private notes."}]}
    await client.post(url + "/knowledge", headers=ALICE, json=newer)
    search = url + "/versions/2/knowledge/search"
    data = (
        await client.post(search, headers=ALICE, json={"query": "maximum amount"})
    ).json()
    assert (
        data["revision"] == pin
        and data["sources"][0]["text"] == "Maximum amount ₹75 lakh."
    )
    assert (
        await client.post(search, headers=ALICE, json={"query": "interest rate"})
    ).json()["status"] == "not_found"
    assert (
        await client.post(search, headers=BOB, json={"query": "amount"})
    ).status_code == 404


@pytest.mark.parametrize(
    "definition",
    [
        {"policy_key": "no-such-policy"},
        {"policy_key": "aangan-lap-v1"},
        {"completion_conditions": ["unregistered-field"]},
        {"allowed_tools": ["unregistered-tool"]},
    ],
)
async def test_publish_rejects_unrunnable_drafts(client: httpx.AsyncClient, definition):
    url = f"{AGENTS}/{await create_agent(client)}"
    changed = await client.put(
        url,
        headers=ALICE,
        json={
            "expected_revision": 1,
            "definition": {**DEFINITION, **definition},
        },
    )
    assert changed.status_code == 200
    rejected = await client.post(
        url + "/publish", headers=ALICE, json={"expected_revision": 2}
    )
    assert rejected.status_code == 422, rejected.text
    versions = await client.get(url + "/versions", headers=ALICE)
    assert versions.json() == []


async def test_active_agent_limit_serializes_concurrent_creates(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    app.state.settings.max_agents_per_organization = 1
    responses = await asyncio.gather(
        *(client.post(AGENTS, json=DEFINITION, headers=ALICE) for _ in range(5))
    )
    assert sorted(response.status_code for response in responses) == [
        201,
        409,
        409,
        409,
        409,
    ]
    usage = await client.get(f"{AGENTS}/usage", headers=ALICE)
    assert usage.json() == {"used": 1, "limit": 1}
    first = next(
        response.json()["id"] for response in responses if response.status_code == 201
    )
    assert (await client.delete(f"{AGENTS}/{first}", headers=ALICE)).status_code == 204
    await create_agent(client)
    assert (await client.get(f"{AGENTS}/usage", headers=BOB)).json()["used"] == 0

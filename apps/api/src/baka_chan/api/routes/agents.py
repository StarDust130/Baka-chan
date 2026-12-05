import asyncio
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from sqlalchemy import cast, func, literal, select
from sqlalchemy.dialects.postgresql import JSONB, aggregate_order_by, insert

from baka_chan.agents.schemas import (
    AgentDefinition,
    AgentRead,
    DraftUpdate,
    PublishRequest,
    VersionRead,
)
from baka_chan.api.dependencies import ManageAgents, Organization, Session
from baka_chan.api.errors import ErrorResponse
from baka_chan.engine.session import Rejected, resolve_policy
from baka_chan.knowledge.files import MAX_FILE_BYTES, extract
from baka_chan.knowledge.library import Index, Library, Search
from baka_chan.knowledge.retrieval import hybrid, scope
from baka_chan.persistence.models import (
    Agent,
    AgentVersion,
    KnowledgeChunk,
    KnowledgeRevision,
)
from baka_chan.policies.registry import POLICIES

router = APIRouter(
    prefix="/agents",
    tags=["agents"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 422, 503)},
)
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]


def active_agents(organization_id: str):
    return select(Agent).where(
        Agent.organization_id == organization_id, Agent.archived_at.is_(None)
    )


async def get_agent(
    session: Session, organization_id: str, agent_id: UUID, *, lock: bool = False
) -> Agent:
    query = active_agents(organization_id).where(Agent.id == agent_id)
    if lock:
        query = query.with_for_update()
    agent = await session.scalar(query)
    if agent is None:
        raise HTTPException(404, "Agent not found")
    return agent


def require_revision(agent: Agent, expected: int) -> None:
    if agent.draft_revision != expected:
        raise HTTPException(409, "Draft changed. Fetch the current revision and retry.")


@router.get("/usage")
async def agent_usage(request: Request, access: Organization, session: Session):
    count = await session.scalar(
        select(func.count()).select_from(
            active_agents(access.organization_id).subquery()
        )
    )
    return {
        "used": count,
        "limit": request.app.state.settings.max_agents_per_organization,
    }


@router.get("/overview")
async def agent_overview(request: Request, access: Organization, session: Session):
    version_payload = func.jsonb_build_object(
        "agent_id",
        AgentVersion.agent_id,
        "version",
        AgentVersion.version,
        "definition",
        AgentVersion.definition,
        "created_at",
        AgentVersion.created_at,
    )
    versions = (
        select(
            func.coalesce(
                func.jsonb_agg(
                    aggregate_order_by(version_payload, AgentVersion.version.desc())
                ),
                cast(literal("[]"), JSONB),
            )
        )
        .where(
            AgentVersion.organization_id == access.organization_id,
            AgentVersion.agent_id == Agent.id,
        )
        .correlate(Agent)
        .scalar_subquery()
        .label("versions")
    )
    rows = (
        await session.execute(
            select(
                Agent,
                func.count().over().label("used"),
                versions,
            )
            .where(
                Agent.organization_id == access.organization_id,
                Agent.archived_at.is_(None),
            )
            .order_by(Agent.created_at.desc(), Agent.id)
            .limit(100)
        )
    ).all()
    version_rows = [item for row in rows for item in row.versions]
    # Preserve the published snapshot ordering of the former separate query.
    version_rows.sort(key=lambda item: (str(item["agent_id"]), -item["version"]))
    return {
        "agents": [
            AgentRead.model_validate(row[0]).model_dump(mode="json") for row in rows
        ],
        "versions": [
            VersionRead.model_validate(item).model_dump(mode="json")
            for item in version_rows
        ],
        "usage": {
            "used": rows[0].used if rows else 0,
            "limit": request.app.state.settings.max_agents_per_organization,
        },
    }


@router.post("", status_code=201, response_model=AgentRead)
async def create_agent(
    body: AgentDefinition, request: Request, access: ManageAgents, session: Session
) -> Agent:
    await session.execute(
        select(
            func.pg_advisory_xact_lock(
                func.hashtextextended("agents:" + access.organization_id, 0)
            )
        )
    )
    usage = await agent_usage(request, access, session)
    if usage["used"] is not None and usage["used"] >= usage["limit"]:
        raise HTTPException(409, "Your workspace has reached its active agent limit.")
    agent = Agent(
        id=uuid4(),
        organization_id=access.organization_id,
        draft=body.model_dump(mode="json"),
        draft_revision=1,
    )
    session.add(agent)
    await session.flush()
    await session.commit()
    return agent


@router.get("", response_model=list[AgentRead])
async def list_agents(
    access: Organization, session: Session, limit: Limit = 25, offset: Offset = 0
) -> list[Agent]:
    result = await session.scalars(
        active_agents(access.organization_id)
        .order_by(Agent.created_at.desc(), Agent.id)
        .limit(limit)
        .offset(offset)
    )
    return list(result)


@router.get("/{agent_id}", response_model=AgentRead)
async def read_agent(agent_id: UUID, access: Organization, session: Session) -> Agent:
    return await get_agent(session, access.organization_id, agent_id)


@router.put(
    "/{agent_id}", response_model=AgentRead, responses={409: {"model": ErrorResponse}}
)
async def replace_draft(
    agent_id: UUID, body: DraftUpdate, access: ManageAgents, session: Session
) -> Agent:
    agent = await get_agent(session, access.organization_id, agent_id, lock=True)
    require_revision(agent, body.expected_revision)
    draft = body.definition.model_dump(mode="json")
    if agent.draft != draft:
        agent.draft = draft
        agent.draft_revision += 1
        agent.updated_at = datetime.now(UTC)
    await session.commit()
    return agent


@router.delete("/{agent_id}", status_code=204)
async def archive_agent(
    agent_id: UUID, access: ManageAgents, session: Session
) -> Response:
    agent = await get_agent(session, access.organization_id, agent_id, lock=True)
    agent.updated_at = agent.archived_at = datetime.now(UTC)
    await session.commit()
    return Response(status_code=204)


@router.post(
    "/{agent_id}/publish",
    response_model=VersionRead,
    responses={409: {"model": ErrorResponse}},
)
async def publish(
    agent_id: UUID, body: PublishRequest, access: ManageAgents, session: Session
) -> AgentVersion:
    agent = await get_agent(session, access.organization_id, agent_id, lock=True)
    key = (agent.id, body.expected_revision)
    version = await session.scalar(
        select(AgentVersion).where(
            AgentVersion.agent_id == key[0],
            AgentVersion.version == key[1],
            AgentVersion.organization_id == access.organization_id,
        )
    )
    if version is None:
        require_revision(agent, body.expected_revision)
        definition = AgentDefinition.model_validate(agent.draft)
        try:
            resolve_policy(definition, POLICIES)
        except Rejected as exc:
            raise HTTPException(422, str(exc)) from exc
        pin = definition.knowledge_revision
        if (
            pin is not None
            and await session.get(
                KnowledgeRevision, (access.organization_id, agent.id, pin)
            )
            is None
        ):
            raise HTTPException(422, "Knowledge revision not found for this agent")
        version = AgentVersion(
            agent_id=agent.id,
            organization_id=access.organization_id,
            version=agent.draft_revision,
            definition=agent.draft,
        )
        session.add(version)
        await session.flush()
    await session.commit()
    return version


@router.get("/{agent_id}/versions", response_model=list[VersionRead])
async def list_versions(
    agent_id: UUID,
    access: Organization,
    session: Session,
    limit: Limit = 25,
    offset: Offset = 0,
) -> list[AgentVersion]:
    await get_agent(session, access.organization_id, agent_id)
    result = await session.scalars(
        select(AgentVersion)
        .where(
            AgentVersion.agent_id == agent_id,
            AgentVersion.organization_id == access.organization_id,
        )
        .order_by(AgentVersion.version.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result)


@router.get("/{agent_id}/versions/{version}", response_model=VersionRead)
async def read_version(
    agent_id: UUID,
    version: Annotated[int, Path(ge=1, le=2_147_483_647)],
    access: Organization,
    session: Session,
) -> AgentVersion:
    return await get_published_version(
        session, access.organization_id, agent_id, version
    )


async def get_published_version(
    session: Session, organization_id: str, agent_id: UUID, version: int
) -> AgentVersion:
    snapshot = await session.scalar(
        select(AgentVersion)
        .join(Agent, Agent.id == AgentVersion.agent_id)
        .where(
            Agent.organization_id == organization_id,
            Agent.archived_at.is_(None),
            AgentVersion.agent_id == agent_id,
            AgentVersion.version == version,
            AgentVersion.organization_id == organization_id,
        )
    )
    if snapshot is None:
        raise HTTPException(404, "Published version not found")
    return snapshot


async def get_pinned_index(
    session: Session, organization_id: str, agent_id: UUID, revision: str
) -> Index:
    row = await session.get(KnowledgeRevision, (organization_id, agent_id, revision))
    if row is None:
        raise HTTPException(404, "Knowledge revision not found")
    return Index.build(organization_id, agent_id, Library.model_validate(row.content))


@router.post("/{agent_id}/knowledge", status_code=201)
async def store_knowledge(
    agent_id: UUID,
    body: Library,
    request: Request,
    access: ManageAgents,
    session: Session,
) -> dict[str, str]:
    await get_agent(session, access.organization_id, agent_id)
    try:
        index = Index.build(access.organization_id, agent_id, body)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    provider = request.app.state.embeddings
    if (
        await session.scalar(
            select(KnowledgeChunk.position).where(*scope(index, provider.key)).limit(1)
        )
        is not None
    ):
        return {"revision": index.revision}
    await session.rollback()
    vectors = await provider.encode([p.text for p, _ in index.chunks])
    await get_agent(session, access.organization_id, agent_id, lock=True)
    await session.execute(
        insert(KnowledgeRevision)
        .values(
            organization_id=access.organization_id,
            agent_id=agent_id,
            revision=index.revision,
            content=body.model_dump(),
        )
        .on_conflict_do_nothing()
    )
    rows = [
        dict(
            organization_id=index.organization,
            agent_id=agent_id,
            revision=index.revision,
            model=provider.key,
            position=i,
            body=p.text,
            embedding=v,
        )
        for i, ((p, _), v) in enumerate(zip(index.chunks, vectors, strict=True))
    ]
    await session.execute(insert(KnowledgeChunk).values(rows).on_conflict_do_nothing())
    await session.commit()
    return {"revision": index.revision}


@router.get("/{agent_id}/knowledge/{revision}", response_model=Library)
async def read_knowledge(
    agent_id: UUID, revision: str, access: Organization, session: Session
) -> Library:
    await get_agent(session, access.organization_id, agent_id)
    row = await session.get(
        KnowledgeRevision, (access.organization_id, agent_id, revision)
    )
    if row is None:
        raise HTTPException(404, "Knowledge revision not found")
    return Library.model_validate(row.content)


@router.post("/{agent_id}/versions/{version}/knowledge/search")
async def search_knowledge(
    agent_id: UUID,
    version: int,
    body: Search,
    request: Request,
    access: Organization,
    session: Session,
):
    snapshot = await get_published_version(
        session, access.organization_id, agent_id, version
    )
    pin = snapshot.definition.get("knowledge_revision")
    if not isinstance(pin, str):
        return {"status": "not_found", "revision": None, "sources": []}
    index = await get_pinned_index(session, access.organization_id, agent_id, pin)
    passages = await hybrid(session, index, body.query, request.app.state.embeddings)
    return {
        "status": "found" if passages else "not_found",
        "revision": pin,
        "sources": passages,
    }


@router.get("/{agent_id}/knowledge")
async def list_knowledge(
    agent_id: UUID,
    access: Organization,
    session: Session,
    limit: Limit = 25,
    offset: Offset = 0,
) -> list[str]:
    await get_agent(session, access.organization_id, agent_id)
    query = (
        select(KnowledgeRevision.revision)
        .where(
            KnowledgeRevision.organization_id == access.organization_id,
            KnowledgeRevision.agent_id == agent_id,
        )
        .order_by(KnowledgeRevision.revision)
        .limit(limit)
        .offset(offset)
    )
    return list(await session.scalars(query))


@router.post("/{agent_id}/knowledge/files", status_code=201)
async def upload_knowledge(
    agent_id: UUID,
    request: Request,
    access: ManageAgents,
    session: Session,
    filename: Annotated[str, Query(min_length=1, max_length=120)],
    base_revision: str | None = None,
):
    await get_agent(session, access.organization_id, agent_id)
    await session.rollback()
    try:
        async with asyncio.timeout(15), request.app.state.file_parsers:
            contents = bytearray()
            async for chunk in request.stream():
                if len(contents) + len(chunk) > MAX_FILE_BYTES:
                    raise ValueError("Oversized document")
                contents.extend(chunk)
            body = await extract(filename, bytes(contents))
    except ValueError:
        raise HTTPException(422, "Invalid, unsupported or oversized document") from None
    if base_revision:
        existing = await read_knowledge(agent_id, base_revision, access, session)
        try:
            body = Library(
                documents=[
                    *[
                        item
                        for item in existing.documents
                        if item.source != body.documents[0].source
                    ],
                    *body.documents,
                ]
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    return await store_knowledge(agent_id, body, request, access, session)

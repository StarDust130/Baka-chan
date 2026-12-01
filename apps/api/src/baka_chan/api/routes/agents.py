from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Path, Query, Response
from sqlalchemy import select

from baka_chan.agents.schemas import (
    AgentDefinition,
    AgentRead,
    DraftUpdate,
    PublishRequest,
    VersionRead,
)
from baka_chan.api.dependencies import ManageAgents, Organization, Session
from baka_chan.api.errors import ErrorResponse
from baka_chan.persistence.models import Agent, AgentVersion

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


@router.post("", status_code=201, response_model=AgentRead)
async def create_agent(
    body: AgentDefinition, access: ManageAgents, session: Session
) -> Agent:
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
    await get_agent(session, access.organization_id, agent_id)
    snapshot = await session.scalar(
        select(AgentVersion).where(
            AgentVersion.agent_id == agent_id,
            AgentVersion.version == version,
            AgentVersion.organization_id == access.organization_id,
        )
    )
    if snapshot is None:
        raise HTTPException(404, "Published version not found")
    return snapshot

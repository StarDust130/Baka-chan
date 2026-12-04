"""Single-owner, provider-independent conversation reducer. Handlers perform no I/O."""

import asyncio
import hashlib
import json
import math
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field, replace
from time import monotonic
from types import MappingProxyType
from typing import Annotated, Literal, Protocol
from uuid import UUID, uuid4

import structlog
from pydantic import Field, ValidationError, field_validator

from baka_chan.agents.schemas import (
    AgentDefinition,
    DefinitionModel,
    Key,
    Name,
    VersionRead,
)
from baka_chan.knowledge.context import ConversationContext
from baka_chan.knowledge.library import Index, Passage, Search

type Value = str | bool | int | float
type Outcome = Literal[
    "incomplete",
    "qualified",
    "ineligible",
    "transfer_requested",
    "callback_requested",
    "declined",
    "wrong_person",
    "completed",
]


class Rejected(ValueError):
    """A proposal was rejected without applying its changes."""


class Event(DefinitionModel):
    call_id: Key
    revision: Annotated[int, Field(ge=0)]
    tool: Key
    evidence_id: Key | None = None
    arguments: dict[str, object] = Field(max_length=64)


class Answer(DefinitionModel):
    value: bool | int | float | Name
    confirmed: bool
    correction: bool = False


class Collect(DefinitionModel):
    answers: dict[Key, Answer] = Field(min_length=1, max_length=64)


class Empty(DefinitionModel):
    pass


class Callback(DefinitionModel):
    preferred_time: Name


END_REASONS = (
    "declined",
    "incomplete",
    "wrong_person",
    "customer_hangup",
    "completed",
)
END_OUTCOMES: Mapping[str, Outcome] = MappingProxyType(
    {
        "declined": "declined",
        "incomplete": "incomplete",
        "wrong_person": "wrong_person",
        "customer_hangup": "completed",
        "completed": "completed",
    }
)
END_ALIASES = MappingProxyType(
    {
        "hangup": "customer_hangup",
        "hang_up": "customer_hangup",
        "hang-up": "customer_hangup",
        "customer_ended": "customer_hangup",
        "call_cut": "customer_hangup",
        "disconnect": "customer_hangup",
        "refused": "declined",
        "refusal": "declined",
        "not_interested": "declined",
        "opt_out": "declined",
        "wrong-person": "wrong_person",
        "not_customer": "wrong_person",
        "cannot_continue": "incomplete",
        "unavailable": "incomplete",
        "done": "completed",
    }
)


class End(DefinitionModel):
    reason: Literal[
        "declined", "incomplete", "wrong_person", "customer_hangup", "completed"
    ] = "incomplete"

    @field_validator("reason", mode="before")
    @classmethod
    def normalize_reason(cls, value: object) -> object:
        if isinstance(value, str):
            return END_ALIASES.get(value.strip().lower(), value.strip().lower())
        return value


@dataclass(frozen=True)
class Fact:
    value: Value
    confirmed: bool
    evidence: str
    revision: int


@dataclass(frozen=True)
class FieldIssue:
    """One rejected or uncertain field, with repair-safe public feedback."""

    field: str
    code: Literal["unknown_field", "invalid_type", "invalid_value", "conflict"]
    message: str
    expected: str | None = None
    supported: tuple[str, ...] = ()

    def summary(self) -> dict[str, object]:
        result: dict[str, object] = {"field": self.field, "code": self.code}
        if self.expected is not None:
            result["expected"] = self.expected
        if self.supported:
            result["supported"] = list(self.supported)
        return result


class FieldRejected(Rejected):
    """A collection proposal with no applicable answers."""

    def __init__(self, issues: tuple[FieldIssue, ...]):
        self.issues = issues
        super().__init__("; ".join(issue.message for issue in issues))


@dataclass(frozen=True)
class State:
    revision: int = 0
    stage: str = "start"
    outcome: Outcome | None = None
    facts: Mapping[str, Fact] = field(default_factory=lambda: MappingProxyType({}))
    knowledge_status: Literal["unsearched", "found", "not_found"] = "unsearched"
    sources: tuple[Passage, ...] = ()
    callback_time: str | None = None
    outcome_reasons: tuple[str, ...] = ()
    issues: tuple[FieldIssue, ...] = ()


@dataclass(frozen=True)
class InvalidProposal:
    revision: int
    message: str = "Check tool, arguments, permissions and revision."


class Policy(Protocol):
    tools: Mapping[str, type[DefinitionModel]]

    def start(self, definition: AgentDefinition) -> State: ...
    def apply(
        self, state: State, tool: str, args: DefinitionModel, evidence: str
    ) -> State: ...


class CollectionPolicy:
    tools: Mapping[str, type[DefinitionModel]] = MappingProxyType(
        {
            "collect_information": Collect,
            "handoff": Empty,
            "schedule_callback": Callback,
            "end_session": End,
        }
    )

    def __init__(self, definition: AgentDefinition):
        self.fields = {f.key: f.type for f in definition.structured_fields}
        required = [f.key for f in definition.structured_fields if f.required]
        if any(k not in self.fields for k in definition.completion_conditions):
            raise Rejected("Unknown completion field")
        self.required = tuple(
            dict.fromkeys([*required, *definition.completion_conditions])
        )

    def next_stage(self, facts: Mapping[str, Fact]) -> str:
        for key in self.required:
            if key not in facts or not facts[key].confirmed:
                return "ask:" + key
        return "ready"

    def start(self, definition: AgentDefinition) -> State:
        return State(stage=self.next_stage({}))

    TYPES = {
        "string": (str,),
        "integer": (int,),
        "number": (float, int),
        "boolean": (bool,),
    }

    def expected(self, key: str) -> str:
        return {
            "string": "text",
            "integer": "a whole number",
            "number": "a number",
            "boolean": "true or false",
        }.get(self.fields.get(key, ""), "a valid value")

    def normalize(self, key: str, value: Value) -> Value:
        """Convert unambiguous representations; never guess ambiguous values."""
        return value

    def issue(self, key: str, value: Value) -> FieldIssue | None:
        kind = self.fields.get(key)
        if kind is None:
            return FieldIssue(
                key,
                "unknown_field",
                f'Unknown field "{key}". Use one of the configured field keys.',
                supported=tuple(self.fields),
            )
        invalid_type = type(value) not in self.TYPES[kind]
        if invalid_type or (isinstance(value, float) and not math.isfinite(value)):
            expected = self.expected(key)
            return FieldIssue(
                key,
                "invalid_type",
                f'"{key}" expects {expected}.',
                expected=expected,
            )
        return None

    def validate(self, key: str, value: Value) -> None:
        problem = self.issue(key, value)
        if problem is not None:
            raise Rejected(problem.message)

    def confirmed(
        self, prior: Fact | None, answer: Answer, value: Value, evidence: str
    ) -> tuple[bool, bool]:
        """Return confirmation and whether this was a genuine conflict."""
        if prior is None:
            return answer.confirmed, False
        if prior.evidence == evidence:
            if prior.value != value:
                return False, True
            # Repeating one uncertain turn must not turn it into confirmation.
            return prior.confirmed, False
        if answer.correction:
            return answer.confirmed, False
        if prior.value == value:
            return prior.confirmed or answer.confirmed, False
        return False, True

    def apply(
        self, state: State, tool: str, args: DefinitionModel, evidence: str
    ) -> State:
        if isinstance(args, End):
            return replace(state, outcome=END_OUTCOMES[args.reason], issues=())
        if isinstance(args, Callback):
            return replace(
                state,
                outcome="callback_requested",
                callback_time=args.preferred_time,
                issues=(),
            )
        if isinstance(args, Collect):
            facts = dict(state.facts)
            issues: list[FieldIssue] = []
            applied = False
            for key, answer in args.answers.items():
                value = self.normalize(key, answer.value)
                problem = self.issue(key, value)
                if problem is not None:
                    issues.append(problem)
                    continue
                applied = True
                prior = facts.get(key)
                confirmed, conflict = self.confirmed(prior, answer, value, evidence)
                if conflict:
                    issues.append(
                        FieldIssue(
                            key,
                            "conflict",
                            f'Conflicting values were heard for "{key}". '
                            "Clarify with one focused question.",
                            expected=self.expected(key),
                        )
                    )
                facts[key] = Fact(value, confirmed, evidence, state.revision + 1)
            if not applied:
                raise FieldRejected(tuple(issues))
            return replace(
                state,
                facts=MappingProxyType(facts),
                stage=self.next_stage(facts),
                issues=tuple(issues),
            )
        if tool == "handoff" and state.stage == "ready":
            return replace(state, outcome="completed", issues=())
        raise Rejected("Action unavailable at this stage")


def resolve_policy(
    definition: AgentDefinition,
    policies: Mapping[str, Callable[[AgentDefinition], Policy]],
) -> Policy:
    factory = policies.get(definition.policy_key or "collection")
    if factory is None:
        raise Rejected("Unknown policy")
    policy = factory(definition)
    if not set(definition.allowed_tools) <= policy.tools.keys() | {"search_knowledge"}:
        raise Rejected("Unknown tool for policy")
    return policy


class Session:
    """One event loop owns a session. Each apply is bounded and has no await points."""

    def __init__(
        self,
        organization: str,
        version: VersionRead,
        permissions: frozenset[str],
        policies: Mapping[str, Callable[[AgentDefinition], Policy]],
        *,
        knowledge: Index | None = None,
        retrieve: Callable[[Index, str], Awaitable[tuple[Passage, ...]]] | None = None,
        clock: Callable[[], float] = monotonic,
        user_id: str | None = None,
        customer_name: str | None = None,
        channel: Literal["browser", "phone"] = "browser",
    ):
        definition = version.definition.model_copy(deep=True)
        self._policy = resolve_policy(definition, policies)
        if knowledge is not None and (
            knowledge.organization,
            knowledge.agent_id,
            knowledge.revision,
        ) != (organization, version.agent_id, definition.knowledge_revision):
            raise Rejected("Knowledge scope mismatch")
        if definition.knowledge_revision is not None and knowledge is None:
            raise Rejected("Pinned knowledge unavailable")
        self.context = ConversationContext(definition)
        self._retrieve = retrieve
        self._knowledge = knowledge
        self._tools = {**self._policy.tools, "search_knowledge": Search}
        self._async_lock = asyncio.Lock()
        self._allowed = permissions.intersection(definition.allowed_tools)
        self.organization = organization
        self.agent_id = version.agent_id
        self.version = version.version
        self.id: UUID = uuid4()
        self.user_id = user_id
        self.customer_name = customer_name
        self.channel = channel
        self._clock = clock
        self._deadline = clock() + definition.max_session_seconds
        self._state = self._policy.start(definition)
        self._results: dict[str, tuple[bytes, State]] = {}
        self.end_reason: str | None = None
        log_fields: dict[str, object] = {
            "session_id": str(self.id),
            "agent_id": str(self.agent_id),
            "version": self.version,
            "organization_id": self.organization,
        }
        if self.user_id is not None:
            log_fields["user_id"] = self.user_id
        self._log = structlog.get_logger().bind(**log_fields)
        self._log.info("session.started")

    @property
    def state(self) -> State:
        if self.end_reason is None and self._clock() >= self._deadline:
            self.close("timeout")
        return self._state

    @property
    def permitted_tools(self) -> Mapping[str, type[DefinitionModel]]:
        return MappingProxyType(
            {key: self._tools[key] for key in sorted(self._allowed)}
        )

    @property
    def pinned_passages(self) -> tuple[Passage, ...]:
        return (
            tuple(passage for passage, _ in self._knowledge.chunks)
            if self._knowledge
            else ()
        )

    @property
    def seconds_remaining(self) -> float:
        return max(0, self._deadline - self._clock())

    def close(
        self,
        reason: Literal[
            "cancelled", "timeout", "disconnect", "limit", "failure", "inactivity"
        ],
    ) -> None:
        if self.end_reason is None:
            self.end_reason = reason
            self._log.info("session.ended", reason=reason)
            self._state = replace(
                self._state,
                revision=self._state.revision + 1,
                outcome="incomplete",
                stage="ended",
                issues=(),
            )

    def apply(self, event: Event) -> State:
        return self._apply(event, None)

    async def apply_async(self, event: Event) -> State:
        deadline = asyncio.timeout(max(0, self._deadline - self._clock()))
        try:
            async with deadline, self._async_lock:
                return await self._apply_async(event)
        except TimeoutError:
            if not deadline.expired():
                raise
            self.close("timeout")
            raise Rejected("Session timed out") from None

    async def _apply_async(self, event: Event) -> State:
        # The reducer checks revision and deadline again after I/O.
        if (
            self._retrieve is not None
            and self._knowledge is not None
            and event.tool == "search_knowledge"
            and event.tool in self._allowed
            and event.call_id not in self._results
            and self.state.revision == event.revision
            and not self.end_reason
            and len(self._results) < 256
        ):
            query = Search.model_validate(event.arguments).query
            sources = await self._retrieve(self._knowledge, query)
            permitted = {p for p, _ in self._knowledge.chunks}
            if len(sources) > 3 or any(p not in permitted for p in sources):
                raise Rejected("Invalid retrieval result for pinned knowledge")
            return self._apply(event, sources)
        return self.apply(event)

    def _apply(self, event: Event, retrieved: tuple[Passage, ...] | None) -> State:
        current = self.state
        if event.tool not in self._allowed:
            raise Rejected("Tool permission denied")
        args = self._tools[event.tool].model_validate(event.arguments)
        payload = [
            event.revision,
            event.evidence_id,
            event.tool,
            args.model_dump(mode="json"),
        ]
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).digest()
        cached = self._results.get(event.call_id)
        if cached:
            if cached[0] != digest:
                raise Rejected("Conflicting replay")
            return cached[1]
        if self.end_reason or current.revision != event.revision:
            raise Rejected("Session ended or revision stale")
        if len(self._results) >= 256:
            self.close("limit")
            raise Rejected("Event limit reached")
        if isinstance(args, Search):
            sources = (
                retrieved
                if retrieved is not None
                else (self._knowledge.search(args.query) if self._knowledge else ())
            )
            updated = replace(
                current,
                sources=sources,
                knowledge_status="found" if sources else "not_found",
                issues=(),
            )
        else:
            updated = self._policy.apply(
                replace(current, sources=(), knowledge_status="unsearched"),
                event.tool,
                args,
                event.evidence_id or event.call_id,
            )
        self._state = replace(
            updated,
            revision=current.revision + 1,
            stage="ended" if updated.outcome else updated.stage,
        )
        if updated.outcome:
            self.end_reason = "policy"
            self._log.info("session.ended", reason="policy", outcome=updated.outcome)
        self._results[event.call_id] = digest, self._state
        return self._state

    async def run(
        self,
        receive: Callable[[], Awaitable[Event | None]],
        respond: Callable[[State | InvalidProposal], Awaitable[None]],
    ) -> State:
        """Drive an asynchronous adapter, including idle time and response delivery."""
        try:
            async with asyncio.timeout(max(0, self._deadline - self._clock())):
                while self.state.outcome is None:
                    event = await receive()
                    if event is None:
                        self.close("disconnect")
                        break
                    try:
                        result = await self.apply_async(event)
                    except (ValidationError, Rejected):
                        await respond(InvalidProposal(self.state.revision))
                    else:
                        await respond(result)
        except TimeoutError:
            self.close("timeout")
        except asyncio.CancelledError:
            self.close("cancelled")
            raise
        except Exception:
            self.close("failure")
            raise
        return self.state

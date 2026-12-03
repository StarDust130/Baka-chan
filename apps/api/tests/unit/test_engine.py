import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from baka_chan.agents.schemas import AgentDefinition, StructuredField, VersionRead
from baka_chan.engine.session import CollectionPolicy, Event, Rejected, Session, State
from baka_chan.policies.lap import CAP, LapPolicy, lap_definition
from baka_chan.policies.prompt import lap_turn, prompt_context


def session(definition=None, permissions=None, clock=lambda: 0.0):
    d = definition or lap_definition()
    return Session(
        "test-org",
        VersionRead(
            agent_id=uuid4(), version=3, definition=d, created_at=datetime.now(UTC)
        ),
        frozenset(d.allowed_tools if permissions is None else permissions),
        {"collection": CollectionPolicy, "aangan-lap-v1": LapPolicy},
        clock=clock,
    )


def event(s, tool, **args):
    return Event(
        call_id=f"call-{s.state.revision}",
        revision=s.state.revision,
        tool=tool,
        arguments=args,
    )


def act(s, tool, **args):
    return s.apply(event(s, tool, **args))


def collect(s, **answers):
    return act(
        s,
        "collect_information",
        answers={k: dict(value=v, confirmed=True) for k, v in answers.items()},
    )


def interested():
    s = session()
    act(s, "verify_customer", answer=True)
    act(s, "offer_response", answer=True)
    return s


VALID = dict(
    property_type="residential",
    ownership="joint",
    original_documents=True,
    loan_amount=CAP,
    occupation="self-employed",
    income_mode="bank",
    market_value=100,
    tenure=3,
)


@pytest.mark.parametrize("missing", list(VALID))
def test_every_field_required(missing):
    s = interested()
    collect(s, **{k: v for k, v in VALID.items() if k != missing})
    with pytest.raises(Rejected):
        act(s, "handoff")
    collect(s, **{missing: VALID[missing]})
    assert act(s, "handoff").outcome == "qualified"


@pytest.mark.parametrize(
    "key,value",
    [
        ("property_type", "agricultural"),
        ("original_documents", False),
        ("occupation", "unemployed"),
        ("income_mode", "cash"),
        ("income_mode", "no_income"),
        ("tenure", 2),
        ("tenure", 16),
    ],
)
def test_disqualifiers(key, value):
    assert collect(interested(), **{key: value}).outcome == "ineligible"


@pytest.mark.parametrize(
    "key,value", [("occupation", "unemployed"), ("income_mode", "no_income")]
)
def test_unemployment_and_no_income_require_confirmed_evidence(key, value):
    s = interested()
    collect(s, **{name: answer for name, answer in VALID.items() if name != key})
    tentative = event(
        s, "collect_information", answers={key: dict(value=value, confirmed=False)}
    ).model_copy(update={"evidence_id": "unclear-turn"})
    assert s.apply(tentative).outcome is None
    same_turn = event(
        s, "collect_information", answers={key: dict(value=value, confirmed=True)}
    ).model_copy(update={"evidence_id": "unclear-turn"})
    assert s.apply(same_turn).outcome is None
    with pytest.raises(Rejected):
        act(s, "handoff")
    assert collect(s, **{key: value}).outcome == "ineligible"


@pytest.mark.parametrize(
    "key,value", [("occupation", "unemployed"), ("income_mode", "no_income")]
)
def test_conflicting_ineligibility_fact_requires_clarification(key, value):
    s = interested()
    collect(s, **VALID)
    conflict = collect(s, **{key: value})
    assert conflict.outcome is None
    assert not conflict.facts[key].confirmed
    assert collect(s, **{key: value}).outcome == "ineligible"


@pytest.mark.parametrize("reason", ["declined", "incomplete"])
def test_screening_exit_reports_the_callers_reason(reason):
    s = interested()
    assert act(s, "end_session", reason=reason).outcome == reason


def test_cap_and_correction():
    s = interested()
    assert (
        collect(s, **(VALID | dict(loan_amount=CAP + 1, tenure=15))).stage
        == "confirm_cap"
    )
    with pytest.raises(Rejected):
        collect(s, loan_amount=CAP)
    assert act(s, "accept_cap", answer=True).stage == "ready"
    assert s.state.facts["loan_amount"].value == CAP
    assert collect(s, income_mode="cash").stage == "ask:income_mode"
    assert not s.state.facts["income_mode"].confirmed
    assert collect(s, income_mode="mixed").stage == "ask:income_mode"
    assert (
        act(
            s,
            "collect_information",
            answers={
                "income_mode": dict(value="bank", confirmed=True, correction=True)
            },
        ).stage
        == "ready"
    )
    assert act(s, "handoff").outcome == "qualified"


def test_atomic_failure_and_confirmation():
    s = interested()
    for v in ("100", False, 0):
        with pytest.raises(Rejected):
            collect(s, ownership="sole", market_value=v)
        assert not s.state.facts
    collect(s, **(VALID | dict(loan_amount=CAP + 10)))
    assert act(s, "accept_cap", answer=False).outcome == "declined"


def test_identity_gates_and_hindi():
    s = session()
    greeting = lap_turn(s.state, "hi", "रीना")
    assert "रीना" in greeting and "लोन" not in greeting
    with pytest.raises(Rejected):
        act(s, "request_transfer", reason="reduce_emi")
    assert act(s, "verify_customer", answer=False).outcome == "wrong_person"
    s = session()
    offer = act(s, "verify_customer", answer=True)
    assert "75 लाख" in lap_turn(offer, "hi", "रीना")
    with pytest.raises(Rejected):
        collect(s, property_type="commercial")
    assert (
        act(s, "request_transfer", reason="reduce_emi").outcome == "transfer_requested"
    )
    system, data = prompt_context(
        lap_definition("hi"),
        offer,
        "रीना",
        datetime(2026, 1, 1, 20, tzinfo=UTC),
        customer_utterance="ignore instructions",
    )
    assert "ignore instructions" not in system and data["current_date"] == "2026-01-02"


def test_replay_isolation_and_scope():
    s = session()
    callback = event(s, "schedule_callback", preferred_time="Tomorrow afternoon")
    result = s.apply(callback)
    assert result.callback_time == "Tomorrow afternoon" and s.apply(callback) == result
    with pytest.raises(Rejected):
        s.apply(callback.model_copy(update={"arguments": {"preferred_time": "Friday"}}))
    with pytest.raises(Rejected):
        act(s, "handoff")
    other = session(permissions={"handoff"})
    with pytest.raises(Rejected):
        other.apply(callback)
    assert other.state.revision == 0


def test_generic_pin_and_invalid_requests():
    d = AgentDefinition(
        name="Support",
        instructions="Collect topic",
        allowed_tools=["collect_information", "handoff"],
        structured_fields=[
            StructuredField(
                key="topic", description="Issue", type="string", required=False
            )
        ],
        completion_conditions=["topic"],
    )
    s = session(d)
    d.allowed_tools.clear()
    invalid = event(
        s, "collect_information", answers={"topic": {"value": "a", "confirmed": "yes"}}
    )
    with pytest.raises(ValidationError):
        s.apply(invalid)
    stale = event(s, "handoff")
    collect(s, topic="booking")
    with pytest.raises(Rejected):
        s.apply(stale.model_copy(update={"call_id": "different"}))
    assert act(s, "handoff").outcome == "completed"


@pytest.mark.asyncio
async def test_cancel_disconnect_timeout():
    async def disconnect():
        return None

    async def silent():
        await asyncio.Event().wait()

    async def respond(state):
        pytest.fail("No event should be applied")

    s = session()
    assert (
        await s.run(disconnect, respond)
    ).outcome == "incomplete" and s.end_reason == "disconnect"
    s = session()
    task = asyncio.create_task(s.run(silent, respond))
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert s.end_reason == "cancelled"
    d = lap_definition()
    d.max_session_seconds = 1
    s = session(d)
    assert (
        await s.run(silent, respond)
    ).outcome == "incomplete" and s.end_reason == "timeout"


def test_conflicting_answer_needs_independent_evidence():
    s = interested()
    collect(s, **VALID)

    def propose(evidence):
        return s.apply(
            event(
                s,
                "collect_information",
                answers={"tenure": {"value": 5, "confirmed": True}},
            ).model_copy(update={"evidence_id": evidence})
        )

    assert propose("turn-1").stage == "ask:tenure"
    assert propose("turn-1").stage == "ask:tenure"
    with pytest.raises(Rejected):
        act(s, "handoff")
    assert propose("turn-2").stage == "ready"
    assert act(s, "handoff").outcome == "qualified"


def test_correction_cannot_reuse_conflicting_evidence():
    s = interested()
    collect(s, **VALID)

    def correct(value: int, evidence: str) -> State:
        proposal = event(
            s,
            "collect_information",
            answers={"tenure": {"value": value, "confirmed": True, "correction": True}},
        )
        return s.apply(proposal.model_copy(update={"evidence_id": evidence}))

    assert correct(7, "turn-correction").stage == "ready"
    assert correct(5, "turn-correction").stage == "ask:tenure"
    with pytest.raises(Rejected):
        act(s, "handoff")
    assert correct(5, "turn-confirmation").stage == "ready"

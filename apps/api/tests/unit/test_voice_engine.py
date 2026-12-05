"""Deterministic native speech-to-speech transport and validation tests."""

import asyncio
import json
from collections.abc import AsyncGenerator, Callable
from contextlib import aclosing, suppress
from datetime import UTC, datetime
from time import monotonic
from typing import Literal, cast
from uuid import uuid4

import pytest

from baka_chan.agents.schemas import AgentDefinition, VersionRead
from baka_chan.api.routes.browser_transport import BrowserSocket, BrowserTransport
from baka_chan.engine.session import Collect, Event, Fact, Session, State
from baka_chan.policies.lap import lap_definition
from baka_chan.policies.prompt import (
    LAP_PROMPT_V1,
    lap_turn,
    opening_instructions,
    voice_instructions,
)
from baka_chan.policies.registry import POLICIES
from baka_chan.voice.conversation import (
    AudioRate,
    run_conversation,
)
from baka_chan.voice.empirio import (
    QWEN,
    EmpirioRealtime,
    normalize_event,
    tool_parameters,
)
from baka_chan.voice.protocol import (
    AssistantTranscript,
    AudioFrame,
    ProviderEvent,
    ResponseDone,
    ResponseStarted,
    SpeechStarted,
    SpeechStopped,
    ToolCall,
    Transcript,
    VoiceError,
)

type BrowserEvent = dict[str, object] | bytes


class FakeBrowser:
    def __init__(self) -> None:
        self.input: asyncio.Queue[dict[str, object]] = asyncio.Queue()
        self.output: asyncio.Queue[BrowserEvent] = asyncio.Queue()
        self.messages: list[BrowserEvent] = []

    async def receive(self) -> dict[str, object]:
        return await self.input.get()

    async def send_json(self, payload: dict[str, object]) -> None:
        self.messages.append(payload)
        self.output.put_nowait(payload)

    async def send_bytes(self, payload: bytes) -> None:
        self.messages.append(payload)
        self.output.put_nowait(payload)

    async def expect(self, kind: str) -> BrowserEvent:
        async with asyncio.timeout(3):
            while True:
                event = await self.output.get()
                if isinstance(event, bytes):
                    if kind == "audio":
                        return event
                elif event.get("type") == kind:
                    return event

    async def drain_playback(self) -> None:
        finished = await self.expect("output_finished")
        assert isinstance(finished, dict)
        self.input.put_nowait(
            {
                "type": "websocket.receive",
                "text": json.dumps(
                    {"type": "playback_drained", "id": finished["playback_id"]}
                ),
            }
        )

    def command(self, command: str) -> None:
        self.input.put_nowait(
            {"type": "websocket.receive", "text": json.dumps({"type": command})}
        )

    def audio(self, pcm: bytes) -> None:
        self.input.put_nowait({"type": "websocket.receive", "bytes": pcm})


class FakeProvider:
    def __init__(self) -> None:
        self.incoming: asyncio.Queue[ProviderEvent | None] = asyncio.Queue()
        self.events_closed = asyncio.Event()
        self.audio_received: list[bytes] = []
        self.results: list[tuple[str, dict[str, object]]] = []
        self.instructions_sent: list[str] = []
        self.create_requests: list[dict[str, object]] = []

    async def events(self) -> AsyncGenerator[ProviderEvent]:
        try:
            while (event := await self.incoming.get()) is not None:
                yield event
        finally:
            self.events_closed.set()

    async def audio(self, pcm: bytes) -> None:
        self.audio_received.append(pcm)

    async def result(self, call_id: str, result: dict[str, object]) -> None:
        self.results.append((call_id, result))

    async def instructions(self, text: str) -> None:
        self.instructions_sent.append(text)

    async def create_response(
        self, *, instructions: str | None = None, tool_choice: str = "auto"
    ) -> None:
        self.create_requests.append(
            {"instructions": instructions, "tool_choice": tool_choice}
        )

    def emit(self, *events: ProviderEvent) -> None:
        for event in events:
            self.incoming.put_nowait(event)


async def wait_until(predicate: Callable[[], bool], timeout: float = 3) -> None:
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(0.005)


async def start(
    definition: AgentDefinition | None = None,
    *,
    max_inference_tokens: int = 300_000,
    public_demo: bool = False,
    channel: Literal["browser", "phone"] = "browser",
) -> tuple[Session, FakeProvider, FakeBrowser, asyncio.Task[None]]:
    definition = definition or lap_definition()
    agent_id = uuid4()
    session = Session(
        "org-voice",
        VersionRead(
            agent_id=agent_id,
            version=1,
            definition=definition,
            created_at=datetime.now(UTC),
        ),
        frozenset(definition.allowed_tools),
        POLICIES,
        channel=channel,
    )
    provider, browser = FakeProvider(), FakeBrowser()
    task = asyncio.create_task(
        run_conversation(
            BrowserTransport(cast(BrowserSocket, browser)),
            session,
            definition,
            provider,
            model="qwen3-8-omni-flash-realtime",
            voice="Tina",
            connect_ms=1,
            max_inference_tokens=max_inference_tokens,
            public_demo=public_demo,
        )
    )
    await browser.expect("ready")
    await browser.expect("state")
    await wait_until(lambda: len(provider.create_requests) == 1)
    return session, provider, browser, task


async def stop(task: asyncio.Task[None]) -> None:
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


async def complete_opening(provider: FakeProvider, browser: FakeBrowser) -> None:
    provider.emit(
        ResponseStarted("opening"),
        AudioFrame("opening", b"\x10\x00"),
        ResponseDone("opening", True, {"total_tokens": 1}),
    )
    await browser.expect("output_started")
    await browser.expect("audio")
    await browser.expect("output_finished")


def collect(**values: object) -> dict[str, object]:
    return {
        "answers": {
            field: {"value": value, "confirmed": True}
            for field, value in values.items()
        }
    }


async def propose_tool(
    provider: FakeProvider,
    name: str,
    arguments: dict[str, object],
    *,
    success: bool = True,
) -> dict[str, object]:
    index = len(provider.results)
    provider.emit(
        SpeechStarted(f"item-{index}"),
        SpeechStopped(f"item-{index}"),
        ResponseStarted(f"response-{index}"),
        ToolCall(
            f"response-{index}",
            f"call-{index}",
            name,
            json.dumps(arguments),
        ),
        ResponseDone(f"response-{index}", success, {"total_tokens": 4}),
    )
    await wait_until(lambda: len(provider.results) > index)
    return provider.results[-1][1]


def test_phone_session_uses_the_configured_deadline_budget() -> None:
    from baka_chan.api.routes.voice import aangan_session

    engine, snapshot = aangan_session(
        "org-phone",
        "hinglish",
        demo=True,
        channel="phone",
        max_session_seconds=123,
    )
    assert snapshot.definition.max_session_seconds == 123
    assert engine.channel == "phone"
    assert 122 <= engine.seconds_remaining <= 123


def test_voice_prompt_keeps_stage_in_dynamic_context() -> None:
    definition = lap_definition("hi-Latn")
    instructions = voice_instructions(definition, definition.allowed_tools)
    assert "everyday Indian Hinglish" in instructions
    assert "Use the latest backend state and revision" in instructions
    assert LAP_PROMPT_V1 not in instructions
    assert "established language through interruptions" in instructions
    assert "Speak first" in opening_instructions(definition)
    assert "prefer Hindi or English" not in opening_instructions(definition)
    assert "Initial validated stage" not in instructions
    assert "Next useful question" not in instructions


def test_hinglish_prompt_uses_devanagari_and_unambiguous_terminal_rule() -> None:
    definition = lap_definition("hi-Latn")
    instructions = voice_instructions(definition, definition.allowed_tools)

    assert "use Devanagari for Hindi" in " ".join(instructions.split())
    assert "मैं बता सकती हूँ" in instructions
    assert "seventy-five lakh rupees" in instructions
    assert "पंद्रह साल" in instructions
    assert 'requires end_session(reason="declined") immediately' in instructions


def test_normalize_transcript_failure_and_provider_language() -> None:
    assert normalize_event(
        {
            "type": "conversation.item.input_audio_transcription.failed",
            "item_id": "caller",
            "language": "zh",
        }
    ) == Transcript("caller", "", True, failed=True, language="zh")


def test_tool_calls_without_response_id_are_not_dropped() -> None:
    assert normalize_event(
        {
            "type": "response.function_call_arguments.done",
            "call_id": "call-1",
            "name": "verify_customer",
            "arguments": '{"answer":true}',
        }
    ) == ToolCall("", "call-1", "verify_customer", '{"answer":true}')


def test_collect_schema_is_flat_for_realtime_tool_callers() -> None:
    schema = tool_parameters("collect_information", Collect)
    assert "$defs" not in schema
    assert schema["required"] == ["answers"]
    answers = cast(dict[str, object], schema["properties"])["answers"]
    assert isinstance(answers, dict)
    assert "additionalProperties" in answers
    assert "patternProperties" not in json.dumps(schema)


def test_normalize_event_maps_native_audio_transcripts_tools_and_usage() -> None:
    assert normalize_event(
        {"type": "input_audio_buffer.speech_started", "item_id": "item-1"}
    ) == SpeechStarted("item-1")
    assert normalize_event(
        {"type": "input_audio_buffer.speech_stopped", "item_id": "item-1"}
    ) == SpeechStopped("item-1")
    assert normalize_event(
        {
            "type": "conversation.item.input_audio_transcription.completed",
            "item_id": "item-1",
            "transcript": "Haan, speaking.",
        }
    ) == Transcript("item-1", "Haan, speaking.", True)
    assert normalize_event(
        {"type": "response.created", "response": {"id": "r1"}}
    ) == ResponseStarted("r1")
    assert normalize_event(
        {
            "type": "response.audio.delta",
            "response_id": "r1",
            "delta": "AQA=",
        }
    ) == AudioFrame("r1", b"\x01\x00")
    assert normalize_event(
        {
            "type": "response.audio_transcript.done",
            "response_id": "r1",
            "transcript": "Namaste.",
        }
    ) == AssistantTranscript("r1", "Namaste.")
    assert normalize_event(
        {
            "type": "response.function_call_arguments.done",
            "response_id": "r1",
            "call_id": "call-1",
            "name": "verify_customer",
            "arguments": '{"answer":true}',
        }
    ) == ToolCall("r1", "call-1", "verify_customer", '{"answer":true}')
    assert normalize_event(
        {
            "type": "response.done",
            "response": {
                "id": "r1",
                "status": "completed",
                "usage": {
                    "total_tokens": 12,
                    "input_tokens": 7,
                    "output_tokens": 5,
                },
            },
        }
    ) == ResponseDone(
        "r1", True, {"total_tokens": 12, "input_tokens": 7, "output_tokens": 5}
    )
    assert (
        normalize_event(
            {
                "type": "response.text.delta",
                "response_id": "r1",
                "delta": "Approved",
            }
        )
        is None
    )


class Wire:
    def __init__(self, *incoming: dict[str, object]) -> None:
        self.incoming = list(incoming)
        self.requests: list[dict[str, object]] = []

    async def send(self, message: str) -> None:
        self.requests.append(json.loads(message))

    async def recv(self) -> str:
        return json.dumps(self.incoming.pop(0))


SESSION = {
    "model": "qwen3-8-omni-flash-realtime",
    "input_audio_format": "pcm16",
    "output_audio_format": "pcm24",
    "modalities": ["text", "audio"],
    "voice": "Tina",
    "turn_detection": {
        "type": "server_vad",
        "create_response": True,
        "silence_duration_ms": 600,
    },
}


@pytest.mark.asyncio
async def test_provider_enables_automatic_native_responses_and_function_outputs() -> (
    None
):
    wire = Wire(
        {"type": "session.created", "session": SESSION},
        {"type": "session.updated", "session": SESSION},
    )
    realtime = EmpirioRealtime(wire, QWEN)
    await realtime.initialize("native system instructions", [], "hi-Latn", "Tina")
    session = wire.requests[0]["session"]
    assert isinstance(session, dict)
    detection = session["turn_detection"]
    assert isinstance(detection, dict)
    assert detection == {
        "type": "server_vad",
        "create_response": True,
        "silence_duration_ms": 600,
    }
    assert session["input_audio_transcription"] == {"model": QWEN.transcription}

    await realtime.create_response(instructions="Speak first.", tool_choice="none")
    assert wire.requests[-1] == {
        "type": "response.create",
        "response": {
            "modalities": ["text", "audio"],
            "tool_choice": "none",
            "instructions": "Speak first.",
        },
    }
    await realtime.result("call-1", {"accepted": True})
    assert wire.requests[-1] == {
        "type": "conversation.item.create",
        "item": {
            "type": "function_call_output",
            "call_id": "call-1",
            "output": '{"accepted":true}',
        },
    }
    await realtime.create_response()
    assert wire.requests[-1] == {
        "type": "response.create",
        "response": {"modalities": ["text", "audio"], "tool_choice": "auto"},
    }
    assert cast(dict[str, object], wire.requests[-2]["item"])["call_id"] == "call-1"


@pytest.mark.asyncio
async def test_completed_provider_output_recovers_a_tool_with_its_response_id() -> None:
    realtime = EmpirioRealtime(
        Wire(
            {
                "type": "response.done",
                "response": {
                    "id": "reply",
                    "status": "completed",
                    "output": [
                        {
                            "type": "function_call",
                            "status": "completed",
                            "call_id": "verify",
                            "name": "verify_customer",
                            "arguments": '{"answer":true}',
                        }
                    ],
                },
            }
        ),
        QWEN,
    )
    async with aclosing(realtime.events()) as events:
        assert await anext(events) == ToolCall(
            "reply", "verify", "verify_customer", '{"answer":true}'
        )
        done = await anext(events)
        assert isinstance(done, ResponseDone)
        assert done.id == "reply" and done.success


@pytest.mark.asyncio
async def test_provider_refuses_disabled_automatic_responses_and_bad_audio() -> None:
    disabled = {
        **SESSION,
        "turn_detection": {"type": "server_vad", "create_response": False},
    }
    wire = Wire(
        {"type": "session.created", "session": disabled},
        {"type": "session.updated", "session": disabled},
    )
    with pytest.raises(VoiceError, match="native audio settings"):
        await EmpirioRealtime(wire, QWEN).initialize("context", [], "en", "Tina")

    bad = {**SESSION, "input_audio_format": "opus"}
    bad_wire = Wire({"type": "session.created", "session": bad})
    with pytest.raises(VoiceError, match="incompatible audio"):
        await EmpirioRealtime(bad_wire, QWEN).initialize("context", [], "en", "Tina")
    assert bad_wire.requests == []


@pytest.mark.asyncio
async def test_native_audio_streams_before_the_assistant_transcript() -> None:
    _, provider, browser, task = await start(lap_definition("hi-Latn"))
    try:
        opening = provider.create_requests[0]
        assert opening["tool_choice"] == "none"
        assert "Speak first" in str(opening["instructions"])

        provider.emit(
            ResponseStarted("opening"),
            AudioFrame("opening", b"\x01\x00"),
        )
        await browser.expect("output_started")
        await browser.expect("audio")
        assert not any(
            event.get("type") == "transcript"
            for event in browser.messages
            if isinstance(event, dict)
        )
        provider.emit(
            AssistantTranscript("opening", "Namaste, main Asha hoon."),
            ResponseDone("opening", True, {"total_tokens": 2}),
        )
        transcript = cast(dict[str, object], await browser.expect("transcript"))
        assert transcript["role"] == "assistant"
        await browser.expect("output_finished")
    finally:
        await stop(task)


@pytest.mark.asyncio
@pytest.mark.parametrize("transcript", [None, "请稍等"])
async def test_native_tool_call_is_validated_without_relying_on_asr(
    transcript: str | None,
) -> None:
    engine, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("item-1"),
            SpeechStopped("item-1"),
        )
        if transcript is not None:
            provider.emit(Transcript("item-1", transcript, True))
        provider.emit(
            ResponseStarted("r1"),
            ToolCall(
                "r1",
                "call-1",
                "verify_customer",
                '{"answer":true}',
            ),
            ResponseDone("r1", True, {"total_tokens": 4}),
        )
        await wait_until(lambda: len(provider.results) == 1)
        call_id, result = provider.results[0]
        assert call_id == "call-1"
        assert result["accepted"] is True
        assert result["stage"] == "offer"
        assert engine.state.stage == "offer"
        await wait_until(lambda: len(provider.create_requests) == 2)
        assert provider.create_requests[1]["tool_choice"] == "auto"
        tool_event = cast(dict[str, object], await browser.expect("tool"))
        assert tool_event["name"] == "verify_customer"
        assert tool_event["accepted"] is True
        assert provider.instructions_sent == []
        provider.emit(
            ResponseStarted("continuation"),
            ToolCall("continuation", "premature", "offer_response", '{"answer":true}'),
            ResponseDone("continuation", True, {"total_tokens": 2}),
        )
        await wait_until(lambda: len(provider.results) == 2)
        assert provider.results[-1][1]["code"] == "wrong_question"
        assert engine.state.stage == "offer"
        await wait_until(lambda: len(provider.create_requests) == 3)
        assert provider.create_requests[-1]["tool_choice"] == "none"
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_asr_alone_does_not_authorize_identity_tool() -> None:
    engine, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        provider.emit(
            Transcript("item-1", "Yes, speaking.", True),
            ResponseStarted("r1"),
            ToolCall("r1", "call-1", "verify_customer", '{"answer":true}'),
            AudioFrame("r1", b"\x08\x00"),
            ResponseDone("r1", True, {"total_tokens": 4}),
        )
        await wait_until(lambda: len(provider.results) == 1)
        assert provider.results[-1][1]["code"] == "no_completed_turn"
        assert engine.state.stage == "identify"
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_wrong_tool_selection_can_be_repaired_on_the_same_offer_turn() -> None:
    engine, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("identity"),
            SpeechStopped("identity"),
            ResponseStarted("verify"),
            ToolCall("verify", "verify-call", "verify_customer", '{"answer":true}'),
            ResponseDone("verify", True, {"total_tokens": 2}),
        )
        await wait_until(lambda: len(provider.create_requests) == 2)
        provider.emit(
            ResponseStarted("offer"),
            AudioFrame("offer", b"\x01\x00"),
            ResponseDone("offer", True, {"total_tokens": 2}),
        )
        await browser.drain_playback()
        provider.emit(
            SpeechStarted("interest"),
            SpeechStopped("interest"),
            ResponseStarted("collection"),
            ToolCall(
                "collection",
                "collect-call",
                "collect_information",
                json.dumps(collect(property_type="residential")),
            ),
            ResponseDone("collection", True, {"total_tokens": 2}),
        )
        await wait_until(lambda: len(provider.create_requests) == 3)
        assert provider.results[-1][1]["required_tool"] == "offer_response"
        assert engine.state.stage == "offer"
        assert provider.create_requests[-1]["tool_choice"] == "auto"
        assert "Never infer consent" in str(
            provider.create_requests[-1]["instructions"]
        )

        provider.emit(
            ResponseStarted("repair"),
            ToolCall("repair", "interest-call", "offer_response", '{"answer":true}'),
            ResponseDone("repair", True, {"total_tokens": 2}),
        )
        await wait_until(lambda: len(provider.create_requests) == 4)
        assert provider.results[-1][1]["accepted"] is True
        assert engine.state.stage == "ask:property_type"
        assert engine.state.facts == {}
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_tool_call_without_response_id_uses_the_active_response() -> None:
    engine, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("item-1"),
            SpeechStopped("item-1"),
            ResponseStarted("r1"),
            ToolCall("", "call-1", "verify_customer", '{"answer":true}'),
            ResponseDone("r1", True, {"total_tokens": 4}),
        )
        await wait_until(lambda: len(provider.results) == 1)
        assert provider.results[0][0] == "call-1"
        assert provider.results[0][1]["accepted"] is True
        assert engine.state.stage == "offer"
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_partial_field_repair_keeps_valid_facts_and_fixes_only_the_failure() -> (
    None
):
    engine, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        assert (await propose_tool(provider, "verify_customer", {"answer": True}))[
            "accepted"
        ]
        assert (await propose_tool(provider, "offer_response", {"answer": True}))[
            "accepted"
        ]
        results = len(provider.results)
        continuations = len(provider.create_requests)
        provider.emit(
            SpeechStarted("collector"),
            SpeechStopped("collector"),
            ResponseStarted("collect-response"),
            ToolCall(
                "collect-response",
                "partial-call",
                "collect_information",
                json.dumps(
                    {
                        "answers": {
                            "property_type": {
                                "value": "Flat",
                                "confirmed": True,
                            },
                            "market_value": {
                                "value": "about fifty lakh",
                                "confirmed": True,
                            },
                        }
                    }
                ),
            ),
            ResponseDone("collect-response", True, {"total_tokens": 4}),
        )
        await wait_until(lambda: len(provider.results) > results)
        _, result = provider.results[-1]
        assert result["accepted"] is True
        assert result["category"] == "technical"
        issues = cast(list[dict[str, object]], result["issues"])
        assert [(issue["field"], issue["code"]) for issue in issues] == [
            ("market_value", "invalid_type")
        ]
        assert issues[0]["expected"] == "a whole number"
        assert result["confirmed"] == {"property_type": "residential"}
        assert "market_value" not in engine.state.facts
        assert engine.state.stage == "ask:ownership"
        await wait_until(lambda: len(provider.create_requests) > continuations)
        assert provider.create_requests[-1]["tool_choice"] == "auto"
        assert "repair" in str(provider.create_requests[-1]["instructions"])

        provider.emit(
            ResponseStarted("repair"),
            ToolCall(
                "repair",
                "call-2",
                "collect_information",
                json.dumps(collect(market_value="1.5 crore")),
            ),
            ResponseDone("repair", True, {"total_tokens": 4}),
        )
        await wait_until(lambda: len(provider.results) > results + 1)
        _, repaired = provider.results[-1]
        assert repaired["accepted"] is True
        assert "issues" not in repaired
        assert engine.state.facts["market_value"].value == 15_000_000
        assert engine.state.facts["property_type"].value == "residential"
        assert engine.state.stage == "ask:ownership"
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_conflicting_fact_is_clarified_without_repeating_accepted_fields() -> (
    None
):
    engine, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        assert (await propose_tool(provider, "verify_customer", {"answer": True}))[
            "accepted"
        ]
        assert (await propose_tool(provider, "offer_response", {"answer": True}))[
            "accepted"
        ]

        first = await propose_tool(
            provider,
            "collect_information",
            collect(property_type="residential", ownership="sole"),
        )
        assert cast(dict[str, object], first["confirmed"])["ownership"] == "sole"
        continuations = len(provider.create_requests)
        conflict = await propose_tool(
            provider, "collect_information", collect(ownership="joint")
        )
        assert conflict["accepted"] is True
        assert conflict["category"] == "clarification"
        assert conflict["unconfirmed"] == ["ownership"]
        assert (
            cast(dict[str, object], conflict["confirmed"])["property_type"]
            == "residential"
        )
        assert engine.state.facts["ownership"].confirmed is False
        assert [(issue.field, issue.code) for issue in engine.state.issues] == [
            ("ownership", "conflict")
        ]
        await wait_until(lambda: len(provider.create_requests) > continuations)
        assert provider.create_requests[-1]["tool_choice"] == "none"
        assert "ownership" in str(provider.create_requests[-1]["instructions"])
    finally:
        await stop(task)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("arguments", "error"),
    [
        ('{"answer":"private-input"}', "answer (bool_type)"),
        (
            '{"answer":true,"private-field":"private-input"}',
            "arguments (extra_forbidden)",
        ),
        ("[]", "valid JSON object"),
    ],
)
async def test_invalid_tool_arguments_are_rejected_without_claiming_success(
    arguments: str,
    error: str,
) -> None:
    engine, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("item-1"),
            SpeechStopped("item-1"),
            ResponseStarted("r1"),
            ToolCall("r1", "call-1", "verify_customer", arguments),
            ResponseDone("r1", True, {"total_tokens": 4}),
        )
        await wait_until(lambda: len(provider.results) == 1)
        _, result = provider.results[0]
        assert result["accepted"] is False
        assert result["code"] == "invalid_proposal"
        assert engine.state.stage == "identify"
        tool_event = cast(dict[str, object], await browser.expect("tool"))
        assert tool_event["accepted"] is False
        assert result["confirmed"] == {}
        message = str(result["message"])
        assert error in message
        assert "private-input" not in message
        assert "private-field" not in message
        await wait_until(lambda: len(provider.create_requests) == 2)
        assert provider.create_requests[-1]["tool_choice"] == "auto"
        assert "tool results" in str(provider.create_requests[-1]["instructions"])
        provider.emit(
            ResponseStarted("repair"),
            ToolCall("repair", "call-2", "verify_customer", arguments),
            ResponseDone("repair", True, {"total_tokens": 4}),
        )
        await wait_until(lambda: len(provider.create_requests) == 3)
        assert provider.create_requests[-1]["tool_choice"] == "none"
        assert engine.state.stage == "identify"
        assert engine.state.revision == 0
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_barge_in_drops_stale_audio() -> None:
    engine, provider, browser, task = await start()
    try:
        provider.emit(
            ResponseStarted("opening"),
            AudioFrame("opening", bytes(4800)),
        )
        await browser.expect("output_started")
        await browser.expect("audio")
        provider.emit(SpeechStarted("item-1"))
        await browser.expect("speech_started")
        await browser.expect("output_finished")
        provider.emit(
            AudioFrame("opening", b"\x02\x00"),
            ResponseDone("opening", True, {"total_tokens": 2}),
        )
        assert b"\x02\x00" not in browser.messages

        provider.emit(
            SpeechStopped("item-1"),
            ResponseStarted("r2"),
            AudioFrame("r2", b"\x03\x00"),
            ResponseDone("r2", True, {"total_tokens": 3}),
        )
        await browser.expect("output_started")
        await browser.expect("audio")
        await browser.expect("output_finished")
        assert engine.state.stage == "identify"

        provider.emit(
            ResponseStarted("r3"),
            AudioFrame("r3", b"\x04\x00"),
        )
        browser.command("interrupt")
        await browser.expect("interrupted")
        provider.emit(
            AudioFrame("r3", b"\x09\x00"),
            ResponseDone("r3", False, {}),
        )
        assert b"\x09\x00" not in browser.messages
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_customer_transcript_cannot_end_the_session_without_a_tool() -> None:
    engine, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("item-1"),
            SpeechStopped("item-1"),
            ResponseStarted("r1"),
            AudioFrame("r1", b"\x05\x00"),
            ResponseDone("r1", True, {"total_tokens": 4}),
        )
        await browser.expect("output_finished")
        provider.emit(Transcript("item-1", "I am not interested.", True))
        await browser.expect("transcript")
        assert len(provider.create_requests) == 1
        assert provider.results == []
        assert engine.state.outcome is None
        assert engine.end_reason is None
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_old_turn_transcript_cannot_change_state_after_next_turn_starts() -> None:
    engine, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("item-1"),
            SpeechStopped("item-1"),
            ResponseStarted("r1"),
            AudioFrame("r1", b"\x04\x00"),
            ResponseDone("r1", True, {"total_tokens": 2}),
        )
        await browser.expect("output_finished")
        provider.emit(SpeechStarted("item-2"))
        await browser.expect("speech_started")
        provider.emit(Transcript("item-1", "I am not interested.", True))
        await browser.expect("transcript")
        assert engine.end_reason is None
        assert engine.state.outcome is None
        assert len(provider.create_requests) == 1
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_native_audio_without_a_started_event_is_still_delivered() -> None:
    _, provider, browser, task = await start()
    try:
        provider.emit(AudioFrame("opening", b"\x06\x00"))
        await browser.expect("output_started")
        await browser.expect("audio")
        provider.emit(ResponseDone("opening", True, {"total_tokens": 1}))
        await browser.expect("output_finished")
    finally:
        await stop(task)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "closing", ["normal", "tool_only", "manual", "empty", "empty_caller_reply"]
)
async def test_end_session_tool_is_validated_and_goodbye_audio_finishes(
    closing: str,
) -> None:
    engine, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("item-1"),
            SpeechStopped("item-1"),
            Transcript("caller", "Actually, I'll leave it there. Thanks.", True),
        )
        if closing == "empty_caller_reply":
            provider.emit(
                ResponseStarted("empty-caller-reply"),
                ResponseDone("empty-caller-reply", True, {"total_tokens": 1}),
            )
            await wait_until(lambda: len(provider.create_requests) == 2)
            assert provider.create_requests[-1]["tool_choice"] == "auto"
        provider.emit(
            ResponseStarted("r1"),
            ToolCall("r1", "decline", "end_session", '{"reason":"declined"}'),
            *((AudioFrame("r1", b"\x7f\x00"),) if closing == "normal" else ()),
            ResponseDone("r1", True, {"total_tokens": 4}),
        )
        await wait_until(lambda: engine.state.outcome == "declined")
        assert engine.end_reason == "policy"

        if closing == "manual":
            browser.command("end")
            assert isinstance(await browser.expect("ended"), dict)
            await asyncio.wait_for(task, 3)
            assert engine.state.outcome == "declined"
            return

        if closing in {"normal", "empty_caller_reply"}:
            requests = 3 if closing == "empty_caller_reply" else 2
            # A tool-turn goodbye is speculative. Only the validated closing
            # is audible, and it streams without waiting for response.done.
            await wait_until(lambda: len(provider.create_requests) == requests)
            assert provider.create_requests[-1]["tool_choice"] == "none"
            provider.emit(
                ResponseStarted("closing"), AudioFrame("closing", b"\x06\x00")
            )
            assert await browser.expect("audio") == b"\x06\x00"
            provider.emit(AudioFrame("closing", b"\x07\x00"))
            assert await browser.expect("audio") == b"\x07\x00"
            provider.emit(ResponseDone("closing", True, {"total_tokens": 2}))
            finished = await browser.expect("output_finished")
            assert isinstance(finished, dict)
            assert finished["playback_id"] == 2
            assert len(provider.create_requests) == requests
            for control in (
                {"type": "playback_drained", "id": 1},
                {"type": "ping", "id": 42},
            ):
                browser.input.put_nowait(
                    {"type": "websocket.receive", "text": json.dumps(control)}
                )
            assert await browser.expect("pong") == {"type": "pong", "id": 42}
            assert not task.done()
            browser.input.put_nowait(
                {
                    "type": "websocket.receive",
                    "text": json.dumps(
                        {"type": "playback_drained", "id": finished["playback_id"]}
                    ),
                }
            )
            ended = await browser.expect("ended")
            assert ended == {
                "type": "ended",
                "reason": "policy",
                "outcome": "declined",
            }
            await asyncio.wait_for(task, 3)
            return

        # No audio arrived with the terminal tool response, so exactly one
        # goodbye continuation is requested.
        await wait_until(lambda: len(provider.create_requests) == 2)
        assert provider.create_requests[1]["tool_choice"] == "none"

        if closing == "empty":
            provider.emit(
                ResponseStarted("closing"),
                ResponseDone("closing", True, {"total_tokens": 1}),
            )
            notice = await browser.expect("notice")
            assert isinstance(notice, dict)
            assert notice["code"] == "closing_audio_unconfirmed"
            await browser.expect("ended")
            await asyncio.wait_for(task, 3)
            assert len(provider.create_requests) == 2
            assert engine.state.outcome == "declined"
            return

        provider.emit(
            ResponseStarted("closing"),
            AudioFrame("closing", b"\x06\x00"),
            ResponseDone("closing", True, {"total_tokens": 2}),
        )
        assert await browser.expect("audio") == b"\x06\x00"
        finished = await browser.expect("output_finished")
        assert isinstance(finished, dict)
        assert not task.done()
        # Receipt 1 belonged to the opening. A subsequent ping proves the
        # receiver consumed it while the current closing stayed open.
        assert finished["playback_id"] == 2
        for control in (
            {"type": "playback_drained", "id": 1},
            {"type": "ping", "id": 42},
        ):
            browser.input.put_nowait(
                {"type": "websocket.receive", "text": json.dumps(control)}
            )
        assert await browser.expect("pong") == {"type": "pong", "id": 42}
        assert not task.done()
        browser.input.put_nowait(
            {
                "type": "websocket.receive",
                "text": json.dumps(
                    {"type": "playback_drained", "id": finished["playback_id"]}
                ),
            }
        )
        ended = await browser.expect("ended")
        assert ended == {
            "type": "ended",
            "reason": "policy",
            "outcome": "declined",
        }
        await asyncio.wait_for(task, 3)
    finally:
        if not task.done():
            await stop(task)


@pytest.mark.asyncio
async def test_missing_reply_audio_is_reported_as_delivery_failure_not_silence() -> (
    None
):
    engine, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        for index in range(3):
            provider.emit(
                ResponseStarted(f"empty-{index}"),
                ResponseDone(f"empty-{index}", True, {"total_tokens": 1}),
            )
            if index < 2:
                await wait_until(lambda: len(provider.create_requests) == index + 2)
        notice = cast(dict[str, object], await browser.expect("notice"))
        assert notice["code"] == "audio_unavailable"
        ended = await browser.expect("ended")
        assert ended == {
            "type": "ended",
            "reason": "failure",
            "outcome": "incomplete",
        }
        await asyncio.wait_for(task, 3)
        assert engine.end_reason == "failure"
    finally:
        if not task.done():
            await stop(task)


@pytest.mark.asyncio
async def test_inference_limit_ends_the_session_once() -> None:
    engine, provider, browser, task = await start(max_inference_tokens=5)
    try:
        provider.emit(
            ResponseStarted("opening"),
            AudioFrame("opening", bytes(24_000)),
            ResponseDone("opening", True, {"total_tokens": 5}),
        )
        ended = await browser.expect("ended")
        assert any(
            isinstance(event, dict) and event.get("phase") == "usage_limit"
            for event in browser.messages
        )
        assert (
            sum(len(event) for event in browser.messages if isinstance(event, bytes))
            == 24_000
        )
        assert (
            cast(dict[str, object], browser.messages[-2])["type"] == "output_finished"
        )
        assert ended == {
            "type": "ended",
            "reason": "usage_limit",
            "outcome": "incomplete",
        }
        await asyncio.wait_for(task, 3)
        assert engine.end_reason == "limit"
    finally:
        if not task.done():
            await stop(task)


@pytest.mark.asyncio
async def test_microphone_rate_is_checked_before_provider_forwarding() -> None:
    _, provider, browser, task = await start()
    try:
        for _ in range(11):
            browser.audio(bytes(6400))
        with pytest.raises(VoiceError, match="streaming rate"):
            await task
        assert len(provider.audio_received) == 10
    finally:
        if not task.done():
            await stop(task)


def test_lap_turn_remains_available_to_the_text_adapter() -> None:
    assert "75 लाख" in lap_turn(State(stage="offer"), "hi", "रीना")


@pytest.mark.asyncio
@pytest.mark.parametrize("public_demo", [False, True])
async def test_rejected_tools_recover_and_qualification_uses_only_confirmed_facts(
    public_demo: bool,
) -> None:
    engine, provider, browser, task = await start(public_demo=public_demo)
    step = 0

    async def propose(
        text: str, tool: str, arguments: dict[str, object], *, cancelled: bool = False
    ) -> dict[str, object]:
        nonlocal step
        step += 1
        item, response, call = f"item-{step}", f"response-{step}", f"call-{step}"
        continuations = len(provider.create_requests)
        provider.emit(
            SpeechStarted(item),
            SpeechStopped(item),
            Transcript(item, text, True),
            ResponseStarted(response),
            ToolCall(response, call, tool, json.dumps(arguments)),
            *(
                (ToolCall(response, "early-handoff", "handoff", "{}"),)
                if public_demo and text == "Ten years."
                else ()
            ),
            ResponseDone(response, not cancelled, {"total_tokens": 4}),
        )
        await wait_until(lambda: len(provider.create_requests) > continuations)
        if public_demo and text == "Ten years.":
            assert provider.results[-1][0] == "early-handoff"
            assert provider.results[-1][1]["code"] == "wrong_question"
            assert provider.results[-2][0] == call
            return provider.results[-2][1]
        assert provider.results[-1][0] == call
        return provider.results[-1][1]

    try:
        await complete_opening(provider, browser)
        blocked = await propose(
            "It’s a flat.", "collect_information", collect(property_type="residential")
        )
        assert (blocked["code"], blocked["stage"]) == ("policy_rejected", "identify")
        assert blocked["message"] == "Confirm identity first"
        assert provider.create_requests[-1]["tool_choice"] == "none"
        assert (
            await propose(
                "Yes, this is Demo Customer.", "verify_customer", {"answer": True}
            )
        )["stage"] == "offer"
        assert (await propose("Haan bataiye.", "offer_response", {"answer": True}))[
            "stage"
        ] == "ask:property_type"
        blocked = await propose("Please transfer me.", "handoff", {})
        assert (blocked["code"], blocked["stage"]) == (
            "policy_rejected",
            "ask:property_type",
        )
        assert provider.create_requests[-1]["tool_choice"] == "none"
        tentative = await propose(
            "Maybe it’s a flat.",
            "collect_information",
            {
                "answers": {
                    "property_type": {"value": "residential", "confirmed": False}
                }
            },
        )
        assert tentative["unconfirmed"] == ["property_type"]
        assert tentative["confirmed"] == {}
        assert engine.state.stage == "ask:property_type"
        facts = await propose(
            "It's a flat, jointly owned. Mere paas original papers hain.",
            "collect_information",
            collect(
                property_type="residential", ownership="joint", original_documents=True
            ),
        )
        assert facts["confirmed"] == {
            "property_type": "residential",
            "ownership": "joint",
            "original_documents": True,
        }
        assert facts["stage"] == "ask:loan_amount"
        assert "loan_amount" in cast(list[str], facts["missing"])
        assert provider.create_requests[-1]["instructions"] is None
        assert (
            await propose(
                "I need eighty lakh.",
                "collect_information",
                collect(loan_amount=8_000_000),
            )
        )["stage"] == "confirm_cap"
        assert (
            await propose("Haan, 75 lakh chalega.", "accept_cap", {"answer": True})
        )["stage"] == "ask:occupation"
        assert (
            await propose(
                "I’m salaried and paid by bank transfer.",
                "collect_information",
                collect(occupation="salaried", income_mode="bank"),
                cancelled=True,
            )
        )["stage"] == "ask:market_value"
        assert provider.create_requests[-1]["tool_choice"] == "none"
        instructions = str(provider.create_requests[-1]["instructions"])
        assert "ask:market_value" in instructions
        assert '"loan_amount": 7500000' in instructions
        assert '"income_mode": "bank"' in instructions
        accepted_calls = len(provider.results)
        provider.emit(
            ResponseStarted("recovered"),
            AudioFrame("recovered", b"\x42\x00"),
            ResponseDone("recovered", True, {"total_tokens": 2}),
        )
        assert await browser.expect("audio") == b"\x42\x00"
        await browser.expect("output_finished")
        assert len(provider.results) == accepted_calls
        assert (
            await propose(
                "The property is worth two crore.",
                "collect_information",
                collect(market_value=20_000_000),
            )
        )["stage"] == "ask:tenure"
        ready = await propose("Ten years.", "collect_information", collect(tenure=10))
        assert ready["stage"] == "ready"
        assert engine.state.outcome is None
        if public_demo:
            invitation = provider.create_requests[-1]
            assert invitation["tool_choice"] == "none"
            assert "Invite one final loan question" in str(invitation["instructions"])
            provider.emit(
                ResponseStarted("final-questions"),
                AudioFrame("final-questions", b"\x44\x00"),
                ResponseDone("final-questions", True, {"total_tokens": 2}),
            )
            assert await browser.expect("audio") == b"\x44\x00"
            await browser.drain_playback()
            assert engine.state.outcome is None
            provider.emit(
                SpeechStarted("no-more-questions"),
                SpeechStopped("no-more-questions"),
                Transcript(
                    "no-more-questions", "No more questions, please proceed.", True
                ),
            )

        continuations = len(provider.create_requests)
        provider.emit(
            ResponseStarted("handoff"),
            ToolCall("handoff", "handoff-call", "handoff", "{}"),
            ResponseDone("handoff", True, {"total_tokens": 4}),
        )
        await wait_until(lambda: len(provider.create_requests) > continuations)
        call_id, qualified = provider.results[-1]
        assert call_id == "handoff-call"
        assert qualified["missing"] == []
        assert qualified["outcome"] == "qualified"
        assert engine.state.outcome == "qualified"
        assert provider.create_requests[-1]["tool_choice"] == "none"
        provider.emit(
            ResponseStarted("goodbye"),
            AudioFrame("goodbye", b"\x43\x00"),
            ResponseDone("goodbye", True, {"total_tokens": 2}),
        )
        assert await browser.expect("audio") == b"\x43\x00"
        await browser.drain_playback()
        assert await browser.expect("ended") == {
            "type": "ended",
            "reason": "policy",
            "outcome": "qualified",
        }
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_demo_expiry_warns_and_drains_farewell(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from baka_chan.voice import conversation

    # Keep the same deadline ordering without waiting for a 30-minute demo.
    monkeypatch.setattr(conversation, "DEMO_WARNING_SECONDS", 299.95)
    monkeypatch.setattr(conversation, "DEMO_FAREWELL_SECONDS", 299.85)
    engine, provider, browser, task = await start(public_demo=True)
    try:
        await complete_opening(provider, browser)
        warning = await browser.expect("notice")
        assert isinstance(warning, dict) and warning["code"] == "demo_time_remaining"
        ending = await browser.expect("notice")
        assert isinstance(ending, dict) and ending["code"] == "demo_ending"
        await wait_until(lambda: len(provider.create_requests) == 2)
        assert "free demo session is ending" in str(
            provider.create_requests[-1]["instructions"]
        )
        pcm = b"\x06\x00" * 2400
        provider.emit(ResponseStarted("farewell"), AudioFrame("farewell", pcm))
        assert await browser.expect("audio") == pcm
        assert not task.done()
        provider.emit(ResponseDone("farewell", True, {"total_tokens": 2}))
        ended = await browser.expect("ended")
        assert isinstance(ended, dict) and ended["reason"] == "timeout"
        await task
        assert engine.end_reason == "timeout"
    finally:
        if not task.done():
            await stop(task)


@pytest.mark.asyncio
async def test_phone_deadline_requests_farewell_and_waits_for_playback_receipt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from baka_chan.voice import conversation

    monkeypatch.setattr(conversation, "DEMO_WARNING_SECONDS", 299.9)
    monkeypatch.setattr(conversation, "DEMO_FAREWELL_SECONDS", 299.8)
    engine, provider, browser, task = await start(channel="phone")
    try:
        await complete_opening(provider, browser)
        warning = await browser.expect("notice")
        assert isinstance(warning, dict) and warning["code"] == "demo_time_remaining"
        ending = await browser.expect("notice")
        assert isinstance(ending, dict) and ending["code"] == "demo_ending"
        await wait_until(lambda: len(provider.create_requests) == 2)
        assert "call time is almost over" in str(
            provider.create_requests[-1]["instructions"]
        )
        assert engine.end_reason == "timeout"
        provider.emit(
            ResponseStarted("farewell"),
            AudioFrame("farewell", b"\x06\x00" * 2400),
        )
        assert await browser.expect("audio")
        provider.emit(ResponseDone("farewell", True, {"total_tokens": 2}))
        finished = await browser.expect("output_finished")
        assert isinstance(finished, dict) and finished["playback_id"] == 2
        assert not task.done()
        browser.input.put_nowait(
            {
                "type": "websocket.receive",
                "text": json.dumps(
                    {"type": "playback_drained", "id": finished["playback_id"]}
                ),
            }
        )
        ended = await browser.expect("ended")
        assert isinstance(ended, dict) and ended["reason"] == "timeout"
        await asyncio.wait_for(task, 3)
    finally:
        if not task.done():
            await stop(task)


@pytest.mark.asyncio
async def test_phone_farewell_without_receipt_is_bounded_and_unconfirmed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from baka_chan.voice import conversation

    monkeypatch.setattr(conversation, "DEMO_WARNING_SECONDS", 299.9)
    monkeypatch.setattr(conversation, "DEMO_FAREWELL_SECONDS", 299.8)
    monkeypatch.setattr(conversation, "FAREWELL_ACK_GRACE_SECONDS", 0.05)
    _, provider, browser, task = await start(channel="phone")
    try:
        await complete_opening(provider, browser)
        await browser.expect("notice")
        await browser.expect("notice")
        await wait_until(lambda: len(provider.create_requests) == 2)
        provider.emit(
            ResponseStarted("farewell"),
            AudioFrame("farewell", b"\x06\x00" * 2400),
            ResponseDone("farewell", True, {"total_tokens": 2}),
        )
        assert await browser.expect("audio")
        notice = await browser.expect("notice")
        assert isinstance(notice, dict)
        assert notice["code"] == "closing_audio_unconfirmed"
        ended = await browser.expect("ended")
        assert isinstance(ended, dict) and ended["reason"] == "timeout"
        await asyncio.wait_for(task, 3)
    finally:
        if not task.done():
            await stop(task)


@pytest.mark.asyncio
@pytest.mark.parametrize("disconnect", [True, False])
async def test_provider_failures_are_distinct_from_session_expiry(
    disconnect: bool,
) -> None:
    _, provider, browser, task = await start()
    await complete_opening(provider, browser)
    if disconnect:
        provider.incoming.put_nowait(None)
    else:
        provider.emit(ResponseDone("failed", False, {}, failed=True))
    with pytest.raises(VoiceError) as error:
        await asyncio.wait_for(task, 3)
    assert error.value.code == (
        "provider_disconnected" if disconnect else "provider_response_failed"
    )


@pytest.mark.asyncio
async def test_tool_from_interrupted_turn_is_rejected() -> None:
    engine, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("old"),
            SpeechStopped("old"),
            ResponseStarted("old-response"),
            SpeechStarted("new"),
            SpeechStopped("new"),
            ToolCall("old-response", "old-call", "verify_customer", '{"answer":true}'),
            ResponseDone("old-response", True, {"total_tokens": 2}),
        )
        await wait_until(lambda: len(provider.results) == 1)
        assert provider.results[0][0] == "old-call"
        assert provider.results[0][1]["code"] == "stale_turn"
        assert engine.state.stage == "identify"

        provider.emit(
            Transcript("new", "Yes, that's me.", True),
            ResponseStarted("new-response"),
            ToolCall("new-response", "new-call", "verify_customer", '{"answer":true}'),
            ResponseDone("new-response", True, {"total_tokens": 2}),
        )
        await wait_until(lambda: len(provider.create_requests) == 2)
        assert provider.results[-1][0] == "new-call"
        assert provider.results[-1][1]["stage"] == "offer"
    finally:
        await stop(task)


def test_audio_rate_accepts_thirty_minutes_with_drift_and_bunched_frames() -> None:
    rate = AudioRate(0)
    for frame in range(92_000):
        # 2% fast clock; batches arrive together after a 600 ms scheduling stall.
        captured = frame * 0.02 / 1.02
        now = int(captured / 0.6) * 0.6 + 0.6
        assert rate.consume(640, now)

    flood = AudioRate(0)
    assert not all(flood.consume(640, frame * 0.015) for frame in range(1000))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("language", "hint"), [("en", "en"), ("hi", "hi"), ("hi-Latn", None)]
)
async def test_transcription_hints_keep_mixed_speech_in_auto_mode(
    language: str, hint: str | None
) -> None:
    wire = Wire(
        {"type": "session.created", "session": SESSION},
        {"type": "session.updated", "session": SESSION},
    )
    await EmpirioRealtime(wire, QWEN).initialize("context", [], language, "Tina")
    session = wire.requests[0]["session"]
    assert isinstance(session, dict)
    expected = {"model": QWEN.transcription}
    if hint:
        expected["language"] = hint
    assert session["input_audio_transcription"] == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("resume_speech", [False, True])
async def test_silence_follow_up_requires_matching_playback_drain(
    monkeypatch: pytest.MonkeyPatch, resume_speech: bool
) -> None:
    from baka_chan.voice import conversation

    assert conversation.FOLLOW_UP_SILENCE_SECONDS == 6
    monkeypatch.setattr(conversation, "FOLLOW_UP_SILENCE_SECONDS", 0.05)
    monkeypatch.setattr(conversation, "INACTIVITY_AFTER_FOLLOW_UP_SECONDS", 0.05)
    engine, provider, browser, task = await start(public_demo=True)
    try:
        provider.emit(
            ResponseStarted("opening"),
            AudioFrame("opening", b"\x10\x00"),
            ResponseDone("opening", True, {"total_tokens": 1}),
        )
        event = await browser.expect("output_finished")
        assert isinstance(event, dict)
        playback_id = event["playback_id"]

        def acknowledge(receipt: object) -> None:
            browser.input.put_nowait(
                {
                    "type": "websocket.receive",
                    "text": json.dumps({"type": "playback_drained", "id": receipt}),
                }
            )

        acknowledge(0 if playback_id != 1 else 2)
        await asyncio.sleep(0.08)
        assert len(provider.create_requests) == 1
        acknowledge(playback_id)
        acknowledge(playback_id)
        if resume_speech:
            provider.emit(SpeechStarted("caller"))
            await browser.expect("speech_started")
            await asyncio.sleep(0.08)
            assert len(provider.create_requests) == 1
        else:
            await wait_until(lambda: len(provider.create_requests) == 2)
            request = provider.create_requests[-1]
            assert "relevant to the conversation" in str(request["instructions"])
            assert request["tool_choice"] == "none"
            provider.emit(
                ResponseStarted("follow-up"),
                AudioFrame("follow-up", b"\x12\x00"),
                ResponseDone("follow-up", True, {"total_tokens": 2}),
            )
            follow_up = cast(dict[str, object], await browser.expect("output_finished"))
            assert follow_up["playback_id"] != playback_id
            acknowledge(playback_id)
            await asyncio.sleep(0.08)
            assert not task.done()
            acknowledge(follow_up["playback_id"])
            await wait_until(lambda: len(provider.create_requests) == 3)
            assert engine.end_reason == "inactivity"
            assert provider.create_requests[-1]["tool_choice"] == "none"
            provider.emit(
                ResponseStarted("silence-goodbye"),
                AudioFrame("silence-goodbye", b"\x10\x00"),
                ResponseDone("silence-goodbye", True, {"total_tokens": 1}),
            )
            await browser.drain_playback()
            await asyncio.wait_for(asyncio.shield(task), 2)
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_connection_probe_does_not_request_a_provider_response() -> None:
    _, provider, browser, task = await start()
    try:
        browser.input.put_nowait(
            {"type": "websocket.receive", "text": '{"type":"ping","id":73}'}
        )
        assert await browser.expect("pong") == {"type": "pong", "id": 73}
        assert len(provider.create_requests) == 1
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_first_pcm_precedes_metrics_and_reports_provider_time_separately() -> (
    None
):
    _, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        now = monotonic()
        provider.emit(
            SpeechStarted("caller"),
            SpeechStopped("caller", received_at=now - 0.8),
            ResponseStarted("reply", received_at=now - 0.65),
            AudioFrame("reply", b"\x11\x00", received_at=now - 0.1),
            ResponseDone("reply", True, {"total_tokens": 1}),
        )
        assert await browser.expect("audio") == b"\x11\x00"
        metrics = cast(dict[str, object], await browser.expect("metrics"))
        assert metrics["phase"] == "first_audio"
        assert metrics["provider_generation_ms"] == 550
        assert metrics["speech_stop_to_provider_audio_ms"] == 700
        assert isinstance(ingress := metrics["audio_ingress_to_send_ms"], int)
        assert ingress >= 100
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_first_audio_timeout_does_not_overlap_the_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from baka_chan.voice import conversation

    monkeypatch.setattr(conversation, "REPLY_PROGRESS_TIMEOUT_SECONDS", 0.05)
    _, provider, browser, task = await start()
    await complete_opening(provider, browser)
    await asyncio.sleep(0.075)
    assert not task.done()
    provider.emit(
        SpeechStarted("caller"), SpeechStopped("caller"), ResponseStarted("stalled")
    )
    with pytest.raises(VoiceError) as error:
        await asyncio.wait_for(task, 2)
    assert error.value.code == "provider_timeout"
    assert len(provider.create_requests) == 1


@pytest.mark.asyncio
async def test_committed_vad_turn_without_a_reply_recovers_on_the_same_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from baka_chan.voice import conversation

    monkeypatch.setattr(conversation, "REPLY_PROGRESS_TIMEOUT_SECONDS", 0.05)
    _, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("caller"),
            SpeechStopped("caller"),
            SpeechStopped("caller", committed=True),
        )
        await wait_until(lambda: len(provider.create_requests) == 2)
        provider.emit(
            ResponseStarted("recovery"),
            AudioFrame("recovery", b"\x13\x00"),
            ResponseDone("recovery", True, {"total_tokens": 1}),
            ResponseStarted("late-automatic"),
            AudioFrame("late-automatic", b"\x14\x00"),
            ResponseDone("late-automatic", True, {"total_tokens": 1}),
        )
        assert await browser.expect("audio") == b"\x13\x00"
        await browser.expect("output_finished")
        await asyncio.sleep(0.125)
        assert not task.done()
        assert b"\x14\x00" not in browser.messages
        assert len(provider.create_requests) == 2
        assert provider.results == []
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_cancelled_opening_retries_once_then_reports_audio_failure() -> None:
    _, provider, browser, task = await start()
    try:
        provider.emit(ResponseStarted("opening"), ResponseDone("opening", False, {}))
        await wait_until(lambda: len(provider.create_requests) == 2)
        assert provider.create_requests[-1]["tool_choice"] == "none"
        provider.emit(ResponseStarted("retry"), ResponseDone("retry", False, {}))
        notice = cast(dict[str, object], await browser.expect("notice"))
        assert notice["code"] == "audio_unavailable"
        await asyncio.wait_for(task, 2)
        assert len(provider.create_requests) == 2
    finally:
        if not task.done():
            await stop(task)


@pytest.mark.asyncio
async def test_cancelled_reply_does_not_retry_over_an_active_reply() -> None:
    _, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("caller"),
            SpeechStopped("caller"),
            ResponseStarted("cancelled"),
            ResponseStarted("active"),
            ResponseDone("cancelled", False, {}),
            AudioFrame("active", b"\x12\x00"),
            ResponseDone("active", True, {"total_tokens": 2}),
        )
        assert await browser.expect("audio") == b"\x12\x00"
        await browser.expect("output_finished")
        assert len(provider.create_requests) == 1
    finally:
        await stop(task)


@pytest.mark.asyncio
@pytest.mark.parametrize("browser_interrupt", [False, True])
async def test_interruption_flushes_eight_seconds_of_queued_audio(
    browser_interrupt: bool,
) -> None:
    _, provider, browser, task = await start()
    backlog = b"\x01\x00" * 24_000
    try:
        provider.emit(
            ResponseStarted("opening"),
            *(AudioFrame("opening", backlog) for _ in range(8)),
            ResponseDone("opening", True, {"total_tokens": 8}),
        )
        async with asyncio.timeout(0.5):
            assert await browser.expect("audio") == backlog[:9600]
            if browser_interrupt:
                browser.command("interrupt")
                await browser.expect("interrupted")
            else:
                provider.emit(SpeechStarted("new"))
                await browser.expect("speech_started")
            await browser.expect("output_finished")

        if browser_interrupt:
            provider.emit(SpeechStarted("new"))
            await browser.expect("speech_started")
        assert all(
            isinstance(event, bytes) or "playback_id" not in event
            for event in browser.messages
        )
        provider.emit(
            AudioFrame("opening", b"\x01\x00"),
            AssistantTranscript(
                "opening",
                "Retired reply",
            ),
            SpeechStopped("new"),
            ResponseStarted("new-response"),
            AudioFrame("new-response", b"\x02\x00"),
            ResponseDone("new-response", True, {"total_tokens": 2}),
        )
        assert await browser.expect("audio") == b"\x02\x00"
        await browser.expect("output_finished")
        assert not any(
            isinstance(event, dict) and event.get("text") == "Retired reply"
            for event in browser.messages
        )
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_verified_hinglish_offer_streams_with_the_language_preference() -> None:
    _, provider, browser, task = await start(lap_definition("hi-Latn"))
    try:
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("caller"),
            SpeechStopped("caller"),
            Transcript("caller", "Yes, you are speaking to the right person.", True),
            ResponseStarted("verify"),
            ToolCall("verify", "identity", "verify_customer", '{"answer":true}'),
            ResponseDone("verify", True, {"total_tokens": 4}),
        )
        await wait_until(lambda: len(provider.create_requests) == 2)
        request = provider.create_requests[-1]
        assert request["tool_choice"] == "none"
        assert "keep the established language" in str(request["instructions"])
        assert "Hinglish by default" not in str(request["instructions"])
        assert "ask about interest" in str(request["instructions"])
        provider.emit(AudioFrame("offer", b"\x42\x00"))
        assert await browser.expect("audio") == b"\x42\x00"
        provider.emit(ResponseDone("offer", True, {"total_tokens": 2}))
        await browser.expect("output_finished")
    finally:
        await stop(task)


@pytest.mark.asyncio
@pytest.mark.parametrize("tool_first", [False, True])
async def test_business_audio_waits_for_tool_result_even_when_pcm_arrives_first(
    tool_first: bool,
) -> None:
    _, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        proposal = ToolCall(
            "verification", "identity", "verify_customer", '{"answer":true}'
        )
        speculative_audio = AudioFrame("verification", b"\x03\x00")
        provider.emit(
            SpeechStarted("caller"),
            SpeechStopped("caller"),
            ResponseStarted("verification"),
            *(
                (proposal, speculative_audio)
                if tool_first
                else (speculative_audio, proposal)
            ),
            AssistantTranscript("verification", "Speculative speech"),
            ResponseDone("verification", True, {"total_tokens": 4}),
        )
        await wait_until(lambda: len(provider.create_requests) == 2)
        assert provider.results[-1][1]["stage"] == "offer"
        assert provider.create_requests[-1]["instructions"] is None
        provider.emit(
            AudioFrame("continuation", b"\x04\x00"),
            ResponseDone("continuation", True, {"total_tokens": 2}),
        )
        assert await browser.expect("audio") == b"\x04\x00"
        finished = await browser.expect("output_finished")
        assert isinstance(finished, dict) and "playback_id" in finished
        assert b"\x03\x00" not in browser.messages
        assert not any(
            isinstance(message, dict) and message.get("text") == "Speculative speech"
            for message in browser.messages
        )
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_output_finished_follows_all_pcm_chunks() -> None:
    _, provider, browser, task = await start()
    try:
        pcm = b"\x22\x00" * 24_000
        provider.emit(
            ResponseStarted("opening"),
            AudioFrame("opening", pcm),
            ResponseDone("opening", True, {"total_tokens": 2}),
        )
        receipt = cast(dict[str, object], await browser.expect("output_finished"))
        finish = browser.messages.index(receipt)
        assert (
            b"".join(
                message
                for message in browser.messages[:finish]
                if isinstance(message, bytes)
            )
            == pcm
        )
        assert receipt["playback_id"] == 1
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_stall_after_first_pcm_has_a_bounded_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from baka_chan.voice import conversation

    monkeypatch.setattr(conversation, "REPLY_PROGRESS_TIMEOUT_SECONDS", 0.1)
    _, provider, browser, task = await start()
    provider.emit(ResponseStarted("opening"), AudioFrame("opening", b"\x10\x00"))
    await browser.expect("audio")
    with pytest.raises(VoiceError) as error:
        await asyncio.wait_for(task, 2)
    assert error.value.code == "provider_timeout"
    assert len(provider.create_requests) == 1


@pytest.mark.asyncio
async def test_disqualification_continuation_uses_validated_result() -> None:
    engine, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        proposals = (
            ("verify_customer", {"answer": True}),
            ("offer_response", {"answer": True}),
            ("collect_information", collect(property_type="agricultural")),
        )
        for index, (tool, arguments) in enumerate(proposals, start=1):
            turn = f"turn-{index}"
            provider.emit(
                SpeechStarted(turn),
                SpeechStopped(turn),
                ResponseStarted(turn),
                ToolCall(turn, turn, tool, json.dumps(arguments)),
                ResponseDone(turn, True, {"total_tokens": 2}),
            )
            await wait_until(lambda: len(provider.create_requests) == index + 1)
        assert engine.state.outcome == "ineligible"
        assert provider.results[-1][1]["outcome"] == "ineligible"
        assert provider.create_requests[-1]["tool_choice"] == "none"
        instructions = str(provider.create_requests[-1]["instructions"])
        assert "Validated outcome: ineligible" in instructions
        assert "preliminary criteria" in instructions
        assert "Ask what kind of property" not in instructions
        provider.emit(
            ResponseStarted("goodbye"),
            AudioFrame("goodbye", b"\x11\x00"),
            ResponseDone("goodbye", True, {"total_tokens": 2}),
        )
        assert await browser.expect("audio") == b"\x11\x00"
        await browser.drain_playback()
        await browser.expect("ended")
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_phone_input_backlog_is_batched_in_order_and_never_replayed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, provider, browser, task = await start(channel="phone")
    release = asyncio.Event()
    write_started = asyncio.Event()
    calls: list[bytes] = []
    original = provider.audio

    async def slow(pcm: bytes) -> None:
        calls.append(pcm)
        if len(calls) == 1:
            write_started.set()
            await release.wait()
        await original(pcm)

    monkeypatch.setattr(provider, "audio", slow)
    frames = [bytes([index]) * 640 for index in range(1, 9)]
    try:
        for frame in frames:
            browser.audio(frame)
        async with asyncio.timeout(2):
            await write_started.wait()
        # Let the receiver enqueue the rest of the burst while the first write
        # is still blocked, then verify the coalesced writes preserve order.
        await asyncio.sleep(0.02)
        release.set()
        await wait_until(
            lambda: sum(len(call) for call in calls) == sum(map(len, frames))
        )
        assert b"".join(calls) == b"".join(frames)
        assert len(calls) < len(frames)
        assert max(len(call) for call in calls) <= (conversation_batch_limit())
        assert not task.done()
    finally:
        release.set()
        await stop(task)


@pytest.mark.asyncio
async def test_phone_batch_never_exceeds_the_byte_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from baka_chan.voice import conversation

    monkeypatch.setattr(conversation, "MAX_INPUT_BATCH_BYTES", 1000)
    _, provider, browser, task = await start(channel="phone")
    release = asyncio.Event()
    write_started = asyncio.Event()
    calls: list[bytes] = []
    original = provider.audio

    async def slow(pcm: bytes) -> None:
        calls.append(pcm)
        if len(calls) == 1:
            write_started.set()
            await release.wait()
        await original(pcm)

    monkeypatch.setattr(provider, "audio", slow)
    frames = [bytes([index]) * 640 for index in range(1, 9)]
    try:
        for frame in frames:
            browser.audio(frame)
        async with asyncio.timeout(2):
            await write_started.wait()
        await asyncio.sleep(0.02)
        release.set()
        await wait_until(
            lambda: sum(len(call) for call in calls) == sum(map(len, frames))
        )
        # 640 + 640 exceeds the 1000 byte limit, so frames stay separate and
        # the frame that did not fit is written next, never dropped.
        assert b"".join(calls) == b"".join(frames)
        assert max(len(call) for call in calls) <= 1000
        assert len(calls) == len(frames)
        assert not task.done()
    finally:
        release.set()
        await stop(task)


@pytest.mark.asyncio
async def test_browser_audio_keeps_frame_by_frame_writes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, provider, browser, task = await start()
    release = asyncio.Event()
    write_started = asyncio.Event()
    calls: list[bytes] = []
    original = provider.audio

    async def slow(pcm: bytes) -> None:
        calls.append(pcm)
        if len(calls) == 1:
            write_started.set()
            await release.wait()
        await original(pcm)

    monkeypatch.setattr(provider, "audio", slow)
    frames = [bytes([index]) * 640 for index in range(1, 7)]
    try:
        for frame in frames:
            browser.audio(frame)
        async with asyncio.timeout(2):
            await write_started.wait()
        await asyncio.sleep(0.02)
        release.set()
        await wait_until(
            lambda: sum(len(call) for call in calls) == sum(map(len, frames))
        )
        assert calls == frames
    finally:
        release.set()
        await stop(task)


def conversation_batch_limit() -> int:
    from baka_chan.voice import conversation

    return conversation.MAX_INPUT_BATCH_BYTES


@pytest.mark.asyncio
async def test_temporary_slow_provider_writes_recover_without_disconnect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, provider, browser, task = await start(channel="phone")
    original = provider.audio
    calls: list[bytes] = []

    async def slow(pcm: bytes) -> None:
        calls.append(pcm)
        await asyncio.sleep(0.02)
        await original(pcm)

    monkeypatch.setattr(provider, "audio", slow)
    frames = [bytes([index % 251]) * 640 for index in range(1, 31)]
    try:
        for frame in frames:
            browser.audio(frame)
        await wait_until(
            lambda: sum(len(call) for call in calls) == sum(map(len, frames)),
            timeout=2,
        )
        assert b"".join(calls) == b"".join(frames)
        assert len(calls) < len(frames)
        assert not task.done()
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_sustained_input_write_failure_terminates_bounded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, provider, browser, task = await start()

    async def broken(_pcm: bytes) -> None:
        raise VoiceError("provider_timeout", "Voice provider did not respond in time.")

    monkeypatch.setattr(provider, "audio", broken)
    browser.audio(b"\x01\x00" * 320)
    with pytest.raises(VoiceError) as error:
        await asyncio.wait_for(task, 2)
    assert error.value.code == "provider_timeout"


@pytest.mark.asyncio
async def test_audio_overflow_ends_with_explicit_backpressure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from baka_chan.voice import conversation

    monkeypatch.setattr(conversation, "MAX_QUEUED_AUDIO_BYTES", 9600)
    _, provider, _, task = await start()
    provider.emit(ResponseStarted("opening"), AudioFrame("opening", bytes(48_000)))
    with pytest.raises(VoiceError) as error:
        await asyncio.wait_for(task, 2)
    assert error.value.code == "playback_backpressure"


@pytest.mark.asyncio
async def test_provider_commit_recovers_a_missing_speech_start() -> None:
    engine, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStopped("caller"),
            SpeechStopped("caller"),
            ResponseStarted("response"),
            ToolCall("response", "verify", "verify_customer", '{"answer":true}'),
            ResponseDone("response", True, {"total_tokens": 2}),
        )
        await wait_until(lambda: len(provider.create_requests) == 2)
        assert engine.state.stage == "offer"
        assert provider.results[-1][1]["accepted"] is True
        assert (
            sum(
                event.get("type") == "speech_stopped"
                for event in browser.messages
                if isinstance(event, dict)
            )
            == 1
        )
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_browser_telemetry_does_not_delay_tool_result_or_reply(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    telemetry_started = asyncio.Event()
    release_telemetry = asyncio.Event()
    original = FakeBrowser.send_json

    async def send_json(browser: FakeBrowser, payload: dict[str, object]) -> None:
        if payload["type"] == "tool":
            telemetry_started.set()
            await release_telemetry.wait()
        await original(browser, payload)

    monkeypatch.setattr(FakeBrowser, "send_json", send_json)
    _, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("caller"),
            SpeechStopped("caller"),
            ResponseStarted("response"),
            ToolCall("response", "verify", "verify_customer", '{"answer":true}'),
            ResponseDone("response", True, {"total_tokens": 2}),
        )
        async with asyncio.timeout(1):
            await telemetry_started.wait()
            await wait_until(lambda: len(provider.create_requests) == 2)
        assert provider.results[-1][1]["stage"] == "offer"
    finally:
        release_telemetry.set()
        await stop(task)


@pytest.mark.asyncio
@pytest.mark.parametrize("channel", ["browser", "phone"])
@pytest.mark.parametrize("stage", ["identify", "offer", "ask:loan_amount"])
async def test_decline_ends_call_from_each_stage(
    stage: str, channel: Literal["browser", "phone"]
) -> None:
    engine, provider, browser, task = await start(channel=channel)
    try:
        engine._state = State(stage=stage)
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("caller"),
            SpeechStopped("caller"),
            Transcript(
                "caller", "No, I am not interested in this loan. Please stop.", True
            ),
            ResponseStarted("decline"),
            ToolCall("decline", "end", "end_session", '{"reason":"declined"}'),
            ResponseDone("decline", True, {"total_tokens": 1}),
        )
        await wait_until(lambda: len(provider.create_requests) == 2)
        assert provider.results[-1][1]["accepted"] is True
        provider.emit(
            ResponseStarted("goodbye"),
            AudioFrame("goodbye", b"\x10\x00"),
            ResponseDone("goodbye", True, {"total_tokens": 1}),
        )
        await browser.expect("audio")
        await browser.drain_playback()
        ended = cast(dict[str, object], await browser.expect("ended"))
        assert ended["outcome"] == "declined"
    finally:
        await stop(task)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("stage", "tool", "arguments", "answer"),
    [
        (
            "ask:ownership",
            "end_session",
            '{"reason":"declined"}',
            "No, the property is not solely mine.",
        ),
        (
            "ask:occupation",
            "end_session",
            '{"reason":"declined"}',
            "No, I don't have a salaried job.",
        ),
        (
            "ask:original_documents",
            "end_session",
            '{"reason":"declined"}',
            "No, I do not have the original documents.",
        ),
        (
            "offer",
            "offer_response",
            '{"answer":false}',
            "No, the property is not solely mine.",
        ),
    ],
)
async def test_negative_screening_answer_does_not_decline(
    stage: str, tool: str, arguments: str, answer: str
) -> None:
    engine, provider, browser, task = await start(channel="phone")
    try:
        engine._state = State(stage=stage)
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("caller"),
            SpeechStopped("caller"),
            Transcript("caller", answer, True),
            ResponseStarted("negative"),
            ToolCall("negative", "close", tool, arguments),
            ResponseDone("negative", True, {"total_tokens": 1}),
        )
        await wait_until(lambda: len(provider.results) == 1)
        result = provider.results[-1][1]
        assert result["accepted"] is False
        assert result["code"] == "intent_unclear"
        assert result["category"] == "clarification"
        assert engine.state.outcome is None
        assert engine.state.stage == stage
        await wait_until(lambda: len(provider.create_requests) == 2)
        assert provider.create_requests[-1]["tool_choice"] == "none"
        assert "not applied" in str(provider.create_requests[-1]["instructions"])
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_missing_transcript_cannot_decline_the_loan() -> None:
    engine, provider, browser, task = await start(channel="phone")
    try:
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("caller"),
            SpeechStopped("caller"),
            ResponseStarted("negative"),
            ToolCall("negative", "close", "end_session", '{"reason":"declined"}'),
            ResponseDone("negative", True, {"total_tokens": 1}),
        )
        await wait_until(lambda: len(provider.results) == 1)
        result = provider.results[-1][1]
        assert result["accepted"] is False
        assert result["code"] == "intent_unclear"
        assert engine.state.outcome is None
        assert engine.end_reason is None
    finally:
        await stop(task)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("stage", "tool", "transcript"),
    [
        ("offer", "offer_response", "No."),
        ("offer", "offer_response", "No, not really."),
        ("confirm_cap", "accept_cap", "नहीं।"),
    ],
)
async def test_short_no_at_the_offer_question_is_a_valid_decline(
    stage: str, tool: str, transcript: str
) -> None:
    engine, provider, browser, task = await start(channel="phone")
    try:
        engine._state = State(stage=stage)
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("caller"),
            SpeechStopped("caller"),
            Transcript("caller", transcript, True),
            ResponseStarted("decline"),
            ToolCall("decline", "close", tool, '{"answer":false}'),
            ResponseDone("decline", True, {"total_tokens": 1}),
        )
        await wait_until(lambda: len(provider.results) == 1)
        assert provider.results[-1][1]["accepted"] is True
        assert engine.state.outcome == "declined"
        assert engine.end_reason == "policy"
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_unrelated_negative_phrase_does_not_decline() -> None:
    engine, provider, browser, task = await start(channel="phone")
    try:
        engine._state = State(stage="ask:occupation")
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("caller"),
            SpeechStopped("caller"),
            Transcript("caller", "No, I don't want a callback right now.", True),
            ResponseStarted("decline"),
            ToolCall("decline", "close", "end_session", '{"reason":"declined"}'),
            ResponseDone("decline", True, {"total_tokens": 1}),
        )
        await wait_until(lambda: len(provider.results) == 1)
        result = provider.results[-1][1]
        assert result["accepted"] is False
        assert result["code"] == "intent_unclear"
        assert engine.state.outcome is None
        assert engine.end_reason is None
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_mismatched_late_transcript_cannot_decline_the_loan() -> None:
    engine, provider, browser, task = await start(channel="phone")
    try:
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("vad-item"),
            SpeechStopped("vad-item"),
            # A transcript for another item is never evidence for this turn.
            Transcript("other-item", "I am not interested. Please stop calling.", True),
            ResponseStarted("decline"),
            ToolCall("decline", "close", "end_session", '{"reason":"declined"}'),
            ResponseDone("decline", True, {"total_tokens": 1}),
        )
        await wait_until(lambda: len(provider.results) == 1)
        result = provider.results[-1][1]
        assert result["accepted"] is False
        assert result["code"] == "intent_unclear"
        assert engine.state.outcome is None
        assert engine.end_reason is None
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_explicit_language_request_survives_continuation_and_farewell(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from baka_chan.voice import conversation

    monkeypatch.setattr(conversation, "DEMO_WARNING_SECONDS", 299.0)
    monkeypatch.setattr(conversation, "DEMO_FAREWELL_SECONDS", 298.9)
    _, provider, browser, task = await start(lap_definition("hi-Latn"), channel="phone")
    try:
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("lang"),
            SpeechStopped("lang"),
            Transcript("lang", "Please speak in English from now on.", True),
            ResponseStarted("lang-reply"),
            ToolCall("lang-reply", "verify", "verify_customer", '{"answer":true}'),
            ResponseDone("lang-reply", True, {"total_tokens": 1}),
        )
        await wait_until(lambda: len(provider.results) == 1)
        await wait_until(lambda: len(provider.create_requests) == 2)
        continuation = str(provider.create_requests[-1]["instructions"])
        assert "explicitly requested English" in continuation
        provider.emit(
            ResponseStarted("cont"),
            AudioFrame("cont", b"\x33\x00" * 100),
            ResponseDone("cont", True, {"total_tokens": 1}),
        )
        assert await browser.expect("audio")
        # The same preference is still stated for the deadline farewell.
        await wait_until(lambda: len(provider.create_requests) == 3)
        farewell = str(provider.create_requests[-1]["instructions"])
        assert "Respond only in English" in farewell
    finally:
        await stop(task)


def near_ready_state() -> State:
    """All LAP fields confirmed except tenure, whose answer completes ready."""
    facts = {
        "property_type": Fact("residential", True, "test", 1),
        "ownership": Fact("sole", True, "test", 1),
        "original_documents": Fact(True, True, "test", 1),
        "market_value": Fact(20_000_000, True, "test", 1),
        "loan_amount": Fact(5_000_000, True, "test", 1),
        "occupation": Fact("salaried", True, "test", 1),
        "income_mode": Fact("bank", True, "test", 1),
    }
    return State(stage="ask:tenure", facts=facts)


async def reach_ready(provider: FakeProvider, browser: FakeBrowser) -> None:
    provider.emit(
        SpeechStarted("tenure"),
        SpeechStopped("tenure"),
        Transcript("tenure", "Ten years.", True),
        ResponseStarted("collect"),
        ToolCall(
            "collect",
            "tenure-call",
            "collect_information",
            json.dumps({"answers": {"tenure": {"value": 10, "confirmed": True}}}),
        ),
        ResponseDone("collect", True, {"total_tokens": 1}),
    )
    await wait_until(lambda: len(provider.create_requests) == 2)


@pytest.mark.asyncio
async def test_delivered_explanation_allows_handoff_without_repeating() -> None:
    engine, provider, browser, task = await start(channel="phone")
    try:
        engine._state = near_ready_state()
        await complete_opening(provider, browser)
        await reach_ready(provider, browser)
        assert engine.state.stage == "ready"
        assert "Invite one final loan question" in str(
            provider.create_requests[-1]["instructions"]
        )
        provider.emit(
            ResponseStarted("explain"),
            AudioFrame("explain", b"\x22\x00" * 100),
            ResponseDone("explain", True, {"total_tokens": 2}),
        )
        assert await browser.expect("audio")
        await browser.drain_playback()
        await asyncio.sleep(0.05)
        provider.emit(
            SpeechStarted("ready"),
            SpeechStopped("ready"),
            Transcript("ready", "No, I have no further questions.", True),
            ResponseStarted("handoff"),
            ToolCall("handoff", "handoff-call", "handoff", "{}"),
            ResponseDone("handoff", True, {"total_tokens": 1}),
        )
        await wait_until(lambda: len(provider.results) == 2)
        assert provider.results[-1][1]["accepted"] is True
        assert engine.state.outcome == "qualified"
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_unheard_explanation_blocks_handoff_once() -> None:
    engine, provider, browser, task = await start(channel="phone")
    try:
        engine._state = near_ready_state()
        await complete_opening(provider, browser)
        await reach_ready(provider, browser)
        provider.emit(
            ResponseStarted("explain"),
            AudioFrame("explain", b"\x22\x00" * 100),
        )
        assert await browser.expect("audio")
        # The caller talks over the explanation before its playback drains.
        provider.emit(
            SpeechStarted("next"),
            SpeechStopped("next"),
            Transcript("next", "Yes, I am ready.", True),
            ResponseStarted("handoff"),
            ToolCall("handoff", "handoff-call", "handoff", "{}"),
            ResponseDone("handoff", True, {"total_tokens": 1}),
        )
        await wait_until(lambda: len(provider.results) == 2)
        blocked = provider.results[-1][1]
        assert blocked["accepted"] is False
        assert blocked["code"] == "wrong_question"
        assert "not delivered" in str(blocked["message"])
        assert engine.state.outcome is None
        # One retry is allowed; the second handoff is not blocked again.
        provider.emit(
            SpeechStarted("again"),
            SpeechStopped("again"),
            Transcript("again", "Yes, please proceed.", True),
            ResponseStarted("handoff-2"),
            ToolCall("handoff-2", "handoff-call-2", "handoff", "{}"),
            ResponseDone("handoff-2", True, {"total_tokens": 1}),
        )
        await wait_until(lambda: len(provider.results) == 3)
        assert provider.results[-1][1]["accepted"] is True
        assert engine.state.outcome == "qualified"
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_no_to_final_questions_allows_the_validated_handoff() -> None:
    engine, provider, browser, task = await start()
    try:
        engine._state = State(stage="ready")
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("caller"),
            SpeechStopped("caller"),
            Transcript("caller", "No, I have no further questions.", True),
            ResponseStarted("handoff"),
            ToolCall("handoff", "qualified", "handoff", "{}"),
            ResponseDone("handoff", True, {"total_tokens": 1}),
        )
        await wait_until(lambda: len(provider.results) == 1)
        assert provider.results[-1][1]["accepted"] is True
        assert engine.state.outcome == "qualified"
        assert engine.end_reason == "policy"
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_tool_reply_waits_for_busy_response_then_recovers_without_replaying() -> (
    None
):
    _, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        provider.emit(
            SpeechStarted("caller"),
            SpeechStopped("caller"),
            Transcript("caller", "Yes, this is Demo Customer.", True),
            ResponseStarted("tool"),
            ResponseStarted("busy"),
            ToolCall("tool", "verify", "verify_customer", '{"answer":true}'),
            ResponseDone("tool", True, {"total_tokens": 1}),
        )
        await wait_until(lambda: len(provider.results) == 1)
        assert provider.results[0][1]["accepted"]
        assert len(provider.create_requests) == 1
        provider.emit(ResponseDone("busy", True, {"total_tokens": 1}))
        await wait_until(lambda: len(provider.create_requests) == 2)
        provider.emit(
            ResponseStarted("reply"), ResponseDone("reply", False, {}, failed=True)
        )
        await wait_until(lambda: len(provider.create_requests) == 3)
        assert provider.create_requests[-1]["tool_choice"] == "auto"
        assert "Do not repeat a tool operation" in str(
            provider.create_requests[-1]["instructions"]
        )
        provider.emit(
            ResponseStarted("retry"),
            AudioFrame("retry", b"\x10\x00"),
            ResponseDone("retry", True, {"total_tokens": 1}),
        )
        await browser.expect("audio")
        await browser.expect("output_finished")
        assert len(provider.results) == 1
        assert not task.done()
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_transport_disconnect_and_cancel_clean_up_independent_sessions() -> None:
    first, provider_a, browser_a, task_a = await start()
    try:
        _, provider_b, browser_b, task_b = await start()
        try:
            browser_a.audio(b"\x01\x00")
            browser_b.audio(b"\x02\x00")
            browser_a.audio(b"\x03\x00")
            await wait_until(
                lambda: (
                    len(provider_a.audio_received) == 2
                    and len(provider_b.audio_received) == 1
                )
            )
            assert provider_a.audio_received == [b"\x01\x00", b"\x03\x00"]
            assert provider_b.audio_received == [b"\x02\x00"]

            browser_a.input.put_nowait({"type": "websocket.disconnect", "code": 1001})
            await asyncio.wait_for(task_a, 2)
            assert first.end_reason == "disconnect"
            assert provider_a.events_closed.is_set()

            await complete_opening(provider_b, browser_b)
            assert not task_b.done()
            await stop(task_b)
            assert provider_b.events_closed.is_set()
        finally:
            if not task_b.done():
                await stop(task_b)
    finally:
        if not task_a.done():
            await stop(task_a)


@pytest.mark.asyncio
@pytest.mark.parametrize("blocked", [False, True], ids=["write-error", "write-timeout"])
async def test_transport_audio_send_failure_closes_provider_reader(
    monkeypatch: pytest.MonkeyPatch, blocked: bool
) -> None:
    from baka_chan.voice import conversation

    write_exited = asyncio.Event()

    async def send_bytes(_browser: FakeBrowser, _payload: bytes) -> None:
        try:
            if blocked:
                await asyncio.Future()
            raise OSError("write failed")
        finally:
            write_exited.set()

    monkeypatch.setattr(FakeBrowser, "send_bytes", send_bytes)
    monkeypatch.setattr(conversation, "SOCKET_TIMEOUT", 0.1)
    _, provider, _, task = await start()
    try:
        provider.emit(ResponseStarted("opening"), AudioFrame("opening", b"\x01\x00"))
        with pytest.raises(VoiceError) as error:
            await asyncio.wait_for(task, 2)
        assert error.value.code == "connection_interrupted"
        assert write_exited.is_set()
        assert provider.events_closed.is_set()
    finally:
        if not task.done():
            await stop(task)


@pytest.mark.asyncio
@pytest.mark.parametrize("channel", ["browser", "phone"])
async def test_inactivity_waits_for_playback(monkeypatch, channel):
    from baka_chan.voice import conversation

    monkeypatch.setattr(conversation, "FOLLOW_UP_SILENCE_SECONDS", 0.02)
    monkeypatch.setattr(conversation, "INACTIVITY_AFTER_FOLLOW_UP_SECONDS", 0.02)
    engine, provider, browser, task = await start(channel=channel)
    try:
        opening = str(provider.create_requests[0]["instructions"])
        assert "AI assistant" in opening

        if channel == "phone":
            assert "agree to participate as the demo customer" in opening
            assert "Do not ask for their real name or why they called" in opening
        else:
            assert "speaking with the named customer" in opening

        assert engine.state.stage == "identify"
        provider.emit(
            ResponseStarted("opening"),
            AudioFrame("opening", b"\x10\x00"),
            ResponseDone("opening", True, {"total_tokens": 1}),
        )
        await browser.drain_playback()
        await wait_until(lambda: len(provider.create_requests) == 2)
        provider.emit(
            ResponseStarted("check-in"),
            AudioFrame("check-in", b"\x10\x00"),
            ResponseDone("check-in", True, {"total_tokens": 1}),
        )
        await browser.expect("audio")
        assert not task.done()
        await browser.drain_playback()
        await wait_until(lambda: len(provider.create_requests) == 3)
        assert engine.end_reason == "inactivity"
        assert engine.state.outcome == "incomplete"
        provider.emit(
            ResponseStarted("inactivity-goodbye"),
            AudioFrame("inactivity-goodbye", b"\x10\x00"),
            ResponseDone("inactivity-goodbye", True, {"total_tokens": 1}),
        )
        await browser.drain_playback()
        await asyncio.wait_for(task, 2)
    finally:
        if not task.done():
            await stop(task)


@pytest.mark.asyncio
@pytest.mark.parametrize("channel", ["browser", "phone"])
async def test_screening_questions_without_fact_changes_keep_call_open(
    channel: Literal["browser", "phone"],
) -> None:
    from baka_chan.engine.session import Event

    engine, provider, browser, task = await start(channel=channel)
    try:
        await complete_opening(provider, browser)
        for tool in ("verify_customer", "offer_response"):
            engine.apply(
                Event(
                    call_id=tool,
                    revision=engine.state.revision,
                    tool=tool,
                    arguments={"answer": True},
                )
            )
        for index in range(7):
            item = f"question-{index}"
            provider.emit(
                SpeechStarted(item),
                SpeechStopped(item),
                ResponseStarted(item),
                AudioFrame(item, b"\x10\x00"),
                ResponseDone(item, True, {"total_tokens": 1}),
            )
            await browser.drain_playback()
        assert engine.end_reason is None
        assert engine.state.stage == "ask:property_type"
        assert len(provider.create_requests) == 1
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_mixed_income_explains_policy_block_without_qualifying() -> None:
    engine, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        screening_steps: list[tuple[str, dict[str, object]]] = [
            ("verify_customer", {"answer": True}),
            ("offer_response", {"answer": True}),
            (
                "collect_information",
                collect(
                    property_type="residential",
                    ownership="sole",
                    original_documents=True,
                    loan_amount=2_000_000,
                    occupation="salaried",
                ),
            ),
        ]
        for index, (tool, arguments) in enumerate(screening_steps):
            await engine.apply_async(
                Event(
                    call_id=f"seed-{index}",
                    revision=engine.state.revision,
                    evidence_id=f"seed-turn-{index}",
                    tool=tool,
                    arguments=arguments,
                )
            )
        result = await propose_tool(
            provider, "collect_information", collect(income_mode="mixed")
        )
        assert result["accepted"] is True
        assert result["stage"] == "ask:income_mode"
        assert "Mixed income is confirmed" in str(result["message"])
        assert engine.state.facts["income_mode"].value == "mixed"
        await wait_until(lambda: len(provider.create_requests) == 2)
        assert provider.create_requests[-1]["tool_choice"] == "auto"
        provider.emit(
            ResponseStarted("end-mixed"),
            ToolCall(
                "end-mixed", "incomplete", "end_session", '{"reason":"incomplete"}'
            ),
            ResponseDone("end-mixed", True, {"total_tokens": 1}),
        )
        await wait_until(lambda: len(provider.create_requests) == 3)
        assert engine.state.outcome == "incomplete"
        assert provider.create_requests[-1]["tool_choice"] == "none"
    finally:
        await stop(task)


@pytest.mark.asyncio
async def test_failed_callback_can_close_without_resubmission(monkeypatch) -> None:
    original = Session.apply_async
    submitted = []

    async def apply(self: Session, event: Event) -> State:
        submitted.append(event.tool)
        if event.tool == "schedule_callback":
            raise TimeoutError
        return await original(self, event)

    monkeypatch.setattr(Session, "apply_async", apply)
    engine, provider, browser, task = await start()
    try:
        await complete_opening(provider, browser)
        result = await propose_tool(
            provider, "schedule_callback", {"preferred_time": "Tomorrow at 11 AM"}
        )
        assert result["code"] == "tool_timeout"
        await wait_until(lambda: len(provider.create_requests) == 2)
        assert provider.create_requests[-1]["tool_choice"] == "auto"
        provider.emit(
            ResponseStarted("close-after-callback"),
            ToolCall(
                "close-after-callback",
                "duplicate-callback",
                "schedule_callback",
                '{"preferred_time":"Tomorrow at 11 AM"}',
            ),
            ToolCall(
                "close-after-callback",
                "leave",
                "end_session",
                '{"reason":"incomplete"}',
            ),
            ResponseDone("close-after-callback", True, {"total_tokens": 1}),
        )
        await wait_until(lambda: len(provider.create_requests) == 3)
        assert submitted == ["schedule_callback", "end_session"]
        assert engine.state.callback_time is None
        assert engine.state.outcome == "incomplete"
        assert "could not be recorded" in str(
            provider.create_requests[-1]["instructions"]
        )
    finally:
        await stop(task)

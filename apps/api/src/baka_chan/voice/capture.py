"""Bounded, redacted conversation snapshots for authenticated calls."""

import asyncio
from datetime import UTC, datetime
from hashlib import sha256

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from baka_chan.agents.schemas import AgentDefinition
from baka_chan.engine.session import State
from baka_chan.persistence.conversations import (
    ConversationStart,
    create_conversation,
    finalize_conversation,
    save_progress,
)
from baka_chan.policies.voice import redact

MAX_TRANSCRIPTS = 256
MAX_EVENTS = 256
FLUSH_SECONDS = 5


class ConversationCapture:
    def __init__(
        self,
        factory: async_sessionmaker[AsyncSession],
        start: ConversationStart,
        logger,
    ):
        self.factory = factory
        self.start = start
        self.logger = logger
        self.connected_at: datetime | None = None
        self.transcripts: list[dict[str, object]] = []
        self.events: list[dict[str, object]] = []
        self.seen: set[tuple[object, object, object]] = set()
        self.delivery: dict[object, str] = {}
        self.usage: dict[str, int] = {}
        self.spoken_responses: set[object] = set()
        self.first_audio_ms: int | None = None
        self.latency_sum = 0
        self.latency_count = 0
        self.ended_reason: str | None = None
        self.truncated = False
        self.dirty = True
        self.admitted = False
        self.worker = asyncio.create_task(self.flush_periodically())

    def observe(self, kind: str, data: dict[str, object]) -> None:
        now = datetime.now(UTC)
        if kind == "ready":
            self.connected_at = now
        elif kind == "ended" and isinstance(reason := data.get("reason"), str):
            self.ended_reason = reason
        elif kind == "capture_transcript":
            speaker, identifier, raw = data["speaker"], data["id"], data["text"]
            if not isinstance(raw, str) or not raw.strip():
                self.truncated = True
                return
            clean = redact(raw.encode("utf-8", errors="replace").decode()).replace(
                "\x00", ""
            )
            key = (speaker, identifier, sha256(clean.encode()).digest())
            if key in self.seen:
                return
            if len(self.transcripts) >= MAX_TRANSCRIPTS:
                self.truncated = True
                return
            self.truncated |= len(clean) > 2048
            self.seen.add(key)
            self.transcripts.append(
                {
                    "sequence": len(self.transcripts) + 1,
                    "timestamp": now.isoformat(),
                    "speaker": speaker,
                    "text": clean[:2048],
                    "turn_id": data.get("turn_id"),
                    "response_id": identifier if speaker == "assistant" else None,
                }
            )
        elif kind == "capture_delivery":
            response_id = data["id"]
            status = data["status"]
            if isinstance(status, str) and (
                response_id in self.delivery or len(self.delivery) < 512
            ):
                if self.delivery.get(response_id) != "delivered":
                    self.delivery[response_id] = status
        elif kind == "capture_usage":
            for key, value in data.items():
                if type(value) is int:
                    self.usage[key] = self.usage.get(key, 0) + value
        elif kind == "capture_latency":
            self.spoken_responses.add(data["id"])
            latency = data.get("first_audio_ms")
            if type(latency) is int:
                if self.first_audio_ms is None:
                    self.first_audio_ms = latency
                if data.get("has_turn"):
                    self.latency_sum += latency
                    self.latency_count += 1
        elif kind not in {
            "tool",
            "capture_tool",
            "notice",
            "interrupted",
            "speech_started",
            "speech_stopped",
        }:
            return
        if (
            kind
            in {
                "ready",
                "ended",
                "tool",
                "capture_tool",
                "notice",
                "interrupted",
                "speech_started",
                "speech_stopped",
            }
            and len(self.events) < MAX_EVENTS
        ):
            self.events.append(
                {
                    "type": kind,
                    "timestamp": now.isoformat(),
                    **{
                        key: value
                        for key, value in data.items()
                        if key
                        in {
                            "reason",
                            "name",
                            "accepted",
                            "result",
                            "elapsed_ms",
                            "code",
                            "connect_ms",
                            "call_id",
                            "response_id",
                            "turn_id",
                        }
                    },
                }
            )
        self.dirty = True

    async def flush(self) -> None:
        async with asyncio.timeout(2), self.factory() as db:
            if not self.admitted:
                await create_conversation(db, self.start)
                self.admitted = True
            if self.dirty:
                self.dirty = False
                try:
                    await save_progress(
                        db,
                        self.start.id,
                        connected_at=self.connected_at,
                        transcripts=[
                            {
                                **row,
                                "delivery": self.delivery.get(
                                    row["response_id"], "unconfirmed"
                                ),
                            }
                            if row["speaker"] == "assistant"
                            else row
                            for row in self.transcripts
                        ],
                        events=list(self.events),
                        transcript_complete=False,
                    )
                except BaseException:
                    self.dirty = True
                    raise

    async def flush_periodically(self) -> None:
        while True:
            try:
                await self.flush()
            except Exception as exc:
                self.logger.warning(
                    "conversation.progress_failed", error_type=type(exc).__name__
                )
            await asyncio.sleep(FLUSH_SECONDS)

    async def finish(
        self,
        definition: AgentDefinition,
        state: State,
        status: str,
        reason: str,
        ended_at: datetime,
    ) -> None:
        self.worker.cancel()
        await asyncio.gather(self.worker, return_exceptions=True)
        facts: dict[str, object] = {
            key: {
                "value": redact(fact.value)
                if isinstance(fact.value, str)
                else fact.value,
                "confirmed": fact.confirmed,
            }
            for key, fact in state.facts.items()
        }
        outcome = {
            "result": state.outcome,
            "stage": state.stage,
            "missing_fields": [
                field.key
                for field in definition.structured_fields
                if field.required
                and (
                    field.key not in state.facts or not state.facts[field.key].confirmed
                )
            ],
            "callback_time": state.callback_time,
            "reasons": list(state.outcome_reasons),
            "handoff": next(
                (
                    event
                    for event in reversed(self.events)
                    if event.get("name") == "handoff" and event.get("accepted") is True
                ),
                None,
            ),
        }
        metrics: dict[str, object] = {}
        if self.usage:
            metrics["usage"] = self.usage
        if self.first_audio_ms is not None:
            metrics["first_audio_ms"] = self.first_audio_ms
        if self.latency_count:
            metrics["average_response_latency_ms"] = round(
                self.latency_sum / self.latency_count
            )
            metrics["response_latency_samples"] = self.latency_count
        for _ in range(2):
            try:
                await self.flush()
                async with asyncio.timeout(2), self.factory() as db:
                    await finalize_conversation(
                        db,
                        self.start.id,
                        ended_at=ended_at,
                        status=status,
                        termination_reason=reason,
                        facts=facts,
                        outcome=outcome,
                        metrics=metrics,
                        transcript_complete=(
                            status == "completed"
                            and not self.truncated
                            and bool(self.transcripts)
                            and self.spoken_responses
                            <= {row["response_id"] for row in self.transcripts}
                            and all(
                                row["speaker"] != "assistant"
                                or self.delivery.get(row["response_id"]) == "delivered"
                                for row in self.transcripts
                            )
                        ),
                    )
                return
            except Exception as exc:
                self.logger.warning(
                    "conversation.finalize_failed", error_type=type(exc).__name__
                )

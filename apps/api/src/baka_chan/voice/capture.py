"""Bounded, redacted conversation snapshots for authenticated calls."""

import asyncio
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from time import monotonic

from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from baka_chan.agents.schemas import AgentDefinition
from baka_chan.core.config import DatabaseSettings
from baka_chan.engine.session import State
from baka_chan.persistence.conversations import (
    ConversationEnd,
    ConversationStart,
    create_conversation,
    save_progress,
)
from baka_chan.persistence.database import observe_connection
from baka_chan.policies.voice import redact

MAX_TRANSCRIPTS = 256
MAX_EVENTS = 256
MAX_RESPONSE_OBSERVATIONS = 512
FLUSH_SECONDS = 5
MAX_PROGRESS_BACKOFF_SECONDS = 30
FINAL_ATTEMPTS = 3
FINAL_RETRY_SECONDS = 0.25


def transient_database_failure(error: Exception) -> bool:
    if isinstance(error, (TimeoutError, PoolTimeout)):
        return True
    if not isinstance(error, DBAPIError):
        return False
    state = getattr(error.orig, "sqlstate", None)
    return (
        error.connection_invalidated
        or (state is None and isinstance(error, OperationalError))
        or (
            isinstance(state, str)
            and (
                state.startswith(("08", "40"))
                or state in {"53300", "55P03", "57014", "57P01", "57P02", "57P03"}
            )
        )
    )


class ConversationCapture:
    def __init__(
        self,
        factory: async_sessionmaker[AsyncSession],
        start: ConversationStart,
        logger,
        settings: DatabaseSettings,
    ):
        self.factory = factory
        self.start = start
        self.logger = logger
        self.connected_at: datetime | None = None
        self.transcripts: list[dict[str, object]] = []
        self.events: list[dict[str, object]] = []
        self.seen: set[tuple[object, ...]] = set()
        self.turn_times: dict[object, str] = {}
        self.response_times: dict[object, str] = {}
        self.response_turns: dict[object, object] = {}
        self.missing_transcripts: set[object] = set()
        self.delivery: dict[object, str] = {}
        self.usage: dict[str, int] = {}
        self.spoken_responses: set[object] = set()
        self.first_audio_ms: int | None = None
        self.latency_sum = 0
        self.latency_count = 0
        self.response_observations: list[dict[str, object]] = []
        self.persistence_failed_attempts = 0
        self.ended_reason: str | None = None
        self.truncated = False
        self.dirty = True
        self.admitted = False
        self.stop = asyncio.Event()
        # Connection and queue delays precede SQL execution. Leave the configured
        # PostgreSQL statement and lock deadlines time to report their own errors.
        self.write_timeout = (
            settings.db_pool_timeout_seconds
            + settings.db_connect_timeout_seconds
            + settings.db_statement_timeout_ms / 1000
            + 2
        )
        self.worker = asyncio.create_task(self.flush_periodically())

    def observe(self, kind: str, data: Mapping[str, object]) -> None:
        now = datetime.now(UTC)
        if kind == "ready":
            self.connected_at = now
        elif kind == "ended" and isinstance(reason := data.get("reason"), str):
            self.ended_reason = reason
        elif kind == "capture_turn":
            self.turn_times.setdefault(data["id"], now.isoformat())
        elif kind == "capture_response":
            response_id = data["id"]
            self.response_times.setdefault(response_id, now.isoformat())
            if data.get("turn_id") is not None:
                self.response_turns[response_id] = data["turn_id"]
        elif kind == "capture_transcript":
            speaker, identifier, raw = data["speaker"], data["id"], data["text"]
            if not isinstance(raw, str) or not raw.strip():
                if len(self.missing_transcripts) < MAX_TRANSCRIPTS:
                    self.missing_transcripts.add(identifier)
                else:
                    self.truncated = True
                return
            self.missing_transcripts.discard(identifier)
            clean = redact(raw.encode("utf-8", errors="replace").decode()).replace(
                "\x00", ""
            )
            key = (
                speaker,
                identifier,
                data.get("item_id"),
                data.get("content_index"),
                sha256(clean.encode()).digest(),
            )
            if key in self.seen:
                return
            if len(self.transcripts) >= MAX_TRANSCRIPTS:
                self.truncated = True
                return
            self.truncated |= len(clean) > 2048
            self.seen.add(key)
            metadata: dict[str, object] = {}
            transcription_status = data.get("transcription_status")
            if transcription_status in ("completed", "unreliable", "failed"):
                metadata["transcription_status"] = transcription_status
            provider_language = data.get("provider_language")
            if isinstance(provider_language, str) and 0 < len(provider_language) <= 35:
                metadata["provider_language"] = provider_language
            self.transcripts.append(
                {
                    "sequence": len(self.transcripts) + 1,
                    "timestamp": now.isoformat(),
                    "speaker": speaker,
                    "text": clean[:2048],
                    "turn_id": data.get("turn_id"),
                    "response_id": identifier if speaker == "assistant" else None,
                    "item_id": data.get("item_id"),
                    "content_index": data.get("content_index"),
                    **metadata,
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
            if len(self.response_observations) < MAX_RESPONSE_OBSERVATIONS:
                observation: dict[str, object] = {}
                if data.get("has_turn") and type(latency) is int:
                    observation["response_latency_ms"] = latency
                    turn_number = data.get("turn_number")
                    if type(turn_number) is int:
                        observation["turn_number"] = turn_number
                forwarding = data.get("audio_ingress_to_send_ms")
                if data.get("has_ingress") and type(forwarding) is int:
                    observation["audio_forwarding_ms"] = forwarding
                if observation:
                    self.response_observations.append(observation)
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

    def transcript_snapshot(self) -> list[dict[str, object]]:
        rows = []
        for entry in self.transcripts:
            row = {**entry, "transcribed_at": entry["timestamp"]}
            response_id = row["response_id"]
            if row["speaker"] == "assistant":
                row["delivery"] = self.delivery.get(response_id, "unconfirmed")
                row["turn_id"] = row["turn_id"] or self.response_turns.get(response_id)
                row["timestamp"] = self.response_times.get(
                    response_id, row["timestamp"]
                )
            else:
                row["timestamp"] = self.turn_times.get(row["turn_id"], row["timestamp"])
            rows.append(row)
        rows.sort(key=lambda row: str(row["timestamp"]))
        return [{**row, "sequence": sequence} for sequence, row in enumerate(rows, 1)]

    async def flush(
        self,
        attempt: int,
        *,
        end: ConversationEnd | None = None,
        transcript_complete: bool = False,
    ) -> None:
        if end is None and self.admitted and not self.dirty:
            return
        operation = "progress" if end is None else "finalize"
        timings: dict[str, float] = {}
        phase = "snapshot_prepare"
        start = phase_start = monotonic()

        def enter_phase(next_phase: str) -> None:
            nonlocal phase, phase_start
            now = monotonic()
            timings[phase] = timings.get(phase, 0) + (now - phase_start) * 1000
            phase, phase_start = next_phase, now

        write_failed_phase = None
        try:
            self.dirty = False
            connected_at = self.connected_at
            content_truncated = self.truncated
            events = list(self.events)
            transcripts = self.transcript_snapshot()
            # Checkout includes pool wait, pre-ping and connection initialization
            # outside the driver's own connect call.
            enter_phase("pool_acquisition")
            async with self.factory() as db:
                try:
                    async with asyncio.timeout(self.write_timeout):
                        with observe_connection(enter_phase):
                            await db.connection()
                        if not self.admitted:
                            enter_phase("admission")
                            await create_conversation(db, self.start)
                        if (
                            end is not None
                            or connected_at is not None
                            or events
                            or transcripts
                        ):
                            enter_phase("snapshot_prepare")
                            await save_progress(
                                db,
                                self.start,
                                connected_at=connected_at,
                                transcripts=transcripts,
                                events=events,
                                transcript_complete=transcript_complete,
                                content_truncated=content_truncated,
                                end=end,
                                before_execute=lambda: enter_phase("snapshot_sql"),
                            )
                        enter_phase("commit")
                        await db.commit()
                        self.admitted = True
                except Exception:
                    write_failed_phase = phase
                    raise
                finally:
                    enter_phase("session_cleanup")
        except Exception as exc:
            self.dirty = True
            self.persistence_failed_attempts += 1
            failed_phase = write_failed_phase or phase
            enter_phase("failed")
            self.logger.warning(
                f"conversation.{operation}_failed",
                error_type=type(exc).__name__,
                sqlstate=getattr(exc.orig, "sqlstate", None)
                if isinstance(exc, DBAPIError)
                else None,
                phase=failed_phase,
                elapsed_ms=round((monotonic() - start) * 1000),
                phase_ms={key: round(ms) for key, ms in timings.items()},
                attempt=attempt,
                retryable=transient_database_failure(exc),
            )
            raise
        enter_phase("done")
        log = self.logger.debug if end is None else self.logger.info
        log(
            f"conversation.{operation}_saved",
            elapsed_ms=round((monotonic() - start) * 1000),
            phase_ms={key: round(ms) for key, ms in timings.items()},
            attempt=attempt,
        )

    async def flush_periodically(self) -> None:
        failures = 0
        interval = FLUSH_SECONDS
        while not self.stop.is_set():
            try:
                await self.flush(failures + 1)
            except Exception as exc:
                if not transient_database_failure(exc):
                    return
                failures += 1
                interval = min(interval * 2, MAX_PROGRESS_BACKOFF_SECONDS)
            else:
                failures = 0
                interval = FLUSH_SECONDS
            try:
                async with asyncio.timeout(interval):
                    await self.stop.wait()
            except TimeoutError:
                pass

    async def finish(
        self,
        definition: AgentDefinition,
        state: State,
        status: str,
        reason: str,
        ended_at: datetime,
    ) -> None:
        self.stop.set()
        await self.worker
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
            metrics["usage"] = dict(self.usage)
        if self.first_audio_ms is not None:
            metrics["first_audio_ms"] = self.first_audio_ms
        if self.latency_count:
            metrics["average_response_latency_ms"] = round(
                self.latency_sum / self.latency_count
            )
            metrics["response_latency_samples"] = self.latency_count
        if self.response_observations:
            metrics["response_observations"] = self.response_observations
        end = ConversationEnd(ended_at, status, reason, facts, outcome, metrics)
        transcript_complete = (
            status == "completed"
            and not self.truncated
            and not self.missing_transcripts
            and bool(self.transcripts)
            and self.spoken_responses
            <= {row["response_id"] for row in self.transcripts}
            and all(
                row.get("transcription_status", "completed") == "completed"
                and (
                    row["speaker"] != "assistant"
                    or self.delivery.get(row["response_id"]) == "delivered"
                )
                for row in self.transcripts
            )
        )
        for attempt in range(1, FINAL_ATTEMPTS + 1):
            snapshot = replace(
                end,
                metrics={
                    **metrics,
                    "persistence_failed_attempts": self.persistence_failed_attempts,
                },
            )
            try:
                await self.flush(
                    attempt, end=snapshot, transcript_complete=transcript_complete
                )
                return
            except Exception as exc:
                if attempt == FINAL_ATTEMPTS or not transient_database_failure(exc):
                    self.logger.error(
                        "conversation.finalize_exhausted", attempts=attempt
                    )
                    return
                await asyncio.sleep(FINAL_RETRY_SECONDS * attempt)

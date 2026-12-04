import asyncio
from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from baka_chan.core.config import DatabaseSettings
from baka_chan.engine.session import Fact, State
from baka_chan.persistence.conversations import ConversationStart
from baka_chan.policies.lap import lap_definition
from baka_chan.voice import capture


def session_mock() -> MagicMock:
    db = MagicMock(spec=AsyncSession)
    db.__aenter__.return_value = db
    return db


@pytest.mark.asyncio
@pytest.mark.parametrize("transcription_status", ["completed", "unreliable"])
async def test_slow_progress_drains_before_atomic_terminal_retry(
    monkeypatch, transcription_status: str
) -> None:
    monkeypatch.setattr(capture, "FINAL_RETRY_SECONDS", 0)
    progress_started = asyncio.Event()
    release_progress = asyncio.Event()
    progress_db, failed_db, retry_db = (session_mock() for _ in range(3))
    logger = MagicMock()
    factory = MagicMock(
        spec=async_sessionmaker, side_effect=[progress_db, failed_db, retry_db]
    )

    async def slow_progress(statement) -> MagicMock:
        if statement.is_update:
            progress_started.set()
            await release_progress.wait()
        return MagicMock()

    progress_db.execute.side_effect = slow_progress
    failed_db.commit.side_effect = TimeoutError
    started = datetime.now(UTC)
    current = capture.ConversationCapture(
        factory,
        ConversationStart(
            uuid4(), "owner", "tenant", uuid4(), "Agent", 1, "hi-Latn", started
        ),
        logger,
        DatabaseSettings(database_url=None),
    )
    current.observe("ready", {})
    current.observe(
        "capture_transcript",
        {
            "id": "1",
            "speaker": "user",
            "text": "नमस्ते",
            "transcription_status": transcription_status,
            "provider_language": "hi",
        },
    )
    async with asyncio.timeout(2):
        await progress_started.wait()
        current.observe(
            "capture_transcript",
            {"id": "2", "speaker": "assistant", "text": "नमस्ते, how are you?"},
        )
        current.observe("capture_delivery", {"id": "2", "status": "delivered"})
        current.observe(
            "capture_latency",
            {
                "id": "2",
                "has_turn": True,
                "turn_number": 3,
                "has_ingress": True,
                "first_audio_ms": 430,
                "audio_ingress_to_send_ms": 36,
            },
        )
        current.observe(
            "capture_latency",
            {
                "id": "2",
                "has_turn": False,
                "has_ingress": False,
                "first_audio_ms": 0,
                "audio_ingress_to_send_ms": 0,
            },
        )
        finishing = asyncio.create_task(
            current.finish(
                lap_definition(),
                State(facts={"test": Fact("value", True, "1", 1)}),
                "completed",
                "policy",
                datetime.now(UTC),
            )
        )
        try:
            await asyncio.sleep(0)
            assert factory.call_count == 1
            assert not finishing.done()
        finally:
            release_progress.set()
            await finishing

    progress_db.commit.assert_awaited_once()
    assert progress_db.execute.await_count == 2
    assert factory.call_count == 3
    failed_db.commit.assert_awaited_once()
    retry_db.commit.assert_awaited_once()
    for failed_attempts, db in enumerate((failed_db, retry_db)):
        db.execute.assert_awaited_once()
        snapshot = db.execute.await_args.args[0].compile().params
        assert snapshot["status"] == "completed"
        assert snapshot["transcript_complete"] is (transcription_status == "completed")
        assert snapshot["facts"] == {"test": {"value": "value", "confirmed": True}}
        assert snapshot["metrics"] == {
            "first_audio_ms": 430,
            "average_response_latency_ms": 430,
            "response_latency_samples": 1,
            "response_observations": [
                {
                    "turn_number": 3,
                    "response_latency_ms": 430,
                    "audio_forwarding_ms": 36,
                }
            ],
            "persistence_failed_attempts": failed_attempts,
        }
        assert [row["text"] for row in snapshot["transcripts"]] == [
            "नमस्ते",
            "नमस्ते, how are you?",
        ]
        assert (
            snapshot["transcripts"][0]["transcription_status"] == transcription_status
        )
        assert snapshot["transcripts"][0]["provider_language"] == "hi"
    assert logger.warning.call_args.kwargs["phase"] == "commit"
    assert logger.info.call_args.kwargs["attempt"] == 2
    assert logger.info.call_args.kwargs["phase_ms"].keys() == {
        "snapshot_prepare",
        "pool_acquisition",
        "snapshot_sql",
        "commit",
        "session_cleanup",
    }
    assert current.worker.done()


def test_retry_classification_uses_database_error_state() -> None:
    lock_timeout = type("LockTimeout", (Exception,), {"sqlstate": "55P03"})()
    access_denied = type("AccessDenied", (Exception,), {"sqlstate": "42501"})()
    assert capture.transient_database_failure(
        OperationalError(None, None, lock_timeout)
    )
    assert not capture.transient_database_failure(
        OperationalError(None, None, access_denied)
    )


@pytest.mark.asyncio
async def test_transcripts_follow_turn_order_when_provider_finalizes_late() -> None:
    started = datetime.now(UTC)
    current = capture.ConversationCapture(
        MagicMock(spec=async_sessionmaker),
        ConversationStart(
            uuid4(), "owner", "tenant", uuid4(), "Agent", 1, "hi-Latn", started
        ),
        MagicMock(),
        DatabaseSettings(database_url=None),
    )
    try:
        current.observe("capture_turn", {"id": "turn"})
        assistant = {"id": "reply", "speaker": "assistant", "text": "हाँ, absolutely."}
        current.observe("capture_transcript", assistant)
        current.observe("capture_response", {"id": "reply", "turn_id": "turn"})
        current.observe("capture_transcript", assistant)
        current.observe("capture_delivery", {"id": "reply", "status": "interrupted"})
        for utterance in ("", "नमस्ते, can you help?"):
            current.observe(
                "capture_transcript",
                {
                    "id": "turn",
                    "speaker": "user",
                    "text": utterance,
                    "turn_id": "turn",
                },
            )

        user, reply = current.transcript_snapshot()
        assert (user["sequence"], reply["sequence"]) == (1, 2)
        assert user["text"] == "नमस्ते, can you help?"
        assert reply["turn_id"] == "turn"
        assert reply["delivery"] == "interrupted"
        assert not current.missing_transcripts
    finally:
        current.worker.cancel()
        await asyncio.gather(current.worker, return_exceptions=True)

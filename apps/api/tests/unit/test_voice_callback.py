import pytest

from baka_chan.engine.session import State
from baka_chan.policies.lap import lap_definition
from baka_chan.policies.voice import evidence_arguments


@pytest.mark.parametrize(
    ("transcript", "accepted"),
    [
        ("Please call me tomorrow at ten a.m.", True),
        ("Please call me tomorrow at eleven a.m.", False),
        ("Do not call me tomorrow at ten a.m.", False),
        ("The office opens tomorrow at ten a.m.", False),
    ],
)
def test_callback_grounds_normalized_time(transcript: str, accepted: bool) -> None:
    proposal: dict[str, object] = {"preferred_time": "tomorrow at 10 AM"}
    assert evidence_arguments(
        lap_definition(),
        State(stage="ask:property_type"),
        "schedule_callback",
        proposal,
        transcript,
    ) == (proposal if accepted else None)

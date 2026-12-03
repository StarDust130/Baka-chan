import pytest
from pydantic import ValidationError

from baka_chan.engine.session import Callback, State
from baka_chan.policies.lap import LapPolicy, lap_definition


def test_callback_tool_records_requested_time_and_ends_screening() -> None:
    policy = LapPolicy(lap_definition())
    state = policy.apply(
        State(stage="ask:property_type"),
        "schedule_callback",
        Callback(preferred_time="Tomorrow at 10 AM"),
        "caller-turn",
    )
    assert state.outcome == "callback_requested"
    assert state.callback_time == "Tomorrow at 10 AM"


@pytest.mark.parametrize(
    "arguments",
    [
        {},
        {"preferred_time": ""},
        {"preferred_time": 10},
        {"preferred_time": "Tomorrow at 10 AM", "evidence": "Call me tomorrow"},
    ],
)
def test_callback_tool_rejects_invalid_arguments(arguments: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Callback.model_validate(arguments)

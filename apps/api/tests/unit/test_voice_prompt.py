import pytest

from baka_chan.policies.lap import lap_definition
from baka_chan.policies.prompt import LAP_PROMPT_V1, voice_instructions
from baka_chan.policies.voice import redact


@pytest.mark.parametrize("inbound", [False, True], ids=["outbound", "inbound"])
def test_voice_prompt_requires_end_tool_before_farewell(inbound: bool) -> None:
    definition = lap_definition("hi-Latn")
    instructions = " ".join(
        voice_instructions(
            definition, definition.allowed_tools, inbound=inbound
        ).split()
    )

    assert (
        "At any stage, a clear loan refusal, opt-out, request to stop or intentional "
        'goodbye requires end_session(reason="declined") immediately, before the farewell.'
    ) in instructions
    assert (
        "Once a terminal tool is accepted, say the goodbye once and stop without "
        "follow-up questions or another tool call."
    ) in instructions


def test_active_lap_voice_prompt_matches_repair_and_termination_contracts() -> None:
    definition = lap_definition("hi-Latn")
    instructions = " ".join(
        voice_instructions(definition, definition.allowed_tools).split()
    )

    assert "submit integer rupees" in instructions
    assert "correct only that operation once" in instructions
    assert "never ask the caller to repeat it" in instructions
    assert 'end_session(reason="customer_hangup")' in instructions
    assert "a plain yes, no or okay" in instructions
    assert "say the goodbye once and stop" in instructions
    assert "without follow-up questions or another tool call" in instructions


def test_default_lap_voice_prompt_uses_neutral_contextual_hinglish() -> None:
    definition = lap_definition("hi-Latn")
    assert definition.instructions == LAP_PROMPT_V1

    instructions = " ".join(
        voice_instructions(definition, definition.allowed_tools).split()
    )

    assert "everyday Indian Hinglish with female grammar" in instructions
    assert "मैं बता सकती हूँ" in instructions
    assert (
        "Never assume the caller's gender, spouse, family relationships or circumstances"
        in (instructions)
    )
    assert "including clear indirect answers" in instructions
    assert "Ask a focused question only about the part that is genuinely unclear" in (
        instructions
    )


def test_transcript_redacts_labelled_otp_and_pin_but_keeps_loan_amount() -> None:
    assert redact("OTP is 123456, PIN: 4321, loan amount 5000") == (
        "[redacted], [redacted], loan amount 5000"
    )

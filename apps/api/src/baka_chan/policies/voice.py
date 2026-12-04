"""Voice policy guards and redacted diagnostics."""

import re
from collections.abc import Mapping

from baka_chan.agents.schemas import AgentDefinition
from baka_chan.engine.session import State

PRIVATE_TEXT = re.compile(
    r"(?i)\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b|"
    r"(?<!\w)(?:\+?\d[ .-]?){10,}(?!\w)|"
    r"\b(?:OTP|PIN)\s*(?:(?:is|code)\s*|[:=-]\s*){0,2}\d{4,8}(?!\w)|"
    r"\b[A-Z]{5}\d{4}[A-Z]\b|\b(?:sk|ek)[_-][A-Za-z0-9_-]{12,}\b"
)


def redact(text: str) -> str:
    return PRIVATE_TEXT.sub("[redacted]", text)


def voice_tool_rejection(
    definition: AgentDefinition,
    tool: str,
    turn_stage: str,
    current_stage: str,
    *,
    repairing: bool = False,
) -> str | None:
    if definition.policy_key != "aangan-lap-v1":
        return None
    if tool == "search_knowledge" and current_stage == "identify":
        return "identity_required"
    decision_stage = {
        "verify_customer": "identify",
        "offer_response": "offer",
        "accept_cap": "confirm_cap",
    }.get(tool)
    if decision_stage is not None and turn_stage != decision_stage:
        # A first-time decision still needs the caller's original turn to match
        # the decision stage. Only a bounded repair of a previously rejected
        # technical proposal may use a stage advanced by another tool.
        if not (repairing and current_stage == decision_stage):
            return "wrong_question"
    return None


def state_summary(state: State, fields: Mapping[str, str]) -> dict[str, object]:
    """Only fixed public field keys and confirmation status enter diagnostics."""
    return {
        "revision": state.revision,
        "stage": state.stage,
        "outcome": state.outcome,
        "knowledge_status": state.knowledge_status,
        "facts": {
            key: {
                "confirmed": fact.confirmed,
                "value": fact.value if type(fact.value) is bool else "[redacted]",
            }
            for key, fact in state.facts.items()
            if key in fields
        },
        "issues": [
            {
                "field": issue.field if issue.field in fields else "unknown",
                "code": issue.code,
            }
            for issue in state.issues
        ],
    }

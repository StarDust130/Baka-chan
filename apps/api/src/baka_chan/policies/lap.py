"""Aangan's preliminary screening policy for synthetic demonstration sessions."""

from collections.abc import Mapping
from dataclasses import replace
from types import MappingProxyType
from typing import Literal

from baka_chan.agents.schemas import AgentDefinition, DefinitionModel, StructuredField
from baka_chan.engine.session import (
    Answer,
    Callback,
    Collect,
    CollectionPolicy,
    End,
    Fact,
    Rejected,
    State,
    Value,
)
from baka_chan.policies.prompt import LAP_PROMPT_V1

CAP = 7_500_000
FIELDS = {
    "property_type": "string",
    "ownership": "string",
    "original_documents": "boolean",
    "loan_amount": "integer",
    "occupation": "string",
    "income_mode": "string",
    "market_value": "integer",
    "tenure": "integer",
}
CHOICES = {
    "property_type": {"residential", "commercial", "industrial", "agricultural"},
    "ownership": {"sole", "joint"},
    "occupation": {"salaried", "self-employed", "unemployed"},
    "income_mode": {"bank", "cash", "mixed", "no_income"},
}


class Decision(DefinitionModel):
    answer: bool


class Transfer(DefinitionModel):
    reason: Literal["existing_loan", "reduce_emi"]


class LapPolicy(CollectionPolicy):
    tools = MappingProxyType(
        {
            **CollectionPolicy.tools,
            "verify_customer": Decision,
            "offer_response": Decision,
            "accept_cap": Decision,
            "request_transfer": Transfer,
        }
    )

    def __init__(self, definition: AgentDefinition):
        super().__init__(definition)
        if self.fields != FIELDS or set(self.required) != set(FIELDS):
            raise Rejected("LAP requires the full eligibility schema")

    def start(self, definition: AgentDefinition) -> State:
        return State(stage="identify")

    def validate(self, key: str, value: Value) -> None:
        super().validate(key, value)
        if key in CHOICES and value not in CHOICES[key]:
            raise Rejected("Unsupported answer")
        if (
            key in {"market_value", "loan_amount"}
            and isinstance(value, int)
            and value <= 0
        ):
            raise Rejected("Clarify the amount")

    def next_stage(self, facts: Mapping[str, Fact]) -> str:
        for key in FIELDS:
            fact = facts.get(key)
            if not fact or not fact.confirmed or fact.value == "mixed":
                return "ask:" + key
        return "ready"

    def apply(
        self, state: State, tool: str, args: DefinitionModel, evidence: str
    ) -> State:
        if isinstance(args, (End, Callback)):
            return super().apply(state, tool, args, evidence)
        if (
            tool == "verify_customer"
            and isinstance(args, Decision)
            and state.stage == "identify"
        ):
            return (
                replace(state, stage="offer")
                if args.answer
                else replace(state, outcome="wrong_person")
            )
        if state.stage == "identify":
            raise Rejected("Confirm identity first")
        if isinstance(args, Transfer):
            return replace(state, outcome="transfer_requested")
        if (
            tool == "offer_response"
            and state.stage == "offer"
            and isinstance(args, Decision)
        ):
            return (
                replace(state, stage=self.next_stage({}))
                if args.answer
                else replace(state, outcome="declined")
            )
        if state.stage == "offer":
            raise Rejected("Wait for interest")
        if (
            state.stage == "confirm_cap"
            and isinstance(args, Collect)
            and "loan_amount" in args.answers
        ):
            raise Rejected("Obtain the explicit cap decision first")
        if (
            tool == "accept_cap"
            and state.stage == "confirm_cap"
            and isinstance(args, Decision)
        ):
            if not args.answer:
                return replace(state, outcome="declined")
            args = Collect(
                answers={
                    "loan_amount": Answer(value=CAP, confirmed=True, correction=True)
                }
            )
            tool = "collect_information"
        if tool == "handoff" and state.stage == "ready":
            return replace(state, outcome="qualified")
        result = super().apply(state, tool, args, evidence)
        values = {k: f.value for k, f in result.facts.items() if f.confirmed}
        tenure = values.get("tenure")
        eligibility_checks = (
            ("agricultural_property", values.get("property_type") == "agricultural"),
            ("missing_original_documents", values.get("original_documents") is False),
            ("unemployed", values.get("occupation") == "unemployed"),
            (
                "unsupported_income_mode",
                values.get("income_mode") in {"cash", "no_income"},
            ),
            ("unsupported_tenure", isinstance(tenure, int) and not 3 <= tenure <= 15),
        )
        reasons = tuple(reason for reason, failed in eligibility_checks if failed)
        if reasons:
            return replace(result, outcome="ineligible", outcome_reasons=reasons)
        amount = values.get("loan_amount")
        if isinstance(amount, int) and amount > CAP:
            return replace(result, stage="confirm_cap")
        return result


def lap_definition(language: str = "en") -> AgentDefinition:
    return AgentDefinition(
        name="Asha",
        company_name="Aangan Capital",
        gender="female",
        language=language,
        instructions=LAP_PROMPT_V1,
        policy_key="aangan-lap-v1",
        allowed_tools=list(LapPolicy.tools),
        structured_fields=[
            StructuredField(key=k, description=k.replace("_", " "), type=v)
            for k, v in FIELDS.items()
        ],
    )

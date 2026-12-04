"""Aangan's preliminary screening policy for synthetic demonstration sessions."""

import re
from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal, InvalidOperation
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
    FieldIssue,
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

# Only unambiguous representations are converted. Values outside these aliases
# remain unchanged and receive explicit supported-value feedback.
CATEGORY_ALIASES = {
    "property_type": {
        "residential": "residential",
        "flat": "residential",
        "apartment": "residential",
        "house": "residential",
        "commercial": "commercial",
        "commercial property": "commercial",
        "shop": "commercial",
        "office": "commercial",
        "industrial": "industrial",
        "industrial property": "industrial",
        "factory": "industrial",
        "warehouse": "industrial",
        "agricultural": "agricultural",
        "agriculture": "agricultural",
        "agricultural land": "agricultural",
    },
    "ownership": {
        "sole": "sole",
        "solely": "sole",
        "alone": "sole",
        "single": "sole",
        "only me": "sole",
        "joint": "joint",
        "jointly": "joint",
        "together": "joint",
        "co owned": "joint",
        "coowner": "joint",
        "coowned": "joint",
    },
    "occupation": {
        "salaried": "salaried",
        "salaried employee": "salaried",
        "employee": "salaried",
        "job": "salaried",
        "self employed": "self-employed",
        "selfemployed": "self-employed",
        "self employment": "self-employed",
        "business": "self-employed",
        "business owner": "self-employed",
        "unemployed": "unemployed",
        "no job": "unemployed",
    },
    "income_mode": {
        "bank": "bank",
        "bank transfer": "bank",
        "bank account": "bank",
        "salary account": "bank",
        "cash": "cash",
        "cash only": "cash",
        "mixed": "mixed",
        "both": "mixed",
        "no income": "no_income",
        "none": "no_income",
    },
}
AMOUNT_UNITS = {
    "lakh": 100_000,
    "lakhs": 100_000,
    "lac": 100_000,
    "lacs": 100_000,
    "लाख": 100_000,
    "crore": 10_000_000,
    "crores": 10_000_000,
    "cr": 10_000_000,
    "करोड़": 10_000_000,
}
AMOUNT_PATTERN = re.compile(
    r"^(?:₹|rs\.?|inr)?\s*"
    r"((?:\d{1,2}(?:,\d{2})+,\d{3}|\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*"
    rf"({'|'.join(AMOUNT_UNITS)})?\s*(?:rupees?|rs\.?|inr|रुपये|रुपए)?$"
)
TENURE_PATTERN = re.compile(r"^(\d+(?:\.\d+)?)\s*(?:years?|yrs?|saal|sal|वर्ष|साल)?$")


def _words(value: str) -> str:
    return " ".join(
        value.strip().casefold().replace("_", " ").replace("-", " ").split()
    )


def _whole_number(value: Value) -> Value:
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if not isinstance(value, str):
        return value
    match = TENURE_PATTERN.fullmatch(value.strip().casefold())
    if match is None:
        return value
    try:
        number = Decimal(match.group(1))
    except InvalidOperation:
        return value
    return int(number) if number == number.to_integral_value() else value


def _amount(value: Value) -> Value:
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if not isinstance(value, str):
        return value
    match = AMOUNT_PATTERN.fullmatch(value.strip().casefold())
    if match is None:
        return value
    try:
        number = Decimal(match.group(1).replace(",", ""))
    except InvalidOperation:
        return value
    numerator, denominator = number.as_integer_ratio()
    rupees, fraction = divmod(
        numerator * AMOUNT_UNITS.get(match.group(2) or "", 1), denominator
    )
    return rupees if not fraction else value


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

    def normalize(self, key: str, value: Value) -> Value:
        if key in {"market_value", "loan_amount"}:
            return _amount(value)
        if key == "tenure":
            return _whole_number(value)
        if key in CHOICES and isinstance(value, str):
            return CATEGORY_ALIASES[key].get(_words(value), _words(value))
        return value

    def issue(self, key: str, value: Value) -> FieldIssue | None:
        problem = super().issue(key, value)
        if problem is not None:
            return problem
        if key in CHOICES and value not in CHOICES[key]:
            supported = tuple(sorted(CHOICES[key]))
            return FieldIssue(
                key,
                "invalid_value",
                f'"{key}" must be one of: {", ".join(supported)}.',
                supported=supported,
            )
        if key in {"market_value", "loan_amount"} and isinstance(value, int):
            if value <= 0:
                return FieldIssue(
                    key,
                    "invalid_value",
                    f'"{key}" expects a positive integer amount in rupees.',
                    expected="positive integer rupees",
                )
        if key == "tenure" and isinstance(value, int) and value <= 0:
            return FieldIssue(
                key,
                "invalid_value",
                '"tenure" expects a positive whole number of years.',
                expected="positive whole number of years",
            )
        return None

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
                replace(state, stage="offer", issues=())
                if args.answer
                else replace(state, outcome="wrong_person", issues=())
            )
        if state.stage == "identify":
            raise Rejected("Confirm identity first")
        if isinstance(args, Transfer):
            return replace(state, outcome="transfer_requested", issues=())
        if (
            tool == "offer_response"
            and state.stage == "offer"
            and isinstance(args, Decision)
        ):
            return (
                replace(state, stage=self.next_stage({}), issues=())
                if args.answer
                else replace(state, outcome="declined", issues=())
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
                return replace(state, outcome="declined", issues=())
            args = Collect(
                answers={
                    "loan_amount": Answer(value=CAP, confirmed=True, correction=True)
                }
            )
            tool = "collect_information"
        if tool == "handoff" and state.stage == "ready":
            return replace(state, outcome="qualified", issues=())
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
            return replace(
                result,
                outcome="ineligible",
                outcome_reasons=reasons,
                issues=(),
            )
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

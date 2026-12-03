"""Policy-controlled speech and evidence checks shared by voice transports."""

import re
import unicodedata
from collections.abc import Mapping

from baka_chan.agents.schemas import AgentDefinition
from baka_chan.engine.session import Collect, State, Value
from baka_chan.knowledge.library import Passage
from baka_chan.policies.prompt import lap_turn

DEMO_CUSTOMER = "Demo Customer"
LAP_POLICY = "aangan-lap-v1"
IDENTITY_GREETINGS = {"hello", "hi", "hey", "namaste", "नमस्ते", "नमस्कार"}

# Exact response cues keep a provider from promoting a question or a probable
# transcription into a business decision.
YES = {
    "yes",
    "yeah",
    "yes please",
    "हाँ",
    "हां",
    "जी",
    "जी हाँ",
    "जी हां",
    "haan",
    "han",
    "haan ji",
    "ji haan",
}
NO = {
    "no",
    "no thanks",
    "नहीं",
    "जी नहीं",
    "nahi",
    "nahin",
    "ji nahi",
    "nahi ji",
    "नहीं धन्यवाद",
}
DECLINE_CALL = {
    "i am not interested",
    "i m not interested",
    "not interested",
    "मुझे दिलचस्पी नहीं है",
}
END_CALL = {
    "bye",
    "goodbye",
    "please end the call",
    "please hang up",
    "end the call",
    "hang up",
    "फोन रखिए",
    "कॉल बंद करें",
}

LAP_VALUES: dict[str, tuple[str, ...]] = {
    "residential": ("residential", "house", "flat", "apartment", "घर", "फ्लैट", "आवासीय"),
    "commercial": ("commercial", "shop", "office", "दुकान", "व्यावसायिक", "कमर्शियल"),
    "industrial": ("industrial", "factory", "फ़ैक्टरी", "फैक्ट्री", "औद्योगिक"),
    "agricultural": ("agricultural", "farmland", "farm land", "खेती", "कृषि"),
    "sole": ("sole", "alone", "only my name", "my name alone", "अकेले", "सिर्फ मेरे नाम"),
    "joint": ("joint", "jointly", "together", "साझा", "संयुक्त", "जॉइंट"),
    "salaried": ("salaried", "salary", "job", "नौकरी", "वेतन", "सैलरी"),
    "self-employed": (
        "self employed",
        "own business",
        "business",
        "अपना काम",
        "व्यापार",
        "बिजनेस",
    ),
    "bank": ("bank", "bank transfer", "बैंक", "खाते"),
    "cash": ("cash", "नकद", "कैश"),
    "mixed": ("mixed", "both", "दोनों"),
}
LAP_CHOICES = {
    "property_type": {"residential", "commercial", "industrial", "agricultural"},
    "ownership": {"sole", "joint"},
    "occupation": {"salaried", "self-employed"},
    "income_mode": {"bank", "cash", "mixed"},
}
NEGATION = {"no", "not", "neither", "never", "नहीं", "नही", "मत", "nahi", "nahin"}
DOCS_YES = {
    "yes i have them",
    "i have them",
    "i have the original documents",
    "yes i have the original documents",
    "i have the originals",
    "मेरे पास मूल कागज़ हैं",
    "मेरे पास मूल कागजात हैं",
}
DOCS_NO = {
    "i do not have them",
    "i do not have the original documents",
    "i do not have the originals",
    "i don t have the original documents",
    "मेरे पास मूल कागज़ नहीं हैं",
    "मूल कागज़ नहीं हैं",
}

NUMBER_WORDS = {
    word: n
    for n, word in enumerate(
        (
            "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
            "fifteen sixteen seventeen eighteen nineteen"
        ).split()
    )
} | {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
    "एक": 1,
    "दो": 2,
    "तीन": 3,
    "चार": 4,
    "पाँच": 5,
    "पांच": 5,
    "छह": 6,
    "सात": 7,
    "आठ": 8,
    "नौ": 9,
    "दस": 10,
    "ग्यारह": 11,
    "बारह": 12,
    "तेरह": 13,
    "चौदह": 14,
    "पंद्रह": 15,
    "सोलह": 16,
    "सत्तर": 70,
    "पचहत्तर": 75,
    "अस्सी": 80,
    "नब्बे": 90,
}
MULTIPLIER = {
    "lakh": 100_000,
    "lakhs": 100_000,
    "lac": 100_000,
    "लाख": 100_000,
    "crore": 10_000_000,
    "crores": 10_000_000,
    "करोड़": 10_000_000,
    "करोड़": 10_000_000,
    "million": 1_000_000,
    "thousand": 1_000,
}
NUMBER_PATTERN = re.compile(
    r"(?<![\w\-−])(?P<number>\d+(?:[.,]\d+)*|"
    + "|".join(NUMBER_WORDS)
    + r")(?P<unit>\s+(?:"
    + "|".join(MULTIPLIER)
    + r"))?(?!\w)"
)

FAQ = re.compile(r"^(?:Q|Question):\s*(.+?)[?।]?\s+(?:A|Answer):\s*(.+)$", re.I)
PRIVATE_TEXT = re.compile(
    r"(?i)\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b|"
    r"(?<!\w)(?:\+?\d[ .-]?){10,}(?!\w)|"
    r"\b[A-Z]{5}\d{4}[A-Z]\b|\b(?:sk|ek)[_-][A-Za-z0-9_-]{12,}\b"
)
ROMAN_HINDI = frozenset(
    "haan han nahi nahin namaste aap mujhe mera meri mere hum hai hain hoon kya "
    "kaise kitna kitni kijiye bataye bataiye paas chahiye accha achha abhi".split()
)


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text.casefold())
    return " ".join(
        "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in text).split()
    )


def redact(text: str) -> str:
    return PRIVATE_TEXT.sub("[redacted]", text)


def voice_uses_hindi(language: str, transcript: str = "") -> bool:
    if language != "hi-Latn" and language.split("-", 1)[0] == "hi":
        return True
    if any("\u0900" <= char <= "\u097f" for char in transcript):
        return True
    return language == "hi-Latn" and bool(
        ROMAN_HINDI.intersection(normalize(transcript).split())
    )


def lap_transcript_supported(transcript: str) -> bool:
    letters = [char for char in transcript if char.isalpha()]
    return not letters or any(
        char.isascii() or "\u0900" <= char <= "\u097f" for char in letters
    )


def direct_decision(
    definition: AgentDefinition, state: State, transcript: str
) -> tuple[str, dict[str, object]] | None:
    parsed = normalize(transcript)
    if "?" in unicodedata.normalize("NFKC", transcript):
        return None
    if parsed in END_CALL | DECLINE_CALL:
        return "end_session", {
            "reason": "declined" if parsed in DECLINE_CALL else "incomplete"
        }
    if definition.policy_key != LAP_POLICY:
        return None
    tool = {
        "identify": "verify_customer",
        "offer": "offer_response",
        "confirm_cap": "accept_cap",
    }.get(state.stage)
    if tool == "verify_customer":
        # Strip an optional greeting/affirmation only before an explicit
        # self-identification. Reject additional clauses and conflicting cues.
        identity = re.sub(r"^(?:(?:hello|hi|yes|yeah|जी|हाँ|हां|ji|haan) )+", "", parsed)
        if identity in {
            "speaking",
            "that s me",
            "that is me",
            "this is me",
            "that s right",
            "you re speaking with demo customer",
            "i am demo customer",
            "i m demo customer",
            "मैं बोल रहा हूँ",
            "मैं बोल रही हूँ",
            "मैं ही बोल रहा हूँ",
            "मैं ही बोल रही हूँ",
            "मैं ही हूँ",
            "main bol raha hoon",
            "main bol rahi hoon",
            "this is demo customer",
        }:
            return tool, {"answer": True}
        if parsed in {"wrong number", "wrong person", "गलत नंबर"}:
            return tool, {"answer": False}
    if tool == "accept_cap" and parsed in {"yes that works", "that works"}:
        return tool, {"answer": True}
    if tool == "offer_response" and parsed in {
        "yes go ahead",
        "yes interested",
        "हाँ मुझे दिलचस्पी है",
        "हां आगे बढ़िए",
        "yes i am interested",
        "yes i m interested",
        "i am interested",
        "i m interested",
        "haan mujhe interest hai",
        "mujhe interest hai",
        "हाँ मुझे रुचि है",
        "हाँ मुझे इंटरेस्ट है",
        "हाँ मुझे interest है",
        "मुझे दिलचस्पी है",
    }:
        return tool, {"answer": True}
    if tool and parsed in YES | NO:
        return tool, {"answer": parsed in YES}
    # Use the same evidence and policy checks as a provider proposal. A whole
    # answer matching the pending category needs no extra inference round trip.
    field = state.stage.removeprefix("ask:")
    for choice in LAP_CHOICES.get(field, ()):
        if any(parsed == normalize(alias) for alias in LAP_VALUES[choice]):
            return "collect_information", {
                "answers": {field: {"value": choice, "confirmed": True}}
            }
    if field in {"loan_amount", "market_value", "tenure"}:
        phrase = (
            unicodedata.normalize("NFKC", transcript.casefold())
            .strip()
            .rstrip(".।")
            .strip()
        )
        if field == "tenure":
            phrase = re.sub(r" (?:years?|साल|वर्ष)$", "", phrase)
        number = NUMBER_PATTERN.fullmatch(phrase)
        if number and (not number["unit"] or field != "tenure"):
            # Require valid integer grouping before removing comma separators.
            raw = number["number"]
            if "," not in raw or re.fullmatch(
                r"\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3}", raw
            ):
                values = _numbers(phrase)
                if len(values) == 1:
                    value = values.pop()
                    if 0 < value <= 1_000_000_000 and int(value) == value:
                        return "collect_information", {
                            "answers": {field: {"value": int(value), "confirmed": True}}
                        }
    if field == "original_documents" and parsed in YES | NO | DOCS_YES | DOCS_NO:
        return "collect_information", {
            "answers": {field: {"value": parsed in YES | DOCS_YES, "confirmed": True}}
        }
    return None


def faq_answer(
    state: State, transcript: str, pinned_passages: tuple[Passage, ...]
) -> str | None:
    """Only a curated, unambiguous exact FAQ match is eligible for speech."""
    query = normalize(transcript)
    answers: set[str] = set()
    eligible = False
    for passage in pinned_passages:
        match = FAQ.fullmatch(passage.text)
        if match and query == normalize(match[1]):
            answers.add(match[2].strip())
            eligible |= passage in state.sources
    if not eligible or len(answers) != 1:
        return None
    answer = answers.pop()
    if (
        len(answer) > 450
        or any(c in answer for c in "<>[]")
        or redact(answer) != answer
    ):
        return None
    return answer


def spoken_turn(
    definition: AgentDefinition,
    state: State,
    *,
    opening: bool = False,
    transcript: str = "",
    knowledge_requested: bool = False,
    clarification: bool = False,
    pinned_passages: tuple[Passage, ...] = (),
    hindi_override: bool | None = None,
) -> str:
    hindi = (
        hindi_override
        if hindi_override is not None
        else voice_uses_hindi(definition.language, transcript if not opening else "")
    )
    lap = definition.policy_key == LAP_POLICY
    if knowledge_requested:
        supported = None if lap else faq_answer(state, transcript, pinned_passages)
        return supported or (
            "इस सवाल का पक्का जवाब मेरे पास नहीं है।"
            if hindi
            else "I don’t have a verified answer to that question."
        )
    if lap:
        if state.stage == "offer" and clarification:
            return (
                "ये आपकी प्रॉपर्टी पर पचहत्तर लाख रुपये तक का शुरुआती लोन ऑफ़र है। इसके बारे में आगे बात करें?"
                if hindi
                else "It’s a preliminary loan offer against your property, up to seventy-five lakh rupees. Would you like to explore it?"
            )
        if state.stage == "identify" and clarification and not opening:
            return (
                "क्या मेरी बात डेमो कस्टमर से हो रही है?"
                if hindi
                else f"Am I speaking with {DEMO_CUSTOMER}?"
            )
        line = lap_turn(
            state, "hi" if hindi else "en", "डेमो कस्टमर" if hindi else DEMO_CUSTOMER
        )
        line = (
            line.replace("75 लाख रुपये", "पचहत्तर लाख रुपये")
            if hindi
            else line.replace("₹75 lakh", "seventy-five lakh rupees")
        )
        if clarification and not state.outcome:
            return (
                "माफ़ कीजिए, एक बार फिर बताइए। " if hindi else "Could you repeat that? "
            ) + line
        return line
    if opening:
        name = re.sub(r"[\[\]<>]", "", redact(definition.name))
        return (
            f"नमस्कार, मैं {name} हूँ, एक एआई सहायक। मैं आपकी किस तरह मदद कर सकता हूँ?"
            if hindi
            else f"Hello, I’m {name}, an AI assistant. How can I help?"
        )
    if state.outcome:
        return (
            "आपके समय के लिए धन्यवाद। नमस्कार।"
            if hindi
            else "Thank you for your time. Goodbye."
        )
    if state.stage.startswith("ask:"):
        key = state.stage.removeprefix("ask:")
        label = next(
            (f.description for f in definition.structured_fields if f.key == key), key
        )
        label = re.sub(r"[\[\]<>]", "", redact(label))
        return f"कृपया {label} बताएं।" if hindi else f"Could you tell me your {label}?"
    return (
        "क्या मैं किसी और चीज़ में मदद कर सकता हूँ?"
        if hindi
        else "Is there anything else I can help with?"
    )


def _contains(text: str, value: str) -> bool:
    value = normalize(value)
    return bool(value) and f" {value} " in f" {text} "


def _numbers(transcript: str) -> set[float]:
    # Parse number words commonly produced in the demo as well as digits.
    text = unicodedata.normalize("NFKC", transcript.casefold())
    for tens, value in NUMBER_WORDS.items():
        if 20 <= value <= 90 and value % 10 == 0 and tens.isascii():
            text = re.sub(
                rf"\b{tens}[ -]+(one|two|three|four|five|six|seven|eight|nine)\b",
                lambda m: str(value + NUMBER_WORDS[m[1]]),
                text,
            )
    numbers: set[float] = set()
    for match in NUMBER_PATTERN.finditer(text):
        raw = match["number"]
        if raw in NUMBER_WORDS:
            amount = NUMBER_WORDS[raw]
        else:
            try:
                amount = float(raw.replace(",", ""))
            except ValueError:
                continue
        numbers.add(amount * MULTIPLIER.get((match["unit"] or "").strip(), 1))
    return numbers


def _supports_value(
    key: str, value: Value, transcript: str, stage: str, lap: bool
) -> bool:
    normalized = normalize(transcript)
    if isinstance(value, bool):
        yes, no = YES, NO
        if lap and key == "original_documents":
            yes, no = yes | DOCS_YES, no | DOCS_NO
        direct = normalized in (yes if value else no) and "?" not in transcript
        # A bare yes/no can only answer the pending field.
        bare = normalized in YES | NO
        return direct and (not bare or stage == f"ask:{key}")

    if (
        set(normalized.split()) & (NEGATION | {"negative", "minus"})
        or "?" in transcript
    ):
        return False
    if isinstance(value, (int, float)):
        # A single amount is bound to its pending field; multi-number turns
        # remain tentative and the agent asks separately for each value.
        # A caller may volunteer the property valuation before we ask for
        # it. Bind the stated price to the asset, never to the requested loan.
        asset_price = key == "market_value" and any(
            (
                re.match(
                    r"\s+(?:की (?:फ़ैक्ट्री|फैक्ट्री)|का मकान)(?:\s|[।.,]|$)",
                    transcript[m.end() :],
                )
                or re.search(
                    r"\b(?:property (?:is )?worth|market value (?:is|of))\s*$",
                    transcript[: m.start()],
                    re.I,
                )
            )
            for m in NUMBER_PATTERN.finditer(transcript.casefold())
        )
        if (stage != f"ask:{key}" and not asset_price) or re.search(
            r"[-−]\s*\d", transcript
        ):
            return False
        if lap and any(
            _contains(normalized, cue)
            for cue in ("maybe", "perhaps", "around", "approximately", "लगभग", "शायद")
        ):
            return False
        if (
            lap
            and key == "tenure"
            and any(_contains(normalized, unit) for unit in MULTIPLIER)
        ):
            return False
        return _numbers(transcript) == {value}
    if lap and key in LAP_CHOICES:
        matching = {
            canonical
            for canonical in LAP_CHOICES[key]
            if any(_contains(normalized, word) for word in LAP_VALUES[canonical])
        }
        if key == "income_mode" and matching >= {"bank", "cash"}:
            return value == "mixed"
        return matching == {value}
    return _contains(normalized, value)


def _callback_words(text: str) -> str:
    normalized = normalize(text)
    normalized = re.sub(r"\b([ap]) m\b", r"\1m", normalized)
    return " ".join(str(NUMBER_WORDS.get(word, word)) for word in normalized.split())


def evidence_arguments(
    definition: AgentDefinition,
    state: State,
    tool: str,
    arguments: dict[str, object],
    transcript: str,
) -> dict[str, object] | None:
    """Keep uncorroborated facts tentative and refuse ambiguous decisions."""
    parsed = normalize(transcript)
    lap = definition.policy_key == LAP_POLICY
    if tool == "end_session":
        decision = direct_decision(definition, state, transcript)
        return decision[1] if decision and decision[0] == tool else None
    if tool == "search_knowledge":
        if not parsed or (lap and state.stage == "identify"):
            return None
        return {"query": transcript[:512]}
    if tool == "collect_information":
        proposal = Collect.model_validate(arguments)
        return {
            "answers": {
                key: answer.model_copy(
                    update={
                        "confirmed": answer.confirmed
                        and _supports_value(
                            key, answer.value, transcript, state.stage, lap
                        ),
                        "correction": answer.correction
                        and any(
                            _contains(parsed, cue)
                            for cue in (
                                "actually",
                                "correction",
                                "i meant",
                                "instead",
                                "दरअसल",
                                "सुधार",
                            )
                        ),
                    }
                ).model_dump(mode="json")
                for key, answer in proposal.answers.items()
            }
        }
    if lap and tool in {"verify_customer", "offer_response", "accept_cap"}:
        decision = direct_decision(definition, state, transcript)
        answer = arguments.get("answer")
        if type(answer) is not bool:
            return None
        payload: dict[str, object] = {"answer": answer}
        if set(arguments) - {"answer", "evidence"}:
            return None
        evidence = arguments.get("evidence")
        if "evidence" in arguments and (
            not isinstance(evidence, str) or normalize(evidence) != parsed
        ):
            return None
        if decision is not None:
            return payload if decision == (tool, payload) else None
        pending = {"identify": "verify_customer", "offer": "offer_response"}
        if (
            pending.get(state.stage) != tool
            or not evidence
            or "?" in unicodedata.normalize("NFKC", transcript)
        ):
            return None
        # The model resolves what the reply refers to. Require an independently
        # observable polarity cue in the bound turn before acting on its reading.
        words = set(parsed.split())
        first = parsed.split()[0] if parsed else ""
        if answer and first in YES and not words.intersection(NO | NEGATION):
            return payload
        if not answer and first in NO and not words.intersection(YES):
            return payload
        return None
    if tool == "schedule_callback":
        preferred = arguments.get("preferred_time")
        if not isinstance(preferred, str) or not _contains(
            _callback_words(transcript), _callback_words(preferred)
        ):
            return None
        if (
            not any(
                _contains(parsed, hint)
                for hint in (
                    "callback",
                    "call back",
                    "call me",
                    "call now",
                    "फोन",
                    "कॉल",
                    "फ़ोन",
                    "बात करना",
                )
            )
            or set(parsed.split()) & NEGATION
        ):
            return None
    if lap and tool == "request_transfer":
        cues = (
            "existing loan",
            "already have a loan",
            "running loan",
            "loan transfer",
            "reduce emi",
            "reduce my emi",
            "lower my emi",
            "ईएमआई कम",
            "ई एम आई कम",
            "पहले से लोन",
            "मौजूदा लोन",
            "लोन चल",
        )
        if (
            not any(_contains(parsed, cue) for cue in cues)
            or set(parsed.split()) & NEGATION
            or "?" in transcript
        ):
            return None
    return arguments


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
    }

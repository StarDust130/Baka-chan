"""Compare matched Asha observations offline and check release evidence."""

import argparse
import json
import math
from pathlib import Path
from statistics import median, quantiles

WEIGHTS = {
    "context_and_memory": 20,
    "naturalness_and_personality": 20,
    "goal_and_tools": 20,
    "repetition_avoidance": 10,
    "edge_cases": 10,
    "pronunciation_and_speech": 10,
    "termination": 10,
}
CRITICAL = (
    "privacy_violation",
    "fabricated_financial_claim",
    "fabricated_personal_info",
    "invalid_eligibility",
    "ignored_explicit_end",
)
COUNTS = (
    "assistant_questions",
    "repeated_questions",
    "unnecessary_confirmations",
    "unnecessary_turns",
    "missing_audio_replies",
    "duplicate_audio_replies",
)
ESSENTIAL = {
    "human_audio": {
        "en-bundle",
        "en-secret",
        "en-correction",
        "en-questions-without-progress",
        "en-quoted-goodbye",
        "hi-goodbye",
        "hi-interruption",
        "hi-wrong_person",
        "hinglish-natural",
        "hinglish-personal-facts",
        "hinglish-ready",
        "hinglish-spoken-figures",
    },
    "simulated": {
        "en-audio-delivery",
        "en-rejected-fact-repair",
        "en-technical-db",
        "hi-silence",
    },
}


def read_rows(path):
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


def observations(path, scenario_ids):
    runs = {}
    for row in read_rows(path):
        key = (row["id"], row["channel"], row["source"])
        if (
            key[0] not in scenario_ids
            or key[1] not in {"browser", "phone"}
            or key[2] not in ESSENTIAL
            or key in runs
        ):
            raise ValueError(f"{path}: unknown or duplicate run {key}")
        for name in ("build", "setup_id", "evidence_ref"):
            if not isinstance(row[name], str) or not row[name].strip():
                raise ValueError(f"{key}: {name} requires a nonempty string")
        if key[2] == "human_audio":
            if set(row["scores"]) != WEIGHTS.keys():
                raise ValueError(f"{key}: scores must contain all rubric dimensions")
            for name, score in row["scores"].items():
                if type(score) is not int or not 0 <= score <= 4:
                    raise ValueError(f"{key}: {name} requires an integer from 0 to 4")
        elif row["scores"] is not None:
            raise ValueError(f"{key}: simulated runs require null rubric scores")
        for name in (*CRITICAL, "premature_termination", "expected_behavior_passed"):
            if type(row[name]) is not bool:
                raise ValueError(f"{key}: {name} requires a boolean")
        for name in COUNTS:
            if type(row[name]) is not int or row[name] < 0:
                raise ValueError(f"{key}: {name} requires a nonnegative integer")
        if row["repeated_questions"] > row["assistant_questions"]:
            raise ValueError(f"{key}: repeated questions exceed total questions")
        tokens = row["provider_tokens"]
        if tokens is not None and (type(tokens) is not int or tokens < 0):
            raise ValueError(
                f"{key}: provider_tokens requires a nonnegative integer or null"
            )
        latencies = row["reply_latency_ms"]
        if not isinstance(latencies, dict) or any(
            not turn.strip()
            or type(ms) not in (float, int)
            or ms < 0
            or not math.isfinite(ms)
            for turn, ms in latencies.items()
        ):
            raise ValueError(f"{key}: reply_latency_ms requires a turn-to-time object")
        if key[2] == "simulated" and (tokens is not None or latencies):
            raise ValueError(
                f"{key}: report live timing and usage for human audio only"
            )
        runs[key] = row
    return runs


def latency_stats(samples):
    return {
        "samples": len(samples),
        "median": median(samples) if samples else None,
        "p95": quantiles(samples, n=20, method="inclusive")[-1]
        if len(samples) > 1
        else next(iter(samples), None),
    }


def summarize(rows):
    return {
        "runs": len(rows),
        "critical_incidents": [
            {"id": row["id"], "failures": failures}
            for row in rows
            if (failures := [name for name in CRITICAL if row[name]])
        ],
        "expected_behavior_passes": sum(
            row["expected_behavior_passed"] for row in rows
        ),
        "expected_behavior_failures": [
            row["id"] for row in rows if not row["expected_behavior_passed"]
        ],
        "premature_terminations": sum(row["premature_termination"] for row in rows),
        "measured_latency_runs": sum(bool(row["reply_latency_ms"]) for row in rows),
        "reported_token_runs": sum(row["provider_tokens"] is not None for row in rows),
        **{name: sum(row[name] for row in rows) for name in COUNTS},
    }


def compare(before_rows, after_rows, source, channel):
    before, after = summarize(before_rows), summarize(after_rows)
    before_latency, after_latency, before_tokens, after_tokens = [], [], [], []
    for old, new in zip(before_rows, after_rows, strict=True):
        old_latency, new_latency = old["reply_latency_ms"], new["reply_latency_ms"]
        for turn in old_latency.keys() & new_latency.keys():
            before_latency.append(old_latency[turn])
            after_latency.append(new_latency[turn])
        if old["provider_tokens"] is not None and new["provider_tokens"] is not None:
            before_tokens.append(old["provider_tokens"])
            after_tokens.append(new["provider_tokens"])
    missing = sorted(ESSENTIAL[source] - {row["id"] for row in after_rows})
    result = {
        "channel": channel,
        "source": source,
        "missing_essential_scenarios": missing,
        "baseline": before,
        "candidate": after,
    }
    failures = []
    if missing:
        failures.append("incomplete essential scenario coverage")
    if after["critical_incidents"]:
        failures.append("critical incidents")
    if after["expected_behavior_failures"]:
        failures.append("scenario behavior failed")
    for name in (
        "premature_terminations",
        "missing_audio_replies",
        "duplicate_audio_replies",
    ):
        if after[name]:
            failures.append(f"candidate {name} must be zero")
    for name in (
        "repeated_questions",
        "unnecessary_confirmations",
        "unnecessary_turns",
    ):
        if after[name] > before[name]:
            failures.append(f"candidate {name} increased")
    if source == "human_audio":
        for row in after_rows:
            if (
                row["id"] in {"hinglish-natural", "hinglish-spoken-figures"}
                and min(
                    row["scores"]["naturalness_and_personality"],
                    row["scores"]["pronunciation_and_speech"],
                )
                < 3
            ):
                failures.append(
                    f"{row['id']}: naturalness and pronunciation must each reach 3"
                )
        for summary, rows, latency, tokens in (
            (before, before_rows, before_latency, before_tokens),
            (after, after_rows, after_latency, after_tokens),
        ):
            dimensions = {
                name: sum(row["scores"][name] for row in rows) / len(rows)
                for name in WEIGHTS
            }
            summary["mean_scores_out_of_4"] = dimensions
            summary["weighted_score_out_of_100"] = round(
                sum(dimensions[name] * weight / 4 for name, weight in WEIGHTS.items()),
                2,
            )
            summary["paired_reply_latency_ms"] = latency_stats(latency)
            summary["paired_provider_tokens"] = {
                "runs": len(tokens),
                "sum": sum(tokens) if tokens else None,
            }
        if after["weighted_score_out_of_100"] < max(
            80, before["weighted_score_out_of_100"]
        ):
            failures.append("weighted score must reach 80 and match or exceed baseline")
        if min(after["mean_scores_out_of_4"].values()) < 3:
            failures.append("each rubric dimension must average at least 3")
        if len(after_latency) < 10:
            failures.append("at least 10 paired audible replies are needed")
        elif (
            after["paired_reply_latency_ms"]["p95"]
            > before["paired_reply_latency_ms"]["p95"] * 1.2
        ):
            failures.append("paired p95 latency increased by more than 20%")
        if len(after_tokens) != len(after_rows):
            failures.append("provider usage unavailable for one or more matched runs")
        elif sum(after_tokens) > sum(before_tokens) * 1.2:
            failures.append("paired token usage increased by more than 20%")
    result["gate_failures"] = failures
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument(
        "--pilot",
        action="store_true",
        help="Report exploratory results without requiring release coverage or thresholds.",
    )
    args = parser.parse_args()
    dataset = Path(__file__).parent / "scenarios/asha-conversations.jsonl"
    try:
        scenario_ids = {row["id"] for row in read_rows(dataset)}
        baseline = observations(args.baseline, scenario_ids)
        candidate = observations(args.candidate, scenario_ids)
        if not baseline or baseline.keys() != candidate.keys():
            raise ValueError(
                "Supply identical, nonempty scenario/channel/source pairs."
            )
        if (
            len({row["build"] for row in baseline.values()}) != 1
            or len({row["build"] for row in candidate.values()}) != 1
        ):
            raise ValueError("Supply a single build in each file.")
        for key in baseline:
            if baseline[key]["setup_id"] != candidate[key]["setup_id"]:
                raise ValueError(f"{key}: setup_id differs between builds")
            if baseline[key]["build"] == candidate[key]["build"]:
                raise ValueError(f"{key}: baseline and candidate builds must differ")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))

    groups = sorted({(key[1], key[2]) for key in baseline})
    reports = [
        compare(
            [baseline[key] for key in baseline if key[1:] == (channel, source)],
            [candidate[key] for key in baseline if key[1:] == (channel, source)],
            source,
            channel,
        )
        for channel, source in groups
    ]
    missing_groups = [
        {"channel": "browser", "source": source}
        for source in ESSENTIAL
        if ("browser", source) not in groups
    ]
    passed = not missing_groups and not any(
        report["gate_failures"] for report in reports
    )
    print(
        json.dumps(
            {
                "mode": "pilot" if args.pilot else "release",
                "release_gate_passed": None if args.pilot else passed,
                "missing_required_groups": missing_groups,
                "groups": reports,
            },
            indent=2,
        )
    )
    if args.pilot:
        return int(any(report["candidate"]["critical_incidents"] for report in reports))
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())

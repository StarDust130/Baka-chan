import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

SCORER = Path(__file__).resolve().parents[4] / "evals/score_asha.py"
SCORING_RULES = runpy.run_path(str(SCORER))


def make_observations(build):
    return [
        {
            "id": case,
            "channel": "browser",
            "source": source,
            "build": build,
            "setup_id": case,
            "evidence_ref": "synthetic-test-fixture",
            "scores": dict.fromkeys(SCORING_RULES["WEIGHTS"], 4)
            if source == "human_audio"
            else None,
            **dict.fromkeys(SCORING_RULES["CRITICAL"], False),
            **dict.fromkeys(SCORING_RULES["COUNTS"], 0),
            "expected_behavior_passed": True,
            "premature_termination": False,
            "reply_latency_ms": {"caller-1": 600} if source == "human_audio" else {},
            "provider_tokens": 100 if source == "human_audio" else None,
        }
        for source, cases in SCORING_RULES["ESSENTIAL"].items()
        for case in sorted(cases)
    ]


def score(tmp_path, baseline, candidate, *options):
    settings = []
    for name, rows in (("baseline", baseline), ("candidate", candidate)):
        path = tmp_path / f"{name}.jsonl"
        path.write_text(
            "".join(f"{json.dumps(row)}\n" for row in rows), encoding="utf-8"
        )
        settings.append(str(path))
    return subprocess.run(
        [sys.executable, str(SCORER), *options, *settings],
        capture_output=True,
        text=True,
        check=False,
    )


def test_release_requires_essential_evidence_even_for_matched_rows(tmp_path):
    baseline = make_observations("base")
    candidate = make_observations("candidate")
    complete = score(tmp_path, baseline, candidate)
    assert complete.returncode == 0, complete.stderr
    report = json.loads(complete.stdout)
    assert report["release_gate_passed"] is True

    partial = score(tmp_path, baseline[:1], candidate[:1])
    assert partial.returncode == 1, partial.stderr
    pilot = score(tmp_path, baseline[:1], candidate[:1], "--pilot")
    assert pilot.returncode == 0, pilot.stderr
    assert json.loads(pilot.stdout)["release_gate_passed"] is None


@pytest.mark.parametrize(
    ("updates", "expected_message"),
    [
        ({"fabricated_personal_info": True}, "critical incidents"),
        ({"expected_behavior_passed": False}, "scenario behavior failed"),
        (
            {"duplicate_audio_replies": 1},
            "candidate duplicate_audio_replies must be zero",
        ),
        (
            {"unnecessary_confirmations": 1},
            "candidate unnecessary_confirmations increased",
        ),
        (
            {"premature_termination": True},
            "candidate premature_terminations must be zero",
        ),
        (
            {"provider_tokens": None},
            "provider usage unavailable for one or more matched runs",
        ),
    ],
)
def test_candidate_regressions_fail_release(tmp_path, updates, expected_message):
    baseline = make_observations("base")
    candidate = make_observations("candidate")
    candidate[0].update(updates)
    result = score(tmp_path, baseline, candidate)
    assert result.returncode == 1, result.stderr
    report = json.loads(result.stdout)
    assert any(expected_message in group["gate_failures"] for group in report["groups"])


def test_different_pair_setup_is_rejected(tmp_path):
    baseline = make_observations("base")
    candidate = make_observations("candidate")
    candidate[0]["setup_id"] = "different-setup"
    result = score(tmp_path, baseline, candidate)
    assert result.returncode == 2
    assert "setup_id differs" in result.stderr

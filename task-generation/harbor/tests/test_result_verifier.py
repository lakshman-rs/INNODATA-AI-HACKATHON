from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "harbor"))

from result_verifier import verify_harbor_run


FEATURE = "test_outputs.py::test_feature"
REGRESSION = "test_outputs.py::test_regression"


def _write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _make_run(
    root: Path,
    agent: str,
    *,
    reward: float,
    feature_status: str,
    regression_status: str,
    exception: Any = None,
    stdout: str | None = None,
) -> Path:
    output = root / agent
    run = output / "2026-01-01__00-00-00"
    trial = run / "sample-task__trial"
    stats = {
        "n_completed_trials": 1,
        "n_errored_trials": 0,
        "n_running_trials": 0,
        "n_pending_trials": 0,
        "n_cancelled_trials": 0,
        "evals": {
            f"{agent}__adhoc": {
                "n_errors": 0,
                "metrics": [{"mean": reward}],
            }
        },
    }
    _write(
        run / "result.json",
        {
            "n_total_trials": 1,
            "finished_at": "2026-01-01T00:01:00Z",
            "stats": stats,
        },
    )
    _write(
        trial / "result.json",
        {
            "agent_info": {"name": agent},
            "verifier_result": {"rewards": {"reward": reward}},
            "exception_info": exception,
            "finished_at": "2026-01-01T00:01:00Z",
            "verifier": {"finished_at": "2026-01-01T00:00:59Z"},
        },
    )
    statuses = [
        {"name": FEATURE, "status": feature_status},
        {"name": REGRESSION, "status": regression_status},
    ]
    passed = sum(item["status"] == "passed" for item in statuses)
    failed = sum(item["status"] == "failed" for item in statuses)
    skipped = sum(item["status"] == "skipped" for item in statuses)
    _write(
        trial / "verifier" / "ctrf.json",
        {
            "results": {
                "summary": {
                    "tests": 2,
                    "passed": passed,
                    "failed": failed,
                    "skipped": skipped,
                    "pending": 0,
                    "other": 0,
                },
                "tests": statuses,
            }
        },
    )
    if stdout is None:
        stdout_status = {
            "passed": "PASSED",
            "failed": "FAILED",
            "skipped": "SKIPPED",
        }
        stdout = (
            f"{stdout_status[feature_status]} {FEATURE}\n"
            f"{stdout_status[regression_status]} {REGRESSION}\n"
        )
    (trial / "verifier" / "test-stdout.txt").write_text(stdout, encoding="utf-8")
    return output


def _verify(output: Path, agent: str, feature: str = FEATURE) -> dict[str, Any]:
    return verify_harbor_run(
        output,
        agent,
        [feature],
        [REGRESSION],
        expected_reward=0.0 if agent == "nop" else 1.0,
    )


def test_nop_verification_requires_expected_reward_and_test_split(tmp_path):
    output = _make_run(
        tmp_path, "nop", reward=0.0, feature_status="failed", regression_status="passed"
    )

    result = _verify(output, "nop")

    assert result["status"] == "passed"
    assert result["reward"] == 0.0
    assert result["counts"]["ctrf_tests"] == 2
    assert result["counts"]["observed_failed"] == 1
    assert result["counts"]["observed_passed"] == 1


def test_oracle_verification_requires_all_tests_and_expected_reward(tmp_path):
    output = _make_run(
        tmp_path, "oracle", reward=1.0, feature_status="passed", regression_status="passed"
    )

    result = _verify(output, "oracle")

    assert result["status"] == "passed"
    assert result["counts"]["observed_passed"] == 2


def test_wrong_reward_and_skipped_tests_fail_validation(tmp_path):
    wrong_reward = _make_run(
        tmp_path / "reward",
        "oracle",
        reward=0.0,
        feature_status="passed",
        regression_status="passed",
    )
    skipped = _make_run(
        tmp_path / "skip",
        "nop",
        reward=0.0,
        feature_status="skipped",
        regression_status="passed",
    )

    assert _verify(wrong_reward, "oracle")["status"] == "failed"
    skipped_result = _verify(skipped, "nop")
    assert skipped_result["status"] == "failed"
    assert skipped_result["counts"]["observed_skipped"] == 1


def test_non_finite_reward_is_not_accepted(tmp_path):
    output = _make_run(
        tmp_path,
        "oracle",
        reward=1.0,
        feature_status="passed",
        regression_status="passed",
    )
    job = next(
        path
        for path in output.rglob("result.json")
        if "stats" in json.loads(path.read_text(encoding="utf-8"))
    )
    data = json.loads(job.read_text(encoding="utf-8"))
    data["stats"]["evals"]["oracle__adhoc"]["metrics"][0]["mean"] = float("nan")
    job.write_text(json.dumps(data), encoding="utf-8")

    result = _verify(output, "oracle")

    assert result["status"] == "incomplete"
    assert result["reward"] is None


def test_trial_exception_fails_validation(tmp_path):
    output = _make_run(
        tmp_path,
        "oracle",
        reward=1.0,
        feature_status="passed",
        regression_status="passed",
        exception={"type": "RuntimeError", "message": "agent failed"},
    )

    result = _verify(output, "oracle")

    assert result["status"] == "failed"
    assert result["exception_count"] == 1
    assert any("exception" in message.lower() for message in result["errors"])


def test_missing_or_malformed_artifacts_are_incomplete(tmp_path):
    missing = verify_harbor_run(
        tmp_path / "missing", "oracle", [FEATURE], [REGRESSION], expected_reward=1.0
    )
    malformed = tmp_path / "malformed"
    malformed.mkdir()
    (malformed / "result.json").write_text("{", encoding="utf-8")
    malformed_result = verify_harbor_run(
        malformed, "oracle", [FEATURE], [REGRESSION], expected_reward=1.0
    )

    assert missing["status"] == "incomplete"
    assert malformed_result["status"] == "incomplete"
    assert any("Malformed result JSON" in item for item in malformed_result["errors"])
    assert any("Expected one Harbor job result" in item for item in malformed_result["errors"])


def test_grouped_ctrf_requires_per_selector_stdout_evidence(tmp_path):
    output = tmp_path / "nop"
    run = output / "trial-run"
    trial = run / "sample-task__trial"
    stats = {
        "n_completed_trials": 1,
        "n_errored_trials": 0,
        "n_running_trials": 0,
        "n_pending_trials": 0,
        "n_cancelled_trials": 0,
        "evals": {"nop__adhoc": {"n_errors": 0, "metrics": [{"mean": 0.0}]}},
    }
    _write(run / "result.json", {"n_total_trials": 1, "finished_at": "done", "stats": stats})
    _write(
        trial / "result.json",
        {
            "agent_info": {"name": "nop"},
            "verifier_result": {"rewards": {"reward": 0.0}},
            "exception_info": None,
            "finished_at": "done",
            "verifier": {"finished_at": "done"},
        },
    )
    _write(
        trial / "verifier" / "ctrf.json",
        {
            "results": {
                "summary": {
                    "tests": 2,
                    "passed": 1,
                    "failed": 1,
                    "skipped": 0,
                    "pending": 0,
                    "other": 0,
                },
                "tests": [
                    {"name": "test_outputs.py::test_feature", "status": "failed"},
                    {"name": REGRESSION, "status": "passed"},
                ],
            }
        },
    )
    (trial / "verifier" / "test-stdout.txt").write_text(
        "FAILED test_outputs.py::test_feature[red]\n"
        "FAILED test_outputs.py::test_feature[blue]\n"
        f"PASSED {REGRESSION}\n",
        encoding="utf-8",
    )
    result = verify_harbor_run(
        output,
        "nop",
        [
            "test_outputs.py::test_feature[red]",
            "test_outputs.py::test_feature[blue]",
        ],
        [REGRESSION],
        expected_reward=0.0,
    )

    assert result["status"] == "passed"
    assert result["counts"]["ctrf_tests"] == 2
    assert any("groups one or more test cases" in warning for warning in result["warnings"])


def test_grouped_ctrf_without_stdout_is_not_accepted_as_complete(tmp_path):
    output = _make_run(
        tmp_path,
        "nop",
        reward=0.0,
        feature_status="failed",
        regression_status="passed",
    )
    for path in output.rglob("test-stdout.txt"):
        path.unlink()
    result = verify_harbor_run(
        output,
        "nop",
        [
            "test_outputs.py::test_feature[param-a]",
            "test_outputs.py::test_feature[param-b]",
        ],
        [REGRESSION],
        expected_reward=0.0,
    )

    assert result["status"] == "incomplete"

"""Verify Harbor job/trial results, verifier CTRF output, and test-level evidence."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any


_VALID_CTRF_STATUSES = {
    "passed",
    "failed",
    "skipped",
    "pending",
    "other",
    "error",
    "xfailed",
    "xpassed",
}
_STDOUT_STATUS = {
    "PASSED": "passed",
    "FAILED": "failed",
    "ERROR": "error",
    "SKIPPED": "skipped",
    "XFAIL": "xfailed",
    "XPASS": "xpassed",
    "RERUN": "rerun",
}
_STDOUT_LINE = re.compile(
    r"^(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS|RERUN)\s+(.+?)\s*$"
)


def _read_json(path: Path) -> tuple[Any | None, str | None]:
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except (OSError, json.JSONDecodeError) as error:
        return None, str(error)


def _normalize_node_id(value: str) -> str:
    node_id = value.strip().replace("\\", "/")
    node_id = node_id.removeprefix("./")
    for marker in ("/tests/", "../tests/"):
        if marker in node_id:
            node_id = node_id.rsplit(marker, 1)[-1]
    return node_id


def _base_node_id(node_id: str) -> str:
    return node_id.split("[", 1)[0]


def _parse_stdout(path: Path) -> tuple[dict[str, str], list[str]]:
    statuses: dict[str, str] = {}
    errors: list[str] = []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as error:
        return {}, [f"Could not read verifier test stdout: {error}"]
    for line in lines:
        match = _STDOUT_LINE.match(line.strip())
        if not match:
            continue
        status_name, raw_node_id = match.groups()
        node_id = _normalize_node_id(raw_node_id.split(" - ", 1)[0])
        if node_id in statuses:
            errors.append(f"Verifier stdout reports {node_id} more than once.")
        statuses[node_id] = _STDOUT_STATUS[status_name]
    return statuses, errors


def _job_reward(job: dict[str, Any], agent: str) -> tuple[float | None, list[str]]:
    errors: list[str] = []
    stats = job.get("stats")
    if not isinstance(stats, dict):
        return None, ["Job result has no stats object."]
    evals = stats.get("evals")
    if not isinstance(evals, dict) or not evals:
        return None, ["Job result has no stats.evals mapping."]
    matches = [
        value
        for key, value in evals.items()
        if isinstance(key, str) and key.lower().startswith(agent.lower())
    ]
    if not matches and len(evals) == 1:
        matches = list(evals.values())
    if len(matches) != 1 or not isinstance(matches[0], dict):
        return None, [f"Could not identify one {agent} evaluation in job result."]
    evaluation = matches[0]
    n_errors = evaluation.get("n_errors")
    if not isinstance(n_errors, int):
        errors.append("Job evaluation is missing its n_errors counter.")
    elif n_errors:
        errors.append(f"Job evaluation reports {n_errors} trial error(s).")
    metrics = matches[0].get("metrics")
    if not isinstance(metrics, list):
        return None, ["Job evaluation has no metrics list."]
    means = [
        float(metric["mean"])
        for metric in metrics
        if isinstance(metric, dict)
        and isinstance(metric.get("mean"), (int, float))
        and not isinstance(metric.get("mean"), bool)
        and math.isfinite(float(metric["mean"]))
    ]
    if len(means) != 1:
        return None, ["Job evaluation does not contain one numeric reward mean."]
    reward = float(means[0])

    completed = stats.get("n_completed_trials")
    total = job.get("n_total_trials")
    errored = stats.get("n_errored_trials")
    if not all(isinstance(value, int) for value in (completed, total, errored)):
        errors.append("Job result is missing trial completion counters.")
    elif completed < 1 or completed != total:
        errors.append("Job result does not report a completed trial.")
    elif errored:
        errors.append(f"Job result reports {errored} errored trial(s).")
    for counter in ("n_running_trials", "n_pending_trials", "n_cancelled_trials"):
        value = stats.get(counter)
        if not isinstance(value, int):
            errors.append(f"Job result is missing {counter}.")
        elif value:
            errors.append(f"Job result reports {value} {counter.removeprefix('n_')}.")
    return reward, errors


def _ctrf_data(ctrf: Any) -> tuple[dict[str, Any] | None, list[str]]:
    errors: list[str] = []
    if not isinstance(ctrf, dict):
        return None, ["CTRF root must be a JSON object."]
    results = ctrf.get("results")
    if not isinstance(results, dict):
        return None, ["CTRF result has no results object."]
    summary = results.get("summary")
    tests = results.get("tests")
    if not isinstance(summary, dict) or not isinstance(tests, list):
        return None, ["CTRF results must contain summary and tests."]

    count_keys = ("tests", "passed", "failed", "skipped", "pending", "other")
    counts: dict[str, int] = {}
    for key in count_keys:
        value = summary.get(key)
        if not isinstance(value, int) or value < 0:
            errors.append(f"CTRF summary has an invalid {key} count.")
        else:
            counts[key] = value
    parsed_tests: list[dict[str, str]] = []
    for index, item in enumerate(tests):
        if not isinstance(item, dict):
            errors.append(f"CTRF test record {index} is not an object.")
            continue
        name = item.get("name")
        status = item.get("status")
        if not isinstance(name, str) or not name:
            errors.append(f"CTRF test record {index} has no name.")
            continue
        if not isinstance(status, str) or status.lower() not in _VALID_CTRF_STATUSES:
            errors.append(f"CTRF test record {index} has an invalid status.")
            continue
        parsed_tests.append(
            {"node_id": _normalize_node_id(name), "status": status.lower()}
        )

    if "tests" in counts and counts["tests"] != len(tests):
        errors.append(
            f"CTRF summary reports {counts['tests']} tests but contains {len(tests)} records."
        )
    if counts:
        actual_counts = {
            "passed": sum(test["status"] == "passed" for test in parsed_tests),
            "failed": sum(test["status"] == "failed" for test in parsed_tests),
            "skipped": sum(test["status"] == "skipped" for test in parsed_tests),
            "pending": sum(test["status"] == "pending" for test in parsed_tests),
            "other": sum(
                test["status"]
                not in {"passed", "failed", "skipped", "pending"}
                for test in parsed_tests
            ),
        }
        for key, value in actual_counts.items():
            if key in counts and counts[key] != value:
                errors.append(
                    f"CTRF summary reports {counts[key]} {key} tests but contains "
                    f"{value}."
                )
    return {"summary": counts, "tests": parsed_tests}, errors


def _aggregate_status(statuses: list[str]) -> str:
    if any(status in {"failed", "error", "xpassed", "rerun", "other"} for status in statuses):
        return "failed"
    if any(status in {"skipped", "pending", "xfailed"} for status in statuses):
        return "skipped"
    return "passed"


def _test_evidence(
    feature_ids: list[str],
    regression_ids: list[str],
    ctrf: dict[str, Any],
    stdout_statuses: dict[str, str],
    stdout_errors: list[str],
    stdout_present: bool,
) -> tuple[dict[str, str], list[str], list[str]]:
    errors = list(stdout_errors)
    warnings: list[str] = []
    expected_ids = feature_ids + regression_ids
    ctrf_tests = ctrf["tests"]
    ctrf_by_id: dict[str, str] = {}
    for item in ctrf_tests:
        node_id = item["node_id"]
        if node_id in ctrf_by_id:
            errors.append(f"CTRF contains duplicate test record: {node_id}")
        ctrf_by_id[node_id] = item["status"]

    if stdout_present:
        unexpected = sorted(set(stdout_statuses) - set(expected_ids))
        if unexpected:
            errors.append(
                "Verifier stdout contains unclassified test(s): " + ", ".join(unexpected)
            )

    actual: dict[str, str] = {}
    for node_id in expected_ids:
        stdout_status = stdout_statuses.get(node_id)
        ctrf_status = ctrf_by_id.get(node_id)
        if ctrf_status is None:
            grouped = [
                status
                for ctrf_id, status in ctrf_by_id.items()
                if _base_node_id(ctrf_id) == _base_node_id(node_id)
            ]
            if grouped:
                ctrf_status = grouped[0]
        if stdout_status is not None:
            actual[node_id] = stdout_status
            if ctrf_status is not None:
                same_node = node_id in ctrf_by_id
                if same_node and stdout_status != ctrf_status:
                    errors.append(
                        f"CTRF and verifier stdout disagree for {node_id}: "
                        f"{ctrf_status} vs {stdout_status}."
                    )
        elif ctrf_status is not None and node_id in ctrf_by_id:
            actual[node_id] = ctrf_status
        elif ctrf_status is not None:
            errors.append(
                f"CTRF groups parametrized test {node_id}; per-selector stdout evidence "
                "is required."
            )
        else:
            errors.append(f"No verifier result was found for selector {node_id}.")

    for ctrf_id, ctrf_status in ctrf_by_id.items():
        matching = [
            node_id
            for node_id in expected_ids
            if node_id == ctrf_id
            or _base_node_id(node_id) == _base_node_id(ctrf_id)
        ]
        if not matching:
            errors.append(f"CTRF contains an unclassified test record: {ctrf_id}")
            continue
        if len(matching) > 1:
            if not stdout_present or any(node_id not in stdout_statuses for node_id in matching):
                errors.append(
                    f"CTRF groups {len(matching)} parametrized selectors for {ctrf_id}, "
                    "but complete per-selector stdout evidence is unavailable."
                )
                continue
            expected_group_status = _aggregate_status(
                [stdout_statuses[node_id] for node_id in matching]
            )
            if ctrf_status != expected_group_status:
                errors.append(
                    f"CTRF grouped status for {ctrf_id} conflicts with its individual "
                    f"test results ({ctrf_status} vs {expected_group_status})."
                )
        elif matching[0] in stdout_statuses and matching[0] in expected_ids:
            status = stdout_statuses[matching[0]]
            if ctrf_status != status:
                errors.append(
                    f"CTRF and verifier stdout disagree for {matching[0]}: "
                    f"{ctrf_status} vs {status}."
                )

    if stdout_present and len(ctrf_tests) != len(stdout_statuses):
        if len(ctrf_tests) < len(stdout_statuses):
            warnings.append(
                "CTRF groups one or more test cases; verifier stdout supplied "
                "per-selector evidence."
            )
        else:
            errors.append(
                "CTRF contains more test records than verifier stdout outcomes."
            )
    return actual, errors, warnings


def verify_harbor_run(
    output_directory: str | Path,
    agent: str,
    feature_node_ids: list[str] | tuple[str, ...],
    regression_node_ids: list[str] | tuple[str, ...],
    *,
    expected_reward: float,
) -> dict[str, Any]:
    """Return a fail-closed verification result for one Harbor agent run."""
    root = Path(output_directory).expanduser().resolve()
    feature_ids = list(feature_node_ids)
    regression_ids = list(regression_node_ids)
    result: dict[str, Any] = {
        "agent": agent,
        "status": "incomplete",
        "reward": None,
        "counts": {
            "expected_feature": len(feature_ids),
            "expected_regression": len(regression_ids),
            "ctrf_tests": 0,
            "ctrf_passed": 0,
            "ctrf_failed": 0,
            "ctrf_skipped": 0,
            "observed_passed": 0,
            "observed_failed": 0,
            "observed_skipped": 0,
        },
        "test_results": {},
        "exception_count": None,
        "artifact_paths": {},
        "errors": [],
        "warnings": [],
    }
    incomplete = False
    if not root.is_dir():
        result["errors"].append(f"Harbor output directory is missing: {root}")
        return result

    result_files = sorted(root.rglob("result.json"))
    job_results: list[tuple[Path, dict[str, Any]]] = []
    trial_results: list[tuple[Path, dict[str, Any]]] = []
    for path in result_files:
        data, parse_error = _read_json(path)
        if parse_error:
            result["errors"].append(
                f"Malformed result JSON at {path.relative_to(root).as_posix()}: "
                f"{parse_error}"
            )
            incomplete = True
            continue
        if isinstance(data, dict) and isinstance(data.get("stats"), dict):
            job_results.append((path, data))
        elif isinstance(data, dict) and isinstance(data.get("verifier_result"), dict):
            trial_results.append((path, data))
    if len(job_results) != 1:
        result["errors"].append(
            f"Expected one Harbor job result.json; found {len(job_results)}."
        )
        incomplete = True
    if len(trial_results) != 1:
        result["errors"].append(
            f"Expected one Harbor trial result.json; found {len(trial_results)}."
        )
        incomplete = True
    if result["errors"]:
        result["artifact_paths"]["result_json"] = [
            path.relative_to(root).as_posix() for path in result_files
        ]
        return result

    job_path, job = job_results[0]
    trial_path, trial = trial_results[0]
    result["artifact_paths"]["job_result"] = job_path.relative_to(root).as_posix()
    result["artifact_paths"]["trial_result"] = trial_path.relative_to(root).as_posix()
    reward, job_errors = _job_reward(job, agent)
    result["reward"] = reward
    result["errors"].extend(job_errors)
    if reward is None or any(
        "missing" in message.lower()
        or "no stats" in message.lower()
        or "no metrics" in message.lower()
        or "could not identify" in message.lower()
        or "does not report a completed trial" in message.lower()
        or "running_trials" in message.lower()
        or "pending_trials" in message.lower()
        or "cancelled_trials" in message.lower()
        for message in job_errors
    ):
        incomplete = True
    if not job.get("finished_at"):
        result["errors"].append("Job result has no finished_at timestamp.")
        incomplete = True
    if reward is not None and abs(reward - expected_reward) > 1e-9:
        result["errors"].append(
            f"{agent} reward was {reward}; expected {expected_reward}."
        )

    if "exception_info" not in trial:
        result["errors"].append("Trial result has no exception_info field.")
        incomplete = True
        result["exception_count"] = None
    elif trial.get("exception_info") is not None:
        exception_info = trial["exception_info"]
        result["exception_count"] = 1
        result["errors"].append(f"Harbor trial recorded an exception: {exception_info}")
    else:
        result["exception_count"] = 0
    verifier_result = trial.get("verifier_result")
    trial_reward = None
    if isinstance(verifier_result, dict):
        rewards = verifier_result.get("rewards")
        if isinstance(rewards, dict):
            trial_reward = rewards.get("reward")
    if (
        not isinstance(trial_reward, (int, float))
        or isinstance(trial_reward, bool)
        or not math.isfinite(float(trial_reward))
    ):
        result["errors"].append("Trial result has no numeric verifier reward.")
        incomplete = True
    elif reward is not None and abs(float(trial_reward) - reward) > 1e-9:
        result["errors"].append(
            f"Job reward {reward} disagrees with trial reward {trial_reward}."
        )
    if not trial.get("finished_at"):
        result["errors"].append("Trial result has no finished_at timestamp.")
        incomplete = True
    verifier_info = trial.get("verifier")
    if not isinstance(verifier_info, dict) or not verifier_info.get("finished_at"):
        result["errors"].append("Trial result has no completed verifier timestamp.")
        incomplete = True
    agent_info = trial.get("agent_info")
    if not isinstance(agent_info, dict) or not agent_info.get("name"):
        result["errors"].append("Trial result has no agent identity.")
        incomplete = True
    elif agent_info.get("name") != agent:
        result["errors"].append(
            f"Trial agent was {agent_info.get('name')}; expected {agent}."
        )

    ctrf_paths = sorted(root.rglob("ctrf.json"))
    if len(ctrf_paths) != 1:
        result["errors"].append(
            f"Expected one verifier CTRF file; found {len(ctrf_paths)}."
        )
        incomplete = True
    else:
        ctrf_path = ctrf_paths[0]
        result["artifact_paths"]["ctrf"] = ctrf_path.relative_to(root).as_posix()
        ctrf_json, ctrf_error = _read_json(ctrf_path)
        if ctrf_error:
            result["errors"].append(f"Malformed CTRF JSON: {ctrf_error}")
            incomplete = True
        else:
            ctrf_data, ctrf_errors = _ctrf_data(ctrf_json)
            result["errors"].extend(ctrf_errors)
            if ctrf_data is None or any(
                "invalid" in message.lower()
                or "must be" in message.lower()
                for message in ctrf_errors
            ):
                incomplete = True
            if ctrf_data is not None:
                summary = ctrf_data["summary"]
                result["counts"]["ctrf_tests"] = summary.get("tests", 0)
                result["counts"]["ctrf_passed"] = summary.get("passed", 0)
                result["counts"]["ctrf_failed"] = summary.get("failed", 0)
                result["counts"]["ctrf_skipped"] = summary.get("skipped", 0)
                stdout_paths = sorted(root.rglob("test-stdout.txt"))
                if len(stdout_paths) > 1:
                    result["errors"].append(
                        f"Expected at most one verifier test-stdout.txt; found {len(stdout_paths)}."
                    )
                    incomplete = True
                stdout_statuses: dict[str, str] = {}
                stdout_errors: list[str] = []
                stdout_present = len(stdout_paths) == 1
                if stdout_present:
                    stdout_path = stdout_paths[0]
                    result["artifact_paths"]["test_stdout"] = (
                        stdout_path.relative_to(root).as_posix()
                    )
                    stdout_statuses, stdout_errors = _parse_stdout(stdout_path)
                    if any("could not read" in message.lower() for message in stdout_errors):
                        incomplete = True
                observed, evidence_errors, evidence_warnings = _test_evidence(
                    feature_ids,
                    regression_ids,
                    ctrf_data,
                    stdout_statuses,
                    stdout_errors,
                    stdout_present,
                )
                result["errors"].extend(evidence_errors)
                result["warnings"].extend(evidence_warnings)
                if any(
                    "no verifier result was found" in message.lower()
                    or "per-selector stdout evidence" in message.lower()
                    or "complete per-selector stdout evidence" in message.lower()
                    for message in evidence_errors
                ):
                    incomplete = True
                result["test_results"] = observed
                actual_counts = {
                    "passed": sum(status == "passed" for status in observed.values()),
                    "failed": sum(
                        status in {"failed", "error", "xpassed"}
                        for status in observed.values()
                    ),
                    "skipped": sum(
                        status in {"skipped", "pending", "xfailed"}
                        for status in observed.values()
                    ),
                }
                result["counts"]["observed_passed"] = actual_counts["passed"]
                result["counts"]["observed_failed"] = actual_counts["failed"]
                result["counts"]["observed_skipped"] = actual_counts["skipped"]
                expected_feature_status = "passed" if agent == "oracle" else "failed"
                for node_id in feature_ids:
                    if observed.get(node_id) != expected_feature_status:
                        result["errors"].append(
                            f"Feature test did not {expected_feature_status} for {agent}: "
                            f"{node_id} ({observed.get(node_id, 'missing')})."
                        )
                for node_id in regression_ids:
                    if observed.get(node_id) != "passed":
                        result["errors"].append(
                            f"Regression test did not pass for {agent}: {node_id} "
                            f"({observed.get(node_id, 'missing')})."
                        )

    if result["errors"]:
        result["status"] = "incomplete" if incomplete else "failed"
    elif reward is not None:
        result["status"] = "passed"
    return result

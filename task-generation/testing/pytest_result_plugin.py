"""Small pytest plugin for structured collection and test-outcome records."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


_TESTS: dict[str, str] = {}
_COLLECTION_ERRORS: list[dict[str, str]] = []


def pytest_collection_finish(session: Any) -> None:
    for item in session.items:
        _TESTS.setdefault(item.nodeid, "not_run")


def pytest_collectreport(report: Any) -> None:
    if report.failed:
        _COLLECTION_ERRORS.append(
            {
                "node_id": report.nodeid,
                "message": str(report.longrepr),
            }
        )


def pytest_runtest_logreport(report: Any) -> None:
    if report.when == "setup" and report.outcome == "failed":
        _TESTS[report.nodeid] = "error"
    elif report.when == "setup" and report.outcome == "skipped":
        _TESTS[report.nodeid] = "skipped"
    elif report.when == "call":
        if getattr(report, "wasxfail", False):
            _TESTS[report.nodeid] = "xpassed" if report.passed else "xfailed"
        elif report.passed:
            _TESTS[report.nodeid] = "passed"
        elif report.skipped:
            _TESTS[report.nodeid] = "skipped"
        else:
            _TESTS[report.nodeid] = "failed"
    elif report.when == "teardown" and report.outcome == "failed":
        _TESTS[report.nodeid] = "error"


def pytest_sessionfinish(session: Any, exitstatus: int) -> None:
    output_path = os.environ.get("TASK_FACTORY_PYTEST_RESULT")
    if not output_path:
        return

    result = {
        "exit_status": int(exitstatus),
        "tests": [
            {"node_id": node_id, "status": status}
            for node_id, status in _TESTS.items()
        ],
        "collection_errors": _COLLECTION_ERRORS,
    }
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

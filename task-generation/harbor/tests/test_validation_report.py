from __future__ import annotations

import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "harbor"))

from validation_report import (
    create_validation_report,
    render_markdown,
    write_validation_report,
)


def test_report_contains_results_and_writes_json_and_markdown_exclusively(tmp_path):
    report = create_validation_report(
        task_name="Example task",
        task_id="example-task",
        baseline_commit="a" * 40,
        feature_node_ids=["test_outputs.py::test_feature"],
        regression_node_ids=["test_outputs.py::test_regression"],
        baseline={"status": "passed", "counts": {"passed": 1, "failed": 1}},
        harbor_version="0.25.0",
        nop={
            "status": "passed",
            "reward": 0.0,
            "exception_count": 0,
            "counts": {
                "ctrf_tests": 2,
                "ctrf_passed": 1,
                "ctrf_failed": 1,
                "ctrf_skipped": 0,
            },
            "artifact_paths": {"ctrf": "harbor/nop/trial/verifier/ctrf.json"},
        },
        oracle={
            "status": "passed",
            "reward": 1.0,
            "exception_count": 0,
            "counts": {
                "ctrf_tests": 2,
                "ctrf_passed": 2,
                "ctrf_failed": 0,
                "ctrf_skipped": 0,
            },
            "artifact_paths": {"ctrf": "harbor/oracle/trial/verifier/ctrf.json"},
        },
        artifact_directory=".",
        errors=[],
        warnings=[],
    )

    json_path, markdown_path = write_validation_report(report, tmp_path)

    assert json_path.is_file()
    assert markdown_path.is_file()
    assert "**Final status:** **PASSED**" in markdown_path.read_text(encoding="utf-8")
    assert "reward `1.0`" in markdown_path.read_text(encoding="utf-8")
    assert "exceptions `0`" in markdown_path.read_text(encoding="utf-8")
    with pytest.raises(FileExistsError):
        write_validation_report(report, tmp_path)


def test_report_redacts_absolute_paths_from_error_messages():
    windows_path = r"C:\Users\HP\Desktop\Hackathon Workspace\repo\file.py"
    posix_path = "/home/user/Hackathon Workspace/repo/file.py"
    report = create_validation_report(
        task_name="Example",
        task_id="example",
        baseline_commit="a" * 40,
        feature_node_ids=[],
        regression_node_ids=[],
        baseline=None,
        harbor_version=None,
        nop=None,
        oracle=None,
        artifact_directory=".",
        errors=[f"Failure at {windows_path}", f"Failure at {posix_path}"],
        warnings=[],
    )

    assert "C:\\Users" not in report["errors"][0]
    assert "<local-path>" in report["errors"][0]
    assert "Hackathon Workspace" not in report["errors"][1]
    assert "<local-path>" in report["errors"][1]


def test_failed_report_status_when_baseline_missing_or_errors_present():
    no_baseline = create_validation_report(
        task_name="Example",
        task_id="example",
        baseline_commit="a" * 40,
        feature_node_ids=["test_outputs.py::test_feature"],
        regression_node_ids=["test_outputs.py::test_regression"],
        baseline=None,
        harbor_version=None,
        nop=None,
        oracle=None,
        artifact_directory=".",
        errors=[],
        warnings=[],
    )
    assert no_baseline["final_validation_status"] == "failed"

    with_errors = create_validation_report(
        task_name="Example",
        task_id="example",
        baseline_commit="a" * 40,
        feature_node_ids=["test_outputs.py::test_feature"],
        regression_node_ids=["test_outputs.py::test_regression"],
        baseline={"status": "passed", "counts": {"passed": 1, "failed": 1}},
        harbor_version="0.25.0",
        nop=None,
        oracle=None,
        artifact_directory=".",
        errors=["Harbor nop process status was timeout."],
        warnings=[],
    )
    assert with_errors["final_validation_status"] == "failed"


def test_render_markdown_for_incomplete_harbor_report(tmp_path):
    report = create_validation_report(
        task_name="Incomplete Task",
        task_id="incomplete-task",
        baseline_commit="b" * 40,
        feature_node_ids=["test_outputs.py::test_feature"],
        regression_node_ids=["test_outputs.py::test_regression"],
        baseline=None,
        harbor_version=None,
        nop=None,
        oracle=None,
        artifact_directory=".",
        errors=["Baseline validation: commit mismatch"],
        warnings=["Harbor nop: missing optional metadata"],
    )

    markdown = render_markdown(report)

    assert "# Validation Report: Incomplete Task" in markdown
    assert "- **Harbor version:** `not detected`" in markdown
    assert "- **Final status:** **FAILED**" in markdown
    assert "- Status: `not run`" in markdown
    assert "- **NOP:** not run; reward `n/a`; exceptions `n/a`." in markdown
    assert "- **ORACLE:** not run; reward `n/a`; exceptions `n/a`." in markdown
    assert "## Errors\n\n- Baseline validation: commit mismatch" in markdown
    assert "## Warnings\n\n- Harbor nop: missing optional metadata" in markdown

    json_path, markdown_path = write_validation_report(report, tmp_path)
    assert json_path.is_file()
    assert markdown_path.read_text(encoding="utf-8") == markdown

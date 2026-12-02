from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "testing"))

from baseline_validation import run_baseline_validation
from task_specification import (
    TaskSpecificationError,
    _source_import_root,
    validate_specification_and_selectors,
)


FEATURE_ID = "test_outputs.py::test_feature"
REGRESSION_ID = "test_outputs.py::test_regression"


def _git(repository: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repository), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout.strip()


def _fixture(
    tmp_path: Path, source_layout: str = "src"
) -> tuple[Path, dict[str, object], str]:
    repository = tmp_path / "demo"
    if source_layout == "src":
        source_directory = "src/demo"
        repository_source = repository / "src" / "demo"
        package_source = tmp_path / "package" / "tests" / "demo" / "src" / "demo"
    else:
        source_directory = "."
        repository_source = repository / "demo"
        package_source = tmp_path / "package" / "tests" / "demo" / "demo"
    repository_source.mkdir(parents=True)
    (repository / "tests").mkdir()
    (repository_source / "__init__.py").write_text("", encoding="utf-8")
    (repository_source / "feature.py").write_text(
        "def available():\n    return False\n\n"
        "def stable():\n    return True\n",
        encoding="utf-8",
    )
    _git(repository, "init")
    _git(repository, "add", ".")
    _git(
        repository,
        "-c",
        "user.name=Task Factory Tests",
        "-c",
        "user.email=task-factory@example.invalid",
        "commit",
        "-m",
        "baseline",
    )
    commit = _git(repository, "rev-parse", "HEAD")

    reference = tmp_path / "reference"
    (reference / "solution").mkdir(parents=True)
    (reference / "solution" / "solve.sh").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    package = tmp_path / "package"
    package_source.mkdir(parents=True)
    (package_source / "__init__.py").write_text("", encoding="utf-8")
    (package_source / "feature.py").write_text(
        "def available():\n    return True\n\n"
        "def stable():\n    return True\n",
        encoding="utf-8",
    )
    (package / "tests" / "test_outputs.py").write_text(
        "from pathlib import Path\n"
        "from demo.feature import available, stable\n\n"
        "def test_feature():\n"
        "    assert available()\n\n"
        "def test_regression():\n"
        "    assert Path.cwd().resolve() == Path(__file__).parent.resolve()\n"
        "    assert stable()\n",
        encoding="utf-8",
    )
    (package / "fail_to_pass.json").write_text(
        json.dumps([FEATURE_ID], indent=2) + "\n", encoding="utf-8"
    )
    (package / "pass_to_pass.json").write_text(
        json.dumps([REGRESSION_ID], indent=2) + "\n", encoding="utf-8"
    )
    spec: dict[str, object] = {
        "task_id": "sample-feature",
        "task_name": "Sample Feature",
        "repository_path": "demo",
        "repository_layout": {
            "source_directory": source_directory,
            "test_directory": "tests",
        },
        "baseline_git_commit": commit,
        "feature_description": "Add the sample behavior.",
        "acceptance_criteria": ["The feature is available."],
        "feature_pytest_node_ids": [FEATURE_ID],
        "regression_pytest_node_ids": [REGRESSION_ID],
        "reference_solution_location": "reference/solution/solve.sh",
        "output_task_package_directory": "package",
    }
    spec_path = tmp_path / "task-spec.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    return spec_path, spec, commit


@pytest.mark.parametrize("source_layout", ["flat", "src"])
def test_selector_validation_checks_manifests_files_and_collected_ids(
    tmp_path, source_layout
):
    spec_path, spec, _ = _fixture(tmp_path, source_layout)

    result = validate_specification_and_selectors(spec_path)
    expected_import_root = (
        tmp_path / "package" / "tests" / "demo"
        if source_layout == "flat"
        else tmp_path / "package" / "tests" / "demo" / "src"
    )

    assert _source_import_root(spec, tmp_path / "package") == expected_import_root
    assert result.feature_node_ids == (FEATURE_ID,)
    assert result.regression_node_ids == (REGRESSION_ID,)
    assert set(result.collected_node_ids) == {FEATURE_ID, REGRESSION_ID}


def test_selector_validation_rejects_manifest_mismatch(tmp_path):
    spec_path, _, _ = _fixture(tmp_path)
    package = tmp_path / "package"
    (package / "fail_to_pass.json").write_text('["test_outputs.py::wrong"]\n', encoding="utf-8")

    with pytest.raises(TaskSpecificationError, match="fail_to_pass.json"):
        validate_specification_and_selectors(spec_path)


@pytest.mark.parametrize("source_layout", ["flat", "src"])
def test_baseline_validation_expects_feature_failures_and_regression_passes(
    tmp_path, source_layout
):
    spec_path, spec, commit = _fixture(tmp_path, source_layout)
    package = tmp_path / "package"

    result = run_baseline_validation(
        spec,
        package,
        tmp_path / "baseline-results",
        specification_base_directory=spec_path.parent,
    )

    assert result["status"] == "passed"
    assert result["actual_commit"] == commit
    assert result["exit_status"] == 1
    assert result["counts"]["failed"] == 1
    assert result["counts"]["passed"] == 1
    assert result["test_results"] == {
        FEATURE_ID: "failed",
        REGRESSION_ID: "passed",
    }
    assert (tmp_path / "baseline-results" / "pytest-stdout.log").is_file()


def test_baseline_validation_rejects_a_mismatched_commit_without_running_pytest(tmp_path):
    spec_path, spec, _ = _fixture(tmp_path)
    spec["baseline_git_commit"] = "f" * 40

    result = run_baseline_validation(
        spec,
        tmp_path / "package",
        tmp_path / "mismatch-results",
        specification_base_directory=spec_path.parent,
    )

    assert result["status"] == "failed"
    assert result["exit_status"] is None
    assert any("does not match" in item for item in result["errors"])
    assert not (tmp_path / "mismatch-results" / "pytest-results.json").exists()

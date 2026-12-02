import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


ANALYZER_DIR = Path(__file__).resolve().parents[1]
CONFIG_DIR = ANALYZER_DIR.parent / "config"
sys.path.insert(0, str(ANALYZER_DIR))
sys.path.insert(0, str(CONFIG_DIR))

from repository_analyzer import (  # noqa: E402
    RepositoryAnalysisError,
    RepositoryAnalyzer,
)
from task_spec_validator import validate_task_spec  # noqa: E402


def _run_git(repository: Path, *args: str, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(
        ["git", "-C", str(repository), *args],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    return result.stdout.strip()


def _sample_repository(
    tmp_path: Path, source_layout: str = "src"
) -> tuple[dict, Path, str]:
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    repository = tmp_path / "sample-repo"
    if source_layout == "src":
        source_directory = "src/sample"
        source_package = repository / "src" / "sample"
    else:
        source_directory = "."
        source_package = repository / "sample"
    source_package.mkdir(parents=True)
    (repository / "tests").mkdir()
    (source_package / "__init__.py").write_text("", encoding="utf-8")
    (source_package / "core.py").write_text(
        "def build():\n"
        "    return Widget()\n\n"
        "class Widget:\n"
        "    def run(self):\n"
        "        return True\n",
        encoding="utf-8",
    )
    (repository / "tests" / "test_sample.py").write_text(
        "from sample.core import Widget\n\n"
        "def test_addition():\n"
        "    assert Widget().run()\n\n"
        "class TestWidget:\n"
        "    def test_name(self):\n"
        "        assert True\n",
        encoding="utf-8",
    )

    _run_git(repository, "init", "-q")
    _run_git(repository, "add", ".")
    commit_env = os.environ.copy()
    commit_env.update(
        {
            "GIT_AUTHOR_NAME": "Analyzer Test",
            "GIT_AUTHOR_EMAIL": "analyzer@example.invalid",
            "GIT_COMMITTER_NAME": "Analyzer Test",
            "GIT_COMMITTER_EMAIL": "analyzer@example.invalid",
        }
    )
    _run_git(repository, "commit", "-q", "-m", "sample baseline", env=commit_env)
    baseline = _run_git(repository, "rev-parse", "HEAD")

    (config_dir / "reference.patch").write_text("", encoding="utf-8")
    (config_dir / "reports").mkdir()
    spec = {
        "task_id": "sample-task",
        "task_name": "Sample Task",
        "repository_path": "../sample-repo",
        "repository_layout": {
            "source_directory": source_directory,
            "test_directory": "tests",
        },
        "baseline_git_commit": baseline,
        "feature_description": "Add sample behavior.",
        "acceptance_criteria": ["The behavior is available."],
        "feature_pytest_node_ids": ["test_sample.py::test_feature"],
        "regression_pytest_node_ids": ["test_sample.py::test_addition"],
        "reference_solution_location": "reference.patch",
        "output_task_package_directory": "reports/sample-task",
    }
    return validate_task_spec(spec, base_dir=config_dir), config_dir, baseline


def test_analyzer_reports_relative_source_and_test_inventory(tmp_path):
    spec, config_dir, baseline = _sample_repository(tmp_path)
    repository = tmp_path / "sample-repo"
    analyzer = RepositoryAnalyzer(spec, spec_base_dir=config_dir)

    report = analyzer.analyze()
    report_text = json.dumps(report)

    assert report["repository_name"] == "sample-repo"
    assert report["baseline_commit"] == baseline
    assert report["source_inventory"]["root"] == "src/sample"
    assert "src/sample/core.py" in report["source_inventory"]["files"]
    assert report["summary"]["source_file_count"] == 2
    assert report["summary"]["python_module_count"] == 2
    assert report["summary"]["class_count"] == 1
    assert report["summary"]["function_count"] == 2
    assert report["test_inventory"]["files"] == ["tests/test_sample.py"]
    assert report["test_inventory"]["pytest_collection_status"] == "completed"
    assert report["test_inventory"]["pytest_test_node_ids"] == [
        "test_sample.py::test_addition",
        "test_sample.py::TestWidget::test_name",
    ]
    assert str(repository) not in report_text
    assert report["analyzer_warnings"] == []


@pytest.mark.parametrize("source_layout", ["flat", "src"])
def test_analyzer_collects_tests_with_configured_source_layout(tmp_path, source_layout):
    spec, config_dir, _ = _sample_repository(tmp_path, source_layout)
    analyzer = RepositoryAnalyzer(spec, spec_base_dir=config_dir)

    report = analyzer.analyze()

    assert report["test_inventory"]["pytest_collection_status"] == "completed"
    assert report["test_inventory"]["pytest_test_node_ids"] == [
        "test_sample.py::test_addition",
        "test_sample.py::TestWidget::test_name",
    ]


def test_analyzer_reports_pytest_collection_stderr_instead_of_zero_selectors(
    tmp_path, monkeypatch
):
    spec, config_dir, _ = _sample_repository(tmp_path)
    run_subprocess = subprocess.run

    def missing_pytest(command, *args, **kwargs):
        if "-m" in command and "pytest" in command:
            return subprocess.CompletedProcess(
                command,
                1,
                stdout="",
                stderr="No module named pytest",
            )
        return run_subprocess(command, *args, **kwargs)

    monkeypatch.setattr("repository_analyzer.subprocess.run", missing_pytest)
    analyzer = RepositoryAnalyzer(spec, spec_base_dir=config_dir)

    with pytest.raises(RepositoryAnalysisError, match="No module named pytest"):
        analyzer.analyze()


def test_analyzer_writes_json_to_configured_output_path(tmp_path):
    spec, config_dir, _ = _sample_repository(tmp_path)
    output = tmp_path / "custom-reports" / "analysis.json"
    analyzer = RepositoryAnalyzer(spec, spec_base_dir=config_dir)

    report = analyzer.write_report(output)

    assert json.loads(output.read_text(encoding="utf-8")) == report


def test_analyzer_rejects_mismatched_baseline_without_changing_head(tmp_path):
    spec, config_dir, baseline = _sample_repository(tmp_path)
    wrong_baseline = "0" * 40
    if wrong_baseline == baseline:
        wrong_baseline = "1" * 40
    spec["baseline_git_commit"] = wrong_baseline
    analyzer = RepositoryAnalyzer(spec, spec_base_dir=config_dir)

    with pytest.raises(RepositoryAnalysisError, match="does not match"):
        analyzer.analyze()

    assert _run_git(tmp_path / "sample-repo", "rev-parse", "HEAD") == baseline

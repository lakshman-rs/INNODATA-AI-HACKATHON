from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest


TASK_GENERATION = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TASK_GENERATION))

import cli
from repository_analyzer import RepositoryAnalysisError
from package_generator import PackageGenerationError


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


def _fixture(tmp_path: Path) -> Path:
    repository = tmp_path / "sample_repo"
    (repository / "src" / "sample").mkdir(parents=True)
    (repository / "tests").mkdir()
    (repository / "src" / "sample" / "__init__.py").write_text(
        "", encoding="utf-8"
    )
    (repository / "src" / "sample" / "feature.py").write_text(
        "def available():\n    return False\n\n"
        "def stable():\n    return True\n",
        encoding="utf-8",
    )
    (repository / "tests" / "test_repository.py").write_text(
        "def test_repository_fixture():\n    assert True\n", encoding="utf-8"
    )
    _git(repository, "init")
    _git(repository, "add", ".")
    _git(
        repository,
        "-c",
        "user.name=CLI Tests",
        "-c",
        "user.email=cli-tests@example.invalid",
        "commit",
        "-m",
        "baseline",
    )
    commit = _git(repository, "rev-parse", "HEAD")

    reference = tmp_path / "reference"
    (reference / "solution").mkdir(parents=True)
    (reference / "solution" / "solve.sh").write_text(
        "#!/bin/sh\nexit 0\n", encoding="utf-8"
    )
    (reference / "tests").mkdir()
    (reference / "tests" / "test_outputs.py").write_text(
        "from sample.feature import available, stable\n\n"
        "def test_feature():\n"
        "    assert available()\n\n"
        "def test_regression():\n"
        "    assert stable()\n",
        encoding="utf-8",
    )
    spec = {
        "task_id": "sample-task",
        "task_name": "Sample Task",
        "repository_path": "sample_repo",
        "repository_layout": {
            "source_directory": "src/sample",
            "test_directory": "tests",
        },
        "baseline_git_commit": commit,
        "feature_description": "Add the sample behavior.",
        "acceptance_criteria": ["The feature is available."],
        "feature_pytest_node_ids": [FEATURE_ID],
        "regression_pytest_node_ids": [REGRESSION_ID],
        "reference_solution_location": "reference/solution/solve.sh",
        "output_task_package_directory": "configured-package",
    }
    spec_path = tmp_path / "task-spec.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    return spec_path


def _mock_validation_engine(monkeypatch, final_status: str = "passed"):
    class FakeValidationEngine:
        calls = []

        def validate(
            self,
            specification_path,
            output_root,
            *,
            package_directory=None,
        ):
            self.calls.append(
                (Path(specification_path), Path(output_root), package_directory)
            )
            output_root = Path(output_root)
            run = output_root / "fake-run"
            run.mkdir(parents=True)
            report_json = run / "validation-report.json"
            report_markdown = run / "REPORT.md"
            report_json.write_text("{}", encoding="utf-8")
            report_markdown.write_text("# fake\n", encoding="utf-8")
            nop = {
                "status": "passed" if final_status == "passed" else "failed",
                "reward": 0.0,
                "exception_count": 0,
                "artifact_paths": {"ctrf": "harbor/nop/ctrf.json"},
            }
            oracle = {
                "status": "passed" if final_status == "passed" else "failed",
                "reward": 1.0 if final_status == "passed" else 0.0,
                "exception_count": 0,
                "artifact_paths": {"ctrf": "harbor/oracle/ctrf.json"},
            }
            return {
                "run_directory": run,
                "json_report": report_json,
                "markdown_report": report_markdown,
                "report": {
                    "task": {
                        "id": "sample-task",
                        "name": "Sample Task",
                        "baseline_commit": "a" * 40,
                    },
                    "harbor_version": "0.25.0",
                    "harbor": {"nop": nop, "oracle": oracle},
                    "errors": [] if final_status == "passed" else ["Oracle reward was wrong."],
                    "warnings": [],
                    "final_validation_status": final_status,
                },
            }

    monkeypatch.setattr(cli, "ValidationEngine", FakeValidationEngine)
    return FakeValidationEngine


def test_analyze_command_writes_report_and_execution_summary(tmp_path, capsys):
    spec_path = _fixture(tmp_path)
    output = tmp_path / "analyze-run"

    exit_code = cli.main(
        ["analyze", "--spec", str(spec_path), "--output-dir", str(output)]
    )

    assert exit_code == 0
    assert (output / "analysis-report.json").is_file()
    summary = json.loads((output / "execution-summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "passed"
    assert summary["baseline_commit"]
    assert summary["artifact_paths"]["analysis_report"] == "analysis-report.json"
    assert "Workflow analyze: passed" in capsys.readouterr().out


def test_generate_command_creates_package_under_new_output_root(tmp_path):
    spec_path = _fixture(tmp_path)
    output = tmp_path / "generate-run"

    exit_code = cli.main(
        ["generate", "--spec", str(spec_path), "--output-dir", str(output)]
    )

    package = output / "task-package"
    assert exit_code == 0
    assert (package / "task.toml").is_file()
    assert (package / "solution" / "solve.sh").is_file()
    summary = json.loads((output / "execution-summary.json").read_text(encoding="utf-8"))
    assert summary["task_package_path"] == "task-package"
    assert summary["artifact_paths"]["execution_summary_markdown"] == "EXECUTION_SUMMARY.md"


def test_analyze_and_generate_dry_runs_do_not_create_output(tmp_path, capsys):
    spec_path = _fixture(tmp_path)
    analyze_output = tmp_path / "analyze-preview"
    generate_output = tmp_path / "generate-preview"

    assert cli.main(
        [
            "analyze",
            "--spec",
            str(spec_path),
            "--output-dir",
            str(analyze_output),
            "--dry-run",
        ]
    ) == 0
    assert cli.main(
        [
            "generate",
            "--spec",
            str(spec_path),
            "--output-dir",
            str(generate_output),
            "--dry-run",
        ]
    ) == 0

    assert not analyze_output.exists()
    assert not generate_output.exists()
    assert '"dry_run": true' in capsys.readouterr().out


def test_all_dry_run_previews_generation_and_skips_harbor(tmp_path, monkeypatch, capsys):
    spec_path = _fixture(tmp_path)
    output = tmp_path / "all-preview"
    validation = Mock()
    monkeypatch.setattr(cli, "ValidationEngine", validation)

    result = cli.main(
        [
            "all",
            "--spec",
            str(spec_path),
            "--output-dir",
            str(output),
            "--dry-run",
        ]
    )

    assert result == 0
    assert not output.exists()
    assert not validation.called
    preview = capsys.readouterr().out
    assert '"status": "dry_run"' in preview
    assert "Harbor validation is not run during dry-run." in preview


def test_invalid_spec_and_missing_arguments_return_nonzero(tmp_path, capsys):
    invalid_spec = tmp_path / "invalid.json"
    invalid_spec.write_text("{", encoding="utf-8")
    output = tmp_path / "invalid-output"

    assert cli.main(
        ["analyze", "--spec", str(invalid_spec), "--output-dir", str(output)]
    ) == 1
    assert not output.exists()
    assert "Invalid JSON" in capsys.readouterr().err

    with pytest.raises(SystemExit) as missing_spec:
        cli.main(["generate", "--output-dir", str(tmp_path / "missing-args")])
    assert missing_spec.value.code == 2
    with pytest.raises(SystemExit) as missing_output:
        cli.main(["analyze", "--spec", str(invalid_spec)])
    assert missing_output.value.code == 2


def test_existing_output_directory_is_never_overwritten(tmp_path, capsys):
    spec_path = _fixture(tmp_path)
    output = tmp_path / "existing-output"
    output.mkdir()
    marker = output / "keep.txt"
    marker.write_text("preserve", encoding="utf-8")

    result = cli.main(
        ["generate", "--spec", str(spec_path), "--output-dir", str(output)]
    )

    assert result == 1
    assert marker.read_text(encoding="utf-8") == "preserve"
    assert "Refusing to use existing output directory" in capsys.readouterr().err


def test_output_directory_inside_repository_is_rejected_without_writing(
    tmp_path, capsys
):
    spec_path = _fixture(tmp_path)
    repository_output = tmp_path / "sample_repo" / "factory-output"

    result = cli.main(
        [
            "analyze",
            "--spec",
            str(spec_path),
            "--output-dir",
            str(repository_output),
        ]
    )

    assert result == 1
    assert not repository_output.exists()
    assert "outside the configured source repository" in capsys.readouterr().err


def test_validate_requires_explicit_harbor_opt_in_and_reports_failure(
    tmp_path, monkeypatch, capsys
):
    spec_path = _fixture(tmp_path)
    output = tmp_path / "validate-run"
    fake_engine = _mock_validation_engine(monkeypatch, final_status="failed")

    assert cli.main(
        ["validate", "--spec", str(spec_path), "--output-dir", str(output)]
    ) == 1
    assert not output.exists()

    result = cli.main(
        [
            "validate",
            "--spec",
            str(spec_path),
            "--output-dir",
            str(output),
            "--run-harbor",
        ]
    )

    assert result == 1
    assert len(fake_engine.calls) == 1
    assert (output / "execution-summary.json").is_file()
    summary = json.loads((output / "execution-summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "failed"
    assert summary["harbor_version"] == "0.25.0"
    assert summary["nop_result"]["reward"] == 0.0
    assert summary["oracle_result"]["reward"] == 0.0
    assert "Oracle reward was wrong." in summary["errors"]
    assert "pass --run-harbor" in capsys.readouterr().err


def test_all_runs_stages_in_order_and_records_harbor_results(tmp_path, monkeypatch):
    spec_path = _fixture(tmp_path)
    output = tmp_path / "all-run"
    fake_engine = _mock_validation_engine(monkeypatch)

    result = cli.main(
        [
            "all",
            "--spec",
            str(spec_path),
            "--output-dir",
            str(output),
            "--run-harbor",
        ]
    )

    assert result == 0
    assert (output / "analysis-report.json").is_file()
    assert (output / "task-package" / "task.toml").is_file()
    summary = json.loads((output / "execution-summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "passed"
    assert list(summary["stages"]) == ["analyze", "generate", "validate"]
    assert summary["task_package_path"] == "task-package"
    assert summary["nop_result"]["reward"] == 0.0
    assert summary["oracle_result"]["reward"] == 1.0
    assert fake_engine.calls[0][2] == output / "task-package"


def test_all_stops_after_analysis_failure(tmp_path, monkeypatch):
    spec_path = _fixture(tmp_path)
    output = tmp_path / "stopped-run"
    generator = Mock()
    validation = Mock()

    class FailingAnalyzer:
        def __init__(self, *args, **kwargs):
            raise RepositoryAnalysisError("controlled analyzer failure")

    monkeypatch.setattr(cli, "RepositoryAnalyzer", FailingAnalyzer)
    monkeypatch.setattr(cli, "TaskPackageGenerator", generator)
    monkeypatch.setattr(cli, "ValidationEngine", validation)

    result = cli.main(
        [
            "all",
            "--spec",
            str(spec_path),
            "--output-dir",
            str(output),
            "--run-harbor",
        ]
    )

    assert result == 1
    assert not generator.called
    assert not validation.called
    summary = json.loads((output / "execution-summary.json").read_text(encoding="utf-8"))
    assert summary["stages"]["analyze"]["status"] == "failed"
    assert summary["stages"]["generate"]["status"] == "skipped"
    assert summary["stages"]["validate"]["status"] == "skipped"


def test_all_stops_after_generation_failure(tmp_path, monkeypatch, capsys):
    spec_path = _fixture(tmp_path)
    output = tmp_path / "generation-failed-run"
    validation = Mock()

    class FailingGenerator:
        def __init__(self, *args, **kwargs):
            raise PackageGenerationError("controlled generation failure")

    monkeypatch.setattr(cli, "TaskPackageGenerator", FailingGenerator)
    monkeypatch.setattr(cli, "ValidationEngine", validation)

    result = cli.main(
        [
            "all",
            "--spec",
            str(spec_path),
            "--output-dir",
            str(output),
            "--run-harbor",
        ]
    )

    assert result == 1
    assert not validation.called
    summary = json.loads((output / "execution-summary.json").read_text(encoding="utf-8"))
    assert summary["stages"]["analyze"]["status"] == "passed"
    assert summary["stages"]["generate"]["status"] == "failed"
    assert summary["stages"]["validate"]["status"] == "skipped"
    assert "controlled generation failure" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["analyze", "generate", "validate", "all"])
def test_each_command_has_help(command, capsys):
    with pytest.raises(SystemExit) as help_exit:
        cli.main([command, "--help"])

    assert help_exit.value.code == 0
    assert "--spec" in capsys.readouterr().out

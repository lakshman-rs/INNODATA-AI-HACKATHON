from __future__ import annotations

import json
import subprocess
import sys
import textwrap
from pathlib import Path


TASK_GENERATION = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK_GENERATION / "generator"))
sys.path.insert(0, str(TASK_GENERATION / "testing"))
sys.path.insert(0, str(TASK_GENERATION / "harbor"))

from harbor_runner import HarborRunner
from package_generator import TaskPackageGenerator
from validation_engine import ValidationEngine


def _git(repository: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repository), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout.strip()


def _sample_task(tmp_path: Path) -> Path:
    repository = tmp_path / "sample_repo"
    (repository / "src" / "sample").mkdir(parents=True)
    (repository / "tests").mkdir()
    (repository / "src" / "sample" / "__init__.py").write_text("", encoding="utf-8")
    (repository / "src" / "sample" / "feature.py").write_text(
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

    (tmp_path / "generated").mkdir()
    spec = {
        "task_id": "sample-feature",
        "task_name": "Sample Feature",
        "repository_path": "sample_repo",
        "repository_layout": {
            "source_directory": "src/sample",
            "test_directory": "tests",
        },
        "baseline_git_commit": commit,
        "feature_description": "Add the sample behavior.",
        "acceptance_criteria": ["The feature is available."],
        "feature_pytest_node_ids": ["test_outputs.py::test_feature"],
        "regression_pytest_node_ids": ["test_outputs.py::test_regression"],
        "reference_solution_location": "reference/solution/solve.sh",
        "output_task_package_directory": "generated/sample-feature",
    }
    spec_path = tmp_path / "task-spec.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    TaskPackageGenerator(spec_path).generate()
    return spec_path


def _fake_harbor(tmp_path: Path, order_file: Path) -> Path:
    script = tmp_path / "fake_harbor.py"
    script.write_text(
        textwrap.dedent(
            """
            import json
            import pathlib
            import sys

            order_file = pathlib.Path(sys.argv[1])
            args = sys.argv[2:]
            if args == ["--version"]:
                print("0.25.0")
                raise SystemExit(0)
            if not args or args[0] != "run":
                raise SystemExit(2)

            agent = args[args.index("-a") + 1]
            output = pathlib.Path(args[args.index("-o") + 1])
            output.mkdir(parents=True)
            previous = order_file.read_text() if order_file.exists() else ""
            order_file.write_text(previous + agent + "\\n")
            run = output / "2026-01-01__00-00-00"
            trial = run / "sample-feature__trial"
            verifier = trial / "verifier"
            verifier.mkdir(parents=True)
            reward = 0.0 if agent == "nop" else 1.0
            feature_status = "failed" if agent == "nop" else "passed"
            rows = [
                {"name": "test_outputs.py::test_feature", "status": feature_status},
                {"name": "test_outputs.py::test_regression", "status": "passed"},
            ]
            counts = {
                "tests": 2,
                "passed": sum(row["status"] == "passed" for row in rows),
                "failed": sum(row["status"] == "failed" for row in rows),
                "skipped": 0,
                "pending": 0,
                "other": 0,
            }

            def save(path, data):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(data), encoding="utf-8")

            save(
                run / "result.json",
                {
                    "n_total_trials": 1,
                    "finished_at": "2026-01-01T00:01:00Z",
                    "stats": {
                        "n_completed_trials": 1,
                        "n_errored_trials": 0,
                        "n_running_trials": 0,
                        "n_pending_trials": 0,
                        "n_cancelled_trials": 0,
                        "evals": {
                            agent + "__adhoc": {
                                "n_errors": 0,
                                "metrics": [{"mean": reward}],
                            }
                        },
                    },
                },
            )
            save(
                trial / "result.json",
                {
                    "agent_info": {"name": agent},
                    "verifier_result": {"rewards": {"reward": reward}},
                    "exception_info": None,
                    "finished_at": "2026-01-01T00:01:00Z",
                    "verifier": {"finished_at": "2026-01-01T00:00:59Z"},
                },
            )
            save(
                verifier / "ctrf.json",
                {"results": {"summary": counts, "tests": rows}},
            )
            lines = [
                ("FAILED " if row["status"] == "failed" else "PASSED ") + row["name"]
                for row in rows
            ]
            (verifier / "test-stdout.txt").write_text(
                "\\n".join(lines) + "\\n", encoding="utf-8"
            )
            """
        ).lstrip(),
        encoding="utf-8",
    )
    return script


def test_end_to_end_smoke_on_temporary_generated_task(tmp_path):
    spec_path = _sample_task(tmp_path)
    order_file = tmp_path / "agent-order.txt"
    runner = [
        sys.executable,
        str(_fake_harbor(tmp_path, order_file)),
        str(order_file),
    ]

    result = ValidationEngine(
        harbor_runner=HarborRunner(runner)
    ).validate(spec_path, tmp_path / "validation")

    assert result["report"]["final_validation_status"] == "passed"
    assert result["report"]["baseline"]["status"] == "passed"
    assert result["report"]["harbor"]["nop"]["reward"] == 0.0
    assert result["report"]["harbor"]["oracle"]["reward"] == 1.0
    assert order_file.read_text(encoding="utf-8").splitlines() == ["nop", "oracle"]
    assert result["json_report"].is_file()
    assert result["markdown_report"].is_file()

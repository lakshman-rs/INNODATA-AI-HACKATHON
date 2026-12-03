from __future__ import annotations

import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest


TASK_GENERATION = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TASK_GENERATION))
sys.path.insert(0, str(TASK_GENERATION / "harbor"))

from batch_runner import BatchError, run_batch  # noqa: E402
from cli import main as cli_main  # noqa: E402
from harbor_runner import HarborRunner  # noqa: E402


def _git(repository: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repository), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout.strip()


def _init_repo(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "sample_repo"
    (repo / "src" / "sample").mkdir(parents=True)
    (repo / "tests").mkdir()
    (repo / "src" / "sample" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "src" / "sample" / "core.py").write_text(
        "def feat_a():\n    return False\n\n"
        "def feat_b():\n    return False\n\n"
        "def stable():\n    return True\n",
        encoding="utf-8",
    )
    (repo / "tests" / "test_sample.py").write_text(
        "def test_existing():\n    assert True\n", encoding="utf-8"
    )
    _git(repo, "init")
    _git(repo, "add", ".")
    _git(
        repo,
        "-c",
        "user.name=Batch Tests",
        "-c",
        "user.email=batch@example.invalid",
        "commit",
        "-m",
        "baseline",
    )
    return repo, _git(repo, "rev-parse", "HEAD")


def _add_spec(
    specs_dir: Path,
    sources_dir: Path,
    packages_dir: Path,
    repo: Path,
    commit: str,
    *,
    task_id: str,
    description: str,
    feature_fn: str = "feat_a",
    feature_expected: bool = True,
) -> Path:
    specs_dir.mkdir(parents=True, exist_ok=True)
    packages_dir.mkdir(parents=True, exist_ok=True)
    sol_dir = sources_dir / task_id / "solution"
    test_dir = sources_dir / task_id / "tests"
    sol_dir.mkdir(parents=True, exist_ok=True)
    test_dir.mkdir(parents=True, exist_ok=True)
    (sol_dir / "solve.sh").write_text(
        f"#!/bin/sh\npython3 -c \"print('{task_id}')\"\n", encoding="utf-8"
    )
    expected_expr = f"{feature_fn}()" if feature_expected else f"not {feature_fn}()"
    (test_dir / "test_outputs.py").write_text(
        f"from sample.core import {feature_fn}, stable\n\n"
        f"def test_{task_id.replace('-', '_')}_feature():\n"
        f"    assert {expected_expr}\n\n"
        f"def test_{task_id.replace('-', '_')}_regression():\n"
        f"    assert stable()\n",
        encoding="utf-8",
    )
    spec = {
        "task_id": task_id,
        "task_name": f"Feature {task_id}",
        "repository_path": str(repo),
        "repository_layout": {"source_directory": "src/sample", "test_directory": "tests"},
        "baseline_git_commit": commit,
        "feature_description": description,
        "acceptance_criteria": [
            f"Feature {task_id} behaves as specified in documentation.",
            "Existing stable behavior remains unchanged.",
        ],
        "feature_pytest_node_ids": [
            f"test_outputs.py::test_{task_id.replace('-', '_')}_feature"
        ],
        "regression_pytest_node_ids": [
            f"test_outputs.py::test_{task_id.replace('-', '_')}_regression"
        ],
        "reference_solution_location": str(sol_dir / "solve.sh"),
        "output_task_package_directory": str(packages_dir / task_id),
    }
    spec_path = specs_dir / f"{task_id}.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    return spec_path


def _fake_harbor(tmp_path: Path) -> list[str]:
    script = tmp_path / "fake_harbor.py"
    script.write_text(
        textwrap.dedent(
            """
            import json
            import pathlib
            import sys

            args = sys.argv[1:]
            if args == ["--version"]:
                print("0.25.0")
                raise SystemExit(0)
            task_dir = pathlib.Path(args[args.index("-p") + 1])
            agent = args[args.index("-a") + 1]
            output = pathlib.Path(args[args.index("-o") + 1])
            output.mkdir(parents=True)

            feat_ids = json.loads((task_dir / "fail_to_pass.json").read_text(encoding="utf-8"))
            reg_ids = json.loads((task_dir / "pass_to_pass.json").read_text(encoding="utf-8"))
            reward = 0.0 if agent == "nop" else 1.0
            feat_status = "failed" if agent == "nop" else "passed"
            rows = [{"name": nid, "status": feat_status} for nid in feat_ids] + [
                {"name": nid, "status": "passed"} for nid in reg_ids
            ]
            counts = {
                "tests": len(rows),
                "passed": sum(r["status"] == "passed" for r in rows),
                "failed": sum(r["status"] == "failed" for r in rows),
                "skipped": 0,
                "pending": 0,
                "other": 0,
            }
            run = output / "2026-01-01__00-00-00"
            verifier = run / f"{task_dir.name}__trial" / "verifier"
            verifier.mkdir(parents=True)
            (run / "result.json").write_text(
                json.dumps(
                    {
                        "n_total_trials": 1,
                        "finished_at": "2026-01-01T00:01:00Z",
                        "stats": {
                            "n_completed_trials": 1,
                            "n_errored_trials": 0,
                            "n_running_trials": 0,
                            "n_pending_trials": 0,
                            "n_cancelled_trials": 0,
                            "evals": {agent + "__adhoc": {"n_errors": 0, "metrics": [{"mean": reward}]}},
                        },
                    }
                ),
                encoding="utf-8",
            )
            (verifier.parent / "result.json").write_text(
                json.dumps(
                    {
                        "agent_info": {"name": agent},
                        "verifier_result": {"rewards": {"reward": reward}},
                        "exception_info": None,
                        "finished_at": "2026-01-01T00:01:00Z",
                        "verifier": {"finished_at": "2026-01-01T00:00:59Z"},
                    }
                ),
                encoding="utf-8",
            )
            (verifier / "ctrf.json").write_text(
                json.dumps({"results": {"summary": counts, "tests": rows}}),
                encoding="utf-8",
            )
            (verifier / "test-stdout.txt").write_text(
                "\\n".join(("FAILED " if r["status"] == "failed" else "PASSED ") + r["name"] for r in rows)
                + "\\n",
                encoding="utf-8",
            )
            """
        ).lstrip(),
        encoding="utf-8",
    )
    return [sys.executable, str(script)]


def test_batch_discovery_generation_isolation_baseline_and_summary(tmp_path):
    repo, commit = _init_repo(tmp_path)
    specs_dir = tmp_path / "specs"
    sources_dir = tmp_path / "sources"
    packages_dir = tmp_path / "packages"
    _add_spec(
        specs_dir, sources_dir, packages_dir, repo, commit,
        task_id="alpha-feat", description="Add alpha feature to sample core.", feature_fn="feat_a",
    )
    _add_spec(
        specs_dir, sources_dir, packages_dir, repo, commit,
        task_id="beta-feat", description="Add beta feature to sample core.", feature_fn="feat_b",
    )

    out_dir = tmp_path / "batch-out"
    summary = run_batch(specs_dir, out_dir)

    assert summary["status"] == "passed"
    assert summary["spec_count"] == 2
    assert summary["passed_count"] == 2
    assert summary["failed_count"] == 0
    assert [t["task_id"] for t in summary["tasks"]] == ["alpha-feat", "beta-feat"]
    assert all(t["baseline_status"] == "passed" for t in summary["tasks"])
    assert all(t["harbor_status"] == "not_run" for t in summary["tasks"])
    assert (out_dir / "batch-summary.json").is_file()
    assert (out_dir / "BATCH_SUMMARY.md").is_file()
    assert (out_dir / "tasks" / "alpha-feat" / "package" / "task.toml").is_file()
    assert (out_dir / "tasks" / "beta-feat" / "package" / "task.toml").is_file()


def test_batch_rejects_invalid_and_duplicate_specs_before_generation(tmp_path):
    repo, commit = _init_repo(tmp_path)
    specs_dir = tmp_path / "specs"
    sources_dir = tmp_path / "sources"
    packages_dir = tmp_path / "packages"
    _add_spec(
        specs_dir, sources_dir, packages_dir, repo, commit,
        task_id="alpha-feat", description="Add alpha feature to sample core.",
    )
    # Duplicate task_id against reference package
    ref_dir = tmp_path / "refs"
    (ref_dir / "alpha-feat").mkdir(parents=True)
    (ref_dir / "alpha-feat" / "task.toml").write_text('[task]\nname="alpha-feat"\n', encoding="utf-8")
    (ref_dir / "alpha-feat" / "fail_to_pass.json").write_text('["test_outputs.py::test_x"]\n', encoding="utf-8")

    # Also add an invalid spec
    (specs_dir / "broken.json").write_text('{"task_id": "broken"}\n', encoding="utf-8")

    out_dir = tmp_path / "batch-rejected"
    summary = run_batch(specs_dir, out_dir, reference_dir=ref_dir)

    assert summary["status"] == "failed"
    assert summary["failed_count"] == 2
    assert not (out_dir / "tasks").exists()
    assert (out_dir / "batch-summary.json").is_file()


def test_batch_protects_existing_and_in_repo_output_directories(tmp_path):
    repo, commit = _init_repo(tmp_path)
    specs_dir = tmp_path / "specs"
    _add_spec(
        specs_dir, tmp_path / "sources", tmp_path / "packages", repo, commit,
        task_id="alpha-feat", description="Add alpha feature.",
    )

    existing = tmp_path / "already-exists"
    existing.mkdir()
    with pytest.raises(BatchError, match="Refusing to use existing"):
        run_batch(specs_dir, existing)

    with pytest.raises(BatchError, match="outside configured source repository"):
        run_batch(specs_dir, repo / "inside-repo-out")


def test_batch_partial_task_failure_handling(tmp_path):
    repo, commit = _init_repo(tmp_path)
    specs_dir = tmp_path / "specs"
    sources_dir = tmp_path / "sources"
    packages_dir = tmp_path / "packages"
    _add_spec(
        specs_dir, sources_dir, packages_dir, repo, commit,
        task_id="alpha-feat", description="Add alpha feature.", feature_fn="feat_a", feature_expected=True,
    )
    # beta-feat passes on baseline (feature_expected=False -> `not feat_b()` is True on baseline), so baseline validation fails!
    _add_spec(
        specs_dir, sources_dir, packages_dir, repo, commit,
        task_id="beta-feat", description="Add beta feature.", feature_fn="feat_b", feature_expected=False,
    )

    out_dir = tmp_path / "batch-partial"
    summary = run_batch(specs_dir, out_dir)

    assert summary["status"] == "failed"
    assert summary["passed_count"] == 1
    assert summary["failed_count"] == 1
    by_id = {item["task_id"]: item for item in summary["tasks"]}
    assert by_id["alpha-feat"]["status"] == "passed"
    assert by_id["beta-feat"]["status"] == "failed"
    assert by_id["beta-feat"]["baseline_status"] == "failed"


def test_batch_dry_run_writes_no_files(tmp_path):
    repo, commit = _init_repo(tmp_path)
    specs_dir = tmp_path / "specs"
    _add_spec(
        specs_dir, tmp_path / "sources", tmp_path / "packages", repo, commit,
        task_id="alpha-feat", description="Add alpha feature.",
    )

    out_dir = tmp_path / "batch-dry"
    exit_code = cli_main(
        ["batch", "--specs-dir", str(specs_dir), "--output-dir", str(out_dir), "--dry-run"]
    )
    assert exit_code == 0
    assert not out_dir.exists()


def test_batch_harbor_orchestration_with_mocked_runner(tmp_path):
    repo, commit = _init_repo(tmp_path)
    specs_dir = tmp_path / "specs"
    sources_dir = tmp_path / "sources"
    packages_dir = tmp_path / "packages"
    _add_spec(
        specs_dir, sources_dir, packages_dir, repo, commit,
        task_id="alpha-feat", description="Add alpha feature.", feature_fn="feat_a",
    )
    _add_spec(
        specs_dir, sources_dir, packages_dir, repo, commit,
        task_id="beta-feat", description="Add beta feature.", feature_fn="feat_b",
    )

    out_dir = tmp_path / "batch-harbor"
    summary = run_batch(
        specs_dir,
        out_dir,
        run_harbor=True,
        harbor_runner=HarborRunner(_fake_harbor(tmp_path)),
    )

    assert summary["status"] == "passed"
    assert summary["run_harbor"] is True
    assert all(t["harbor_status"] == "passed" for t in summary["tasks"])
    assert all(t["harbor_nop_reward"] == 0.0 for t in summary["tasks"])
    assert all(t["harbor_oracle_reward"] == 1.0 for t in summary["tasks"])

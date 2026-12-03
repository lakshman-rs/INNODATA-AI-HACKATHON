from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest


TASK_GENERATION = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK_GENERATION))
sys.path.insert(0, str(TASK_GENERATION / "testing"))

from cli import main as cli_main  # noqa: E402
from task_quality import (  # noqa: E402
    DuplicateThresholds,
    QUALITY_WEIGHTS,
    detect_duplicates,
    evaluate_task_quality,
    score_task_quality,
    write_quality_report,
)


def _create_synthetic_task(
    root: Path,
    *,
    task_id: str = "custom-feature",
    task_name: str = "Custom Feature",
    description: str = "Add deterministic retry jitter to the HTTP client.",
    criteria: list[str] | None = None,
    feature_ids: list[str] | None = None,
    regression_ids: list[str] | None = None,
    solve_body: str = "#!/bin/sh\npython3 -c \"print('patched')\"\n",
    test_body: str | None = None,
    write_spec: bool = True,
) -> tuple[Path, Path]:
    pkg = root / "packages" / task_id
    (pkg / "solution").mkdir(parents=True, exist_ok=True)
    (pkg / "tests").mkdir(parents=True, exist_ok=True)
    (root / "repo" / "src").mkdir(parents=True, exist_ok=True)
    (root / "repo" / "tests").mkdir(parents=True, exist_ok=True)

    feat = feature_ids if feature_ids is not None else ["test_outputs.py::test_retry_jitter"]
    reg = regression_ids if regression_ids is not None else ["test_outputs.py::test_default_timeout"]
    crit = (
        criteria
        if criteria is not None
        else [
            "Retry backoff supports configurable jitter bounds.",
            "Existing non-retried requests behave identically.",
        ]
    )

    (pkg / "task.toml").write_text(
        f'[task]\nname = "innodata/{task_id}"\ndescription = "{description}"\n',
        encoding="utf-8",
    )
    criteria_md = "\n".join(f"- {item}" for item in crit)
    (pkg / "instruction.md").write_text(
        f"# Feature: {task_name}\n\n## Objective\n\n{description}\n\n"
        f"## Acceptance Criteria\n\n{criteria_md}\n",
        encoding="utf-8",
    )
    (pkg / "fail_to_pass.json").write_text(json.dumps(feat, indent=2) + "\n", encoding="utf-8")
    (pkg / "pass_to_pass.json").write_text(json.dumps(reg, indent=2) + "\n", encoding="utf-8")
    if solve_body is not None:
        (pkg / "solution" / "solve.sh").write_text(solve_body, encoding="utf-8")

    if test_body is None:
        test_lines = ["def test_retry_jitter():\n    assert True\n"]
        test_lines.append("def test_default_timeout():\n    assert 1 == 1\n")
        (pkg / "tests" / "test_outputs.py").write_text("\n".join(test_lines), encoding="utf-8")
    elif test_body:
        (pkg / "tests" / "test_outputs.py").write_text(test_body, encoding="utf-8")

    spec_path = root / "specs" / f"{task_id}.json"
    if write_spec:
        spec_path.parent.mkdir(parents=True, exist_ok=True)
        spec = {
            "task_id": task_id,
            "task_name": task_name,
            "repository_path": "../repo",
            "repository_layout": {
                "source_directory": "src",
                "test_directory": "tests",
            },
            "baseline_git_commit": "a" * 40,
            "feature_description": description,
            "acceptance_criteria": crit,
            "feature_pytest_node_ids": feat,
            "regression_pytest_node_ids": reg,
            "reference_solution_location": f"../packages/{task_id}/solution/solve.sh",
            "output_task_package_directory": f"../packages/{task_id}",
        }
        spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    return spec_path, pkg


def test_weights_sum_to_100():
    assert sum(QUALITY_WEIGHTS.values()) == 100


def test_high_quality_task_scores_100_and_is_deterministic(tmp_path):
    spec_path, _ = _create_synthetic_task(tmp_path)

    first = score_task_quality(spec_path)
    second = score_task_quality(spec_path)

    assert first == second
    assert first["total_score"] == 100
    assert first["status"] == "PASS"
    assert all(c["status"] == "PASS" for c in first["criteria"])


def test_weak_task_with_trivial_solution_and_empty_assertion_fails(tmp_path):
    spec_path, _ = _create_synthetic_task(
        tmp_path,
        criteria=["Works"],
        solve_body="#!/bin/sh\nexit 0\n",
        test_body="def test_retry_jitter():\n    pass\n\ndef test_default_timeout():\n    assert True\n",
    )

    result = score_task_quality(spec_path)
    by_name = {c["criterion"]: c for c in result["criteria"]}

    assert result["status"] == "FAIL"
    assert result["total_score"] < 80
    assert by_name["solution_script_substance"]["status"] == "FAIL"
    assert by_name["feature_test_coverage"]["status"] == "FAIL"
    assert by_name["acceptance_criteria_specificity"]["status"] == "WARNING"


def test_missing_evidence_is_reported_and_not_treated_as_pass(tmp_path):
    _, pkg = _create_synthetic_task(
        tmp_path,
        write_spec=False,
        solve_body=None,
        test_body="",
    )
    (pkg / "tests" / "test_outputs.py").unlink(missing_ok=True)
    (pkg / "tests").rmdir()

    result = score_task_quality(pkg)
    by_name = {c["criterion"]: c for c in result["criteria"]}

    assert result["status"] == "FAIL"
    assert by_name["specification_completeness"]["status"] == "WARNING"
    assert by_name["solution_script_substance"]["status"] == "FAIL"
    assert by_name["solution_script_substance"]["evidence_present"] is False
    assert by_name["feature_test_coverage"]["evidence_present"] is False


def test_missing_optional_package_files_handled_gracefully(tmp_path):
    _, pkg = _create_synthetic_task(tmp_path, write_spec=False)
    (pkg / "task.toml").unlink()

    result = score_task_quality(pkg)
    by_name = {c["criterion"]: c for c in result["criteria"]}
    assert by_name["specification_completeness"]["status"] == "FAIL"
    assert any("Missing task.toml" in item for item in result["limitations"])


def test_exact_task_id_and_selector_and_description_duplicates(tmp_path):
    ref_root = tmp_path / "refs"
    spec_a, _ = _create_synthetic_task(
        ref_root / "a",
        task_id="task-alpha",
        description="Add structured JSON logging formatter for CLI errors.",
        feature_ids=["test_outputs.py::test_json_error_format"],
    )
    # Copy spec into refs/ directly so discover_reference_tasks finds it
    ref_specs = tmp_path / "ref_specs"
    ref_specs.mkdir()
    (ref_specs / "task-alpha.json").write_text(
        spec_a.read_text(encoding="utf-8"), encoding="utf-8"
    )

    # Same task_id, same normalized description, same selector
    cand_spec, _ = _create_synthetic_task(
        tmp_path / "cand",
        task_id="task-alpha",
        description="  add structured json logging formatter for cli errors! ",
        feature_ids=["test_outputs.py::test_json_error_format"],
    )

    dup = detect_duplicates(cand_spec, reference_dir=ref_specs)
    assert dup["status"] == "FAIL"
    assert dup["findings"][0]["classification"] == "exact_duplicate"
    reasons = " ".join(dup["findings"][0]["reasons"])
    assert "task_id" in reasons
    assert "feature_description" in reasons
    assert "Exact duplicate feature test selectors" in reasons


def test_near_duplicate_description_triggers_warning(tmp_path):
    _create_synthetic_task(
        tmp_path / "holder",
        task_id="option-groups",
        description="Organize command options under named headings in CLI help output.",
        feature_ids=["test_outputs.py::test_option_groups_help"],
        write_spec=False,
    )
    ref_pkgs_dir = tmp_path / "holder" / "packages"

    cand_spec, _ = _create_synthetic_task(
        tmp_path / "cand",
        task_id="grouped-cli-options",
        description="Organize command options under named sections in CLI help output.",
        feature_ids=["test_outputs.py::test_grouped_sections"],
    )

    dup = detect_duplicates(
        cand_spec,
        reference_dir=ref_pkgs_dir,
        thresholds=DuplicateThresholds(description_similarity_warning=0.65),
    )
    assert dup["status"] == "WARNING"
    assert dup["findings"][0]["classification"] == "near_duplicate"


def test_distinct_tasks_in_same_repo_are_not_flagged(tmp_path):
    _create_synthetic_task(
        tmp_path / "refs",
        task_id="lifecycle-hooks",
        task_name="Command Lifecycle Hooks",
        description="Add pre_invoke and post_invoke lifecycle callbacks to Command.",
        criteria=[
            "pre_invoke runs before command callback.",
            "post_invoke receives execution result.",
        ],
        feature_ids=["test_outputs.py::test_pre_and_post_hooks"],
        write_spec=False,
    )
    cand_spec, _ = _create_synthetic_task(
        tmp_path / "cand",
        task_id="prompt-formatting",
        task_name="Prompt Formatting",
        description="Support custom prompt formatter callables for interactive inputs.",
        criteria=[
            "click.prompt accepts formatter callable.",
            "Default prompt formatting is unchanged when omitted.",
        ],
        feature_ids=["test_outputs.py::test_custom_prompt_formatter"],
    )

    dup = detect_duplicates(cand_spec, reference_dir=tmp_path / "refs" / "packages")
    assert dup["status"] == "PASS"
    assert dup["findings"] == []


def test_empty_reference_dir_and_malformed_inputs_and_read_only(tmp_path):
    spec_path, pkg = _create_synthetic_task(tmp_path / "cand")
    empty_refs = tmp_path / "empty_refs"
    empty_refs.mkdir()

    before_files = sorted(p.relative_to(pkg).as_posix() for p in pkg.rglob("*"))
    report = evaluate_task_quality(spec_path, reference_dir=empty_refs)
    after_files = sorted(p.relative_to(pkg).as_posix() for p in pkg.rglob("*"))

    assert before_files == after_files
    assert report["overall_status"] == "PASS"
    assert report["duplicates"]["compared_count"] == 0

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        score_task_quality(bad_json)

    with pytest.raises(FileNotFoundError):
        score_task_quality(tmp_path / "missing-task")


def test_cli_quality_command_json_output_and_non_overwrite(tmp_path, capsys):
    spec_path, _ = _create_synthetic_task(tmp_path)
    out_dir = tmp_path / "quality-out"

    exit_code = cli_main(
        [
            "quality",
            "--target",
            str(spec_path),
            "--output-dir",
            str(out_dir),
            "--json",
        ]
    )
    captured = capsys.readouterr()
    payload = json.loads(captured.out)

    assert exit_code == 0
    assert payload["overall_status"] == "PASS"
    assert (out_dir / "quality-report.json").is_file()
    assert (out_dir / "QUALITY_REPORT.md").is_file()

    # Refuses to overwrite existing output directory
    second_exit = cli_main(
        [
            "quality",
            "--target",
            str(spec_path),
            "--output-dir",
            str(out_dir),
        ]
    )
    assert second_exit == 1


def test_invalid_nested_spec_fields_fail_specification_scoring(tmp_path):
    spec_path, _ = _create_synthetic_task(tmp_path)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    spec["repository_layout"] = {"source_directory": "", "test_directory": "tests"}
    spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")

    result = score_task_quality(spec_path)
    by_name = {c["criterion"]: c for c in result["criteria"]}
    assert by_name["specification_completeness"]["status"] == "FAIL"
    assert by_name["specification_completeness"]["score"] < 20
    assert result["status"] == "FAIL"


def test_whitespace_only_spec_values_fail_specification_scoring(tmp_path):
    spec_path, _ = _create_synthetic_task(tmp_path)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    spec["task_name"] = "   "
    spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")

    result = score_task_quality(spec_path)
    by_name = {c["criterion"]: c for c in result["criteria"]}
    assert by_name["specification_completeness"]["status"] == "FAIL"
    assert result["status"] == "FAIL"


def test_nested_test_directory_and_class_scoped_selectors(tmp_path):
    spec_path, pkg = _create_synthetic_task(
        tmp_path,
        feature_ids=["unit/test_cli.py::TestGroup::test_nested_feature"],
        regression_ids=["unit/test_cli.py::TestGroup::test_nested_regression"],
    )
    (pkg / "tests" / "test_outputs.py").unlink()
    (pkg / "tests" / "unit").mkdir()
    (pkg / "tests" / "unit" / "test_cli.py").write_text(
        "class TestGroup:\n"
        "    def test_nested_feature(self):\n"
        "        assert 2 + 2 == 4\n\n"
        "    def test_nested_regression(self):\n"
        "        assert True\n",
        encoding="utf-8",
    )

    result = score_task_quality(spec_path)
    by_name = {c["criterion"]: c for c in result["criteria"]}
    assert by_name["feature_test_coverage"]["status"] == "PASS"
    assert by_name["regression_test_balance"]["status"] == "PASS"
    assert result["total_score"] == 100


def test_same_short_test_name_in_different_files_does_not_collide(tmp_path):
    spec_path, pkg = _create_synthetic_task(
        tmp_path,
        feature_ids=["test_a.py::test_shared"],
        regression_ids=["test_b.py::test_shared"],
    )
    (pkg / "tests" / "test_outputs.py").unlink()
    (pkg / "tests" / "test_a.py").write_text(
        "def test_shared():\n    pass\n", encoding="utf-8"
    )
    (pkg / "tests" / "test_b.py").write_text(
        "def test_shared():\n    assert True\n", encoding="utf-8"
    )

    result = score_task_quality(spec_path)
    by_name = {c["criterion"]: c for c in result["criteria"]}
    assert by_name["feature_test_coverage"]["status"] == "FAIL"
    assert by_name["regression_test_balance"]["status"] == "FAIL"  # overlapping normalized names


def test_same_short_name_distinct_selectors_no_ast_collision(tmp_path):
    spec_path, pkg = _create_synthetic_task(
        tmp_path,
        feature_ids=["test_a.py::test_alpha"],
        regression_ids=["test_b.py::test_beta"],
    )
    (pkg / "tests" / "test_outputs.py").unlink()
    # Both files have a helper test_common; test_a.py::test_alpha has assert, test_b.py::test_alpha has pass
    (pkg / "tests" / "test_a.py").write_text(
        "def test_alpha():\n    assert True\n", encoding="utf-8"
    )
    (pkg / "tests" / "test_b.py").write_text(
        "def test_alpha():\n    pass\n\ndef test_beta():\n    assert True\n",
        encoding="utf-8",
    )

    result = score_task_quality(spec_path)
    by_name = {c["criterion"]: c for c in result["criteria"]}
    assert by_name["feature_test_coverage"]["status"] == "PASS"
    assert by_name["regression_test_balance"]["status"] == "PASS"


def test_jaccard_overlap_with_unequal_selector_counts(tmp_path):
    _create_synthetic_task(
        tmp_path / "refs",
        task_id="large-task",
        description="Add comprehensive subcommand completion.",
        criteria=["Shell completion lists dynamic subcommands."],
        feature_ids=[
            f"test_outputs.py::test_case_{idx}" for idx in range(9)
        ] + ["test_outputs.py::test_shared_one"],
        write_spec=False,
    )
    cand_spec, _ = _create_synthetic_task(
        tmp_path / "cand",
        task_id="small-task",
        description="Support custom environment prefix.",
        criteria=["Environment variable prefix is configurable per command."],
        feature_ids=["test_outputs.py::test_shared_one"],
    )

    # 1 shared out of 10 union = 0.10 Jaccard (< 0.50), should NOT flag near_duplicate
    dup = detect_duplicates(cand_spec, reference_dir=tmp_path / "refs" / "packages")
    assert dup["status"] == "PASS"
    assert dup["findings"] == []


def test_generic_shared_acceptance_criteria_not_flagged(tmp_path):
    generic_criteria = [
        "Existing parsing and invocation behavior is unchanged.",
        "Focused feature and regression tests pass.",
    ]
    _create_synthetic_task(
        tmp_path / "refs",
        task_id="task-one",
        description="Add JSON schema export for CLI command trees.",
        criteria=generic_criteria,
        feature_ids=["test_outputs.py::test_json_schema_export"],
        write_spec=False,
    )
    cand_spec, _ = _create_synthetic_task(
        tmp_path / "cand",
        task_id="task-two",
        description="Support colorized stderr logging for warning messages.",
        criteria=generic_criteria,
        feature_ids=["test_outputs.py::test_colorized_stderr"],
    )

    dup = detect_duplicates(cand_spec, reference_dir=tmp_path / "refs" / "packages")
    assert dup["status"] == "PASS"
    assert dup["findings"] == []


def test_single_valid_acceptance_criterion_passes(tmp_path):
    spec_path, _ = _create_synthetic_task(
        tmp_path,
        criteria=["The --json flag outputs valid JSON to stdout without ANSI escapes."],
    )

    result = score_task_quality(spec_path)
    by_name = {c["criterion"]: c for c in result["criteria"]}
    assert by_name["acceptance_criteria_specificity"]["status"] == "PASS"
    assert result["status"] == "PASS"


def test_compared_count_excludes_self_comparison(tmp_path):
    _create_synthetic_task(
        tmp_path / "refs",
        task_id="task-one",
        description="Add custom help epilog formatting.",
        feature_ids=["test_outputs.py::test_epilog"],
        write_spec=False,
    )
    _, pkg_two = _create_synthetic_task(
        tmp_path / "refs",
        task_id="task-two",
        description="Add environment variable prefix inheritance.",
        feature_ids=["test_outputs.py::test_env_prefix"],
        write_spec=False,
    )

    dup = detect_duplicates(pkg_two, reference_dir=tmp_path / "refs" / "packages")
    assert dup["compared_count"] == 1
    assert dup["status"] == "PASS"


def test_broken_symlink_output_path_is_refused(tmp_path, monkeypatch):
    spec_path, _ = _create_synthetic_task(tmp_path)
    report = evaluate_task_quality(spec_path)
    broken_link = tmp_path / "broken-out"
    try:
        broken_link.symlink_to(tmp_path / "nonexistent-target")
    except OSError:
        monkeypatch.setattr(Path, "is_symlink", lambda self: self == broken_link)

    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        write_quality_report(report, broken_link)

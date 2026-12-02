import json
import sys
from pathlib import Path

import pytest


CONFIG_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CONFIG_DIR))

from task_spec_validator import (  # noqa: E402
    TaskSpecValidationError,
    load_and_validate_task_spec,
    validate_task_spec,
)


def _valid_spec(tmp_path: Path) -> dict:
    repository = tmp_path / "repository"
    (repository / "src" / "sample").mkdir(parents=True)
    (repository / "tests").mkdir()
    (tmp_path / "output").mkdir()
    solution = tmp_path / "solve.sh"
    solution.write_text("#!/bin/sh\n", encoding="utf-8")

    return {
        "task_id": "sample-task",
        "task_name": "Sample Task",
        "repository_path": "repository",
        "repository_layout": {
            "source_directory": "src/sample",
            "test_directory": "tests",
        },
        "baseline_git_commit": "a" * 40,
        "feature_description": "Add the sample behavior.",
        "acceptance_criteria": ["The behavior is available."],
        "feature_pytest_node_ids": ["test_feature"],
        "regression_pytest_node_ids": ["test_regression"],
        "reference_solution_location": "solve.sh",
        "output_task_package_directory": "output/new-task",
    }


def test_valid_click_option_groups_example():
    spec_path = CONFIG_DIR / "click-option-groups.json"

    spec = load_and_validate_task_spec(spec_path)

    assert spec["baseline_git_commit"] == "08b803cf32ceb2ae6a772c62d5da42757a897d44"
    assert spec["feature_pytest_node_ids"] == [
        "test_outputs.py::test_named_option_groups_combine_in_parameter_order",
        "test_outputs.py::test_option_decorator_accepts_help_group",
        "test_outputs.py::test_hidden_group_options_are_not_displayed_or_left_as_empty_headings",
        "test_outputs.py::test_help_group_validation",
    ]
    assert spec["regression_pytest_node_ids"] == [
        "test_outputs.py::test_ungrouped_help_output_is_unchanged"
    ]


def test_valid_spec_allows_output_directory_that_does_not_exist(tmp_path):
    spec = _valid_spec(tmp_path)

    assert validate_task_spec(spec, base_dir=tmp_path) is spec
    assert not (tmp_path / "output" / "new-task").exists()


def test_missing_required_field_is_rejected(tmp_path):
    spec = _valid_spec(tmp_path)
    del spec["task_name"]

    with pytest.raises(TaskSpecValidationError, match="task_name"):
        validate_task_spec(spec, base_dir=tmp_path)


def test_wrong_field_type_is_rejected(tmp_path):
    spec = _valid_spec(tmp_path)
    spec["acceptance_criteria"] = "not an array"

    with pytest.raises(TaskSpecValidationError, match="acceptance_criteria"):
        validate_task_spec(spec, base_dir=tmp_path)


def test_invalid_commit_hash_is_rejected(tmp_path):
    spec = _valid_spec(tmp_path)
    spec["baseline_git_commit"] = "not-a-commit"

    with pytest.raises(TaskSpecValidationError, match="40 hexadecimal"):
        validate_task_spec(spec, base_dir=tmp_path)


def test_empty_selector_list_is_rejected(tmp_path):
    spec = _valid_spec(tmp_path)
    spec["feature_pytest_node_ids"] = []

    with pytest.raises(TaskSpecValidationError, match="feature_pytest_node_ids"):
        validate_task_spec(spec, base_dir=tmp_path)


def test_overlapping_selectors_are_rejected(tmp_path):
    spec = _valid_spec(tmp_path)
    spec["regression_pytest_node_ids"] = ["test_feature"]

    with pytest.raises(TaskSpecValidationError, match="must be disjoint"):
        validate_task_spec(spec, base_dir=tmp_path)


def test_missing_repository_directory_is_rejected(tmp_path):
    spec = _valid_spec(tmp_path)
    spec["repository_path"] = "missing-repository"

    with pytest.raises(TaskSpecValidationError, match="repository_path"):
        validate_task_spec(spec, base_dir=tmp_path)


def test_repository_layout_must_exist_inside_repository(tmp_path):
    spec = _valid_spec(tmp_path)
    spec["repository_layout"]["source_directory"] = "../outside"

    with pytest.raises(TaskSpecValidationError, match="inside repository_path"):
        validate_task_spec(spec, base_dir=tmp_path)


def test_missing_reference_solution_is_rejected(tmp_path):
    spec = _valid_spec(tmp_path)
    spec["reference_solution_location"] = "missing-solution.sh"

    with pytest.raises(TaskSpecValidationError, match="reference_solution_location"):
        validate_task_spec(spec, base_dir=tmp_path)


def test_output_parent_must_exist(tmp_path):
    spec = _valid_spec(tmp_path)
    spec["output_task_package_directory"] = "missing-parent/task"

    with pytest.raises(TaskSpecValidationError, match="parent is not an existing directory"):
        validate_task_spec(spec, base_dir=tmp_path)


def test_json_file_errors_are_reported(tmp_path):
    invalid_json = tmp_path / "invalid.json"
    invalid_json.write_text("{", encoding="utf-8")

    with pytest.raises(TaskSpecValidationError, match="Invalid JSON"):
        load_and_validate_task_spec(invalid_json)


def test_schema_is_valid_json_and_declares_required_fields():
    schema_path = CONFIG_DIR / "task_spec.schema.json"

    schema = json.loads(schema_path.read_text(encoding="utf-8"))

    assert set(schema["required"]) == {
        "task_id",
        "task_name",
        "repository_path",
        "repository_layout",
        "baseline_git_commit",
        "feature_description",
        "acceptance_criteria",
        "feature_pytest_node_ids",
        "regression_pytest_node_ids",
        "reference_solution_location",
        "output_task_package_directory",
    }

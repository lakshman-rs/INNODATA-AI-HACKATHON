"""Validate Coding Task Factory task specifications without changing files."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


_REQUIRED_FIELDS = {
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
_LAYOUT_FIELDS = {"source_directory", "test_directory"}
_COMMIT_PATTERN = re.compile(r"[0-9a-fA-F]{40}\Z")
_STRING_FIELDS = (
    "task_id",
    "task_name",
    "repository_path",
    "baseline_git_commit",
    "feature_description",
    "reference_solution_location",
    "output_task_package_directory",
)


class TaskSpecValidationError(ValueError):
    """Raised when a task specification is malformed or references invalid paths."""


def _is_nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _resolve_path(value: str, base_dir: Path) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = base_dir / path
    return path.resolve()


def _format_errors(errors: list[str]) -> TaskSpecValidationError:
    return TaskSpecValidationError(
        "Invalid task specification:\n" + "\n".join(f"- {error}" for error in errors)
    )


def validate_task_spec(spec: Any, *, base_dir: str | Path) -> dict[str, Any]:
    """Validate a decoded JSON specification and return it unchanged.

    Relative top-level paths are resolved from ``base_dir``. Repository layout
    paths are resolved from ``repository_path`` and must remain inside it.
    """
    if not isinstance(spec, dict):
        raise TaskSpecValidationError("Invalid task specification: expected a JSON object.")

    errors: list[str] = []
    missing = sorted(_REQUIRED_FIELDS - spec.keys())
    unexpected = sorted(spec.keys() - _REQUIRED_FIELDS)
    if missing:
        errors.append("missing required field(s): " + ", ".join(missing))
    if unexpected:
        errors.append("unexpected field(s): " + ", ".join(unexpected))

    for field in _STRING_FIELDS:
        if field in spec and not _is_nonempty_string(spec[field]):
            errors.append(f"{field} must be a non-empty string.")

    commit = spec.get("baseline_git_commit")
    if _is_nonempty_string(commit) and not _COMMIT_PATTERN.fullmatch(commit):
        errors.append("baseline_git_commit must contain exactly 40 hexadecimal characters.")

    layout = spec.get("repository_layout")
    if not isinstance(layout, dict):
        if "repository_layout" in spec:
            errors.append("repository_layout must be an object.")
    else:
        missing_layout = sorted(_LAYOUT_FIELDS - layout.keys())
        unexpected_layout = sorted(layout.keys() - _LAYOUT_FIELDS)
        if missing_layout:
            errors.append(
                "repository_layout is missing field(s): " + ", ".join(missing_layout)
            )
        if unexpected_layout:
            errors.append(
                "repository_layout has unexpected field(s): "
                + ", ".join(unexpected_layout)
            )
        for field in _LAYOUT_FIELDS:
            if field in layout and not _is_nonempty_string(layout[field]):
                errors.append(f"repository_layout.{field} must be a non-empty string.")

    for field in ("acceptance_criteria", "feature_pytest_node_ids", "regression_pytest_node_ids"):
        values = spec.get(field)
        if not isinstance(values, list):
            if field in spec:
                errors.append(f"{field} must be an array of non-empty strings.")
            continue
        if not values:
            errors.append(f"{field} must contain at least one item.")
        if any(not _is_nonempty_string(value) for value in values):
            errors.append(f"{field} must contain only non-empty strings.")
        string_values = [value for value in values if isinstance(value, str)]
        if len(string_values) != len(set(string_values)):
            errors.append(f"{field} must not contain duplicate items.")

    feature_ids = spec.get("feature_pytest_node_ids")
    regression_ids = spec.get("regression_pytest_node_ids")
    if isinstance(feature_ids, list) and isinstance(regression_ids, list):
        if all(isinstance(item, str) for item in feature_ids + regression_ids):
            overlap = sorted(set(feature_ids) & set(regression_ids))
            if overlap:
                errors.append(
                    "feature_pytest_node_ids and regression_pytest_node_ids "
                    "must be disjoint; overlap: " + ", ".join(overlap)
                )

    if errors:
        raise _format_errors(errors)

    base = Path(base_dir).expanduser().resolve()
    repository = _resolve_path(spec["repository_path"], base)
    if not repository.is_dir():
        errors.append(f"repository_path is not an existing directory: {repository}")
    else:
        for field in sorted(_LAYOUT_FIELDS):
            relative = Path(spec["repository_layout"][field]).expanduser()
            if relative.is_absolute():
                errors.append(f"repository_layout.{field} must be relative to repository_path.")
                continue
            directory = (repository / relative).resolve()
            try:
                directory.relative_to(repository)
            except ValueError:
                errors.append(
                    f"repository_layout.{field} must resolve inside repository_path."
                )
                continue
            if not directory.is_dir():
                errors.append(
                    f"repository_layout.{field} is not an existing directory: {directory}"
                )

    solution = _resolve_path(spec["reference_solution_location"], base)
    if not solution.exists():
        errors.append(f"reference_solution_location does not exist: {solution}")

    output_dir = _resolve_path(spec["output_task_package_directory"], base)
    if not output_dir.parent.is_dir():
        errors.append(
            "output_task_package_directory parent is not an existing directory: "
            f"{output_dir.parent}"
        )
    elif output_dir.exists() and not output_dir.is_dir():
        errors.append(
            f"output_task_package_directory exists but is not a directory: {output_dir}"
        )

    if errors:
        raise _format_errors(errors)

    return spec


def load_and_validate_task_spec(spec_path: str | Path) -> dict[str, Any]:
    """Load a JSON task specification and validate it relative to its file."""
    path = Path(spec_path).expanduser().resolve()
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise TaskSpecValidationError(f"Cannot read task specification {path}: {error}") from error

    try:
        spec = json.loads(text)
    except json.JSONDecodeError as error:
        raise TaskSpecValidationError(
            f"Invalid JSON in {path} at line {error.lineno}, column {error.colno}: "
            f"{error.msg}"
        ) from error

    return validate_task_spec(spec, base_dir=path.parent)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate a Coding Task Factory JSON task specification."
    )
    parser.add_argument("specification", type=Path, help="Path to the JSON specification.")
    args = parser.parse_args(argv)

    try:
        spec = load_and_validate_task_spec(args.specification)
    except TaskSpecValidationError as error:
        print(error, file=sys.stderr)
        return 1

    print(f"Valid task specification: {spec['task_id']} ({args.specification})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Validate generated task packages and their pytest selector manifests."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any


_CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"
if str(_CONFIG_DIR) not in sys.path:
    sys.path.insert(0, str(_CONFIG_DIR))

from task_spec_validator import (  # noqa: E402
    TaskSpecValidationError,
    load_and_validate_task_spec,
)


class TaskSpecificationError(ValueError):
    """Raised when a spec or generated package fails validation."""


@dataclass(frozen=True)
class SelectorValidation:
    specification: dict[str, Any]
    specification_path: Path
    package_directory: Path
    feature_node_ids: tuple[str, ...]
    regression_node_ids: tuple[str, ...]
    collected_node_ids: tuple[str, ...]


def _resolve_spec_path(value: str, base_dir: Path) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = base_dir / path
    return path.resolve()


def _node_id_file(node_id: str) -> PurePosixPath:
    if "::" not in node_id:
        raise TaskSpecificationError(
            f"Selector is not a fully qualified pytest node ID: {node_id}"
        )
    module = node_id.split("::", 1)[0].replace("\\", "/")
    path = PurePosixPath(module)
    if path.is_absolute() or ".." in path.parts or path.suffix != ".py":
        raise TaskSpecificationError(
            f"Selector must start with a relative Python test file: {node_id}"
        )
    return path


def _load_manifest(path: Path, field: str) -> list[str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise TaskSpecificationError(f"Cannot read {field} manifest: {error}") from error
    except json.JSONDecodeError as error:
        raise TaskSpecificationError(
            f"Malformed {field} manifest JSON at line {error.lineno}: {error.msg}"
        ) from error
    if (
        not isinstance(data, list)
        or not data
        or any(not isinstance(item, str) or not item.strip() for item in data)
    ):
        raise TaskSpecificationError(f"{field} manifest must be a non-empty string array.")
    if len(data) != len(set(data)):
        raise TaskSpecificationError(f"{field} manifest contains duplicate selectors.")
    return data


def _manifests_match(manifest: list[str], selectors: list[str]) -> bool:
    """Accept legacy short function names as well as fully qualified node IDs."""
    remaining = list(selectors)
    for item in manifest:
        candidates = [
            selector
            for selector in remaining
            if item == selector
            or ("::" not in item and selector.rsplit("::", 1)[-1] == item)
        ]
        if len(candidates) != 1:
            return False
        remaining.remove(candidates[0])
    return not remaining


def _source_import_root(spec: dict[str, Any], package_dir: Path) -> Path | None:
    repository_name = Path(spec["repository_path"]).name
    source_directory = PurePosixPath(
        spec["repository_layout"]["source_directory"].replace("\\", "/")
    )
    source_dir = (
        package_dir
        / "tests"
        / repository_name
        / Path(*source_directory.parts)
    ).resolve()
    if not source_dir.is_dir():
        return None
    if source_directory == PurePosixPath("."):
        return source_dir
    if source_dir.name == "src":
        return source_dir
    return source_dir.parent


def _collect_node_ids(
    package_dir: Path, spec: dict[str, Any], module_files: list[PurePosixPath]
) -> list[str]:
    test_root = package_dir / "tests"
    testing_dir = Path(__file__).resolve().parent
    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment["TASK_FACTORY_PYTEST_RESULT"] = ""

    import_paths = [str(testing_dir)]
    source_root = _source_import_root(spec, package_dir)
    if source_root is not None:
        import_paths.insert(0, str(source_root))
    if environment.get("PYTHONPATH"):
        import_paths.append(environment["PYTHONPATH"])
    environment["PYTHONPATH"] = os.pathsep.join(import_paths)

    with tempfile.TemporaryDirectory(prefix="task-factory-collect-") as temp_dir:
        result_path = Path(temp_dir) / "collected.json"
        environment["TASK_FACTORY_PYTEST_RESULT"] = str(result_path)
        command = [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "--disable-warnings",
            "-p",
            "no:cacheprovider",
            "-p",
            "pytest_result_plugin",
            "--rootdir",
            ".",
            *(path.as_posix() for path in module_files),
        ]
        try:
            completed = subprocess.run(
                command,
                cwd=test_root,
                capture_output=True,
                text=True,
                timeout=120,
                env=environment,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise TaskSpecificationError(
                f"Could not collect pytest node IDs: {error}"
            ) from error

        if not result_path.is_file():
            detail = (completed.stderr or completed.stdout).strip().splitlines()
            suffix = f" Details: {detail[-1]}" if detail else ""
            raise TaskSpecificationError(
                "Pytest collection did not produce structured selector evidence."
                + suffix
            )
        try:
            data = json.loads(result_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise TaskSpecificationError(
                f"Pytest collection result is malformed: {error.msg}"
            ) from error

        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout).strip().splitlines()
            suffix = "\n" + "\n".join(detail[-8:]) if detail else ""
            raise TaskSpecificationError(
                f"Pytest collection exited with status {completed.returncode}."
                + suffix
            )
        if data.get("collection_errors"):
            error = data["collection_errors"][0]
            raise TaskSpecificationError(
                "Pytest collection error for "
                f"{error.get('node_id', '<unknown>')}: {error.get('message', '')}"
            )

        collected = [
            item["node_id"]
            for item in data.get("tests", [])
            if isinstance(item, dict) and isinstance(item.get("node_id"), str)
        ]
        return collected


def validate_specification_and_selectors(
    specification_path: str | Path,
    package_directory: str | Path | None = None,
) -> SelectorValidation:
    """Validate the spec, manifests, test files, and collected pytest IDs."""
    spec_path = Path(specification_path).expanduser().resolve()
    try:
        spec = load_and_validate_task_spec(spec_path)
    except TaskSpecValidationError as error:
        raise TaskSpecificationError(str(error)) from error

    package_dir = (
        Path(package_directory).expanduser().resolve()
        if package_directory is not None
        else _resolve_spec_path(
            spec["output_task_package_directory"], spec_path.parent
        )
    )
    if not package_dir.is_dir():
        raise TaskSpecificationError(f"Task package directory does not exist: {package_dir}")

    feature_ids = spec["feature_pytest_node_ids"]
    regression_ids = spec["regression_pytest_node_ids"]
    if not feature_ids or not regression_ids:
        raise TaskSpecificationError(
            "Feature and regression selector sets must both be non-empty."
        )
    overlap = sorted(set(feature_ids) & set(regression_ids))
    if overlap:
        raise TaskSpecificationError(
            "Feature and regression selector sets overlap: " + ", ".join(overlap)
        )

    package_feature_ids = _load_manifest(
        package_dir / "fail_to_pass.json", "feature"
    )
    package_regression_ids = _load_manifest(
        package_dir / "pass_to_pass.json", "regression"
    )
    if not _manifests_match(package_feature_ids, feature_ids):
        raise TaskSpecificationError(
            "fail_to_pass.json does not match feature_pytest_node_ids in the spec."
        )
    if not _manifests_match(package_regression_ids, regression_ids):
        raise TaskSpecificationError(
            "pass_to_pass.json does not match regression_pytest_node_ids in the spec."
        )

    test_root = package_dir / "tests"
    module_files = sorted(
        {_node_id_file(node_id) for node_id in feature_ids + regression_ids},
        key=lambda path: path.as_posix(),
    )
    for module_file in module_files:
        test_file = test_root.joinpath(*module_file.parts)
        try:
            test_file.resolve().relative_to(test_root.resolve())
        except ValueError as error:
            raise TaskSpecificationError(
                f"Selector test path escapes the tests directory: {module_file}"
            ) from error
        if not test_file.is_file():
            raise TaskSpecificationError(
                f"Test module named by selector does not exist: {module_file}"
            )

    collected = _collect_node_ids(package_dir, spec, module_files)
    missing = sorted(set(feature_ids + regression_ids) - set(collected))
    if missing:
        raise TaskSpecificationError(
            "Pytest did not collect selector(s): " + ", ".join(missing)
        )

    return SelectorValidation(
        specification=spec,
        specification_path=spec_path,
        package_directory=package_dir,
        feature_node_ids=tuple(feature_ids),
        regression_node_ids=tuple(regression_ids),
        collected_node_ids=tuple(collected),
    )

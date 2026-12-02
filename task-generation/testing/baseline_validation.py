"""Run configured selectors against a read-only snapshot of the pinned baseline."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any


_ACCEPTED_FEATURE_BASELINE_STATUSES = {"failed"}
_ACCEPTED_REGRESSION_BASELINE_STATUSES = {"passed"}
_VALID_STATUSES = {
    "passed",
    "failed",
    "error",
    "skipped",
    "xfailed",
    "xpassed",
    "not_run",
}


def _git(
    repository: Path, *arguments: str, binary: bool = False
) -> subprocess.CompletedProcess[Any]:
    try:
        return subprocess.run(
            ["git", "-C", str(repository), *arguments],
            capture_output=True,
            text=not binary,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(f"Could not run Git: {error}") from error


def _safe_extract(archive_path: Path, destination: Path) -> None:
    root = destination.resolve()
    with tarfile.open(archive_path, "r:") as archive:
        for member in archive.getmembers():
            relative = PurePosixPath(member.name)
            if relative.is_absolute() or ".." in relative.parts:
                raise RuntimeError(f"Unsafe path in baseline Git archive: {member.name}")
            target = (root / Path(*relative.parts)).resolve()
            try:
                target.relative_to(root)
            except ValueError as error:
                raise RuntimeError(
                    f"Baseline archive path escapes snapshot: {member.name}"
                ) from error

            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                source = archive.extractfile(member)
                if source is None:
                    raise RuntimeError(f"Could not read archived file: {member.name}")
                with source, target.open("wb") as output:
                    output.write(source.read())
                target.chmod(member.mode & 0o777)
            elif member.issym():
                link_target = PurePosixPath(member.linkname)
                if link_target.is_absolute():
                    raise RuntimeError(
                        f"Unsafe absolute symlink in baseline archive: {member.name}"
                    )
                resolved_link = (target.parent / Path(*link_target.parts)).resolve()
                try:
                    resolved_link.relative_to(root)
                except ValueError as error:
                    raise RuntimeError(
                        f"Unsafe symlink in baseline archive: {member.name}"
                    ) from error
                target.parent.mkdir(parents=True, exist_ok=True)
                target.symlink_to(member.linkname)
            else:
                raise RuntimeError(
                    f"Unsupported entry in baseline Git archive: {member.name}"
                )


def _status_payload(result_path: Path) -> tuple[dict[str, str], list[str]]:
    if not result_path.is_file():
        return {}, ["Pytest did not produce structured test results."]
    try:
        data = json.loads(result_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return {}, [f"Could not read structured pytest results: {error}"]

    statuses: dict[str, str] = {}
    errors: list[str] = []
    if not isinstance(data, dict):
        return {}, ["Structured pytest result root must be a JSON object."]
    tests = data.get("tests")
    if not isinstance(tests, list):
        return {}, ["Structured pytest result has no tests array."]
    for item in tests:
        if not isinstance(item, dict):
            errors.append("Structured pytest result contains an invalid test record.")
            continue
        node_id = item.get("node_id")
        status = item.get("status")
        if not isinstance(node_id, str) or not isinstance(status, str) or status not in _VALID_STATUSES:
            errors.append("Structured pytest result contains an invalid test node or status.")
            continue
        if node_id in statuses:
            errors.append(f"Structured pytest result contains duplicate test {node_id}.")
        statuses[node_id] = status

    collection_errors = data.get("collection_errors", [])
    if collection_errors:
        errors.append(f"Pytest reported {len(collection_errors)} collection error(s).")
    return statuses, errors


def run_baseline_validation(
    specification: dict[str, Any],
    package_directory: str | Path,
    artifact_directory: str | Path,
    *,
    timeout_seconds: int = 300,
    specification_base_directory: str | Path | None = None,
) -> dict[str, Any]:
    """Run feature and regression tests against an extracted Git baseline."""
    package_dir = Path(package_directory).expanduser().resolve()
    artifact_dir = Path(artifact_directory).expanduser().resolve()
    artifact_dir.mkdir(parents=True, exist_ok=False)
    test_root = package_dir / "tests"
    repository = Path(specification["repository_path"]).expanduser()
    if not repository.is_absolute() and specification_base_directory is not None:
        repository = Path(specification_base_directory) / repository
    repository = repository.resolve()
    expected_commit = specification["baseline_git_commit"].lower()
    feature_ids = list(specification["feature_pytest_node_ids"])
    regression_ids = list(specification["regression_pytest_node_ids"])
    selectors = feature_ids + regression_ids
    result: dict[str, Any] = {
        "status": "failed",
        "expected_commit": expected_commit,
        "actual_commit": None,
        "command": [],
        "exit_status": None,
        "counts": {
            "feature": len(feature_ids),
            "regression": len(regression_ids),
            "passed": 0,
            "failed": 0,
            "error": 0,
            "skipped": 0,
            "xfailed": 0,
            "xpassed": 0,
            "not_run": 0,
        },
        "test_results": {},
        "artifact_paths": {},
        "errors": [],
    }

    head = _git(repository, "rev-parse", "HEAD")
    if head.returncode != 0:
        result["errors"].append(
            "Could not read repository HEAD: " + (head.stderr.strip() or "Git failed.")
        )
        return result
    actual_commit = head.stdout.strip().lower()
    result["actual_commit"] = actual_commit
    if actual_commit != expected_commit:
        result["errors"].append(
            "Repository HEAD does not match the specified baseline commit."
        )
        return result
    if not test_root.is_dir():
        result["errors"].append(f"Task test directory does not exist: {test_root}")
        return result

    result_path = artifact_dir / "pytest-results.json"
    stdout_path = artifact_dir / "pytest-stdout.log"
    stderr_path = artifact_dir / "pytest-stderr.log"
    result["artifact_paths"] = {
        "structured_results": result_path.name,
        "stdout": stdout_path.name,
        "stderr": stderr_path.name,
    }

    source_directory = specification["repository_layout"]["source_directory"]
    path_spec = None if source_directory in {"", "."} else source_directory
    git_arguments = ["archive", "--format=tar", expected_commit]
    if path_spec:
        git_arguments.append(path_spec.replace("\\", "/"))
    archive = _git(repository, *git_arguments, binary=True)
    if archive.returncode != 0:
        detail = archive.stderr
        if isinstance(detail, bytes):
            detail = detail.decode(errors="replace")
        result["errors"].append(
            "Could not create baseline snapshot: "
            + (detail.strip() or "git archive failed.")
        )
        return result

    with tempfile.TemporaryDirectory(prefix="task-factory-baseline-") as temp_dir:
        snapshot_root = Path(temp_dir) / "repository"
        snapshot_root.mkdir()
        archive_file = Path(temp_dir) / "baseline.tar"
        archive_file.write_bytes(archive.stdout)
        try:
            _safe_extract(archive_file, snapshot_root)
        except (OSError, RuntimeError, tarfile.TarError) as error:
            result["errors"].append(f"Could not extract baseline snapshot: {error}")
            return result

        source_root = (
            snapshot_root
            if path_spec is None
            else snapshot_root / Path(*PurePosixPath(path_spec.replace("\\", "/")).parts)
        )
        if not source_root.is_dir():
            result["errors"].append(
                "Configured source directory is absent from the pinned baseline archive."
            )
            return result
        if path_spec is None or source_root.name == "src":
            import_root = source_root
        else:
            import_root = source_root.parent
        testing_dir = Path(__file__).resolve().parent
        environment = os.environ.copy()
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        import_paths = [str(import_root), str(testing_dir)]
        if environment.get("PYTHONPATH"):
            import_paths.append(environment["PYTHONPATH"])
        environment["PYTHONPATH"] = os.pathsep.join(import_paths)
        environment["TASK_FACTORY_PYTEST_RESULT"] = str(result_path)

        command = [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-rA",
            "--disable-warnings",
            "-p",
            "no:cacheprovider",
            "-p",
            "pytest_result_plugin",
            "--rootdir",
            ".",
            *selectors,
        ]
        result["command"] = [Path(sys.executable).name, *command[1:]]
        try:
            completed = subprocess.run(
                command,
                cwd=test_root,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                env=environment,
                check=False,
            )
            stdout = completed.stdout
            stderr = completed.stderr
            result["exit_status"] = completed.returncode
        except subprocess.TimeoutExpired as error:
            stdout = error.stdout or ""
            stderr = error.stderr or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode(errors="replace")
            if isinstance(stderr, bytes):
                stderr = stderr.decode(errors="replace")
            result["errors"].append(
                f"Baseline pytest exceeded its {timeout_seconds}-second timeout."
            )
        except OSError as error:
            stdout = ""
            stderr = str(error)
            result["errors"].append(f"Could not execute baseline pytest: {error}")

        stdout_path.write_text(stdout, encoding="utf-8")
        stderr_path.write_text(stderr, encoding="utf-8")

    statuses, structured_errors = _status_payload(result_path)
    result["errors"].extend(structured_errors)
    expected_ids = set(selectors)
    observed_ids = set(statuses)
    if expected_ids - observed_ids:
        result["errors"].append(
            "Pytest did not report selector(s): "
            + ", ".join(sorted(expected_ids - observed_ids))
        )
    if observed_ids - expected_ids:
        result["errors"].append(
            "Pytest reported unselected test(s): "
            + ", ".join(sorted(observed_ids - expected_ids))
        )

    counts = Counter(statuses.values())
    for status in ("passed", "failed", "error", "skipped", "xfailed", "xpassed", "not_run"):
        result["counts"][status] = counts.get(status, 0)
    result["test_results"] = statuses

    for node_id in feature_ids:
        if statuses.get(node_id) not in _ACCEPTED_FEATURE_BASELINE_STATUSES:
            result["errors"].append(
                f"Feature test did not fail on baseline as expected: {node_id} "
                f"({statuses.get(node_id, 'missing')})."
            )
    for node_id in regression_ids:
        if statuses.get(node_id) not in _ACCEPTED_REGRESSION_BASELINE_STATUSES:
            result["errors"].append(
                f"Regression test did not pass on baseline: {node_id} "
                f"({statuses.get(node_id, 'missing')})."
            )

    if result["errors"]:
        result["status"] = "failed"
    else:
        if result["exit_status"] != 1:
            result["errors"].append(
                "Baseline pytest exit status was "
                f"{result['exit_status']}; expected 1 for feature failures."
            )
            result["status"] = "failed"
        else:
            result["status"] = "passed"
    return result

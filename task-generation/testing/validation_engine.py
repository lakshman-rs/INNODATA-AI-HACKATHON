"""Coordinate spec checks, pinned-baseline tests, and Harbor reward verification."""

from __future__ import annotations

import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_HERE = Path(__file__).resolve().parent
_HARBOR_DIR = _HERE.parent / "harbor"
for _path in (_HERE, _HARBOR_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from baseline_validation import run_baseline_validation  # noqa: E402
from harbor_runner import HarborRunner, harbor_pair_to_dict  # noqa: E402
from result_verifier import verify_harbor_run  # noqa: E402
from task_specification import (  # noqa: E402
    TaskSpecificationError,
    validate_specification_and_selectors,
)
from validation_report import (  # noqa: E402
    create_validation_report,
    write_validation_report,
)


def _safe_task_id(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9-]+", "-", value).strip("-").lower()
    return value or "task"


def _relative_artifacts(result: dict[str, Any], prefix: str) -> dict[str, Any]:
    updated = dict(result)
    paths = dict(updated.get("artifact_paths", {}))
    for key, value in list(paths.items()):
        if isinstance(value, str):
            paths[key] = f"{prefix}/{value}"
        elif isinstance(value, list):
            paths[key] = [f"{prefix}/{item}" for item in value]
    updated["artifact_paths"] = paths
    return updated


class ValidationEngine:
    """Run a complete validation pipeline without deleting or reusing prior runs."""

    def __init__(
        self,
        *,
        harbor_runner: HarborRunner | None = None,
        baseline_timeout_seconds: int = 300,
    ) -> None:
        if baseline_timeout_seconds < 1:
            raise ValueError("baseline_timeout_seconds must be at least one.")
        self.harbor_runner = harbor_runner or HarborRunner()
        self.baseline_timeout_seconds = baseline_timeout_seconds

    def validate(
        self,
        specification_path: str | Path,
        output_root: str | Path,
        *,
        package_directory: str | Path | None = None,
    ) -> dict[str, Any]:
        """Create a unique evidence directory and execute validation in safe order."""
        spec_path = Path(specification_path).expanduser().resolve()
        root = Path(output_root).expanduser().resolve()
        root.mkdir(parents=True, exist_ok=True)

        task_id = "task"
        task_name = "Unvalidated task specification"
        baseline_commit = ""
        feature_ids: list[str] = []
        regression_ids: list[str] = []
        errors: list[str] = []
        warnings: list[str] = []
        specification: dict[str, Any] | None = None
        selectors = None
        try:
            selectors = validate_specification_and_selectors(
                spec_path, package_directory=package_directory
            )
            specification = selectors.specification
            task_id = specification["task_id"]
            task_name = specification["task_name"]
            baseline_commit = specification["baseline_git_commit"]
            feature_ids = list(selectors.feature_node_ids)
            regression_ids = list(selectors.regression_node_ids)
        except (OSError, TaskSpecificationError) as error:
            errors.append(str(error))

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        run_directory = root / (
            f"{_safe_task_id(task_id)}__{timestamp}__{uuid.uuid4().hex[:8]}"
        )
        run_directory.mkdir(parents=False, exist_ok=False)

        baseline: dict[str, Any] | None = None
        harbor_version: str | None = None
        nop: dict[str, Any] | None = None
        oracle: dict[str, Any] | None = None
        pair_details: dict[str, Any] | None = None

        if selectors is not None and specification is not None:
            baseline = run_baseline_validation(
                specification,
                selectors.package_directory,
                run_directory / "baseline",
                timeout_seconds=self.baseline_timeout_seconds,
                specification_base_directory=spec_path.parent,
            )
            if baseline["status"] != "passed":
                errors.extend(
                    f"Baseline validation: {message}"
                    for message in baseline["errors"]
                )
            else:
                try:
                    pair = self.harbor_runner.run_pair(
                        selectors.package_directory, run_directory / "harbor"
                    )
                    pair_details = harbor_pair_to_dict(pair)
                    harbor_version = pair.version.version
                    errors.extend(pair.errors)
                    if pair.version.version is None:
                        errors.append("Harbor version could not be established.")

                    runs_by_agent = {run.agent: run for run in pair.runs}
                    for agent, expected_reward in (("nop", 0.0), ("oracle", 1.0)):
                        run = runs_by_agent.get(agent)
                        if run is None:
                            if agent == "oracle" and "nop" in runs_by_agent:
                                errors.append(
                                    "Oracle was not run because the NOP process did not complete."
                                )
                            continue
                        if run.status != "completed":
                            errors.append(
                                f"Harbor {agent} process status was {run.status}."
                            )
                            continue
                        result = verify_harbor_run(
                            run_directory / "harbor" / run.output_directory,
                            agent,
                            feature_ids,
                            regression_ids,
                            expected_reward=expected_reward,
                        )
                        result = _relative_artifacts(result, f"harbor/{agent}")
                        result["process"] = {
                            "status": run.status,
                            "return_code": run.return_code,
                            "stdout": f"harbor/{run.stdout_path}",
                            "stderr": f"harbor/{run.stderr_path}",
                            "command": f"harbor/{run.command_path}",
                        }
                        if result["status"] != "passed":
                            errors.extend(
                                f"Harbor {agent}: {message}"
                                for message in result["errors"]
                            )
                        warnings.extend(
                            f"Harbor {agent}: {message}"
                            for message in result["warnings"]
                        )
                        if agent == "nop":
                            nop = result
                        else:
                            oracle = result
                except (OSError, RuntimeError, ValueError) as error:
                    errors.append(f"Harbor execution failed: {error}")

        if pair_details:
            for entry in pair_details.get("runs", []):
                if isinstance(entry, dict):
                    for key in ("output_directory", "stdout_path", "stderr_path", "command_path"):
                        if isinstance(entry.get(key), str):
                            entry[key] = f"harbor/{entry[key]}"
            for key in ("stdout_path", "stderr_path"):
                version = pair_details.get("version")
                if isinstance(version, dict) and isinstance(version.get(key), str):
                    version[key] = f"harbor/{version[key]}"

        report = create_validation_report(
            task_name=task_name,
            task_id=task_id,
            baseline_commit=baseline_commit,
            feature_node_ids=feature_ids,
            regression_node_ids=regression_ids,
            baseline=baseline,
            harbor_version=harbor_version,
            nop=nop,
            oracle=oracle,
            artifact_directory=".",
            errors=errors,
            warnings=warnings,
        )
        if pair_details is not None:
            report["harbor_execution"] = pair_details
        json_path, markdown_path = write_validation_report(report, run_directory)
        return {
            "run_directory": run_directory,
            "json_report": json_path,
            "markdown_report": markdown_path,
            "report": report,
        }

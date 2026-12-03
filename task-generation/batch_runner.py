"""Batch orchestration for validating, generating, and testing multiple tasks."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_ROOT = Path(__file__).resolve().parent
for _directory in ("config", "analyzer", "generator", "testing", "harbor"):
    _path = str(_ROOT / _directory)
    if _path not in sys.path:
        sys.path.insert(0, _path)

from baseline_validation import run_baseline_validation  # noqa: E402
from harbor_runner import HarborRunner  # noqa: E402
from package_generator import (  # noqa: E402
    PackageGenerationError,
    TaskPackageGenerator,
)
from repository_analyzer import (  # noqa: E402
    RepositoryAnalysisError,
    RepositoryAnalyzer,
)
from task_quality import (  # noqa: E402
    detect_duplicates,
    evaluate_task_quality,
)
from task_spec_validator import (  # noqa: E402
    TaskSpecValidationError,
    load_and_validate_task_spec,
)
from validation_engine import ValidationEngine  # noqa: E402


class BatchError(RuntimeError):
    """Raised when batch execution cannot start safely."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _resolve_spec_path(value: str, spec_path: Path) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = spec_path.parent / path
    return path.resolve()


def _prepare_output_root(output_dir: str | Path, *, dry_run: bool) -> Path:
    raw = Path(output_dir).expanduser()
    if raw.name in {"", ".", ".."}:
        raise BatchError("--output-dir must name a new directory.")
    if raw.is_symlink() or raw.exists():
        raise BatchError(f"Refusing to use existing output directory: {raw}")
    root = raw.parent.resolve() / raw.name
    if not dry_run:
        root.parent.mkdir(parents=True, exist_ok=True)
        root.mkdir(exist_ok=False)
    return root


def _ensure_outside_repos(root: Path, specs: list[tuple[Path, dict[str, Any]]]) -> None:
    resolved_root = root.resolve()
    for spec_path, spec in specs:
        repo_path = _resolve_spec_path(spec["repository_path"], spec_path)
        try:
            resolved_root.relative_to(repo_path)
        except ValueError:
            continue
        raise BatchError(
            f"Output directory must be outside configured source repository: {repo_path}"
        )


def render_batch_markdown(summary: dict[str, Any]) -> str:
    lines = [
        "# Batch Execution Summary",
        "",
        f"- **Status:** **{summary['status'].upper()}**",
        f"- **Dry run:** `{summary['dry_run']}`",
        f"- **Harbor enabled:** `{summary['run_harbor']}`",
        f"- **Specs discovered:** {summary['spec_count']}",
        f"- **Passed tasks:** {summary['passed_count']}",
        f"- **Failed tasks:** {summary['failed_count']}",
        "",
        "## Tasks",
        "",
    ]
    for item in summary["tasks"]:
        harbor_detail = f"`{item.get('harbor_status', 'not_run')}`"
        if "harbor_nop_reward" in item or "harbor_oracle_reward" in item:
            harbor_detail += (
                f" (nop=`{item.get('harbor_nop_reward', 'n/a')}`, "
                f"oracle=`{item.get('harbor_oracle_reward', 'n/a')}`)"
            )
        lines.append(
            f"- **{item['task_id']}** (`{item['status']}`): "
            f"quality=`{item.get('quality_status', 'n/a')}` "
            f"({item.get('quality_score', 'n/a')}/100), "
            f"duplicates=`{item.get('duplicate_status', 'n/a')}`, "
            f"baseline=`{item.get('baseline_status', 'not_run')}`, "
            f"harbor={harbor_detail}"
        )
        for err in item.get("errors", []):
            lines.append(f"  - Error: {err}")

    if summary.get("errors"):
        lines.extend(["", "## Errors", ""])
        lines.extend(f"- {err}" for err in summary["errors"])
    lines.append("")
    return "\n".join(lines)


def _write_batch_summary(summary: dict[str, Any], root: Path) -> tuple[Path, Path]:
    json_path = root / "batch-summary.json"
    md_path = root / "BATCH_SUMMARY.md"
    with json_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    with md_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(render_batch_markdown(summary))
    return json_path, md_path


def run_batch(
    specs_dir: str | Path,
    output_dir: str | Path,
    *,
    reference_dir: str | Path | None = None,
    dry_run: bool = False,
    run_harbor: bool = False,
    harbor_runner: HarborRunner | None = None,
) -> dict[str, Any]:
    """Discover, quality-gate, generate, and validate a batch of task specs."""
    specs_root = Path(specs_dir).expanduser().resolve()
    if not specs_root.is_dir():
        raise BatchError(f"Specs directory does not exist: {specs_root}")
    spec_files = sorted(
        path
        for path in specs_root.glob("*.json")
        if path.is_file() and path.name != "task_spec.schema.json"
    )
    if not spec_files:
        raise BatchError(f"No task specification JSON files found in: {specs_root}")

    output_root = _prepare_output_root(output_dir, dry_run=dry_run)

    # Pre-flight validation & duplicate gate across all specs before generating packages
    valid_specs: list[tuple[Path, dict[str, Any]]] = []
    task_entries: list[dict[str, Any]] = []
    batch_errors: list[str] = []
    seen_ids: set[str] = set()

    for spec_path in spec_files:
        entry: dict[str, Any] = {
            "spec_path": spec_path.name,
            "task_id": spec_path.stem,
            "status": "pending",
            "errors": [],
        }
        try:
            spec = load_and_validate_task_spec(spec_path)
            entry["task_id"] = spec["task_id"]
            if spec["task_id"] in seen_ids:
                entry["status"] = "failed"
                entry["errors"].append(f"Duplicate task_id in batch: {spec['task_id']}")
            seen_ids.add(spec["task_id"])

            quality = evaluate_task_quality(spec_path, reference_dir=reference_dir)
            intra_dup = detect_duplicates(spec_path, reference_dir=specs_root)
            entry["quality_score"] = quality["quality"]["total_score"]
            entry["quality_status"] = quality["quality"]["status"]
            dup_status = (
                "FAIL"
                if quality["duplicates"]["status"] == "FAIL"
                or intra_dup["status"] == "FAIL"
                else (
                    "WARNING"
                    if quality["duplicates"]["status"] == "WARNING"
                    or intra_dup["status"] == "WARNING"
                    else "PASS"
                )
            )
            entry["duplicate_status"] = dup_status
            if dup_status == "FAIL":
                entry["status"] = "failed"
                entry["errors"].append("Exact duplicate task detected during pre-flight.")
            if quality["quality"]["status"] == "FAIL":
                entry["status"] = "failed"
                entry["errors"].append("Task quality check failed during pre-flight.")

            if entry["status"] != "failed":
                valid_specs.append((spec_path, spec))
        except (TaskSpecValidationError, json.JSONDecodeError, ValueError, OSError) as error:
            entry["status"] = "failed"
            entry["errors"].append(str(error))

        task_entries.append(entry)

    if any(item["status"] == "failed" for item in task_entries):
        batch_errors.append(
            "Pre-flight validation or duplicate gate failed; no packages were generated."
        )
        summary = {
            "workflow": "batch",
            "status": "failed",
            "dry_run": dry_run,
            "run_harbor": run_harbor,
            "started_at": _utc_now(),
            "completed_at": _utc_now(),
            "spec_count": len(spec_files),
            "passed_count": 0,
            "failed_count": sum(1 for item in task_entries if item["status"] == "failed"),
            "tasks": task_entries,
            "errors": batch_errors,
        }
        if not dry_run:
            _write_batch_summary(summary, output_root)
        return summary

    _ensure_outside_repos(output_root, valid_specs)

    # Phase 2: isolated per-task execution
    for (spec_path, spec), entry in zip(valid_specs, task_entries):
        task_id = spec["task_id"]
        task_root = output_root / "tasks" / task_id
        pkg_dir = task_root / "package"
        try:
            analyzer = RepositoryAnalyzer(spec, spec_base_dir=spec_path.parent)
            if dry_run:
                analyzer.analyze()
                TaskPackageGenerator(
                    spec_path, output_directory=pkg_dir
                ).generate(dry_run=True)
                entry["baseline_status"] = "skipped_dry_run"
                entry["harbor_status"] = "skipped_dry_run"
                entry["status"] = "dry_run"
                continue

            task_root.mkdir(parents=True, exist_ok=False)
            analyzer.write_report(task_root / "analysis-report.json")
            TaskPackageGenerator(spec_path, output_directory=pkg_dir).generate()

            if run_harbor:
                val_res = ValidationEngine(harbor_runner=harbor_runner).validate(
                    spec_path,
                    task_root / "validation",
                    package_directory=pkg_dir,
                )
                report = val_res["report"]
                baseline_res = report.get("baseline") or {}
                entry["baseline_status"] = baseline_res.get("status", "failed")
                nop_res = (report.get("harbor") or {}).get("nop") or {}
                oracle_res = (report.get("harbor") or {}).get("oracle") or {}
                entry["harbor_nop_reward"] = nop_res.get("reward")
                entry["harbor_oracle_reward"] = oracle_res.get("reward")
                entry["harbor_status"] = report["final_validation_status"]
                if report["final_validation_status"] != "passed":
                    entry["status"] = "failed"
                    entry["errors"].extend(report.get("errors", []))
                else:
                    entry["status"] = "passed"
            else:
                baseline_res = run_baseline_validation(
                    spec,
                    pkg_dir,
                    task_root / "baseline",
                    specification_base_directory=spec_path.parent,
                )
                entry["baseline_status"] = baseline_res["status"]
                entry["harbor_status"] = "not_run"
                if baseline_res["status"] != "passed":
                    entry["status"] = "failed"
                    entry["errors"].extend(baseline_res.get("errors", []))
                else:
                    entry["status"] = "passed"
        except (
            RepositoryAnalysisError,
            PackageGenerationError,
            OSError,
            RuntimeError,
            ValueError,
        ) as error:
            entry["status"] = "failed"
            entry["errors"].append(str(error))

    failed_count = sum(1 for item in task_entries if item["status"] == "failed")
    passed_count = sum(
        1 for item in task_entries if item["status"] in {"passed", "dry_run"}
    )
    overall_status = (
        "failed" if failed_count else ("dry_run" if dry_run else "passed")
    )
    summary = {
        "workflow": "batch",
        "status": overall_status,
        "dry_run": dry_run,
        "run_harbor": run_harbor,
        "started_at": _utc_now(),
        "completed_at": _utc_now(),
        "spec_count": len(spec_files),
        "passed_count": passed_count,
        "failed_count": failed_count,
        "tasks": task_entries,
        "errors": batch_errors,
    }
    if not dry_run:
        _write_batch_summary(summary, output_root)
    return summary

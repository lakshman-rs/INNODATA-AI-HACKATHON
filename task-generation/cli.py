"""Command-line orchestration for the Innodata Coding Task Factory."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_ROOT = Path(__file__).resolve().parent
for _directory in ("config", "analyzer", "generator", "testing", "harbor"):
    _path = str(_ROOT / _directory)
    if _path not in sys.path:
        sys.path.insert(0, _path)

from batch_runner import BatchError, run_batch  # noqa: E402
from package_generator import (  # noqa: E402
    PackageGenerationError,
    TaskPackageGenerator,
)
from repository_analyzer import (  # noqa: E402
    RepositoryAnalysisError,
    RepositoryAnalyzer,
)
from task_quality import (  # noqa: E402
    evaluate_task_quality,
    render_quality_markdown,
    write_quality_report,
)
from task_spec_validator import (  # noqa: E402
    TaskSpecValidationError,
    load_and_validate_task_spec,
)
from validation_engine import ValidationEngine  # noqa: E402


class CLIError(RuntimeError):
    """Raised when a CLI request cannot be run without overwriting outputs."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _relative_path(path: str | Path, base: Path) -> str:
    target = Path(path).expanduser().absolute()
    try:
        return target.relative_to(base).as_posix()
    except ValueError:
        try:
            return Path(os.path.relpath(target, base)).as_posix()
        except ValueError:
            return target.name


def _resolve_spec_path(value: str, specification_path: Path) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = specification_path.parent / path
    return path.resolve()


def _new_output_root(
    value: str | Path,
    *,
    dry_run: bool,
    repository_path: Path,
) -> Path:
    raw_path = Path(value).expanduser()
    if raw_path.name in {"", ".", ".."}:
        raise CLIError("--output-dir must name a new directory.")
    if raw_path.exists() or raw_path.is_symlink():
        raise CLIError(
            f"Refusing to use existing output directory: {raw_path}"
        )
    output_root = raw_path.parent.resolve() / raw_path.name
    try:
        output_root.relative_to(repository_path.resolve())
    except ValueError:
        pass
    else:
        raise CLIError("Output directory must be outside the configured source repository.")
    if not dry_run:
        output_root.parent.mkdir(parents=True, exist_ok=True)
        output_root.mkdir(exist_ok=False)
    return output_root


def _initial_summary(
    command: str, specification_path: Path, output_root: Path, dry_run: bool
) -> dict[str, Any]:
    return {
        "workflow": command,
        "status": "running",
        "dry_run": dry_run,
        "started_at": _utc_now(),
        "completed_at": None,
        "duration_seconds": None,
        "specification_path": _relative_path(specification_path, output_root),
        "output_directory": ".",
        "task": {"id": None, "name": None},
        "baseline_commit": None,
        "harbor_version": None,
        "task_package_path": None,
        "nop_result": None,
        "oracle_result": None,
        "stages": {},
        "artifact_paths": {},
        "errors": [],
        "warnings": [],
    }


def _set_task(
    summary: dict[str, Any],
    spec: dict[str, Any],
    root: Path,
    specification_path: Path,
) -> None:
    summary["task"] = {"id": spec["task_id"], "name": spec["task_name"]}
    summary["baseline_commit"] = spec["baseline_git_commit"]
    package_path = _resolve_spec_path(
        spec["output_task_package_directory"],
        specification_path,
    )
    summary["task_package_path"] = _relative_path(package_path, root)
    summary["artifact_paths"]["task_package"] = summary["task_package_path"]


def _stage_start(summary: dict[str, Any], name: str) -> tuple[dict[str, Any], float]:
    stage = {"status": "running", "started_at": _utc_now()}
    summary["stages"][name] = stage
    return stage, time.monotonic()


def _stage_finish(
    stage: dict[str, Any],
    started: float,
    status: str,
    *,
    details: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    stage["status"] = status
    stage["completed_at"] = _utc_now()
    stage["duration_seconds"] = round(time.monotonic() - started, 3)
    if details:
        stage.update(details)
    if error:
        stage["error"] = error


def _write_summary(summary: dict[str, Any], root: Path, *, dry_run: bool) -> None:
    summary["completed_at"] = _utc_now()
    if dry_run:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return

    json_relative = "execution-summary.json"
    markdown_relative = "EXECUTION_SUMMARY.md"
    summary["artifact_paths"]["execution_summary_json"] = json_relative
    summary["artifact_paths"]["execution_summary_markdown"] = markdown_relative
    json_path = root / json_relative
    markdown_path = root / markdown_relative
    with json_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    with markdown_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(_render_summary_markdown(summary))


def _render_summary_markdown(summary: dict[str, Any]) -> str:
    task = summary.get("task") or {}
    lines = [
        f"# Task Factory Execution: {summary['workflow']}",
        "",
        f"- **Status:** {summary['status']}",
        f"- **Task:** {task.get('name') or task.get('id') or 'not resolved'}",
        f"- **Baseline commit:** `{summary.get('baseline_commit') or 'not resolved'}`",
        f"- **Harbor version:** `{summary.get('harbor_version') or 'not run'}`",
        f"- **Task package:** `{summary.get('task_package_path') or 'not generated'}`",
        f"- **Started:** {summary['started_at']}",
        f"- **Completed:** {summary.get('completed_at')}",
        f"- **Duration:** {summary.get('duration_seconds')} seconds",
        "",
        "## Stages",
        "",
    ]
    for name, stage in summary.get("stages", {}).items():
        lines.append(f"- **{name}:** {stage.get('status')}")
        if stage.get("error"):
            lines.append(f"  - {stage['error']}")
        if stage.get("summary"):
            lines.append(f"  - Summary: `{stage['summary']}`")

    lines.extend(["", "## Harbor results", ""])
    for label in ("nop_result", "oracle_result"):
        result = summary.get(label)
        if not isinstance(result, dict):
            lines.append(f"- **{label.removesuffix('_result').upper()}:** not run")
            continue
        lines.append(
            f"- **{label.removesuffix('_result').upper()}:** "
            f"{result.get('status')}; reward `{result.get('reward')}`; "
            f"exceptions `{result.get('exception_count')}`."
        )
        artifacts = result.get("artifact_paths")
        if isinstance(artifacts, dict):
            lines.extend(
                f"  - {key}: `{value}`"
                for key, value in artifacts.items()
                if isinstance(value, str)
            )

    lines.extend(["", "## Artifacts", ""])
    for name, path in summary.get("artifact_paths", {}).items():
        if isinstance(path, str):
            lines.append(f"- {name}: `{path}`")
    if summary.get("errors"):
        lines.extend(["", "## Errors", ""])
        lines.extend(f"- {error}" for error in summary["errors"])
    lines.append("")
    return "\n".join(lines)


def _print_result(summary: dict[str, Any], root: Path, *, dry_run: bool) -> None:
    status = summary["status"]
    print(f"Workflow {summary['workflow']}: {status}")
    if dry_run:
        print("Dry run: no output directory or files were created.")
    else:
        print(f"Execution summary: {root / 'execution-summary.json'}")
        print(f"Markdown summary: {root / 'EXECUTION_SUMMARY.md'}")


def _run_analyze(
    spec_path: Path, root: Path, summary: dict[str, Any], *, dry_run: bool
) -> bool:
    stage, started = _stage_start(summary, "analyze")
    print("[analyze] Validating the task specification and analyzing the repository.")
    try:
        spec = load_and_validate_task_spec(spec_path)
        _set_task(summary, spec, root, spec_path)
        analyzer = RepositoryAnalyzer(spec, spec_base_dir=spec_path.parent)
        if dry_run:
            report = analyzer.analyze()
            report_path = None
        else:
            report_path = root / "analysis-report.json"
            report = analyzer.write_report(report_path)
            summary["artifact_paths"]["analysis_report"] = report_path.name
        stage_details = {
            "summary": report["summary"],
            "warnings": report["analyzer_warnings"],
        }
        summary["warnings"].extend(report["analyzer_warnings"])
        if report_path is not None:
            stage_details["report_path"] = _relative_path(report_path, root)
        _stage_finish(stage, started, "previewed" if dry_run else "passed", details=stage_details)
        print(
            f"[analyze] {report['summary']['source_file_count']} source files, "
            f"{report['summary']['test_file_count']} test files."
        )
        return True
    except (
        OSError,
        TaskSpecValidationError,
        RepositoryAnalysisError,
    ) as error:
        message = str(error)
        summary["errors"].append(message)
        _stage_finish(stage, started, "failed", error=message)
        print(f"[analyze] Error: {message}", file=sys.stderr)
        return False


def _run_generate(
    spec_path: Path,
    root: Path,
    summary: dict[str, Any],
    *,
    dry_run: bool,
    package_directory: Path | None = None,
) -> bool:
    stage, started = _stage_start(summary, "generate")
    target = package_directory or (root / "task-package")
    print(f"[generate] Preparing package at {_relative_path(target, root)}.")
    try:
        generator = TaskPackageGenerator(
            spec_path,
            output_directory=target,
        )
        _set_task(summary, generator.spec, root, spec_path)
        generated = generator.generate(dry_run=dry_run)
        summary["task_package_path"] = _relative_path(generated.output_directory, root)
        summary["artifact_paths"]["task_package"] = summary["task_package_path"]
        details = {
            "package_path": summary["task_package_path"],
            "file_count": len(generated.generated_files),
            "dry_run": generated.dry_run,
            "output_directory_exists": generated.output_directory_exists,
        }
        _stage_finish(stage, started, "previewed" if dry_run else "passed", details=details)
        action = "Would generate" if dry_run else "Generated"
        print(f"[generate] {action} {len(generated.generated_files)} files.")
        return True
    except (OSError, PackageGenerationError) as error:
        message = str(error)
        summary["errors"].append(message)
        _stage_finish(stage, started, "failed", error=message)
        print(f"[generate] Error: {message}", file=sys.stderr)
        return False


def _run_validate(
    spec_path: Path,
    root: Path,
    summary: dict[str, Any],
    *,
    package_directory: Path | None = None,
) -> bool:
    stage, started = _stage_start(summary, "validate")
    print("[validate] Running selector, baseline, NOP, and Oracle validation.")
    try:
        result = ValidationEngine().validate(
            spec_path,
            root / "validation",
            package_directory=package_directory,
        )
        report = result["report"]
        task = report.get("task", {})
        summary["task"] = {
            "id": task.get("id"),
            "name": task.get("name"),
        }
        summary["baseline_commit"] = task.get("baseline_commit")
        summary["harbor_version"] = report.get("harbor_version")
        harbor = report.get("harbor", {})
        summary["nop_result"] = harbor.get("nop")
        summary["oracle_result"] = harbor.get("oracle")
        selected_package = package_directory
        if selected_package is None:
            try:
                configured_spec = load_and_validate_task_spec(spec_path)
                selected_package = _resolve_spec_path(
                    configured_spec["output_task_package_directory"], spec_path
                )
            except TaskSpecValidationError:
                selected_package = None
        summary["task_package_path"] = (
            _relative_path(selected_package, root) if selected_package else None
        )
        run_path = _relative_path(result["run_directory"], root)
        summary["artifact_paths"].update(
            {
                "validation_run": run_path,
                "validation_report_json": _relative_path(result["json_report"], root),
                "validation_report_markdown": _relative_path(
                    result["markdown_report"], root
                ),
            }
        )
        passed = report.get("final_validation_status") == "passed"
        message = "; ".join(report.get("errors", [])) if not passed else None
        if message:
            summary["errors"].extend(report.get("errors", []))
        summary["warnings"].extend(report.get("warnings", []))
        _stage_finish(
            stage,
            started,
            "passed" if passed else "failed",
            details={
                "summary": report.get("final_validation_status"),
                "run_path": run_path,
                "errors": report.get("errors", []),
                "warnings": report.get("warnings", []),
            },
            error=message,
        )
        print(
            f"[validate] {report.get('final_validation_status')}; "
            f"Harbor {summary['harbor_version'] or 'version unavailable'}."
        )
        return passed
    except (OSError, RuntimeError, TaskSpecValidationError, ValueError) as error:
        message = str(error)
        summary["errors"].append(message)
        _stage_finish(stage, started, "failed", error=message)
        print(f"[validate] Error: {message}", file=sys.stderr)
        return False


def _save_and_finish(
    summary: dict[str, Any], root: Path, started: float, *, dry_run: bool
) -> None:
    if summary["status"] == "running":
        summary["status"] = "dry_run" if dry_run else "passed"
    summary["duration_seconds"] = round(time.monotonic() - started, 3)
    _write_summary(summary, root, dry_run=dry_run)
    _print_result(summary, root, dry_run=dry_run)


def _execute_single(args: argparse.Namespace) -> int:
    dry_run = bool(getattr(args, "dry_run", False))
    spec_path = args.spec.expanduser().resolve()
    try:
        spec = load_and_validate_task_spec(spec_path)
        repository_path = _resolve_spec_path(spec["repository_path"], spec_path)
        root = _new_output_root(
            args.output_dir,
            dry_run=dry_run,
            repository_path=repository_path,
        )
    except (CLIError, OSError, TaskSpecValidationError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    started = time.monotonic()
    summary = _initial_summary(args.command, spec_path, root, dry_run)

    if args.command == "analyze":
        succeeded = _run_analyze(spec_path, root, summary, dry_run=dry_run)
    elif args.command == "generate":
        succeeded = _run_generate(spec_path, root, summary, dry_run=dry_run)
    else:
        succeeded = _run_validate(spec_path, root, summary)

    if not succeeded:
        summary["status"] = "failed"
    elif dry_run:
        summary["status"] = "dry_run"
    else:
        summary["status"] = "passed"
    try:
        _save_and_finish(summary, root, started, dry_run=dry_run)
    except OSError as error:
        print(f"Could not write execution summary: {error}", file=sys.stderr)
        return 1
    return 0 if succeeded else 1


def _execute_all(args: argparse.Namespace) -> int:
    dry_run = args.dry_run
    if not dry_run and not args.run_harbor:
        print(
            "Error: 'all' runs Harbor; pass --run-harbor to authorize NOP and Oracle.",
            file=sys.stderr,
        )
        return 1
    spec_path = args.spec.expanduser().resolve()
    try:
        spec = load_and_validate_task_spec(spec_path)
        repository_path = _resolve_spec_path(spec["repository_path"], spec_path)
        root = _new_output_root(
            args.output_dir,
            dry_run=dry_run,
            repository_path=repository_path,
        )
    except (CLIError, OSError, TaskSpecValidationError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    started = time.monotonic()
    summary = _initial_summary("all", spec_path, root, dry_run)
    package_directory = root / "task-package"

    analyzed = _run_analyze(spec_path, root, summary, dry_run=dry_run)
    generated = False
    validated = False
    if analyzed:
        generated = _run_generate(
            spec_path,
            root,
            summary,
            dry_run=dry_run,
            package_directory=package_directory,
        )
    else:
        summary["stages"]["generate"] = {"status": "skipped", "reason": "analyze failed"}
        summary["stages"]["validate"] = {"status": "skipped", "reason": "analyze failed"}

    if analyzed and generated and not dry_run:
        validated = _run_validate(
            spec_path,
            root,
            summary,
            package_directory=package_directory,
        )
    elif analyzed and generated:
        summary["stages"]["validate"] = {
            "status": "skipped",
            "reason": "Harbor validation is not run during dry-run.",
        }
    elif analyzed and not generated:
        summary["stages"]["validate"] = {
            "status": "skipped",
            "reason": "generate failed",
        }

    if not analyzed or not generated or (not dry_run and not validated):
        summary["status"] = "failed"
    elif dry_run:
        summary["status"] = "dry_run"
    else:
        summary["status"] = "passed"
    try:
        _save_and_finish(summary, root, started, dry_run=dry_run)
    except OSError as error:
        print(f"Could not write execution summary: {error}", file=sys.stderr)
        return 1
    return 0 if summary["status"] in {"passed", "dry_run"} else 1


def _execute_batch(args: argparse.Namespace) -> int:
    try:
        summary = run_batch(
            args.specs_dir,
            args.output_dir,
            reference_dir=args.reference_dir,
            dry_run=args.dry_run,
            run_harbor=args.run_harbor,
        )
    except (BatchError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if summary["status"] in {"passed", "dry_run"} else 1


def _execute_quality(args: argparse.Namespace) -> int:
    try:
        report = evaluate_task_quality(
            args.target,
            reference_dir=args.reference_dir,
        )
        if args.output_dir is not None:
            write_quality_report(report, args.output_dir)
    except (FileExistsError, FileNotFoundError, NotADirectoryError, json.JSONDecodeError, ValueError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(render_quality_markdown(report))

    status = report["overall_status"]
    if status == "PASS":
        return 0
    if status == "WARNING":
        return 2
    return 1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="task-factory",
        description="Analyze repositories, generate Harbor tasks, and validate them.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    descriptions = {
        "analyze": "Validate the spec and analyze its configured repository.",
        "generate": "Generate a new Harbor task package from the specification.",
        "validate": "Run selector, baseline, Harbor NOP, and Oracle validation.",
        "all": "Run analyze, generate, and validation in sequence.",
    }
    for name, description in descriptions.items():
        command = subparsers.add_parser(name, help=description, description=description)
        command.add_argument(
            "--spec",
            required=True,
            type=Path,
            help="Path to the task specification JSON.",
        )
        command.add_argument(
            "--output-dir",
            required=True,
            type=Path,
            help=(
                "New output directory for this command; generated packages and "
                "reports are placed inside it."
            ),
        )
        if name in {"analyze", "generate", "all"}:
            command.add_argument(
                "--dry-run",
                action="store_true",
                help="Preview the work without creating output files.",
            )
        if name in {"validate", "all"}:
            command.add_argument(
                "--run-harbor",
                action="store_true",
                help="Explicitly authorize Harbor NOP/Oracle execution.",
            )

    quality_cmd = subparsers.add_parser(
        "quality",
        help="Score task quality and check for cross-task duplicates (read-only).",
        description="Score task quality and check for cross-task duplicates (read-only).",
    )
    quality_cmd.add_argument(
        "--target",
        required=True,
        type=Path,
        help="Path to a task specification JSON or generated task package directory.",
    )
    quality_cmd.add_argument(
        "--reference-dir",
        required=False,
        default=None,
        type=Path,
        help="Optional directory of reference specs or generated packages.",
    )
    quality_cmd.add_argument(
        "--output-dir",
        required=False,
        default=None,
        type=Path,
        help="Optional new output directory for quality-report.json and QUALITY_REPORT.md.",
    )
    quality_cmd.add_argument(
        "--json",
        action="store_true",
        help="Print machine-readable JSON output instead of Markdown.",
    )

    batch_cmd = subparsers.add_parser(
        "batch",
        help="Quality-gate, generate, and validate multiple task specs in one run.",
        description="Quality-gate, generate, and validate multiple task specs in one run.",
    )
    batch_cmd.add_argument(
        "--specs-dir",
        required=True,
        type=Path,
        help="Directory containing task specification JSON files.",
    )
    batch_cmd.add_argument(
        "--output-dir",
        required=True,
        type=Path,
        help="New output directory for generated packages and batch summaries.",
    )
    batch_cmd.add_argument(
        "--reference-dir",
        required=False,
        default=None,
        type=Path,
        help="Optional directory of existing specs or packages for duplicate checks.",
    )
    batch_cmd.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview pre-flight checks, analysis, and generation without writing files.",
    )
    batch_cmd.add_argument(
        "--run-harbor",
        action="store_true",
        help="Explicitly authorize Harbor NOP/Oracle execution for each task.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "batch":
        return _execute_batch(args)
    if args.command == "quality":
        return _execute_quality(args)
    if args.command == "all":
        return _execute_all(args)
    if args.command == "validate" and not args.run_harbor:
        print(
            "Error: validation runs Harbor; pass --run-harbor to authorize NOP and Oracle.",
            file=sys.stderr,
        )
        return 1
    return _execute_single(args)


if __name__ == "__main__":
    raise SystemExit(main())

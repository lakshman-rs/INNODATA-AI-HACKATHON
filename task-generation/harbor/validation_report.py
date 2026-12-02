"""Build and persist concise JSON and Markdown validation reports."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_WINDOWS_PATH = re.compile(r"(?i)\b[a-z]:[\\/][^,\r\n;]*")
_POSIX_PATH = re.compile(r"(?<![:\w])/(?:[^,\r\n;]+)")


def _sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _sanitize(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_sanitize(item) for item in value]
    if isinstance(value, str):
        lines = []
        for line in value.splitlines():
            line = _WINDOWS_PATH.sub("<local-path>", line)
            line = _POSIX_PATH.sub("<local-path>", line)
            lines.append(line)
        return "\n".join(lines)
    return value


def create_validation_report(
    *,
    task_name: str,
    task_id: str,
    baseline_commit: str,
    feature_node_ids: list[str],
    regression_node_ids: list[str],
    baseline: dict[str, Any] | None,
    harbor_version: str | None,
    nop: dict[str, Any] | None,
    oracle: dict[str, Any] | None,
    artifact_directory: str,
    errors: list[str],
    warnings: list[str],
) -> dict[str, Any]:
    """Create the common report payload; artifact paths are relative to its run."""
    status = "passed" if not errors and baseline and baseline.get("status") == "passed" else "failed"
    return _sanitize(
        {
            "task": {
                "id": task_id,
                "name": task_name,
                "baseline_commit": baseline_commit,
            },
            "harbor_version": harbor_version,
            "test_selectors": {
                "feature": feature_node_ids,
                "regression": regression_node_ids,
                "feature_count": len(feature_node_ids),
                "regression_count": len(regression_node_ids),
            },
            "baseline": baseline,
            "harbor": {"nop": nop, "oracle": oracle},
            "artifact_directory": artifact_directory,
            "errors": errors,
            "warnings": warnings,
            "final_validation_status": status,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        }
    )


def render_markdown(report: dict[str, Any]) -> str:
    task = report["task"]
    selectors = report["test_selectors"]
    baseline = report.get("baseline") or {}
    harbor = report.get("harbor") or {}
    lines = [
        f"# Validation Report: {task['name']}",
        "",
        f"- **Task ID:** `{task['id']}`",
        f"- **Baseline commit:** `{task['baseline_commit']}`",
        f"- **Harbor version:** `{report.get('harbor_version') or 'not detected'}`",
        f"- **Feature selectors:** {selectors['feature_count']}",
        f"- **Regression selectors:** {selectors['regression_count']}",
        f"- **Final status:** **{report['final_validation_status'].upper()}**",
        "",
        "## Baseline",
        "",
        f"- Status: `{baseline.get('status', 'not run')}`",
    ]
    baseline_command = baseline.get("command")
    if isinstance(baseline_command, list):
        lines.append(
            "- Command: `" + " ".join(str(part) for part in baseline_command) + "`."
        )
    if "exit_status" in baseline:
        lines.append(f"- Pytest exit status: `{baseline.get('exit_status')}`.")
    baseline_counts = baseline.get("counts")
    if isinstance(baseline_counts, dict):
        lines.append(
            "- Tests: "
            f"{baseline_counts.get('passed', 0)} passed, "
            f"{baseline_counts.get('failed', 0)} failed, "
            f"{baseline_counts.get('error', 0)} errors, "
            f"{baseline_counts.get('skipped', 0)} skipped."
        )
    baseline_artifacts = baseline.get("artifact_paths")
    if isinstance(baseline_artifacts, dict):
        for label, path in baseline_artifacts.items():
            lines.append(f"- Baseline {label}: `{path}`.")
    lines.extend(["", "## Harbor runs", ""])
    for agent in ("nop", "oracle"):
        outcome = harbor.get(agent) or {}
        lines.append(
            f"- **{agent.upper()}:** {outcome.get('status', 'not run')}; "
            f"reward `{outcome.get('reward', 'n/a')}`; "
            f"exceptions `{outcome.get('exception_count', 'n/a')}`."
        )
        counts = outcome.get("counts")
        if isinstance(counts, dict):
            lines.append(
                "  - CTRF: "
                f"{counts.get('ctrf_tests', 0)} records, "
                f"{counts.get('ctrf_passed', 0)} passed, "
                f"{counts.get('ctrf_failed', 0)} failed, "
                f"{counts.get('ctrf_skipped', 0)} skipped."
            )
            lines.append(
                "  - Selected outcomes: "
                f"{counts.get('observed_passed', 0)} passed, "
                f"{counts.get('observed_failed', 0)} failed, "
                f"{counts.get('observed_skipped', 0)} skipped."
            )
        artifacts = outcome.get("artifact_paths")
        if isinstance(artifacts, dict):
            paths = [str(path) for path in artifacts.values() if isinstance(path, str)]
            if paths:
                lines.append("  - Evidence: " + ", ".join(f"`{path}`" for path in paths))
        process = outcome.get("process")
        if isinstance(process, dict):
            process_paths = [
                str(process[key])
                for key in ("stdout", "stderr", "command")
                if isinstance(process.get(key), str)
            ]
            if process_paths:
                lines.append(
                    "  - Process logs: "
                    + ", ".join(f"`{path}`" for path in process_paths)
                )

    lines.extend(["", "## Artifacts", "", f"- Run directory: `{report['artifact_directory']}`"])
    if report.get("errors"):
        lines.extend(["", "## Errors", ""])
        lines.extend(f"- {error}" for error in report["errors"])
    if report.get("warnings"):
        lines.extend(["", "## Warnings", ""])
        lines.extend(f"- {warning}" for warning in report["warnings"])
    lines.append("")
    return "\n".join(lines)


def write_validation_report(
    report: dict[str, Any], artifact_directory: str | Path
) -> tuple[Path, Path]:
    """Write report files exclusively so an earlier validation run is never replaced."""
    root = Path(artifact_directory).expanduser().resolve()
    json_path = root / "validation-report.json"
    markdown_path = root / "REPORT.md"
    json_text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    markdown_text = render_markdown(report)
    with json_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json_text)
    with markdown_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(markdown_text)
    return json_path, markdown_path

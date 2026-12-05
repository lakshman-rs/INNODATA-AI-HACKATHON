"""Deterministic task-quality scoring and cross-task duplicate detection.

Static checks implemented here evaluate specification completeness, selector
quality, AST-level test assertions, acceptance-criteria specificity, and
reference-solution substance. They cannot prove semantic correctness or
runtime behavior; baseline validation and Harbor NOP/Oracle execution remain
authoritative.
"""

from __future__ import annotations

import ast
import json
import re
import sys
import tomllib
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any


_CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"
if str(_CONFIG_DIR) not in sys.path:
    sys.path.insert(0, str(_CONFIG_DIR))

from task_spec_validator import (  # noqa: E402
    TaskSpecValidationError,
    validate_task_spec,
)


QUALITY_WEIGHTS: dict[str, int] = {
    "specification_completeness": 20,
    "feature_test_coverage": 20,
    "regression_test_balance": 15,
    "acceptance_criteria_specificity": 15,
    "solution_script_substance": 15,
    "test_selector_quality": 15,
}

_NON_ALNUM_PATTERN = re.compile(r"[^a-z0-9\s]+")
_WHITESPACE_PATTERN = re.compile(r"\s+")


@dataclass(frozen=True)
class DuplicateThresholds:
    """Configurable similarity thresholds for cross-task duplicate detection."""

    description_similarity_warning: float = 0.70
    description_similarity_duplicate: float = 0.90
    criteria_similarity_warning: float = 0.70
    selector_overlap_warning: float = 0.50

    def __post_init__(self) -> None:
        for name, value in asdict(self).items():
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be between 0.0 and 1.0, got {value}.")
        if self.description_similarity_warning > self.description_similarity_duplicate:
            raise ValueError(
                "description_similarity_warning cannot exceed "
                "description_similarity_duplicate."
            )


@dataclass(frozen=True)
class TaskMetadata:
    """Normalized read-only view of a task specification or generated package."""

    source_path: str
    source_kind: str  # "spec" | "package"
    task_id: str
    task_name: str
    feature_description: str
    acceptance_criteria: tuple[str, ...]
    feature_selectors: tuple[str, ...]
    regression_selectors: tuple[str, ...]
    package_directory: Path | None
    spec_data: dict[str, Any] | None
    limitations: tuple[str, ...]


def _normalize_text(text: str) -> str:
    lowered = text.lower().replace("`", " ")
    cleaned = _NON_ALNUM_PATTERN.sub(" ", lowered)
    return _WHITESPACE_PATTERN.sub(" ", cleaned).strip()


def _text_similarity(left: str, right: str) -> float:
    norm_left = _normalize_text(left)
    norm_right = _normalize_text(right)
    if not norm_left or not norm_right:
        return 0.0
    if norm_left == norm_right:
        return 1.0
    seq_ratio = SequenceMatcher(None, norm_left, norm_right).ratio()
    left_tokens = set(norm_left.split())
    right_tokens = set(norm_right.split())
    union = left_tokens | right_tokens
    jaccard = len(left_tokens & right_tokens) / len(union) if union else 0.0
    return round((seq_ratio + jaccard) / 2.0, 4)


def _selector_name(selector: str) -> str:
    return selector.rsplit("::", 1)[-1].strip()


def _resolve_relative(value: str, base_dir: Path) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = base_dir / path
    return path.resolve()


def _extract_markdown_section(markdown: str, heading: str) -> str:
    pattern = re.compile(
        rf"^##\s+{re.escape(heading)}\s*$(.*?)(?=^##\s+|\Z)",
        re.MULTILINE | re.DOTALL | re.IGNORECASE,
    )
    match = pattern.search(markdown)
    return match.group(1).strip() if match else ""


def _extract_bullets(section_text: str) -> list[str]:
    items: list[str] = []
    current: list[str] = []
    for raw_line in section_text.splitlines():
        stripped = raw_line.strip()
        if re.match(r"^[-*]\s+", stripped) or re.match(r"^\d+\.\s+", stripped):
            if current:
                items.append(" ".join(current))
                current = []
            cleaned = re.sub(r"^(?:[-*]|\d+\.)\s+", "", stripped)
            current.append(cleaned)
        elif stripped and current:
            current.append(stripped)
        elif not stripped and current:
            items.append(" ".join(current))
            current = []
    if current:
        items.append(" ".join(current))
    return items


def _read_json_list(path: Path) -> tuple[list[str], str | None]:
    if not path.is_file():
        return [], f"Missing manifest: {path.name}"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return [], f"Invalid JSON in {path.name}: {error}"
    if not isinstance(data, list):
        return [], f"Manifest {path.name} is not a JSON array."
    return [str(item) for item in data if isinstance(item, str) and item.strip()], None


def _load_spec_metadata(spec_path: Path) -> TaskMetadata:
    limitations: list[str] = []
    raw = json.loads(spec_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Task specification must be a JSON object: {spec_path}")

    package_dir: Path | None = None
    out_dir = raw.get("output_task_package_directory")
    if isinstance(out_dir, str) and out_dir.strip():
        candidate_pkg = _resolve_relative(out_dir, spec_path.parent)
        if candidate_pkg.is_dir():
            package_dir = candidate_pkg
        else:
            limitations.append(
                f"Configured output_task_package_directory does not exist: {candidate_pkg.name}"
            )

    criteria = raw.get("acceptance_criteria")
    criteria_tuple = (
        tuple(str(x) for x in criteria if isinstance(x, str) and x.strip())
        if isinstance(criteria, list)
        else ()
    )
    feature_ids = raw.get("feature_pytest_node_ids")
    feature_tuple = (
        tuple(str(x) for x in feature_ids if isinstance(x, str) and x.strip())
        if isinstance(feature_ids, list)
        else ()
    )
    regression_ids = raw.get("regression_pytest_node_ids")
    regression_tuple = (
        tuple(str(x) for x in regression_ids if isinstance(x, str) and x.strip())
        if isinstance(regression_ids, list)
        else ()
    )

    return TaskMetadata(
        source_path=str(spec_path.resolve()),
        source_kind="spec",
        task_id=str(raw.get("task_id", "") or "").strip(),
        task_name=str(raw.get("task_name", "") or "").strip(),
        feature_description=str(raw.get("feature_description", "") or "").strip(),
        acceptance_criteria=criteria_tuple,
        feature_selectors=feature_tuple,
        regression_selectors=regression_tuple,
        package_directory=package_dir,
        spec_data=raw,
        limitations=tuple(limitations),
    )


def _load_package_metadata(package_dir: Path) -> TaskMetadata:
    limitations: list[str] = [
        "Evaluated from generated package without a task specification JSON; "
        "specification-only fields cannot be verified directly."
    ]
    task_id = package_dir.name
    task_name = ""
    description = ""

    toml_path = package_dir / "task.toml"
    if toml_path.is_file():
        try:
            toml_data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
            task_section = toml_data.get("task", {})
            if isinstance(task_section, dict):
                if isinstance(task_section.get("description"), str):
                    description = task_section["description"].strip()
                if isinstance(task_section.get("name"), str) and not task_name:
                    task_name = task_section["name"].strip()
        except (OSError, tomllib.TOMLDecodeError) as error:
            limitations.append(f"Could not parse task.toml: {error}")
    else:
        limitations.append("Missing task.toml in package.")

    criteria: list[str] = []
    instruction_path = package_dir / "instruction.md"
    if instruction_path.is_file():
        instruction = instruction_path.read_text(encoding="utf-8", errors="replace")
        for line in instruction.splitlines():
            if line.startswith("# "):
                task_name = line.removeprefix("# ").replace("Feature:", "").strip()
                break
        objective = _extract_markdown_section(instruction, "Objective")
        if objective:
            description = objective
        criteria_section = _extract_markdown_section(instruction, "Acceptance Criteria")
        if not criteria_section:
            criteria_section = _extract_markdown_section(instruction, "Requirements")
        if criteria_section:
            criteria = _extract_bullets(criteria_section)
    else:
        limitations.append("Missing instruction.md in package.")

    feature_selectors, feat_err = _read_json_list(package_dir / "fail_to_pass.json")
    if feat_err:
        limitations.append(feat_err)
    regression_selectors, reg_err = _read_json_list(package_dir / "pass_to_pass.json")
    if reg_err:
        limitations.append(reg_err)

    return TaskMetadata(
        source_path=str(package_dir.resolve()),
        source_kind="package",
        task_id=task_id,
        task_name=task_name or task_id,
        feature_description=description,
        acceptance_criteria=tuple(criteria),
        feature_selectors=tuple(feature_selectors),
        regression_selectors=tuple(regression_selectors),
        package_directory=package_dir.resolve(),
        spec_data=None,
        limitations=tuple(limitations),
    )


def load_task_metadata(target: str | Path) -> TaskMetadata:
    """Load read-only metadata from a task spec JSON or generated package directory."""
    path = Path(target).expanduser().resolve()
    if path.is_file():
        return _load_spec_metadata(path)
    if path.is_dir():
        return _load_package_metadata(path)
    raise FileNotFoundError(f"Target does not exist: {path}")


def _inspect_test_assertions(
    package_dir: Path | None, selectors: tuple[str, ...]
) -> tuple[dict[str, bool], list[str]]:
    """Inspect AST of referenced test functions to verify non-empty assertions.

    Only direct assertions (``assert``, ``raises``, ``warns``, ``fail``,
    ``approx``) inside the test body are detected; helper-delegated assertions
    are not resolved across arbitrary call graphs.
    """
    if package_dir is None:
        return {}, ["No generated package directory available to inspect test files."]
    tests_dir = package_dir / "tests"
    if not tests_dir.is_dir():
        return {}, ["Package tests/ directory is missing."]

    parsed_files: dict[str, ast.Module] = {}
    for py_file in sorted(tests_dir.rglob("*.py")):
        if "__pycache__" in py_file.parts:
            continue
        try:
            rel_path = py_file.relative_to(tests_dir).as_posix()
            parsed_files[rel_path] = ast.parse(py_file.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeDecodeError):
            continue

    if not parsed_files:
        return {}, ["No parseable Python test files found in tests/."]

    qualified_assertions: dict[str, bool] = {}
    short_assertions: dict[str, list[bool]] = {}

    def _has_direct_assertion(func_node: ast.AST) -> bool:
        return any(
            isinstance(child, ast.Assert)
            or (
                isinstance(child, ast.Call)
                and isinstance(child.func, ast.Attribute)
                and child.func.attr in {"raises", "warns", "fail", "approx"}
            )
            for child in ast.walk(func_node)
        )

    def _collect_from_body(
        rel_path: str, body: list[ast.stmt], class_stack: tuple[str, ...] = ()
    ) -> None:
        for node in body:
            if isinstance(node, ast.ClassDef):
                _collect_from_body(rel_path, node.body, (*class_stack, node.name))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                has_assertion = _has_direct_assertion(node)
                parts = (*class_stack, node.name)
                key = f"{rel_path}::" + "::".join(parts)
                qualified_assertions[key] = has_assertion
                if not class_stack:
                    short_assertions.setdefault(node.name, []).append(has_assertion)

    for rel_path, tree in parsed_files.items():
        _collect_from_body(rel_path, tree.body)

    results: dict[str, bool] = {}
    notes: list[str] = []
    for selector in selectors:
        base_selector = selector.split("[", 1)[0].replace("\\", "/").removeprefix("./")
        if "::" in base_selector:
            if base_selector in qualified_assertions:
                results[selector] = qualified_assertions[base_selector]
            else:
                notes.append(f"Could not locate AST definition for selector: {selector}")
        else:
            matches = short_assertions.get(base_selector)
            if matches and len(matches) == 1:
                results[selector] = matches[0]
            elif matches and len(matches) > 1:
                notes.append(
                    f"Ambiguous short selector '{selector}' matches multiple test functions."
                )
            else:
                notes.append(f"Could not locate AST definition for selector: {selector}")
    return results, notes


def _score_specification(meta: TaskMetadata) -> dict[str, Any]:
    max_score = QUALITY_WEIGHTS["specification_completeness"]
    if meta.spec_data is not None:
        try:
            validate_task_spec(meta.spec_data, base_dir=Path(meta.source_path).parent)
            return {
                "criterion": "specification_completeness",
                "score": max_score,
                "max_score": max_score,
                "status": "PASS",
                "evidence_present": True,
                "explanation": "Specification passed authoritative schema and path validation.",
            }
        except TaskSpecValidationError as error:
            error_lines = [
                line.removeprefix("- ").strip()
                for line in str(error).splitlines()[1:]
                if line.strip()
            ]
            count = max(1, len(error_lines))
            score = max(0, max_score - min(max_score, count * 5))
            return {
                "criterion": "specification_completeness",
                "score": score,
                "max_score": max_score,
                "status": "FAIL",
                "evidence_present": True,
                "explanation": "Specification failed validation: " + "; ".join(error_lines[:3]),
            }

    # Package-only evaluation: check core package artifacts
    pkg = meta.package_directory
    expected = ("task.toml", "instruction.md", "fail_to_pass.json", "pass_to_pass.json")
    present = [name for name in expected if pkg is not None and (pkg / name).is_file()]
    missing_pkg = [name for name in expected if name not in present]
    if missing_pkg:
        score = max(0, round(max_score * (len(present) / len(expected)) * 0.8))
        return {
            "criterion": "specification_completeness",
            "score": score,
            "max_score": max_score,
            "status": "FAIL",
            "evidence_present": bool(present),
            "explanation": "Package is missing required artifacts: " + ", ".join(missing_pkg) + ".",
        }
    return {
        "criterion": "specification_completeness",
        "score": round(max_score * 0.8),
        "max_score": max_score,
        "status": "WARNING",
        "evidence_present": True,
        "explanation": "All core package files are present, but no task specification JSON was provided.",
    }


def _score_feature_tests(meta: TaskMetadata) -> dict[str, Any]:
    max_score = QUALITY_WEIGHTS["feature_test_coverage"]
    selectors = meta.feature_selectors
    if not selectors:
        return {
            "criterion": "feature_test_coverage",
            "score": 0,
            "max_score": max_score,
            "status": "FAIL",
            "evidence_present": False,
            "explanation": "No feature test selectors are defined.",
        }

    assertions, notes = _inspect_test_assertions(meta.package_directory, selectors)
    if not assertions:
        return {
            "criterion": "feature_test_coverage",
            "score": round(max_score * 0.5),
            "max_score": max_score,
            "status": "WARNING",
            "evidence_present": False,
            "explanation": (
                f"{len(selectors)} feature selector(s) declared, but test source AST "
                "could not be verified (" + (notes[0] if notes else "missing tests") + ")."
            ),
        }

    verified = sum(1 for ok in assertions.values() if ok)
    empty = [sel for sel, ok in assertions.items() if not ok]
    if empty:
        ratio = verified / len(selectors)
        return {
            "criterion": "feature_test_coverage",
            "score": round(max_score * ratio),
            "max_score": max_score,
            "status": "FAIL" if verified == 0 else "WARNING",
            "evidence_present": True,
            "explanation": (
                f"{verified}/{len(selectors)} feature test(s) contain explicit assertions; "
                f"missing assertions in: {', '.join(empty)}."
            ),
        }
    if notes:
        return {
            "criterion": "feature_test_coverage",
            "score": round(max_score * (verified / len(selectors))),
            "max_score": max_score,
            "status": "WARNING",
            "evidence_present": True,
            "explanation": f"{verified}/{len(selectors)} feature test(s) verified; {notes[0]}",
        }
    return {
        "criterion": "feature_test_coverage",
        "score": max_score,
        "max_score": max_score,
        "status": "PASS",
        "evidence_present": True,
        "explanation": f"All {len(selectors)} feature test(s) contain explicit assertions.",
    }


def _score_regression_tests(meta: TaskMetadata) -> dict[str, Any]:
    max_score = QUALITY_WEIGHTS["regression_test_balance"]
    selectors = meta.regression_selectors
    if not selectors:
        return {
            "criterion": "regression_test_balance",
            "score": 0,
            "max_score": max_score,
            "status": "FAIL",
            "evidence_present": False,
            "explanation": "No regression test selectors are defined.",
        }

    feat_normalized = {_selector_name(sel.split("[", 1)[0]).lower() for sel in meta.feature_selectors}
    reg_normalized = {_selector_name(sel.split("[", 1)[0]).lower() for sel in selectors}
    overlap = feat_normalized & reg_normalized
    if overlap:
        return {
            "criterion": "regression_test_balance",
            "score": 0,
            "max_score": max_score,
            "status": "FAIL",
            "evidence_present": True,
            "explanation": "Feature and regression selectors overlap: " + ", ".join(sorted(overlap)),
        }

    assertions, notes = _inspect_test_assertions(meta.package_directory, selectors)
    if not assertions:
        return {
            "criterion": "regression_test_balance",
            "score": round(max_score * 0.5),
            "max_score": max_score,
            "status": "WARNING",
            "evidence_present": False,
            "explanation": (
                f"{len(selectors)} regression selector(s) declared, but test source AST "
                "could not be verified."
            ),
        }

    verified = sum(1 for ok in assertions.values() if ok)
    if verified < len(selectors):
        return {
            "criterion": "regression_test_balance",
            "score": round(max_score * (verified / len(selectors))),
            "max_score": max_score,
            "status": "WARNING" if verified > 0 else "FAIL",
            "evidence_present": True,
            "explanation": f"{verified}/{len(selectors)} regression test(s) contain explicit assertions.",
        }
    if notes:
        return {
            "criterion": "regression_test_balance",
            "score": round(max_score * (verified / len(selectors))),
            "max_score": max_score,
            "status": "WARNING",
            "evidence_present": True,
            "explanation": f"{verified}/{len(selectors)} regression test(s) verified; {notes[0]}",
        }
    return {
        "criterion": "regression_test_balance",
        "score": max_score,
        "max_score": max_score,
        "status": "PASS",
        "evidence_present": True,
        "explanation": (
            f"All {len(selectors)} regression test(s) are disjoint from feature tests "
            "and contain explicit assertions."
        ),
    }


def _score_acceptance_criteria(meta: TaskMetadata) -> dict[str, Any]:
    max_score = QUALITY_WEIGHTS["acceptance_criteria_specificity"]
    criteria = meta.acceptance_criteria
    if not criteria:
        return {
            "criterion": "acceptance_criteria_specificity",
            "score": 0,
            "max_score": max_score,
            "status": "FAIL",
            "evidence_present": False,
            "explanation": "No acceptance criteria were found.",
        }

    meaningful = [item for item in criteria if len(_normalize_text(item).split()) >= 4]
    if len(meaningful) == len(criteria):
        return {
            "criterion": "acceptance_criteria_specificity",
            "score": max_score,
            "max_score": max_score,
            "status": "PASS",
            "evidence_present": True,
            "explanation": f"{len(criteria)} specific acceptance criteria entries provided.",
        }
    if meaningful:
        score = round(max_score * 0.7)
        return {
            "criterion": "acceptance_criteria_specificity",
            "score": score,
            "max_score": max_score,
            "status": "WARNING",
            "evidence_present": True,
            "explanation": (
                f"{len(meaningful)}/{len(criteria)} acceptance criteria entries are "
                "specific (>= 4 words); add concrete verifiable criteria."
            ),
        }
    return {
        "criterion": "acceptance_criteria_specificity",
        "score": round(max_score * 0.3),
        "max_score": max_score,
        "status": "WARNING",
        "evidence_present": True,
        "explanation": "Acceptance criteria entries are very brief and may lack specificity.",
    }


def _find_solve_sh(meta: TaskMetadata) -> Path | None:
    if meta.spec_data is not None:
        loc = meta.spec_data.get("reference_solution_location")
        if isinstance(loc, str) and loc.strip():
            resolved = _resolve_relative(loc, Path(meta.source_path).parent)
            if resolved.is_file():
                return resolved
            if resolved.is_dir():
                for candidate in (resolved / "solve.sh", resolved / "solution" / "solve.sh"):
                    if candidate.is_file():
                        return candidate
    if meta.package_directory is not None:
        for candidate in (
            meta.package_directory / "solution" / "solve.sh",
            meta.package_directory / "solve.sh",
        ):
            if candidate.is_file():
                return candidate
    return None


def _score_solution_script(meta: TaskMetadata) -> dict[str, Any]:
    max_score = QUALITY_WEIGHTS["solution_script_substance"]
    solve_path = _find_solve_sh(meta)
    if solve_path is None:
        return {
            "criterion": "solution_script_substance",
            "score": 0,
            "max_score": max_score,
            "status": "FAIL",
            "evidence_present": False,
            "explanation": "Reference solution script (solve.sh) was not found.",
        }

    lines = [
        line.strip()
        for line in solve_path.read_text(encoding="utf-8", errors="replace").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    trivial_only = all(
        line in {"set -e", "set -euo pipefail", "exit 0", "true", ":"}
        or line.startswith("echo ")
        for line in lines
    )
    if not lines or trivial_only:
        return {
            "criterion": "solution_script_substance",
            "score": 0,
            "max_score": max_score,
            "status": "FAIL",
            "evidence_present": True,
            "explanation": "solve.sh contains only boilerplate/no-op commands and no implementation.",
        }
    return {
        "criterion": "solution_script_substance",
        "score": max_score,
        "max_score": max_score,
        "status": "PASS",
        "evidence_present": True,
        "explanation": f"solve.sh contains {len(lines)} non-comment implementation line(s).",
    }


def _score_selectors(meta: TaskMetadata) -> dict[str, Any]:
    max_score = QUALITY_WEIGHTS["test_selector_quality"]
    all_selectors = meta.feature_selectors + meta.regression_selectors
    if not all_selectors:
        return {
            "criterion": "test_selector_quality",
            "score": 0,
            "max_score": max_score,
            "status": "FAIL",
            "evidence_present": False,
            "explanation": "No test selectors are present.",
        }

    qualified = [sel for sel in all_selectors if "::" in sel and ".py::" in sel]
    if len(qualified) == len(all_selectors):
        return {
            "criterion": "test_selector_quality",
            "score": max_score,
            "max_score": max_score,
            "status": "PASS",
            "evidence_present": True,
            "explanation": f"All {len(all_selectors)} selectors are fully qualified pytest node IDs.",
        }
    ratio = len(qualified) / len(all_selectors)
    score = max(round(max_score * 0.5), round(max_score * ratio))
    return {
        "criterion": "test_selector_quality",
        "score": score,
        "max_score": max_score,
        "status": "WARNING",
        "evidence_present": True,
        "explanation": (
            f"{len(qualified)}/{len(all_selectors)} selectors are fully qualified pytest "
            "node IDs; legacy short names are less explicit."
        ),
    }


def score_task_quality(target: str | Path) -> dict[str, Any]:
    """Deterministically score a task specification or generated package (0-100)."""
    meta = load_task_metadata(target)
    criteria = [
        _score_specification(meta),
        _score_feature_tests(meta),
        _score_regression_tests(meta),
        _score_acceptance_criteria(meta),
        _score_solution_script(meta),
        _score_selectors(meta),
    ]
    total_score = sum(item["score"] for item in criteria)
    max_score = sum(item["max_score"] for item in criteria)
    statuses = {item["status"] for item in criteria}
    if "FAIL" in statuses or total_score < 60:
        overall = "FAIL"
    elif "WARNING" in statuses or total_score < 80:
        overall = "WARNING"
    else:
        overall = "PASS"

    limitations = list(meta.limitations)
    limitations.append(
        "Static quality scoring cannot prove semantic correctness, resolve helper-delegated "
        "assertions across arbitrary call graphs, or verify runtime test outcomes; "
        "run baseline validation and Harbor NOP/Oracle for behavioral verification."
    )
    return {
        "task_id": meta.task_id,
        "task_name": meta.task_name,
        "source_kind": meta.source_kind,
        "total_score": total_score,
        "max_score": max_score,
        "status": overall,
        "weights": dict(QUALITY_WEIGHTS),
        "criteria": criteria,
        "limitations": limitations,
    }


def discover_reference_tasks(reference_dir: str | Path) -> tuple[list[TaskMetadata], list[str]]:
    """Discover task specs or generated packages under a reference directory."""
    root = Path(reference_dir).expanduser().resolve()
    if not root.exists():
        raise FileNotFoundError(f"Reference directory does not exist: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"Reference path is not a directory: {root}")

    tasks: list[TaskMetadata] = []
    warnings: list[str] = []
    for child in sorted(root.iterdir()):
        if child.is_file() and child.suffix == ".json" and child.name != "task_spec.schema.json":
            try:
                data = json.loads(child.read_text(encoding="utf-8"))
                if isinstance(data, dict) and "task_id" in data:
                    tasks.append(_load_spec_metadata(child))
            except (OSError, json.JSONDecodeError, ValueError) as error:
                warnings.append(f"Skipped unreadable spec {child.name}: {error}")
        elif child.is_dir() and (
            (child / "fail_to_pass.json").is_file()
            or (child / "instruction.md").is_file()
            or (child / "task.toml").is_file()
        ):
            try:
                tasks.append(_load_package_metadata(child))
            except (OSError, ValueError) as error:
                warnings.append(f"Skipped unreadable package {child.name}: {error}")
    return tasks, warnings


def detect_duplicates(
    target: str | Path,
    *,
    reference_dir: str | Path | None = None,
    thresholds: DuplicateThresholds | None = None,
) -> dict[str, Any]:
    """Compare a candidate task against reference specs or generated packages."""
    active_thresholds = thresholds or DuplicateThresholds()
    candidate = load_task_metadata(target)
    if reference_dir is None:
        return {
            "status": "PASS",
            "candidate_task_id": candidate.task_id,
            "compared_count": 0,
            "findings": [],
            "limitations": [
                "No reference directory was provided; cross-task duplicate check was skipped."
            ],
        }

    references, discovery_warnings = discover_reference_tasks(reference_dir)
    findings: list[dict[str, Any]] = []
    limitations = list(discovery_warnings)
    if not references:
        limitations.append(
            f"Reference directory '{Path(reference_dir).name}' contains no comparable tasks."
        )

    cand_norm_desc = _normalize_text(candidate.feature_description)
    cand_feat_names = {
        _selector_name(sel.split("[", 1)[0]).lower()
        for sel in candidate.feature_selectors
    }
    cand_criteria_text = " ".join(candidate.acceptance_criteria)
    compared_count = 0

    for ref in references:
        if Path(ref.source_path).resolve() == Path(candidate.source_path).resolve():
            continue
        if (
            candidate.package_directory is not None
            and ref.package_directory is not None
            and candidate.package_directory.resolve() == ref.package_directory.resolve()
        ):
            continue

        compared_count += 1
        reasons: list[str] = []
        classification = "distinct"

        if candidate.task_id and ref.task_id and candidate.task_id == ref.task_id:
            classification = "exact_duplicate"
            reasons.append(f"Exact duplicate task_id '{candidate.task_id}'.")

        ref_feat_names = {
            _selector_name(sel.split("[", 1)[0]).lower()
            for sel in ref.feature_selectors
        }
        shared_selectors = sorted(cand_feat_names & ref_feat_names)
        if shared_selectors:
            union_size = len(cand_feat_names | ref_feat_names)
            overlap_ratio = len(shared_selectors) / union_size if union_size else 0.0
            if len(shared_selectors) == len(cand_feat_names) == len(ref_feat_names):
                classification = "exact_duplicate"
                reasons.append(
                    "Exact duplicate feature test selectors: "
                    + ", ".join(shared_selectors)
                )
            elif overlap_ratio >= active_thresholds.selector_overlap_warning:
                if classification != "exact_duplicate":
                    classification = "near_duplicate"
                reasons.append(
                    f"Shared feature test selectors ({overlap_ratio:.0%} Jaccard overlap): "
                    + ", ".join(shared_selectors)
                )

        ref_norm_desc = _normalize_text(ref.feature_description)
        desc_similarity = _text_similarity(
            candidate.feature_description, ref.feature_description
        )
        if cand_norm_desc and ref_norm_desc and cand_norm_desc == ref_norm_desc:
            classification = "exact_duplicate"
            reasons.append("Identical normalized feature_description.")
        elif desc_similarity >= active_thresholds.description_similarity_duplicate:
            classification = "exact_duplicate"
            reasons.append(
                f"Feature description similarity {desc_similarity:.2f} >= "
                f"{active_thresholds.description_similarity_duplicate:.2f}."
            )
        elif desc_similarity >= active_thresholds.description_similarity_warning:
            if classification != "exact_duplicate":
                classification = "near_duplicate"
            reasons.append(
                f"Similar feature description (similarity {desc_similarity:.2f} >= "
                f"{active_thresholds.description_similarity_warning:.2f})."
            )

        criteria_similarity = _text_similarity(
            cand_criteria_text, " ".join(ref.acceptance_criteria)
        )
        # Avoid flagging distinct tasks solely due to generic boilerplate criteria
        # when their descriptions are unrelated and they share no selectors.
        if criteria_similarity >= active_thresholds.criteria_similarity_warning and (
            desc_similarity >= 0.35 or bool(shared_selectors)
        ):
            if classification != "exact_duplicate":
                classification = "near_duplicate"
            reasons.append(
                f"Similar acceptance criteria (similarity {criteria_similarity:.2f} >= "
                f"{active_thresholds.criteria_similarity_warning:.2f})."
            )

        if not ref.feature_description and not ref.feature_selectors:
            limitations.append(
                f"Reference '{ref.task_id}' lacks description and selector metadata "
                "for reliable comparison."
            )

        if classification != "distinct":
            findings.append(
                {
                    "reference_task_id": ref.task_id,
                    "reference_source_kind": ref.source_kind,
                    "classification": classification,
                    "description_similarity": desc_similarity,
                    "criteria_similarity": criteria_similarity,
                    "shared_feature_selectors": shared_selectors,
                    "reasons": reasons,
                }
            )

    if any(item["classification"] == "exact_duplicate" for item in findings):
        status = "FAIL"
    elif findings:
        status = "WARNING"
    else:
        status = "PASS"

    return {
        "status": status,
        "candidate_task_id": candidate.task_id,
        "compared_count": compared_count,
        "thresholds": asdict(active_thresholds),
        "findings": findings,
        "limitations": limitations,
    }


def evaluate_task_quality(
    target: str | Path,
    *,
    reference_dir: str | Path | None = None,
    thresholds: DuplicateThresholds | None = None,
) -> dict[str, Any]:
    """Run deterministic quality scoring and optional duplicate detection."""
    quality = score_task_quality(target)
    duplicates = detect_duplicates(
        target, reference_dir=reference_dir, thresholds=thresholds
    )
    statuses = {quality["status"], duplicates["status"]}
    if "FAIL" in statuses:
        overall = "FAIL"
    elif "WARNING" in statuses:
        overall = "WARNING"
    else:
        overall = "PASS"

    return {
        "overall_status": overall,
        "quality": quality,
        "duplicates": duplicates,
    }


def render_quality_markdown(report: dict[str, Any]) -> str:
    """Render a human-readable Markdown summary for a quality evaluation report."""
    quality = report["quality"]
    duplicates = report["duplicates"]
    lines = [
        f"# Task Quality Report: {quality['task_name'] or quality['task_id']}",
        "",
        f"- **Task ID:** `{quality['task_id']}`",
        f"- **Source kind:** `{quality['source_kind']}`",
        f"- **Overall status:** **{report['overall_status']}**",
        f"- **Quality score:** {quality['total_score']} / {quality['max_score']} (`{quality['status']}`)",
        "",
        "## Quality Criteria",
        "",
    ]
    for item in quality["criteria"]:
        lines.append(
            f"- **{item['criterion']}** (`{item['status']}` — "
            f"{item['score']}/{item['max_score']}): {item['explanation']}"
        )

    lines.extend(
        [
            "",
            "## Duplicate Detection",
            "",
            f"- **Status:** `{duplicates['status']}`",
            f"- **Compared tasks:** {duplicates['compared_count']}",
        ]
    )
    if duplicates["findings"]:
        for finding in duplicates["findings"]:
            lines.append(
                f"- **{finding['classification']}** with `{finding['reference_task_id']}`: "
                + "; ".join(finding["reasons"])
            )
    else:
        lines.append("- No duplicate or near-duplicate tasks detected.")

    all_limitations = list(dict.fromkeys(quality["limitations"] + duplicates["limitations"]))
    if all_limitations:
        lines.extend(["", "## Limitations", ""])
        lines.extend(f"- {entry}" for entry in all_limitations)
    lines.append("")
    return "\n".join(lines)


def write_quality_report(
    report: dict[str, Any], output_directory: str | Path
) -> tuple[Path, Path]:
    """Write quality-report.json and QUALITY_REPORT.md to a new output directory."""
    raw = Path(output_directory).expanduser()
    if raw.is_symlink() or raw.exists():
        raise FileExistsError(f"Refusing to overwrite existing output directory: {raw}")
    root = raw.resolve()
    if root.exists() or root.is_symlink():
        raise FileExistsError(f"Refusing to overwrite existing output directory: {root}")
    root.mkdir(parents=True, exist_ok=False)
    json_path = root / "quality-report.json"
    md_path = root / "QUALITY_REPORT.md"
    with json_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    with md_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(render_quality_markdown(report))
    return json_path, md_path

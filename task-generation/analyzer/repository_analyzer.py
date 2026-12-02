"""Analyze a repository described by a validated task specification."""

from __future__ import annotations

import argparse
import ast
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


_CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"
if str(_CONFIG_DIR) not in sys.path:
    sys.path.insert(0, str(_CONFIG_DIR))

from task_spec_validator import (  # noqa: E402
    TaskSpecValidationError,
    load_and_validate_task_spec,
    validate_task_spec,
)


class RepositoryAnalysisError(RuntimeError):
    """Raised when repository analysis cannot safely proceed."""


def _relative_path(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _collect_definitions(
    body: list[ast.stmt], parents: tuple[str, ...] = ()
) -> tuple[list[str], list[str]]:
    functions: list[str] = []
    classes: list[str] = []

    for node in body:
        if isinstance(node, ast.ClassDef):
            qualified_name = ".".join((*parents, node.name))
            classes.append(qualified_name)
            nested_functions, nested_classes = _collect_definitions(
                node.body, (*parents, node.name)
            )
            functions.extend(nested_functions)
            classes.extend(nested_classes)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            qualified_name = ".".join((*parents, node.name))
            functions.append(qualified_name)
            nested_functions, nested_classes = _collect_definitions(
                node.body, (*parents, node.name)
            )
            functions.extend(nested_functions)
            classes.extend(nested_classes)

    return functions, classes


class RepositoryAnalyzer:
    """Inventory source and pytest tests for a validated task specification."""

    def __init__(
        self, spec: dict[str, Any], *, spec_base_dir: str | Path
    ) -> None:
        self.spec = validate_task_spec(spec, base_dir=spec_base_dir)
        self.spec_base_dir = Path(spec_base_dir).expanduser().resolve()
        self.repository_path = self._resolve_spec_path(spec["repository_path"])
        self.source_path = (
            self.repository_path / spec["repository_layout"]["source_directory"]
        ).resolve()
        self.tests_path = (
            self.repository_path / spec["repository_layout"]["test_directory"]
        ).resolve()
        self.warnings: list[str] = []

    def _resolve_spec_path(self, value: str) -> Path:
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = self.spec_base_dir / path
        return path.resolve()

    def _verify_baseline(self) -> str:
        if not self.repository_path.is_dir():
            raise RepositoryAnalysisError("The configured repository directory does not exist.")

        try:
            result = subprocess.run(
                ["git", "-C", str(self.repository_path), "rev-parse", "HEAD"],
                check=False,
                capture_output=True,
                text=True,
                timeout=15,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise RepositoryAnalysisError(
                f"Could not inspect repository Git HEAD: {error}"
            ) from error

        if result.returncode != 0:
            raise RepositoryAnalysisError(
                "The configured repository is not a readable Git working tree."
            )

        current_commit = result.stdout.strip()
        expected_commit = self.spec["baseline_git_commit"].lower()
        if current_commit.lower() != expected_commit:
            raise RepositoryAnalysisError(
                "Repository HEAD does not match the specified baseline commit "
                f"(expected {expected_commit}, found {current_commit})."
            )

        return current_commit

    def _source_inventory(self) -> tuple[list[str], list[dict[str, Any]]]:
        source_files: list[str] = []
        modules: list[dict[str, Any]] = []

        files = sorted(
            path
            for path in self.source_path.rglob("*")
            if path.is_file()
            and "__pycache__" not in path.parts
            and path.suffix != ".pyc"
        )

        for path in files:
            relative = _relative_path(path, self.repository_path)
            source_files.append(relative)
            if path.suffix != ".py":
                continue

            relative_module = path.relative_to(self.source_path).with_suffix("")
            module_parts = list(relative_module.parts)
            if module_parts[-1] == "__init__":
                module_parts.pop()
            module_name = ".".join((self.source_path.name, *module_parts))
            if not module_parts:
                module_name = self.source_path.name

            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
                functions, classes = _collect_definitions(tree.body)
                parsed = True
            except (OSError, SyntaxError, UnicodeDecodeError) as error:
                functions = []
                classes = []
                parsed = False
                reason = error.msg if isinstance(error, SyntaxError) else type(error).__name__
                self.warnings.append(
                    f"Could not parse source file {relative}: {reason}."
                )

            modules.append(
                {
                    "path": relative,
                    "module": module_name,
                    "parsed": parsed,
                    "functions": functions,
                    "classes": classes,
                    "function_count": len(functions),
                    "class_count": len(classes),
                }
            )

        return source_files, modules

    def _test_files(self) -> list[Path]:
        return sorted(
            path
            for path in self.tests_path.rglob("*.py")
            if path.is_file()
            and (
                path.name.startswith("test_")
                or path.name.endswith("_test.py")
            )
        )

    def _collection_output_detail(self, stdout: str, stderr: str) -> str:
        output = stderr.strip() or stdout.strip()
        if not output:
            return ""

        output = output.replace(str(self.repository_path), "<repository>")
        output = output.replace(str(self.tests_path), "<tests>")
        return "\n".join(output.splitlines()[-8:])[:2000]

    def _collect_pytest_node_ids(self, test_files: list[Path]) -> tuple[list[str], str]:
        if not test_files:
            return [], "not_applicable"

        command = [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "--disable-warnings",
            "-p",
            "no:cacheprovider",
            "--rootdir",
            str(self.tests_path),
            str(self.tests_path),
        ]
        environment = os.environ.copy()
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        environment["NO_COLOR"] = "1"
        source_directory = Path(
            self.spec["repository_layout"]["source_directory"]
        )
        if source_directory == Path("."):
            import_root = self.repository_path
        elif source_directory.name == "src":
            import_root = self.source_path
        else:
            import_root = self.source_path.parent
        import_paths = [str(import_root)]
        if environment.get("PYTHONPATH"):
            import_paths.append(environment["PYTHONPATH"])
        environment["PYTHONPATH"] = os.pathsep.join(import_paths)

        try:
            result = subprocess.run(
                command,
                cwd=self.repository_path,
                capture_output=True,
                text=True,
                timeout=120,
                env=environment,
            )
        except subprocess.TimeoutExpired as error:
            stdout = error.stdout or ""
            stderr = error.stderr or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode(errors="replace")
            if isinstance(stderr, bytes):
                stderr = stderr.decode(errors="replace")
            detail = self._collection_output_detail(stdout, stderr)
            warning = "Pytest test collection exceeded the 120-second timeout."
            if detail:
                warning += f" Pytest output:\n{detail}"
            self.warnings.append(warning)
            return [], "timeout"
        except OSError as error:
            self.warnings.append(
                "Could not start pytest test collection: "
                f"{getattr(error, 'strerror', None) or type(error).__name__}."
            )
            return [], "unavailable"

        test_file_prefixes = {
            f"{path.relative_to(self.tests_path).as_posix()}::" for path in test_files
        }
        node_ids: list[str] = []
        for line in result.stdout.splitlines():
            candidate = line.strip()
            if any(candidate.startswith(prefix) for prefix in test_file_prefixes):
                node_ids.append(candidate)

        if result.returncode != 0:
            warning = f"Pytest collection exited with status {result.returncode}."
            detail = self._collection_output_detail(result.stdout, result.stderr)
            if detail:
                warning += f" Pytest output:\n{detail}"
            self.warnings.append(warning)
            return node_ids, "failed"

        if not node_ids:
            self.warnings.append("Pytest collection completed but found no test node IDs.")

        return node_ids, "completed"

    def analyze(self) -> dict[str, Any]:
        current_commit = self._verify_baseline()
        self.warnings = []

        source_files, modules = self._source_inventory()
        test_files = self._test_files()
        node_ids, collection_status = self._collect_pytest_node_ids(test_files)
        if test_files and collection_status != "completed":
            detail = self.warnings[-1] if self.warnings else collection_status
            raise RepositoryAnalysisError(
                f"Pytest test collection did not complete: {detail}"
            )
        if test_files and not node_ids:
            detail = self.warnings[-1] if self.warnings else "No test node IDs were found."
            raise RepositoryAnalysisError(
                f"Pytest test collection produced zero test node IDs: {detail}"
            )
        test_file_names = [
            _relative_path(path, self.repository_path) for path in test_files
        ]

        return {
            "repository_name": self.repository_path.name,
            "baseline_commit": current_commit,
            "source_inventory": {
                "root": _relative_path(self.source_path, self.repository_path),
                "files": source_files,
                "python_modules": modules,
            },
            "test_inventory": {
                "root": _relative_path(self.tests_path, self.repository_path),
                "files": test_file_names,
                "pytest_collection_status": collection_status,
                "pytest_test_node_ids": node_ids,
            },
            "summary": {
                "source_file_count": len(source_files),
                "python_module_count": len(modules),
                "class_count": sum(module["class_count"] for module in modules),
                "function_count": sum(
                    module["function_count"] for module in modules
                ),
                "test_file_count": len(test_file_names),
                "pytest_test_node_id_count": len(node_ids),
            },
            "analyzer_warnings": list(self.warnings),
        }

    def write_report(self, output_path: str | Path) -> dict[str, Any]:
        """Analyze the repository and save JSON to the requested output path."""
        report = self.analyze()
        target = Path(output_path).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Analyze a repository from a validated task specification."
    )
    parser.add_argument("--spec", required=True, type=Path, help="Task specification JSON.")
    parser.add_argument("--output", required=True, type=Path, help="Output report JSON path.")
    args = parser.parse_args(argv)

    try:
        spec_path = args.spec.expanduser().resolve()
        spec = load_and_validate_task_spec(spec_path)
        analyzer = RepositoryAnalyzer(spec, spec_base_dir=spec_path.parent)
        report = analyzer.write_report(args.output)
    except (TaskSpecValidationError, RepositoryAnalysisError, OSError) as error:
        print(f"Analysis failed: {error}", file=sys.stderr)
        return 1

    print(f"Analysis report written to {args.output}")
    print(json.dumps(report["summary"], indent=2))
    if report["analyzer_warnings"]:
        print(f"Warnings: {len(report['analyzer_warnings'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

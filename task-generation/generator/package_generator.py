"""Generate Harbor task packages from validated task specifications."""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any


_CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"
if str(_CONFIG_DIR) not in sys.path:
    sys.path.insert(0, str(_CONFIG_DIR))

from task_spec_validator import (  # noqa: E402
    TaskSpecValidationError,
    load_and_validate_task_spec,
)

_TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
_TASK_ID_PATTERN = re.compile(r"[a-z0-9][a-z0-9-]*\Z")
_RESERVED_TEST_FILES = {
    ".gitignore",
    "Dockerfile",
    "fail_to_pass.json",
    "pass_to_pass.json",
    "test.sh",
}


class PackageGenerationError(RuntimeError):
    """Raised when a Harbor task package cannot be generated safely."""


@dataclass(frozen=True)
class GenerationSummary:
    output_directory: Path
    generated_files: tuple[str, ...]
    dry_run: bool
    output_directory_exists: bool


class TaskPackageGenerator:
    """Generate an isolated Harbor task package from a task specification."""

    def __init__(
        self,
        specification_path: str | Path,
        *,
        output_directory: str | Path | None = None,
    ) -> None:
        self.specification_path = Path(specification_path).expanduser().resolve()
        try:
            self.spec = load_and_validate_task_spec(self.specification_path)
        except TaskSpecValidationError as error:
            raise PackageGenerationError(str(error)) from error

        self.spec_base_dir = self.specification_path.parent
        self.repository_path = self._resolve_spec_path(self.spec["repository_path"])
        if output_directory is None:
            self.output_directory = self._resolve_spec_path(
                self.spec["output_task_package_directory"]
            )
        else:
            output_override = Path(output_directory).expanduser()
            if not output_override.is_absolute():
                output_override = Path.cwd() / output_override
            self.output_directory = (
                output_override.parent.resolve() / output_override.name
            )
        self.repository_name = self.repository_path.name
        self.source_path = (
            self.repository_path / self.spec["repository_layout"]["source_directory"]
        ).resolve()
        self.repository_tests_path = (
            self.repository_path / self.spec["repository_layout"]["test_directory"]
        ).resolve()
        self._validate_task_id()
        self.solution_source, self.solution_package_root = self._find_solution_source()
        self.test_source_root, self.test_input_files = self._find_test_sources()

    def _resolve_spec_path(self, value: str) -> Path:
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = self.spec_base_dir / path
        return path.resolve()

    def _validate_task_id(self) -> None:
        task_id = self.spec["task_id"]
        if not _TASK_ID_PATTERN.fullmatch(task_id):
            raise PackageGenerationError(
                "task_id must be a lowercase Harbor slug containing only "
                "letters, digits, and hyphens."
            )
        if not self.repository_name or self.repository_name in {".", ".."}:
            raise PackageGenerationError("Could not derive a safe repository directory name.")

    def _run_git(self, *arguments: str, binary: bool = False) -> Any:
        try:
            result = subprocess.run(
                ["git", "-C", str(self.repository_path), *arguments],
                check=False,
                capture_output=True,
                text=not binary,
                timeout=60,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise PackageGenerationError(f"Could not run Git: {error}") from error

        if result.returncode != 0:
            detail = result.stderr.decode(errors="replace") if binary else result.stderr
            raise PackageGenerationError(
                "Git command failed: " + (detail.strip() or "unknown Git error")
            )
        return result.stdout

    def _verify_baseline(self) -> str:
        current = self._run_git("rev-parse", "HEAD").strip()
        expected = self.spec["baseline_git_commit"].lower()
        if current.lower() != expected:
            raise PackageGenerationError(
                "Repository HEAD does not match the specified baseline commit "
                f"(expected {expected}, found {current})."
            )
        return current

    def _find_solution_source(self) -> tuple[Path, Path]:
        location = self._resolve_spec_path(self.spec["reference_solution_location"])
        if not location.exists():
            raise PackageGenerationError(
                f"Reference solution does not exist: {self.spec['reference_solution_location']}"
            )

        if location.is_file():
            if location.name != "solve.sh":
                raise PackageGenerationError(
                    "A reference solution file must be named solve.sh, or reference "
                    "a solution directory containing solve.sh."
                )
            solution_dir = location.parent
        elif location.is_dir():
            if (location / "solve.sh").is_file():
                solution_dir = location
            elif (location / "solution" / "solve.sh").is_file():
                solution_dir = location / "solution"
            else:
                raise PackageGenerationError(
                    "Reference solution directory must contain solve.sh."
                )
        else:
            raise PackageGenerationError("Reference solution location must be a file or directory.")

        package_root = (
            solution_dir.parent if solution_dir.name == "solution" else solution_dir
        )
        return solution_dir, package_root

    @staticmethod
    def _selector_module_path(selector: str) -> PurePosixPath:
        if "::" not in selector:
            raise PackageGenerationError(
                f"Selector is not a fully qualified pytest node ID: {selector}"
            )
        module_name = selector.split("::", 1)[0].replace("\\", "/")
        module_path = PurePosixPath(module_name)
        if (
            module_path.is_absolute()
            or not module_path.parts
            or ".." in module_path.parts
            or module_path.suffix != ".py"
        ):
            raise PackageGenerationError(
                f"Selector must start with a relative Python test file: {selector}"
            )
        return module_path

    def _find_test_sources(self) -> tuple[Path, list[Path]]:
        selectors = (
            self.spec["feature_pytest_node_ids"]
            + self.spec["regression_pytest_node_ids"]
        )
        module_paths = {
            self._selector_module_path(selector) for selector in selectors
        }

        candidate_roots = [
            self.solution_package_root / "tests",
            self.repository_tests_path,
        ]
        seen_roots: set[Path] = set()
        for root in candidate_roots:
            root = root.resolve()
            if root in seen_roots or not root.is_dir():
                continue
            seen_roots.add(root)
            if all((root / Path(*module.parts)).is_file() for module in module_paths):
                input_files = self._test_files_to_copy(root)
                return root, input_files

        missing = sorted(module.as_posix() for module in module_paths)
        raise PackageGenerationError(
            "Could not locate test modules named by the selectors in the "
            "reference task's tests directory or repository test directory: "
            + ", ".join(missing)
        )

    def _test_files_to_copy(self, root: Path) -> list[Path]:
        files: list[Path] = []
        for path in sorted(root.rglob("*")):
            if not (path.is_file() or path.is_symlink()):
                continue
            relative = path.relative_to(root)
            if (
                relative.parts[0] == self.repository_name
                or "__pycache__" in relative.parts
                or path.suffix == ".pyc"
                or (
                    len(relative.parts) == 1
                    and relative.name in _RESERVED_TEST_FILES
                )
            ):
                continue
            files.append(path)
        return files

    def _git_tree_files(self, commit: str) -> list[str]:
        output = self._run_git(
            "ls-tree", "-r", "-z", "--name-only", commit, binary=True
        )
        return [
            value.decode("utf-8", errors="surrogateescape")
            for value in output.split(b"\0")
            if value
        ]

    def _plan_files(self, commit: str) -> tuple[str, ...]:
        paths = {
            ".gitignore",
            "README.md",
            "instruction.md",
            "task.toml",
            "fail_to_pass.json",
            "pass_to_pass.json",
            "environment/Dockerfile",
            "tests/Dockerfile",
            "tests/test.sh",
        }
        source_files = self._git_tree_files(commit)
        for source_file in source_files:
            paths.add(f"{self.repository_name}/{source_file}")
            paths.add(f"environment/{self.repository_name}/{source_file}")
            paths.add(f"tests/{self.repository_name}/{source_file}")
        for source_file in self.test_input_files:
            paths.add(f"tests/{source_file.relative_to(self.test_source_root).as_posix()}")
        if self.solution_source.is_file():
            paths.add("solution/solve.sh")
        else:
            for source_file in self.solution_source.rglob("*"):
                if source_file.is_file():
                    paths.add(
                        f"solution/{source_file.relative_to(self.solution_source).as_posix()}"
                    )
        return tuple(sorted(paths))

    @staticmethod
    def _safe_archive_target(root: Path, member_name: str) -> Path:
        archive_path = PurePosixPath(member_name)
        if (
            archive_path.is_absolute()
            or PureWindowsPath(member_name).drive
            or "\\" in member_name
            or ":" in member_name
            or ".." in archive_path.parts
        ):
            raise PackageGenerationError(
                f"Git archive contains an unsafe path: {member_name!r}"
            )

        target = root.joinpath(*archive_path.parts)
        try:
            target.resolve().relative_to(root.resolve())
        except ValueError as error:
            raise PackageGenerationError(
                f"Git archive path escapes the generated package: {member_name!r}"
            ) from error
        return target

    def _extract_baseline(self, destination: Path, archive_bytes: bytes) -> None:
        destination.mkdir(parents=True, exist_ok=True)
        root = destination.resolve()

        try:
            with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:") as archive:
                for member in archive:
                    target = self._safe_archive_target(root, member.name)
                    if member.isdir():
                        target.mkdir(parents=True, exist_ok=True)
                    elif member.isfile():
                        target.parent.mkdir(parents=True, exist_ok=True)
                        source = archive.extractfile(member)
                        if source is None:
                            raise PackageGenerationError(
                                f"Could not read Git archive file: {member.name}"
                            )
                        with source, target.open("wb") as output:
                            shutil.copyfileobj(source, output)
                        target.chmod(member.mode & 0o777)
                    elif member.issym():
                        link_name = member.linkname
                        if (
                            PurePosixPath(link_name).is_absolute()
                            or PureWindowsPath(link_name).drive
                            or "\\" in link_name
                        ):
                            raise PackageGenerationError(
                                f"Git archive contains an unsafe symlink: {member.name}"
                            )
                        link_target = (target.parent / link_name).resolve()
                        try:
                            link_target.relative_to(root)
                        except ValueError as error:
                            raise PackageGenerationError(
                                f"Git archive symlink escapes the package: {member.name}"
                            ) from error
                        target.parent.mkdir(parents=True, exist_ok=True)
                        os.symlink(
                            link_name,
                            target,
                            target_is_directory=link_target.is_dir(),
                        )
                    else:
                        raise PackageGenerationError(
                            f"Unsupported Git archive entry type: {member.name}"
                        )
        except tarfile.TarError as error:
            raise PackageGenerationError(f"Could not read Git archive: {error}") from error

    @staticmethod
    def _write_text(path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="\n") as output:
            output.write(content)

    @staticmethod
    def _render_template(name: str, replacements: dict[str, str]) -> str:
        template_path = _TEMPLATE_DIR / name
        content = template_path.read_text(encoding="utf-8")
        for key, value in replacements.items():
            content = content.replace(f"@@{key}@@", value)
        if re.search(r"@@[A-Z_]+@@", content):
            raise PackageGenerationError(f"Unresolved template placeholder in {name}.")
        return content

    def _render_package_files(self, package_root: Path) -> None:
        task_id = self.spec["task_id"]
        source_dir = PurePosixPath(
            self.spec["repository_layout"]["source_directory"]
        )
        import_root = (
            source_dir.as_posix()
            if source_dir.name == "src"
            else source_dir.parent.as_posix()
        )
        python_path = "/app" if import_root == "." else f"/app/{import_root}"
        selectors = (
            self.spec["feature_pytest_node_ids"]
            + self.spec["regression_pytest_node_ids"]
        )
        selector_arguments = []
        for selector in selectors:
            module_path = self._selector_module_path(selector)
            remainder = selector.split("::", 1)[1]
            selector_arguments.append(
                shlex.quote(f"/tests/{module_path.as_posix()}::{remainder}")
            )
        acceptance = "\n".join(
            f"- {criterion}" for criterion in self.spec["acceptance_criteria"]
        )
        replacements = {
            "TASK_ID": task_id,
            "TASK_NAME": self.spec["task_name"],
            "FEATURE_DESCRIPTION": self.spec["feature_description"],
            "ACCEPTANCE_CRITERIA": acceptance,
            "HARBOR_TASK_NAME": json.dumps(f"innodata/{task_id}"),
            "DESCRIPTION": json.dumps(self.spec["feature_description"]),
            "BASELINE_COMMIT": json.dumps(self.spec["baseline_git_commit"]),
            "REPOSITORY_COPY_SOURCE": json.dumps(f"{self.repository_name}/"),
            "SOURCE_IMPORT_PATH": json.dumps(python_path),
            "SOURCE_IMPORT_PATH_UNQUOTED": shlex.quote(python_path),
            "SELECTOR_ARGUMENTS": " ".join(selector_arguments),
        }

        templates = {
            "task.toml.tmpl": "task.toml",
            "instruction.md.tmpl": "instruction.md",
            "README.md.tmpl": "README.md",
            "environment.Dockerfile.tmpl": "environment/Dockerfile",
            "tests.Dockerfile.tmpl": "tests/Dockerfile",
            "test.sh.tmpl": "tests/test.sh",
            "package.gitignore.tmpl": ".gitignore",
        }
        for template_name, output_name in templates.items():
            content = self._render_template(template_name, replacements)
            self._write_text(package_root / output_name, content)

        self._write_text(
            package_root / "fail_to_pass.json",
            json.dumps(self.spec["feature_pytest_node_ids"], indent=2) + "\n",
        )
        self._write_text(
            package_root / "pass_to_pass.json",
            json.dumps(self.spec["regression_pytest_node_ids"], indent=2) + "\n",
        )
        (package_root / "tests" / "test.sh").chmod(0o755)

    def _copy_test_inputs(self, package_root: Path) -> None:
        destination = package_root / "tests"
        for source in self.test_input_files:
            relative = source.relative_to(self.test_source_root)
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)

    def _copy_solution(self, package_root: Path) -> None:
        destination = package_root / "solution"
        if self.solution_source.is_file():
            destination.mkdir(parents=True)
            source = self.solution_source
            with source.open("r", encoding="utf-8") as input_file:
                self._write_text(destination / "solve.sh", input_file.read())
        else:
            shutil.copytree(
                self.solution_source,
                destination,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )

        solve_script = destination / "solve.sh"
        if not solve_script.is_file():
            raise PackageGenerationError("Generated solution directory has no solve.sh.")
        solve_script.chmod(0o755)

    def generate(self, *, dry_run: bool = False) -> GenerationSummary:
        output_exists = (
            self.output_directory.exists() or self.output_directory.is_symlink()
        )
        if output_exists and not dry_run:
            raise PackageGenerationError(
                "Refusing to overwrite existing output directory: "
                f"{self.output_directory}"
            )

        try:
            self.output_directory.relative_to(self.repository_path)
        except ValueError:
            pass
        else:
            raise PackageGenerationError(
                "Output task package must be outside the configured source repository."
            )

        commit = self._verify_baseline()
        planned_files = self._plan_files(commit)
        if dry_run:
            return GenerationSummary(
                output_directory=self.output_directory,
                generated_files=planned_files,
                dry_run=True,
                output_directory_exists=output_exists,
            )

        parent = self.output_directory.parent
        temporary_parent = Path(
            tempfile.mkdtemp(
                prefix=f".{self.output_directory.name}.tmp-",
                dir=parent,
            )
        )
        staging = temporary_parent / "package"
        try:
            staging.mkdir()
            archive_bytes = self._run_git(
                "archive", "--format=tar", commit, binary=True
            )
            self._extract_baseline(staging / self.repository_name, archive_bytes)
            self._extract_baseline(
                staging / "environment" / self.repository_name, archive_bytes
            )
            self._extract_baseline(
                staging / "tests" / self.repository_name, archive_bytes
            )
            self._copy_test_inputs(staging)
            self._copy_solution(staging)
            self._render_package_files(staging)

            if self.output_directory.exists():
                raise PackageGenerationError(
                    "Refusing to overwrite output directory created during generation."
                )
            os.rename(staging, self.output_directory)
        finally:
            shutil.rmtree(temporary_parent, ignore_errors=True)

        generated_files = tuple(
            sorted(
                path.relative_to(self.output_directory).as_posix()
                for path in self.output_directory.rglob("*")
                if path.is_file() or path.is_symlink()
            )
        )
        return GenerationSummary(
            output_directory=self.output_directory,
            generated_files=generated_files,
            dry_run=False,
            output_directory_exists=False,
        )


def generate_task_package(
    specification_path: str | Path,
    *,
    dry_run: bool = False,
    output_directory: str | Path | None = None,
) -> GenerationSummary:
    """Validate a specification and generate or preview its Harbor package."""
    try:
        generator = TaskPackageGenerator(
            specification_path, output_directory=output_directory
        )
        return generator.generate(dry_run=dry_run)
    except PackageGenerationError:
        raise
    except OSError as error:
        raise PackageGenerationError(f"Package generation failed: {error}") from error


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate a Harbor task package from a validated task specification."
    )
    parser.add_argument("--spec", required=True, type=Path, help="Task specification JSON.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview package paths and summary without writing files.",
    )
    args = parser.parse_args(argv)

    try:
        generator = TaskPackageGenerator(args.spec)
        summary = generator.generate(dry_run=args.dry_run)
    except (PackageGenerationError, OSError) as error:
        print(f"Generation failed: {error}", file=sys.stderr)
        return 1

    action = "Would generate" if summary.dry_run else "Generated"
    print(
        f"{action} task {generator.spec['task_id']} at "
        f"{generator.spec['output_task_package_directory']}"
    )
    print(f"Files: {len(summary.generated_files)}")
    for path in summary.generated_files[:15]:
        print(f"  {path}")
    if len(summary.generated_files) > 15:
        print(f"  ... and {len(summary.generated_files) - 15} more")
    if summary.dry_run:
        print("Dry run complete; no files were written.")
        if summary.output_directory_exists:
            print("Note: the output directory exists; actual generation will refuse to overwrite it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

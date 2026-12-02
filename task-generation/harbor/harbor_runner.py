"""Run Harbor NOP and Oracle sequentially without reusing artifact directories."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Sequence


_VERSION_PATTERN = re.compile(
    r"(?<![\w.])v?(\d+\.\d+\.\d+(?:[-+][\w.-]+)?)(?![\w.])",
    re.IGNORECASE,
)
_ANSI_ESCAPE_PATTERN = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


@dataclass(frozen=True)
class HarborVersion:
    version: str | None
    return_code: int | None
    stdout_path: str
    stderr_path: str
    error: str | None = None


@dataclass(frozen=True)
class HarborAgentRun:
    agent: str
    status: str
    return_code: int | None
    output_directory: str
    stdout_path: str
    stderr_path: str
    command_path: str
    error: str | None = None


@dataclass(frozen=True)
class HarborPairRun:
    version: HarborVersion
    runs: tuple[HarborAgentRun, ...]
    errors: tuple[str, ...]


def _write_new(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(text)


def _output_text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode(errors="replace")
    return value


class HarborRunner:
    """Execute a single NOP/Oracle pair using an installed Harbor CLI."""

    def __init__(
        self,
        command_prefix: Sequence[str] = ("harbor",),
        *,
        trials: int = 1,
        timeout_seconds: int = 3600,
        expected_version_prefix: str = "0.25.",
    ) -> None:
        if not command_prefix or any(not part for part in command_prefix):
            raise ValueError("command_prefix must contain a non-empty executable.")
        if trials != 1:
            raise ValueError("This validation engine verifies exactly one Harbor trial.")
        if timeout_seconds < 1:
            raise ValueError("timeout_seconds must be at least one.")
        self.command_prefix = tuple(command_prefix)
        self.trials = trials
        self.timeout_seconds = timeout_seconds
        self.expected_version_prefix = expected_version_prefix

    @staticmethod
    def _relative(path: Path, root: Path) -> str:
        return path.resolve().relative_to(root.resolve()).as_posix()

    def _detect_version(self, root: Path) -> HarborVersion:
        stdout_path = root / "version.stdout.log"
        stderr_path = root / "version.stderr.log"
        try:
            completed = subprocess.run(
                [*self.command_prefix, "--version"],
                capture_output=True,
                text=True,
                timeout=min(60, self.timeout_seconds),
                check=False,
            )
            stdout = completed.stdout
            stderr = completed.stderr
            return_code = completed.returncode
            version_output = _ANSI_ESCAPE_PATTERN.sub("", stdout + "\n" + stderr)
            match = _VERSION_PATTERN.search(version_output)
            version = match.group(1) if match else None
            error = None
            if return_code != 0:
                error = f"Harbor --version exited with status {return_code}."
            elif version is None:
                error = "Could not parse a version from Harbor --version output."
        except (OSError, subprocess.TimeoutExpired) as exception:
            stdout = _output_text(
                exception.stdout if isinstance(exception, subprocess.TimeoutExpired) else ""
            )
            stderr = _output_text(
                exception.stderr if isinstance(exception, subprocess.TimeoutExpired) else ""
            )
            return_code = None
            version = None
            error = f"Could not detect Harbor version: {exception}"

        _write_new(stdout_path, stdout)
        _write_new(stderr_path, stderr)
        return HarborVersion(
            version=version,
            return_code=return_code,
            stdout_path=self._relative(stdout_path, root),
            stderr_path=self._relative(stderr_path, root),
            error=error,
        )

    def _run_agent(
        self, task_directory: Path, root: Path, agent: str
    ) -> HarborAgentRun:
        output_dir = root / agent
        stdout_path = root / f"{agent}.stdout.log"
        stderr_path = root / f"{agent}.stderr.log"
        command_path = root / f"{agent}.command.json"
        if output_dir.exists() or output_dir.is_symlink():
            raise FileExistsError(
                f"Refusing to reuse Harbor output directory: {output_dir}"
            )

        command = [
            *self.command_prefix,
            "run",
            "-p",
            str(task_directory.resolve()),
            "-a",
            agent,
            "-k",
            str(self.trials),
            "-o",
            str(output_dir.resolve()),
            "--no-delete",
            "-y",
        ]
        status = "completed"
        error = None
        return_code: int | None = None
        try:
            completed = subprocess.run(
                command,
                cwd=task_directory.parent,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
                check=False,
            )
            stdout = completed.stdout
            stderr = completed.stderr
            return_code = completed.returncode
            if return_code != 0:
                error = f"Harbor {agent} exited with status {return_code}."
        except subprocess.TimeoutExpired as exception:
            stdout = _output_text(exception.stdout)
            stderr = _output_text(exception.stderr)
            status = "timeout"
            error = f"Harbor {agent} exceeded its {self.timeout_seconds}-second timeout."
        except OSError as exception:
            stdout = ""
            stderr = str(exception)
            status = "failed_to_start"
            error = f"Could not start Harbor {agent}: {exception}"

        _write_new(stdout_path, stdout)
        _write_new(stderr_path, stderr)
        _write_new(
            command_path,
            json.dumps(
                {
                    "command": command,
                    "working_directory": str(task_directory.parent.resolve()),
                    "return_code": return_code,
                    "status": status,
                    "error": error,
                },
                indent=2,
            )
            + "\n",
        )
        return HarborAgentRun(
            agent=agent,
            status=status,
            return_code=return_code,
            output_directory=self._relative(output_dir, root),
            stdout_path=self._relative(stdout_path, root),
            stderr_path=self._relative(stderr_path, root),
            command_path=self._relative(command_path, root),
            error=error,
        )

    def run_pair(
        self, task_directory: str | Path, artifact_directory: str | Path
    ) -> HarborPairRun:
        task_dir = Path(task_directory).expanduser().resolve()
        if not task_dir.is_dir():
            raise FileNotFoundError(f"Harbor task directory does not exist: {task_dir}")
        root = Path(artifact_directory).expanduser().resolve()
        if root.exists() or root.is_symlink():
            raise FileExistsError(
                f"Refusing to reuse Harbor artifact directory: {root}"
            )
        root.mkdir(parents=True, exist_ok=False)

        version = self._detect_version(root)
        errors: list[str] = []
        if version.error:
            errors.append(version.error)
        if version.version and not version.version.startswith(
            self.expected_version_prefix
        ):
            errors.append(
                f"Harbor version {version.version} does not match the supported "
                f"{self.expected_version_prefix.rstrip('.')} series."
            )

        runs: list[HarborAgentRun] = []
        for agent in ("nop", "oracle"):
            if agent == "oracle" and runs and runs[0].status != "completed":
                errors.append("Oracle was not run because the NOP process did not complete.")
                break
            run = self._run_agent(task_dir, root, agent)
            runs.append(run)
            if run.error:
                errors.append(run.error)

        return HarborPairRun(version=version, runs=tuple(runs), errors=tuple(errors))


def harbor_pair_to_dict(pair: HarborPairRun) -> dict[str, object]:
    """Convert immutable runner records into report-friendly JSON data."""
    return {
        "version": asdict(pair.version),
        "runs": [asdict(run) for run in pair.runs],
        "errors": list(pair.errors),
    }

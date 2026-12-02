from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "harbor"))

from harbor_runner import HarborRunner


@pytest.mark.parametrize(
    "version_output",
    ["0.25.0\n", "\x1b[32m0.25.0\x1b[0m\n"],
)
def test_runner_detects_harbor_025_from_mocked_version_output(
    tmp_path, monkeypatch, version_output
):
    artifact_directory = tmp_path / "run"
    artifact_directory.mkdir()
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(
            command, 0, stdout=version_output, stderr=""
        )

    monkeypatch.setattr("harbor_runner.subprocess.run", fake_run)

    version = HarborRunner()._detect_version(artifact_directory)

    assert version.version == "0.25.0"
    assert version.return_code == 0
    assert version.error is None
    assert calls[0][0] == ["harbor", "--version"]
    assert calls[0][1]["capture_output"] is True
    assert calls[0][1]["text"] is True


def _fake_harbor(path: Path) -> Path:
    script = path / "fake_harbor.py"
    script.write_text(
        "import json, pathlib, sys\n"
        "order_path = pathlib.Path(sys.argv[1])\n"
        "args = sys.argv[2:]\n"
        "if args == ['--version']:\n"
        "    print('0.25.0')\n"
        "elif args and args[0] == 'run':\n"
        "    agent = args[args.index('-a') + 1]\n"
        "    output = pathlib.Path(args[args.index('-o') + 1])\n"
        "    output.mkdir(parents=True)\n"
        "    previous = order_path.read_text() if order_path.exists() else ''\n"
        "    order_path.write_text(previous + agent + '\\n')\n"
        "else:\n"
        "    raise SystemExit(2)\n",
        encoding="utf-8",
    )
    return script


def test_runner_detects_version_runs_nop_before_oracle_and_preserves_flags(tmp_path):
    task = tmp_path / "task"
    task.mkdir()
    order_file = tmp_path / "agent-order.txt"
    script = _fake_harbor(tmp_path)
    runner = HarborRunner(
        [sys.executable, str(script), str(order_file)],
        timeout_seconds=30,
    )

    pair = runner.run_pair(task, tmp_path / "run")

    assert pair.version.version == "0.25.0"
    assert [run.agent for run in pair.runs] == ["nop", "oracle"]
    assert order_file.read_text(encoding="utf-8").splitlines() == ["nop", "oracle"]
    assert not pair.errors
    for agent in ("nop", "oracle"):
        command = json.loads(
            (tmp_path / "run" / f"{agent}.command.json").read_text(encoding="utf-8")
        )["command"]
        assert command[-2:] == ["--no-delete", "-y"]
        assert command[command.index("-k") + 1] == "1"


def test_runner_refuses_to_reuse_an_existing_artifact_directory(tmp_path):
    task = tmp_path / "task"
    task.mkdir()
    existing = tmp_path / "previous-run"
    existing.mkdir()
    runner = HarborRunner([sys.executable, str(_fake_harbor(tmp_path)), str(tmp_path / "order")])

    with pytest.raises(FileExistsError, match="Refusing to reuse"):
        runner.run_pair(task, existing)


def test_runner_skips_oracle_when_nop_does_not_complete(tmp_path):
    task = tmp_path / "task"
    task.mkdir()
    order_file = tmp_path / "agent-order.txt"
    script = tmp_path / "slow_harbor.py"
    script.write_text(
        "import pathlib, sys, time\n"
        "order_path = pathlib.Path(sys.argv[1])\n"
        "args = sys.argv[2:]\n"
        "if args == ['--version']:\n"
        "    print('0.25.0')\n"
        "else:\n"
        "    agent = args[args.index('-a') + 1]\n"
        "    order_path.write_text(agent)\n"
        "    time.sleep(3)\n",
        encoding="utf-8",
    )
    runner = HarborRunner(
        [sys.executable, str(script), str(order_file)],
        timeout_seconds=1,
    )

    pair = runner.run_pair(task, tmp_path / "timeout-run")

    assert [run.agent for run in pair.runs] == ["nop"]
    assert pair.runs[0].status == "timeout"
    assert order_file.read_text(encoding="utf-8") == "nop"
    assert any("Oracle was not run" in message for message in pair.errors)

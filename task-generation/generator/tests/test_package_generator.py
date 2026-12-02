import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest


GENERATOR_DIR = Path(__file__).resolve().parents[1]
CONFIG_DIR = GENERATOR_DIR.parent / "config"
WORKSPACE_ROOT = GENERATOR_DIR.parents[1]
sys.path.insert(0, str(GENERATOR_DIR))
sys.path.insert(0, str(CONFIG_DIR))

from package_generator import (  # noqa: E402
    PackageGenerationError,
    generate_task_package,
)


def _git(repository: Path, *args: str, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(
        ["git", "-C", str(repository), *args],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    return result.stdout.strip()


def _fixture_spec(tmp_path: Path) -> tuple[Path, str]:
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    repository = tmp_path / "fixture-repo"
    (repository / "src" / "fixture").mkdir(parents=True)
    (repository / "tests").mkdir()
    (repository / "src" / "fixture" / "__init__.py").write_text(
        "VALUE = 1\n", encoding="utf-8"
    )
    (repository / "pyproject.toml").write_text(
        "[build-system]\nrequires = [\"setuptools\"]\nbuild-backend = \"setuptools.build_meta\"\n"
        "[project]\nname = \"fixture-repo\"\nversion = \"0.1.0\"\n",
        encoding="utf-8",
    )

    _git(repository, "init", "-q")
    _git(repository, "add", ".")
    commit_env = os.environ.copy()
    commit_env.update(
        {
            "GIT_AUTHOR_NAME": "Generator Test",
            "GIT_AUTHOR_EMAIL": "generator@example.invalid",
            "GIT_COMMITTER_NAME": "Generator Test",
            "GIT_COMMITTER_EMAIL": "generator@example.invalid",
        }
    )
    _git(repository, "commit", "-q", "-m", "fixture baseline", env=commit_env)
    baseline = _git(repository, "rev-parse", "HEAD")

    reference_task = tmp_path / "reference-task"
    (reference_task / "solution").mkdir(parents=True)
    (reference_task / "tests").mkdir()
    (reference_task / "solution" / "solve.sh").write_text(
        "#!/bin/bash\nset -e\necho reference\n", encoding="utf-8"
    )
    test_source = (
        "def test_feature_behavior():\n"
        "    assert True\n\n"
        "def test_regression_behavior():\n"
        "    assert True\n"
    )
    (reference_task / "tests" / "test_outputs.py").write_text(
        test_source, encoding="utf-8"
    )

    output_parent = tmp_path / "generated"
    output_parent.mkdir()
    spec_path = config_dir / "task-spec.json"
    spec = {
        "task_id": "fixture-task",
        "task_name": "Fixture Feature",
        "repository_path": "../fixture-repo",
        "repository_layout": {
            "source_directory": "src/fixture",
            "test_directory": "tests",
        },
        "baseline_git_commit": baseline,
        "feature_description": "Add the fixture behavior.",
        "acceptance_criteria": ["The feature behavior is available."],
        "feature_pytest_node_ids": [
            "test_outputs.py::test_feature_behavior"
        ],
        "regression_pytest_node_ids": [
            "test_outputs.py::test_regression_behavior"
        ],
        "reference_solution_location": "../reference-task/solution/solve.sh",
        "output_task_package_directory": "../generated/fixture-task",
    }
    spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    return spec_path, baseline


def test_generates_harbor_package_matching_validated_task_structure(tmp_path):
    spec_path, baseline = _fixture_spec(tmp_path)
    existing_click_task = (
        WORKSPACE_ROOT / "generated_tasks" / "click-option-groups"
    )

    summary = generate_task_package(spec_path)

    output = tmp_path / "generated" / "fixture-task"
    expected_files = {
        "instruction.md",
        "task.toml",
        "README.md",
        ".gitignore",
        "fail_to_pass.json",
        "pass_to_pass.json",
        "environment/Dockerfile",
        "environment/fixture-repo/src/fixture/__init__.py",
        "tests/Dockerfile",
        "tests/test.sh",
        "tests/test_outputs.py",
        "tests/fixture-repo/src/fixture/__init__.py",
        "solution/solve.sh",
        "fixture-repo/src/fixture/__init__.py",
    }
    generated_files = set(summary.generated_files)

    assert not summary.dry_run
    assert expected_files <= generated_files
    assert summary.output_directory == output.resolve()
    assert {
        "instruction.md",
        "task.toml",
        "environment/Dockerfile",
        "tests/Dockerfile",
        "tests/test.sh",
        "fail_to_pass.json",
        "pass_to_pass.json",
        "solution/solve.sh",
    } <= {
        path.relative_to(existing_click_task).as_posix()
        for path in existing_click_task.rglob("*")
        if path.is_file()
    }

    metadata = tomllib.loads((output / "task.toml").read_text(encoding="utf-8"))
    reference_metadata = tomllib.loads(
        (existing_click_task / "task.toml").read_text(encoding="utf-8")
    )
    assert metadata["schema_version"] == "1.4"
    assert metadata["task"]["name"] == "innodata/fixture-task"
    assert metadata["metadata"]["baseline_commit"] == baseline
    assert metadata.keys() == reference_metadata.keys()
    for section in ("task", "metadata", "verifier", "agent", "environment", "solution"):
        assert metadata[section].keys() == reference_metadata[section].keys()
    assert (output / "fail_to_pass.json").read_text(encoding="utf-8") == (
        '[\n  "test_outputs.py::test_feature_behavior"\n]\n'
    )
    assert json.loads((output / "pass_to_pass.json").read_text(encoding="utf-8")) == [
        "test_outputs.py::test_regression_behavior"
    ]
    source_copies = [
        output / "fixture-repo",
        output / "environment" / "fixture-repo",
        output / "tests" / "fixture-repo",
    ]
    source_contents = [
        (copy / "src" / "fixture" / "__init__.py").read_bytes()
        for copy in source_copies
    ]
    assert source_contents[0] == source_contents[1] == source_contents[2]
    assert (
        source_copies[0] / "src" / "fixture" / "__init__.py"
    ).read_text(encoding="utf-8") == "VALUE = 1\n"
    assert (output / "tests" / "test_outputs.py").read_text(encoding="utf-8").count(
        "def test_"
    ) == 2
    assert (output / "solution" / "solve.sh").read_text(encoding="utf-8").startswith(
        "#!/bin/bash"
    )
    test_script = (output / "tests" / "test.sh").read_text(encoding="utf-8")
    assert "/tests/test_outputs.py::test_feature_behavior" in test_script
    assert "/tests/test_outputs.py::test_regression_behavior" in test_script
    assert str(tmp_path) not in test_script
    environment_dockerfile = (output / "environment" / "Dockerfile").read_text(
        encoding="utf-8"
    )
    verifier_dockerfile = (output / "tests" / "Dockerfile").read_text(
        encoding="utf-8"
    )
    assert 'COPY ["fixture-repo/", "/app/"]' in environment_dockerfile
    assert 'COPY ["fixture-repo/", "/app/"]' in verifier_dockerfile
    assert "pytest-json-ctrf==0.3.5" in verifier_dockerfile
    assert str(tmp_path) not in environment_dockerfile + verifier_dockerfile


def test_dry_run_lists_files_without_creating_output(tmp_path):
    spec_path, _ = _fixture_spec(tmp_path)
    output = tmp_path / "generated" / "fixture-task"

    summary = generate_task_package(spec_path, dry_run=True)

    assert summary.dry_run
    assert not summary.output_directory_exists
    assert not output.exists()
    assert "task.toml" in summary.generated_files
    assert "tests/test_outputs.py" in summary.generated_files
    assert "environment/fixture-repo/src/fixture/__init__.py" in summary.generated_files


def test_existing_output_directory_is_not_overwritten(tmp_path):
    spec_path, _ = _fixture_spec(tmp_path)
    output = tmp_path / "generated" / "fixture-task"
    output.mkdir()
    marker = output / "keep.txt"
    marker.write_text("preserve", encoding="utf-8")

    with pytest.raises(PackageGenerationError, match="Refusing to overwrite"):
        generate_task_package(spec_path)

    assert marker.read_text(encoding="utf-8") == "preserve"


def test_dry_run_previews_existing_output_without_modifying_it(tmp_path):
    spec_path, _ = _fixture_spec(tmp_path)
    output = tmp_path / "generated" / "fixture-task"
    output.mkdir()
    marker = output / "keep.txt"
    marker.write_text("preserve", encoding="utf-8")

    summary = generate_task_package(spec_path, dry_run=True)

    assert summary.output_directory_exists
    assert "task.toml" in summary.generated_files
    assert marker.read_text(encoding="utf-8") == "preserve"


def test_invalid_specification_is_rejected(tmp_path):
    spec_path, _ = _fixture_spec(tmp_path)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    del spec["task_name"]
    spec_path.write_text(json.dumps(spec), encoding="utf-8")

    with pytest.raises(PackageGenerationError, match="task_name"):
        generate_task_package(spec_path)


def test_missing_reference_solution_is_rejected(tmp_path):
    spec_path, _ = _fixture_spec(tmp_path)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    spec["reference_solution_location"] = "../reference-task/solution/missing.sh"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")

    with pytest.raises(PackageGenerationError, match="reference_solution_location"):
        generate_task_package(spec_path)


def test_generator_does_not_change_source_repository_head(tmp_path):
    spec_path, baseline = _fixture_spec(tmp_path)

    generate_task_package(spec_path, dry_run=True)

    assert _git(tmp_path / "fixture-repo", "rev-parse", "HEAD") == baseline


def test_generator_rejects_mismatched_repository_head(tmp_path):
    spec_path, baseline = _fixture_spec(tmp_path)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    spec["baseline_git_commit"] = "0" * 40
    if spec["baseline_git_commit"] == baseline:
        spec["baseline_git_commit"] = "1" * 40
    spec_path.write_text(json.dumps(spec), encoding="utf-8")

    with pytest.raises(PackageGenerationError, match="does not match"):
        generate_task_package(spec_path, dry_run=True)

    assert not (tmp_path / "generated" / "fixture-task").exists()


def test_output_directory_must_be_outside_source_repository(tmp_path):
    spec_path, _ = _fixture_spec(tmp_path)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    spec["output_task_package_directory"] = "../fixture-repo/generated-task"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")

    with pytest.raises(PackageGenerationError, match="outside the configured source"):
        generate_task_package(spec_path, dry_run=True)

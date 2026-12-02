# Innodata Coding Task Factory

This directory contains the reusable task-factory implementation. The CLI
connects the specification validator, repository analyzer, Harbor package
generator, selector and baseline checks, Harbor NOP/Oracle runner, and report
writer. See the [workspace overview](../README.md) for accepted task results
and the current end-to-end status.

## Verified environment

The inspected environment is:

- Windows workspace mounted into WSL2 Ubuntu at
  `/mnt/c/Users/<Windows-user>/Desktop/INNODATA AI HACKATHON`.
- Existing WSL virtual environment at
  `$HOME/innodata-hackathon/harbor-env`.
- Python `3.14.4`, pytest `9.2.0`, Harbor `0.25.0`.
- Git available in Ubuntu.
- Docker Desktop reachable from WSL; the inspected Docker client and server
  reported `29.10.1`.

The existing virtual environment is outside the workspace and is not included
in this project. A fresh user must create and populate their own environment.

## Open Ubuntu and activate the environment

From Windows PowerShell, open the Ubuntu WSL2 distribution:

```powershell
wsl -d Ubuntu
```

In the Ubuntu shell, enter the Windows profile directory when prompted:

```bash
read -r -p "Windows profile folder name: " WIN_USER
WORKSPACE="/mnt/c/Users/$WIN_USER/Desktop/INNODATA AI HACKATHON"
cd "$WORKSPACE"
source "$HOME/innodata-hackathon/harbor-env/bin/activate"
```

Confirm that the expected tools are available in the same environment:

```bash
python --version
python -m pytest --version
harbor --version
git --version
```

The current environment reports Python `3.14.4`, pytest `9.2.0`, Git `2.53.0`,
and Harbor `0.25.0`. The analyzer invokes pytest with the active interpreter
(`sys.executable -m pytest`), so activating the environment before running the
CLI is important.

### Fresh environment

There is no factory `requirements.txt`, `pyproject.toml`, or lock file in this
workspace. The factory uses the Python standard library plus host-side pytest;
Harbor is a separately installed CLI. For a fresh WSL environment, create a
virtual environment, install the observed Harbor distribution version and
pytest, then verify the CLI:

```bash
python3 -m venv "$HOME/harbor-env"
source "$HOME/harbor-env/bin/activate"
python -m pip install pytest "harbor==0.25.0"
python --version
python -m pytest --version
harbor --version
```

This is not a project lock file: it installs the versions needed for the
documented factory workflow, but the host pytest version is not pinned by the
workspace. Generated Harbor containers use their own template-pinned
dependencies: Python 3.12, `pytest==8.4.1`, and
`pytest-json-ctrf==0.3.5`.

## Docker Desktop and WSL

Start Docker Desktop on Windows and enable WSL integration for the Ubuntu
distribution. From Ubuntu, verify that both the Docker client and server are
reachable:

```bash
docker --version
docker info
```

The inspected Ubuntu environment successfully queried the Docker server.
Harbor builds Docker-based task environments, so Docker Desktop must be running
for Harbor validation.

## Oracle credentials

`HarborRunner` launches `harbor run` without replacing the process environment,
so Harbor inherits the WSL shell environment. The factory code does **not**
define or read a provider-specific Oracle API-key variable, and no credential
variable name can be stated accurately from this repository. Configure the
secret required by the model provider selected in the Harbor installation,
following that provider's instructions. Do not put credential values in a
task specification, task package, README, or validation report.

The only named environment variable in the factory's test code is
`TASK_FACTORY_PYTEST_RESULT`; it transports structured pytest results and is
not an Oracle credential.

## Validate the example specification

The example spec is
[`config/click-option-groups.json`](config/click-option-groups.json). Its
repository path resolves to `../../click` relative to the spec file, and it
pins Click to `08b803cf32ceb2ae6a772c62d5da42757a897d44`.

Validate the specification without running Harbor:

```bash
python task-generation/config/task_spec_validator.py \
  task-generation/config/click-option-groups.json
```

The configured repository must be a Git working tree at the exact baseline.
The analyzer and generator verify `HEAD` and do not switch branches or modify
the checkout.

## CLI commands

Run the CLI from the workspace root after activating the environment. The
actual help output is available with:

```bash
python task-generation/cli.py --help
python task-generation/cli.py analyze --help
python task-generation/cli.py generate --help
python task-generation/cli.py validate --help
python task-generation/cli.py all --help
```

All commands require a specification path and a new `--output-dir`. Existing
output directories are refused; choose a different run ID for each attempt.
The output directory must also be outside the configured source repository.
For the Click example, the following commands put outputs under the WSL user's
home directory rather than the source checkout:

```bash
SPEC="task-generation/config/click-option-groups.json"
RUN_ID="$(date -u +%Y%m%dT%H%M%SZ)"
RUNS="$HOME/innodata-task-runs"
```

### Analyze

Validates the spec and analyzes the configured repository. It inventories
source files and declarations, test files, and pytest node IDs; the report
includes the pinned commit and analyzer warnings.

```bash
python task-generation/cli.py analyze \
  --spec "$SPEC" \
  --output-dir "$RUNS/analyze-$RUN_ID"
```

### Generate

Creates a Harbor package under `<output-dir>/task-package`. The CLI supplies
this destination, so the example's existing `generated_tasks/click-option-groups`
package is not overwritten.

```bash
python task-generation/cli.py generate \
  --spec "$SPEC" \
  --output-dir "$RUNS/generate-$RUN_ID"
```

### Validate

Checks selectors and baseline behavior, then runs Harbor NOP and Oracle. The
CLI's `validate` command requires `--run-harbor` as explicit authorization.
Without a package override, it validates the existing package configured in
the specification and writes evidence under a new output directory; it does
not regenerate that package.

```bash
python task-generation/cli.py validate \
  --spec "$SPEC" \
  --output-dir "$RUNS/validate-$RUN_ID" \
  --run-harbor
```

### Full workflow

`all` analyzes, generates a new package inside its output directory, and
validates that generated package. It stops if an earlier stage fails. Harbor
execution requires `--run-harbor`.

```bash
python task-generation/cli.py all \
  --spec "$SPEC" \
  --output-dir "$RUNS/all-$RUN_ID" \
  --run-harbor
```

`analyze`, `generate`, and `all` support `--dry-run`. Dry runs do not create
output files; `all --dry-run` previews analysis and generation and skips
validation. `validate` has no dry-run option.

**Full-workflow verification:** `all --run-harbor` completed successfully on
2026-12-02 with Harbor `0.25.0` and the pinned Click baseline. Analysis
collected 2,653 pytest node IDs, generation produced 548 files, NOP returned
reward `0.0` (four expected feature failures and one regression pass), and
Oracle returned reward `1.0` (all five tests passed); both runs had zero
exceptions. The [execution summary](../integration-runs/click-option-groups-final-e2e-retry1-20261202/EXECUTION_SUMMARY.md)
and [final validation report](../integration-runs/click-option-groups-final-e2e-retry1-20261202/validation/click-option-groups__20261202T170159Z__5ab9ed16/REPORT.md)
contain the evidence. An earlier attempt encountered a transient Docker Hub
token timeout during Oracle image setup; the successful retry used a fresh
output directory.

## Reports and evidence

Once a non-dry command has created its output directory, it writes
`execution-summary.json` and `EXECUTION_SUMMARY.md` there. Analysis also writes
`analysis-report.json`; generation writes `task-package/`; validation writes a
unique validation run with JSON and Markdown reports plus baseline and Harbor
artifacts.

The latest accepted reports for the five existing tasks are linked from the
[workspace README](../README.md). For task-level validation, review the
sanitized report, the verifier's `ctrf.json`, and `test-stdout.txt`. NOP should
have reward `0.0`, expected feature failures, and regression passes; Oracle
should have reward `1.0` and all selected tests passing. The root
[`.gitignore`](../.gitignore) excludes raw Harbor metadata and logs that may
contain local paths while leaving reports and verifier test evidence
unignored.

## Factory unit tests

With pytest installed in the active environment, run the documented suite from
the workspace root:

```bash
python -m pytest \
  task-generation/config/tests \
  task-generation/analyzer/tests \
  task-generation/generator/tests \
  task-generation/testing/tests \
  task-generation/harbor/tests \
  task-generation/tests
```

## Current assumptions and future work

- The example spec is Click-specific; new repositories need their own valid
  spec, real selectors, and reference solution.
- Generated containers currently assume Python 3.12 and that the source
  project supports `pip install -e /app`. Project-specific build dependencies
  are not configurable through the current spec.
- Host-side dependencies are not locked in a factory requirements file.
- Oracle provider credentials are configured outside this project as described
  above; the factory does not identify a provider-specific variable.

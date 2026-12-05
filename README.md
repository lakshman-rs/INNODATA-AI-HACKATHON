# Innodata Frontier AI Hackathon 2026 — Coding Task Factory

## Track 1: Automated Coding Task Generation and Validation

This feature branch extends the Coding Task Factory with an automated
batch pipeline for generating, checking, and validating five distinct
Click feature-development tasks.

### Five Track 1 tasks

| Task | Feature |
|---|---|
| click-command-aliases | Aliases for Click Group subcommands |
| click-choice-aliases | Aliases for Click Choice values |
| click-structured-error-output | Configurable structured error formatting |
| click-clirunner-result-helpers | Clean output and JSON helpers for CLI Runner |
| click-path-extensions | File extension validation for Click paths |

### Batch pipeline capabilities

- Discovers and processes multiple JSON task specifications.
- Validates task specifications and unique task IDs.
- Performs quality scoring and duplicate detection.
- Runs preflight checks before generation.
- Generates task packages in isolated output directories.
- Runs baseline validation and optional Harbor execution.
- Produces JSON and Markdown batch summaries.
- Protects source repositories and existing output directories.
- Returns meaningful failure statuses and exit codes.

### Validation evidence

- Factory unit tests: 97 passed.
- Five Track 1 tasks included in batch validation.
- Hosted Harbor validation: [Run #47180055808](https://github.com/lakshman-rs/INNODATA-AI-HACKATHON/actions/runs/47180055808).
- NOP reward: 0.0 for all five tasks.
- Oracle reward: 1.0 for all five tasks.
- Harbor exceptions: 0 in the recorded run.

### Track 1 documentation

- [Final Report](docs/TRACK1_FINAL_REPORT.md)
- [Architecture](docs/TRACK1_ARCHITECTURE.md)
- [Validation Evidence](docs/TRACK1_VALIDATION_EVIDENCE.md)
- [Demo Script](docs/TRACK1_DEMO_SCRIPT.md)

The original Coding Task Factory documentation and its earlier five
generated tasks are retained below.

---


This workspace develops feature-oriented coding tasks for Harbor from a pinned
upstream repository. The task factory is intended to make task specifications,
repository analysis, package generation, baseline checks, and Harbor
verification repeatable without changing the source checkout.

The selected upstream project is [`pallets/click`](click/), pinned at
`08b803cf32ceb2ae6a772c62d5da42757a897d44`. The five generated Click tasks
and their latest accepted Harbor reports are summarized below.

## What the factory does

The workflow is:

1. **Specification** — validate a JSON task specification against the schema.
2. **Analyzer** — check the configured repository commit and inventory source,
   tests, declarations, and pytest node IDs.
3. **Generator** — create a Harbor task package with instructions, metadata,
   Dockerfiles, tests, selector manifests, and a reference solution.
4. **Validator** — check selectors and run feature/regression tests against a
   temporary snapshot of the pinned baseline.
5. **Harbor** — run NOP first and Oracle after it, then verify rewards and test
   evidence.
6. **Reports** — save JSON and Markdown summaries with artifact references.

The factory CLI exposes `analyze`, `generate`, `validate`, and `all`. Its
components and WSL setup are documented in the
[task factory guide](task-generation/README.md).

## Generated Click tasks

All five packages use the pinned Click baseline. Their reports record Harbor
`0.25.0`, NOP reward `0.0`, Oracle reward `1.0`, and zero Harbor exceptions.
The NOP test split demonstrates that feature tests fail on baseline while
regressions pass; Oracle must pass the complete task test suite.

| Task | Feature and regression tests | NOP result | Oracle result | Accepted report |
|---|---:|---|---|---|
| [Option Groups](generated_tasks/click-option-groups/) | 4 + 1 | 4 failed, 1 passed | 5 passed | [Report](validation/click-option-groups/REPORT.md) |
| [Custom Help Sections](generated_tasks/click-custom-help-sections/) | 4 + 2 | 4 failed, 2 passed | 6 passed | [Report](validation/click-custom-help-sections/REPORT.md) |
| [Option Group Constraints](generated_tasks/click-option-group-constraints/) | 8 + 3 | 8 failed, 3 passed | 11 passed | [Report](validation/click-option-group-constraints/REPORT.md) |
| [Command Lifecycle Hooks](generated_tasks/click-command-lifecycle-hooks/) | 13 + 1 | 13 failed, 1 passed | 14 passed | [Report](generated_tasks/click-command-lifecycle-hooks/REPORT.md) |
| [Prompt Formatting](generated_tasks/click-prompt-formatting/) | 6 + 1 meaningful regression selector | 6 failed, 2 passed | 8 passed | [Current report](validation/click-prompt-formatting/REPORT.md) |

Prompt Formatting has 8 individual pytest cases, including an unclassified
`None` formatter parameter with no meaningful assertion. Its one regression
selector is the no-formatter behavior test. CTRF groups the two parameter cases
into one record, so the CTRF row count is 7; verifier stdout records the
individual outcomes. The [detailed latest evidence](validation/click-prompt-formatting/prompt-formatting-audit-20261202-2008/REPORT.md)
explains the grouping.

An NOP reward of `0.0` is expected for these feature tasks; it is not, by
itself, sufficient evidence of success. Check that regression tests passed and
the feature failures were expected. An Oracle reward of `1.0` is accepted only
with all required tests passing. The reports link to the corresponding
validation evidence. Raw Harbor metadata and logs may be excluded by the root
[.gitignore](.gitignore); sanitized reports and verifier test evidence are
retained.

## Workspace layout

```text
.
├── click/                         # Pinned upstream checkout; do not modify for task work
├── task-generation/
│   ├── config/                    # JSON schema, validator, example specification
│   ├── analyzer/                  # Repository and pytest inventory
│   ├── generator/                 # Harbor package generator and templates
│   ├── testing/                   # Selector and baseline validation
│   ├── harbor/                    # Harbor runner, result verifier, reports
│   └── cli.py                     # Phase 5 orchestration CLI
├── generated_tasks/               # Five Harbor task packages
├── validation/                    # Task validation reports and evidence
├── integration-runs/              # Saved factory integration attempts
└── .gitignore
```

## Prerequisites and setup

- Windows with WSL2 and Ubuntu.
- Python 3.11 or newer in the WSL environment.
- Git available in WSL.
- Docker Desktop with WSL integration enabled for Ubuntu.
- Harbor CLI `0.25.0`.
- `pytest` in the same Python environment that runs the analyzer and baseline
  checks.

See the [detailed WSL setup and command guide](task-generation/README.md) before
running the workflow. The current example specification resolves the Click
checkout relative to its own file; keep the workspace layout or update the
specification paths.

## Run the factory

Run these commands from the workspace root in the activated WSL environment.
Each output directory must be new. `validate` uses the package configured by
the specification; `generate` creates a package under its output directory.

```bash
SPEC="task-generation/config/click-option-groups.json"
RUN_ID="$(date -u +%Y%m%dT%H%M%SZ)"
RUNS="$HOME/innodata-task-runs"

python task-generation/cli.py analyze \
  --spec "$SPEC" --output-dir "$RUNS/analyze-$RUN_ID"

python task-generation/cli.py generate \
  --spec "$SPEC" --output-dir "$RUNS/generate-$RUN_ID"

python task-generation/cli.py validate \
  --spec "$SPEC" --output-dir "$RUNS/validate-$RUN_ID" --run-harbor

python task-generation/cli.py all \
  --spec "$SPEC" --output-dir "$RUNS/all-$RUN_ID" --run-harbor
```

Harbor execution is an explicit opt-in for `validate` and `all`. Use a fresh
`RUN_ID` if any target directory already exists. `analyze`, `generate`, and
`all` also support `--dry-run`; `all --dry-run` previews analysis and generation
but skips validation.

**End-to-end status:** a fresh full CLI `all --run-harbor` run passed on
2026-12-02 using Harbor `0.25.0` and the pinned baseline. Analysis collected
2,653 pytest node IDs, generation produced 548 files, NOP returned reward
`0.0` with four expected feature failures and one regression pass, and Oracle
returned reward `1.0` with all five tests passing. Both agents reported zero
exceptions. See the [execution summary](integration-runs/click-option-groups-final-e2e-retry1-20261202/EXECUTION_SUMMARY.md)
and [final validation report](integration-runs/click-option-groups-final-e2e-retry1-20261202/validation/click-option-groups__20261202T170159Z__5ab9ed16/REPORT.md).

The first attempt at the requested run directory failed during the Oracle
Docker image build because Docker Hub's token endpoint timed out; the complete
workflow passed on retry in a fresh output directory.

## Limitations and next improvements

- The generator's current container templates use Python 3.12, pin
  `pytest==8.4.1` and `pytest-json-ctrf==0.3.5`, and install the repository
  with `pip install -e /app`. Projects with different build or dependency
  requirements may need template/specification extensions.
- The factory has no host `requirements.txt` or `pyproject.toml`; host setup
  instructions are in the [factory guide](task-generation/README.md).
- Oracle credentials are supplied through the Harbor/model-provider
  environment. This project does not define a provider credential variable.
- The workspace root has not been initialized as a Git repository, and the
  team has not selected a project license. No license is asserted here.

## Team contributions

When the team creates the shared repository, work on a focused feature or
documentation branch rather than directly on the default branch. Open a pull
request with a short scope summary, relevant unit-test results, and links to
sanitized validation reports. Keep credentials and machine-specific raw run
files out of pull requests. The branch/PR workflow is guidance for the future
shared repository; it is not active in this uninitialized workspace.

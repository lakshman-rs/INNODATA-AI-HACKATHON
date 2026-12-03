# Track 1 Architecture

## Overview

The Coding Task Factory separates **specification & quality gating**, **isolated package generation**, **pinned-baseline validation**, and **Harbor 0.25.0 NOP/Oracle verification** into deterministic stages that never modify `click/`, `generated_tasks/`, or `validation/`.

```mermaid
flowchart TD
    S["5 Task Specs (task-generation/track1-tasks/specs/*.json)"] --> B["cli.py batch (batch_runner.py)"]
    R["Existing Tasks (generated_tasks/)"] --> Q["Pre-Flight Gate (task_spec_validator + task_quality)"]
    S --> Q
    B --> Q
    Q -->|"Any FAIL / Duplicate"| ABORT["Abort Before Generation (batch-summary.json / Exit 1)"]
    Q -->|"All Valid"| LOOP["Per-Task Isolated Pipeline (tasks/<task_id>/)"]
    LOOP --> A["RepositoryAnalyzer (git HEAD == 08b803cf...)"]
    A --> G["TaskPackageGenerator (git archive -> Harbor 0.25.x package/)"]
    G --> BV["baseline_validation.py (feature=FAIL, regression=PASS)"]
    BV -->|"--run-harbor"| H["HarborRunner (harbor==0.25.0 on ubuntu-latest)"]
    H --> NOP["NOP Agent (expected reward 0.0)"]
    NOP -->|"Completed"| ORC["Oracle Agent (expected reward 1.0)"]
    ORC --> RV["result_verifier.py + validation_report.py"]
    BV -->|"No --run-harbor"| SUM["batch-summary.json + BATCH_SUMMARY.md"]
    RV --> SUM
```

## Key Components

- **Specification & Quality Gate ([`task_spec_validator.py`](../task-generation/config/task_spec_validator.py), [`task_quality.py`](../task-generation/testing/task_quality.py)):**
  Validates all 11 required fields, 40-character commit SHA, path containment, quality rubric (`0–100`), and cross-task duplicate detection against `generated_tasks/` and within the batch.
- **Repository Analyzer ([`repository_analyzer.py`](../task-generation/analyzer/repository_analyzer.py)):**
  Verifies `HEAD` matches `08b803cf32ceb2ae6a772c62d5da42757a897d44` and inventories source modules and pytest node IDs without modifying the repository.
- **Package Generator ([`package_generator.py`](../task-generation/generator/package_generator.py)):**
  Extracts a clean `git archive` snapshot at the pinned commit and renders `instruction.md`, `task.toml`, `fail_to_pass.json`, `pass_to_pass.json`, `environment/Dockerfile`, `tests/Dockerfile`, `tests/test.sh`, `tests/test_outputs.py`, and `solution/solve.sh`.
- **Validation & Harbor Orchestration ([`validation_engine.py`](../task-generation/testing/validation_engine.py), [`harbor_runner.py`](../task-generation/harbor/harbor_runner.py), [`result_verifier.py`](../task-generation/harbor/result_verifier.py)):**
  Enforces baseline gating before Harbor, runs NOP before Oracle, cross-checks `ctrf.json` and `test-stdout.txt`, and writes sanitized reports exclusively.
- **Hosted CI ([`track1-harbor-batch.yml`](../.github/workflows/track1-harbor-batch.yml)):**
  Executes `cli.py batch --run-harbor` on `ubuntu-latest` with `harbor==0.25.0`, `permissions: contents: read`, and 14-day artifact retention.

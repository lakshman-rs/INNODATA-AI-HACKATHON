# Track 1 Validation Evidence

## Authoritative Context

- **Repository:** `pallets/click` ([`click/`](../click))
- **Pinned baseline commit:** `08b803cf32ceb2ae6a772c62d5da42757a897d44`
- **Feature branch:** `feature/validation-tests-and-ci`
- **Latest workflow commit:** `34a695647eeda5285885303ffc4c8da0a4bc160c`
- **Hosted Harbor run:** GitHub Actions run `47180055808` (Harbor `0.25.0`, `ubuntu-latest`)

> **Evidence verification:** All Harbor `0.25.0` results below were **directly inspected** in the downloaded GitHub Actions artifact [`C:\Users\mmano\Downloads\track1-harbor-batch-47180055808-1.zip`](file:///C:/Users/mmano/Downloads/track1-harbor-batch-47180055808-1.zip) (`batch-summary.json`, `BATCH_SUMMARY.md`, all 5 `validation-report.json` / `REPORT.md` files, and all 10 `ctrf.json` / `test-stdout.txt` files), alongside local baseline, `solve.sh`, and 97-test suite verification.

---

## Five-Task Validation Matrix

| Task ID | Feature / Reg Tests | Quality Score (Pre-Gen) | Duplicate Check vs `generated_tasks/` | Local Baseline Check | Local `solve.sh` Check | Harbor `0.25.0` NOP (CTRF, Exceptions) | Harbor `0.25.0` Oracle (CTRF, Exceptions) |
|---|---:|---:|---|---|---|---|---|
| `click-command-aliases` | 4 / 1 | `83/100` (`WARNING`) | `PASS` (0 findings) | `passed` (4 fail, 1 pass) | `5 passed` | **`0.0`** (`1p / 4f`, `0` exc) | **`1.0`** (`5p / 0f`, `0` exc) |
| `click-choice-aliases` | 4 / 1 | `83/100` (`WARNING`) | `PASS` (0 findings) | `passed` (4 fail, 1 pass) | `5 passed` | **`0.0`** (`1p / 4f`, `0` exc) | **`1.0`** (`5p / 0f`, `0` exc) |
| `click-structured-error-output` | 4 / 1 | `83/100` (`WARNING`) | `PASS` (0 findings) | `passed` (4 fail, 1 pass) | `5 passed` | **`0.0`** (`1p / 4f`, `0` exc) | **`1.0`** (`5p / 0f`, `0` exc) |
| `click-clirunner-result-helpers` | 3 / 1 | `83/100` (`WARNING`) | `PASS` (0 findings) | `passed` (3 fail, 1 pass) | `4 passed` | **`0.0`** (`1p / 3f`, `0` exc) | **`1.0`** (`4p / 0f`, `0` exc) |
| `click-path-extensions` | 4 / 1 | `83/100` (`WARNING`) | `PASS` (0 findings) | `passed` (4 fail, 1 pass) | `5 passed` | **`0.0`** (`1p / 4f`, `0` exc) | **`1.0`** (`5p / 0f`, `0` exc) |

### Why Pre-Generation Quality Score Is `83/100` (`WARNING`)

When `cli.py batch` runs pre-flight quality checks on a specification JSON **before** package generation, the target `output_task_package_directory` (`task-generation/track1-tasks/packages/<task-id>`) does not yet exist on disk. As a result:
- `feature_test_coverage` scores `10/20` (`WARNING`) because no generated `tests/` directory exists yet to AST-inspect.
- `regression_test_balance` scores `8/15` (`WARNING`) for the same reason.
- All other criteria (`specification_completeness`: `20/20`, `acceptance_criteria_specificity`: `15/15`, `solution_script_substance`: `15/15`, `test_selector_quality`: `15/15`) score full marks (`83/100` total).

---

## Automated Test Suite Evidence

- **Full factory suite:**
  ```powershell
  python -m pytest task-generation/config/tests task-generation/analyzer/tests task-generation/generator/tests task-generation/testing/tests task-generation/harbor/tests task-generation/tests
  ```
  **Result:** **97 passed** (`0` failed, `0` skipped), covering:
  - `test_task_spec_validator.py` (13)
  - `test_repository_analyzer.py` (6)
  - `test_package_generator.py` (9)
  - `test_specification_and_baseline.py` (6)
  - `test_task_quality.py` (20)
  - `test_validation_engine.py` (5)
  - `test_harbor_runner.py` (5)
  - `test_result_verifier.py` (8)
  - `test_validation_report.py` (4)
  - `test_batch.py` (6)
  - `test_cli.py` (15)

## Expected Hosted Artifact Contents (`track1-harbor-batch-<run_id>-<attempt>`)

- `batch-summary.json` and `BATCH_SUMMARY.md`
- `tasks/<task_id>/analysis-report.json`
- `tasks/<task_id>/package/` (Harbor `0.25.x` package)
- `tasks/<task_id>/validation/<run_id>/validation-report.json` and `REPORT.md`
- `tasks/<task_id>/validation/<run_id>/harbor/nop/` and `harbor/oracle/`

# Track 1 Demonstration Script (7–10 Minutes)

## Goal
Demonstrate an end-to-end, repeatable coding task factory that validates specifications, blocks duplicates, scores quality, generates five isolated Harbor `0.25.x` packages on a pinned `pallets/click` baseline, and runs hosted Harbor `0.25.0` NOP/Oracle validation.

---

### Step 1 — Problem & Protected Baseline (1 min)
- **Talking point:** Show that `click/` is pinned at `08b803cf32ceb2ae6a772c62d5da42757a897d44` and the five existing tasks under `generated_tasks/` and `validation/` are preserved untouched.
- **Command:**
  ```powershell
  git status
  git submodule status
  ```
- **Expected output:** Clean tree on `feature/validation-tests-and-ci`; `click` at `08b803cf32ceb2ae6a772c62d5da42757a897d44`.

---

### Step 2 — Five Distinct Task Specifications (1.5 min)
- **Talking point:** Walk through the 5 specs in `task-generation/track1-tasks/specs/` (`click-command-aliases`, `click-choice-aliases`, `click-structured-error-output`, `click-clirunner-result-helpers`, `click-path-extensions`), highlighting that each targets a separate Click subsystem (`core.Group`, `types.Choice`, `core.Context`/`Command.main`, `testing.Result`, `types.Path`).
- **Command:**
  ```powershell
  Get-ChildItem task-generation\track1-tasks\specs -Name
  ```

---

### Step 3 — Quality Scoring & Duplicate Detection (1.5 min)
- **Talking point:** Show how `cli.py quality` scores a task (`0–100`) and checks for duplicates against `generated_tasks/`.
- **Command:**
  ```powershell
  python task-generation/cli.py quality `
    --target task-generation/track1-tasks/specs/click-command-aliases.json `
    --reference-dir generated_tasks
  ```
- **Expected output:** Markdown report showing `duplicates: PASS` (`Compared tasks: 5`, no duplicate or near-duplicate findings) and `83 / 100` (`WARNING` only because pre-generation `packages/click-command-aliases` is not yet generated).

---

### Step 4 — Batch Pipeline Invocation (2 min)
- **Talking point:** Run `cli.py batch` into a fresh output directory outside the repo. Explain the pre-flight gate, per-task isolation (`tasks/<task_id>/`), and non-overwrite protection.
- **Command:**
  ```powershell
  $RUN_DIR = "$env:TEMP\track1-demo-$(Get-Date -Format yyyyMMddTHHmmss)"
  python task-generation/cli.py batch `
    --specs-dir task-generation/track1-tasks/specs `
    --reference-dir generated_tasks `
    --output-dir $RUN_DIR
  ```
- **Expected output:** JSON summary with `"status": "passed"`, `"spec_count": 5`, `"passed_count": 5`, `"failed_count": 0`, `"baseline_status": "passed"` for all 5 tasks, and `"harbor_status": "not_run"` (since `--run-harbor` is omitted locally).

---

### Step 5 — Inspect Five Isolated Packages & Batch Summary (1.5 min)
- **Talking point:** Show `BATCH_SUMMARY.md` and one generated package's Harbor `0.25.x` layout (`instruction.md`, `task.toml`, `fail_to_pass.json`, `pass_to_pass.json`, `environment/Dockerfile`, `tests/test.sh`, `solution/solve.sh`).
- **Command:**
  ```powershell
  Get-Content "$RUN_DIR\BATCH_SUMMARY.md"
  Get-ChildItem "$RUN_DIR\tasks\click-command-aliases\package" -Name
  ```

---

### Step 6 — Hosted Harbor `0.25.0` Validation & Factory Tests (1.5 min)
- **Talking point:** Explain that local Docker/WSL is disabled due to a host BIOS virtualization constraint, so Harbor `0.25.0` runs on GitHub-hosted Ubuntu via `.github/workflows/track1-harbor-batch.yml` (Run `47180055808`: 5 NOP `0.0`, 5 Oracle `1.0`, `PASSED`). Show the 97-test local factory suite.
- **Command:**
  ```powershell
  python -m pytest task-generation/config/tests task-generation/analyzer/tests task-generation/generator/tests task-generation/testing/tests task-generation/harbor/tests task-generation/tests -q
  ```
- **Expected output:** `97 passed`.

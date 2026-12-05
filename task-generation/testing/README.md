# Task testing and baseline validation

`task_specification.py` validates a task spec, checks the generated package's
`fail_to_pass.json` and `pass_to_pass.json`, confirms that referenced test
modules exist, and invokes pytest collection to verify the configured node IDs.
Legacy manifests containing only function names are accepted when each name
maps unambiguously to one fully qualified spec selector.

`baseline_validation.py` verifies the repository `HEAD`, extracts tracked
source from the specified commit with `git archive` into a temporary directory,
and runs the configured feature and regression tests against that snapshot.
The expected baseline behavior is that feature tests fail and regression tests
pass. The repository and generated task package are not modified.

`validation_engine.py` coordinates those checks with the Harbor runner and
report writer. It skips Harbor when specification, selectors, or baseline
validation fails. Each validation run receives a unique output directory.

The programmatic entry point is intended for integration from the Phase 5 CLI:

```python
import sys
from pathlib import Path

workspace = Path.cwd()
sys.path.insert(0, str(workspace / "task-generation" / "testing"))
from validation_engine import ValidationEngine

result = ValidationEngine().validate(
    workspace / "task-generation" / "config" / "click-option-groups.json",
    workspace / "validation" / "factory-runs",
)
print(result["report"]["final_validation_status"])
print(result["markdown_report"])
```

The analyzer and generator specification format is repository-independent.
This phase does not provide the final user-facing CLI.

## Deterministic Task-Quality Scoring and Duplicate Detection (`task_quality.py`)

`task_quality.py` provides read-only static quality scoring (`0–100`) and
cross-task duplicate detection without modifying candidate or reference
packages.

### Scoring criteria and weights (`QUALITY_WEIGHTS`)

| Criterion | Weight | What is checked |
|---|---:|---|
| `specification_completeness` | 20 | Presence of all 11 required spec fields and 40-hex `baseline_git_commit` (or core package files when no spec JSON is provided) |
| `feature_test_coverage` | 20 | Presence of feature selectors and AST-verified assertions in referenced test functions |
| `regression_test_balance` | 15 | Presence of disjoint regression selectors with AST-verified assertions |
| `acceptance_criteria_specificity` | 15 | Non-empty acceptance criteria with concrete detail (`>= 4` words per entry) |
| `solution_script_substance` | 15 | Presence of `solve.sh` with non-boilerplate implementation lines |
| `test_selector_quality` | 15 | Fully qualified pytest node IDs (`file.py::test_name`) |

### Duplicate detection & configurable thresholds (`DuplicateThresholds`)

Compares candidate `task_id`, normalized `feature_description`,
`acceptance_criteria`, and `feature_pytest_node_ids` against specs or packages
in a reference directory:
- `description_similarity_warning` (default `0.70`): blended SequenceMatcher + token Jaccard ratio for near-duplicate descriptions.
- `description_similarity_duplicate` (default `0.90`): threshold for classifying high-similarity descriptions as exact duplicates.
- `criteria_similarity_warning` (default `0.70`): similarity threshold for `acceptance_criteria`.
- `selector_overlap_warning` (default `0.50`): Jaccard similarity of shared normalized feature test selector names.

Sharing the same `repository_path` or `baseline_git_commit` does **not** trigger
a duplicate finding.

### Statuses, exit codes, and usage

- `PASS` (CLI exit `0`): score `>= 80`, no `WARNING`/`FAIL` criteria, and no duplicate findings.
- `WARNING` (CLI exit `2`): non-blocking warnings (e.g., package-only input without spec JSON, legacy short selectors, or near-duplicate similarity).
- `FAIL` (CLI exit `1`): score `< 60`, any `FAIL` criterion, exact duplicate detected, or invalid input / existing `--output-dir`.

```bash
python task-generation/cli.py quality \
  --target task-generation/config/click-option-groups.json \
  --reference-dir generated_tasks \
  --json
```

### Known limitations

- Static checks cannot prove semantic correctness, resolve helper-delegated
  assertions across arbitrary call graphs, or verify whether a feature test
  actually fails on baseline and passes on Oracle. Always pair quality checks
  with `baseline_validation.py` and Harbor NOP/Oracle.
- Generated packages without an accompanying spec JSON cannot be checked for
  specification-only fields (such as `repository_layout`) and are marked
  `WARNING` rather than `PASS` on `specification_completeness`.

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

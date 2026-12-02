# Task specification

`task_spec.schema.json` defines the JSON format accepted by
`task_spec_validator.py`. The validator uses only the Python standard library;
it checks required fields and types, the 40-character commit format, selector
non-emptiness and disjointness, and referenced directory/file paths. It does
not modify the repository or create a task package.

## Create a specification

Copy [click-option-groups.json](./click-option-groups.json) and update its
fields. Paths may be absolute or relative to the specification file. The
`source_directory` and `test_directory` entries are relative to
`repository_path`. The output directory may already exist or may be new, but
its parent directory must exist.

Use exact pytest selector names from the task's test manifests. Keep feature
and regression selectors nonempty and disjoint.

## Validate

From the workspace root, run:

```powershell
python task-generation\config\task_spec_validator.py task-generation\config\click-option-groups.json
```

Run the validator unit tests with:

```powershell
python -m pytest task-generation\config\tests
```

The Click example uses the pinned workspace `click/` checkout, the existing
Option Groups reference solution, and the task's current feature and regression
selectors.

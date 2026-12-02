# Harbor task package generator

The generator loads and validates a Phase 1 JSON task specification, checks
that the repository's current `HEAD` matches its pinned baseline, and creates a
Harbor v0.25-compatible package. It does not modify the source repository.

The reference solution is expected to be a `solve.sh` file or a directory
containing one. Test modules named by the fully qualified pytest selectors are
copied from the reference solution package's sibling `tests/` directory. If
they are not there, the configured repository test directory is used. Other
test support files are copied, excluding generated verifier files and the
baseline source mirror.

Run a preview first:

```powershell
python task-generation\generator\package_generator.py `
  --spec task-generation\config\click-option-groups.json `
  --dry-run
```

Generate the package by omitting `--dry-run`. The generator refuses to replace
an existing output directory. Select a new output path in the specification
when generating a package from an example that points to an existing task.

The template targets Python 3.12, installs the repository in editable mode, and
pins pytest and pytest-json-ctrf to the versions used by the validated Click
packages. Repositories need to support `pip install -e /app`; project-specific
build dependencies may require a later extension to the task specification.

Run generator and prior-phase tests with:

```powershell
python -m pytest task-generation\generator\tests `
  task-generation\analyzer\tests task-generation\config\tests
```

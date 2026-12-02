# Repository analyzer

The analyzer consumes a JSON task specification validated with the Phase 1
validator. It checks that the repository's current Git `HEAD` equals the
specified baseline, inventories configured source and test directories, and
writes a JSON report. It does not change repository branches or commits.

Run it from the workspace root, choosing an output path that does not overwrite
an existing report:

```powershell
python task-generation\analyzer\repository_analyzer.py `
  --spec task-generation\config\click-option-groups.json `
  --output task-generation\analyzer\click-option-groups-analysis.json
```

The report contains repository-relative paths only. Python source declarations
are inventoried with the standard library AST parser. Pytest node IDs are
collected using `pytest --collect-only`; if pytest is unavailable, collection
fails, or exceeds its timeout, the report records a warning and collection
status.

Run analyzer and Phase 1 tests with:

```powershell
python -m pytest task-generation\analyzer\tests task-generation\config\tests
```

# Harbor execution and result verification

`harbor_runner.py` detects the installed Harbor CLI version, then runs NOP and
Oracle sequentially with Harbor 0.25-compatible arguments. It uses `-k 1`,
`--no-delete`, and `-y`; each run gets a new output directory, and any existing
directory is preserved. Oracle is skipped if the NOP process cannot complete.

`result_verifier.py` checks the job-level `result.json`, trial reward and
exception information, CTRF summary and test records, and available verifier
`test-stdout.txt`. It requires NOP reward `0.0` with feature failures and
regression passes, followed by Oracle reward `1.0` with all selectors passing.
Parametrized CTRF rows are not treated as per-selector proof unless stdout
provides the individual outcomes; missing or contradictory evidence fails
closed.

`validation_report.py` writes JSON and Markdown reports using exclusive file
creation so a prior run cannot be overwritten. Reports keep artifact references
relative to the unique run directory.

The modules are orchestrated through `task-generation/testing/validation_engine.py`.
The runner accepts an alternate command prefix for isolated tests; production
runs use the installed `harbor` command. The engine is intentionally an API,
not the Phase 5 CLI.

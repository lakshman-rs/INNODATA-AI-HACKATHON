# Validation Report: Native Option Groups

- **Task ID:** `click-option-groups`
- **Baseline commit:** `08b803cf32ceb2ae6a772c62d5da42757a897d44`
- **Harbor version:** `0.25.0`
- **Feature selectors:** 4
- **Regression selectors:** 1
- **Final status:** **PASSED**

## Baseline

- Status: `passed`
- Command: `python -m pytest -q -rA --disable-warnings -p no:cacheprovider -p pytest_result_plugin --rootdir . test_outputs.py::test_named_option_groups_combine_in_parameter_order test_outputs.py::test_option_decorator_accepts_help_group test_outputs.py::test_hidden_group_options_are_not_displayed_or_left_as_empty_headings test_outputs.py::test_help_group_validation test_outputs.py::test_ungrouped_help_output_is_unchanged`.
- Pytest exit status: `1`.
- Tests: 1 passed, 4 failed, 0 errors, 0 skipped.
- Baseline structured_results: `pytest-results.json`.
- Baseline stdout: `pytest-stdout.log`.
- Baseline stderr: `pytest-stderr.log`.

## Harbor runs

- **NOP:** passed; reward `0.0`; exceptions `0`.
  - CTRF: 5 records, 1 passed, 4 failed, 0 skipped.
  - Selected outcomes: 1 passed, 4 failed, 0 skipped.
  - Evidence: `harbor/nop/2026-12-02__14-28-24/result.json`, `harbor/nop/2026-12-02__14-28-24/task-package__aEM88or/result.json`, `harbor/nop/2026-12-02__14-28-24/task-package__aEM88or/verifier/ctrf.json`, `harbor/nop/2026-12-02__14-28-24/task-package__aEM88or/verifier/test-stdout.txt`
  - Process logs: `harbor/nop.stdout.log`, `harbor/nop.stderr.log`, `harbor/nop.command.json`
- **ORACLE:** passed; reward `1.0`; exceptions `0`.
  - CTRF: 5 records, 5 passed, 0 failed, 0 skipped.
  - Selected outcomes: 5 passed, 0 failed, 0 skipped.
  - Evidence: `harbor/oracle/2026-12-02__14-32-02/result.json`, `harbor/oracle/2026-12-02__14-32-02/task-package__Z5SwwPM/result.json`, `harbor/oracle/2026-12-02__14-32-02/task-package__Z5SwwPM/verifier/ctrf.json`, `harbor/oracle/2026-12-02__14-32-02/task-package__Z5SwwPM/verifier/test-stdout.txt`
  - Process logs: `harbor/oracle.stdout.log`, `harbor/oracle.stderr.log`, `harbor/oracle.command.json`

## Artifacts

- Run directory: `.`

# Task Factory Execution: all

- **Status:** failed
- **Task:** Native Option Groups
- **Baseline commit:** `08b803cf32ceb2ae6a772c62d5da42757a897d44`
- **Harbor version:** `0.25.0`
- **Task package:** `task-package`
- **Started:** 2026-12-02T16:43:09.707336+00:00
- **Completed:** 2026-12-02T16:55:26.899153+00:00
- **Duration:** 737.192 seconds

## Stages

- **analyze:** passed
  - Summary: `{'source_file_count': 18, 'python_module_count': 17, 'class_count': 84, 'function_count': 574, 'test_file_count': 43, 'pytest_test_node_id_count': 2653}`
- **generate:** passed
- **validate:** failed
  - Harbor oracle: Expected one Harbor trial result.json; found 0.
  - Summary: `failed`

## Harbor results

- **NOP:** passed; reward `0.0`; exceptions `0`.
  - job_result: `harbor/nop/2026-12-02__16-46-31/result.json`
  - trial_result: `harbor/nop/2026-12-02__16-46-31/task-package__boVp497/result.json`
  - ctrf: `harbor/nop/2026-12-02__16-46-31/task-package__boVp497/verifier/ctrf.json`
  - test_stdout: `harbor/nop/2026-12-02__16-46-31/task-package__boVp497/verifier/test-stdout.txt`
- **ORACLE:** incomplete; reward `None`; exceptions `None`.

## Artifacts

- task_package: `task-package`
- analysis_report: `analysis-report.json`
- validation_run: `validation/click-option-groups__20261202T164557Z__08a0e13a`
- validation_report_json: `validation/click-option-groups__20261202T164557Z__08a0e13a/validation-report.json`
- validation_report_markdown: `validation/click-option-groups__20261202T164557Z__08a0e13a/REPORT.md`
- execution_summary_json: `execution-summary.json`
- execution_summary_markdown: `EXECUTION_SUMMARY.md`

## Errors

- Harbor oracle: Expected one Harbor trial result.json; found 0.

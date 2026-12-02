# Task 5 — Command Lifecycle Hooks: Harbor Validation

- **Harbor:** `0.25.0`
- **Baseline:** `08b803cf32ceb2ae6a772c62d5da42757a897d44`
- **Feature:** Adds `before_hooks`, `after_hooks`, and `error_hooks` to Click
  commands and groups, including ordered execution, nested and chained command
  behavior, parsing-error exclusions, and hook-exception propagation.
- **Test classification:** 13 feature tests listed in
  [fail_to_pass.json](./fail_to_pass.json); one no-hook compatibility regression
  test listed in [pass_to_pass.json](./pass_to_pass.json).

## NOP

- **Reward:** `0.0`
- **CTRF:** 14 collected, 1 passed, 13 failed, 0 skipped.
- The single passing regression test was
  `test_command_without_hooks_preserves_return_and_context_cleanup`. All 13
  feature tests failed on the unchanged baseline, as intended.
- **Exceptions:** 0 errored trials; no trial exception was recorded.

Artifacts:

- Job result: [result.json](../../validation/click-command-lifecycle-hooks/nop/2026-12-02__11-06-15/result.json)
- Trial result: [result.json](../../validation/click-command-lifecycle-hooks/nop/2026-12-02__11-06-15/click-command-lifecycle-hooks__m3wcMbK/result.json)
- Test report: [ctrf.json](../../validation/click-command-lifecycle-hooks/nop/2026-12-02__11-06-15/click-command-lifecycle-hooks__m3wcMbK/verifier/ctrf.json)
- Verifier output: [test-stdout.txt](../../validation/click-command-lifecycle-hooks/nop/2026-12-02__11-06-15/click-command-lifecycle-hooks__m3wcMbK/verifier/test-stdout.txt)
- Logs: [job.log](../../validation/click-command-lifecycle-hooks/nop/2026-12-02__11-06-15/job.log), [trial.log](../../validation/click-command-lifecycle-hooks/nop/2026-12-02__11-06-15/click-command-lifecycle-hooks__m3wcMbK/trial.log)

## Oracle

- **Reward:** `1.0`
- **CTRF:** 14 collected, 14 passed, 0 failed, 0 skipped.
- **Exceptions:** 0 errored trials; no trial exception was recorded.
- The Oracle solution log records the patch applying with non-fatal file-mode
  warnings.

Artifacts:

- Job result: [result.json](../../validation/click-command-lifecycle-hooks/oracle/2026-12-02__11-21-45/result.json)
- Trial result: [result.json](../../validation/click-command-lifecycle-hooks/oracle/2026-12-02__11-21-45/click-command-lifecycle-hooks__LYaz73Y/result.json)
- Test report: [ctrf.json](../../validation/click-command-lifecycle-hooks/oracle/2026-12-02__11-21-45/click-command-lifecycle-hooks__LYaz73Y/verifier/ctrf.json)
- Verifier output: [test-stdout.txt](../../validation/click-command-lifecycle-hooks/oracle/2026-12-02__11-21-45/click-command-lifecycle-hooks__LYaz73Y/verifier/test-stdout.txt)
- Oracle log: [oracle.txt](../../validation/click-command-lifecycle-hooks/oracle/2026-12-02__11-21-45/click-command-lifecycle-hooks__LYaz73Y/agent/oracle.txt)
- Logs: [job.log](../../validation/click-command-lifecycle-hooks/oracle/2026-12-02__11-21-45/job.log), [trial.log](../../validation/click-command-lifecycle-hooks/oracle/2026-12-02__11-21-45/click-command-lifecycle-hooks__LYaz73Y/trial.log)

## Earlier Oracle attempt

The earlier run at
`validation/click-command-lifecycle-hooks/oracle/2026-12-02__11-08-31/`
received reward `0.0` because Linux `git apply` could not match LF patch
context against CRLF source files. `solve.sh` was updated to use
`--ignore-whitespace`; the later Oracle run above passed all 14 tests and
supersedes that failed attempt.

## Behavior boundary

Lifecycle hooks wrap command invocation, not later `Context` resource teardown.
Teardown exceptions retain Click's existing behavior and do not trigger
lifecycle error hooks.

## Conclusion

The NOP result confirms the feature tests fail while the no-hook regression
passes on baseline. The Oracle result confirms all task tests pass with the
reference solution. Both latest trials completed without Harbor exceptions.

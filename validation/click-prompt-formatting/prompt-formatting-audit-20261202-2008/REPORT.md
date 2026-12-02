# Prompt Formatting Harbor Validation

- Harbor version: `0.25.0`
- Baseline commit: `08b803cf32ceb2ae6a772c62d5da42757a897d44`
- Feature selectors: 6
- Regression selectors: 1 (`test_default_output_without_formatter`)
- Removed vacuous selector: `test_formatter_validation[None]`

## NOP

- Reward: `0.0`
- Pytest stdout: 8 cases; 6 feature cases failed as expected and 2 passed.
- The passing cases were the meaningful regression and the `None` formatter
  parameter, which checks the no-formatter path but contains no assertion.
- CTRF: 7 records (6 failed, 1 passed); its grouped formatter-validation row
  represents the two parameter cases.
- Harbor exceptions: 0.
- Job result: `nop/2026-12-02__14-52-10/result.json`
- Trial result: `nop/2026-12-02__14-52-10/click-prompt-formatting__RMbQJQ9/result.json`
- Verifier CTRF: `nop/2026-12-02__14-52-10/click-prompt-formatting__RMbQJQ9/verifier/ctrf.json`
- Verifier stdout: `nop/2026-12-02__14-52-10/click-prompt-formatting__RMbQJQ9/verifier/test-stdout.txt`

## Oracle

- Reward: `1.0`
- Pytest stdout: 8 passed, 0 failed, 0 skipped.
- CTRF: 7 records, all passed; the formatter-validation record groups its two
  parameter cases.
- Harbor exceptions: 0.
- Job result: `oracle/2026-12-02__15-02-25/result.json`
- Trial result: `oracle/2026-12-02__15-02-25/click-prompt-formatting__VtgGzuT/result.json`
- Verifier CTRF: `oracle/2026-12-02__15-02-25/click-prompt-formatting__VtgGzuT/verifier/ctrf.json`
- Verifier stdout: `oracle/2026-12-02__15-02-25/click-prompt-formatting__VtgGzuT/verifier/test-stdout.txt`

Validation evidence is preserved in this new directory; previous runs were not
overwritten.

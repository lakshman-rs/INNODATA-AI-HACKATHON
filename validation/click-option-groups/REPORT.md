# Click Option Groups Harbor Validation

- Harbor: `0.25.0`
- Baseline: `08b803cf32ceb2ae6a772c62d5da42757a897d44`

## NOP

- Reward: `0.0`
- Pytest: 5 collected, 1 passed, 4 failed.
- Regression `test_ungrouped_help_output_is_unchanged`: passed.
- All four feature tests failed as expected on baseline because `help_group` is
  not supported.
- Harbor exceptions: 0.
- Results: `nop/2026-12-02__09-06-25/result.json`
- Verifier output: `nop/2026-12-02__09-06-25/click-option-groups__QVZ28dT/verifier/`
- Job log: `nop.log`

## Oracle

- Reward: `1.0`
- Pytest: 5 collected, 5 passed, 0 failed.
- Harbor exceptions: 0.
- Results: `oracle/2026-12-02__09-15-06/result.json`
- Verifier output: `oracle/2026-12-02__09-15-06/click-option-groups__KjecPUT/verifier/`
- Job log: `oracle.log`

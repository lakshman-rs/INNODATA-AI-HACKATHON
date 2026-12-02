# Click Custom Help Sections Harbor Validation

- Harbor: `0.25.0`
- Baseline: `08b803cf32ceb2ae6a772c62d5da42757a897d44`

## NOP

- Reward: `0.0`
- Pytest: 6 collected, 2 passed, 4 failed.
- Both regression tests passed; the four feature tests failed on baseline as
  expected.
- Harbor exceptions: 0.
- Results: `nop/2026-12-02__09-34-51/result.json`
- Trial: `nop/2026-12-02__09-34-51/click-custom-help-sections__nNpdsdP/`
- Verifier output: `nop/2026-12-02__09-34-51/click-custom-help-sections__nNpdsdP/verifier/`
- Job log: `nop/2026-12-02__09-34-51/job.log`

## Oracle

- Reward: `1.0`
- Pytest: 6 collected, 6 passed, 0 failed.
- Harbor exceptions: 0.
- Results: `oracle/2026-12-02__09-40-33/result.json`
- Trial: `oracle/2026-12-02__09-40-33/click-custom-help-sections__3Gt7Lht/`
- Verifier output: `oracle/2026-12-02__09-40-33/click-custom-help-sections__3Gt7Lht/verifier/`
- Job log: `oracle/2026-12-02__09-40-33/job.log`

Both runs logged a non-fatal image OS validation skip after `docker inspect`
returned 1. The agent logs also note that the NOP and Oracle agents do not
declare an `options_model`, so leftover kwargs were ignored. Neither message
caused a Harbor exception or prevented verification.

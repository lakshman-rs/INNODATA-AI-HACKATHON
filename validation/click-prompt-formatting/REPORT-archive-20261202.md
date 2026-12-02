# Historical Prompt Formatting Validation Report

This is a preserved snapshot of the earlier report. Its selector classification
was superseded by the audit in `prompt-formatting-audit-20261202-2008/`; use
`REPORT.md` for the current validation summary.

# Click Prompt Formatting Task Validation

## Task

- Baseline commit: `08b803cf32ceb2ae6a772c62d5da42757a897d44`
- Harbor CLI: `0.25.0`
- Task: `generated_tasks/click-prompt-formatting/`
- Feature: public `click.prompt(prompt_formatter=...)` customization API

## Implementation

- Added `prompt_formatter: Callable[[str], str] | None` to `click.prompt`.
- The formatter receives Click's fully rendered prompt text and must return a string.
- Existing `_build_prompt` output remains unchanged when no formatter is supplied.
- Confirmation prompts use the same formatter path.
- Added callable and return-type validation.
- Original Click source checkout was not modified.

## Tests

- Original relevant Click suites: `268 passed, 30 skipped`.
- Baseline task suite: pytest collected 8 cases; NOP had 6 failures and 2 passes.
- Reference task suite: pytest collected 8 cases and all 8 passed.
- Docker environment build: passed.
- Docker verifier build: passed.

## Harbor 0.25.0

- NOP: reward `0.0`; 6 feature tests failed and 2 regression tests passed.
- Oracle: reward `1.0`; 8 tests passed.
- The saved CTRF summaries report 7 rows because pytest-ctrf groups the two
  `test_formatter_validation` parameter cases into one row. The pytest stdout
  confirms the `[not callable]` case fails on baseline and `[None]` passes.
- `fail_to_pass.json` and `pass_to_pass.json` use the corresponding distinct
  pytest node IDs to avoid classifying both parameter cases together.

Run artifacts and logs are stored under `validation/click-prompt-formatting/nop/` and `validation/click-prompt-formatting/oracle/`.

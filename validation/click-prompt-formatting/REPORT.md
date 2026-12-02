# Click Prompt Formatting — Current Validation Summary

**Status: PASS.** This report reflects the current selector manifests and the
latest successful Harbor run. Earlier reports and run artifacts are preserved
in the archive and timestamped evidence directories; this summary is the
current entry point.

- Baseline commit: `08b803cf32ceb2ae6a772c62d5da42757a897d44`
- Harbor version: `0.25.0`
- Feature selectors: 6
- Meaningful regression selectors: 1
- Latest evidence: [prompt-formatting-audit-20261202-2008](./prompt-formatting-audit-20261202-2008/)
- Preserved earlier report: [REPORT-archive-20261202.md](./REPORT-archive-20261202.md)

## NOP

- Reward: `0.0`
- Individual pytest outcomes: 8 total; 6 feature cases failed as expected and
  2 cases passed.
- The single selector in `pass_to_pass.json`,
  `test_outputs.py::test_default_output_without_formatter`, is the meaningful
  regression and passed.
- The other passing case is the `[None]` parameter of
  `test_formatter_validation`; it has no meaningful assertion and is not
  classified as a regression.
- Harbor exceptions: 0.

## Oracle

- Reward: `1.0`
- Individual pytest outcomes: 8 passed, 0 failed, 0 skipped.
- Harbor exceptions: 0.

## CTRF parameter grouping

Pytest executed 8 individual cases. CTRF records 7 rows because it groups the
two parameter instances of `test_formatter_validation` into one row. Therefore
the CTRF row count is not the individual-case count; the verifier
`test-stdout.txt` files show the individual outcomes. The latest audit report
records the grouped CTRF results and the corresponding stdout evidence.

## Latest run artifacts

The latest successful NOP and Oracle artifacts are under
[the timestamped evidence directory](./prompt-formatting-audit-20261202-2008/):

- NOP: `nop/2026-12-02__14-52-10/`; reward `0.0`; 6 failed, 2 passed.
- Oracle: `oracle/2026-12-02__15-02-25/`; reward `1.0`; 8 passed.
- The report, CTRF outputs, verifier stdout, and raw Harbor outputs are retained
  locally. The root `.gitignore` excludes raw Harbor metadata and logs from
  publication while preserving the report and test evidence.

See the [latest detailed validation report](./prompt-formatting-audit-20261202-2008/REPORT.md)
for artifact paths and CTRF counts.

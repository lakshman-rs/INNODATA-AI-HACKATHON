# innodata/click-command-lifecycle-hooks

Adds reusable `before_hooks`, `after_hooks`, and `error_hooks` to Click
commands and groups. Hook order, nested behavior, exception propagation,
argument-parsing behavior, and the context-teardown boundary are specified in
[instruction.md](./instruction.md).

The verifier contains 13 feature tests and one no-hook regression test.

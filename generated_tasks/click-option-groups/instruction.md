# Feature: Native Option Groups

## Objective

Add a small, backward-compatible API for organizing Click options under named
headings in a command's `--help` output.

## Public API

Pass `help_group` to an `Option`, including through the `@click.option` decorator:

```python
@click.command()
@click.option("--host", help_group="Connection", help="Server host.")
@click.option("--port", type=int, help_group="Connection", help="Server port.")
def cli(host, port):
    ...
```

`help_group` is an optional non-empty string. Options with the same group name
must appear together under one heading. Render group headings in the order each
group first occurs in the command's parameter list, and preserve each group's
option order. Ungrouped options remain under the existing `Options` heading.

## Requirements

1. Add `help_group: str | None = None` to `click.Option`.
2. Display grouped options under a help section named exactly by `help_group`.
3. Merge options with identical group names, preserving parameter order.
4. Keep ungrouped options under `Options`.
5. Continue omitting hidden options; a group containing only hidden options must
   not produce an empty heading.
6. With no grouped options, preserve existing help output exactly.
7. Group metadata must not change parsing, option values, or command invocation.
8. Reject non-string group values with `TypeError` and empty strings with
   `ValueError`.

## Acceptance Criteria

- `click.Option(..., help_group="Connection")` and
  `@click.option(..., help_group="Connection")` are supported.
- Repeated group names produce one heading, and grouped options appear in
  parameter declaration order.
- Ordinary options remain in `Options`, with no output change when grouping is
  unused.
- Hidden options are not shown and do not leave empty group headings.
- Existing parsing and invocation behavior is unchanged.
- Focused feature and regression tests pass.

## Scope

Implement this in Click's native `Option` and command help formatting. Do not
add dependencies or change command groups, option parsing, or other help
sections.

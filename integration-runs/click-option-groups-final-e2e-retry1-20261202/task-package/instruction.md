# Feature: Native Option Groups

## Objective

Add a small, backward-compatible API for organizing Click options under named headings in a command's --help output.

## Acceptance criteria

- click.Option(..., help_group="Connection") and @click.option(..., help_group="Connection") are supported.
- Repeated group names produce one heading, and grouped options appear in parameter declaration order.
- Ordinary options remain in Options, with no output change when grouping is unused.
- Hidden options are not shown and do not leave empty group headings.
- Existing parsing and invocation behavior is unchanged.
- Focused feature and regression tests pass.

Implement the feature on the specified repository baseline. Preserve existing
behavior except where the acceptance criteria require a change.

# Feature: Native Option Group Constraints

## Objective

Add a public command-level API for requiring at least one option from a group,
allowing at most one option from a group, or combining both constraints.

## Public API

Define `click.OptionGroup` using the option parameter names, then pass groups to
`click.Command` or `@click.command`:

```python
import click

source_group = click.OptionGroup(
    "input source",
    ("file", "stdin"),
    required=True,
    mutually_exclusive=True,
)

@click.command(option_groups=[source_group])
@click.option("--file")
@click.option("--stdin", is_flag=True)
def cli(file, stdin):
    ...
```

`name` is used in error messages. `options` contains Click parameter names
(such as `file`), not command-line spellings. The group does not change help
formatting.

## Requirements

1. Add a public `click.OptionGroup` class with `name`, `options`, `required`,
   and `mutually_exclusive` arguments.
2. Add an optional `option_groups` sequence to `Command`. The API must work
   with direct `click.Command(...)` construction, command decorators, and
   groups.
3. A required group must have at least one explicitly supplied member. A
   mutually exclusive group must have no more than one explicitly supplied
   member. Combining both constraints requires exactly one.
4. Determine explicit input from `Context.get_parameter_source`, not from a
   value's truthiness. Command-line, environment, and prompt sources count;
   default and default-map sources do not.
5. Validate after all parameters have been parsed and before the command
   callback runs. Raise a Click `UsageError` naming the group and relevant
   options.
6. Reject invalid group definitions and references clearly, including invalid
   names or option lists, unknown or ambiguous option parameter names, and
   non-option members.
7. Preserve behavior when no groups are configured, including existing
   `--foo/--no-foo` and same-name feature-switch options.
8. Do not change option help grouping or add help headings for constraint
   groups.

## Acceptance Criteria

- Required, mutually exclusive, and combined required-mutually-exclusive
  groups enforce the rules above.
- Explicit values are detected by parameter source, including explicitly
  supplied false-valued flags; defaults alone do not satisfy a required group.
- Constraint failures occur before the command callback and produce a useful
  usage error naming the group and relevant options.
- Existing parsing, feature-switch behavior, and help output remain unchanged
  when no option groups are configured.

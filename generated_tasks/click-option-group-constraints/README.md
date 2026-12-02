# innodata/click-option-group-constraints

Adds a public command-level API for required and mutually exclusive option
groups:

```python
import click

input_group = click.OptionGroup(
    "input source",
    ("file", "stdin"),
    required=True,
    mutually_exclusive=True,
)

@click.command(option_groups=[input_group])
@click.option("--file")
@click.option("--stdin", is_flag=True)
def cli(file, stdin):
    ...
```

Group members are Click option parameter names, not command-line spellings.
Required groups need at least one explicitly supplied member; mutually
exclusive groups allow at most one. Combining both constraints requires exactly
one. Command-line, environment, and prompt values count as explicit, while
ordinary defaults and `default_map` values do not. Invalid group definitions
and references raise clear errors. Constraint groups do not change help
formatting.

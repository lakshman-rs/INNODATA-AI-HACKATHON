# Feature: Customizable Help Sections

## Objective

Add a backward-compatible, declarative API for adding named sections with
custom text to Click command help output.

## Public API

Accept an ordered sequence of `(heading, text)` pairs on `Command`, including
through the `@click.command` decorator:

```python
@click.command(
    help_sections=[
        ("Examples", "tool --verbose input.txt"),
        ("Notes", "Output is written to the current directory."),
    ]
)
def cli():
    ...
```

The same API must work for groups and for direct construction:

```python
command = click.Command(
    "cli",
    help_sections=[("Examples", "tool --help")],
)
```

## Requirements

1. Add an optional `help_sections` sequence of `(heading, text)` pairs to
   `click.Command`.
2. Render sections in declaration order using `HelpFormatter.section` and
   `HelpFormatter.write_text`.
3. Render custom sections after built-in option and command sections, and
   before the command epilog.
4. Support both `Command` and `Group` help.
5. Reject a non-sequence, malformed pairs, non-string headings or text, and
   empty or whitespace-only headings with clear `TypeError` or `ValueError`
   messages mentioning `help_sections`.
6. Preserve existing help output exactly when `help_sections` is omitted.
7. Do not change option parsing, invocation, or option grouping behavior.

## Acceptance Criteria

- Both `click.Command(..., help_sections=...)` and
  `@click.command(help_sections=...)` work.
- Multiple sections appear in the supplied order with wrapped text.
- For groups, built-in command listings precede custom sections, and the epilog
  follows them.
- Invalid values are rejected during command construction with useful errors.
- Existing commands without custom sections keep their original help output and
  invocation behavior.

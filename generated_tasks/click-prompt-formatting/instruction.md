# Feature: Public Prompt Formatting Customization

## Objective

Add a public customization mechanism to Click's prompt API so application developers can control how interactive prompts are formatted without modifying or monkey-patching Click's internal implementation.

## Requirements

1. Add an optional `prompt_formatter` parameter to the appropriate public prompt API.
2. The formatter must be callable and receive sufficient information to customize the displayed prompt.
3. Its return value must be used as the displayed prompt text.
4. When no formatter is supplied, Click must preserve its existing prompt formatting exactly.
5. Existing prompt behavior must remain intact, including:
   - Default values
   - Choice prompts
   - Input validation and retry behavior
   - Confirmation prompts
   - Hidden input
   - Color handling
6. Invalid formatter values must produce a clear and appropriate error.
7. Add tests covering the new API and relevant regression behavior.

## Compatibility

The change must be backward-compatible. Existing applications using `click.prompt()` must continue to work without modification.

## Acceptance Criteria

- A custom formatter can change the displayed prompt.
- Existing prompt output remains unchanged when the formatter is omitted.
- The formatter works with supported prompt variants.
- Existing validation and input handling are unaffected.
- All relevant existing Click tests pass.
- New feature tests pass.

## Scope

Implement this as a focused addition to Click's existing prompt API. Do not introduce unrelated changes to command parsing, option handling, or terminal behavior.

## Public API

```python
click.prompt(
    "Choose a colour",
    type=click.Choice(["red", "blue"]),
    prompt_formatter=my_formatter,
)
```

`prompt_formatter` is an optional callable with this contract:

```python
def my_formatter(prompt_text: str) -> str:
    return prompt_text
```

It receives the complete prompt text after Click has applied choices, default values,
and `prompt_suffix`. Its string return value is passed directly to the interactive
input function. When omitted or `None`, use the existing Click formatting unchanged.

The callable must accept one positional argument. It must return `str`. Invalid
values must raise `TypeError` with a clear message.
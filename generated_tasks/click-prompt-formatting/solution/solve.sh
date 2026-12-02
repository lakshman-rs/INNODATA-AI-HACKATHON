#!/bin/bash
set -e

python - <<'PY'
from pathlib import Path

path = Path("/app/src/click/termui.py")
text = path.read_text()

text = text.replace(
    'import io\n',
    'import io\nimport inspect\n',
)

text = text.replace(
    '    err: bool = False,\n    show_choices: bool = True,\n) -> str: ...',
    '    err: bool = False,\n'
    '    show_choices: bool = True,\n'
    '    prompt_formatter: t.Callable[[str], str] | None = None,\n'
    ') -> str: ...',
)
text = text.replace(
    '    err: bool = False,\n    show_choices: bool = True,\n) -> V: ...',
    '    err: bool = False,\n'
    '    show_choices: bool = True,\n'
    '    prompt_formatter: t.Callable[[str], str] | None = None,\n'
    ') -> V: ...',
)
text = text.replace(
    '    err: bool = False,\n    show_choices: bool = True,\n) -> V:\n',
    '    err: bool = False,\n'
    '    show_choices: bool = True,\n'
    '    prompt_formatter: t.Callable[[str], str] | None = None,\n'
    ') -> V:\n',
)
text = text.replace(
    '                         prompt will be "Group by (day, week): ".\n',
    '                         prompt will be "Group by (day, week): ".\n'
    '    :param prompt_formatter: an optional callable that receives the fully\n'
    '                             formatted prompt text and returns the text to\n'
    '                             display.\n',
)

needle = '''    if value_proc is None:
        value_proc = convert_type(type, default)

    prompt = _build_prompt(
        text, prompt_suffix, show_default, default, show_choices, type
    )
'''
replacement = '''    if prompt_formatter is not None:
        if not callable(prompt_formatter):
            raise TypeError("prompt_formatter must be callable")

        try:
            inspect.signature(prompt_formatter).bind("")
        except (TypeError, ValueError) as e:
            raise TypeError(
                "prompt_formatter must accept exactly one positional argument"
            ) from e

        def format_prompt(prompt_text: str) -> str:
            formatted = prompt_formatter(prompt_text)
            if not isinstance(formatted, str):
                raise TypeError("prompt_formatter must return a string")
            return formatted
    else:
        format_prompt = lambda prompt_text: prompt_text

    if value_proc is None:
        value_proc = convert_type(type, default)

    prompt = format_prompt(
        _build_prompt(
            text, prompt_suffix, show_default, default, show_choices, type
        )
    )
'''
if needle not in text:
    raise SystemExit("prompt implementation anchor not found")
text = text.replace(needle, replacement)

needle = '''        confirmation_prompt = _build_prompt(confirmation_prompt, prompt_suffix)
'''
replacement = '''        confirmation_prompt = format_prompt(
            _build_prompt(confirmation_prompt, prompt_suffix)
        )
'''
if needle not in text:
    raise SystemExit("confirmation implementation anchor not found")
text = text.replace(needle, replacement)

path.write_text(text)
PY
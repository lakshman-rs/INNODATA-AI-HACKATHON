#!/bin/bash
set -e

python3 - <<'PY'
import os
from pathlib import Path

path = Path(os.environ.get("CLICK_TYPES_PATH", "/app/src/click/types.py"))
text = path.read_text(encoding="utf-8")


def replace_once(old: str, new: str, description: str) -> None:
    global text
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"expected one {description} anchor, found {count}")
    text = text.replace(old, new)


replace_once(
    '''    choices: tuple[_ValueT_co, ...]
    case_sensitive: bool

    def __init__(
        self, choices: cabc.Iterable[_ValueT_co], case_sensitive: bool = True
    ) -> None:
        self.choices = tuple(choices)
        self.case_sensitive = case_sensitive''',
    '''    choices: tuple[_ValueT_co, ...]
    case_sensitive: bool
    aliases: dict[str, _ValueT_co]

    def __init__(
        self,
        choices: cabc.Iterable[_ValueT_co],
        case_sensitive: bool = True,
        aliases: cabc.Mapping[str, _ValueT_co] | None = None,
    ) -> None:
        self.choices = tuple(choices)
        self.case_sensitive = case_sensitive
        validated: dict[str, _ValueT_co] = {}
        if aliases is not None:
            if not isinstance(aliases, cabc.Mapping):
                raise TypeError("aliases must be a mapping of alias strings to choices.")
            canonical_strs = {str(c) for c in self.choices}
            for key, target in aliases.items():
                if not isinstance(key, str):
                    raise TypeError("Choice alias keys must be strings.")
                if not key or not key.strip():
                    raise ValueError("Choice alias keys must be non-empty strings.")
                if target not in self.choices:
                    raise ValueError(
                        f"Alias {key!r} targets {target!r}, which is not in choices."
                    )
                if key in canonical_strs:
                    raise ValueError(
                        f"Alias {key!r} collides with an existing choice."
                    )
                validated[key] = target
        self.aliases = validated''',
    "Choice.__init__",
)

replace_once(
    '''        try:
            return next(
                original
                for original, normalized in normalized_mapping.items()
                if normalized == normed_value
            )
        except StopIteration:
            self.fail(
                self.get_invalid_choice_message(value=value, ctx=ctx),
                param=param,
                ctx=ctx,
            )''',
    '''        for original, normalized in normalized_mapping.items():
            if normalized == normed_value:
                return original

        for alias_key, target in self.aliases.items():
            if self.normalize_choice(choice=alias_key, ctx=ctx) == normed_value:
                return target

        self.fail(
            self.get_invalid_choice_message(value=value, ctx=ctx),
            param=param,
            ctx=ctx,
        )''',
    "Choice.convert",
)

path.write_text(text, encoding="utf-8")
PY

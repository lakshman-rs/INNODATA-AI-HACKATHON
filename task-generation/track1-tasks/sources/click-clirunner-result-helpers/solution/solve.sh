#!/bin/bash
set -e

python3 - <<'PY'
import os
from pathlib import Path

path = Path(os.environ.get("CLICK_TESTING_PATH", "/app/src/click/testing.py"))
text = path.read_text(encoding="utf-8")


def replace_once(old: str, new: str, description: str) -> None:
    global text
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"expected one {description} anchor, found {count}")
    text = text.replace(old, new)


replace_once(
    '''    def __repr__(self) -> str:
        exc_str = repr(self.exception) if self.exception else "okay"
        return f"<{type(self).__name__} {exc_str}>"''',
    '''    @property
    def clean_output(self) -> str:
        """Terminal output with ANSI escape sequences removed."""
        from ._compat import strip_ansi

        return strip_ansi(self.output)

    @property
    def clean_stdout(self) -> str:
        """Standard output with ANSI escape sequences removed."""
        from ._compat import strip_ansi

        return strip_ansi(self.stdout)

    @property
    def clean_stderr(self) -> str:
        """Standard error with ANSI escape sequences removed."""
        from ._compat import strip_ansi

        return strip_ansi(self.stderr)

    def json(self, **kwargs: t.Any) -> t.Any:
        """Parse :attr:`stdout` as JSON and raise ``ValueError`` if invalid."""
        import json

        try:
            return json.loads(self.stdout, **kwargs)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Result stdout is not valid JSON: {exc.msg}") from exc

    def __repr__(self) -> str:
        exc_str = repr(self.exception) if self.exception else "okay"
        return f"<{type(self).__name__} {exc_str}>"''',
    "Result helpers",
)

path.write_text(text, encoding="utf-8")
PY

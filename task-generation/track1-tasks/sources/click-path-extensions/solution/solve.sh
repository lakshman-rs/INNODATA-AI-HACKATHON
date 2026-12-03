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
    '''    allow_dash: bool
    name: str

    def __init__(
        self,
        exists: bool = False,
        file_okay: bool = True,
        dir_okay: bool = True,
        writable: bool = False,
        readable: bool = True,
        resolve_path: bool = False,
        allow_dash: bool = False,
        path_type: type[_PathT_co] | None = None,
        executable: bool = False,
    ) -> None:''',
    '''    allow_dash: bool
    extensions: tuple[str, ...] | None
    case_sensitive_extensions: bool
    name: str

    def __init__(
        self,
        exists: bool = False,
        file_okay: bool = True,
        dir_okay: bool = True,
        writable: bool = False,
        readable: bool = True,
        resolve_path: bool = False,
        allow_dash: bool = False,
        path_type: type[_PathT_co] | None = None,
        executable: bool = False,
        extensions: cabc.Iterable[str] | None = None,
        case_sensitive_extensions: bool = False,
    ) -> None:''',
    "Path.__init__ signature",
)

replace_once(
    '''        self.allow_dash = allow_dash
        self.type: type[_PathT_co] | None = path_type''',
    '''        self.allow_dash = allow_dash
        self.type: type[_PathT_co] | None = path_type
        self.case_sensitive_extensions = case_sensitive_extensions
        if extensions is None:
            self.extensions = None
        else:
            if isinstance(extensions, (str, bytes)) or not isinstance(extensions, cabc.Iterable):
                raise TypeError("extensions must be an iterable of extension strings.")
            normalized: list[str] = []
            for ext in extensions:
                if not isinstance(ext, str):
                    raise TypeError("Each extension must be a string.")
                cleaned = ext.strip()
                if not cleaned or cleaned == ".":
                    raise ValueError(f"Invalid extension {ext!r}.")
                if not cleaned.startswith("."):
                    cleaned = f".{cleaned}"
                if cleaned not in normalized:
                    normalized.append(cleaned)
            if not normalized:
                raise ValueError("extensions must contain at least one extension.")
            self.extensions = tuple(normalized)''',
    "Path.__init__ extensions",
)

replace_once(
    '''        if not is_dash:
            if self.resolve_path:
                rv = os.path.realpath(rv)

            try:
                st = os.stat(rv)
            except OSError:
                if not self.exists:
                    return self.coerce_path_result(rv)
                self.fail(''',
    '''        if not is_dash:
            if self.resolve_path:
                rv = os.path.realpath(rv)

            def _check_extension(candidate: str | os.PathLike[str]) -> None:
                if self.extensions is None:
                    return
                suffix = os.path.splitext(os.fsdecode(candidate))[1]
                allowed = self.extensions
                if self.case_sensitive_extensions:
                    matched = suffix in allowed
                else:
                    matched = suffix.lower() in {ext.lower() for ext in allowed}
                if not matched:
                    self.fail(
                        _(
                            "{name} {filename!r} must have one of the extensions: {exts}."
                        ).format(
                            name=self.name.title(),
                            filename=format_filename(value),
                            exts=", ".join(allowed),
                        ),
                        param,
                        ctx,
                    )

            try:
                st = os.stat(rv)
            except OSError:
                if not self.exists:
                    _check_extension(rv)
                    return self.coerce_path_result(rv)
                self.fail(''',
    "Path.convert nonexistent extension check",
)

replace_once(
    '''            if self.executable and not os.access(value, os.X_OK):
                self.fail(
                    _("{name} {filename!r} is not executable.").format(
                        name=self.name.title(), filename=format_filename(value)
                    ),
                    param,
                    ctx,
                )

        return self.coerce_path_result(rv)''',
    '''            if self.executable and not os.access(value, os.X_OK):
                self.fail(
                    _("{name} {filename!r} is not executable.").format(
                        name=self.name.title(), filename=format_filename(value)
                    ),
                    param,
                    ctx,
                )

            if not (self.dir_okay and stat.S_ISDIR(st.st_mode)):
                _check_extension(rv)

        return self.coerce_path_result(rv)''',
    "Path.convert existing extension check",
)

path.write_text(text, encoding="utf-8")
PY

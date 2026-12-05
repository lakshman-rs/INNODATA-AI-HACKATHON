#!/bin/bash
set -e

python3 - <<'PY'
import os
from pathlib import Path

path = Path(os.environ.get("CLICK_CORE_PATH", "/app/src/click/core.py"))
text = path.read_text(encoding="utf-8")


def replace_once(old: str, new: str, description: str) -> None:
    global text
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"expected one {description} anchor, found {count}")
    text = text.replace(old, new)


replace_once(
    '''        color: bool | None = None,
        show_default: bool | None = None,
    ) -> None:''',
    '''        color: bool | None = None,
        show_default: bool | None = None,
        error_formatter: t.Callable[[t.Any, Context | None], str] | None = None,
    ) -> None:''',
    "Context.__init__ signature",
)

replace_once(
    '''        self.terminal_width = terminal_width''',
    '''        self.terminal_width = terminal_width
        if error_formatter is None and parent is not None:
            error_formatter = parent.error_formatter
        if error_formatter is not None and not callable(error_formatter):
            raise TypeError("error_formatter must be callable.")
        self.error_formatter = error_formatter''',
    "Context.__init__ error_formatter",
)

replace_once(
    '''        report: cabc.Callable[[], None] | None = None
        exit_code = 1

        try:
            try:
                with self.make_context(prog_name, args, **extra) as ctx:
                    rv = self.invoke(ctx)''',
    '''        report: cabc.Callable[[], None] | None = None
        exit_code = 1
        active_ctx: Context | None = None

        try:
            try:
                with self.make_context(prog_name, args, **extra) as ctx:
                    active_ctx = ctx
                    rv = self.invoke(ctx)''',
    "Command.main active_ctx",
)

replace_once(
    '''            except ClickException as e:
                if not standalone_mode:
                    raise

                report, exit_code = e.show, e.exit_code''',
    '''            except ClickException as e:
                if not standalone_mode:
                    raise

                err_ctx = getattr(e, "ctx", None) or active_ctx
                formatter = getattr(err_ctx, "error_formatter", None)
                if formatter is None:
                    formatter = extra.get("error_formatter")
                if formatter is not None and not callable(formatter):
                    raise TypeError("error_formatter must be callable.")
                if formatter is not None:
                    def _show_formatted(
                        exc: ClickException = e,
                        fmt: t.Callable[[t.Any, Context | None], str] = formatter,
                        ctx_obj: Context | None = err_ctx,
                    ) -> None:
                        rendered = fmt(exc, ctx_obj)
                        if not isinstance(rendered, str):
                            raise TypeError("error_formatter must return a string.")
                        echo(rendered, file=sys.stderr, color=getattr(exc, "show_color", None))

                    report, exit_code = _show_formatted, e.exit_code
                else:
                    report, exit_code = e.show, e.exit_code''',
    "Command.main ClickException handling",
)

path.write_text(text, encoding="utf-8")
PY

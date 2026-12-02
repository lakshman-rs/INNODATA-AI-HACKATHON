#!/bin/bash
set -e

python3 - <<'PY'
import os
from pathlib import Path

path = Path(
    os.environ.get("CLICK_CORE_PATH", "/app/src/click/core.py")
)
text = path.read_text()


def replace_once(old: str, new: str, description: str) -> None:
    global text
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"expected one {description} anchor, found {count}")
    text = text.replace(old, new)


replace_once(
    '''        opts = []
        for param in self.get_params(ctx):
            rv = param.get_help_record(ctx)
            if rv is not None and not isinstance(param, Argument):
                opts.append(rv)

        if opts:
            with formatter.section(_("Options")):
                formatter.write_dl(opts)
''',
    '''        opts = []
        groups: dict[str, list[tuple[str, str]]] = {}
        for param in self.get_params(ctx):
            rv = param.get_help_record(ctx)
            if rv is None or isinstance(param, Argument):
                continue
            if isinstance(param, Option) and param.help_group is not None:
                groups.setdefault(param.help_group, []).append(rv)
            else:
                opts.append(rv)

        if opts:
            with formatter.section(_("Options")):
                formatter.write_dl(opts)

        for name, group_opts in groups.items():
            with formatter.section(name):
                formatter.write_dl(group_opts)
''',
    "command option formatter",
)

replace_once(
    '''    show_choices: bool
    show_envvar: bool

    def __init__(
''',
    '''    show_choices: bool
    show_envvar: bool
    help_group: str | None

    def __init__(
''',
    "option help group attribute",
)

replace_once(
    '''        show_envvar: bool = False,
        deprecated: bool | str = False,
        **attrs: t.Any,
''',
    '''        show_envvar: bool = False,
        deprecated: bool | str = False,
        help_group: str | None = None,
        **attrs: t.Any,
''',
    "option constructor parameter",
)

replace_once(
    '''        self.show_choices = show_choices
        self.show_envvar = show_envvar

        # Phase 5: validate. Raises on illegal kwarg combinations.
''',
    '''        self.show_choices = show_choices
        self.show_envvar = show_envvar
        if help_group is not None and not isinstance(help_group, str):
            raise TypeError("help_group must be a string or None")
        if help_group == "":
            raise ValueError("help_group must not be empty")
        self.help_group = help_group

        # Phase 5: validate. Raises on illegal kwarg combinations.
''',
    "option help group assignment",
)

replace_once(
    '''    :param hidden: hide this option from help outputs.
    :param attrs: Other command arguments described in :class:`Parameter`.
''',
    '''    :param hidden: hide this option from help outputs.
    :param help_group: group this option under a named help heading.
    :param attrs: Other command arguments described in :class:`Parameter`.
''',
    "option help group documentation",
)

path.write_text(text)
PY

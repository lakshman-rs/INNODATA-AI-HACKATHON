#!/bin/bash
set -e

python3 - <<'PY'
import os
from pathlib import Path

path = Path(os.environ.get("CLICK_CORE_PATH", "/app/src/click/core.py"))
text = path.read_text()


def replace_once(old: str, new: str, description: str) -> None:
    global text
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"expected one {description} anchor, found {count}")
    text = text.replace(old, new)


replace_once(
    '''    :param epilog: like the help string but it's printed at the end of the
                   help page after everything else.
    :param short_help: the short help to use for this command.  This is
''',
    '''    :param epilog: like the help string but it's printed at the end of the
                   help page after everything else.
    :param help_sections: an ordered sequence of ``(heading, text)`` pairs
                          to add after the built-in help sections.
    :param short_help: the short help to use for this command.  This is
''',
    "command help sections documentation",
)

replace_once(
    '''    deprecated: bool | str

    def __init__(
''',
    '''    deprecated: bool | str
    help_sections: tuple[tuple[str, str], ...]

    def __init__(
''',
    "command help sections attribute",
)

replace_once(
    '''        hidden: bool = False,
        deprecated: bool | str = False,
    ) -> None:
''',
    '''        hidden: bool = False,
        deprecated: bool | str = False,
        help_sections: cabc.Sequence[tuple[str, str]] = (),
    ) -> None:
''',
    "command help sections parameter",
)

replace_once(
    '''        self.hidden = hidden
        self.deprecated = deprecated

    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:
''',
    '''        self.hidden = hidden
        self.deprecated = deprecated
        if isinstance(help_sections, (str, bytes)) or not isinstance(
            help_sections, cabc.Sequence
        ):
            raise TypeError(
                "help_sections must be a sequence of (heading, text) pairs"
            )

        validated_help_sections = []
        for index, section in enumerate(help_sections):
            if (
                isinstance(section, (str, bytes))
                or not isinstance(section, cabc.Sequence)
                or len(section) != 2
            ):
                raise TypeError(
                    f"help_sections[{index}] must be a (heading, text) pair"
                )
            heading, section_text = section
            if not isinstance(heading, str):
                raise TypeError(
                    f"help_sections[{index}] heading must be a string"
                )
            if not heading.strip():
                raise ValueError(
                    f"help_sections[{index}] heading must not be empty"
                )
            if not isinstance(section_text, str):
                raise TypeError(f"help_sections[{index}] text must be a string")
            validated_help_sections.append((heading, section_text))

        self.help_sections = tuple(validated_help_sections)

    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:
''',
    "command help sections validation",
)

replace_once(
    '''        self.format_arguments(ctx, formatter)
        self.format_options(ctx, formatter)
        self.format_epilog(ctx, formatter)
''',
    '''        self.format_arguments(ctx, formatter)
        self.format_options(ctx, formatter)
        self.format_help_sections(ctx, formatter)
        self.format_epilog(ctx, formatter)
''',
    "command help section position",
)

replace_once(
    '''        -   :meth:`format_arguments`
        -   :meth:`format_options`
        -   :meth:`format_epilog`
''',
    '''        -   :meth:`format_arguments`
        -   :meth:`format_options`
        -   :meth:`format_help_sections`
        -   :meth:`format_epilog`
''',
    "command help format documentation",
)

replace_once(
    '''        if opts:
            with formatter.section(_("Options")):
                formatter.write_dl(opts)

    def format_arguments(self, ctx: Context, formatter: HelpFormatter) -> None:
''',
    '''        if opts:
            with formatter.section(_("Options")):
                formatter.write_dl(opts)

    def format_help_sections(self, ctx: Context, formatter: HelpFormatter) -> None:
        """Writes custom help sections after built-in sections."""
        for heading, text in self.help_sections:
            with formatter.section(heading):
                formatter.write_text(text)

    def format_arguments(self, ctx: Context, formatter: HelpFormatter) -> None:
''',
    "command custom section formatter",
)

path.write_text(text)
PY

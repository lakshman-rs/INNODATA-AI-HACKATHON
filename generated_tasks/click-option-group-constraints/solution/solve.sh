#!/bin/bash
set -e

python3 - <<'PY'
import os
from pathlib import Path

core_path = Path(os.environ.get("CLICK_CORE_PATH", "/app/src/click/core.py"))


def replace_once(path: Path, old: str, new: str, description: str) -> None:
    text = path.read_text()
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"expected one {description} anchor, found {count}")
    path.write_text(text.replace(old, new))


replace_once(
    core_path,
    '''class Command:
''',
    '''class OptionGroup:
    """Constraints for a set of options on a command.

    :param name: a label used in usage errors.
    :param options: unique Click parameter names, not option spellings.
    :param required: require at least one option to be explicitly supplied.
    :param mutually_exclusive: allow at most one option to be supplied.
    """

    name: str
    options: tuple[str, ...]
    required: bool
    mutually_exclusive: bool

    def __init__(
        self,
        name: str,
        options: cabc.Sequence[str],
        *,
        required: bool = False,
        mutually_exclusive: bool = False,
    ) -> None:
        if not isinstance(name, str):
            raise TypeError("option group name must be a string")
        if not name.strip():
            raise ValueError("option group name must not be empty")
        if isinstance(options, (str, bytes)) or not isinstance(
            options, cabc.Sequence
        ):
            raise TypeError("option group options must be a sequence of names")
        if len(options) < 2:
            raise ValueError("option group must contain at least two options")
        if not all(isinstance(option, str) for option in options):
            raise TypeError("option group options must be strings")
        if any(not option.strip() for option in options):
            raise ValueError("option group option names must not be empty")
        if len(set(options)) != len(options):
            raise ValueError("option group option names must be unique")
        if not isinstance(required, bool):
            raise TypeError("option group required must be a bool")
        if not isinstance(mutually_exclusive, bool):
            raise TypeError("option group mutually_exclusive must be a bool")
        if not required and not mutually_exclusive:
            raise ValueError("option group must define at least one constraint")

        self.name = name
        self.options = tuple(options)
        self.required = required
        self.mutually_exclusive = mutually_exclusive


class Command:
''',
    "public OptionGroup class",
)

replace_once(
    core_path,
    '''    :param deprecated: If ``True`` or non-empty string, issues a message
                        indicating that the command is deprecated and highlights
                        its deprecation in --help. The message can be customized
                        by using a string as the value.
''',
    '''    :param deprecated: If ``True`` or non-empty string, issues a message
                        indicating that the command is deprecated and highlights
                        its deprecation in --help. The message can be customized
                        by using a string as the value.
    :param option_groups: groups of options with required or mutual exclusion
                          constraints.
''',
    "Command option group documentation",
)

replace_once(
    core_path,
    '''    deprecated: bool | str

    def __init__(
''',
    '''    deprecated: bool | str
    option_groups: tuple[OptionGroup, ...]
    _option_group_members: list[tuple[OptionGroup, tuple[Option, ...]]]

    def __init__(
''',
    "Command option group attributes",
)

replace_once(
    core_path,
    '''        hidden: bool = False,
        deprecated: bool | str = False,
    ) -> None:
''',
    '''        hidden: bool = False,
        deprecated: bool | str = False,
        option_groups: cabc.Sequence[OptionGroup] = (),
    ) -> None:
''',
    "Command option_groups parameter",
)

replace_once(
    core_path,
    '''        self.hidden = hidden
        self.deprecated = deprecated

    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:
''',
    '''        self.hidden = hidden
        self.deprecated = deprecated
        if isinstance(option_groups, (str, bytes)) or not isinstance(
            option_groups, cabc.Sequence
        ):
            raise TypeError("option_groups must be a sequence of OptionGroup instances")

        self.option_groups = tuple(option_groups)
        self._option_group_members = []
        seen_group_names = set()
        all_params: dict[str, list[Parameter]] = {}
        option_params: dict[str, list[Option]] = {}

        for param in self.params:
            all_params.setdefault(param.name, []).append(param)
            if isinstance(param, Option):
                option_params.setdefault(param.name, []).append(param)

        for group in self.option_groups:
            if not isinstance(group, OptionGroup):
                raise TypeError("option_groups entries must be OptionGroup instances")
            if group.name in seen_group_names:
                raise ValueError(f"duplicate option group name {group.name!r}")
            seen_group_names.add(group.name)
            members = []

            for name in group.options:
                matching = option_params.get(name, [])
                if not matching:
                    if name in all_params:
                        raise ValueError(
                            f"Option group {group.name!r} member {name!r} "
                            "must be an Option"
                        )
                    raise ValueError(
                        f"Option group {group.name!r} refers to unknown option {name!r}"
                    )
                if len(matching) > 1:
                    raise ValueError(
                        f"Option group {group.name!r} member {name!r} is ambiguous"
                    )
                members.append(matching[0])

            self._option_group_members.append((group, tuple(members)))

    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:
''',
    "Command option group validation",
)

replace_once(
    core_path,
    '''        ctx.args = args
        ctx._opt_prefixes.update(parser._opt_prefixes)
''',
    '''        if not ctx.resilient_parsing:
            self._validate_option_groups(ctx)

        ctx.args = args
        ctx._opt_prefixes.update(parser._opt_prefixes)
''',
    "post-parse option group validation call",
)

replace_once(
    core_path,
    '''    def parse_args(self, ctx: Context, args: list[str]) -> list[str]:
        if not args and self.no_args_is_help and not ctx.resilient_parsing:
            raise NoArgsIsHelpError(ctx)

        parser = self.make_parser(ctx)
''',
    '''    def _validate_option_groups(self, ctx: Context) -> None:
        for group, members in self._option_group_members:
            supplied = []

            for option in members:
                source = ctx.get_parameter_source(option.name)
                if source is not None and source < ParameterSource.DEFAULT_MAP:
                    supplied.append(option)

            if group.required and not supplied:
                options = ", ".join(option.get_error_hint(ctx) for option in members)
                ctx.fail(
                    f"Option group {group.name!r} requires at least one of: {options}."
                )

            if group.mutually_exclusive and len(supplied) > 1:
                options = ", ".join(
                    option.get_error_hint(ctx) for option in supplied
                )
                ctx.fail(
                    f"Option group {group.name!r} allows at most one option, "
                    f"but multiple were explicitly supplied: {options}."
                )

    def parse_args(self, ctx: Context, args: list[str]) -> list[str]:
        if not args and self.no_args_is_help and not ctx.resilient_parsing:
            raise NoArgsIsHelpError(ctx)

        parser = self.make_parser(ctx)
''',
    "post-parse option group validator",
)

init_path = core_path.parent / "__init__.py"
replace_once(
    init_path,
    "from .core import Option as Option\n",
    "from .core import Option as Option\nfrom .core import OptionGroup as OptionGroup\n",
    "public click.OptionGroup export",
)
PY

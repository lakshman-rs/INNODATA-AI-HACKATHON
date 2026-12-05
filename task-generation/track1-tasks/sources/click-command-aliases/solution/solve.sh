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
    "        #: The registered subcommands by their exported names.\n        self.commands = commands\n",
    "        #: The registered subcommands by their exported names.\n"
    "        self.commands = commands\n"
    "        self._aliases: dict[str, str] = {}\n",
    "Group.__init__ self.commands",
)

replace_once(
    '''    def add_command(self, cmd: Command, name: str | None = None) -> None:
        """Registers another :class:`Command` with this group.  If the name
        is not provided, the name of the command is used.
        """
        name = name or cmd.name
        if name is None:
            raise TypeError("Command has no name.")
        _check_nested_chain(self, name, cmd, register=True)
        self.commands[name] = cmd''',
    '''    def add_command(
        self,
        cmd: Command,
        name: str | None = None,
        aliases: cabc.Iterable[str] = (),
    ) -> None:
        """Registers another :class:`Command` with this group.  If the name
        is not provided, the name of the command is used.
        """
        name = name or cmd.name
        if name is None:
            raise TypeError("Command has no name.")
        if isinstance(aliases, (str, bytes)) or not isinstance(aliases, cabc.Iterable):
            raise TypeError("aliases must be an iterable of strings.")
        validated_aliases: list[str] = []
        for alias in aliases:
            if not isinstance(alias, str):
                raise TypeError("Each command alias must be a string.")
            if not alias or not alias.strip() or alias != alias.strip():
                raise ValueError(f"Invalid command alias {alias!r}.")
            if alias == name:
                raise ValueError(f"Alias {alias!r} cannot match canonical command name.")
            if alias in validated_aliases:
                raise ValueError(f"Duplicate command alias {alias!r}.")
            if alias in self.commands or alias in self._aliases:
                raise ValueError(f"Command or alias {alias!r} is already registered.")
            validated_aliases.append(alias)
        if name in self._aliases:
            raise ValueError(f"Command name {name!r} conflicts with an existing alias.")
        _check_nested_chain(self, name, cmd, register=True)
        self.commands[name] = cmd
        for alias in validated_aliases:
            self._aliases[alias] = name''',
    "Group.add_command",
)

replace_once(
    '''        def decorator(f: t.Callable[..., t.Any]) -> Command:
            cmd: Command = command(*args, **kwargs)(f)
            self.add_command(cmd)
            return cmd''',
    '''        aliases = kwargs.pop("aliases", ())

        def decorator(f: t.Callable[..., t.Any]) -> Command:
            cmd: Command = command(*args, **kwargs)(f)
            self.add_command(cmd, aliases=aliases)
            return cmd''',
    "Group.command decorator",
)

replace_once(
    '''        def decorator(f: t.Callable[..., t.Any]) -> Group:
            cmd: Group = group(*args, **kwargs)(f)
            self.add_command(cmd)
            return cmd''',
    '''        aliases = kwargs.pop("aliases", ())

        def decorator(f: t.Callable[..., t.Any]) -> Group:
            cmd: Group = group(*args, **kwargs)(f)
            self.add_command(cmd, aliases=aliases)
            return cmd''',
    "Group.group decorator",
)

replace_once(
    '''    def get_command(self, ctx: Context, cmd_name: str) -> Command | None:
        """Given a context and a command name, this returns a :class:`Command`
        object if it exists or returns ``None``.
        """
        return self.commands.get(cmd_name)''',
    '''    def get_command(self, ctx: Context, cmd_name: str) -> Command | None:
        """Given a context and a command name, this returns a :class:`Command`
        object if it exists or returns ``None``.
        """
        canonical = self._aliases.get(cmd_name, cmd_name)
        return self.commands.get(canonical)''',
    "Group.get_command",
)

replace_once(
    '''        # allow for 3 times the default spacing
        if len(commands):
            limit = formatter.width - 6 - max(len(cmd[0]) for cmd in commands)

            rows = []
            for subcommand, cmd in commands:
                help = cmd.get_short_help_str(limit)
                rows.append((subcommand, help))''',
    '''        # allow for 3 times the default spacing
        if len(commands):
            alias_map: dict[str, list[str]] = {}
            for alias, target in self._aliases.items():
                alias_map.setdefault(target, []).append(alias)

            display_names = [
                f"{subcommand} ({', '.join(alias_map[subcommand])})"
                if subcommand in alias_map
                else subcommand
                for subcommand, _ in commands
            ]
            limit = formatter.width - 6 - max(len(label) for label in display_names)

            rows = []
            for (subcommand, cmd), label in zip(commands, display_names):
                help = cmd.get_short_help_str(limit)
                rows.append((label, help))''',
    "Group.format_commands",
)

path.write_text(text, encoding="utf-8")
PY

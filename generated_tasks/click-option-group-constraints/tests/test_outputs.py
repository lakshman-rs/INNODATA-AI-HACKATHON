import pytest

import click
from click.testing import CliRunner


@pytest.fixture
def runner():
    return CliRunner()


def test_required_group_requires_explicit_member_even_with_default(runner):
    command = click.Command(
        "cli",
        params=[
            click.Option(["--file"], default="from-default"),
            click.Option(["--stdin"], is_flag=True),
        ],
        option_groups=[
            click.OptionGroup("input source", ("file", "stdin"), required=True)
        ],
    )

    result = runner.invoke(command)
    assert result.exit_code == 2
    assert "Option group 'input source'" in result.output
    assert "at least one" in result.output
    assert "--file" in result.output
    assert "--stdin" in result.output

    default_map_result = runner.invoke(
        command, default_map={"file": "from-default-map"}
    )
    assert default_map_result.exit_code == 2
    assert "at least one" in default_map_result.output


def test_required_group_accepts_environment_value(runner):
    @click.command(
        option_groups=[
            click.OptionGroup("input source", ("file", "stdin"), required=True)
        ]
    )
    @click.option("--file", envvar="INPUT_FILE")
    @click.option("--stdin", is_flag=True)
    def cli(file, stdin):
        click.echo(file)

    result = runner.invoke(cli, [], env={"INPUT_FILE": "input.txt"})
    assert result.exit_code == 0
    assert result.output == "input.txt\n"


def test_required_group_accepts_prompt_value(runner):
    @click.command(
        option_groups=[
            click.OptionGroup("input source", ("file", "stdin"), required=True)
        ]
    )
    @click.option("--file", prompt=True)
    @click.option("--stdin", is_flag=True)
    def cli(file, stdin):
        click.echo(file)

    result = runner.invoke(cli, [], input="prompted.txt\n")
    assert result.exit_code == 0
    assert result.output.endswith("prompted.txt\n")


def test_required_group_counts_explicit_false_flag(runner):
    command = click.Command(
        "cli",
        params=[
            click.Option(
                ["--disable-cache"],
                is_flag=True,
                flag_value=False,
                default=False,
            ),
            click.Option(["--enable-cache"], is_flag=True),
        ],
        option_groups=[
            click.OptionGroup(
                "cache setting", ("disable_cache", "enable_cache"), required=True
            )
        ],
        callback=lambda disable_cache, enable_cache: click.echo(
            repr(disable_cache)
        ),
    )

    result = runner.invoke(command, ["--disable-cache"])
    assert result.exit_code == 0
    assert result.output == "False\n"


def test_mutually_exclusive_group_rejects_multiple_members(runner):
    called = []
    command = click.Command(
        "cli",
        params=[
            click.Option(["--file"]),
            click.Option(["--stdin"], is_flag=True),
        ],
        option_groups=[
            click.OptionGroup(
                "input source",
                ("file", "stdin"),
                mutually_exclusive=True,
            )
        ],
        callback=lambda file, stdin: called.append((file, stdin)),
    )

    result = runner.invoke(command, ["--file", "input.txt", "--stdin"])
    assert result.exit_code == 2
    assert "Option group 'input source'" in result.output
    assert "at most one" in result.output
    assert "--file" in result.output
    assert "--stdin" in result.output
    assert called == []

    no_option = runner.invoke(command)
    assert no_option.exit_code == 0

    one_option = runner.invoke(command, ["--file", "input.txt"])
    assert one_option.exit_code == 0
    assert len(called) == 2


def test_required_mutually_exclusive_group_requires_exactly_one(runner):
    command = click.Command(
        "cli",
        params=[
            click.Option(["--file"]),
            click.Option(["--stdin"], is_flag=True),
        ],
        option_groups=[
            click.OptionGroup(
                "input source",
                ("file", "stdin"),
                required=True,
                mutually_exclusive=True,
            )
        ],
        callback=lambda file, stdin: click.echo(file or stdin),
    )

    missing = runner.invoke(command)
    assert missing.exit_code == 2
    assert "requires at least one" in missing.output

    one = runner.invoke(command, ["--stdin"])
    assert one.exit_code == 0

    multiple = runner.invoke(command, ["--file", "input.txt", "--stdin"])
    assert multiple.exit_code == 2
    assert "at most one" in multiple.output


def test_option_groups_do_not_add_help_headings(runner):
    command = click.Command(
        "cli",
        params=[
            click.Option(["--file"], help="Read from a file."),
            click.Option(["--stdin"], is_flag=True, help="Read from stdin."),
        ],
        option_groups=[
            click.OptionGroup(
                "input source",
                ("file", "stdin"),
                mutually_exclusive=True,
            )
        ],
    )

    result = runner.invoke(command, ["--help"])
    assert result.exit_code == 0
    assert "Options:" in result.output
    assert "--file" in result.output
    assert "--stdin" in result.output
    assert "input source:" not in result.output


def test_option_group_rejects_invalid_definitions():
    with pytest.raises(TypeError, match="name"):
        click.OptionGroup(1, ("file", "stdin"), required=True)

    with pytest.raises(ValueError, match="name"):
        click.OptionGroup(" ", ("file", "stdin"), required=True)

    with pytest.raises(TypeError, match="options"):
        click.OptionGroup("input", "file", required=True)

    with pytest.raises(ValueError, match="at least two"):
        click.OptionGroup("input", ("file",), required=True)

    with pytest.raises(ValueError, match="unique"):
        click.OptionGroup("input", ("file", "file"), required=True)

    with pytest.raises(TypeError, match="required"):
        click.OptionGroup("input", ("file", "stdin"), required=1)

    with pytest.raises(TypeError, match="mutually_exclusive"):
        click.OptionGroup(
            "input", ("file", "stdin"), mutually_exclusive=1
        )

    with pytest.raises(ValueError, match="constraint"):
        click.OptionGroup("input", ("file", "stdin"))

    with pytest.raises(TypeError, match="option_groups"):
        click.Command("cli", option_groups="not a sequence")

    with pytest.raises(TypeError, match="OptionGroup"):
        click.Command("cli", option_groups=[object()])

    with pytest.raises(ValueError, match="unknown option"):
        click.Command(
            "cli",
            params=[click.Option(["--file"])],
            option_groups=[
                click.OptionGroup("input", ("file", "stdin"), required=True)
            ],
        )

    with pytest.raises(ValueError, match="must be an Option"):
        click.Command(
            "cli",
            params=[click.Argument(["file"])],
            option_groups=[
                click.OptionGroup("input", ("file", "stdin"), required=True)
            ],
        )

    with pytest.raises(ValueError, match="ambiguous"):
        click.Command(
            "cli",
            params=[
                click.Option(["--file", "source"]),
                click.Option(["--stdin", "source"]),
            ],
            option_groups=[
                click.OptionGroup("input", ("source", "stdin"), required=True)
            ],
        )


def test_command_without_groups_preserves_existing_behavior(runner):
    @click.command()
    @click.option("--value", required=True)
    def cli(value):
        click.echo(value)

    result = runner.invoke(cli, ["--value", "unchanged"])
    assert result.exit_code == 0
    assert result.output == "unchanged\n"

    help_result = runner.invoke(cli, ["--help"])
    assert help_result.exit_code == 0
    assert "Options:" in help_result.output
    assert "--value" in help_result.output
    assert "option group" not in help_result.output.lower()


def test_feature_switch_options_still_allow_last_option_to_win(runner):
    @click.command()
    @click.option("--upper", "transform", flag_value="upper")
    @click.option("--lower", "transform", flag_value="lower")
    def cli(transform):
        click.echo(transform)

    result = runner.invoke(cli, ["--upper", "--lower"])
    assert result.exit_code == 0
    assert result.output == "lower\n"


def test_dual_boolean_option_pair_remains_unchanged(runner):
    @click.command()
    @click.option("--foo/--no-foo", default=True)
    def cli(foo):
        click.echo(foo)

    result = runner.invoke(cli, ["--no-foo"])
    assert result.exit_code == 0
    assert result.output == "False\n"

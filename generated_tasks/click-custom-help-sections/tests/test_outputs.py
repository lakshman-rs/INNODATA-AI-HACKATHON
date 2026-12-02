import pytest

import click
from click.testing import CliRunner


@pytest.fixture
def runner():
    return CliRunner()


def test_command_help_sections_render_in_order_after_options_before_epilog(runner):
    command = click.Command(
        "cli",
        params=[
            click.Option(["--verbose"], is_flag=True, help="Verbose output.")
        ],
        help_sections=[
            (
                "Examples",
                "This custom description is long enough to wrap at the selected "
                "terminal width.",
            ),
            ("Notes", "The second custom section."),
        ],
        epilog="Epilog text.",
    )

    result = runner.invoke(command, ["--help"], terminal_width=48)
    assert result.exit_code == 0
    output = result.output

    assert output.index("Options:") < output.index("Examples:")
    assert output.index("Examples:") < output.index("Notes:")
    assert output.index("Notes:") < output.index("Epilog text.")
    assert "This custom description is long enough" in output
    assert "terminal width." in output


def test_command_decorator_accepts_help_sections(runner):
    @click.command(
        help_sections=[("Usage examples", "Run cli --value hello.")],
        epilog="End note.",
    )
    @click.option("--value", help="A value.")
    def cli(value):
        click.echo(value)

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert result.output.index("Usage examples:") < result.output.index("End note.")

    result = runner.invoke(cli, ["--value", "hello"])
    assert result.exit_code == 0
    assert result.output == "hello\n"


def test_group_help_sections_render_after_commands_before_epilog(runner):
    @click.group(
        help_sections=[("Group notes", "Choose a command from the list above.")],
        epilog="Group epilog.",
    )
    def cli():
        pass

    @cli.command()
    def child():
        """A child command."""

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    output = result.output

    assert output.index("Commands:") < output.index("Group notes:")
    assert output.index("Group notes:") < output.index("Group epilog.")
    assert "child" in output


def test_help_sections_reject_invalid_values():
    with pytest.raises(TypeError, match="help_sections"):
        click.Command("cli", help_sections="not a sequence of pairs")

    with pytest.raises(TypeError, match=r"help_sections\[0\]"):
        click.Command("cli", help_sections=[("Only one value",)])

    with pytest.raises(TypeError, match="heading"):
        click.Command("cli", help_sections=[(1, "Text")])

    with pytest.raises(ValueError, match="heading"):
        click.Command("cli", help_sections=[("  ", "Text")])

    with pytest.raises(TypeError, match="text"):
        click.Command("cli", help_sections=[("Heading", None)])


def test_help_output_without_custom_sections_is_unchanged(runner):
    @click.command()
    @click.option("--verbose", is_flag=True, help="Verbose output.")
    def cli(verbose):
        click.echo(verbose)

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert result.output.splitlines() == [
        "Usage: cli [OPTIONS]",
        "",
        "Options:",
        "  --verbose  Verbose output.",
        "  --help     Show this message and exit.",
    ]


def test_options_and_command_invocation_are_unchanged(runner):
    @click.command()
    @click.option("--value", required=True)
    def cli(value):
        click.echo(f"value={value}")

    result = runner.invoke(cli, ["--value", "expected"])
    assert result.exit_code == 0
    assert result.output == "value=expected\n"

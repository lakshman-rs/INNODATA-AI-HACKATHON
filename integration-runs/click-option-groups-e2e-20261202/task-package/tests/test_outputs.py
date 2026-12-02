import click
import pytest
from click.testing import CliRunner


@pytest.fixture
def runner():
    return CliRunner()


def test_named_option_groups_combine_in_parameter_order(runner):
    command = click.Command(
        "cli",
        params=[
            click.Option(
                ["--host"], help="Server host.", help_group="Connection"
            ),
            click.Option(["--verbose"], is_flag=True, help="Verbose output."),
            click.Option(
                ["--token"], help="Access token.", help_group="Security"
            ),
            click.Option(
                ["--port"], type=int, help="Server port.", help_group="Connection"
            ),
        ],
    )

    result = runner.invoke(command, ["--help"])
    assert result.exit_code == 0
    output = result.output

    assert output.count("Connection:") == 1
    assert output.count("Security:") == 1
    assert output.index("Options:") < output.index("Connection:")
    assert (
        output.index("Options:")
        < output.index("--verbose")
        < output.index("Connection:")
    )
    assert output.index("Connection:") < output.index("Security:")
    assert output.index("--host") < output.index("--port")
    assert "--verbose" in output
    assert "--token" in output


def test_option_decorator_accepts_help_group(runner):
    @click.command()
    @click.option("--config", help_group="Configuration", help="Config file.")
    def cli(config):
        click.echo(config)

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "Configuration:" in result.output
    assert "--config" in result.output

    result = runner.invoke(cli, ["--config", "app.toml"])
    assert result.exit_code == 0
    assert result.output == "app.toml\n"


def test_hidden_group_options_are_not_displayed_or_left_as_empty_headings(runner):
    command = click.Command(
        "cli",
        params=[
            click.Option(
                ["--secret"],
                help="Private value.",
                help_group="Private",
                hidden=True,
            ),
            click.Option(
                ["--visible"],
                help="Visible value.",
                help_group="Public",
            ),
        ],
    )

    result = runner.invoke(command, ["--help"])
    assert result.exit_code == 0
    assert "Private:" not in result.output
    assert "--secret" not in result.output
    assert "Public:" in result.output
    assert "--visible" in result.output


def test_ungrouped_help_output_is_unchanged(runner):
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


def test_help_group_validation():
    with pytest.raises(TypeError, match="help_group"):
        click.Option(["--name"], help_group=1)

    with pytest.raises(ValueError, match="help_group"):
        click.Option(["--name"], help_group="")

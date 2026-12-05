import click
from click.testing import CliRunner
import pytest


def test_group_command_decorator_and_add_command_aliases_invoke_target():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["co", "chk"])
    @click.argument("branch")
    def checkout(branch):
        """Switch branches."""
        click.echo(f"checkout:{branch}")

    @click.command()
    def status():
        """Show status."""
        click.echo("status:ok")

    cli.add_command(status, aliases=["st"])

    runner = CliRunner()
    for invoked in ("checkout", "co", "chk"):
        result = runner.invoke(cli, [invoked, "main"])
        assert result.exit_code == 0
        assert result.output.strip() == "checkout:main"

    st_result = runner.invoke(cli, ["st"])
    assert st_result.exit_code == 0
    assert st_result.output.strip() == "status:ok"


def test_group_nested_group_aliases_work():
    @click.group()
    def cli():
        pass

    @cli.group(aliases=["rem"])
    def remote():
        pass

    @remote.command(aliases=["ls"])
    def list_remotes():
        click.echo("origin")

    runner = CliRunner()
    result = runner.invoke(cli, ["rem", "ls"])
    assert result.exit_code == 0
    assert result.output.strip() == "origin"


def test_group_help_displays_aliases_without_duplicate_rows():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["co", "chk"])
    def checkout():
        """Switch branches."""

    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "checkout (co, chk)" in result.output
    assert result.output.count("Switch branches.") == 1


def test_group_rejects_invalid_and_colliding_aliases():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["co"])
    def checkout():
        pass

    with pytest.raises(TypeError):
        cli.add_command(click.Command("bad"), aliases="co")

    with pytest.raises(ValueError):
        cli.add_command(click.Command("empty"), aliases=[""])

    with pytest.raises(ValueError):
        cli.add_command(click.Command("dup"), aliases=["co"])

    with pytest.raises(ValueError):
        cli.add_command(click.Command("co"))


def test_group_without_aliases_preserves_help_and_invocation():
    @click.group()
    def cli():
        pass

    @cli.command()
    def info():
        """Show info."""
        click.echo("info")

    runner = CliRunner()
    help_result = runner.invoke(cli, ["--help"])
    assert help_result.exit_code == 0
    assert "info" in help_result.output
    assert "(" not in help_result.output.split("Commands:")[-1]

    run_result = runner.invoke(cli, ["info"])
    assert run_result.exit_code == 0
    assert run_result.output.strip() == "info"

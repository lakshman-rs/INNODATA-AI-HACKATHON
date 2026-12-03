from decimal import Decimal
import click
from click.testing import CliRunner
import pytest


def test_result_clean_properties_strip_ansi_without_mutating_originals():
    @click.command()
    def cli():
        click.secho("ok-out", fg="green")
        click.secho("warn-err", fg="red", err=True)

    runner = CliRunner()
    res = runner.invoke(cli, [], color=True)
    assert res.exit_code == 0
    assert "\x1b[" in res.stdout
    assert "\x1b[" in res.stderr
    assert "\x1b[" in res.output
    assert res.clean_stdout.strip() == "ok-out"
    assert res.clean_stderr.strip() == "warn-err"
    assert "ok-out" in res.clean_output
    assert "warn-err" in res.clean_output
    assert "\x1b[" not in res.clean_output


def test_result_json_parses_valid_stdout_and_forwards_kwargs():
    @click.command()
    def cli():
        click.echo('{"price": 12.5, "ok": true}')

    res = CliRunner().invoke(cli, [])
    assert res.exit_code == 0
    assert res.json() == {"price": 12.5, "ok": True}
    parsed = res.json(parse_float=Decimal)
    assert parsed["price"] == Decimal("12.5")


def test_result_json_raises_value_error_on_invalid_or_empty_stdout():
    @click.command()
    def cli():
        click.echo("not-json")

    res = CliRunner().invoke(cli, [])
    with pytest.raises(ValueError, match="not valid JSON"):
        res.json()


def test_clirunner_raw_stdout_and_stderr_unchanged():
    @click.command()
    def cli():
        click.echo("hello")
        click.echo("oops", err=True)

    res = CliRunner().invoke(cli, [])
    assert res.exit_code == 0
    assert res.stdout == "hello\n"
    assert res.stderr == "oops\n"

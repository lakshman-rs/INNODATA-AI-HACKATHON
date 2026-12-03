import json
import click
from click.testing import CliRunner
import pytest


def _json_error_formatter(exc, ctx):
    return json.dumps(
        {
            "error": exc.format_message(),
            "exit_code": exc.exit_code,
            "command": ctx.command_path if ctx is not None else None,
        }
    )


def test_context_error_formatter_formats_usage_and_click_exceptions_as_json():
    @click.command(context_settings={"error_formatter": _json_error_formatter})
    @click.option("--count", type=int, required=True)
    def cli(count):
        if count < 0:
            raise click.ClickException("count must be non-negative")
        click.echo(str(count))

    runner = CliRunner()
    usage_res = runner.invoke(cli, ["--count", "abc"])
    assert usage_res.exit_code == 2
    payload = json.loads(usage_res.stderr)
    assert payload["exit_code"] == 2
    assert "not a valid integer" in payload["error"]

    err_res = runner.invoke(cli, ["--count", "-1"])
    assert err_res.exit_code == 1
    payload2 = json.loads(err_res.stderr)
    assert payload2["exit_code"] == 1
    assert payload2["error"] == "count must be non-negative"


def test_context_error_formatter_inherits_to_subcommands():
    @click.group(context_settings={"error_formatter": _json_error_formatter})
    def cli():
        pass

    @cli.command("fail-cmd")
    @click.option("--req", required=True)
    def fail_cmd(req):
        click.echo(req)

    runner = CliRunner()
    res = runner.invoke(cli, ["fail-cmd"])
    assert res.exit_code == 2
    payload = json.loads(res.stderr)
    assert "Missing option '--req'" in payload["error"]
    assert payload["command"].endswith("fail-cmd")


def test_context_rejects_non_callable_error_formatter():
    @click.command()
    def cli():
        pass

    with pytest.raises(TypeError, match="must be callable"):
        click.Context(cli, error_formatter="not-callable")  # type: ignore[arg-type]


def test_non_standalone_mode_still_propagates_exceptions():
    @click.command(context_settings={"error_formatter": _json_error_formatter})
    def cli():
        raise click.ClickException("boom")

    with pytest.raises(click.ClickException, match="boom"):
        cli.main([], standalone_mode=False)


def test_default_error_output_unchanged_without_error_formatter():
    @click.command()
    @click.option("--count", type=int, required=True)
    def cli(count):
        click.echo(str(count))

    runner = CliRunner()
    res = runner.invoke(cli, [])
    assert res.exit_code == 2
    assert "Usage:" in res.stderr
    assert "Error: Missing option '--count'." in res.stderr

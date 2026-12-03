import click
from click.testing import CliRunner
import pytest


def test_choice_aliases_return_canonical_value():
    @click.command()
    @click.option(
        "--format",
        "fmt",
        type=click.Choice(["json", "yaml", "text"], aliases={"js": "json", "yml": "yaml"}),
    )
    def cli(fmt):
        click.echo(fmt)

    runner = CliRunner()
    for arg, expected in (("js", "json"), ("yml", "yaml"), ("text", "text")):
        result = runner.invoke(cli, ["--format", arg])
        assert result.exit_code == 0
        assert result.output.strip() == expected


def test_choice_aliases_respect_case_insensitive_mode():
    @click.command()
    @click.option(
        "--format",
        "fmt",
        type=click.Choice(
            ["JSON", "YAML"],
            case_sensitive=False,
            aliases={"js": "JSON", "yml": "YAML"},
        ),
    )
    def cli(fmt):
        click.echo(fmt)

    runner = CliRunner()
    result = runner.invoke(cli, ["--format", "JS"])
    assert result.exit_code == 0
    assert result.output.strip() == "JSON"


def test_choice_aliases_preserve_metavar_and_invalid_message():
    @click.command()
    @click.option(
        "--format",
        "fmt",
        type=click.Choice(["json", "yaml"], aliases={"jsn": "json"}),
    )
    def cli(fmt):
        click.echo(fmt)

    runner = CliRunner()
    help_res = runner.invoke(cli, ["--help"])
    assert help_res.exit_code == 0
    assert "[json|yaml]" in help_res.output
    assert "jsn" not in help_res.output

    err_res = runner.invoke(cli, ["--format", "xml"])
    assert err_res.exit_code == 2
    assert "'xml' is not one of 'json', 'yaml'" in err_res.output


def test_choice_aliases_validate_mapping_and_targets():
    with pytest.raises(TypeError):
        click.Choice(["json"], aliases=[("js", "json")])  # type: ignore[arg-type]

    with pytest.raises(ValueError):
        click.Choice(["json"], aliases={"": "json"})

    with pytest.raises(ValueError):
        click.Choice(["json"], aliases={"xml": "xml"})

    with pytest.raises(ValueError):
        click.Choice(["json", "js"], aliases={"js": "json"})


def test_choice_without_aliases_preserves_existing_behavior():
    @click.command()
    @click.option("--mode", type=click.Choice(["fast", "slow"], case_sensitive=False))
    def cli(mode):
        click.echo(mode)

    runner = CliRunner()
    ok = runner.invoke(cli, ["--mode", "FAST"])
    assert ok.exit_code == 0
    assert ok.output.strip() == "fast"

    bad = runner.invoke(cli, ["--mode", "medium"])
    assert bad.exit_code == 2

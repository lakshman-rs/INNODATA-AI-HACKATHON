from pathlib import Path
import click
from click.testing import CliRunner
import pytest


def test_path_extensions_accepts_matching_files_and_nonexistent_paths(tmp_path):
    json_file = tmp_path / "config.json"
    json_file.write_text("{}", encoding="utf-8")

    @click.command()
    @click.option("--in-file", type=click.Path(exists=True, extensions=[".json", "yaml"]))
    @click.option("--out-file", type=click.Path(exists=False, extensions=(".json",)))
    def cli(in_file, out_file):
        click.echo(f"{in_file}|{out_file}")

    out_target = tmp_path / "output.JSON"
    res = CliRunner().invoke(cli, ["--in-file", str(json_file), "--out-file", str(out_target)])
    assert res.exit_code == 0
    assert str(json_file) in res.output


def test_path_extensions_rejects_disallowed_suffix(tmp_path):
    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("hi", encoding="utf-8")

    @click.command()
    @click.option("--cfg", type=click.Path(exists=True, extensions=(".json", ".yaml")))
    def cli(cfg):
        click.echo(cfg)

    res = CliRunner().invoke(cli, ["--cfg", str(txt_file)])
    assert res.exit_code == 2
    assert ".json, .yaml" in res.output

    @click.command()
    @click.option("--out", type=click.Path(exists=False, extensions=(".json",)))
    def cli_nonexistent(out):
        click.echo(out)

    res2 = CliRunner().invoke(cli_nonexistent, ["--out", str(tmp_path / "bad.txt")])
    assert res2.exit_code == 2


def test_path_extensions_handles_directories_and_pathlib_path(tmp_path):
    data_file = tmp_path / "data.yaml"
    data_file.write_text("a: 1\n", encoding="utf-8")

    @click.command()
    @click.option(
        "--target",
        type=click.Path(exists=True, dir_okay=True, path_type=Path, extensions=(".yaml",)),
    )
    def cli(target):
        assert isinstance(target, Path)
        click.echo(target.name)

    runner = CliRunner()
    file_res = runner.invoke(cli, ["--target", str(data_file)])
    assert file_res.exit_code == 0
    assert file_res.output.strip() == "data.yaml"

    dir_res = runner.invoke(cli, ["--target", str(tmp_path)])
    assert dir_res.exit_code == 0


def test_path_extensions_case_sensitivity_and_validation(tmp_path):
    upper_file = tmp_path / "DATA.JSON"
    upper_file.write_text("{}", encoding="utf-8")

    @click.command()
    @click.option(
        "--cfg",
        type=click.Path(exists=True, extensions=(".json",), case_sensitive_extensions=True),
    )
    def cli(cfg):
        click.echo(cfg)

    res = CliRunner().invoke(cli, ["--cfg", str(upper_file)])
    assert res.exit_code == 2

    with pytest.raises(TypeError):
        click.Path(extensions=".json")  # type: ignore[arg-type]

    with pytest.raises(ValueError):
        click.Path(extensions=[])


def test_path_without_extensions_preserves_existing_behavior(tmp_path):
    any_file = tmp_path / "anything.bin"
    any_file.write_bytes(b"123")

    @click.command()
    @click.option("--p", type=click.Path(exists=True, path_type=Path))
    def cli(p):
        click.echo(p.name)

    res = CliRunner().invoke(cli, ["--p", str(any_file)])
    assert res.exit_code == 0
    assert res.output.strip() == "anything.bin"

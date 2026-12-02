import pytest

import click


def test_custom_formatter_changes_choice_and_default_prompt(monkeypatch, capsys):
    captured = {}

    def capture(prompt_text):
        captured["prompt"] = prompt_text
        return "[choose] "

    result_holder = {}

    def fake_input(prompt_text):
        result_holder["prompt"] = prompt_text
        return "blue"

    monkeypatch.setattr("click.termui.visible_prompt_func", fake_input)

    result = click.prompt(
        "Choose a colour",
        type=click.Choice(["red", "blue"]),
        default="red",
        prompt_formatter=capture,
    )

    assert result == "blue"
    assert captured["prompt"] == "Choose a colour (red, blue) [red]: "
    assert result_holder["prompt"] == "[choose] "
    capsys.readouterr()


def test_custom_formatter_is_applied_to_confirmation(monkeypatch):
    calls = []

    def capture(prompt_text):
        calls.append(prompt_text)
        return f"<{prompt_text}>"

    responses = iter(["secret", "secret"])

    monkeypatch.setattr(
        "click.termui.visible_prompt_func",
        lambda prompt_text: next(responses),
    )

    result = click.prompt(
        "Password",
        hide_input=False,
        confirmation_prompt=True,
        prompt_formatter=capture,
    )

    assert result == "secret"
    assert calls == ["Password: ", "Repeat for confirmation: "]


def test_hidden_input_preserves_masking_with_formatter(monkeypatch, capsys):
    monkeypatch.setattr(
        "click.termui.hidden_prompt_func",
        lambda prompt_text: "12",
    )

    result = click.prompt(
        "Password",
        hide_input=True,
        type=click.IntRange(10, 20),
        prompt_formatter=lambda prompt_text: f"[{prompt_text}]",
    )

    assert result == 12
    capsys.readouterr()


@pytest.mark.parametrize("formatter", [None, "not callable"])
def test_formatter_validation(formatter):
    if formatter is None:
        return

    with pytest.raises(TypeError, match="prompt_formatter must be callable"):
        click.prompt("Name", prompt_formatter=formatter)


def test_formatter_must_return_string(monkeypatch):
    monkeypatch.setattr("click.termui.visible_prompt_func", lambda prompt_text: "Ada")

    with pytest.raises(TypeError, match="prompt_formatter must return a string"):
        click.prompt("Name", prompt_formatter=lambda prompt_text: 123)


def test_default_output_without_formatter(monkeypatch):
    received = []
    monkeypatch.setattr(
        "click.termui.visible_prompt_func",
        lambda prompt_text: received.append(prompt_text) or "blue",
    )

    result = click.prompt(
        "Choose a colour",
        type=click.Choice(["red", "blue"]),
        default="red",
    )

    assert result == "blue"
    assert received == ["Choose a colour (red, blue) [red]: "]


def test_validation_retry_and_custom_formatter(monkeypatch, capsys):
    responses = iter(["green", "blue"])
    monkeypatch.setattr(
        "click.termui.visible_prompt_func",
        lambda prompt_text: next(responses),
    )

    result = click.prompt(
        "Choose",
        type=click.Choice(["red", "blue"]),
        prompt_formatter=lambda prompt_text: f"* {prompt_text}",
    )

    assert result == "blue"
    out, _ = capsys.readouterr()
    assert "not one of" in out.lower()

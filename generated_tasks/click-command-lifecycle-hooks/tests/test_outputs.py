import pytest

import click
from click.testing import CliRunner


@pytest.fixture
def runner():
    return CliRunner()


def test_command_hooks_run_in_registration_order_and_preserve_result(runner):
    events = []

    command = click.Command(
        "cli",
        callback=lambda: (events.append("callback"), "result")[1],
        before_hooks=(
            lambda ctx: events.append("before-1"),
            lambda ctx: events.append("before-2"),
        ),
        after_hooks=(
            lambda ctx, result: events.append(("after-1", result)),
            lambda ctx, result: events.append(("after-2", result)),
        ),
    )

    result = runner.invoke(command, [], standalone_mode=False)

    assert result.return_value == "result"
    assert events == [
        "before-1",
        "before-2",
        "callback",
        ("after-1", "result"),
        ("after-2", "result"),
    ]


def test_command_decorator_accepts_hooks(runner):
    events = []

    @click.command(before_hooks=(lambda ctx: events.append("before"),))
    @click.option("--value")
    def cli(value):
        events.append(("callback", value))
        return value

    result = runner.invoke(cli, ["--value", "value"], standalone_mode=False)

    assert result.return_value == "value"
    assert events == ["before", ("callback", "value")]


def test_context_invoke_runs_target_command_hooks(runner):
    events = []
    target = click.Command(
        "target",
        callback=lambda value: value,
        params=[click.Option(["--value"])],
        before_hooks=(lambda ctx: events.append(ctx.info_name),),
        after_hooks=(lambda ctx, result: events.append(result),),
    )

    @click.command()
    @click.pass_context
    def cli(ctx):
        return ctx.invoke(target, value="invoked")

    result = runner.invoke(cli, [], standalone_mode=False)

    assert result.return_value == "invoked"
    assert events == ["target", "invoked"]


def test_error_hooks_run_for_callback_failure_and_after_hooks_are_skipped(runner):
    events = []
    failure = ValueError("callback failed")

    def fail():
        events.append("callback")
        raise failure

    command = click.Command(
        "cli",
        callback=fail,
        before_hooks=(lambda ctx: events.append("before"),),
        after_hooks=(lambda ctx, result: events.append("after"),),
        error_hooks=(lambda ctx, exc: events.append(exc),),
    )

    result = runner.invoke(command, [], standalone_mode=False)

    assert result.exception is failure
    assert events == ["before", "callback", failure]


def test_before_hook_failure_skips_command_and_runs_error_hooks(runner):
    events = []
    failure = RuntimeError("before failed")

    def before(ctx):
        events.append("before")
        raise failure

    command = click.Command(
        "cli",
        callback=lambda: events.append("callback"),
        before_hooks=(before,),
        error_hooks=(lambda ctx, exc: events.append(exc),),
    )

    result = runner.invoke(command, [], standalone_mode=False)

    assert result.exception is failure
    assert events == ["before", failure]


def test_after_hook_failure_runs_error_hooks_and_propagates(runner):
    events = []
    failure = RuntimeError("after failed")

    def fail_after(ctx, result):
        events.append(("after-1", result))
        raise failure

    command = click.Command(
        "cli",
        callback=lambda: "result",
        after_hooks=(
            fail_after,
            lambda ctx, result: events.append(("after-2", result)),
        ),
        error_hooks=(lambda ctx, exc: events.append(("error", exc)),),
    )

    result = runner.invoke(command, [], standalone_mode=False)

    assert result.exception is failure
    assert events == [("after-1", "result"), ("error", failure)]


def test_error_hook_failure_replaces_original_with_exception_context(runner):
    original = ValueError("callback failed")
    hook_failure = RuntimeError("error hook failed")
    events = []

    def fail():
        raise original

    def fail_error(ctx, exc):
        events.append(("error-1", exc))
        raise hook_failure

    command = click.Command(
        "cli",
        callback=fail,
        error_hooks=(
            fail_error,
            lambda ctx, exc: events.append(("error-2", exc)),
        ),
    )

    result = runner.invoke(command, [], standalone_mode=False)

    assert result.exception is hook_failure
    assert hook_failure.__context__ is original
    assert events == [("error-1", original)]


def test_argument_parsing_errors_do_not_run_hooks(runner):
    events = []

    @click.command(error_hooks=(lambda ctx, exc: events.append(exc),))
    @click.option("--required", required=True)
    def cli(required):
        pass

    result = runner.invoke(cli, [], standalone_mode=False)

    assert isinstance(result.exception, click.ClickException)
    assert events == []


def test_nested_argument_parsing_errors_do_not_run_error_hooks(runner):
    events = []

    @click.group(
        before_hooks=(lambda ctx: events.append("parent-before"),),
        after_hooks=(lambda ctx, result: events.append("parent-after"),),
        error_hooks=(lambda ctx, exc: events.append("parent-error"),),
    )
    def cli():
        events.append("parent-callback")

    @cli.command(
        before_hooks=(lambda ctx: events.append("child-before"),),
        error_hooks=(lambda ctx, exc: events.append("child-error"),),
    )
    @click.option("--required", required=True)
    def child(required):
        pass

    result = runner.invoke(cli, ["child"], standalone_mode=False)

    assert isinstance(result.exception, click.ClickException)
    assert events == ["parent-before", "parent-callback"]


def test_command_without_hooks_preserves_return_and_context_cleanup(runner):
    events = []

    @click.command()
    @click.pass_context
    def cli(ctx):
        ctx.call_on_close(lambda: events.append("close"))
        events.append("callback")
        return 42

    result = runner.invoke(cli, [], standalone_mode=False)

    assert result.return_value == 42
    assert events == ["callback", "close"]


def test_group_decorator_hooks_wrap_child_and_result_callback(runner):
    events = []

    @click.group(
        before_hooks=(lambda ctx: events.append("group-before"),),
        after_hooks=(lambda ctx, result: events.append(("group-after", result)),),
    )
    def cli():
        events.append("group-callback")

    @cli.result_callback()
    def process_result(result):
        events.append(("result-callback", result))
        return f"{result}!"

    @cli.command(
        before_hooks=(lambda ctx: events.append("child-before"),),
        after_hooks=(lambda ctx, result: events.append(("child-after", result)),),
    )
    def child():
        events.append("child-callback")
        return "child"

    result = runner.invoke(cli, ["child"], standalone_mode=False)

    assert result.return_value == "child!"
    assert events == [
        "group-before",
        "group-callback",
        "child-before",
        "child-callback",
        ("child-after", "child"),
        ("result-callback", "child"),
        ("group-after", "child!"),
    ]


def test_direct_chained_group_runs_child_hooks_in_order(runner):
    events = []

    def result_callback(results):
        events.append(("result-callback", results))
        return results

    group = click.Group(
        "cli",
        commands=[
            click.Command(
                "first",
                callback=lambda: (events.append("first-callback"), "first")[1],
                before_hooks=(lambda ctx: events.append("first-before"),),
                after_hooks=(
                    lambda ctx, result: events.append(("first-after", result)),
                ),
            ),
            click.Command(
                "second",
                callback=lambda: (events.append("second-callback"), "second")[1],
                before_hooks=(lambda ctx: events.append("second-before"),),
                after_hooks=(
                    lambda ctx, result: events.append(("second-after", result)),
                ),
            ),
        ],
        chain=True,
        callback=lambda: events.append("group-callback"),
        result_callback=result_callback,
        before_hooks=(lambda ctx: events.append("group-before"),),
        after_hooks=(lambda ctx, result: events.append(("group-after", result)),),
    )

    result = runner.invoke(group, ["first", "second"], standalone_mode=False)

    assert result.return_value == ["first", "second"]
    assert events == [
        "group-before",
        "group-callback",
        "first-before",
        "first-callback",
        ("first-after", "first"),
        "second-before",
        "second-callback",
        ("second-after", "second"),
        ("result-callback", ["first", "second"]),
        ("group-after", ["first", "second"]),
    ]


def test_nested_failure_runs_error_hooks_from_child_to_parent(runner):
    events = []
    failure = ValueError("child failed")

    @click.group(
        before_hooks=(lambda ctx: events.append("parent-before"),),
        after_hooks=(lambda ctx, result: events.append("parent-after"),),
        error_hooks=(lambda ctx, exc: events.append("parent-error"),),
    )
    def cli():
        events.append("parent-callback")

    @cli.group(
        before_hooks=(lambda ctx: events.append("group-before"),),
        after_hooks=(lambda ctx, result: events.append("group-after"),),
        error_hooks=(lambda ctx, exc: events.append("group-error"),),
    )
    def nested():
        events.append("group-callback")

    @nested.command(
        before_hooks=(lambda ctx: events.append("child-before"),),
        after_hooks=(lambda ctx, result: events.append("child-after"),),
        error_hooks=(lambda ctx, exc: events.append("child-error"),),
    )
    def fail():
        events.append("child-callback")
        raise failure

    result = runner.invoke(cli, ["nested", "fail"], standalone_mode=False)

    assert result.exception is failure
    assert events == [
        "parent-before",
        "parent-callback",
        "group-before",
        "group-callback",
        "child-before",
        "child-callback",
        "child-error",
        "group-error",
        "parent-error",
    ]


def test_hook_arguments_must_be_sequences_of_callables():
    with pytest.raises(TypeError, match="before_hooks must contain only callables"):
        click.Command("cli", before_hooks=(object(),))

    with pytest.raises(
        TypeError, match="after_hooks must be a sequence of callables"
    ):
        click.Command("cli", after_hooks="not hooks")

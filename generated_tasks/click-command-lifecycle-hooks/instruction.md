# Feature: Command Lifecycle Hooks

## Objective

Add reusable lifecycle hooks to Click commands and groups so applications can
run handlers before execution, after successful execution, and when execution
fails.

## Public API

Add keyword-only `before_hooks`, `after_hooks`, and `error_hooks` sequences to
`click.Command` and `click.Group`. The same arguments must be usable with
`@click.command(...)` and `@click.group(...)`.

```python
import click

def before(ctx):
    click.echo(f"Starting {ctx.command.name}")

def after(ctx, result):
    click.echo(f"Finished with {result}")

def on_error(ctx, error):
    click.echo(f"Command failed: {error}", err=True)

@click.command(
    before_hooks=(before,),
    after_hooks=(after,),
    error_hooks=(on_error,),
)
def cli():
    return "done"
```

Hook signatures are `before(ctx)`, `after(ctx, result)`, and
`error(ctx, exception)`. Hook return values are ignored. Reject a hook
collection that is not a sequence of callables with a clear `TypeError`.

## Execution and error behavior

1. Hooks execute in registration order. Before hooks run after the command's
   arguments have been parsed and before its callback. After hooks run only
   when command execution succeeds.
2. For nested groups, parent before hooks run before child execution. Child
   after hooks run after that child succeeds. A group's after hooks run only
   after its invoked descendants and result callback succeed. Chained commands
   follow the same order.
3. If a before hook, callback, child command, result callback, or after hook
   raises, run that command's error hooks. For nested failures, run error hooks
   from the failing command outward through active parent groups.
4. If an error hook raises, stop running further error hooks and propagate the
   new exception with the triggering exception as its context. Do not silently
   swallow hook exceptions.
5. Argument-parsing errors do not run hooks for the command being parsed. A
   parent group's before hook or callback may already have run before Click
   parses a child command; if child parsing fails, skip after and error hooks.
6. Hooks wrap command invocation, not later `Context` resource teardown.
   Teardown exceptions retain Click's existing behavior and are not dispatched
   to lifecycle error hooks.
7. With no hooks configured, preserve existing parsing, callback results,
   standalone-mode behavior, context cleanup, and exception behavior.

## Acceptance criteria

- The API works with direct `Command` and `Group` construction and both command
  decorators.
- Hooks receive the documented arguments and run in registration order.
- Nested and chained execution follows the ordering above, including the group
  result callback.
- Hook failures propagate according to the rules above.
- Parsing errors do not trigger lifecycle hooks.
- Existing no-hook behavior remains unchanged.

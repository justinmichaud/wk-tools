"""Run a workspace's tests as a task: the JavaScriptCore tests of a jsc preset, the layout tests of a full port.

`wk test <ws> -- <tests and options>` tests the preset the workspace built last (`--preset` chooses another), sized
like a build, and follows the log. A word after `--` names a test; an option goes to the runner as it
is, with its value attached (`--filter=regexp`). A test that does not exist (a layout test under LayoutTests/, a jsc
test under JSTests/) is refused before anything runs, named.

Exit code: 0 passed, 1 failed. With --detach it is 0 once queued, and `wk status <ws> --wait` is
the outcome."""

from wk import webkit
from wk.core.act import barrier, die
from wk.core.decl import SERVERS, Command, Opt
from wk.tasks import launch

COMMAND = Command(on=SERVERS, more=webkit.presets_help, takes=("ws",),
                  opts=(Opt("--preset", "the build to test, not the last one", "preset"), Opt("--detach", "return once the run is queued")),
                  tail=True)


def main(args, inv):
    ws = launch.workspace(inv, args.ws, "test")
    preset = launch.preset(inv, ws, args.preset, "test")
    named = webkit.paths(args.tail)
    if named:
        under = "JSTests" if preset.jsc_only else "LayoutTests"
        r = inv.here.run(inv.driver(ws.driver, inv.here).exec_argv(ws, webkit.missing_argv(ws.path + "/src", named, under)))
        # run-webkit-tests runs nothing and exits 0 for a path it cannot find; run-jsc-stress-tests runs nothing for a
        # name its filter matches nothing by, and fails on a file that is no test (tolken, 2026-12-10, extra-tooling-issues.md 3).
        if not r.ok:
            barrier("cannot check that the tests named exist in %s: %s\n    `wk enter %s` shows whether the workspace runs"
                    % (ws.name, r.err.strip(), ws.name))
        elif r.out.strip():
            die("no such test in %s: %s\n    a test is named relative to %s/ or to the checkout" % (ws.name, ", ".join(r.out.split()), under))
    return launch.start(inv, ws, preset, "test", args.detach,
                        lambda jobs: webkit.test_argv(preset, inv.wk_home, ws.path + "/build", jobs, args.tail))

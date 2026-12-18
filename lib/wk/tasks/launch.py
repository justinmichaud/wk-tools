"""What `wk build`, `wk run` and `wk test` share: the workspace, which is WebKit's, choosing its preset, and starting a
sized task and reporting how it ended."""

import shlex

from wk import webkit
from wk.core import seams
from wk.core.act import die, info, logged
from wk.tasks import GROUP, sizing
from wk.workspace import lifecycle


def workspace(inv, name, command):
    """The ready workspace `name` for `wk <command>`: a checkout of WebKit. The presets, the sizing and the scripts are
    WebKit's, so a workspace of another repository is refused before anything is read of its tasks or queued."""
    ws = lifecycle.need(inv, name)
    origin = lifecycle.origin(inv.here, ws)
    if not webkit.owns(origin):
        die("%s is a workspace of %s, and `wk %s` is for WebKit's alone: `wk enter %s -- <command>` runs that repository's own "
            "commands in it" % (name, origin or "no repository git names an origin for", command, name))
    return lifecycle.up(ws)


def builds(tasks, ws):
    """The builds of the workspace named `ws` among `tasks`, oldest first."""
    return [t for t in tasks if t.label.startswith(ws + ":build:")]


def preset(inv, ws, name, command):
    """The preset called `name`, or with none the one the workspace built last, for `wk <command>`."""
    built = builds(inv.tasks(inv.here).status(), ws.name)
    if not name and not built:
        die("%s has built nothing, so there is no preset to repeat: name one of %s"
            % (ws.name, ", ".join(webkit.names(inv.fleet.here.kind))))
    return webkit.image(webkit.resolve(name or built[-1].label.split(":")[2], inv.fleet.here.kind), command)


def bounded(argv, seconds):
    """`argv` under coreutils' timeout (K21b-19): a task that touches a board over Wi-Fi ends at `seconds`, killed a minute
    later if it ignores TERM, so a board that vanishes cannot hold its group; pueue then fails what was queued after it.
    `--foreground`: timeout otherwise makes a process group of its own, which pueue's kill (a signal to the group of the
    task's shell) does not reach, and the task lived on (moose, 2026-12-18 02:59: a stopped bench, "killed", went on
    for 25 minutes, waited out its guards, rebooted the board into its arm's slot under the next bench's warm-up leg,
    and ran a leg; measured again with pueue 4.0.5 on ante). In the foreground timeout signals the command alone, and
    wk ends its children's sessions itself (wk.core.machine.terminate)."""
    return ["timeout", "--foreground", "--kill-after=60", str(seconds)] + list(argv)


def failed(tasks, task, label, more=""):
    """End the command for a task that failed or was killed, with the end of its log and the log's path in the failure
    itself (PLAN.md, K6)."""
    die(logged("%s %s%s%s; " % (label, task.state, " (exit %d)" % task.rc if task.rc else "", more), tasks.log(task.id), tasks.path(task.id)))


def start(inv, ws, preset, what, detach, line, after=None):
    """Queue `line(jobs)` in the workspace, in the one group of wk's tasks; unless `detach`, follow it and return its exit
    code. `after`: a command on the server, outside the workspace, that the same task runs once the line has succeeded
    (a board's build deploys its slot: lib/wk/bench/slot.py)."""
    tasks, driver = inv.tasks(inv.here), inv.driver(ws.driver, inv.here)
    jobs = sizing.jobs(sizing.measure(inv.here, driver.exec_argv(ws, sizing.PROBE)), preset.mb_per_job)
    label = "%s:%s:%s" % (ws.name, what, preset.name)
    info("%s: %d jobs at %d MB each" % (label, jobs, preset.mb_per_job))
    argv = driver.exec_argv(ws, line(jobs), task=True)
    if after:
        argv = ["sh", "-c", shlex.join(argv) + " && exec " + shlex.join(after)]
    # An image build (hours) starts first among the ready tasks of the build group (K21b-19: pueue's priority, nothing
    # preempted), so a night's builds queue behind it rather than it behind them.
    id = tasks.add(argv, label, group=GROUP, priority=10 if preset.system in webkit.IMAGES else 0)
    if id is None:
        return 0
    if detach:
        info("task %d is queued: `wk status %s --wait` is its outcome, `wk status %s --log` its output" % (id, ws.name, ws.name))
        return 0
    tasks.follow(id)
    task = tasks.wait(id)
    if task.state != seams.DONE:
        failed(tasks, task, label)
    info("%s finished" % label)
    return 0

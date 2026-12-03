"""What `wk build`, `wk run` and `wk test` share: the workspace, which is WebKit's, choosing its preset, and starting a
sized task and reporting how it ended."""

from wk import webkit
from wk.core import seams
from wk.core.act import die, info
from wk.tasks import BENCH, sizing, status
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


def preset(inv, ws, name):
    """The preset called `name`, or with none the one the workspace built last."""
    built = builds(inv.tasks(inv.here).status(), ws.name)
    if not name and not built:
        die("%s has built nothing, so there is no preset to repeat: name one of %s"
            % (ws.name, ", ".join(webkit.names(inv.fleet.here.kind))))
    return webkit.resolve(name or built[-1].label.split(":")[2], inv.fleet.here.kind)


def waits(inv, tasks, group, label):
    """Say so when a benchmark holds the queue `group` waits in (wk bench pauses it while it runs). A queue paused with
    no benchmark left to start it again (its task killed) is started."""
    benching = [t for t in tasks.status() if t.group == BENCH and not t.ended]
    if benching:
        info("%s is benchmarking (%s): %s waits for it" % (inv.fleet.hostname, ", ".join(t.label for t in benching), label))
    elif group in tasks.paused():
        info("the %s queue is paused and no benchmark runs (one was killed): it is started again" % group)
        tasks.resume(group)


TAIL = 30


def failed(tasks, task, label, more=""):
    """End the command for a task that failed or was killed, with the end of its log and the log's path in the failure
    itself (PLAN.md, K6)."""
    lines = status.normalise(tasks.log(task.id)).rstrip("\n").split("\n")
    shown = lines[-TAIL:] if any(lines) else []
    head = "%s %s%s%s; " % (label, task.state, " (exit %d)" % task.rc if task.rc else "", more)
    if not shown:
        die(head + "its log, %s, is empty" % tasks.path(task.id))
    die(head + "the last %d lines of its log, %s:\n%s" % (len(shown), tasks.path(task.id), "\n".join("    | " + line for line in shown)))


def start(inv, ws, preset, what, group, detach, line):
    """Queue `line(jobs)` in the workspace; unless `detach`, follow it and return its exit code."""
    tasks, driver = inv.tasks(inv.here), inv.driver(ws.driver, inv.here)
    jobs = sizing.jobs(sizing.measure(inv.here, driver.exec_argv(ws, sizing.PROBE)), preset.mb_per_job)
    label = "%s:%s:%s" % (ws.name, what, preset.name)
    waits(inv, tasks, group, label)
    info("%s: %d jobs at %d MB each" % (label, jobs, preset.mb_per_job))
    id = tasks.add(driver.exec_argv(ws, line(jobs), task=True), label, group=group)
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

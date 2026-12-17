"""Report the tasks: what is building, testing or queued, and how the last run under each name ended.

It lists the server's tasks; `wk status <ws>` lists one workspace's. Typed on the workstation or the controller with no
workspace, it is typed on every server the controller says holds one, each in turn, and exits with the worst of their
codes. Each line is the task's label `<ws>:<what>:<preset>`, its state
(queued, running, stalled, done, failed, killed), and its age. A running task whose log has not grown for 300 s
is called silent, and after 1800 s stalled, unless a process on the machine works meanwhile (half a core or more over
the second the reading takes: a full LTO link prints nothing for an hour), which the row then names.

--log prints the end of the workspace's latest log (of the latest task that ran: a task that failed because one it
waited for did not succeed never ran, and has none), --follow streams it until the task ends, --wait blocks while
anything is queued or running: it blocks in pueue on one such task at a time, and reads the rows again when that
ends or every 300 s (a task is called stalled from silence, which only a reading sees); it returns at the first task
it waited on that ends other than done, with what is still queued said (tolken, 2026-12-10: a wait went on for an hour
past a chain's failure, behind what was queued after it; extra-tooling-issues.md 10). Its exit code is then how the
tasks it waited on ended, not the workspace's latest task's (measured: `wk status img --wait` exited 1 after its image
build ended well, as a flash of the workspace's, added after the build, had failed before it ended).

A group pueue has paused (wk never pauses one: tolken, 2026-12-10, the build group after a task a full disk killed,
its queue sat for an hour, extra-tooling-issues.md 7) is said with every reading, and `wk status --start` starts it.

Exit code: 0 idle or done, 1 failed or killed, 2 busy, 3 stalled."""

import json

from wk.core.act import die, info, normalise, warn
from wk.api import client
from wk.core import dispatch, seams
from wk.core.decl import CONTROLLER, SERVERS, WORKSTATION, Command, Opt
from wk.core.errors import BUSY, STALLED, Usage
from wk.tasks import status

LOG_LINES = 100
COMMAND = Command(on=WORKSTATION + CONTROLLER + SERVERS, takes=("ws?",),
                  opts=(Opt("--log", "print the last %d lines of the workspace's latest log" % LOG_LINES),
                        Opt("--follow", "stream the workspace's latest log until its task ends"),
                        Opt("--wait", "block while a task is queued or running, until one it waited on ends other than done"),
                        Opt("--start", "start the groups pueue has paused"), Opt("--json", "print one JSON object")))


def read(inv, ws):
    """This server's rows."""
    tasks = inv.tasks(inv.here)
    rows = status.rows([t for t in tasks.status() if ws in (None, t.ws)], tasks.quiet, inv.clock.now(), tasks.busy)
    return [dict(row, server=inv.fleet.hostname) for row in rows]


def everywhere(args, inv):
    """`wk status` typed on each server that holds a workspace; the worst of their exit codes."""
    servers = sorted(set(client.holders(inv).values()))
    if not servers:
        info("no server holds a workspace: `wk new <ws> --on <server>` makes one")
    words = ["status"] + ["--wait"] * args.wait + ["--start"] * args.start + ["--json"] * args.json
    return max([dispatch.forward(inv, server, words) for server in servers], default=0)


def main(args, inv):
    if (args.log or args.follow) and not args.ws:
        raise Usage("--log and --follow read one workspace's task: name the workspace")
    if not inv.fleet.here.holds_workspaces:
        return everywhere(args, inv)
    if args.log or args.follow:
        tasks = inv.tasks(inv.here)
        mine = [t for t in tasks.status() if t.ws == args.ws and t.ran]
        if not mine:
            die("%s has run no task: `wk build %s <preset>` starts one" % (args.ws, args.ws))
        if args.follow:
            tasks.follow(mine[-1].id)
        else:
            print("\n".join(normalise(tasks.log(mine[-1].id)).rstrip("\n").split("\n")[-LOG_LINES:]))
    tasks = inv.tasks(inv.here)
    if args.start:
        for group in tasks.paused():
            tasks.start(group)
            info("started the group %s, which pueue had paused" % group)
    rows = read(inv, args.ws)
    waited = set()
    while args.wait and status.code(rows) == BUSY:
        waited |= {row["id"] for row in rows if row["state"] in status.LIVE}
        tasks.wait(next(row["id"] for row in rows if row["state"] in status.LIVE), timeout=status.WARN)
        rows = read(inv, args.ws)
        if any(row["id"] in waited and row["state"] in (seams.FAILED, seams.KILLED) for row in rows):
            left = [row["label"] for row in rows if row["state"] in status.LIVE]
            if left:
                info("a task waited on did not end well; %s still queued or running" % ", ".join(left))
            break
    if args.json:
        print(json.dumps({"tasks": rows}, sort_keys=True))
    else:
        for row in rows:
            print(status.line(row))
            if row["state"] == "running" and row["silent"] >= status.WARN:
                warn("%s has printed nothing for %ds: after %ds it is called stalled, unless the machine works meanwhile" % (row["label"], row["silent"], status.STALL))
        if not rows:
            info("no tasks on %s" % inv.fleet.hostname)
    for group in tasks.paused():
        warn("the group %s is paused (by pueue: wk never pauses one), and nothing queued in it starts: `wk status --start` starts it" % group)
    # How the tasks waited on ended: those still live when the wait returned early are not in it.
    mine = [status.CODES[row["state"]] for row in rows if row["id"] in waited and row["state"] not in status.LIVE]
    return max(mine) if mine and status.code(rows) != STALLED else status.code(rows)

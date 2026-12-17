"""Report the tasks: what is building, testing or queued, and how the last run under each name ended.

It lists the server's tasks; `wk status <ws>` lists one workspace's. Typed on the workstation or the controller with no
workspace, it is typed on every server the controller says holds one, each in turn, and exits with the worst of their
codes. Each line is the task's label `<ws>:<what>:<preset>`, its state
(queued, running, stalled, done, failed, killed), and its age. A running task whose log has not grown for 300 s
is called silent, and after 1800 s stalled.

--log prints the end of the workspace's latest log (of the latest task that ran: a task that failed because one it
waited for did not succeed never ran, and has none), --follow streams it until the task ends, --wait blocks while
anything is queued or running: it blocks in pueue on one such task at a time, and reads the rows again when that
ends or every 300 s (a task is called stalled from silence, which only a reading sees). Its exit code is then how the
tasks it waited on ended, not the workspace's latest task's (measured: `wk status img --wait` exited 1 after its image
build ended well, as a flash of the workspace's, added after the build, had failed before it ended).

Exit code: 0 idle or done, 1 failed or killed, 2 busy, 3 stalled."""

import json

from wk.core.act import die, info, normalise, warn
from wk.api import client
from wk.core import dispatch
from wk.core.decl import CONTROLLER, SERVERS, WORKSTATION, Command, Opt
from wk.core.errors import BUSY, STALLED, Usage
from wk.tasks import status

LOG_LINES = 100
COMMAND = Command(on=WORKSTATION + CONTROLLER + SERVERS, takes=("ws?",), readonly=True,
                  opts=(Opt("--log", "print the last %d lines of the workspace's latest log" % LOG_LINES),
                        Opt("--follow", "stream the workspace's latest log until its task ends"),
                        Opt("--wait", "block while a task is queued or running"), Opt("--json", "print one JSON object")))


def read(inv, ws):
    """This server's rows."""
    tasks = inv.tasks(inv.here)
    rows = status.rows([t for t in tasks.status() if ws in (None, t.ws)], tasks.quiet, inv.clock.now())
    return [dict(row, server=inv.fleet.hostname) for row in rows]


def everywhere(args, inv):
    """`wk status` typed on each server that holds a workspace; the worst of their exit codes."""
    servers = sorted(set(client.holders(inv).values()))
    if not servers:
        info("no server holds a workspace: `wk new <ws> --on <server>` makes one")
    words = ["status"] + ["--wait"] * args.wait + ["--json"] * args.json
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
    rows = read(inv, args.ws)
    waited = set()
    while args.wait and status.code(rows) == BUSY:
        waited |= {row["id"] for row in rows if row["state"] in status.LIVE}
        inv.tasks(inv.here).wait(next(row["id"] for row in rows if row["state"] in status.LIVE), timeout=status.WARN)
        rows = read(inv, args.ws)
    if args.json:
        print(json.dumps({"tasks": rows}, sort_keys=True))
    else:
        for row in rows:
            print(status.line(row))
            if row["state"] == "running" and row["silent"] >= status.WARN:
                warn("%s has printed nothing for %ds: after %ds it is called stalled" % (row["label"], row["silent"], status.STALL))
        if not rows:
            info("no tasks on %s" % inv.fleet.hostname)
    mine = [status.CODES[row["state"]] for row in rows if row["id"] in waited]
    return max(mine) if mine and status.code(rows) != STALLED else status.code(rows)

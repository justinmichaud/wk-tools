"""Report what this machine needs as ok, MISSING or unknown, with the command that fixes it.

On the controller: the controller. On a workstation: the workstation, its logins at rest among them (each token as its
host answers it now: ante, 2026-12-16, a token replaced on the controller left every push 401 until the next setup, and
nothing said so). On a server: that server; `wk doctor <ws>` reports one workspace there and
`--all` adds every workspace. `wk doctor --on <board>` reports a bench board, from its builder: its guards (the image it
runs), read over ssh; typed in a workspace's container, which resolves no `<board>.local` (moose, 2026-12-15:
"does not answer ssh" on every row, fine from the server's own shell), it is run on the server as a task, through the
queue, and that is what is printed. unknown is a reading that could not be taken; waits, a benchmark's condition that only
time ends (the rest after a build, the load, another task). Exit code: 0 all ok or waiting, 1 something is missing, 4
something is unknown and nothing missing."""

import os

from wk.bench import guards
from wk.core import hooks
from wk.core.decl import CONTROLLER, SERVERS, WORKSTATION, Command, Opt
from wk.core.errors import FAILED, NEEDS_PERSON, Usage
from wk.core.hooks import MISSING, OK, UNKNOWN, WAITS
from wk.core.vars import VARS
from wk.workspace import drivers, lifecycle

COMMAND = Command(on=CONTROLLER + WORKSTATION + SERVERS, takes=("ws?",), opts=(Opt("--all", "every workspace too"),), readonly=True, runs=True,
                  board=True)
LABEL = {OK: "ok", MISSING: "MISSING", UNKNOWN: "unknown", WAITS: "waits"}


def main(args, inv):
    here = args.board or inv.fleet.here
    if args.board and drivers.inside(inv.here):
        r = inv.tasks(inv.here).read([os.path.join(inv.wk_home, "bin", "wk"), "doctor", "--on", args.board.name], VARS["wk_board_task_wait"])
        print(r.out.rstrip("\n"))
        return r.rc
    if (args.ws or args.all) and not here.holds_workspaces:
        raise Usage("%s holds no workspace: `wk doctor %s` is typed on the server that holds it" % (here.name, args.ws or "--all"))
    wanted = [lifecycle.need(inv, args.ws)] if args.ws else lifecycle.listing(inv, inv.here) if args.all else []
    mine = [row for _, row in guards.read(inv, here)] if args.board else hooks.collect("doctor", inv, here, None)
    groups = ([] if args.ws else [(here.name, mine)]) + [
        ("%s (workspace on %s)" % (ws.name, here.name), hooks.collect("doctor", inv, here, ws)) for ws in wanted]
    for title, found in groups:
        print(title)
        for row in found:
            print(("  %-8s %-14s %s" % (LABEL[row.status], row.name, row.detail)).rstrip())
            if row.status != OK and row.remedy:
                print("  %-8s fix: %s" % ("", row.remedy))
    statuses = {row.status for _, found in groups for row in found}
    return FAILED if MISSING in statuses else NEEDS_PERSON if UNKNOWN in statuses else 0

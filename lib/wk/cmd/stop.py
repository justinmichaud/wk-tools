"""Stop what runs on a server: `wk stop --tasks` kills every queued and running task there.

It asks once, naming the tasks."""

from wk.core.act import confirm, info
from wk.core.decl import SERVERS, Command, Opt
from wk.core.errors import Usage

COMMAND = Command(on=SERVERS, opts=(Opt("--tasks", "kill every queued and running task"),), destructive=True)


def main(args, inv):
    if not args.tasks:
        raise Usage("say what to stop: --tasks")
    tasks, here = inv.tasks(inv.here), inv.fleet.hostname
    live = [t for t in tasks.status() if not t.ended]
    if not live:
        info("no task is queued or running on %s" % here)
        return 0
    confirm("kill %d task(s) on %s (%s)?" % (len(live), here, ", ".join(t.label for t in live)))
    tasks.kill(*[t.id for t in live])       # the queued first, together (wk.tasks.pueue Pueue.kill)
    return 0

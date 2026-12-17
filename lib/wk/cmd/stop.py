"""Stop what runs on a server: `wk stop <ws>` kills the workspace's queued and running tasks, `wk stop --tasks` every
task there.

It asks once, naming the tasks. A workspace's tasks are its own alone (tolken, 2026-12-10: ending one A/B's queued
tasks with `wk stop --tasks` would have killed another person's, extra-tooling-issues.md 8)."""

from wk.core.act import confirm, info
from wk.core.decl import SERVERS, Command, Opt
from wk.core.errors import Usage

COMMAND = Command(on=SERVERS, takes=("ws?",), opts=(Opt("--tasks", "kill every queued and running task"),), destructive=True)


def main(args, inv):
    if not args.tasks and not args.ws:
        raise Usage("say what to stop: a workspace, `wk stop <ws>`, or --tasks for every task")
    tasks, here = inv.tasks(inv.here), inv.fleet.hostname
    live = [t for t in tasks.status() if not t.ended and (args.tasks or t.ws == args.ws)]
    if not live:
        info("no task %sis queued or running on %s" % ("of %s " % args.ws if args.ws and not args.tasks else "", here))
        return 0
    confirm("kill %d task(s) %son %s (%s)?" % (len(live), "of %s " % args.ws if args.ws and not args.tasks else "", here, ", ".join(t.label for t in live)))
    tasks.kill(*[t.id for t in live])       # the queued first, together (wk.tasks.pueue Pueue.kill)
    return 0

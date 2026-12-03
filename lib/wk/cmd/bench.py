"""Run a benchmark suite on a workspace's build, as a task, under guarded conditions.

`wk bench <ws> <suite>` measures the suite's preset of the workspace (`--preset` names another of the same kind).
Before anything is queued it reads the benchmark guards, the rows `wk doctor` begins with on this server: one that is
bad, or that could not be read, refuses, naming each with its remedy; `--force` crosses that, and the run says what it
was forced past. A guard only time ends (the rest after a build, the load, another task) does not refuse: the task
waits for it. An agent's session (WK_AGENT) may not force a benchmark: it reports the guard to the person instead.

Not yet (PLAN.md, K3): the task itself. Past the guards `wk bench` queues nothing and says so; with --dry-run it says
what it would queue.

Exit code: 1 refused by a guard (or not yet runnable), 4 an agent's --force."""

from wk import webkit
from wk.bench import guards, suites
from wk.core import act
from wk.core.act import barrier, die, info
from wk.core.decl import SERVERS, Command, Opt
from wk.core.errors import NEEDS_PERSON
from wk.core.hooks import OK, WAITS
from wk.tasks import launch

COMMAND = Command(on=SERVERS, more=suites.help, takes=("ws", "suite"),
                  opts=(Opt("--preset", "the build to measure, not the suite's", "preset"),))


def main(args, inv):
    here = inv.fleet.here
    suite = suites.get(args.suite, here.kind)
    if act.flags.force and inv.env.get("WK_AGENT"):
        die("this is the session of an agent (%s), and forcing a benchmark's guards is the person's: nothing is queued\n"
            "    say which guard refuses it, and its remedy, to the person" % inv.env["WK_AGENT"], NEEDS_PERSON)
    ws = launch.workspace(inv, args.ws, "bench")
    preset = webkit.resolve(args.preset or suite.preset, here.kind)
    if preset.jsc_only != (suite.build == suites.JSC):
        die("%s measures a %s preset, and %s is not one" % (suite.name, "jsc" if suite.build == suites.JSC else "port's", preset.name))
    readings = [row for _, row in guards.read(inv, here, ws, preset)]
    for row in readings:
        if row.status == WAITS:
            info("the task waits for the %s: %s" % (row.name, row.detail))
    refused = [row for row in readings if row.status not in (OK, WAITS)]
    if refused:
        barrier("%s is not as a benchmark needs it:\n%s" % (here.name, "\n".join(
            "    %s: %s%s\n        fix: %s" % (row.name, "" if row.status == guards.BAD else "not read, ", row.detail,
                                               row.remedy or "`wk doctor` on %s shows the reading" % here.name) for row in refused)))
    label = "%s:bench:%s" % (ws.name, suite.name)
    act.act(here.name, "queue %s, %s of %s" % (label, suite.about, preset.name),
            lambda: die("%s is not queued: the benchmark's task is PLAN.md's K3, not written yet" % label))
    return 0

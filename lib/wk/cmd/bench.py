"""Run a benchmark suite on a workspace's build, as a task, under guarded conditions.

`wk bench <ws> <suite>` measures the suite's preset of the workspace (`--preset` names another of the same kind), in
`--rounds` legs (wk_bench_rounds by default). `micro` takes the names of JSTests/microbenchmarks after `--`; with none
it runs them all.

Before anything is queued it reads the benchmark guards, the rows `wk doctor` begins with on this server: one that is
bad, or that could not be read, refuses, naming each with its remedy; `--force` crosses that, and the run says what it
was forced past. A guard only time ends (the rest after a build, the load, another task) does not refuse: the task
waits for it. An agent's session (WK_AGENT) may not force a benchmark: it reports the guard to the person instead.

The benchmark is a task in its own group, labelled <ws>:bench:<suite>: while it runs, builds and tests queue behind
it, and it waits for those running. The task reads the guards again before and after every leg: a leg run under a bad
one is void, and is run again. It writes <ws>/build/bench/<n>-<suite>/ (log, legs.json, summary.txt) and prints the
summary last; `wk bench <ws> --last` prints the latest summary and its directory. Without --detach wk follows the
task. An agent types `wk bench <ws> <suite> --detach`, waits with `wk status <ws> --wait`, reads `wk bench <ws>
--last`, and reports what went wrong; it never runs a suite, a browser or a measurement itself.

Exit code: 0 measured, 1 refused by a guard, not measured or failed, 4 an agent's --force."""

import os

from wk import webkit
from wk.bench import guards, run, suites
from wk.core import act, seams
from wk.core.act import barrier, die, info
from wk.core.decl import SERVERS, Command, Opt
from wk.core.errors import NEEDS_PERSON
from wk.core.hooks import OK, WAITS
from wk.core.vars import VARS
from wk.tasks import BENCH, launch

COMMAND = Command(on=SERVERS, more=suites.help, takes=("ws", "suite?"), tail=True,
                  opts=(Opt("--preset", "the build to measure, not the suite's", "preset"),
                        Opt("--rounds", "the legs to measure (wk_bench_rounds by default)", "n"),
                        Opt("--detach", "return once the benchmark is queued"),
                        Opt("--last", "print the workspace's latest summary and its directory")))


def main(args, inv):
    here = inv.fleet.here
    if args.last:
        return last(inv, args)
    if not args.suite:
        die("which suite? `wk bench %s <suite>`, or `wk bench %s --last`" % (args.ws, args.ws))
    suite = suites.get(args.suite, here.kind)
    if args.tail and not suite.names:
        die("%s takes no names after `--`" % suite.name)
    rounds = args.rounds or str(VARS["wk_bench_rounds"])
    if not rounds.isdigit() or int(rounds) < 1:
        die("--rounds takes a number of legs, at least 1: %s is not one" % rounds)
    if act.flags.force and inv.env.get("WK_AGENT"):
        die("this is the session of an agent (%s), and forcing a benchmark's guards is the person's: nothing is queued\n"
            "    say which guard refuses it, and its remedy, to the person" % inv.env["WK_AGENT"], NEEDS_PERSON)
    ws = launch.workspace(inv, args.ws, "bench")
    preset = webkit.resolve(args.preset or suite.preset, here.kind)
    if preset.jsc_only != (suite.build == suites.JSC):
        die("%s measures a %s preset, and %s is not one" % (suite.name, "jsc" if suite.build == suites.JSC else "port's", preset.name))
    if inv.env.get("PUEUE_GROUP") == BENCH:
        return run.Run(inv, ws, suite, preset, int(rounds), args.tail).main()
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
    argv = ([os.path.join(inv.wk_home, "bin", "wk"), "bench", ws.name, suite.name, "--preset", preset.name, "--rounds", rounds]
            + ["--force"] * act.flags.force + (["--"] + args.tail if args.tail else []))
    tasks = inv.tasks(inv.here)
    info("%s: %s of %s, %s rounds" % (label, suite.about, preset.name, rounds))
    id = tasks.add(argv, label, group=BENCH)
    if id is None:
        return 0
    if args.detach:
        info("task %d is queued: `wk status %s --wait` is its outcome, `wk bench %s --last` its summary" % (id, ws.name, ws.name))
        return 0
    tasks.follow(id)
    task = tasks.wait(id)
    if task.state != seams.DONE:
        die("%s %s%s: `wk bench %s --last` has its summary, `wk status %s --log` its log"
            % (label, task.state, " (exit %d)" % task.rc if task.rc else "", ws.name, ws.name))
    return 0


def last(inv, args):
    ws = launch.workspace(inv, args.ws, "bench")
    where = run.latest(inv.here, ws)
    if where is None:
        die("%s has no benchmark run: `wk bench %s <suite>` makes one" % (ws.name, ws.name))
    summary = inv.here.read(where + "/summary.txt")
    print(summary.rstrip("\n") if summary else "no summary yet: the run has not ended, or ended before it wrote one (its log is %s/log)" % where)
    if not summary:
        print("directory: " + where)
    return 0

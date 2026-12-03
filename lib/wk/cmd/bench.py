"""Run a benchmark suite on a workspace's build, as a task, under guarded conditions.

`wk bench <ws> <suite>` measures the suite's preset of the workspace (`--preset` names another of the same kind), in
`--rounds` legs (wk_bench_rounds by default). `micro` takes the names of JSTests/microbenchmarks after `--`; with none
it runs them all.

`--against <ws>` makes an A/B: A the workspace typed, B the one named, each built with the same preset. A round is a
leg of each, interleaved, the order flipped each round; one more round than asked runs first, and its legs (the first
of each arm) are discarded. The summary gives each arm's mean and spread, and B against A in % with its 95% interval
(Welch's t); "no difference resolved" when the interval spans 0.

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

# Agents' method for an A/B of microbenchmarks (PLAN.md, Track K), the help's last part.
METHOD = """an A/B of microbenchmarks, for an agent:
  1. build both arms with the same preset: `wk build <a> jsc-release`, `wk build <b> jsc-release`
  2. `wk bench <a> micro --against <b> --rounds <n> --detach -- <name>...`, then `wk status <a> --wait`
     and `wk bench <a> --last`
  3. enough rounds that the interval is narrower than the effect sought; "no difference resolved" is an answer
  4. never a conclusion from one run: run it again, and say both
  5. a guard that refuses is the person's: report it and its remedy, never --force it"""


def more():
    return suites.help() + [""] + METHOD.splitlines()


COMMAND = Command(on=SERVERS, more=more, takes=("ws", "suite?"), tail=True,
                  opts=(Opt("--preset", "the build to measure, not the suite's", "preset"),
                        Opt("--rounds", "the legs to measure, of each arm (wk_bench_rounds by default)", "n"),
                        Opt("--against", "an A/B: measure the workspace against this one, built with the same preset", "ws"),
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
    against = launch.workspace(inv, args.against, "bench") if args.against else None
    preset = webkit.resolve(args.preset or suite.preset, here.kind)
    if preset.jsc_only != (suite.build == suites.JSC):
        die("%s measures a %s preset, and %s is not one" % (suite.name, "jsc" if suite.build == suites.JSC else "port's", preset.name))
    if inv.env.get("PUEUE_GROUP") == BENCH:
        return run.Run(inv, ws, suite, preset, int(rounds), args.tail, against).main()
    readings = [row for _, row in guards.read(inv, here, ws, preset, against=against)]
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
            + (["--against", against.name] if against else []) + ["--force"] * act.flags.force + (["--"] + args.tail if args.tail else []))
    tasks = inv.tasks(inv.here)
    info("%s: %s of %s%s, %s rounds" % (label, suite.about, preset.name, " against " + against.name if against else "", rounds))
    id = tasks.add(argv, label, group=BENCH)
    if id is None:
        return 0
    if args.detach:
        info("task %d is queued: `wk status %s --wait` is its outcome, `wk bench %s --last` its summary" % (id, ws.name, ws.name))
        return 0
    tasks.follow(id)
    task = tasks.wait(id)
    if task.state != seams.DONE:
        launch.failed(tasks, task, label, " (`wk bench %s --last` has its summary)" % ws.name)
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

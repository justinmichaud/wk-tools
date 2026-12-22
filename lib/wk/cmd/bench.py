"""Run a benchmark suite on a workspace's build, as a task, under guarded conditions: upstream's runner does the
measuring and the statistics, and wk the guards around it.

`wk bench <ws> <suite>` measures the suite's preset of the workspace (`--preset` names another of the same kind). A run
is legs, one upstream run of one arm each: `--rounds` (wk_bench_rounds by default) rounds of a leg per arm, a leg being
JetStream's runner once for js2 and js3, and run-benchmark at its plan's own count (its iterations) for sp2, sp3 and
motionmark (MiniBrowser, on a Mac); for `micro` it is run-jsc-benchmarks' --outer, one leg. `micro` takes the names of
JSTests/microbenchmarks after `--`, js3 and js2 the names of JetStream's subtests (`wk bench <ws> js3 -- Box2D
richards`: cli.js's `--test=`, JetStream 2's `testList`); with none each runs its defaults. `--against <ws>` makes an A/B: A the workspace typed, B
the one named, each built with the same preset; micro gives both jsc to run-jsc-benchmarks, which interleaves them
itself and says "definitely" faster or slower where its 95% intervals do not overlap; the others alternate the arms
between legs, the order flipped each round (A B, B A, ...), and compare-results over every leg's JSON gives each mean,
the p-value of Welch's t and "Results ARE (NOT) significant".

`micro` on a server is the quick one (suites.guarded): of jsc-release by default, it reads the products guard alone,
before queuing and in its task, and waits for nothing, fixes nothing and reads no screen: run-jsc-benchmarks interleaves
its arms in a random order itself, as upstream runs it on a developer's machine. Every other suite, and micro on a bench
board, is guarded as follows.

Before anything is queued it reads the benchmark guards, the rows `wk doctor` begins with on this server: one that is
bad, or that could not be read, refuses, naming each with its remedy; `--force` crosses that, and the run says what it
was forced past. A guard only time ends (the rest after a build, the load, another task) does not refuse: the task
waits for it. A build of the preset queued or running for either workspace does not refuse either: the task is queued
after it (pueue's --after), and fails if the build does. An agent's session (WK_AGENT) may not force a benchmark: it reports the guard to the person instead.

The benchmark is a task in the one group of builds and tests, which pueue runs one at a time, labelled
<ws>:bench:<suite>. The task reads the guards again at its start, sleeping out the rest, and after every leg, never
during one: a leg that ends under a bad one (a process busy over the whole leg among them) is void, says so, and is run
once more; more void legs than the run has rounds end it NOT MEASURED. It keeps upstream's outputs, the readings and its log in <ws>/build/bench/<n>-<suite>/, and prints the summary
last, upstream's result under wk's lines; `wk bench <ws> --last` prints the latest, `wk bench <ws> <suite> --last` the
latest of that suite. Without --detach wk follows the
task. An agent types `wk bench <ws> <suite> --detach`, waits with `wk status <ws> --wait`, reads `wk bench <ws> --last`,
and reports what went wrong; it never runs a suite, a browser or a measurement itself.

No benchmark runs on a shared machine (a conf with a gateway): it is refused there before anything is read.

`wk bench <ws> <suite> --on <board>` measures on a bench board (PLAN.md K21b-6): typed anywhere, it runs on the board's
builder, whose workspace built and deployed the slot it measures (`wk build <ws> <preset> --on <board>`; every suite
measures that preset there, its jsc and its MiniBrowser: wpe-release-pgo on a 64-bit board, wpe-release on a 32-bit one,
`--preset` naming the other). The guards read are the board's, over ssh (`wk doctor --on
<board>` shows them), and the task is in the builder's group named for the board, one at a time, so the boards run
beside each other and beside the builder's own tasks. While it runs, the board is the task's: `wk doctor --on <board>`
is refused, the builder's own commands are not. Queued behind a build for the board, it reads only the products before
queuing (the build's collection and deploy change the board first, which may be off until then); its task reads the rest.

Exit code: 0 measured, 1 refused by a guard, two legs void, not run or failed, 4 an agent's --force."""

import os

from wk import webkit
from wk.bench import guards, run, suites
from wk.core import act, seams
from wk.core.act import barrier, die, info
from wk.core.decl import SERVERS, Command, Opt
from wk.core.errors import NEEDS_PERSON
from wk.core.hooks import OK, WAITS
from wk.core.vars import VARS
from wk.tasks import GROUP, launch

# Agents' method for an A/B of microbenchmarks (PLAN.md, Track K), the help's last part.
METHOD = """an A/B of microbenchmarks, for an agent:
  1. build both arms with micro's preset: `wk build <a> jsc-release`, `wk build <b> jsc-release`
  2. `wk bench <a> micro --against <b> --rounds <n> --detach -- <name>...`, then `wk status <a> --wait`
     and `wk bench <a> --last`: run-jsc-benchmarks' report, B against A for each benchmark; on a server it reads
     the products alone, so a built pair runs at once, behind whatever the machine's queue already holds
  3. rely on upstream's words: a difference is one its report calls "definitely" faster or slower
  4. enough rounds (its --outer) that the interval is narrower than the effect sought; none "definitely" is an answer;
     for the other suites an even --rounds (wk_bench_rounds, 6): each pair of rounds is drawn AB BA or BA AB, so that
     drift cancels in every pair, and an odd last round is drawn alone
  5. a guard that refuses, or a run the summary calls VOID, is the person's: report it, never --force it
reading any A/B's summary (compare-results' lines are upstream's and the only numbers): a difference is a change only
  at a p well below 0.05 (about thirty tests a night make one or two "significant" A/As a night by chance alone) and
  larger than the floor beside it (the same-build A/A's own lines); never stop a run or add rounds because of its p;
  an A/A that reads significant is a reading of the floor, kept, not a bug"""


def more():
    return suites.help() + [""] + METHOD.splitlines()


COMMAND = Command(on=SERVERS, more=more, takes=("ws", "suite?"), tail=True, board=True,
                  opts=(Opt("--preset", "the build to measure, not the suite's", "preset"),
                        Opt("--rounds", "rounds of one upstream run per arm, alternated (wk_bench_rounds by default)", "n"),
                        Opt("--against", "an A/B: measure the workspace against this one, built with the same preset", "ws"),
                        Opt("--detach", "return once the benchmark is queued"),
                        Opt("--last", "print the workspace's latest summary (of the suite, when one is named) and its directory")))


def main(args, inv):
    # The machine measured: this server, or the bench board this builder runs the benchmark for.
    here = args.board or inv.fleet.here
    if args.last:
        return last(inv, args)
    if not args.suite:
        die("which suite? `wk bench %s <suite>`, or `wk bench %s --last`" % (args.ws, args.ws))
    suite = suites.get(args.suite, here)
    if args.tail and not suite.names:
        die("%s takes no names after `--`" % suite.name)
    rounds = args.rounds or str(VARS["wk_bench_rounds"])
    if not rounds.isdigit() or int(rounds) < 1:
        die("--rounds takes a number of runs, at least 1: %s is not one" % rounds)
    if act.flags.force and inv.env.get("WK_AGENT"):
        die("this is the session of an agent (%s), and forcing a benchmark's guards is the person's: nothing is queued\n"
            "    say which guard refuses it, and its remedy, to the person" % inv.env["WK_AGENT"], NEEDS_PERSON)
    ws = launch.workspace(inv, args.ws, "bench")
    against = launch.workspace(inv, args.against, "bench") if args.against else None
    if args.board:
        preset = webkit.cross(webkit.image(webkit.resolve(args.preset or suites.board_preset(args.board), inv.fleet.here.kind), "bench"), args.board)
    else:
        preset = webkit.image(webkit.resolve(args.preset or suite.preset, here.kind), "bench")
        if preset.jsc_only != (suite.build == suites.JSC):
            die("%s measures a %s preset, and %s is not one" % (suite.name, "jsc" if suite.build == suites.JSC else "port's", preset.name))
    group = args.board.name if args.board else GROUP
    if inv.env.get("PUEUE_GROUP") == group:
        return run.Run(inv, ws, suite, preset, int(rounds), args.tail, against, args.board).main()
    # A build of the preset queued or running for either arm (K21a's chain): the benchmark is queued after its tasks
    # (pueue's --after), and pueue fails it if one fails. On a Mac or a Linux server they are in the benchmark's own
    # group, which runs them in order anyway. For a board (K21b-8, 2026-12-06) they are not: a PGO build's gen and use run
    # in the build group and its collection in the board's, and pueue starts a task whose dependencies are met before an
    # earlier one's that are not, so a benchmark queued in the board's group without them would start before `use` had
    # deployed the slot, and its products guard would refuse. Its task cannot wait for them instead: it would hold the
    # board's one slot, which the collection needs, and `use` comes after the collection.
    after = [t.id for w in (ws, against) if w for t in guards.ahead(inv, inv.here, w, preset)]
    # Behind a build for the board, the board's readings now say nothing of the benchmark's start: the collection and the
    # deploy hold the board, fix and restore its guards and replace its slot first, and the board may be off until then
    # (`wk board boot`). The products alone are read; the task reads every guard at its start (a board that does not
    # answer then ends it NOT RUN).
    products = (args.board and after) or not suites.guarded(suite, args.board)
    readings = guards.read(inv, here, ws, preset, against=against, which=(lambda g: g.bench) if products else (lambda g: True))
    for guard, row in readings:
        if row.status == WAITS:
            info("the task waits for the %s: %s" % (row.name, row.detail))
        elif row.status == guards.BAD and guard.fix:
            info("the %s: %s; wk sets it at the start" % (row.name, row.detail))
    refused = [row for guard, row in readings if row.status not in (OK, WAITS) and not (row.status == guards.BAD and guard.fix)]
    if refused:
        barrier("%s is not as a benchmark needs it:\n%s" % (here.name, "\n".join(
            "    %s: %s%s\n        fix: %s" % (row.name, "" if row.status == guards.BAD else "not read, ", row.detail,
                                               row.remedy or "`wk doctor` on %s shows the reading" % here.name) for row in refused)))
    label = "%s:bench:%s" % (ws.name, suite.name)
    argv = ([os.path.join(inv.wk_home, "bin", "wk"), "bench", ws.name, suite.name, "--preset", preset.name, "--rounds", rounds]
            + (["--against", against.name] if against else []) + ["--force"] * act.flags.force + (["--on", here.name] if args.board else [])
            + (["--"] + args.tail if args.tail else []))
    tasks = inv.tasks(inv.here)
    info("%s: %s of %s%s, %s rounds%s" % (label, suite.about, preset.name, " against " + against.name if against else "", rounds,
                                        " on " + here.name if args.board else ""))
    if args.board:
        argv = launch.bounded(argv, VARS["wk_board_task_wait"])
    id = tasks.add(argv, label, group=group, after=after)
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
    where = run.latest(inv.here, ws, args.suite)
    if where is None:
        die("%s has no benchmark run%s: `wk bench %s %s` makes one" % (ws.name, " of " + args.suite if args.suite else "", ws.name, args.suite or "<suite>"))
    summary = inv.here.read(where + "/summary.txt")
    print(summary.rstrip("\n") if summary else "no summary yet: the run has not ended, or ended before it wrote one (its log is %s/log)" % where)
    if not summary:
        print("directory: " + where)
    return 0

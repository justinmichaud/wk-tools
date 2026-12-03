"""The suites `wk bench` runs, as a table (PLAN.md, Track K): a new suite is a row. A row names where the suite runs, the
build it measures (a jsc preset, the shell's; or a port's, a browser's), the preset it measures by default, the upstream
commands one run of it is, and which of their outputs is the result. A row that says `later` names the item that makes
it runnable.

What runs is upstream's, as upstream runs it; wk adds the guards around it (lib/wk/bench/run.py) and nothing between:
- micro: `Tools/Scripts/run-jsc-benchmarks --outer <rounds> --microbenchmarks`, given one jsc, or A's and B's in an A/B,
  which it runs interleaved in random order itself. Its report (`<base>_report.txt`: each benchmark's mean and 95%
  interval per VM, and "definitely" faster or slower where they do not overlap) is the result.
- js2, js3: run-jsc-benchmarks runs neither JetStream (its suites are SunSpider, V8, Kraken, Octane, JSBench, the
  microbenchmarks and a few more), and run-benchmark runs them only in a browser. So a run is JetStream's own shell
  runner, `cli.js` in jsc, from A's checkout for JetStream 2 and from its own repository at the bench role's pin for
  JetStream 3 (which no checkout holds), <rounds> times, arm after arm as two run-benchmark runs would be. Alone, each
  run's score line is the result. In an A/B each run dumps its results in run-benchmark's JSON (JetStream's own flag)
  and `Tools/Scripts/compare-results` (Welch's t over the runs: each mean, the p-value, "Results ARE (NOT) significant")
  is the result. compare-results runs on the server itself, with the scipy the bench role gives it.
- sp2, sp3, motionmark: later (K5)."""

import dataclasses
import re
from typing import Callable

from wk import webkit
from wk.core.act import die
from wk.core.vars import VARS

JSC, PORT = "jsc", "port"
COMPARE = "Tools/Scripts/compare-results"


def jetstream3_name():
    """The bench role's directory of JetStream 3 under the wk home's cache."""
    return "jetstream3-" + VARS["wk_jetstream3"]["commit"]


@dataclasses.dataclass(frozen=True)
class Step:
    """One upstream command: its argv, the file its output goes to, and the directory it runs in through the workspace's
    driver; with no `cwd` it runs on the server itself. `json`: the file that gets the JSON line it printed."""
    argv: list
    out: str
    cwd: str = None
    json: str = None


def jsc(preset, ws):
    built = webkit.products(preset, ws.path + "/build")
    return built, built + ("/jsc" if preset.kinds == webkit.MAC else "/bin/jsc")


def micro(run):
    """run-jsc-benchmarks in A's checkout. An arm is a VM named by its letter (the script's names allow no `-`, which a
    workspace's may hold); on Linux its jsc's libraries are its products' lib/, which the script sets for that VM alone."""
    def vm(letter, ws):
        built, path = jsc(run.preset, ws)
        return "%s:%s%s" % (letter, "" if run.preset.kinds == webkit.MAC else "LD_LIBRARY_PATH=%s/lib:" % built, path)
    # The script matches its pattern against "<suite>/<benchmark>".
    pick = ["--benchmarks", "^Microbenchmarks/(%s)$" % "|".join(re.escape(n) for n in run.names)] if run.names else []
    return [Step(["Tools/Scripts/run-jsc-benchmarks", "--outer", str(run.rounds), "--microbenchmarks", "--output-name", run.dir + "/micro"]
                 + pick + [vm(letter, ws) for letter, ws in run.arms], run.dir + "/micro.out", run.arms[0][1].path + "/src")]


def report(run):
    return run.m.read(run.dir + "/micro_report.txt")


def jetstream(where, dump):
    """`rounds` runs of cli.js in jsc for each arm, from the directory `where(home, A)`; in an A/B each with `dump`, the
    arguments that make it print run-benchmark's JSON, and compare-results over them last."""
    def steps(run):
        a = run.arms[0][1]
        ab, found = len(run.arms) > 1, {}
        out = []
        for letter, ws in run.arms:
            for i in range(1, run.rounds + 1):
                base = "%s/%s-%d" % (run.dir, letter, i)
                found.setdefault(letter, []).append(base + ".json")
                out.append(Step(webkit.run_argv(run.preset, ws.path + "/build", dump if ab else ["cli.js"]), base + ".out",
                                where(run.home, a), base + ".json" if ab else None))
        if ab:
            out.append(Step(["python3", a.path + "/src/" + COMPARE, "-a"] + found["A"] + ["-b"] + found["B"], run.dir + "/compare.out"))
        return out
    return steps


def scores(pattern):
    """The result alone: each run's score line, as JetStream printed it; in an A/B, compare-results' output."""
    def result(run):
        if len(run.arms) > 1:
            return run.m.read(run.dir + "/compare.out")
        lines = []
        for i in range(1, run.rounds + 1):
            found = re.findall(pattern, run.m.read("%s/A-%d.out" % (run.dir, i)) or "", re.M)
            lines.append("A-%d: %s" % (i, found[-1].strip() if found else "no score line"))
        return "\n".join(lines) + "\n"
    return result


@dataclasses.dataclass(frozen=True)
class Suite:
    name: str
    about: str
    kinds: tuple
    build: str
    preset: str
    steps: Callable = None
    result: Callable = None
    names: bool = False
    later: str = ""


SUITES = (
    Suite("js3", "JetStream 3 in jsc, the shell", ("linux", "mac"), JSC, "jsc-release",
          jetstream(lambda home, ws: "%s/cache/%s" % (home, jetstream3_name()), ["cli.js", "--", "--dump-json-results"]),
          scores(r"^Overall Score\s.*$")),
    Suite("js2", "JetStream 2 in jsc, the shell", ("linux", "mac"), JSC, "jsc-release",
          jetstream(lambda home, ws: ws.path + "/src/PerformanceTests/JetStream2", ["-e", "dumpJSONResults = true", "cli.js"]),
          scores(r"^Total Score:.*$")),
    Suite("micro", "JSTests/microbenchmarks through run-jsc-benchmarks", ("linux", "mac"), JSC, "jsc-release", micro, report, names=True),
    Suite("sp2", "Speedometer 2 in MiniBrowser, in the logged-in session", ("mac",), PORT, "mac-release", later="K5"),
    Suite("sp3", "Speedometer 3 in MiniBrowser, in the logged-in session", ("mac",), PORT, "mac-release", later="K5"),
    Suite("motionmark", "MotionMark in MiniBrowser, in the logged-in session", ("mac",), PORT, "mac-release", later="K5"),
)


def get(name, kind):
    """The suite `name`, which runs on a server of `kind`."""
    found = [s for s in SUITES if s.name == name]
    if not found:
        die("no suite named %s: the suites are %s" % (name, ", ".join(s.name for s in SUITES)))
    suite = found[0]
    if kind not in suite.kinds:
        die("%s runs on a %s server, and this one is %s" % (name, " or ".join(suite.kinds), kind))
    if suite.later:
        die("%s is not runnable yet: PLAN.md's %s makes it so" % (name, suite.later))
    return suite


def help():
    width = max(len(s.name) for s in SUITES)
    return ["suites:"] + ["  %-*s  %s; on %s, %s by default%s" % (width, s.name, s.about, " and ".join(s.kinds), s.preset,
                                                                  " (not yet: %s)" % s.later if s.later else "") for s in SUITES]

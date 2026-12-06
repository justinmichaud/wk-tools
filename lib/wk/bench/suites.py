"""The suites `wk bench` runs, as a table (PLAN.md, Track K): a new suite is a row. A row names where the suite runs, the
build it measures (a jsc preset, the shell's; or a port's, a browser's), the preset it measures by default, the legs one
run of it is, what follows them, and which of their outputs is the result.

What runs is upstream's, as upstream runs it; wk adds the guards around it (lib/wk/bench/run.py) and nothing between.
A run is legs: one upstream run of one arm each, which a reading of the guards follows. In an A/B the legs alternate
between outer upstream runs (the person, 2026-12-04: "WebKit should alternate, but run-benchmark isn't the place to do
it; multiple run-benchmark runs should be stitched together"): `--rounds` rounds of one leg per arm, the order flipped
each round (A B, B A, A B, ...) so drift cancels instead of landing on one arm; alone, `--rounds` legs of the one arm.
- micro: one leg, `Tools/Scripts/run-jsc-benchmarks --outer <rounds> --microbenchmarks`, given one jsc, or A's and B's
  in an A/B, which it runs interleaved in random order itself. Its report (`<base>_report.txt`: each benchmark's mean
  and 95% interval per VM, and "definitely" faster or slower where they do not overlap) is the result.
- js2, js3: run-jsc-benchmarks runs neither JetStream (its suites are SunSpider, V8, Kraken, Octane, JSBench, the
  microbenchmarks and a few more), and run-benchmark runs them only in a browser. So a leg is JetStream's own shell
  runner, `cli.js` in jsc, from A's checkout for JetStream 2 and from its own repository at the bench role's pin for
  JetStream 3 (which no checkout holds). Alone, each leg's score line is the result. In an A/B each leg dumps its
  results in run-benchmark's JSON (JetStream's own flag) and `Tools/Scripts/compare-results -a <A's> -b <B's>` over
  every leg's file (it pools the files' iterations itself, benchmark_json_merge, and runs Welch's t over them: each
  mean, the p-value, "Results ARE (NOT) significant") is the result. compare-results runs on the server itself, with
  the scipy the bench role gives it.
- sp2, sp3, motionmark: a leg is `Tools/Scripts/run-benchmark --plan <plan> --browser minibrowser --platform osx` of
  the arm's products (MiniBrowser.app and its frameworks), from A's checkout, as a task of the logged-in session's
  pueued, at the plan's own count (its iterations restart the browser each; 4 for Speedometer, 3 for MotionMark), with
  `--diagnose-directory <leg>/diagnose`, where upstream keeps a failure's diagnostics (and which it lists after each
  iteration: with no directory it crashes, WebKit bug 292793). run-benchmark runs through wk's harness (HARNESS), as a
  PGO collection's does, which takes no screenshot: upstream's wants pueued's Screen Recording (K22). Speedometer 3's
  plan names a moving branch, so the leg is given
  `--local-copy` of the bench role's pinned copy (wk_speedometer3): every leg of both arms sees one revision, and no
  leg clones over the network; Speedometer 2's and MotionMark's plans pin their payloads themselves. Its JSON to
  `<leg>/result.json`. Alone, `run-benchmark --read-results-json` of each leg's is the result (upstream's own table of
  the plan's metrics); in an A/B, compare-results of A's legs and B's."""

import dataclasses
import os
import re
from typing import Callable

from wk import webkit
from wk.core.act import die
from wk.core.vars import VARS

JSC, PORT = "jsc", "port"
# Upstream's run-benchmark through wk's own harness (its docstring: the minibrowser driver names its profile
# directories and takes no screenshot), for a browser leg and a PGO collection alike; the checkout is the step's
# working directory, which the harness reads.
HARNESS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "harness.py")
COMPARE = "Tools/Scripts/compare-results"


# The payloads a checkout does not hold, which the bench role fetches at their pins (wk_<name>: its commit and its
# archive's sha256) into the wk home's cache, each as `<name>-<commit>`.
PAYLOADS = ("jetstream3", "speedometer3")


def pinned(name):
    """The bench role's directory name of the payload `name` under the wk home's cache."""
    return "%s-%s" % (name, VARS["wk_" + name]["commit"])


def payload(run, name):
    return "%s/cache/%s" % (run.home, pinned(name))


@dataclasses.dataclass(frozen=True)
class Step:
    """One upstream command: its argv, the file its output goes to, and the directory it runs in through the workspace's
    driver; with no `cwd` it runs on the server itself. `json`: the file that gets the JSON line it printed."""
    argv: list
    out: str
    cwd: str = None
    json: str = None


@dataclasses.dataclass(frozen=True)
class Leg:
    """One upstream run of one arm (`letter`), which a reading of the guards follows: its steps, which write under
    `<run>/<name>/`, and `json`, the file it keeps for what follows the legs (None where nothing does)."""
    name: str
    letter: str
    steps: list
    json: str = None

    def dir(self, run):
        return "%s/%s" % (run.base, self.name)


def alternating(one):
    """The legs of a run: `--rounds` rounds of one leg per arm by `one(run, name, letter, ws)`, the arms' order flipped
    every round (A B, B A, ...); alone, a leg a round."""
    def legs(run):
        out = []
        for i in range(1, run.rounds + 1):
            for letter, ws in (run.arms if i % 2 else run.arms[::-1]):
                out.append(one(run, "%d-%s" % (i, letter), letter, ws))
        return out
    return legs


def nothing(run, kept):
    return []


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
    out = run.base + "/micro"
    return [Leg("micro", "A", [Step(["Tools/Scripts/run-jsc-benchmarks", "--outer", str(run.rounds), "--microbenchmarks", "--output-name", out + "/micro"]
                                    + pick + [vm(letter, ws) for letter, ws in run.arms], out + "/out", run.arms[0][1].path + "/src")])]


def report(run):
    return run.m.read(run.base + "/micro/micro_report.txt")


def compare(run, kept):
    """compare-results of A's legs' JSON files against B's, on the server itself, from A's checkout."""
    a = run.arms[0][1]
    return [Step(["python3", a.path + "/src/" + COMPARE, "-a"] + kept["A"] + ["-b"] + kept["B"], run.base + "/result.out")]


def last(run):
    """The result: what the last step printed."""
    return run.m.read(run.base + "/result.out")


def jetstream(where, dump):
    """A leg is one run of cli.js in jsc, from the directory `where(home, A)`; in an A/B with `dump`, the arguments that
    make it print run-benchmark's JSON, and compare-results over every leg's last."""
    def one(run, name, letter, ws):
        ab, out = len(run.arms) > 1, "%s/%s" % (run.base, name)
        json = out + "/result.json" if ab else None
        return Leg(name, letter, [Step(webkit.run_argv(run.preset, ws.path + "/build", dump if ab else ["cli.js"]), out + "/out",
                                       where(run.home, run.arms[0][1]), json)], json)
    return alternating(one)


def compared(run, kept):
    return compare(run, kept) if len(run.arms) > 1 else []


def scores(pattern):
    """The result alone: each leg's score line, as JetStream printed it; in an A/B, compare-results' output."""
    def result(run):
        if len(run.arms) > 1:
            return last(run)
        lines = []
        for leg in run.legs:
            found = re.findall(pattern, run.m.read(leg.dir(run) + "/out") or "", re.M)
            lines.append("%s: %s" % (leg.name, found[-1].strip() if found else "no score line"))
        return "\n".join(lines) + "\n"
    return result


def browser(plan, copy=None):
    """A leg is run-benchmark of `plan` in MiniBrowser of the arm's products at the plan's own count, of the pinned
    payload `copy` where the plan names none itself; then upstream's reading of each leg's JSON alone, compare-results
    over A's and B's in an A/B."""
    def one(run, name, letter, ws):
        out = "%s/%s" % (run.base, name)
        return Leg(name, letter, [Step(["python3", HARNESS, "--plan", plan, "--browser", "minibrowser", "--platform", "osx",
                                        "--build-directory", webkit.products(run.preset, ws.path + "/build")]
                                       + (["--local-copy", payload(run, copy)] if copy else [])
                                       + ["--diagnose-directory", out + "/diagnose", "--output-file", out + "/result.json"],
                                       out + "/out", run.arms[0][1].path + "/src")], out + "/result.json")

    def finish(run, kept):
        if len(run.arms) > 1:
            return compare(run, kept)
        src = run.arms[0][1].path + "/src"
        return [Step(["Tools/Scripts/run-benchmark", "--read-results-json", leg.json], leg.dir(run) + "/read.out", src) for leg in run.legs]

    def result(run):
        if len(run.arms) > 1:
            return last(run)
        return "".join("%s:\n%s" % (leg.name, run.m.read(leg.dir(run) + "/read.out") or "") for leg in run.legs)
    return alternating(one), finish, result


@dataclasses.dataclass(frozen=True)
class Suite:
    name: str
    about: str
    kinds: tuple
    build: str
    preset: str
    legs: Callable = None       # legs(run): the run's legs, in order
    finish: Callable = None     # finish(run, kept): the steps after the legs, given {letter: [the kept legs' JSON files]}
    result: Callable = None     # result(run): the text of the result
    names: bool = False


SUITES = (
    Suite("js3", "JetStream 3 in jsc, the shell", ("linux", "mac"), JSC, "jsc-release-pgo",
          jetstream(lambda home, ws: "%s/cache/%s" % (home, pinned("jetstream3")), ["cli.js", "--", "--dump-json-results"]), compared,
          scores(r"^Overall Score\s.*$")),
    Suite("js2", "JetStream 2 in jsc, the shell", ("linux", "mac"), JSC, "jsc-release-pgo",
          jetstream(lambda home, ws: ws.path + "/src/PerformanceTests/JetStream2", ["-e", "dumpJSONResults = true", "cli.js"]), compared,
          scores(r"^Total Score:.*$")),
    Suite("micro", "JSTests/microbenchmarks through run-jsc-benchmarks", ("linux", "mac"), JSC, "jsc-release-pgo", micro, nothing, report, names=True),
    Suite("sp2", "Speedometer 2 in MiniBrowser through run-benchmark", ("mac",), PORT, "mac-release-pgo", *browser("speedometer2")),
    Suite("sp3", "Speedometer 3 in MiniBrowser through run-benchmark", ("mac",), PORT, "mac-release-pgo", *browser("speedometer3", "speedometer3")),
    Suite("motionmark", "MotionMark in MiniBrowser through run-benchmark", ("mac",), PORT, "mac-release-pgo", *browser("motionmark")),
)


def get(name, conf):
    """The suite `name`, which runs on a server of its kinds, and never on a shared machine (its conf names a gateway):
    the person, 2026-12-04, "Ab tasks won't happen on shared boxes"."""
    if conf.gateway:
        die("%s is a shared machine (its conf names a gateway), and no benchmark runs on one: its other users' work is the "
            "benchmark's noise\n    a server of wk's own runs it" % conf.name)
    found = [s for s in SUITES if s.name == name]
    if not found:
        die("no suite named %s: the suites are %s" % (name, ", ".join(s.name for s in SUITES)))
    suite = found[0]
    if conf.kind not in suite.kinds:
        die("%s runs on a %s server, and this one is %s" % (name, " or ".join(suite.kinds), conf.kind))
    return suite


def help():
    width = max(len(s.name) for s in SUITES)
    return ["suites:"] + ["  %-*s  %s; on %s, %s by default" % (width, s.name, s.about, " and ".join(s.kinds), s.preset) for s in SUITES]

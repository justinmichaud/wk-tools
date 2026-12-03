"""The suites `wk bench` runs, as a table (PLAN.md, Track K): a new suite is a row. A row names where the suite runs,
the build it measures (a jsc preset, the shell's; or a port's, a browser's), the preset it measures by default, the
argv of one leg and where it runs, and how the leg's score is read from what it printed. A row that says `later`
names the item that makes it runnable.

A leg is one run of the suite's own runner, as upstream runs it: JetStream's `cli.js` in jsc from the benchmark's
directory (JetStream 2 is in the checkout; JetStream 3 is its own repository, which the bench role fetches at a pinned
commit into the cache), and JSTests/microbenchmarks through `run-jsc-benchmarks --outer 1 --brief`, whose last two
lines are the mean in milliseconds and its interval."""

import dataclasses
import re
from typing import Callable

from wk import webkit
from wk.core.act import die
from wk.core.vars import VARS

JSC, PORT = "jsc", "port"
HIGHER, LOWER = "higher", "lower"


def jetstream3_name():
    """The bench role's directory of JetStream 3 under the wk home's cache."""
    return "jetstream3-" + VARS["wk_jetstream3"]["commit"]


@dataclasses.dataclass(frozen=True)
class Leg:
    """One leg: its argv, and the directory it runs in."""
    argv: list
    cwd: str


def jetstream(where):
    """A leg of JetStream's shell runner: `cli.js` in jsc, from the benchmark's own directory, whose files it loads by
    relative path."""
    def leg(preset, home, ws, names, out):
        return Leg(webkit.run_argv(preset, ws.path + "/build", ["cli.js"]), where(home, ws))
    return leg


def micro(preset, home, ws, names, out):
    """A leg of run-jsc-benchmarks: one outer round of JSTests/microbenchmarks (those named, or all), in the checkout,
    its report written to the leg's name in the run's directory. On Linux jsc's libraries are the products' lib/."""
    built = webkit.products(preset, ws.path + "/build")
    jsc = built + ("/jsc" if preset.kinds == webkit.MAC else "/bin/jsc")
    env = [] if preset.kinds == webkit.MAC else ["env", "LD_LIBRARY_PATH=%s/lib" % built]
    # The script matches its pattern against "<suite>/<benchmark>".
    pick = ["--benchmarks", "^Microbenchmarks/(%s)$" % "|".join(re.escape(n) for n in names)] if names else []
    return Leg(env + ["Tools/Scripts/run-jsc-benchmarks", "--outer", "1", "--microbenchmarks", "--brief", "--output-name", out]
               + pick + [jsc], ws.path + "/src")


def last_number(pattern):
    """The score: the first number of the last line matching `pattern`, or None."""
    def read(text):
        found = re.findall(pattern, text, re.M)
        return float(found[-1]) if found else None
    return read


def brief(text):
    """run-jsc-benchmarks --brief ends with two lines: each VM's mean, then its interval; one VM here."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    try:
        return float(lines[-2].split()[0])
    except (IndexError, ValueError):
        return None


@dataclasses.dataclass(frozen=True)
class Suite:
    name: str
    about: str
    kinds: tuple
    build: str
    preset: str
    leg: Callable = None
    score: Callable = None
    unit: str = ""
    better: str = HIGHER
    names: bool = False
    later: str = ""


SUITES = (
    Suite("js3", "JetStream 3 in jsc, the shell", ("linux", "mac"), JSC, "jsc-release",
          jetstream(lambda home, ws: "%s/cache/%s" % (home, jetstream3_name())), last_number(r"^Overall Score\s+([\d.]+)"), "pts"),
    Suite("js2", "JetStream 2 in jsc, the shell", ("linux", "mac"), JSC, "jsc-release",
          jetstream(lambda home, ws: ws.path + "/src/PerformanceTests/JetStream2"), last_number(r"^Total Score:\s+([\d.]+)"), "pts"),
    Suite("micro", "JSTests/microbenchmarks through run-jsc-benchmarks", ("linux", "mac"), JSC, "jsc-release",
          micro, brief, "ms", LOWER, names=True),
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

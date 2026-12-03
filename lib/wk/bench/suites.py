"""The suites `wk bench` runs, as a table (PLAN.md, Track K): a new suite is a row. A row names where the suite runs,
the build it measures (a jsc preset, the shell's; or a port's, a browser's) and the preset it measures by default.
The argv of one leg and how its score is read are K3's columns, written with the task that runs them; until then a
row that says `later` names the item that makes it runnable."""

import dataclasses

from wk.core.act import die

JSC, PORT = "jsc", "port"


@dataclasses.dataclass(frozen=True)
class Suite:
    name: str
    about: str
    kinds: tuple
    build: str
    preset: str
    later: str = ""


SUITES = (
    Suite("js3", "JetStream 3 in jsc, the shell", ("linux", "mac"), JSC, "jsc-release"),
    Suite("js2", "JetStream 2 in jsc, the shell", ("linux", "mac"), JSC, "jsc-release", later="K3"),
    Suite("micro", "JSTests/microbenchmarks through run-jsc-benchmarks", ("linux", "mac"), JSC, "jsc-release", later="K3"),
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

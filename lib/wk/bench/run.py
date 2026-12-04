"""A benchmark's task (PLAN.md, Track K): `wk bench` re-entered in the pueue task `wk bench` queued, which wk knows by
the group pueue names to the task (PUEUE_GROUP, wk.tasks.GROUP: the one group of builds, tests and benchmarks, which
pueue runs one at a time). It runs the suite's legs (lib/wk/bench/suites.py), one upstream run of one arm each, reading
the guards after every one, and keeps what they wrote:

    <ws>/build/bench/<n>-<suite>/log           what the task printed, as it printed it
                                 guards.json   the guards' readings at the start, after each leg and what each fix said
                                 <leg>/        a leg's upstream outputs (1-A/, 1-B/, 2-B/, ...; micro's one leg micro/)
                                 void-<leg>/   a void leg's, moved aside before the leg is run again
                                 result.out    what follows the legs printed (compare-results)
                                 summary.txt   upstream's result, under what wk adds: the title, void, forced, failed

At the start, the guards whose end cannot be computed (the load, another task) are read again every wk_bench_poll, and
then those whose end can (the rest after a build, the uptime) are slept to it, up to wk_bench_wait in all; then each
guard wk puts right itself (its `fix`: the display's brightness) is put right, which the log and guards.json keep; then
all are read. One still bad or unread ends the task unrun, unless it was forced. After every leg they are read again
(never during one: watching would be noise): one bad or unread, or another task that ran, voids that leg alone (the
rest, the load and the uptime are then its own doing, and kept, not judged): its outputs move aside, the waits are
waited out again, the fixes run, and the leg is run once more; a second void leg in the run ends it NOT MEASURED, naming both, and a void leg's numbers
are never the result. Forced, nothing is void, and the summary says what it was forced past."""

import json
import re
import sys

from wk.bench import guards
from wk.core import act
from wk.core.act import logged
from wk.core.hooks import OK
from wk.core.vars import VARS


def root(ws):
    return ws.path + "/build/bench"


def runs(m, ws, suite=None):
    """[(n, its directory's name)] of the workspace's runs, oldest first; of one suite's when `suite` is named."""
    found = [re.match(r"(\d+)-(.*)", name) for name in m.listdir(root(ws))]
    return sorted((int(f.group(1)), f.string) for f in found if f and (suite is None or f.group(2) == suite))


def latest(m, ws, suite=None):
    """The directory of the workspace's last run (of `suite`), or None."""
    done = runs(m, ws, suite)
    return "%s/%s" % (root(ws), done[-1][1]) if done else None


def minutes(seconds):
    return guards.minutes(seconds) if seconds >= 60 else "%d s" % seconds


class Run:
    def __init__(self, inv, ws, suite, preset, rounds, names, against=None):
        self.inv, self.m, self.ws, self.suite, self.preset, self.rounds, self.names = inv, inv.here, ws, suite, preset, rounds, names
        self.home, self.conf, self.against = inv.wk_home, inv.fleet.here, against
        # The arms: (letter, workspace); one, or A and B.
        self.arms = [("A", ws), ("B", against)] if against else [("A", ws)]
        done = runs(self.m, ws)
        self.base = "%s/%d-%s" % (root(ws), (done[-1][0] if done else 0) + 1, suite.name)
        self.legs, self.text, self.readings, self.forced = [], "", {}, []

    def say(self, text):
        """A line of the task's output, kept in the run's log."""
        sys.stdout.write(text + "\n")
        sys.stdout.flush()
        self.text += text + "\n"
        self.m.write(self.base + "/log", self.text)

    def read(self, which=lambda guard: True):
        return guards.read(self.inv, self.conf, self.ws, self.preset, task=True, against=self.against, which=which)

    def settled(self):
        """Returns once the load and the other tasks are ok and the rest and the uptime have been slept to their end, or
        once wk_bench_wait has passed. The rest is computed once nothing runs, as a task ending starts it."""
        c, clock = guards.context(self.inv, self.conf, task=True), self.inv.clock
        timed = [g for g in guards.GUARDS if g.left and self.conf.kind in g.kinds]
        start = clock.now()
        while clock.now() - start < VARS["wk_bench_wait"]:
            waiting = [row for _, row in self.read(lambda g: g.waits and not g.left) if row.status != OK]
            if waiting:
                self.say("waits for %s" % "; ".join("the %s: %s" % (row.name, row.detail) for row in waiting))
                clock.sleep(VARS["wk_bench_poll"])
                continue
            left = max([g.left(c) for g in timed] or [0])
            if not left:
                break
            self.say("sleeps %s for %s" % (minutes(left), "; ".join("the %s: %s" % (row.name, row.detail)
                                                                    for _, row in self.read(lambda g: g in timed) if row.status != OK)))
            clock.sleep(left)

    def fixed(self):
        """Each guard wk puts right itself, put right: {its name: what its fix said}, each said in the log."""
        done = guards.fix(self.inv, self.conf)
        for name, said in done:
            self.say("sets the %s: %s" % (name, said))
        return dict(done)

    def kept(self, when, found):
        self.readings[when] = found if isinstance(found, dict) else {row.name: [row.status, row.detail] for _, row in found}
        self.m.write(self.base + "/guards.json", json.dumps(self.readings, indent=1) + "\n")

    def step(self, step):
        """Run one upstream command, its output to its file and to the log; None, or why the run failed."""
        sh = ["sh", "-c", 'mkdir -p "${0%/*}" && exec "$@" > "$0" 2>&1', step.out] + step.argv
        argv = self.inv.driver(self.ws.driver, self.m).exec_argv(self.ws, sh, cwd=step.cwd, task=True) if step.cwd else sh
        r = self.m.run(argv, stream=True, timeout=VARS["wk_bench_timeout"])
        out = self.m.read(step.out) or r.err
        self.text += out if out.endswith("\n") or not out else out + "\n"
        sys.stdout.write(out)
        if r.rc:
            return logged("%s exited %d; " % (step.argv[0] if step.cwd else " ".join(step.argv[:2]), r.rc), out, step.out)
        if step.json:
            found = [line for line in out.splitlines() if line.startswith("{")]
            if not found:
                return "%s holds no line of JSON, which the run was to print" % step.out
            self.m.write(step.json, found[-1] + "\n")
        return None

    def steps(self, steps):
        """Run upstream commands in turn; None, or why the first that failed did."""
        for step in steps:
            failed = self.step(step)
            if failed:
                return failed
        return None

    def title(self):
        at = {letter: self.m.run(["git", "-C", ws.path + "/src", "rev-parse", "HEAD"]).out.strip()[:12] or "?" for letter, ws in self.arms}
        s, where = self.suite, self.conf.name
        if self.against:
            return "%s:bench:%s, %s, of %s on %s: A %s at %s, B %s at %s, %d rounds" % (
                self.ws.name, s.name, s.about, self.preset.name, where, self.ws.name, at["A"], self.against.name, at["B"], self.rounds)
        return "%s:bench:%s, %s, of %s at %s on %s, %d rounds" % (self.ws.name, s.name, s.about, self.preset.name, at["A"], where, self.rounds)

    def judged(self, found):
        """What a reading after a leg voids it for: a guard bad or unread, or another task that ran (the guards only
        time ends are the leg's own doing)."""
        return ["%s: %s" % (row.name, row.detail) for guard, row in found if row.status != OK and (not guard.waits or guard.read is guards.tasks)]

    def main(self):
        self.head = self.title() + (": " + " ".join(self.names) if self.names else "")
        self.say(self.head)
        self.say("results in " + self.base)
        self.settled()
        self.kept("fixed", self.fixed())
        found = self.read()
        self.kept("start", found)
        bad = ["%s: %s" % (row.name, row.detail) for _, row in found if row.status != OK]
        if bad and not act.flags.force:
            return self.end(["NOT RUN: at its start, " + "; ".join(bad)], 1)
        self.forced += bad
        self.legs = self.suite.legs(self)
        void, kept = [], {letter: [] for letter, _ in self.arms}
        for leg in self.legs:
            while True:
                self.say("leg " + leg.name)
                failed = self.steps(leg.steps)
                found = self.read()
                if failed:
                    self.kept(leg.name, found)
                    return self.end(void + ["FAILED: " + failed], 1)
                voids = self.judged(found)
                if not voids or act.flags.force:
                    self.kept(leg.name, found)
                    self.forced += voids
                    break
                self.kept(leg.name + " void", found)
                void.append("VOID: leg %s (%s), at its end: %s" % (leg.name, leg.dir(self), "; ".join(voids)))
                if len(void) > 1:
                    self.say(void[-1])
                    return self.end(void + ["NOT MEASURED: two legs were void, and a run with a void leg is no result"], 1)
                self.say(void[-1] + "; it is run again")
                self.m.act(["mv", leg.dir(self), "%s/void-%s" % (self.base, leg.name)])
                self.settled()
                self.kept(leg.name + " fixed", self.fixed())
            if leg.json:
                kept[leg.letter].append(leg.json)
        failed = self.steps(self.suite.finish(self, kept))
        if failed:
            return self.end(void + ["FAILED: " + failed], 1)
        return self.end(void + self.suite.result(self).rstrip("\n").splitlines(), 0)

    def end(self, lines, code):
        forced = list(dict.fromkeys(self.forced))
        summary = "\n".join([self.head] + (["FORCED past: " + "; ".join(forced)] if forced else []) + lines + ["directory: " + self.base]) + "\n"
        self.m.write(self.base + "/summary.txt", summary)
        for line in summary.splitlines():
            self.say(line)
        return code

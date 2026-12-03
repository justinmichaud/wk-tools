"""A benchmark's task (PLAN.md, Track K): `wk bench` re-entered in the pueue task `wk bench` queued, which wk knows by
the group pueue names to the task (PUEUE_GROUP, wk.tasks.GROUP: the one group of builds, tests and benchmarks, which
pueue runs one at a time). It runs the suite's upstream commands (lib/wk/bench/suites.py) between two readings of the
guards, and keeps what they wrote:

    <ws>/build/bench/<n>-<suite>/log          what the task printed, as it printed it
                                 guards.json  the guards' readings at each run's start and end, and what each fix said
                                 1/           the run's upstream outputs; 2/ the second run's, when the first was void
                                 summary.txt  upstream's result, under what wk adds: the title, void, forced, failed

At the start, the guards whose end cannot be computed (the load, another task) are read again every wk_bench_poll, and
then those whose end can (the rest after a build, the uptime) are slept to it, up to wk_bench_wait in all; then each
guard wk puts right itself (its `fix`: the display's brightness) is put right, which the log and guards.json keep; then
all are read. One still bad or unread ends the task unrun, unless it was forced. At the end they are read again: one bad or
unread, or another task that ran, voids the run (the rest, the load and the uptime are then its own doing, and kept,
not judged), and it is run once more; a void run's numbers are never the result. Forced, nothing is void, and the
summary says what it was forced past."""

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


def runs(m, ws):
    """[(n, its directory's name)] of the workspace's runs, oldest first."""
    found = [re.match(r"(\d+)-", name) for name in m.listdir(root(ws))]
    return sorted((int(f.group(1)), f.string) for f in found if f)


def latest(m, ws):
    """The directory of the workspace's last run, or None."""
    done = runs(m, ws)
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
        self.dir, self.text, self.readings, self.forced = None, "", {}, []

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

    def kept(self, attempt, when, found):
        self.readings.setdefault(str(attempt), {})[when] = found if isinstance(found, dict) else {row.name: [row.status, row.detail] for _, row in found}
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

    def title(self):
        at = {letter: self.m.run(["git", "-C", ws.path + "/src", "rev-parse", "HEAD"]).out.strip()[:12] or "?" for letter, ws in self.arms}
        s, where = self.suite, self.conf.name
        if self.against:
            return "%s:bench:%s, %s, of %s on %s: A %s at %s, B %s at %s, %d rounds" % (
                self.ws.name, s.name, s.about, self.preset.name, where, self.ws.name, at["A"], self.against.name, at["B"], self.rounds)
        return "%s:bench:%s, %s, of %s at %s on %s, %d rounds" % (self.ws.name, s.name, s.about, self.preset.name, at["A"], where, self.rounds)

    def main(self):
        self.head = self.title() + (": " + " ".join(self.names) if self.names else "")
        self.say(self.head)
        self.say("results in " + self.base)
        void = []
        for attempt in (1, 2):
            self.dir = "%s/%d" % (self.base, attempt)
            self.settled()
            self.kept(attempt, "fixed", self.fixed())
            found = self.read()
            self.kept(attempt, "start", found)
            bad = ["%s: %s" % (row.name, row.detail) for _, row in found if row.status != OK]
            if bad and not act.flags.force:
                return self.end(void + ["NOT RUN: at its start, " + "; ".join(bad)], 1)
            self.forced += bad
            failed = None
            for step in self.suite.steps(self):
                failed = self.step(step)
                if failed:
                    break
            found = self.read()
            self.kept(attempt, "end", found)
            if failed:
                return self.end(void + ["FAILED: " + failed], 1)
            voids = ["%s: %s" % (row.name, row.detail) for guard, row in found
                     if row.status != OK and (not guard.waits or guard.read is guards.tasks)]
            if not voids or act.flags.force:
                self.forced += voids
                return self.end(void + ["result: " + self.dir] + self.suite.result(self).rstrip("\n").splitlines(), 0)
            void.append("VOID: run %d (%s), at its end: %s" % (attempt, self.dir, "; ".join(voids)))
            self.say(void[-1] + ("; it is run again" if attempt == 1 else ""))
        return self.end(void + ["NOT MEASURED: both runs were void, and neither's numbers are a result"], 1)

    def end(self, lines, code):
        forced = list(dict.fromkeys(self.forced))
        summary = "\n".join([self.head] + (["FORCED past: " + "; ".join(forced)] if forced else []) + lines + ["directory: " + self.base]) + "\n"
        self.m.write(self.base + "/summary.txt", summary)
        for line in summary.splitlines():
            self.say(line)
        return code

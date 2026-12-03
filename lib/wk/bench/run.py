"""A benchmark's task (PLAN.md, Track K, K3): `wk bench` re-entered in the pueue task `wk bench` queued, which wk
knows by the group pueue names to the task (PUEUE_GROUP, wk.tasks.BENCH). It is the one that runs the legs.

    <ws>/build/bench/<n>-<suite>/log          everything the task printed, as it printed it
                                 legs.json    each leg: its round and attempt, its score, the guards' readings
                                              before and after it, void and why, and what was forced past
                                 leg-<k>.out  what the leg's runner printed
                                 summary.txt  what the task prints last

While it runs, the build and test groups start nothing: their tasks wait for it (wk.tasks.WAITING), and it waits for
those running when it starts (the guard `other tasks`). Before each leg the guards are read: one only time ends is
waited for, the reading logged at each poll, up to wk_bench_wait; one bad or unread voids the leg unless the run was
forced past it. After the leg they are read again: one bad or unread, or another task that ran, voids it (the rest,
the load and the uptime are the leg's own doing then, and are kept, not judged). A void leg is retried, after
wk_bench_poll, up to wk_bench_retries times; a round with none measured ends the run, as does a leg whose runner
fails, or whose score cannot be read.

An A/B (`--against`) has two arms, A the workspace typed and B the one it is measured against, of the same preset: each
round is a leg of each, A then B, and B then A the next round; the run has one round more than asked, the first, whose
legs (the first of each arm) are discarded. The summary gives each arm's mean and spread, and B's mean against A's in %
with its 95% interval by Welch's t; an interval that spans 0 resolves no difference."""

import json
import math
import re
import sys

from wk.bench import guards
from wk.bench.suites import HIGHER
from wk.core import act
from wk.core.hooks import OK, WAITS
from wk.core.vars import VARS
from wk.tasks import WAITING

# The two-sided 95% quantile of Student's t, by degrees of freedom; beyond the table, the normal's.
T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228, 12: 2.179,
       15: 2.131, 20: 2.086, 30: 2.042, 60: 2.000}


def t95(df):
    return T95[max([d for d in T95 if d <= df])] if df <= 60 else 1.96


def stats(scores):
    """(mean, sample standard deviation) of two scores or more."""
    mean = sum(scores) / len(scores)
    return mean, math.sqrt(sum((x - mean) ** 2 for x in scores) / (len(scores) - 1))


def welch(a, b):
    """B's mean against A's, and the 95% interval of that difference by Welch's t, each in % of A's mean."""
    (ma, sa), (mb, sb) = stats(a), stats(b)
    va, vb = sa ** 2 / len(a), sb ** 2 / len(b)
    df = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1)) if va + vb else len(a) + len(b) - 2
    half = t95(max(1, int(df))) * math.sqrt(va + vb)
    return [100 * x / ma for x in (mb - ma, mb - ma - half, mb - ma + half)]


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


class Run:
    def __init__(self, inv, ws, suite, preset, rounds, names, against=None):
        self.inv, self.m, self.ws, self.suite, self.preset, self.rounds, self.names = inv, inv.here, ws, suite, preset, rounds, names
        self.against = against
        # The arms: (letter, workspace); one, or A and B.
        self.arms = [("A", ws), ("B", against)] if against else [("A", ws)]
        self.forced = act.flags.force
        done = runs(self.m, ws)
        self.dir = "%s/%d-%s" % (root(ws), (done[-1][0] if done else 0) + 1, suite.name)
        self.text, self.legs = "", []

    def say(self, text):
        """A line of the task's output, kept in the run's log."""
        sys.stdout.write(text + "\n")
        sys.stdout.flush()
        self.text += text + "\n"
        self.m.write(self.dir + "/log", self.text)

    def read(self):
        return guards.read(self.inv, self.inv.fleet.here, self.ws, self.preset, task=True, against=self.against)

    def settled(self):
        """The guards once none only time ends is waiting, or once wk_bench_wait has passed."""
        clock = self.inv.clock
        start = clock.now()
        while True:
            found = self.read()
            waiting = [row for _, row in found if row.status == WAITS]
            if not waiting or clock.now() - start >= VARS["wk_bench_wait"]:
                return found
            self.say("waits for %s" % "; ".join("the %s: %s" % (row.name, row.detail) for row in waiting))
            clock.sleep(VARS["wk_bench_poll"])

    def leg(self, k, ws):
        """Run leg `k` of the workspace `ws`'s build: (its exit code, what it printed)."""
        out = "%s/leg-%d.out" % (self.dir, k)
        leg = self.suite.leg(self.preset, self.inv.wk_home, ws, self.names, "%s/leg-%d" % (self.dir, k))
        driver = self.inv.driver(ws.driver, self.m)
        # The leg's output goes to its file, and its standard input is this task's, which pueue holds open: a
        # container's task guard ends what the leg started once that closes (wk.workspace.drivers, GUARD).
        argv = driver.exec_argv(ws, ["sh", "-c", 'exec "$@" > "$0" 2>&1', out] + leg.argv, cwd=leg.cwd, task=True)
        r = self.m.run(argv, stream=True, timeout=VARS["wk_bench_leg_timeout"])
        return r.rc, self.m.read(out) or r.err

    def main(self):
        tasks = self.inv.tasks(self.m)
        for group in WAITING:
            tasks.pause(group)
        try:
            return self.measure()
        finally:
            for group in WAITING:
                tasks.resume(group)

    def order(self, round):
        """The arms of a round, in the order they run: flipped each round in an A/B."""
        return self.arms if round % 2 else self.arms[::-1]

    def measure(self):
        s, at = self.suite, {}
        for letter, ws in self.arms:
            at[letter] = self.m.run(["git", "-C", ws.path + "/src", "rev-parse", "HEAD"]).out.strip()[:12] or "?"
        if self.against:
            self.title = "%s:bench:%s, %s, of %s on %s: A %s at %s, B %s at %s, %d rounds and a first discarded" % (
                self.ws.name, s.name, s.about, self.preset.name, self.inv.fleet.here.name, self.ws.name, at["A"], self.against.name, at["B"],
                self.rounds)
        else:
            self.title = "%s:bench:%s, %s, of %s at %s on %s, %d rounds" % (self.ws.name, s.name, s.about, self.preset.name, at["A"],
                                                                              self.inv.fleet.here.name, self.rounds)
        self.say(self.title + (": " + " ".join(self.names) if self.names else ""))
        self.say("results in " + self.dir)
        if self.forced:
            self.say("forced: a guard that is bad does not void a leg, and each leg says which it was forced past")
        failed, k = None, 0
        for round in range(1, self.rounds + 1 + bool(self.against)):
            for letter, ws in self.order(round):
                for attempt in range(1, VARS["wk_bench_retries"] + 2):
                    if k:
                        self.inv.clock.sleep(VARS["wk_bench_leg_rest"])
                    k += 1
                    entry, failed = self.one(k, round, attempt, letter, ws), None
                    self.legs.append(entry)
                    self.save()
                    if entry["failed"]:
                        failed = "round %d: %s" % (round, entry["failed"])
                        break
                    if entry["void"] is None:
                        break
                    if attempt <= VARS["wk_bench_retries"]:
                        self.inv.clock.sleep(VARS["wk_bench_poll"])
                else:
                    failed = "round %d: every leg%s was void, the last %s" % (round, " of " + letter if self.against else "", self.legs[-1]["void"])
                if failed:
                    break
            if failed:
                break
        summary = self.summary(failed)
        self.m.write(self.dir + "/summary.txt", summary)
        for line in summary.splitlines():
            self.say(line)
        return 1 if failed else 0

    def one(self, k, round, attempt, letter, ws):
        entry = {"leg": k, "round": round, "attempt": attempt, "arm": letter, "ws": ws.name, "score": None, "void": None,
                 "failed": None, "forced": [], "discarded": bool(self.against) and round == 1, "before": {}, "after": {}}
        name = "leg %d (round %d%s)" % (k, round, ", %s %s" % (letter, ws.name) if self.against else "")
        before = self.settled()
        entry["before"] = {row.name: [row.status, row.detail] for _, row in before}
        bad = [row for _, row in before if row.status != OK]
        if bad and not self.forced:
            entry["void"] = "before it, " + "; ".join("%s: %s" % (row.name, row.detail) for row in bad)
            self.say("%s is void and not run: %s" % (name, entry["void"]))
            return entry
        entry["forced"] = ["%s: %s" % (row.name, row.detail) for row in bad]
        self.say(name + (", forced past " + "; ".join(entry["forced"]) if entry["forced"] else "")
                 + (", the first of %s, discarded" % letter if entry["discarded"] else ""))
        rc, out = self.leg(k, ws)
        self.text += out if out.endswith("\n") or not out else out + "\n"
        sys.stdout.write(out)
        after = self.read()
        entry["after"] = {row.name: [row.status, row.detail] for _, row in after}
        if rc:
            entry["failed"] = "leg %d's runner exited %d: %s holds what it printed" % (k, rc, "%s/leg-%d.out" % (self.dir, k))
            self.say(entry["failed"])
            return entry
        entry["score"] = self.suite.score(out)
        if entry["score"] is None:
            entry["failed"] = "leg %d printed no score: %s holds what it printed" % (k, "%s/leg-%d.out" % (self.dir, k))
            self.say(entry["failed"])
            return entry
        # After the leg, the rest, the load and the uptime are its own doing; another task that ran is not.
        voids = [row for guard, row in after if row.status != OK and (not guard.waits or guard.read is guards.tasks)]
        if voids and not self.forced:
            entry["void"] = "after it, " + "; ".join("%s: %s" % (row.name, row.detail) for row in voids)
            self.say("leg %d scored %s %s, and is void: %s" % (k, entry["score"], self.suite.unit, entry["void"]))
            return entry
        entry["forced"] += ["%s: %s" % (row.name, row.detail) for row in voids]
        self.say("leg %d scored %s %s" % (k, entry["score"], self.suite.unit))
        return entry

    def save(self):
        self.m.write(self.dir + "/legs.json", json.dumps(self.legs, indent=1) + "\n")

    def scores(self, letter):
        return [leg["score"] for leg in self.legs if leg["arm"] == letter and leg["score"] is not None and leg["void"] is None
                and not leg["discarded"]]

    def arm(self, scores, lead):
        """An arm's lines: its mean of the legs and their spread, and the interval of its mean."""
        s = self.suite
        mean = sum(scores) / len(scores)
        lines = ["%s%.3f %s (%s is better), the mean of %d legs: %s" % (lead, mean, s.unit, s.better, len(scores),
                                                                       ", ".join("%g" % x for x in scores))]
        if len(scores) > 1:
            sd = stats(scores)[1]
            half = t95(len(scores) - 1) * sd / math.sqrt(len(scores))
            lines.append("%s%.2f%% a round (sd %.3f); the mean is within +-%.2f%% (95%%, %d rounds)"
                         % ("    spread: " if self.against else "spread: ", 100 * sd / mean, sd, 100 * half / mean, len(scores)))
        return lines

    def summary(self, failed):
        lines = [self.title + (": " + " ".join(self.names) if self.names else "")]
        forced = sorted({f for leg in self.legs for f in leg["forced"]})
        if forced:
            lines.append("FORCED past: " + "; ".join(forced))
        if failed:
            lines.append("NOT MEASURED: " + failed)
        for letter, ws in self.arms:
            scores = self.scores(letter)
            if scores:
                lines += self.arm(scores, "%s %s: " % (letter, ws.name) if self.against else "score: ")
        if self.against:
            lines.append(self.difference())
            first = [leg for leg in self.legs if leg["discarded"] and leg["score"] is not None and leg["void"] is None]
            lines.append("discarded: %s" % (", ".join("leg %d (%s, %g)" % (leg["leg"], leg["arm"], leg["score"]) for leg in first) or "none")
                         + ", the first of each arm")
        void = [leg for leg in self.legs if leg["void"]]
        lines.append("void: %s" % (len(void) or "none"))
        lines += ["    leg %d (round %d): %s" % (leg["leg"], leg["round"], leg["void"]) for leg in void]
        lines.append("directory: " + self.dir)
        return "\n".join(lines) + "\n"

    def difference(self):
        """B's mean against A's, its 95% interval, and whether the interval resolves a difference."""
        a, b, s = self.scores("A"), self.scores("B"), self.suite
        if len(a) < 2 or len(b) < 2:
            return "B against A: no difference resolved: an interval needs 2 legs of each arm, and there are %d and %d" % (len(a), len(b))
        d, low, high = welch(a, b)
        said = "B against A: %+.2f%%, its 95%% interval %+.2f%% to %+.2f%% (Welch's t, %d and %d legs): " % (d, low, high, len(a), len(b))
        if low <= 0 <= high:
            return said + "no difference resolved, the interval spans 0"
        better = (d > 0) == (s.better == HIGHER)
        return said + "B is %s, so %s" % ("higher" if d > 0 else "lower", "better" if better else "worse")

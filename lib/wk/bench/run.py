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
waited out again, the fixes run, and the leg is run once more; more void legs over the run than it has rounds end it
NOT MEASURED, naming each, and a void leg's numbers are never the result. Forced, nothing is void, and the summary says what it was forced past. At its end, whatever its
outcome, what the fixes changed is put back (each guard's `restore`, K22), which the log says.

On a bench board (PLAN.md K21b-6) the task is the board's builder's, in the board's own group (`--on <board>`), and the
guards read are the board's, over ssh. Before anything else it holds the board (guards.HOLD, which keeps its watchdog
from rebooting it) and runs the suite's `ready` steps (what the legs read, synced there); a guard only time ends that
is waited for before every leg (`each`: the board's temperature) is waited for again before each leg after the first.
At its end it releases the hold, unless another task waits in the board's group, which would find the board rebooting."""

import json
import os
import re
import sys

from wk import webkit
from wk.bench import guards, suites
from wk.core import act, seams
from wk.core.act import logged
from wk.core.errors import Unreachable
from wk.core.machine import BOOT_ID, Ssh
from wk.core.hooks import OK, UNKNOWN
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


def hold(inv, board):
    """The board held (guards.HOLD, which keeps its watchdog from rebooting it) for a task of its group: None, or why not."""
    try:
        inv.machine(board.name).write(guards.HOLD, "")
    except Unreachable:
        return "%s does not answer ssh: `wk board boot %s`" % (board.name, board.name)
    return None


def release(inv, board):
    """At a board's task's end, the hold released unless another task waits in the board's group (a bench, a PGO
    build's collection), which would find the board rebooting; the line that says which."""
    waiting = [t.label for t in inv.tasks(inv.here).status() if t.group == board.name and t.state == seams.QUEUED]
    if waiting:
        return "keeps %s held: %s waits" % (board.name, ", ".join(waiting))
    try:
        inv.machine(board.name).remove(guards.HOLD)
        return "releases %s (%s)" % (board.name, guards.HOLD)
    except Unreachable:
        return "cannot release %s, which does not answer ssh: its watchdog reboots it once the hold is gone" % board.name


POLL = 10


def answers(m):
    """Whether the board `m` answers ssh with its version file."""
    try:
        return m.read(guards.VERSION) is not None
    except Unreachable:
        return False


def boot_of(m):
    """The board `m`'s boot id (machine.BOOT_ID), or None where it does not answer ssh."""
    try:
        return (m.read(BOOT_ID) or "").strip()
    except Unreachable:
        return None


def rebooted(inv, m, before):
    """None once the board `m` answers with a boot other than `before` (its boot_of when told to reboot), within twice
    wk_boot_wait (the time it had to go down and the time to come up); else why not, after the board's name: it still
    runs that boot, or it does not answer."""
    wait = 2 * VARS["wk_boot_wait"]
    if inv.clock.wait_until(lambda: boot_of(m) not in (None, before), wait, POLL):
        return None
    if boot_of(m) == before:
        return "still runs the boot it had after %d s: it did not reboot" % wait
    return "did not answer within %d s of its reboot" % wait


def image_of(inv, board, ws):
    """The version line of the image `ws` built for `board` (its image preset's `wk-built`, line two), or None where it
    built none: then a bench of it runs on whatever image the board runs (K21b-23)."""
    preset = webkit.resolve(board.get("image"), "linux")
    lines = (inv.here.read(webkit.built(preset, ws.path + "/build")) or "").splitlines()
    return lines[1].strip() if len(lines) > 1 and lines[1].strip() else None


# The firmware's one-shot boot of a slot's boot partition (a: 3, b: 6): the reboot(2) argument, which systemd 255 takes
# as `--reboot-argument=` alone ("Too many arguments." to the positional form the documentation still shows: the Pi 4,
# 2026-12-08), issued by wk itself so that the running system's own wk-ab need not be the current one.
PARTITION = {"a": 3, "b": 6}


# wk-ab (lib/wk/bench/yocto/wk-ab.sh) as this checkout holds it, typed to the board, not the copy the running system's
# image installed: the Pi 5's rescue (slot r) is the first install's image, whose wk-ab predates its /dev/root fix, so
# from it every slot read "the root is /dev/root" and a collection ended "no slot of rpi5 holds ..." (2026-12-16).
WK_AB = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "yocto", "wk-ab.sh")).read()


def wk_ab(*args):
    """The argv that runs this checkout's wk-ab with `args` on a board."""
    return ["sh", "-c", WK_AB, "wk-ab"] + list(args)


def reboot_into(slot):
    """The command that reboots a board once into `slot`'s boot partition."""
    return ["systemctl", "reboot", "--reboot-argument=%d" % PARTITION[slot]]


def on_image(inv, board, want, say, slot=None, known=False):
    """The board runs the image whose version line is `want`, in the slot `slot` where one is named (PLAN.md K21b-23; the
    person, Q35: an A/B on a board is of whole images, arm A in slot a and arm B in slot b, a boot at every change of
    arm): nothing where it does already; else the slot (the one holding the image, `wk-ab version`, where none is named)
    is booted once (`reboot_into`), the board waited for until it stops answering and until it answers again
    (wk_boot_wait each), its version file read back, and the hold written again (a boot empties /run). (True where it
    rebooted, None) or (False, why not: the board does not answer, no slot holds the image, it did not reboot, it did
    not come back, or it came back running another image). With `known`, `slot` holds the image by construction (a flash
    just wrote and read it back, or a first install the whole medium) and is booted without asking the running system
    what the slot holds (`wk-ab version`, which the running system's script may not answer: the Pi 5's first install,
    2026-12-08, from a rescue slot whose script could not name its medium)."""
    m = inv.machine(board.name)
    try:
        now = (m.read(guards.VERSION) or "").strip()
    except Unreachable:
        return False, "%s does not answer ssh: `wk board boot %s`" % (board.name, board.name)
    running = m.run(wk_ab("slot")).out.strip() if slot else None
    if now == want and (slot is None or running == slot):
        return False, None
    holds = {}
    for s in ("a", "b"):
        if known and slot:
            holds[s] = want if s == slot else None
            continue
        r = m.run(wk_ab("version", s))
        holds[s] = r.out.strip() if r.ok else None
    found = [slot] if slot else [s for s, line in holds.items() if line == want]
    if not found or holds.get(found[0]) != want:
        return False, "no slot of %s holds %s%s (a: %s; b: %s): `wk board flash %s <ws> --slot a|b` puts it there" % (
            board.name, want, " in slot %s" % slot if slot else "", holds["a"] or "no image", holds["b"] or "no image", board.name)
    say("boots slot %s of %s once (%s; it runs %s in slot %s)" % (found[0], board.name, want, now, running or "?"))
    before = boot_of(m)
    try:
        m.act(reboot_into(found[0]))
    except Unreachable:
        pass     # the reboot cut the session: expected
    if act.flags.dry_run:
        return True, None
    why = rebooted(inv, m, before)
    if why:
        return False, "%s %s%s" % (board.name, why, ": the one-shot expired, and its next boot is the rescue" if why.startswith("did not answer") else "")
    now = (m.read(guards.VERSION) or "").strip()
    if now != want:
        return False, "%s came back running %s, not %s" % (board.name, now, want)
    m.write(guards.HOLD, "")
    return True, None


def settled(inv, conf, read, say, between=False):
    """Returns once the load and the other tasks are ok and the rest and the uptime have been slept to their end, or
    once wk_bench_wait has passed. The rest is computed once nothing runs, as a task ending starts it. `between` two
    legs, only the guards waited for before each leg (`each`). `read(which)`: the task's reading of the guards `which`
    takes on `conf`; `say`: a line of its log."""
    c, clock = guards.context(inv, conf, task=True), inv.clock
    timed = [g for g in guards.GUARDS if g.left and conf.kind in g.kinds and not between]
    start = clock.now()
    while clock.now() - start < VARS["wk_bench_wait"]:
        waiting = [row for _, row in read(lambda g: g.waits and not g.left and (g.each or not between)) if row.status != OK]
        if waiting:
            say("waits for %s" % "; ".join("the %s: %s" % (row.name, row.detail) for row in waiting))
            clock.sleep(VARS["wk_bench_poll"])
            continue
        left = max([g.left(c) for g in timed] or [0])
        if not left:
            break
        say("sleeps %s for %s" % (minutes(left), "; ".join("the %s: %s" % (row.name, row.detail)
                                                         for _, row in read(lambda g: g in timed) if row.status != OK)))
        clock.sleep(left)


def fixed(inv, conf, say):
    """Each guard of `conf` wk puts right itself, put right: {its name: what its fix said}, each said."""
    done = guards.fix(inv, conf)
    for name, said in done:
        say("sets the %s: %s" % (name, said))
    return dict(done)


def start(inv, conf, read, say):
    """A task's start on `conf`, a benchmark's or a PGO build's collection's (tolken, 2026-12-06: a collection that read
    its guards without waiting ended NOT BUILT on a thermal pressure the rest after its own instrumented build would have
    ended): the waits waited out (settled), the fixes run (fixed), then every guard read. ({fix: what it said}, the
    reading)."""
    settled(inv, conf, read, say)
    return fixed(inv, conf, say), read()


# One upstream command's shell line (K14): its output through tee to its file ($0) and to the task's log as it is written,
# so a long phase is seen alive by `wk status` (2026-12-05: an instrumented build 11 min silent, called stalled), its exit
# code kept in a sidecar, $0.rc, since POSIX sh has no pipefail.
STEP = 'mkdir -p "${0%/*}" && { "$@" 2>&1; echo $? > "$0.rc"; } | tee "$0"; exit "$(cat "$0.rc")"'


class Run:
    def __init__(self, inv, ws, suite, preset, rounds, names, against=None, board=None):
        self.inv, self.m, self.ws, self.suite, self.preset, self.rounds, self.names = inv, inv.here, ws, suite, preset, rounds, names
        # The machine measured and its guards': this server, or the bench board it runs for.
        self.home, self.board, self.conf, self.against = inv.wk_home, board, board or inv.fleet.here, against
        # The arms: (letter, workspace); one, or A and B.
        self.arms = [("A", ws), ("B", against)] if against else [("A", ws)]
        # On a board, the image each arm's workspace built for it, if any (K21b-23): a leg runs on that image in its
        # arm's slot (A in a, B in b), booted once where the board runs another slot: a boot at every change of arm.
        self.images = {letter: image_of(inv, board, w) for letter, w in self.arms} if board else {}
        done = runs(self.m, ws)
        self.base = "%s/%d-%s" % (root(ws), (done[-1][0] if done else 0) + 1, suite.name)
        self.legs, self.text, self.readings, self.forced, self.before, self.fixes, self.legged = [], "", {}, [], {}, False, False
        self.since = None      # while a leg's reading is taken: (when the leg started, the processes' cpu times then)
        self.guarded = suites.guarded(suite, board)

    def say(self, text):
        """A line of the task's output, kept in the run's log."""
        sys.stdout.write(text + "\n")
        sys.stdout.flush()
        self.text += text + "\n"
        self.m.write(self.base + "/log", self.text)

    def read(self, which=lambda guard: True):
        """The guards `which` takes, each compared where it compares with the task's previous reading of it."""
        found = guards.read(self.inv, self.conf, self.ws, self.preset, task=True, against=self.against,
                            which=lambda g: which(g) and (self.guarded or g.bench), before=self.before,
                            legged=self.legged, since=self.since)
        self.before.update((row.name, row.detail) for _, row in found)
        return found

    def ran(self, leg):
        """The leg's steps run, with every process's cpu time taken before and the guards read after, the cpu's over the
        whole leg (guards.busiest): (why it failed, or None; the reading)."""
        self.since, self.lost = (self.inv.clock.now(), guards.cpu_times(self.m)), False
        failed = self.steps(leg.steps)
        self.legged = True
        found = self.read()
        self.since = None
        return failed, found

    def settled(self, between=False):
        if self.guarded:
            settled(self.inv, self.conf, self.read, self.say, between)

    def fixed(self):
        """Each guard wk puts right itself, put right: {its name: what its fix said}, each said in the log; none for a suite
        that is not guarded (suites.guarded)."""
        if not self.guarded:
            return {}
        self.fixes = True
        return fixed(self.inv, self.conf, self.say)

    def restored(self):
        """What the fixes changed, put back, each said in the log; on a board, the hold released unless another task waits
        in its group."""
        for name, said in guards.fix(self.inv, self.conf, "restore") if self.fixes else []:
            self.say("restores the %s: %s" % (name, said))
        if self.board:
            self.say(release(self.inv, self.board))

    def held(self):
        """On a board, the hold written and the suite's ready steps run; None, or why the run cannot start."""
        if not self.board:
            return None
        unheld = hold(self.inv, self.board)
        if unheld:
            return "NOT RUN: " + unheld
        self.say("holds %s (%s)" % (self.board.name, guards.HOLD))
        failed = self.steps(self.suite.ready(self))
        return "FAILED: " + failed if failed else None

    def kept(self, when, found, more=None):
        self.readings[when] = found if isinstance(found, dict) else {row.name: [row.status, row.detail] for _, row in found}
        self.readings[when].update(more or {})
        self.m.write(self.base + "/guards.json", json.dumps(self.readings, indent=1) + "\n")

    def clocked(self, leg):
        """On a board, the clock the leg really ran at, from perf stat's counts read back beside its result (suites.counts):
        {"clock over the leg": [status, detail]}, said in the log; a reading, never a void. Nothing elsewhere."""
        if not self.board:
            return {}
        text = self.m.read("%s/perf.txt" % leg.dir(self)) or ""
        found = {}
        for line in text.splitlines():
            words = line.split(",")
            if len(words) >= 3 and words[0].replace(".", "", 1).isdigit():
                found[words[2]] = float(words[0])
        if "cycles" in found and found.get("task-clock"):
            row = [OK, "%.3f GHz over %.1f s of cpu (cycles over task-clock)" % (found["cycles"] / (found["task-clock"] / 1000) / 1e9, found["task-clock"] / 1000)]
        else:
            row = [UNKNOWN, "perf stat counted no cycles: %s" % (" ".join(text.split()) or "no perf.txt read back")]
        self.say("clock over the leg: " + row[1])
        return {"clock over the leg": row}

    def step(self, step):
        """Run one upstream command, its output to its file and to the log; None, or why the run failed."""
        sh = ["sh", "-c", STEP, step.out] + step.argv
        argv = self.inv.driver(self.ws.driver, self.m).exec_argv(self.ws, sh, cwd=step.cwd, task=True) if step.cwd else sh
        r = self.m.run(argv, stream=True, timeout=VARS["wk_bench_timeout"], env=Ssh.of(self.board).env if self.board else None)
        out = self.m.read(step.out) or r.err
        self.text += out if out.endswith("\n") or not out else out + "\n"
        if r.rc:
            # 255 is ssh's own exit, the connection's: on a board's step, a Wi-Fi that dropped for the keep-alives' 45 s (rpi5,
            # 2026-12-18 03:03 and 04:37: the leg's output stopped, ssh exited 255 after 45 s of silence, the board's journal
            # shows it up and soliciting its router again; two legs in two hours). The leg is void, not the run (Run.legs).
            self.lost = bool(self.board) and r.rc == 255
            return logged("%s exited %d; " % (step.name or (step.argv[0] if step.cwd else " ".join(step.argv[:2])), r.rc), out, step.out)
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
        """What a reading after a leg voids it for: a guard bad or unread, another task that ran, or a process busy over
        the leg (the other guards only time ends are the leg's own doing)."""
        return ["%s: %s" % (row.name, row.detail) for guard, row in found
                if row.status != OK and (not guard.waits or guard.read in (guards.tasks, guards.busiest))]

    def main(self):
        self.head = self.title() + (": " + " ".join(self.names) if self.names else "")
        self.say(self.head)
        self.say("results in " + self.base)
        unready = self.held()
        if unready:
            return self.end([unready], 1)
        if not self.guarded:
            self.say("reads the products alone: %s interleaves its arms itself (suites.guarded)" % self.suite.name)
        self.settled()
        fixes, found = self.fixed(), self.read()
        self.kept("fixed", fixes)
        self.kept("start", found)
        bad = ["%s: %s" % (row.name, row.detail) for _, row in found if row.status != OK]
        if bad and not act.flags.force:
            return self.end(["NOT RUN: at its start, " + "; ".join(bad)], 1)
        self.forced += bad
        self.legs = self.suite.legs(self)
        void, kept = [], {letter: [] for letter, _ in self.arms}
        warm = [leg.name for leg in self.legs if leg.warm]
        if warm:
            self.say("warm-up legs %s: run, read and discarded" % " ".join(warm))
        self.say("legs: " + " ".join(leg.name for leg in self.legs))
        for leg in self.legs:
            if leg is not self.legs[0]:
                self.settled(between=True)
            want = self.images.get(leg.letter)
            if want:
                rebooted, failed = on_image(self.inv, self.board, want, self.say, slot=leg.letter.lower())
                if failed:
                    return self.end(void + ["NOT RUN: " + failed], 1)
                if rebooted:
                    # A boot undoes the fixes: the image starts chronyd again (moose, 2026-12-18 04:1x: legs 1-A and 1-B, the
                    # first measured after each arm's boot, were void at their end, "chronyd runs", and run again).
                    self.kept(leg.name + " fixed", self.fixed())
                if rebooted and not leg.warm:
                    # Every boot is a new machine state: one leg of the arm run and discarded first, as the run's start has.
                    self.say("leg %s (warm-up, after the boot)" % leg.name)
                    failed, found = self.ran(leg)
                    self.kept(leg.name + " warm", found, self.clocked(leg))
                    if failed:
                        return self.end(void + ["FAILED: " + failed], 1)
                    self.settled(between=True)
            while True:
                self.say("leg " + leg.name + (" (warm-up)" if leg.warm else ""))
                failed, found = self.ran(leg)
                if failed and not self.lost:
                    self.kept(leg.name, found)
                    return self.end(void + ["FAILED: " + failed], 1)
                voids = ["the connection to %s was lost during it (ssh exited 255)" % self.board.name] if failed else [] if leg.warm else self.judged(found)
                if not voids or (act.flags.force and not failed):
                    self.kept(leg.name, found, self.clocked(leg))
                    self.forced += voids
                    break
                self.kept(leg.name + " void", found)
                void.append("VOID: leg %s (%s)%s: %s" % (leg.name, leg.dir(self), "" if failed else ", at its end", "; ".join(voids)))
                if len(void) > self.rounds:
                    # A void leg is run again, as many times over the run as it has rounds (tolken, 2026-12-11: two void
                    # legs ended a 36-round run at its 17th, extra-tooling-issues.md 19); a void leg's numbers are never the result.
                    self.say(void[-1])
                    return self.end(void + ["NOT MEASURED: %d legs were void, more than the run's %d rounds, and a void leg's numbers are never the result"
                                            % (len(void), self.rounds)], 1)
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
        self.restored()
        forced = list(dict.fromkeys(self.forced))
        summary = "\n".join([self.head] + (["FORCED past: " + "; ".join(forced)] if forced else []) + lines + ["directory: " + self.base]) + "\n"
        self.m.write(self.base + "/summary.txt", summary)
        for line in summary.splitlines():
            self.say(line)
        return code

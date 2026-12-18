"""The Tasks seam over pueue: one daemon per machine, run from wk's pinned binaries under wk's own config, so its
socket and logs are at one path whatever XDG variables a login has. The playbook's pueue role installs both.

Coded against pueue VERSION; tests/data/pueue-status.json is its pueue_lib/tests/data/v4.0.0_state.json:
    status --json            {"tasks": {"<id>": {id, created_at, command, group, label, status}}, "groups": {name: {parallel_tasks}}}
    status                   {"Queued" | "Stashed" | "Locked": {...}} | {"Running" | "Paused": {start}} | {"Done": {end, result}}
    result                   "Success" | {"Failed": rc} | "Killed" | {"FailedToSpawn": text} | "Errored" | "DependencyFailed"
                             (DependencyFailed: never run, a task it was added --after did not succeed; failed with rc None)
    log <id> --json --full   {"<id>": {"output": text}}
    groups                   {name: {"status": "Running" | "Paused", "parallel_tasks": n}}
    add --print-task-id      prints the id; the command is one string, run by `sh -c`
    add --after <id>...      queued until each id has succeeded; one that fails or is killed fails it (DependencyFailed)
    wait --quiet <id>        blocks until the task is Done, whatever its result (exit 0, as for an id it does not know)
    <pueue_directory>/task_logs/<id>.log is the task's output as it grows"""

import datetime
import json
import re
import shlex
import sys

from wk.core import seams
from wk.core.act import die
from wk.core.machine import TIMED_OUT, Result
from wk.core.vars import VARS
from wk.tasks import status

VERSION = VARS["wk_pueue_version"]
# pueue's own group, where `read` runs its one-shot tasks at once. Every other group is one of wk's, made by the first
# task added to it, read back, and run one task at a time: the build group (builds, tests and the server's benchmarks),
# and on a bench board's builder the board's (`wk bench --on <board>`, K21b-6).
DEFAULT = "default"
# pueue gives a task the environment `pueue add` ran in: a login's PATH, and on a Mac the SDKROOT, CPATH and
# LIBRARY_PATH that Apple's /usr/bin/python3 exports to what it runs (measured: WebKit's Makefile turns SDKROOT into a
# --sdk it refuses). A task starts from an empty environment with the system's PATH and these of the login's, and
# PUEUE_GROUP, which pueue gives a task: `wk bench` re-entered in its task reads it.
KEPT = ("HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "LANG", "XDG_RUNTIME_DIR", "PUEUE_GROUP")
CLEAN = "env -i PATH=/usr/bin:/bin:/usr/sbin:/sbin " + " ".join('${%s+"%s=$%s"}' % (k, k, k) for k in KEPT)
# Two listings of every process's cpu time, one second apart, between which `wk status` reads what works while a task's
# log is silent (a Mac's ps has no -A for every user's processes; its own then).
GAIN = 1
BUSY = ["sh", "-c", "p() { ps -A -o pid,time,comm 2>/dev/null || ps -o pid,time,comm; }; p; echo ---; sleep %d; p" % GAIN]
MTIMES = """import os, sys
for name in os.listdir(sys.argv[1]):
    if name.endswith(".log"):
        print(name[:-4], os.path.getmtime(os.path.join(sys.argv[1], name)))"""


def stamp(text):
    """pueue's RFC 3339 time. datetime (3.9) reads neither its nanoseconds nor its Z."""
    return datetime.datetime.fromisoformat(re.sub(r"(\.\d{6})\d*", r"\1", text).replace("Z", "+00:00")).timestamp()


def job(row):
    (kind, detail), = row["status"].items()
    rc, at = None, row["created_at"]
    if kind in ("Running", "Paused"):
        state, at = seams.RUNNING, detail["start"]
    elif kind != "Done":
        state = seams.QUEUED
    else:
        result, at = detail["result"], detail["end"]
        if result == "Success":
            state, rc = seams.DONE, 0
        elif result == "Killed":
            state = seams.KILLED
        elif result == "DependencyFailed":
            state = seams.FAILED           # rc None: it never ran, and has no log
        else:
            state, rc = seams.FAILED, result.get("Failed", 1) if isinstance(result, dict) else 1
    return seams.Task(row["id"], row["label"] or "", row["group"], state, row["command"], rc, stamp(at), tuple(row.get("dependencies") or ()))


def jobs(state):
    return sorted((job(row) for row in state["tasks"].values()), key=lambda j: j.id)


class Pueue(seams.Tasks):
    def __init__(self, inv, machine):
        home = inv.wk_home_on(machine)
        self.m, self.clock = machine, inv.clock
        self.bin, self.dir = "%s/cache/pueue-%s" % (home, VERSION), home + "/pueue"
        self.config = self.dir + "/pueue.yml"

    def argv(self, *words):
        return [self.bin + "/pueue", "--config", self.config] + list(words)

    def state(self):
        r = self.m.run(self.argv("status", "--json"))
        if not r.ok:
            die("pueue does not answer on %s: %s\n    `wk machine setup %s` installs and starts it"
                % (self.m.name, r.err.strip(), self.m.name))
        return json.loads(r.out)

    def _act(self, *words):
        r = self.m.act(self.argv(*words))
        if not r.ok:
            die("pueue %s failed on %s: %s\n    `wk doctor` says whether its daemon answers" % (words[0], self.m.name, r.err.strip()))
        return r.out

    def limit(self, group, parallel):
        """Make `group` run `parallel` tasks at once."""
        have = self.state()["groups"].get(group)
        if have is None:
            self._act("group", "add", group, "--parallel", str(parallel))
        elif have["parallel_tasks"] != parallel:
            self._act("parallel", str(parallel), "--group", group)

    def add(self, argv, label, group=DEFAULT, cwd=None, after=(), priority=0):
        if group != DEFAULT:
            self.limit(group, 1)
        out = self._act("add", "--print-task-id", "--group", group, "--label", label, "--working-directory", cwd or self.m.home,
                        *(["--after"] + [str(i) for i in after] if after else []), *(["--priority", str(priority)] if priority else []),
                        "--", CLEAN + " " + shlex.join(argv))
        return int(out) if out else None

    def status(self):
        return jobs(self.state())

    def _one(self, id):
        return [j for j in self.status() if j.id == id][0]

    def log(self, id):
        r = self.m.run(self.argv("log", str(id), "--json", "--full"))
        if not r.ok:
            die("pueue has no log of task %d on %s: %s" % (id, self.m.name, r.err.strip()))
        return json.loads(r.out)[str(id)]["output"]

    def path(self, id):
        return "%s/task_logs/%d.log" % (self.dir, id)

    def kill(self, *ids):
        """pueue kills only what runs; a queued task is taken out of the queue, every queued one in one `pueue remove`:
        pueue 4.0.5 refuses to remove a queued task that another not removed with it depends on ("The command failed
        for tasks: 44", tolken 2026-12-06, where 45 and 46 were --after 44; is_task_removable in its daemon's state.rs
        allows it when the dependants are in the same call). The queued go first, or one starts as the running dies."""
        tasks = {t.id: t for t in self.status()}
        queued = [str(i) for i in ids if tasks[i].state == seams.QUEUED]
        if queued:
            self._act("remove", *queued)
        # SIGTERM, not pueue's own kill, which is SIGKILL to the task's process group (measured, pueue 4.0.5): wk's
        # terminate handler never ran on it, and the task's children in their sessions (a leg's ssh and run-benchmark on
        # the board, a build in its container) lived on, extra-tooling-issues.md 17 again. pueue reports the task killed
        # either way; a task under timeout that ignores TERM is killed a minute later (wk.tasks.launch.bounded).
        for i in ids:
            if tasks[i].state != seams.QUEUED and not tasks[i].ended:
                self._act("kill", "--signal", "sigterm", str(i))

    def forget(self, ids):
        if ids:
            self._act("remove", *[str(i) for i in ids])

    def wait(self, id, timeout=None):
        """One `pueue wait`, which polls the daemon from inside itself, cut at `timeout`. Not a `pueue status` a poll:
        on moose each start of the client costs 0.14 s of a core (its static binary unpacks itself), which a
        benchmark's cpu guard read as "pueue takes 19% of a core" (STATUS.md)."""
        r = self.m.run(self.argv("wait", "--quiet", str(id)), timeout=timeout)
        if not r.ok and r.rc != TIMED_OUT:
            die("pueue wait failed on %s: %s" % (self.m.name, r.err.strip()))
        return self._one(id)

    def follow(self, id):
        r = self.m.run(self.argv("follow", str(id)), stream=True)
        sys.stdout.write(r.out)

    def read(self, argv, timeout):
        """`pueue add --immediate` in pueue's own default group, wait, its log, `pueue remove`: each a read of wk's (a
        readonly command may make it), as the task is gone when it returns."""
        r = self.m.run(self.argv("add", "--immediate", "--print-task-id", "--group", DEFAULT, "--label", "wk:read",
                                 "--working-directory", self.m.home, "--", CLEAN + " " + shlex.join(argv)))
        if not r.ok or not r.out.strip().isdigit():
            die("pueue add failed on %s: %s\n    `wk doctor` says whether its daemon answers" % (self.m.name, r.err.strip()))
        id = int(r.out)
        try:
            task = self.wait(id, timeout)
            if not task.ended:
                self.m.run(self.argv("kill", str(id)))
                self.wait(id, 10)
                return Result(TIMED_OUT, "", "the task did not end in %d s" % timeout)
            return Result(1 if task.rc is None else task.rc, self.log(id))
        finally:
            self.m.run(self.argv("remove", str(id)))

    def busy(self):
        r = self.m.run(BUSY)
        return status.gained(*r.out.split("---\n", 1), GAIN) if r.ok and "---\n" in r.out else None

    def paused(self):
        return sorted(name for name, group in self.state()["groups"].items() if group.get("status") == "Paused")

    def start(self, group):
        self._act("start", "--group", group)

    def quiet(self):
        r = self.m.run(["python3", "-I", "-c", MTIMES, self.dir + "/task_logs"])
        if not r.ok:
            die("cannot read when the task logs on %s last grew: %s" % (self.m.name, r.err.strip()))
        now = self.clock.now()
        return {int(id): now - float(mtime) for id, mtime in (line.split() for line in r.out.splitlines())}

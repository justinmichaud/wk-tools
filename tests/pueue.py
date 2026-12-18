"""A pueue daemon for a Fake machine, and a World whose commands reach it through the real client.

    w = world()                         # World(seams={"tasks": wk.tasks.tasks}), each server with a daemon and a probe
    w.pueue["lin"].tasks                # {id: the task as `status --json` prints it}
    w.pueue["lin"].finish(0, rc=1, log="...")
    w.pueue["lin"].ending(rc, log)      # the next task followed ends that way while it is followed
    w.pueue["lin"].grew[0] = t          # when task 0's log last grew (default: when it started)
    w.pueue["lin"].hang = True          # a task added --immediate (a read) runs until finished, not at once on the machine
    w.probe["lin"] = "cores 4\\n..."    # what the sizing probe prints in a workspace there
    w.missing["lin"] = "fast/x.html\\n" # what the layout-test existence check prints there
    added(w, "lin")                     # the argv of every task added there

The daemon's state is the file <wk home>/pueue/state.json, so World.state() and the kill-point checks see it."""

import datetime
import json
import shlex
import types

from tests.world import World
from wk import webkit
from wk.core.machine import TIMED_OUT, Result
from wk.tasks import pueue, sizing, tasks
from wk.tasks.pueue import BUSY, MTIMES, Pueue

LINUX = "cores 16\navailable_kb 67108864\n"
MAC = "cores 10\ntotal_bytes 34359738368\n"


def iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat()


def bare(clock):
    """As much of an inv as the client asks: a clock, and where a machine's wk home is."""
    return types.SimpleNamespace(wk_home_on=lambda machine: machine.home + "/wk", clock=clock)


class FakePueue:
    def __init__(self, machine, clock, up=True):
        self.m, self.clock, self.logs, self.grew, self.endings = machine, clock, {}, {}, []
        self.cpu = {}           # {name: seconds a process gains over the busy reading's second}: an idle machine has none
        self.hang = False       # a task added --immediate runs on the machine at once, unless this is set
        self.client = Pueue(bare(clock), machine)
        self.path = self.client.dir + "/state.json"
        machine.on(self.client.argv(), self.answer)
        machine.on(["python3", "-I", "-c", MTIMES], lambda call: "".join("%d %r\n" % item for item in sorted(self.grew.items())))
        machine.on(BUSY, lambda call: "  PID     TIME COMMAND\n    1 00:00:01 init\n" + "".join("%5d 00:00:00 %s\n" % (10 + i, name) for i, name in enumerate(self.cpu))
                   + "---\n  PID     TIME COMMAND\n    1 00:00:01 init\n" + "".join("%5d 00:00:%02d %s\n" % (10 + i, s, name) for i, (name, s) in enumerate(self.cpu.items())))
        if up:
            self.start()

    def start(self):
        self.save({"tasks": {}, "groups": {"default": {"status": "Running", "parallel_tasks": 1}}})

    @property
    def state(self):
        return json.loads(self.m.files[self.path])

    @property
    def tasks(self):
        return {int(id): task for id, task in self.state["tasks"].items()}

    def save(self, state):
        self.m.files[self.path] = json.dumps(state, sort_keys=True)

    def _schedule(self, state):
        for task in sorted(state["tasks"].values(), key=lambda t: (-t.get("priority", 0), t["id"])):     # pueue: the higher priority first among the ready
            running = sum(1 for t in state["tasks"].values() if t["group"] == task["group"] and "Running" in t["status"])
            group = state["groups"][task["group"]]
            if group.get("status") == "Paused":
                continue
            # pueue 4.0.5 with --after: a dependency not done keeps it queued; one that failed fails it.
            deps = [state["tasks"][str(i)]["status"] for i in task.get("dependencies", []) if str(i) in state["tasks"]]
            if "Queued" in task["status"] and any("Done" in d and d["Done"]["result"] != "Success" for d in deps):
                task["status"] = {"Done": {"enqueued_at": task["created_at"], "start": iso(self.clock.now()), "end": iso(self.clock.now()),
                                           "result": "DependencyFailed"}}
                continue
            if any("Done" not in d for d in deps):
                continue
            if "Queued" in task["status"] and running < group["parallel_tasks"]:
                task["status"] = {"Running": {"enqueued_at": task["created_at"], "start": iso(self.clock.now())}}
                self.grew[task["id"]] = self.clock.now()
        self.save(state)

    def finish(self, id, rc=0, log="", result=None):
        state = self.state
        task = state["tasks"][str(id)]
        task["status"] = {"Done": {"enqueued_at": task["created_at"], "start": task["status"]["Running"]["start"],
                                   "end": iso(self.clock.now()), "result": result or ({"Failed": rc} if rc else "Success")}}
        self.logs[id] = log
        self._schedule(state)

    def ending(self, rc=0, log=""):
        self.endings.append((rc, log))

    def answer(self, call):
        words = list(call.argv[3:])
        if self.path not in self.m.files:
            return Result(1, "", "Error: Failed to connect to the daemon")
        state = self.state
        if words == ["status", "--json"]:
            return json.dumps(state)
        if words[:2] == ["group", "add"]:
            if words[2] in state["groups"]:
                return Result(1, "", 'Group "%s" already exists' % words[2])
            state["groups"][words[2]] = {"status": "Running", "parallel_tasks": int(words[4])}
        elif words[0] == "parallel":
            state["groups"][words[3]]["parallel_tasks"] = int(words[1])
        elif words[:2] == ["start", "--group"]:
            state["groups"][words[2]]["status"] = "Running"
            self.save(state)
            self._schedule(state)
        elif words[0] == "add":
            immediate = "--immediate" in words
            words = [w for w in words if w != "--immediate"]
            cut = words.index("--")
            opts, flags, after, priority, i = words[1:cut], {}, [], 0, 0
            while i < len(opts):
                if opts[i] == "--print-task-id":
                    i += 1
                elif opts[i] == "--after":
                    i += 1
                    while i < len(opts) and not opts[i].startswith("--"):
                        after.append(int(opts[i]))
                        i += 1
                elif opts[i] == "--priority":
                    priority, i = int(opts[i + 1]), i + 2
                else:
                    flags[opts[i]], i = opts[i + 1], i + 2
            if flags["--group"] not in state["groups"]:
                return Result(1, "", 'Group "%s" does not exist' % flags["--group"])
            id = max([t["id"] for t in state["tasks"].values()] + [-1]) + 1
            now = iso(self.clock.now())
            state["tasks"][str(id)] = {"id": id, "created_at": now, "original_command": words[cut + 1], "command": words[cut + 1],
                                       "path": flags["--working-directory"], "envs": {}, "group": flags["--group"], "dependencies": after,
                                       "priority": priority, "label": flags["--label"], "status": {"Queued": {"enqueued_at": now}}}
            if immediate:       # started at once, whatever its group's limit, and run on the machine unless it hangs
                state["tasks"][str(id)]["status"] = {"Running": {"enqueued_at": now, "start": now}}
                self.grew[id] = self.clock.now()
                self._schedule(state)
                if not self.hang:
                    r = self.m._run(shlex.split(words[cut + 1][len(pueue.CLEAN) + 1:]))
                    self.finish(id, r.rc, r.out + r.err)
                return "%d\n" % id
            self._schedule(state)
            return "%d\n" % id
        elif words[0] == "kill":
            self.finish(int(words[-1]), result="Killed")
            return None
        elif words[0] == "remove":
            # As pueue 4.0.5 does (is_task_removable): a task another depends on that has not ended and is not removed
            # with it stays, and the call fails naming it when nothing is removed.
            ids = words[1:]
            def removable(id):
                dependants = [i for i, t in state["tasks"].items() if int(id) in t["dependencies"] and "Done" not in t["status"]]
                return all(i in ids and removable(i) for i in dependants)
            kept = [i for i in ids if not removable(i)]
            for i in ids:
                if i not in kept:
                    del state["tasks"][i]
            if kept:
                self.save(state)
                return Result(1 if len(kept) == len(ids) else 0, "", "The command failed for tasks: %s" % ", ".join(kept))
        elif words[0] == "log":
            return json.dumps({words[1]: {"task": state["tasks"][words[1]], "output": self.logs.get(int(words[1]), "")}})
        elif words[:2] == ["wait", "--quiet"]:
            # pueue's own poll, every 2 s; the caller's timeout cuts it as local_run's does.
            start = self.clock.now()
            while str(words[2]) in self.state["tasks"] and "Done" not in self.state["tasks"][words[2]]["status"]:
                if call.timeout is not None and self.clock.now() - start >= call.timeout:
                    return Result(TIMED_OUT, "", "timed out after %ss" % call.timeout)
                self.clock.sleep(2)
            return None
        elif words[0] == "follow":
            if self.endings:
                self.finish(int(words[1]), *self.endings.pop(0))
            return self.logs.get(int(words[1]), "")
        else:
            raise AssertionError("the fake pueue does not know: %s" % shlex.join(words))
        self.save(state)


def world(here="lin", **how):
    w = World(here=here, seams={"tasks": tasks}, **how)
    w.pueue = {name: FakePueue(machine, w.clock) for name, machine in w.machines.items() if w.confs[name].holds_workspaces}
    w.probe = {name: MAC if w.confs[name].kind == "mac" else LINUX for name in w.pueue}
    w.missing = {name: "" for name in w.pueue}

    def inside(call, name):
        inner = list(call.argv[3:])
        return w.probe[name] if inner == sizing.PROBE else w.missing[name] if inner[:3] == webkit.missing_argv("", [])[:3] else None
    for name in w.pueue:
        w.machines[name].on(["fake-exec"], lambda call, name=name: inside(call, name))
    return w


def added(w, name):
    """What each task added on `name` runs, as an argv, behind the clean environment every task starts from."""
    lines = [call.argv[-1] for call in w.machines[name].calls if call.argv[3:4] == ("add",)]
    assert all(line.startswith(pueue.CLEAN + " ") for line in lines), lines
    return [shlex.split(line[len(pueue.CLEAN) + 1:]) for line in lines]

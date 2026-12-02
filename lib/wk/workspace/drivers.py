"""The two drivers: `container` (rootless podman and the SDK image) and `plain` (the checkout itself)."""

import shlex

from wk.core.act import die, must
from wk.core.seams import ABSENT, BROKEN, READY, UNKNOWN, Driver
from wk.tasks import sizing

INSIDE = "/run/.containerenv"       # podman makes it in every container
# A task's command in the container. pueue kills the `podman exec` on the server, never what it started inside, which
# went on building (measured: ninja and 39 compiles left running after `wk build --kill`). The container's side sees
# its stdin end when that client dies, and when the command has ended. So a watcher, detached and reading that stdin,
# then ends every process marked WK_TASK=<this shell's pid>, which the command and all it starts carry, in whatever
# group or session (ninja gives each compile a group of its own). dash gives a job started with `&` /dev/null for its
# stdin, so the watcher reads it from fd 3; dash's kill takes no `--`.
GUARD = """exec 3<&0
(setsid sh -c 'cat > /dev/null
for s in TERM TERM KILL; do
    for e in /proc/[0-9]*/environ; do
        if grep -qzx "WK_TASK=$0" "$e"; then p=${e#/proc/}; kill -$s ${p%/environ}; fi
    done
    sleep 2
done' $$ <&3 > /dev/null 2>&1 &)
WK_TASK=$$; export WK_TASK
exec "$@" < /dev/null 3<&-"""
ENTER = 'cd "$0" && if [ -r "$1" ]; then . "$1"; fi && shift && exec "$SHELL" -l "$@"'


def direct(ws, argv, cwd):
    return ["sh", "-c", 'cd "$0" && exec "$@"', cwd or ws.path + "/src"] + list(argv)


def entered(ws, home, argv):
    """The person's door: a login shell in the checkout that has sourced the delivered environment where there is
    one. It runs `argv`, or with none is interactive."""
    return ["sh", "-c", ENTER, ws.path + "/src", home + "/secrets/env.sh"] + (["-c", shlex.join(argv)] if argv else [])


class Container(Driver):
    """One container per workspace, `wk-<name>`, idling so that every command is a `podman exec`. The login's home and
    the wk home are mounted at the server's own paths, with the login's HOME and the host's name, so a session inside
    reads what a login on the server reads (DESIGN.md, Workspaces). The mirror is in the wk home, so a checkout made
    when wk cloned with `--shared` still reaches the objects it borrows.
    Typed inside a container, wk has no podman: `own` ($WK_WORKSPACE) is the one workspace it can speak for."""

    kind = "container"

    def __init__(self, machine, home, image, own=None, relay=None):
        """`relay`: on a shared machine off the tailnet, the container's first process, which reaches the injector."""
        self.m, self.home, self.image, self.own, self.relay = machine, home, image, own, relay

    def inside(self):
        return self.m.exists(INSIDE)

    def create(self, ws):
        if self.state(ws) == READY:
            return
        env = self.home + "/secrets/env.sh"
        if not self.m.exists(env):
            die("%s has no %s for a shell in the container to source\n    `wk machine setup %s --stage credentials`, typed on the "
                "controller, delivers it" % (self.m.name, env, self.m.name))
        memory_mb, cores = self.limits()
        # podman caps a container at 2048 processes, threads included; its seccomp allow-list lacks
        # personality(ADDR_NO_RANDOMIZE), which lldb and gdb launch a process with. The container is made under wk.slice,
        # which bounds every workspace together, with the slice's ceiling on itself too: job sizing reads it inside.
        must(self.m, ["podman", "run", "--detach", "--replace", "--pull=never", "--name", "wk-" + ws.name, "--init",
                      "--userns=keep-id", "--uts=host", "--pids-limit=-1", "--security-opt", "seccomp=unconfined",
                      "--cgroup-parent=wk.slice", "--memory=%dm" % memory_mb, "--memory-swap=%dm" % memory_mb, "--cpus=%d" % cores,
                      "--volume", "%s:%s" % (self.m.home, self.m.home), "--volume", "%s:%s" % (self.home, self.home),
                      "--env", "HOME=" + self.m.home, "--env", "WK_WORKSPACE=" + ws.name,
                      "--workdir", ws.path + "/src", self.image] + (self.relay or ["sleep", "infinity"]),
             "`wk doctor` names what the container needs; `wk machine setup` pulls the image")

    def limits(self):
        """(MB, cores) every workspace may use together: what the pueue role gave wk.slice, written to `limits`. A
        container made without it would be bounded by nothing, which on a shared machine takes it down for everybody."""
        path = self.home + "/limits"
        text = self.m.read(path) if self.m.exists(path) else ""
        got = sizing.fields(text)
        try:
            memory_mb, cores = int(got["memory_mb"]), int(got["cores"])
        except (KeyError, ValueError):
            die("%s has no readable %s, the memory and cores every workspace may use together, and a container is not made "
                "unbounded\n    `wk machine setup %s --stage pueue`, typed on the controller, writes it" % (self.m.name, path, self.m.name))
        return memory_mb, cores

    def destroy(self, ws):
        must(self.m, ["podman", "rm", "--force", "--ignore", "wk-" + ws.name], "`wk doctor` names what podman needs")

    def state(self, ws):
        if self.inside():
            return READY if ws.name == self.own else UNKNOWN
        r = self.m.run(["podman", "container", "exists", "wk-" + ws.name])
        if r.rc == 1:
            return ABSENT
        if not r.ok:
            die("podman did not answer on %s (exit %d): %s\n    `wk doctor` names what it needs" % (self.m.name, r.rc, r.err.strip()))
        status = self.m.run(["podman", "container", "inspect", "--format", "{{.State.Status}}", "wk-" + ws.name]).out.strip()
        return READY if status == "running" else BROKEN

    def exec_argv(self, ws, argv, cwd=None, tty=False, task=False, inherit=()):
        """`inherit`: variables the command takes from podman's own environment by name, so a value (a session's login)
        is never on a command line, which every user of a shared machine can read."""
        if not task and self.inside():
            return direct(ws, argv, cwd)
        return (["podman", "exec", "--interactive"] + ["--tty"] * tty + [w for name in sorted(inherit) for w in ("--env", name)]
                + ["--workdir", cwd or ws.path + "/src", "wk-" + ws.name] + (["sh", "-c", GUARD, "wk-task"] if task else []) + list(argv))

    def enter_argv(self, ws, argv=(), tty=False, inherit=()):
        # podman exec sets no SHELL.
        return self.exec_argv(ws, ["env", "SHELL=/bin/bash"] + entered(ws, self.home, argv), tty=tty, inherit=inherit)


class Plain(Driver):
    """The checkout is the whole workspace: there is nothing to create, destroy or find broken."""

    kind = "plain"

    def __init__(self, home):
        self.home = home

    def create(self, ws):
        pass

    def destroy(self, ws):
        pass

    def state(self, ws):
        return READY

    def exec_argv(self, ws, argv, cwd=None, tty=False, task=False):
        return direct(ws, argv, cwd)

    def enter_argv(self, ws, argv=(), tty=False, inherit=()):
        # Named as a container's shell is: the prompt says the workspace, and Zed's terminal is entered once (the rc).
        return ["env", "WK_WORKSPACE=" + ws.name] + entered(ws, self.home, argv)

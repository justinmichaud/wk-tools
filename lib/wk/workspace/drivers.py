"""The two drivers: `container` (upstream's wkdev-create and wkdev-enter, the SDK image) and `plain` (the checkout itself)."""

import shlex

from wk.core.act import die, must
from wk.core.seams import ABSENT, BROKEN, READY, UNKNOWN, Driver
from wk.tasks import sizing
from wk.workspace.place import sdk

INSIDE = "/run/.containerenv"       # podman makes it in every container
MADE = "wkdev.home-path"           # the label wkdev-create gives each container it makes
# A task's command in the container. pueue kills the `wkdev-enter` and its `podman exec` on the server, never what they
# started inside, which went on building (measured: ninja and 39 compiles left running after `wk build --kill`). The
# container's side sees its stdin end when that client dies, and when the command has ended. So a watcher, detached and reading that stdin,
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
    """One container per workspace, `wk-<name>`, made by upstream's `wkdev-create` and entered by its `wkdev-enter`, from
    the sdk role's checkout of webkit-container-sdk at the image's tag (DESIGN.md, Workspaces). The login's home is the
    container's `/home/<user>` and the wk home is at its own path, so a session inside reads what a login on the server
    reads. The mirror is in the wk home, so a checkout made when wk cloned with `--shared` still reaches the objects it
    borrows. Typed inside a container, wk has no podman: `own` ($WK_WORKSPACE) is the one workspace it can speak for."""

    kind = "container"

    def __init__(self, machine, home, image, own=None, server=None):
        """`server`: the machine's name in the fleet, which a refusal names (a Machine of this one is `here`)."""
        self.m, self.home, self.image, self.own, self.sdk = machine, home, image, own, sdk(home)
        self.server = server or machine.name

    def inside(self):
        return self.m.exists(INSIDE)

    def upstream(self, script, *words):
        """`script` of the SDK checkout's host-only ones, with the checkout as its WKDEV_SDK."""
        return ["env", "WKDEV_SDK=" + self.sdk, "%s/scripts/host-only/%s" % (self.sdk, script)] + list(words)

    def create(self, ws):
        state = self.state(ws)
        if state == READY:
            return
        if state == BROKEN:
            die("the container wk-%s on %s was not made by wkdev-create, and wk enters no other: `podman rm --force wk-%s`, "
                "typed on %s, removes it (what runs in it ends; the checkout and its builds stay), and `wk enter %s` then makes it "
                "again" % (ws.name, self.server, ws.name, self.server, ws.name))
        env = self.home + "/secrets/env.sh"
        if not self.m.exists(env):
            die("%s has no %s for a shell in the container to source\n    `wk machine setup %s --stage credentials`, typed on the "
                "controller, delivers it" % (self.server, env, self.server))
        memory_mb, cores = self.limits()
        setup = "`wk doctor` names what the container needs; `wk machine setup %s` clones the SDK and pulls its image" % self.server
        # The image is the checkout's own tag, which the sdk role pulled. The home is upstream's `--home`, mounted at
        # /home/<user>; the wk home its `--shared-dir`, at its own path.
        must(self.m, self.upstream("wkdev-create", "--name", "wk-" + ws.name, "--home", self.m.home, "--shared-dir", self.home,
                                   "--shell", "/bin/bash", "--no-pull"), setup)
        # wkdev-create takes no podman argument, so wk's share is given after: the ceiling of every container together
        # is the user.slice they are all made under (the pueue role's), and each one's own is the same, which is what
        # sizes its jobs inside. No swap.
        must(self.m, ["podman", "update", "--memory=%dm" % memory_mb, "--memory-swap=%dm" % memory_mb, "--cpus=%d" % cores,
                      "wk-" + ws.name], setup)
        # wkdev-enter waits for upstream's initialisation (its apt update, the sudoers line), so it ends here and not in
        # the first command. Its own 10 tries 20 s apart are too few where the login's uid is not the image's user's
        # (1000): .wkdev-init then chowns /opt/rust and /jhbuild whole, copying every file up (5 min 33 s on buildbox4,
        # uid 5035, against 21 s on moose), so it is given 45, 15 min.
        must(self.m, self.exec_argv(ws, ["true"], tries=45), "`podman logs wk-%s` says how its initialisation ended" % ws.name)

    def limits(self):
        """(MB, cores) every workspace may use together: what the pueue role gave the user's slice, written to `limits`.
        A container made without it would be bounded by nothing, which on a shared machine takes it down for everybody."""
        path = self.home + "/limits"
        text = self.m.read(path) if self.m.exists(path) else ""
        got = sizing.fields(text)
        try:
            memory_mb, cores = int(got["memory_mb"]), int(got["cores"])
        except (KeyError, ValueError):
            die("%s has no readable %s, the memory and cores every workspace may use together, and a container is not made "
                "unbounded\n    `wk machine setup %s --stage pueue`, typed on the controller, writes it" % (self.server, path, self.server))
        return memory_mb, cores

    def destroy(self, ws):
        must(self.m, ["podman", "rm", "--force", "--ignore", "wk-" + ws.name], "`wk doctor` names what podman needs")

    def state(self, ws):
        """Ready once wkdev-create made it, running or not: wkdev-enter starts a stopped one. Broken when something else
        made it (an earlier wk's own `podman run`)."""
        if self.inside():
            return READY if ws.name == self.own else UNKNOWN
        r = self.m.run(["podman", "container", "exists", "wk-" + ws.name])
        if r.rc == 1:
            return ABSENT
        if not r.ok:
            die("podman did not answer on %s (exit %d): %s\n    `wk doctor` names what it needs" % (self.server, r.rc, r.err.strip()))
        made = self.m.run(["podman", "container", "inspect", "--format", '{{index .Config.Labels "%s"}}' % MADE, "wk-" + ws.name]).out.strip()
        return READY if made and made != "<no value>" else BROKEN

    def exec_argv(self, ws, argv, cwd=None, tty=False, task=False, inherit=(), tries=None):
        """`inherit`: variables the command takes from wkdev-enter's own environment by name (podman exec's `--env
        NAME`), so a value (a session's login) is never on a command line, which every user of a shared machine can
        read."""
        if not task and self.inside():
            return direct(ws, argv, cwd)
        # wkdev-enter splits its additional flags on blanks: a workspace's path has none.
        flags = ["--workdir", cwd or ws.path + "/src", "--env", "WK_WORKSPACE=" + ws.name] + [w for name in sorted(inherit) for w in ("--env", name)]
        return (self.upstream("wkdev-enter", "--quiet", "--exec", "--name", "wk-" + ws.name) + ["--no-tty"] * (not tty)
                + ["--max-retries", str(tries)] * bool(tries)
                + ["--additional-flags", " ".join(flags), "--"] + (["sh", "-c", GUARD, "wk-task"] if task else []) + list(argv))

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

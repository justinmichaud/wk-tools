"""The two drivers: `container` (upstream's wkdev-create and wkdev-enter, the SDK image) and `plain` (the checkout itself)."""

import os
import shlex

from wk.core.act import die, logged, must
from wk.core.seams import ABSENT, BROKEN, READY, UNKNOWN, Driver
from wk.core.vars import VARS
from wk.tasks import sizing
from wk.workspace.place import sdk

INSIDE = "/run/.containerenv"       # podman makes it in every container
MADE = "wkdev.home-path"           # the label wkdev-create gives each container it makes
# What upstream's SDK image lacks and its own tools need (PLAN.md N25, the person's to report upstream; deleted here when
# a pin has it). gpg-agent: cross-toolchain-helper's `repo init` imports repo's signing keys with gpg, which starts
# gpg-agent (moose, 2026-12-06: "gpg: failed to start gpg-agent: Configuration error"; the 2.55-v6 image has gpg 2.4.8
# and no gpg-agent). Every command wk runs in a container goes through PACKAGED first: `dpkg -s` (a few ms) and, when one
# is missing, apt-get installs it (waiting for another command's install to release dpkg's lock), so a container made
# before this gets them at its next use as one made after does at its first. In the container, because no better way
# exists at the pinned tag (read 2026-12-06): wkdev-create passes no packages to its .wkdev-init (whose --packages it
# never sets), its .wkdev-firstrun hook is a file in the container's home, which is the login's own and shared with the
# person's own containers, and it runs `ghcr.io/igalia/wkdev-sdk:<the checkout's tag>` and no other image, so a derived
# one would have to take upstream's name. openssh-server: `wk sshd` runs it in the container for a connection from the
# workstation (Zed's; the image ships the client alone).
PACKAGES = ("gpg-agent", "openssh-server")
PACKAGED = ('dpkg -s {p} >/dev/null 2>&1 || sudo env DEBIAN_FRONTEND=noninteractive apt-get install --yes --quiet '
            '--no-install-recommends -o DPkg::Lock::Timeout=600 {p} >&2 || {{ echo "wk: the container lacks {p}, which '
            'apt-get did not install (PLAN.md N25)" >&2; exit 1; }}; exec "$@"').format(p=" ".join(PACKAGES))
# Ends every process in the container whose environment holds the line $0 (NAME=value), in whatever group or session
# (ninja gives each compile a group of its own); dash's kill takes no `--`. No single quote: it is quoted whole below.
KILL = """for s in TERM TERM KILL; do
    for e in /proc/[0-9]*/environ; do
        if grep -qzx "$0" "$e"; then p=${e#/proc/}; kill -$s ${p%/environ}; fi
    done
    sleep 2
done"""
# A task's command in the container. pueue kills the `wkdev-enter` and its `podman exec` on the server, never what they
# started inside, which went on building (measured: ninja and 39 compiles left running after `wk build --kill`). The
# container's side sees its stdin end when that client dies, and when the command has ended. So a watcher, detached and
# reading that stdin, then ends every process marked WK_TASK=<this shell's pid>, which the command and all it starts
# carry. dash gives a job started with `&` /dev/null for its stdin, so the watcher reads it from fd 3.
GUARD = """exec 3<&0
(setsid sh -c 'cat > /dev/null
%s' "WK_TASK=$$" <&3 > /dev/null 2>&1 &)
WK_TASK=$$; export WK_TASK
exec "$@" < /dev/null 3<&-""" % KILL
# A command on a terminal in the container, on the server's side. The terminal podman exec makes inside is not hung up
# when the person's goes (a dropped ssh), so what runs there went on: `wk samply`'s server listening (STATUS.md, P9).
# The server's side is: its terminal is gone (a hung-up terminal is no terminal) when wkdev-enter returns. Then the
# processes marked $1 (WK_SESSION=<wk's pid>), which the command and all it starts carry, are ended in the container
# $0. A hang-up, ctrl-C or ctrl-\ leaves this shell to see it (a handler, not an ignored signal, which wkdev-enter would
# inherit); a command whose terminal is still there when it ends leaves what it started as a terminal would.
HANGUP = """trap : HUP INT QUIT
m=$1
shift
"$@"
s=$?
if [ ! -t 0 ]; then podman exec "$0" sh -c '%s' "$m" > /dev/null 2>&1; fi
exit $s""" % KILL
WKDEV_SLEEP = 20                    # wkdev-enter's own seconds between its tries (--sleep-duration)
# The person's shell in the checkout, under an ssh agent of its own holding the session's key where it was given one
# (WK_SSH_KEY, wk.creds.human.KEYED: the variable unset before the shell, the agent gone with it). It is marked
# WK_ENTERED: the rc enters Zed's terminal once, and a container's shell from `wk sshd` has the workspace's mark already.
ENTER = ('cd "$0" && if [ -r "$1" ]; then . "$1"; fi && shift && WK_ENTERED=1 && export WK_ENTERED && if [ -n "${WK_SSH_KEY-}" ]; then exec ssh-agent sh -c '
         '\'printf "%s\\n" "$WK_SSH_KEY" | ssh-add -q - 2>/dev/null; unset WK_SSH_KEY; exec "$SHELL" -l "$@"\' sh "$@"; fi && exec "$SHELL" -l "$@"')


def said(r):
    """The last line a failed command said."""
    return ((r.err or r.out).strip().splitlines() or ["nothing"])[-1]


def inside(m):
    """Whether this wk runs in a workspace's container on `m`."""
    return m.exists(INSIDE)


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
        return inside(self.m)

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
        self.initialised(ws)

    def initialised(self, ws):
        """Wait for upstream's initialisation (its apt update, the sudoers line) for as long as it makes progress, so it
        ends here and not in the first command (the person, 2026-12-04: "Replace waiting with a check for forward
        progress"). The wait is wkdev-enter's own, its tries 20 s apart, given as many as fill wk_sdk_init_stall; when
        they run out, the container's log (`podman logs`, its init's output) has grown or not: grown, wkdev-enter waits
        again; not, the initialisation is stalled, and the command ends with the log's last lines. The bound is the
        longest step that says nothing: where the login's uid is not the image's user's, .wkdev-init chowns /opt/rust
        whole, silently, 4 min 31 s on buildbox4 (its whole initialisation 5 min 33 s; 21 s on moose)."""
        stall = VARS["wk_sdk_init_stall"]
        tries, seen = -(-stall // WKDEV_SLEEP), None
        while True:
            r = self.m.act(self.exec_argv(ws, ["true"], tries=tries))
            if r.ok:
                return
            log = self.m.run(["sh", "-c", 'exec podman logs "$0" 2>&1', "wk-" + ws.name])
            if not log.ok:
                die("wkdev-enter did not enter wk-%s on %s (exit %d): %s\n    and its log is not read: %s"
                    % (ws.name, self.server, r.rc, said(r), said(log)))
            if log.out == seen:
                die(logged("the initialisation of wk-%s on %s made no progress: its log did not grow in %d s, and wkdev-enter "
                           "said: %s\n    " % (ws.name, self.server, stall, said(r)), log.out, "`podman logs wk-%s`" % ws.name))
            seen = log.out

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
        hangup = []
        if tty and not task:
            mark = "WK_SESSION=%d" % os.getpid()
            flags += ["--env", mark]
            hangup = ["sh", "-c", HANGUP, "wk-" + ws.name, mark]
        # The initialisation's wait (`tries`) enters with `true` alone: what the image lacks is installed by the first
        # command after it, once upstream's initialisation has made sudo and apt's lists ready.
        packaged = [] if tries else ["sh", "-c", PACKAGED, "wk-packages"]
        return hangup + (self.upstream("wkdev-enter", "--quiet", "--exec", "--name", "wk-" + ws.name) + ["--no-tty"] * (not tty)
                + ["--max-retries", str(tries)] * bool(tries)
                + ["--additional-flags", " ".join(flags), "--"] + packaged + (["sh", "-c", GUARD, "wk-task"] if task else []) + list(argv))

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

"""The Machine seam: every process run and every file touched, on this host (`Local`) or a server (`Ssh`).

    r = m.run(["git", "status"], cwd=src)      # a read: runs under --dry-run too; r.rc, r.out, r.err, r.ok
    m.act(["git", "fetch"], cwd=src)           # a state change: printed, not run, under --dry-run
    m.write(path, text, mode="600")            # atomic; parents made; bytes travel on stdin, never argv
    m.create(path, text)                       # only when there is no such file (O_EXCL): True when this call made it
    m.read(path)  m.exists(path)  m.listdir(path)  m.remove(path)
    with m.lock(path): ...                     # this process's until closed or dead; None while another holds it
    m.locked(path)                             # whether a process holds it

Paths are absolute; `m.home` is the login's home. `run` and `act` take input= (str or bytes, on stdin), timeout=
(seconds; rc 124 and the whole process group killed), cwd=, env= (a dict added to the environment; never a secret, it
is argv on the far side), stream=True (output goes to the terminal, not the Result) and tty=True (interactive).
A machine that does not answer raises Unreachable from any method."""

import contextlib
import fcntl
import functools
import os
import shlex
import signal
import subprocess

from wk.core import act as gate
from wk.core.errors import Refused, Unreachable

TIMED_OUT = 124
# The process groups of the children this process started in sessions of their own (local_run), which a signal to this
# process's group does not reach: `terminate` ends them. pueue kills a task's own process, and the task's steps (a shell,
# tee, run-benchmark's server, a browser) lived on holding ports and the screen (tolken, 2026-12-11, extra-tooling-issues.md 17).
# pueue's own kill is SIGKILL to the group, on which no handler runs: `wk stop` sends SIGTERM (wk.tasks.pueue.Pueue.kill).
CHILDREN = set()
# The kernel's id of the running boot (random, new at every boot): a reboot is seen by it, not by the machine going
# silent, which a forced reboot of under 30 s slips between two polls (the Pi 5, 2026-12-09).
BOOT_ID = "/proc/sys/kernel/random/boot_id"


class Result:
    def __init__(self, rc=0, out="", err="", raw=b""):
        self.rc, self.out, self.err, self.raw = rc, out, err, raw

    @property
    def ok(self):
        return self.rc == 0


def local_run(argv, input=None, timeout=None, cwd=None, env=None, stream=False, tty=False):
    """One process on this host, in a session of its own unless it is interactive."""
    if isinstance(input, str):
        input = input.encode()
    pipe = None if stream else subprocess.PIPE
    try:
        p = subprocess.Popen(argv, stdin=subprocess.PIPE if input is not None else None if stream else subprocess.DEVNULL,
                             stdout=pipe, stderr=pipe, cwd=cwd, env=dict(os.environ, **(env or {})), start_new_session=not tty)
    except OSError as e:
        return Result(127, "", str(e))
    if not tty:
        CHILDREN.add(p.pid)
    with p:
        try:
            out, err = p.communicate(input, timeout)
        except BaseException as e:
            if tty:
                p.kill()
            else:
                os.killpg(p.pid, signal.SIGKILL)
            if isinstance(e, subprocess.TimeoutExpired):
                return Result(TIMED_OUT, "", "timed out after %ss" % timeout)
            raise
        finally:
            CHILDREN.discard(p.pid)
    return Result(p.returncode, (out or b"").decode(errors="replace"), (err or b"").decode(errors="replace"), out or b"")


def terminate(signum, frame):
    """On SIGTERM (`wk stop`, a timeout's): every child's session ended with it, then the default: the process ends."""
    for pgid in list(CHILDREN):
        try:
            os.killpg(pgid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    signal.signal(signum, signal.SIG_DFL)
    os.kill(os.getpid(), signum)


class Machine:
    """The interface. An implementation supplies _run, _write, _create, _remove, read, exists, listdir and home; one a
    command runs on, `Local`, also _lock and locked: a lock is one host's."""

    name = ""

    def _gate(self, what, do, dry=None):
        return gate.act(self.name, what, do, dry)

    def run(self, argv, **how):
        return self._run(argv, **how)

    def act(self, argv, **how):
        return self._gate(shlex.join(argv), lambda: self._run(argv, **how), Result())

    def write(self, path, data, mode="644"):
        self._gate("write %s" % path, lambda: self._write(path, data, mode))

    def create(self, path, text):
        return self._gate("create %s" % path, lambda: self._create(path, text), True)

    def remove(self, path):
        """The file or the whole tree at `path`; an absent one is already removed."""
        self._gate("remove %s" % path, lambda: self._remove(path))

    def lock(self, path):
        """The file `path`, made if there is none, locked for this process: a context manager whose exit releases it, as
        the process's death does. None while another process holds it; nothing waits."""
        return self._gate("lock %s" % path, lambda: self._lock(path), contextlib.nullcontext())


WRITE = 'mkdir -p "$(dirname "$1")" && (umask 077 && cat >"$1.tmp") && chmod "$2" "$1.tmp" && mv -f "$1.tmp" "$1"'
# noclobber opens with O_EXCL, and printf is a builtin: the name and its holder appear together.
CREATE = 'mkdir -p "$(dirname "$1")" && set -C && printf %s "$2" >"$1"'


class Shell(Machine):
    """File operations as POSIX commands over `_run`, so this host and a server share one implementation."""

    @functools.cached_property
    def home(self):
        return self._run(["sh", "-c", 'printf %s "$HOME"']).out

    def read(self, path, raw=False):
        """The file's text (bytes when `raw`), or None when there is none."""
        r = self._run(["cat", path])
        return (r.raw if raw else r.out) if r.ok else None

    def exists(self, path):
        return self._run(["test", "-e", path]).ok

    def listdir(self, path):
        """The sorted names in a directory; none when there is no directory."""
        return sorted(self._run(["ls", "-1A", path]).out.splitlines())

    def _must(self, what, argv, input=None):
        r = self._run(argv, input=input)
        if not r.ok:
            raise Refused("cannot %s on %s: %s" % (what, self.name, r.err.strip()))

    def _write(self, path, data, mode):
        self._must("write %s" % path, ["sh", "-c", WRITE, "sh", path, mode], data)

    def _create(self, path, text):
        r = self._run(["sh", "-c", CREATE, "sh", path, text])
        if not r.ok and not self.exists(path):
            raise Refused("cannot create %s on %s: %s" % (path, self.name, r.err.strip()))
        return r.ok

    def _remove(self, path):
        self._must("remove %s" % path, ["rm", "-rf", path])


class Local(Shell):
    name = "here"

    def _run(self, argv, agent=False, **how):
        return local_run(argv, **how)

    def _lock(self, path, make=True):
        # flock's lock belongs to the open file, so the kernel drops it when the process holding it dies, however it dies.
        if make:
            os.makedirs(os.path.dirname(path), exist_ok=True)
        f = open(path, "a" if make else "r")
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            f.close()
            return None
        return f

    def locked(self, path):
        """Whether a process holds the lock on `path`, this one included. A file that is not there is nobody's."""
        try:
            held = self._lock(path, make=False)
        except FileNotFoundError:
            return False
        if held:
            held.close()
        return held is None


# ConnectTimeout bounds a dead address; the keep-alives bound a session whose far end vanishes mid-command. A node's
# host keys are the ones the tailnet publishes for it (known_hosts.py), so a reinstalled server is known at once and
# nothing is taken on first use; a shared machine off the tailnet is known by its known_hosts, as its ssh config says.
KNOWN_HOSTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "known_hosts.py")
# Tailscale's CLI, where a machine keeps it: on the PATH, or where the Linux package and the macOS app put it (the app's
# own binary, which a PATH set by ansible over ssh never has: tolken's setup, 2026-12-08, `wk gc` "No such file or
# directory: 'tailscale'"). Resolved by sh on the machine the command runs on, so a remote's is a remote's.
TAILSCALE_SH = ('for c in tailscale /usr/bin/tailscale /usr/local/bin/tailscale /opt/homebrew/bin/tailscale '
                '"/Applications/Tailscale.app/Contents/MacOS/Tailscale"; do if command -v "$c" >/dev/null 2>&1; then exec "$c" "$@"; fi; done; '
                'echo "wk: no tailscale CLI on this machine (the PATH, /usr/local/bin, /opt/homebrew/bin, /Applications)" >&2; exit 127')


def tailscale(words):
    """The argv of `tailscale <words>` on whatever machine runs it (TAILSCALE_SH)."""
    return ["sh", "-c", TAILSCALE_SH, "tailscale"] + list(words)


def shown(argv):
    """`argv` as a person reads it: `tailscale <words>` for the wrapper tailscale() makes, else as it is."""
    argv = list(argv)
    return argv[3:] if argv[:3] == ["sh", "-c", TAILSCALE_SH] else argv
ALIVE = ["-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3", "-o", "KnownHostsCommand=%s %%H" % KNOWN_HOSTS]
# No agent is forwarded but where a command asks (FORWARD, below), whatever the ssh config says: the workstation's
# forwards it to the servers for Zed's connections.
SSH = ["-o", "BatchMode=yes"] + ALIVE + ["-o", "ControlMaster=auto", "-o", "ControlPath=~/.ssh/wk-%C", "-o", "ControlPersist=60", "-o", "ForwardAgent=no"]
# A command on a terminal has a connection of its own (ssh takes the first value given for an option): when the
# terminal goes away its ssh ends, the connection with it, and the far side hangs the command up. Through the shared
# connection the master outlived the terminal and only stopped the command's input: Tailscale's ssh server left the
# command running, a `samply load` listening on moose and on tolken among them (measured: STATUS.md).
OWN = ["-o", "ControlPath=none"]
FORWARD = ["-o", "ForwardAgent=yes"]
# A bench board, or the rescue it runs before its first install, on the same Wi-Fi as its builder and on no tailnet (the
# person, 2026-12-07: no tailnet for the boards, password auth, host keys never saved): reached as root at <name>.local
# (its image's avahi), by password through OpenSSH's own askpass (askpass.sh, SSH_ASKPASS_REQUIRE=force: no terminal
# asked, no sshpass), its host key neither checked nor kept, with the keep-alives and the shared connection as a server's.
ASKPASS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "askpass.sh")
LAN = ["-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR", "-o", "PreferredAuthentications=password",
       "-o", "PubkeyAuthentication=no", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
       "-o", "ControlMaster=auto", "-o", "ControlPath=~/.ssh/wk-%C", "-o", "ControlPersist=60"]


def lan_env(password):
    """The environment of any local process whose ssh reaches a board (rsync, a stream, run-jsc-benchmarks' remote mode)."""
    return {"SSH_ASKPASS": ASKPASS, "SSH_ASKPASS_REQUIRE": "force", "WK_SSH_PASSWORD": password}


class Ssh(Shell):
    """A server, by its tailnet name; `user` is its conf's user=, the login there when it is not this one's. With `lan`,
    a board or its rescue at `<host>.local` by password (LAN above). With `sudo`, a rescue whose login is not root
    but may become it with the same password (the Pi 5's Ubuntu, 2026-12-07): every command runs under `sudo -S -k -p
    ''`, which reads the password as the first line of its stdin and hands the rest to the command intact (read on
    that board: 3,000,000 bytes through it, the same sha256); `-k` so it always reads the line, never a cached
    credential, or the line would reach the command. `stdin` is that line, which a stream fed from outside wk's run
    (board_flash's STREAM) must send first."""

    def __init__(self, name, user=None, lan=False, password="", host=None, sudo=False):
        self.name, self.lan, self.password, self.sudo = name, lan, password, sudo
        # A board announces <name>.local (its image's avahi); a rescue is whatever name or address its conf's host= gives.
        self.to = "%s@%s" % (user or "root", host or name + ".local") if lan else "%s@%s" % (user, name) if user else name
        self.command = ["ssh"] + (LAN if lan else SSH)
        self.env = lan_env(password) if lan else {}
        self.stdin = password + "\n" if sudo else ""

    @classmethod
    def of(cls, conf):
        """The ssh of a machine's conf: a board or a `lan=yes` remote on the LAN, every other on the tailnet."""
        lan = conf.kind == "board" or conf.get("lan") == "yes"
        return cls(conf.name, conf.get("user"), lan, conf.get("password", ""), conf.get("host"), conf.get("sudo") == "yes")

    def argv(self, argv, cwd=None, env=None, tty=False, agent=False):
        remote = shlex.join((["sudo", "-S", "-k", "-p", "", "--"] if self.sudo else [])
                            + (["env"] + ["%s=%s" % kv for kv in sorted(env.items())] if env else []) + list(argv))
        if cwd:
            remote = "cd %s && %s" % (shlex.quote(cwd), remote)
        # sshd runs a command under a non-login shell, whose PATH lacks ~/.local/bin and Homebrew. The person's ssh agent
        # is forwarded on a connection of its own alone (ssh takes the first value given): a shared one forwards the agent
        # of whoever opened it, which could be the person's to a later command of an agent's.
        start = ["ssh"] + OWN + FORWARD * agent + self.command[1:] + ["-t"] * tty if tty or agent else self.command
        return start + [self.to, '"$SHELL" -lc ' + shlex.quote(remote)]

    def _run(self, argv, input=None, timeout=None, cwd=None, env=None, stream=False, tty=False, agent=False):
        if self.sudo and not stream:
            input = self.stdin.encode() + (input.encode() if isinstance(input, str) else input or b"")
        r = local_run(self.argv(argv, cwd, env, tty, agent), input, timeout, env=self.env or None, stream=stream, tty=tty)
        # 255 is ssh's own failure, never a remote command's answer; on a terminal it is also how ssh reports a far
        # program a signal ended (OpenSSH's exit-signal: a person's ctrl-C), and whatever ssh said is on the terminal.
        if r.rc == 255 and not tty:
            if self.lan:
                # The master of a board's session, which its reboot cut, answers nothing until its keepalives give it up
                # (45 s): the next read starts a new one (moose, 2026-12-16, TOOLING-ISSUES.md 14: doctor rows "does not
                # answer ssh" between rows that did, after a flash).
                local_run(["ssh"] + LAN + ["-O", "exit", self.to], env=self.env or None)
            raise Unreachable(self.name, r.err)
        return Result(r.rc, r.out.replace("\r", ""), r.err.replace("\r", ""), r.raw)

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
import re
import secrets
import select
import shlex
import signal
import subprocess
import threading

from wk.core import act as gate
from wk.core.errors import Refused, Unreachable

TIMED_OUT = 124


class Result:
    def __init__(self, rc=0, out="", err="", raw=b""):
        self.rc, self.out, self.err, self.raw = rc, out, err, raw

    @property
    def ok(self):
        return self.rc == 0


def local_run(argv, input=None, timeout=None, cwd=None, env=None, stream=False, tty=False, through=None):
    """One process on this host, in a session of its own unless it is interactive. `through`, with stream: a function
    given the read end of a pipe the process's output goes to, which it copies to this process's own as it comes and
    then closes; it is done when this returns."""
    if isinstance(input, str):
        input = input.encode()
    pipe = None if stream else subprocess.PIPE
    src, out = os.pipe() if through else (None, pipe)
    try:
        p = subprocess.Popen(argv, stdin=subprocess.PIPE if input is not None else None if stream else subprocess.DEVNULL,
                             stdout=out, stderr=pipe, cwd=cwd, env=dict(os.environ, **(env or {})), start_new_session=not tty)
    except OSError as e:
        if through:
            os.close(src)
        return Result(127, "", str(e))
    finally:
        if through:
            os.close(out)
    pump = threading.Thread(target=through, args=(src,), daemon=True) if through else None
    if pump:
        pump.start()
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
            if pump:
                pump.join()
    return Result(p.returncode, (out or b"").decode(errors="replace"), (err or b"").decode(errors="replace"), out or b"")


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

    def _run(self, argv, **how):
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
ALIVE = ["-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3", "-o", "KnownHostsCommand=%s %%H" % KNOWN_HOSTS]
SSH = ["-o", "BatchMode=yes"] + ALIVE + ["-o", "ControlMaster=auto", "-o", "ControlPath=~/.ssh/wk-%C", "-o", "ControlPersist=60"]
# A command on a terminal has a connection of its own (ssh takes the first value given for an option): when the
# terminal goes away its ssh ends, the connection with it, and the far side hangs the command up. Through the shared
# connection the master outlived the terminal and only stopped the command's input: Tailscale's ssh server left the
# command running, a `samply load` listening on moose and on tolken among them (measured: STATUS.md).
OWN = ["-o", "ControlPath=none"]


# The command's status travels after its output, as wk's own line both sends and reads: Tailscale's ssh server on a
# Mac runs a command through `/usr/bin/login`, which exits 0 whatever the command did (STATUS.md). The far end is a
# line of sh, whatever the login's shell: it runs the command in the login shell, prints its status inside a
# terminal's OSC sequence named by a nonce made for the one call, and exits with it too. A terminal shows no OSC
# sequence it does not know; this end strips it where it is, and a line with none had its end cut off. ctrl-C on a
# terminal signals the whole command, and the trap keeps sh alive to say the 130 it ends with.
FAR = 'trap : INT QUIT; "$SHELL" -lc "$1"; s=$?; printf "\\033]wk;%s;%d\\007" "$2" "$s"; exit "$s"'


class Mark:
    """One call's status sequence, and the filter that takes it out of the output: `status` once it has passed."""

    def __init__(self):
        self.nonce = secrets.token_hex(8)
        self.head = b"\x1b]wk;" + self.nonce.encode() + b";"
        self.whole = re.compile(re.escape(self.head) + rb"(\d+)\x07")
        self.status, self.held = None, b""

    def far(self, remote):
        return "exec sh -c %s sh %s %s" % (shlex.quote(FAR), shlex.quote(remote), self.nonce)

    def feed(self, data, end=False):
        """The output with the sequence taken out. What could be the start of it is held back until more comes, or
        until `end`: then all of it."""
        data = self.held + data
        found = self.whole.search(data)
        if found:
            self.status = int(found.group(1))
            data = data[:found.start()] + data[found.end():]
        cut = len(data) if end else self.cut(data)
        self.held = data[cut:]
        return data[:cut]

    def cut(self, data):
        """Where what could be the start of the sequence begins: its head, or a part of it at the very end."""
        at = data.find(self.head)
        if at >= 0:
            return at
        for n in range(min(len(self.head) - 1, len(data)), 0, -1):
            if data.endswith(self.head[:n]):
                return len(data) - n
        return len(data)

    def copy(self, src):
        """`local_run`'s `through`: the output to this process's own as it comes, without the sequence. A part of its
        head held back is let go when nothing follows for a moment, as when a program prints an escape and waits. A
        reader gone (`| head`) closes the pipe, and the far command ends as it would with nothing of wk's between."""
        try:
            while True:
                idle = self.held and not self.held.startswith(self.head)
                if not select.select([src], [], [], 0.05 if idle else None)[0]:
                    data, self.held = self.held, b""
                else:
                    data = os.read(src, 65536)
                    if not data:
                        written(self.feed(b"", end=True))
                        return
                    data = self.feed(data)
                written(data)
        except OSError:
            pass
        finally:
            os.close(src)


def written(data, fd=1):
    while data:
        data = data[os.write(fd, data):]


class Ssh(Shell):
    """A server, by its tailnet name; `user` is its conf's user=, the login there when it is not this one's."""

    def __init__(self, name, user=None):
        self.name, self.to = name, "%s@%s" % (user, name) if user else name

    def argv(self, argv, cwd=None, env=None, tty=False, mark=None):
        remote = shlex.join((["env"] + ["%s=%s" % kv for kv in sorted(env.items())] if env else []) + list(argv))
        if cwd:
            remote = "cd %s && %s" % (shlex.quote(cwd), remote)
        # sshd runs a command under a non-login shell, whose PATH lacks ~/.local/bin and Homebrew.
        return ["ssh"] + (OWN + SSH + ["-t"] if tty else SSH) + [self.to, (mark or Mark()).far(remote)]

    def _run(self, argv, input=None, timeout=None, cwd=None, env=None, stream=False, tty=False):
        mark = Mark()
        r = local_run(self.argv(argv, cwd, env, tty, mark), input, timeout, stream=stream, tty=tty, through=mark.copy if stream else None)
        raw = mark.feed(r.raw, end=True)
        # ssh's own failure is 255, and a line whose status never came was cut off: neither is ever an answer.
        if mark.status is None and r.rc in (0, 255):
            raise Unreachable(self.name, r.err or "the command's status never came back")
        rc = r.rc if mark.status is None else mark.status
        return Result(rc, raw.decode(errors="replace").replace("\r", ""), r.err.replace("\r", ""), raw)

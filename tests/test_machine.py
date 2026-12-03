import os
import contextlib
import fcntl
import io
import pty
import select
import shlex
import stat
import subprocess
import sys
import tempfile
import termios
import time
import unittest
from unittest import mock

from tests import REACHED, ROOT
from wk.core import act, machine
from wk.core.errors import Refused, Unreachable
from wk.core.machine import OWN, SSH, Local, Ssh


class OnDisk(unittest.TestCase):
    def setUp(self):
        act.begin(act.Flags())
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir, self.m = tmp.name, Local()

    def fifo(self):
        """A fifo held open for reading: it reads as ended only once no process holds it open for writing."""
        path = os.path.join(self.dir, "fifo")
        os.mkfifo(path)
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        self.addCleanup(os.close, fd)
        return path, fd

    def ended(self, fd):
        return bool(select.select([fd], [], [], 10)[0]) and os.read(fd, 100) == b""


class TestLocal(OnDisk):
    def test_run_returns_the_status_and_both_streams(self):
        r = self.m.run(["sh", "-c", "echo out; echo err >&2; exit 3"])
        self.assertEqual((r.rc, r.out, r.err, r.ok), (3, "out\n", "err\n", False))

    def test_input_arrives_on_stdin_and_cwd_and_env_apply(self):
        r = self.m.run(["sh", "-c", 'cat; pwd -P; echo "$WK_T"'], input="in\n", cwd=os.path.realpath(self.dir), env={"WK_T": "v"})
        self.assertEqual(r.out, "in\n%s\nv\n" % os.path.realpath(self.dir))

    def test_a_program_that_does_not_exist_is_127(self):
        self.assertEqual(self.m.run(["/no/such/program"]).rc, 127)

    def test_a_timeout_is_124_and_kills_the_whole_process_group(self):
        path, fd = self.fifo()
        r = self.m.run(["sh", "-c", 'sleep 60 >"$0" & wait', path], timeout=0.5)
        self.assertEqual((r.rc, r.err), (124, "timed out after 0.5s"))
        self.assertTrue(self.ended(fd), "the grandchild outlives the timeout")

    def test_an_interactive_run_times_out_too(self):
        self.assertEqual(self.m.run(["sleep", "60"], stream=True, tty=True, timeout=0.2).rc, 124)

    def test_a_streamed_run_captures_nothing(self):
        r = self.m.run(["true"], stream=True)
        self.assertEqual((r.rc, r.out), (0, ""))

    def test_an_interrupt_kills_the_child_before_it_propagates(self):
        path, fd = self.fifo()

        def interrupted(*args, **kwargs):
            self.assertTrue(select.select([fd], [], [], 10)[0])
            self.assertEqual(os.read(fd, 100), b"up\n")
            raise KeyboardInterrupt
        with mock.patch("subprocess.Popen.communicate", side_effect=interrupted):
            with self.assertRaises(KeyboardInterrupt):
                self.m.run(["sh", "-c", 'exec 3>"$0"; echo up >&3; exec sleep 60', path])
        self.assertTrue(self.ended(fd))

    def test_write_makes_the_parents_sets_the_mode_and_read_returns_it(self):
        path = os.path.join(self.dir, "a", "b", "f")
        self.m.write(path, "text\n", mode="600")
        self.assertEqual((self.m.read(path), stat.S_IMODE(os.stat(path).st_mode)), ("text\n", 0o600))
        self.assertEqual(self.m.listdir(os.path.dirname(path)), ["f"])

    def test_write_carries_bytes_on_stdin_and_never_in_an_argv(self):
        with mock.patch("wk.core.machine.local_run", wraps=machine.local_run) as run:
            self.m.write(os.path.join(self.dir, "key"), "s3cret")
        argv, kwargs = run.call_args
        self.assertNotIn("s3cret", " ".join(argv[0]))
        self.assertEqual(kwargs["input"], "s3cret")

    def test_a_write_that_cannot_be_made_is_refused_with_the_reason(self):
        self.m.write(os.path.join(self.dir, "file"), "")
        with self.assertRaisesRegex(Refused, "cannot write .*file/under on here: "):
            self.m.write(os.path.join(self.dir, "file", "under"), "")

    def test_create_makes_a_file_only_where_there_is_none_and_says_which(self):
        path = os.path.join(self.dir, "ws", "x")
        self.assertTrue(self.m.create(path, "lin"))
        self.assertFalse(self.m.create(path, "mac"))
        self.assertEqual(self.m.read(path), "lin")

    def test_a_create_that_cannot_be_made_is_refused_with_the_reason(self):
        self.m.write(os.path.join(self.dir, "file"), "")
        with self.assertRaisesRegex(Refused, "cannot create .*file/under on here: "):
            self.m.create(os.path.join(self.dir, "file", "under"), "lin")

    def test_an_absent_file_reads_as_none_does_not_exist_and_lists_nothing(self):
        path = os.path.join(self.dir, "absent")
        self.assertEqual((self.m.read(path), self.m.exists(path), self.m.listdir(path)), (None, False, []))

    def test_listdir_is_sorted_and_includes_dotfiles(self):
        for name in ("b", ".a", "c"):
            self.m.write(os.path.join(self.dir, name), "")
        self.assertEqual(self.m.listdir(self.dir), [".a", "b", "c"])

    def test_remove_takes_a_tree_and_an_absent_path_alike(self):
        self.m.write(os.path.join(self.dir, "t", "f"), "")
        self.m.remove(os.path.join(self.dir, "t"))
        self.m.remove(os.path.join(self.dir, "t"))
        self.assertFalse(self.m.exists(os.path.join(self.dir, "t")))

    def test_a_lock_another_process_holds_is_refused_and_is_free_again_when_that_process_is_killed(self):
        path = os.path.join(self.dir, "ws", "x", ".making")
        holder = subprocess.Popen([sys.executable, "-c", HOLD, os.path.join(ROOT, "lib"), path], stdout=subprocess.PIPE)
        self.addCleanup(holder.stdout.close)
        self.addCleanup(holder.kill)
        self.assertEqual(holder.stdout.readline(), b"held\n")
        self.assertEqual((self.m.lock(path), self.m.locked(path)), (None, True))
        holder.kill()
        holder.wait()
        self.assertFalse(self.m.locked(path))
        with self.m.lock(path):
            self.assertTrue(self.m.locked(path))
        self.assertFalse(self.m.locked(path))

    def test_a_lock_makes_its_file_and_one_that_is_not_there_is_nobodys(self):
        path = os.path.join(self.dir, "ws", "x", ".making")
        self.assertEqual((self.m.locked(path), self.m.exists(path)), (False, False))
        with self.m.lock(path):
            self.assertTrue(self.m.exists(path))

    def test_home_is_the_logins_home(self):
        self.assertEqual(self.m.home, os.environ["HOME"])

    def test_under_dry_run_a_mutator_prints_and_changes_nothing_and_a_read_still_runs(self):
        act.begin(act.Flags(dry_run=True))
        path, err = os.path.join(self.dir, "f"), io.StringIO()
        with contextlib.redirect_stderr(err):
            self.m.write(path, "x")
            self.m.remove(self.dir)
            self.assertEqual(self.m.act(["touch", path]).rc, 0)
            with self.m.lock(path):
                pass
        self.assertEqual(err.getvalue(), "would: [here] write {0}\nwould: [here] remove {1}\n"
                                         "would: [here] touch {0}\nwould: [here] lock {0}\n".format(path, self.dir))
        self.assertEqual((self.m.exists(path), self.m.run(["echo", "read"]).out), (False, "read\n"))


# Another process: it takes the lock as `wk new` does, says so, and stays.
HOLD = """import sys, time
sys.path.insert(0, sys.argv[1])
from wk.core.machine import Local
held = Local().lock(sys.argv[2])
print("held" if held else "refused", flush=True)
time.sleep(60)
"""

# ssh as OpenSSH's server gives it: the far line run by sh, its status ssh's own; 255 is ssh's failure, before it.
STUB = """#!/bin/sh
printf '%s\\n' "$@" >"$STUB/argv"
cat >"$STUB/stdin"
[ "$(cat "$STUB/rc")" = 255 ] && exit 255
for last; do :; done
SHELL="$STUB/far" exec sh -c "$last" </dev/null
"""
FAR_STUB = """#!/bin/sh
printf 'one\\r\\ntwo\\r\\n'
exit "$(cat "$STUB/rc")"
"""


class TestSsh(OnDisk):
    def setUp(self):
        super().setUp()
        for name, text in (("ssh", STUB), ("far", FAR_STUB)):
            with open(os.path.join(self.dir, name), "w") as f:
                f.write(text)
            os.chmod(os.path.join(self.dir, name), 0o755)
        self.rc(0)
        patch = mock.patch.dict(os.environ, {"PATH": self.dir + os.pathsep + os.environ["PATH"], "STUB": self.dir})
        patch.start()
        self.addCleanup(patch.stop)
        self.m = Ssh("srv")

    def rc(self, n):
        with open(os.path.join(self.dir, "rc"), "w") as f:
            f.write(str(n))

    def sent(self, name):
        with open(os.path.join(self.dir, name)) as f:
            return f.read()

    def test_the_real_ssh_is_a_shim_that_fails_loudly(self):
        del os.environ["STUB"]
        os.environ["PATH"] = os.environ["PATH"].split(os.pathsep, 1)[1]
        r = Local().run(["ssh", "srv", "true"])
        self.assertEqual((r.rc, r.err), (REACHED, "a unit test reached the real ssh: srv true\n"))

    def test_a_command_goes_to_the_tailnet_name_wrapped_in_the_login_shell_by_sh_which_says_its_status(self):
        with mock.patch("secrets.token_hex", return_value="n0nce"):
            self.m.run(["git", "status", "a b"])
        self.assertEqual(self.sent("argv").splitlines(), SSH + ["srv", "exec sh -c %s sh %s n0nce" % (shlex.quote(machine.FAR), shlex.quote("git status 'a b'"))])
        self.assertEqual(machine.FAR, 'trap : INT QUIT; "$SHELL" -lc "$1"; s=$?; printf "\\033]wk;%s;%d\\007" "$2" "$s"; exit "$s"')

    def test_the_options_bound_a_dead_address_and_a_vanished_session_and_share_one_connection(self):
        for option in ("BatchMode=yes", "ConnectTimeout=10", "ServerAliveInterval=15", "ServerAliveCountMax=3",
                       "ControlMaster=auto", "ControlPath=~/.ssh/wk-%C", "ControlPersist=60"):
            self.assertIn(option, SSH)

    def test_a_nodes_host_keys_are_the_tailnets_and_none_is_taken_on_first_use(self):
        self.assertIn("KnownHostsCommand=%s/lib/wk/core/known_hosts.py %%H" % ROOT, SSH)
        self.assertFalse([o for o in SSH if o.startswith("StrictHostKeyChecking")])

    def test_cwd_and_env_become_part_of_the_remote_command(self):
        mark = machine.Mark()
        self.assertEqual(self.m.argv(["wk", "build"], cwd="/w s", env={"A": "1", "B": "1"}, mark=mark)[-1],
                         mark.far("cd '/w s' && env A=1 B=1 wk build"))

    def test_a_conf_that_names_a_user_logs_in_as_that_user(self):
        self.assertEqual(Ssh("srv", "jm").argv(["true"])[-2], "jm@srv")

    def test_an_interactive_run_asks_for_a_terminal_on_a_connection_of_its_own_which_ends_with_the_terminal(self):
        """ssh takes the first value given for an option, so the shared connection's path after it is not used."""
        argv = self.m.argv(["wk", "enter", "x"], tty=True)
        self.assertEqual((argv[:3], argv[3:-3], argv[-3:-1]), (["ssh", "-o", "ControlPath=none"], SSH, ["-t", "srv"]))
        self.assertEqual(OWN, ["-o", "ControlPath=none"])
        self.assertNotIn("ControlPath=none", self.m.argv(["wk", "status"]))

    def test_carriage_returns_are_stripped_and_the_status_is_the_far_commands(self):
        self.rc(7)
        r = self.m.run(["true"])
        self.assertEqual((r.rc, r.out), (7, "one\ntwo\n"))

    def test_sshs_own_failure_is_unreachable_never_an_answer(self):
        self.rc(255)
        for ask in (lambda: self.m.run(["true"]), lambda: self.m.exists("/x"), lambda: self.m.read("/x"),
                    lambda: self.m.listdir("/x"), lambda: self.m.write("/x", "")):
            with self.assertRaises(Unreachable) as caught:
                ask()
            self.assertEqual(caught.exception.status, 4)

    def test_a_written_secret_travels_on_stdin_and_never_in_the_argv(self):
        self.m.write("/home/u/wk/secrets/token", "s3cret", mode="600")
        self.assertEqual(self.sent("stdin"), "s3cret")
        self.assertNotIn("s3cret", self.sent("argv"))
        self.assertIn("/home/u/wk/secrets/token 600", self.sent("argv"))


# ssh and the far side's sshd in one, for real sh on both ends. On a terminal (-t) the command gets a pseudo-terminal
# of its own, as sshd gives it, this one's in raw mode so ctrl-C travels as a byte. WK_LOGIN says what ssh then exits
# with: `login`, 0 whatever the command did, as macOS's /usr/bin/login under Tailscale's ssh server; `sshd`, the
# command's status, a signal's death as 255; `drop`, the connection lost mid-output, 255; `cut`, output and then 0
# with no more, a far end killed under a login that hides it.
LOGIN = """#!%s -I
import os, pty, subprocess, sys
mode, line = os.environ["WK_LOGIN"], ["sh", "-c", sys.argv[-1]]
os.environ["SHELL"] = "/bin/sh"
if mode in ("drop", "cut"):
    os.write(1, b"half")
    sys.exit(255 if mode == "drop" else 0)
code = os.waitstatus_to_exitcode(pty.spawn(line)) if "-t" in sys.argv else subprocess.call(line)
sys.exit(0 if mode == "login" else 255 if code < 0 else code)
"""

# wk's side: one command on the server through Ssh, streamed or captured, its output to this process's, its status
# this process's.
TYPED = """import os, sys
sys.path.insert(0, %r)
from wk.core.errors import Refused
from wk.core.machine import Ssh
try:
    r = Ssh("srv").run(["sh", "-c", sys.argv[1]], stream=sys.argv[2] != "captured", tty=sys.argv[2] == "tty")
except Refused as e:
    sys.stderr.write(str(e))
    sys.exit(e.status)
os.write(1, r.raw)
sys.exit(r.rc)
"""

MARKER_LIKE = r"printf '\033]wk;0123456789abcdef;3\007\033]wk;\000\377\033'"


class TestTheStatusComesBackThroughALoginThatLosesIt(unittest.TestCase):
    """Real sh at both ends of the line, through a stand-in for ssh that discards the status as a Mac's login does."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        for name, text in (("bin/ssh", LOGIN % sys.executable), ("typed.py", TYPED % (ROOT + "/lib"))):
            os.makedirs(os.path.dirname(os.path.join(self.dir, name)), exist_ok=True)
            with open(os.path.join(self.dir, name), "w") as f:
                f.write(text)
        os.chmod(self.dir + "/bin/ssh", 0o755)
        self.master = None

    def env(self, mode):
        return dict(os.environ, PATH=self.dir + "/bin" + os.pathsep + os.environ["PATH"], WK_LOGIN=mode)

    def typed(self, command, how="captured", mode="login"):
        """(wk's exit code, what it printed, what it said on stderr), typed on a pipe."""
        r = subprocess.run([sys.executable, "-I", self.dir + "/typed.py", command, how], stdin=subprocess.DEVNULL,
                           capture_output=True, env=self.env(mode), timeout=30)
        return r.returncode, r.stdout, r.stderr.decode()

    def test_the_commands_status_whatever_the_login_says_captured_or_streamed(self):
        for mode in ("login", "sshd"):
            for how in ("captured", "streamed"):
                for command, rc in (("exit 0", 0), ("exit 5", 5), ("exit 255", 255), ("kill -INT $$", 130), ("kill -TERM $$", 143)):
                    self.assertEqual(self.typed(command, how, mode)[:2], (rc, b""), (mode, how, command))

    def test_the_output_is_the_commands_to_the_byte_with_or_without_a_last_newline_and_whatever_it_holds(self):
        for how in ("captured", "streamed"):
            for command, out in (("printf abc; exit 5", b"abc"), ("echo abc", b"abc\n"),
                                 (MARKER_LIKE, b"\x1b]wk;0123456789abcdef;3\x07\x1b]wk;\x00\xff\x1b"),
                                 ("head -c 300000 /dev/zero | tr '\\0' '\\033'", b"\x1b" * 300000)):
                self.assertEqual(self.typed(command, how), (5 if "exit 5" in command else 0, out, ""), (how, command))

    def test_a_connection_lost_or_a_status_that_never_came_is_unreachable_never_0(self):
        for mode in ("drop", "cut"):
            for how in ("captured", "streamed"):
                rc, out, err = self.typed("exit 0", how, mode)
                self.assertEqual(rc, 4, (mode, how))
                self.assertIn("cannot reach srv", err)

    def test_an_escape_printed_alone_reaches_the_terminal_while_the_command_still_runs(self):
        p = subprocess.Popen([sys.executable, "-I", self.dir + "/typed.py", "printf '\\033'; sleep 5", "streamed"],
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, env=self.env("login"))
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.assertTrue(select.select([p.stdout], [], [], 3)[0])
        self.assertEqual(os.read(p.stdout.fileno(), 10), b"\x1b")

    def terminal(self, command, mode="login"):
        """wk on a pseudo-terminal of its own, as a person types it: (its process, the terminal's far end)."""
        self.master, slave = pty.openpty()
        self.addCleanup(os.close, self.master)
        p = subprocess.Popen([sys.executable, "-I", self.dir + "/typed.py", command, "tty"], stdin=slave, stdout=slave,
                             stderr=slave, start_new_session=True, env=self.env(mode),
                             preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
        os.close(slave)
        self.addCleanup(p.wait)
        self.addCleanup(lambda: p.poll() is None and p.kill())
        return p

    def shown(self, until=None):
        """What the terminal showed, up to `until` or to its end."""
        seen = b""
        while until is None or until not in seen:
            if not select.select([self.master], [], [], 20)[0]:
                self.fail("the terminal never showed %r: %r" % (until, seen))
            try:
                data = os.read(self.master, 4096)
            except OSError:     # EIO: every process on the terminal is gone
                break
            if not data:
                break
            seen += data
        return seen

    def test_on_a_terminal_the_status_comes_back_and_the_terminal_never_shows_it(self):
        for mode in ("login", "sshd"):
            for command, rc in (("printf abc; exit 5", 5), ("echo abc", 0)):
                p = self.terminal(command, mode)
                shown = self.shown()
                self.assertEqual((p.wait(20), shown.rstrip(b"\r\n")), (rc, b"abc"), (mode, command))
                self.assertNotIn(b"\x1b]", shown)

    def running(self, pid, args):
        """Wait until a process under `pid` runs `args`: it has been exec'd, so it has its own signal handling."""
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            table = [line.split(None, 2) for line in subprocess.run(["ps", "-A", "-o", "pid=,ppid=,args="], capture_output=True,
                                                                   text=True, check=True).stdout.splitlines()]
            parent = {int(row[0]): int(row[1]) for row in table}
            for row in table:
                if row[2:] == [args]:
                    up = int(row[0])
                    while up > 1 and up != pid:
                        up = parent.get(up, 1)
                    if up == pid:
                        return
            time.sleep(0.05)
        self.fail("%r never ran under %d" % (args, pid))

    def test_ctrl_c_on_the_terminal_reaches_the_far_program_and_wk_exits_130(self):
        for mode in ("login", "sshd"):
            p = self.terminal("echo ready; sleep 60; echo never", mode)
            self.shown(b"ready")
            # Typed once sleep runs: dash, run with -c, catches SIGINT and waits for its child, so a ctrl-C between
            # `echo ready` and the fork of sleep is the shell's alone, and sleep, born after it, runs its 60 s.
            self.running(p.pid, "sleep 60")
            os.write(self.master, b"\x03")
            shown = self.shown()
            self.assertEqual(p.wait(20), 130, mode)
            self.assertNotIn(b"never", shown)
            self.assertNotIn(b"\x1b]", shown)

    def test_a_status_split_across_reads_anywhere_is_still_found_and_never_passed_on(self):
        mark = machine.Mark()
        line = b"out\x1b[1m" + mark.head + b"5\x07"
        for cut in range(1, len(line)):
            mark.status = None
            passed = mark.feed(line[:cut]) + mark.feed(line[cut:]) + mark.feed(b"", end=True)
            self.assertEqual((passed, mark.status), (b"out\x1b[1m", 5), cut)

    def test_wk_on_a_server_with_an_argv_types_it_on_wks_line_and_exits_with_its_code_as_the_check_from_a_workstation_does(self):
        os.makedirs(self.dir + "/machines")
        with open(self.dir + "/machines/srv.conf", "w") as f:
            f.write("kind=mac\n")
        env = dict(self.env("login"), WK_MACHINES_DIR=self.dir + "/machines")
        # The check's step: the server's shell, -lc, a script, its $0 and arguments.
        for script, rc in (('printf "%s" "$0"; exit 5', 5), ('echo "$0"', 0)):
            r = subprocess.run([ROOT + "/wk", "--on", "srv", "--", "sh", "-lc", script, "a b"], stdin=subprocess.DEVNULL,
                               capture_output=True, env=env, timeout=30)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (rc, b"a b" + (b"\n" if rc == 0 else b""), b""), script)

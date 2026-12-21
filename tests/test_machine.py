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
from wk.core import machine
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

    def test_a_command_goes_to_the_tailnet_name_wrapped_in_the_login_shell(self):
        self.m.run(["git", "status", "a b"])
        self.assertEqual(self.sent("argv").splitlines(), SSH + ["srv", "\"$SHELL\" -lc 'git status '\"'\"'a b'\"'\"''"])

    def test_the_options_bound_a_dead_address_and_a_vanished_session_and_share_one_connection(self):
        for option in ("BatchMode=yes", "ConnectTimeout=10", "ServerAliveInterval=15", "ServerAliveCountMax=3",
                       "ControlMaster=auto", "ControlPath=~/.ssh/wk-%C", "ControlPersist=60"):
            self.assertIn(option, SSH)

    def test_a_nodes_host_keys_are_the_tailnets_and_none_is_taken_on_first_use(self):
        self.assertIn("KnownHostsCommand=%s/lib/wk/core/known_hosts.py %%H" % ROOT, SSH)
        self.assertFalse([o for o in SSH if o.startswith("StrictHostKeyChecking")])

    def test_cwd_and_env_become_part_of_the_remote_command(self):
        self.assertEqual(self.m.argv(["wk", "build"], cwd="/w s", env={"A": "1", "B": "1"})[-1],
                         "\"$SHELL\" -lc 'cd '\"'\"'/w s'\"'\"' && env A=1 B=1 wk build'")

    def test_a_conf_that_names_a_user_logs_in_as_that_user(self):
        self.assertEqual(Ssh("srv", "jm").argv(["true"])[-2], "jm@srv")

    def test_a_rescue_whose_login_is_not_root_runs_every_command_under_sudo_fed_its_password_as_the_first_line_of_stdin(self):
        """The Pi 5's Ubuntu (2026-12-07): sudo -S reads the line and hands the rest of stdin to the command; -k so it never
        takes a cached credential and leaves the line to the command."""
        m = Ssh("five-rescue", "jm", lan=True, password="1", host="192.168.1.45", sudo=True)
        m.run(["dd", "of=/dev/sda"], input="the rest")
        self.assertEqual(self.sent("argv").splitlines()[-2:], ["jm@192.168.1.45", "\"$SHELL\" -lc 'sudo -S -k -p '\"'\"''\"'\"' -- dd of=/dev/sda'"])
        self.assertEqual(self.sent("stdin"), "1\nthe rest")
        self.assertEqual(m.stdin, "1\n")
        m.run(["true"])
        self.assertEqual(self.sent("stdin"), "1\n")
        self.assertEqual(Ssh("r", "root", lan=True, password="").stdin, "")
        self.assertNotIn("sudo", Ssh("r", "root", lan=True, password="").argv(["true"])[-1])

    def test_tailscales_cli_is_found_where_the_machine_keeps_it_or_the_line_says_there_is_none(self):
        """tolken's setup, 2026-12-08: under ansible's PATH a Mac has no `tailscale`, only the app's binary."""
        with open(os.path.join(self.dir, "tailscale"), "w") as f:
            f.write('#!/bin/sh\necho "cli $*"\n')
        os.chmod(os.path.join(self.dir, "tailscale"), 0o755)
        r = Local().run(machine.tailscale(["ip", "-4", "alce"]))
        self.assertEqual((r.rc, r.out), (0, "cli ip -4 alce\n"), r.err)
        # None anywhere: the candidates' paths pointed off this machine (which has one at /usr/bin), the PATH holding sh alone.
        nots = os.path.join(self.dir, "nots")
        os.makedirs(nots)
        os.symlink("/bin/sh", os.path.join(nots, "sh"))
        script = machine.TAILSCALE_SH.replace("/usr/bin/", "/nonexistent/").replace("/usr/local/bin/", "/nonexistent/").replace("/opt/homebrew/bin/", "/nonexistent/").replace("/Applications/", "/nonexistent/")
        with mock.patch.dict(os.environ, {"PATH": nots}):
            r = Local().run(["sh", "-c", script, "tailscale", "ip", "-4"])
        self.assertEqual((r.rc, r.err.strip()), (127, "wk: no tailscale CLI on this machine (the PATH, /usr/local/bin, /opt/homebrew/bin, /Applications)"))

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

    def test_on_a_terminal_255_is_the_far_programs_signal_and_wk_ends_with_it(self):
        """OpenSSH reports a far program a signal ended (ctrl-C on the terminal) as 255; on a terminal what ssh said of
        its own failure is already shown, so the status is passed on, not called unreachable."""
        self.rc(255)
        self.assertEqual(self.m.run(["sleep", "60"], stream=True, tty=True).rc, 255)
        with self.assertRaises(Unreachable):
            self.m.run(["sleep", "60"], stream=True)

    def test_a_written_secret_travels_on_stdin_and_never_in_the_argv(self):
        self.m.write("/home/u/wk/secrets/token", "s3cret", mode="600")
        self.assertEqual(self.sent("stdin"), "s3cret")
        self.assertNotIn("s3cret", self.sent("argv"))
        self.assertIn("/home/u/wk/secrets/token 600", self.sent("argv"))


class TestWkOnAServer(unittest.TestCase):
    """wk itself, through a stand-in ssh that runs the line it is given in sh and exits with its status, as sshd does."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        os.makedirs(self.dir + "/bin")
        with open(self.dir + "/bin/ssh", "w") as f:
            f.write('#!/bin/sh\nfor last; do :; done\nSHELL=/bin/sh exec sh -c "$last" </dev/null\n')
        os.chmod(self.dir + "/bin/ssh", 0o755)

    def env(self):
        return dict(os.environ, PATH=self.dir + "/bin" + os.pathsep + os.environ["PATH"])

    def test_wk_on_a_server_with_an_argv_types_it_on_wks_line_and_exits_with_its_code_as_the_check_from_a_workstation_does(self):
        os.makedirs(self.dir + "/machines")
        with open(self.dir + "/machines/srv.conf", "w") as f:
            f.write("kind=mac\n")
        env = dict(self.env(), WK_MACHINES_DIR=self.dir + "/machines")
        # The check's step: the server's shell, -lc, a script, its $0 and arguments.
        for script, rc in (('printf "%s" "$0"; exit 5', 5), ('echo "$0"', 0)):
            r = subprocess.run([ROOT + "/wk", "--on", "srv", "--", "sh", "-lc", script, "a b"], stdin=subprocess.DEVNULL,
                               capture_output=True, env=env, timeout=30)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (rc, b"a b" + (b"\n" if rc == 0 else b""), b""), script)


class TestATaskKilled(unittest.TestCase):
    def test_sigterm_ends_the_children_started_in_sessions_of_their_own(self):
        # tolken, 2026-12-11 (extra-tooling-issues.md 17): pueue's kill left a task's shells, tee and HTTP server alive.
        import signal
        import subprocess
        import sys
        import tempfile
        import time
        with tempfile.TemporaryDirectory() as d:
            script = ("import os, signal, sys\n"
                      "sys.path.insert(0, %r)\n"
                      "from wk.core import machine\n"
                      "signal.signal(signal.SIGTERM, machine.terminate)\n"
                      "machine.local_run(['sh', '-c', 'echo $$ > %s/pid; exec sleep 60'])\n" % (os.path.join(ROOT, "lib"), d))
            p = subprocess.Popen([sys.executable, "-I", "-c", script])
            child = None
            for _ in range(100):
                if os.path.exists(d + "/pid"):
                    with open(d + "/pid") as f:
                        child = int(f.read().strip() or 0)
                    if child:
                        break
                time.sleep(0.05)
            p.send_signal(signal.SIGTERM)
            self.assertEqual(p.wait(5), -signal.SIGTERM)
            for _ in range(100):
                try:
                    os.kill(child, 0)
                except ProcessLookupError:
                    break
                time.sleep(0.05)
            else:
                os.kill(child, signal.SIGKILL)
                self.fail("the sleep survived its parent's SIGTERM")


class TestTheAgentIsForwardedOnAConnectionOfItsOwn(unittest.TestCase):
    def test_a_shared_connection_never_forwards_and_a_forwarding_one_is_never_shared(self):
        from wk.core.machine import FORWARD, OWN, Ssh
        ssh = Ssh("lin")
        shared, forwarding = ssh.argv(["true"]), ssh.argv(["true"], agent=True)
        self.assertNotIn("ForwardAgent=yes", shared)
        self.assertEqual(forwarding[:5], ["ssh"] + OWN + FORWARD)

import dataclasses
import os
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

from tests import REAL_PATH
from tests.world import World
from tests.ws import FETCH, HOME, LOCK, MAKE, RESERVE, inv, server
from wk.core import seams
from wk.core.errors import Refused
from wk.core.machine import Local, Result
from wk.core.vars import VARS
from wk.workspace import driver
from wk.workspace.drivers import ENTER as WRAPPER, GUARD, HANGUP, INSIDE, KILL, PACKAGED, Container, Plain
from wk.workspace.place import place

IMAGE = __import__("wk.webkit", fromlist=["PROJECT"]).PROJECT["sdk_image"]     # the pin, wherever it moves
X = seams.Workspace("x", "lin", HOME + "/ws/x", "container", seams.READY)
SDK = HOME + "/cache/webkit-container-sdk-" + IMAGE.rsplit(":", 1)[1]
EXISTS = "[lin] podman container exists wk-x"
LABEL = "[lin] podman container inspect --format '{{index .Config.Labels \"wkdev.home-path\"}}' wk-x"
CREATE = ("[lin] env WKDEV_SDK={s} {s}/scripts/host-only/wkdev-create --name wk-x --home /home/u --shared-dir {h} --shell /bin/bash "
          "--no-pull").format(s=SDK, h=HOME)
UPDATE = "[lin] podman update --memory=98304m --memory-swap=98304m --cpus=64 wk-x"
ENTER = ["env", "WKDEV_SDK=" + SDK, SDK + "/scripts/host-only/wkdev-enter", "--quiet", "--exec", "--name", "wk-x"]
FLAGS = "--workdir %s/src --env WK_WORKSPACE=x" % X.path
WAIT = "[lin] " + " ".join(ENTER + ["--no-tty", "--max-retries", "30", "--additional-flags", "'%s'" % FLAGS, "--", "true"])
# What the image lacks (drivers.PACKAGES, PLAN.md N25): every command in a container goes through it.
PKG = ["sh", "-c", PACKAGED, "wk-packages"]
LOGS = ("sh", "-c", 'exec podman logs "$0" 2>&1', "wk-x")
# A command on a terminal: its processes marked with wk's pid, and ended when the terminal goes.
MARK = "WK_SESSION=%d" % os.getpid()
HUNG, TTY_FLAGS = ["sh", "-c", HANGUP, "wk-x", MARK], FLAGS + " --env " + MARK
ENV_SH = HOME + "/secrets/env.sh"
LIMITS = HOME + "/limits"


def podman(machine, made):
    """Script podman: the container wk-x is absent (None), made by wkdev-create (True) or by something else (False)."""
    machine.on(("podman", "container", "exists"), Result(1 if made is None else 0))
    machine.on(("podman", "container", "inspect"), "%s\n" % ("/home/u" if made else "<no value>"))


class TestFactory(unittest.TestCase):
    def test_a_linux_server_gets_a_container_driver_on_the_projects_sdk_image(self):
        w = World()
        d = driver(inv(w), "container", w.machines["lin"])
        self.assertEqual((type(d), d.kind, d.home, d.image, d.sdk, d.server), (Container, "container", HOME, IMAGE, SDK, "lin"))

    def test_a_mac_server_gets_the_plain_driver(self):
        w = World()
        d = driver(inv(w), "plain", w.machines["mac"])
        self.assertEqual((type(d), d.kind), (Plain, "plain"))

    def test_wk_home_is_this_machines_environment_here_and_under_the_home_elsewhere(self):
        w = World()
        i = inv(w, "lin", {"WK_HOME": "/srv/wk"})
        self.assertEqual((place(i, w.machines["lin"]), place(i, w.machines["mac"])),
                         ((w.confs["lin"], "/srv/wk"), (w.confs["mac"], "/home/u/wk")))


class TestContainer(unittest.TestCase):
    def setUp(self):
        self.w = World(here="lin")
        self.m = self.w.machines["lin"]
        self.m.files[ENV_SH] = ""
        self.m.files[LIMITS] = "memory_mb 98304\ncores 64\n"
        self.d = Container(self.m, HOME, IMAGE)

    def lines(self):
        return [line for line, _ in self.w.journal.entries]

    def test_create_is_wkdev_create_then_wks_share_then_wkdev_enter_waiting_for_its_initialisation(self):
        podman(self.m, None)
        self.d.create(X)
        self.assertEqual((self.lines(), self.w.journal.effects()), ([EXISTS, CREATE, UPDATE, WAIT], [CREATE, UPDATE, WAIT]))

    def test_what_the_image_lacks_is_installed_by_the_next_command_in_a_container_and_only_checked_after(self):
        """PACKAGED run by a real sh, with dpkg and sudo the container's as scripts that record their calls: a container
        made before the fix (no gpg-agent, no openssh-server) gets them at its next command, which then runs; one with it gets the check."""
        with tempfile.TemporaryDirectory() as d:
            log, have = os.path.join(d, "log"), os.path.join(d, "have")
            for name, body in (("dpkg", 'echo "dpkg $*" >> %s; [ -e %s ]' % (log, have)),
                               ("sudo", 'echo "sudo $*" >> %s; [ -z "$FAIL" ] && touch %s' % (log, have))):
                with open(os.path.join(d, name), "w") as f:
                    f.write("#!/bin/sh\n" + body + "\n")
                os.chmod(os.path.join(d, name), 0o755)
            env = dict(os.environ, PATH=d + ":" + os.environ["PATH"])
            run = lambda **more: subprocess.run(PKG + ["echo", "built"], env=dict(env, **more), capture_output=True, text=True)
            read = lambda: open(log).read().splitlines() if os.path.exists(log) else []
            r = run(FAIL="1")
            self.assertEqual((r.returncode, r.stdout), (1, ""))
            self.assertIn("wk: the container lacks gpg-agent openssh-server, which apt-get did not install (PLAN.md N25)\n", r.stderr)
            os.remove(log)
            r = run()
            self.assertEqual((r.returncode, r.stdout), (0, "built\n"), r.stderr)
            self.assertEqual(read(), ["dpkg -s gpg-agent openssh-server", "sudo env DEBIAN_FRONTEND=noninteractive apt-get install --yes --quiet "
                                      "--no-install-recommends -o DPkg::Lock::Timeout=600 gpg-agent openssh-server"])
            os.remove(log)
            r = run()
            self.assertEqual((r.returncode, r.stdout, read()), (0, "built\n", ["dpkg -s gpg-agent openssh-server"]), "installed: the check alone")

    def waits(self, logs, entered_at):
        """wkdev-enter's wait runs out until its `entered_at`th call; the container's log is each of `logs` in turn."""
        podman(self.m, None)
        calls = []
        self.m.on(tuple(ENTER), lambda call: calls.append(call) or (Result(0) if len(calls) == entered_at else
                  Result(1, "", "   Retry 29/30 in 20 seconds...\n[FATAL] Container does not start, please investigate using 'podman logs -f wk-x'\n")))
        self.m.on(LOGS, lambda call: logs.pop(0))
        return calls

    def test_while_its_log_grows_wkdev_enter_waits_again_and_its_tries_fill_the_pinned_stall(self):
        self.assertEqual(VARS["wk_sdk_init_stall"], 600)
        calls = self.waits(["[1/14] hosts\n", "[1/14] hosts\n[13/14] /opt/rust\n"], 3)
        self.d.create(X)
        self.assertEqual(len(calls), 3)
        self.assertEqual(self.w.journal.effects(), [CREATE, UPDATE, WAIT, WAIT, WAIT])

    def test_a_log_that_did_not_grow_through_a_whole_wait_ends_the_command_with_its_last_30_lines(self):
        log = "".join("line %d\n" % n for n in range(40))
        calls = self.waits(["[1/14] hosts\n", log, log], 99)
        with self.assertRaises(Refused) as e:
            self.d.create(X)
        self.assertEqual(len(calls), 3)
        self.assertEqual(str(e.exception), "the initialisation of wk-x on lin made no progress: its log did not grow in 600 s, and "
                         "wkdev-enter said: [FATAL] Container does not start, please investigate using 'podman logs -f wk-x'\n    "
                         "the last 30 lines of its log, `podman logs wk-x`:\n" + "\n".join("    | line %d" % n for n in range(10, 40)))

    def test_a_log_podman_cannot_read_ends_the_command_with_both_sayings(self):
        self.waits([Result(125, "Error: no container with name or ID \"wk-x\" found: no such container\n")], 99)
        self.assertRaisesRegex(Refused, r"wkdev-enter did not enter wk-x on lin \(exit 1\): \[FATAL\] Container does not start, .*\n"
                               r"    and its log is not read: Error: no container with name", self.d.create, X)

    def test_create_leaves_a_container_wkdev_create_made_alone_running_or_not(self):
        podman(self.m, True)
        self.d.create(X)
        self.assertEqual(self.lines(), [EXISTS, LABEL])

    def test_a_container_wkdev_create_did_not_make_is_never_replaced_and_the_refusal_names_what_the_person_types(self):
        podman(self.m, False)
        self.assertRaisesRegex(Refused, r"the container wk-x on lin was not made by wkdev-create, and wk enters no other: "
                               r"`podman rm --force wk-x`, typed on lin, removes it \(what runs in it ends; the checkout and its "
                               r"builds stay\), and `wk enter x` then makes it again", self.d.create, X)
        self.assertEqual(self.w.journal.effects(), [])

    def test_a_refusal_names_the_server_by_its_fleet_name_which_this_machines_own_is_not(self):
        podman(self.m, False)
        self.assertRaisesRegex(Refused, r"the container wk-x on moose .* typed on moose", Container(self.m, HOME, IMAGE, server="moose").create, X)

    def test_create_without_delivered_secrets_is_refused_naming_the_delivery(self):
        podman(self.m, None)
        del self.m.files[ENV_SH]
        self.assertRaisesRegex(Refused, r"lin has no /home/u/wk/secrets/env.sh for a shell in the container to source\n    `wk machine setup lin --stage credentials`, typed on the controller, delivers it", self.d.create, X)
        self.assertEqual(self.w.journal.effects(), [])

    def test_create_without_the_slices_limits_is_refused_naming_the_setup_that_writes_them(self):
        podman(self.m, None)
        for text in (None, "memory_mb 98304\n", "memory_mb lots\ncores 64\n"):
            if text is None:
                del self.m.files[LIMITS]
            else:
                self.m.files[LIMITS] = text
            self.assertRaisesRegex(Refused, r"lin has no readable /home/u/wk/limits, the memory and cores every workspace may use together, "
                                   r"and a container is not made unbounded\n    `wk machine setup lin --stage pueue`, typed on the controller, writes it",
                                   self.d.create, X)
        self.assertEqual(self.w.journal.effects(), [])

    def test_a_create_that_fails_is_refused_with_what_wkdev_create_said(self):
        podman(self.m, None)
        self.m.on(("env",), Result(1, "", "[FATAL] Image ghcr.io/igalia/wkdev-sdk:x does not exist.\n"))
        self.assertRaisesRegex(Refused, r"\(exit 1\): \[FATAL\] Image .* does not exist.\n    `wk doctor` names what the container needs; "
                               r"`wk machine setup lin` clones the SDK and pulls its image", self.d.create, X)
        self.assertEqual(self.w.journal.effects(), [CREATE])

    def test_destroy_removes_the_container_and_an_absent_one_is_no_error(self):
        self.d.destroy(X)
        self.assertEqual(self.w.journal.effects(), ["[lin] podman rm --force --ignore wk-x"])

    def test_state_is_whether_wkdev_create_made_it_which_wkdev_enter_starts_when_stopped(self):
        for made, state in ((None, seams.ABSENT), (True, seams.READY), (False, seams.BROKEN)):
            podman(self.m, made)
            self.assertEqual(self.d.state(X), state, made)

    def test_a_podman_that_does_not_answer_is_not_an_absent_container(self):
        self.m.on(("podman", "container", "exists"), Result(125, "", "Error: cannot connect\n"))
        self.assertRaisesRegex(Refused, r"podman did not answer on lin \(exit 125\): Error: cannot connect\n    `wk doctor`", self.d.state, X)

    def test_a_command_is_wkdev_enter_from_the_checkout_or_the_directory_named_with_the_logins_by_name(self):
        self.assertEqual(self.d.exec_argv(X, ["make", "-j4"]), ENTER + ["--no-tty", "--additional-flags", FLAGS, "--"] + PKG + ["make", "-j4"])
        self.assertEqual(self.d.exec_argv(X, ["ls"], cwd=X.path + "/build")[-8:-6],
                         ["--additional-flags", "--workdir %s/build --env WK_WORKSPACE=x" % X.path])
        self.assertEqual(self.d.exec_argv(X, ["claude"], tty=True), HUNG + ENTER + ["--additional-flags", TTY_FLAGS, "--"] + PKG + ["claude"])
        argv = self.d.exec_argv(X, ["git", "push"], inherit={"GITHUB_TOKEN": "s3cret", "BUGZILLA_PASSWORD": "pw"})
        self.assertEqual(argv[-9:-7], ["--additional-flags", FLAGS + " --env BUGZILLA_PASSWORD --env GITHUB_TOKEN"])
        self.assertNotIn("s3cret", " ".join(argv))

    def test_the_persons_shell_is_the_one_wrapper_run_by_bash_in_the_container_on_the_terminal_when_there_is_one(self):
        inside = ["env", "SHELL=/bin/bash", "sh", "-c", WRAPPER, X.path + "/src", ENV_SH]
        self.assertEqual(self.d.enter_argv(X, tty=True), HUNG + ENTER + ["--additional-flags", TTY_FLAGS, "--"] + PKG + inside)
        self.assertEqual(self.d.enter_argv(X, ["git", "push", "a b"]),
                         ENTER + ["--no-tty", "--additional-flags", FLAGS, "--"] + PKG + inside + ["-c", "git push 'a b'"])

    def test_typed_inside_a_container_the_persons_shell_is_the_wrapper_with_no_podman(self):
        self.m.files[INSIDE] = ""
        self.assertEqual(self.d.enter_argv(X, ["true"])[4:], ["env", "SHELL=/bin/bash", "sh", "-c", WRAPPER, X.path + "/src", ENV_SH, "-c", "true"])

    def test_a_task_or_a_plain_command_never_sources_the_delivered_environment(self):
        for d in (self.d, Plain(HOME)):
            self.assertNotIn("env.sh", " ".join(d.exec_argv(X, ["make"]) + d.exec_argv(X, ["make"], task=True)))

    def test_typed_inside_a_container_its_own_workspace_is_running_and_no_other_can_be_asked(self):
        self.m.files[INSIDE] = ""
        d = Container(self.m, HOME, IMAGE, own="x")
        self.assertEqual((d.state(X), d.state(dataclasses.replace(X, name="y"))), (seams.READY, seams.UNKNOWN))
        self.assertEqual([c for c in self.lines() if "podman" in c], [])

    def test_typed_inside_a_container_a_command_runs_directly_and_only_a_task_is_wkdev_enter(self):
        self.m.files[INSIDE] = ""
        self.assertEqual(self.d.exec_argv(X, ["make"]), ["sh", "-c", 'cd "$0" && exec "$@"', X.path + "/src", "make"])
        self.assertEqual(self.d.exec_argv(X, ["make"], task=True),
                         ENTER + ["--no-tty", "--additional-flags", FLAGS, "--"] + PKG + ["sh", "-c", GUARD, "wk-task", "make"])

    def test_wk_new_and_wk_rm_drive_the_real_driver(self):
        w = World(seams={"driver": driver})
        m = server(w)
        m.files[ENV_SH] = ""
        m.files[LIMITS] = "memory_mb 98304\ncores 64\n"
        podman(m, None)
        self.assertEqual(w.wk("new", "x", on="lin").effects, [RESERVE, LOCK] + FETCH + MAKE[:-2] + [CREATE, UPDATE, WAIT, MAKE[-1]])
        podman(m, True)
        self.assertEqual(w.wk("ls", on="lin").out.split()[:4], ["x", "lin", "container", "ready"])
        self.assertEqual(w.wk("rm", "x", "--yes", on="lin").effects[1], "[lin] podman rm --force --ignore wk-x")

    def test_wk_ls_typed_inside_a_container_knows_its_own_workspace_and_calls_the_others_unknown(self):
        w = World(here="lin", seams={"driver": driver})
        w.workspace("x")
        w.workspace("y")
        w.machines["lin"].files[INSIDE] = ""
        self.assertEqual(w.wk("ls", env={"WK_WORKSPACE": "x"}).out.split(), ["x", "lin", "container", "ready", "https://github.com/WebKit/WebKit.git", "y", "lin", "container", "unknown", "https://github.com/WebKit/WebKit.git"])


class TestPlain(unittest.TestCase):
    def setUp(self):
        self.d, self.ws = Plain(HOME), seams.Workspace("x", "mac", HOME + "/ws/x", "plain", seams.READY)

    def test_there_is_nothing_to_create_destroy_or_find_broken(self):
        self.assertEqual((self.d.create(self.ws), self.d.destroy(self.ws), self.d.state(self.ws)), (None, None, seams.READY))

    def test_a_command_starts_in_the_checkout_and_the_persons_shell_is_the_one_wrapper(self):
        self.assertEqual(self.d.exec_argv(self.ws, ["make"]), ["sh", "-c", 'cd "$0" && exec "$@"', HOME + "/ws/x/src", "make"])
        self.assertEqual(self.d.enter_argv(self.ws, tty=True), ["env", "WK_WORKSPACE=x", "sh", "-c", WRAPPER, HOME + "/ws/x/src", ENV_SH])
        self.assertEqual(self.d.enter_argv(self.ws, ["echo", "a b"]), ["env", "WK_WORKSPACE=x", "sh", "-c", WRAPPER, HOME + "/ws/x/src", ENV_SH, "-c", "echo 'a b'"])

    def test_the_argv_really_runs_there(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)
            os.makedirs(tmp + "/src/sub")
            ws = seams.Workspace("x", "mac", tmp, "plain", seams.READY)
            self.assertEqual(Local().run(self.d.exec_argv(ws, ["pwd"])).out, tmp + "/src\n")
            self.assertEqual(Local().run(self.d.exec_argv(ws, ["sh", "-c", "pwd; exit 3"], cwd=tmp + "/src/sub")).rc, 3)

    def test_the_wrapper_really_sources_the_environment_where_there_is_one_and_runs_the_command_in_the_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)
            os.makedirs(tmp + "/ws/x/src")
            d, ws = Plain(tmp), seams.Workspace("x", "mac", tmp + "/ws/x", "plain", seams.READY)
            said = ["sh", "-c", 'pwd; echo "${WK_SOURCED:-no} $1"; exit 3', "sh", "a b"]
            r = Local().run(d.enter_argv(ws, said), env={"SHELL": "/bin/sh"})
            self.assertEqual((r.rc, r.out), (3, tmp + "/ws/x/src\nno a b\n"))
            os.makedirs(tmp + "/secrets")
            with open(tmp + "/secrets/env.sh", "w") as f:
                f.write("export WK_SOURCED=yes\n")
            r = Local().run(d.enter_argv(ws, said), env={"SHELL": "/bin/sh"})
            self.assertEqual((r.rc, r.out), (3, tmp + "/ws/x/src\nyes a b\n"))
            r = Local().run(d.enter_argv(ws), env={"SHELL": "/bin/sh"}, input="echo $WK_SOURCED\n")
            self.assertEqual((r.rc, r.out), (0, "yes\n"))


class TestLiveGuard(unittest.TestCase):
    """A task's command in the container ends with the `podman exec` that started it: run by a real sh, whose stdin
    ends as that client's death ends it."""

    def setUp(self):
        if not (os.path.isdir("/proc/self") and shutil.which("setsid", path=REAL_PATH)):
            self.skipTest("live: no /proc or setsid on this machine")

    def alive(self, mark):
        found = []
        for pid in filter(str.isdigit, os.listdir("/proc")):
            try:
                with open("/proc/%s/environ" % pid, "rb") as f:
                    if ("WK_TEST_MARK=%s" % mark).encode() in f.read().split(b"\0"):
                        found.append(pid)
            except OSError:
                pass
        return found

    def start(self, script, mark):
        # The command's processes are found by a mark of the test's own; the grandchild sits in a process group of its
        # own, as ninja puts each compile, so ending the command's group alone does not reach it.
        return subprocess.Popen(["sh", "-c", GUARD, "wk-task", "sh", "-c", script], stdin=subprocess.PIPE,
                                stdout=subprocess.DEVNULL, env=dict(os.environ, PATH=REAL_PATH, WK_TEST_MARK=mark))

    def test_the_end_of_stdin_ends_every_process_the_command_started_its_own_groups_too(self):
        mark = "end-%d" % os.getpid()
        p = self.start("setsid sleep 300 & trap '' TERM; sleep 300", mark)
        deadline = time.time() + 10
        while len(self.alive(mark)) < 4 and time.time() < deadline:
            time.sleep(0.1)
        self.assertGreaterEqual(len(self.alive(mark)), 4)
        p.stdin.close()
        self.assertEqual(p.wait(timeout=15), -signal.SIGKILL)     # the command ignores TERM
        deadline = time.time() + 15
        while self.alive(mark) and time.time() < deadline:
            time.sleep(0.2)
        self.assertEqual(self.alive(mark), [])

    def test_a_command_that_ends_by_itself_gives_its_exit_code_and_its_watcher_ends_with_its_stdin(self):
        mark = "rc-%d" % os.getpid()
        p = self.start("exit 3", mark)
        self.assertEqual(p.wait(timeout=10), 3)
        p.stdin.close()
        deadline = time.time() + 15
        while self.alive(mark) and time.time() < deadline:
            time.sleep(0.2)
        self.assertEqual(self.alive(mark), [])


# podman as HANGUP calls it, run on this machine: `exec <container> <argv>` runs the argv here, and says so.
FAKE_PODMAN = '#!/bin/sh\necho "$1 $2 $3 $4 $6" >> "$0.calls"\n[ "$1" = exec ] || exit 64\nshift 2\nexec "$@"\n'


class TestLiveHangup(unittest.TestCase):
    """A command on a terminal in the container ends when the terminal goes: HANGUP run by a real sh on a real
    pseudo-terminal, its command a stand-in for podman exec's client (it ends when its terminal does) that leaves a
    marked process behind, in a session of its own, as the processes in the container are; the podman that ends them
    is the test's, which runs the kill on this machine."""

    def setUp(self):
        if not (os.path.isdir("/proc/self") and shutil.which("setsid", path=REAL_PATH)):
            self.skipTest("live: no /proc or setsid on this machine")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.podman = tmp.name + "/podman"
        with open(self.podman, "w") as f:
            f.write(FAKE_PODMAN)
        os.chmod(self.podman, 0o755)

    alive = TestLiveGuard.alive

    def run_on_a_terminal(self, mark, end):
        """HANGUP's exit status, after `end(master)` once the marked process runs."""
        import pty
        session = "WK_SESSION=" + mark
        command = ("WK_TEST_MARK=%s setsid sleep 300 < /dev/null > /dev/null 2>&1 & echo ready; cat > /dev/null" % mark)
        pid, master = pty.fork()
        if pid == 0:
            os.environ.update(PATH=os.path.dirname(self.podman) + ":" + REAL_PATH)
            os.execvp("sh", ["sh", "-c", HANGUP, "wk-x", "WK_TEST_MARK=" + mark, "env", session, "sh", "-c", command])
        self.addCleanup(lambda: [os.kill(int(p), signal.SIGKILL) for p in self.alive(mark)])
        seen = b""
        while b"ready" not in seen:
            seen += os.read(master, 1024)
        deadline = time.time() + 10
        while not self.alive(mark) and time.time() < deadline:
            time.sleep(0.1)
        end(master)
        _, status = os.waitpid(pid, 0)
        return os.waitstatus_to_exitcode(status)

    def calls(self):
        if not os.path.exists(self.podman + ".calls"):
            return []
        with open(self.podman + ".calls") as f:
            return f.read().splitlines()

    def test_the_terminal_gone_ends_what_the_command_left_in_the_container(self):
        mark = "hup-%d" % os.getpid()
        self.run_on_a_terminal(mark, os.close)
        deadline = time.time() + 15
        while self.alive(mark) and time.time() < deadline:
            time.sleep(0.2)
        self.assertEqual((self.alive(mark), self.calls()), ([], ["exec wk-x sh -c WK_TEST_MARK=" + mark]))

    def test_a_command_that_ends_with_its_terminal_still_there_leaves_what_it_started_as_a_terminal_would(self):
        mark = "eof-%d" % os.getpid()
        def ctrl_d(master):
            os.write(master, b"\x04")
        self.assertEqual(self.run_on_a_terminal(mark, ctrl_d), 0)
        self.assertEqual((len(self.alive(mark)), self.calls()), (1, []))

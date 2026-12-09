"""`wk samply`: what `wk run` would start, recorded by the pinned samply and served on the tailnet until ctrl-C. Typed
into the scripted world, and once for real: a terminal of the test's, a samply of the test's, and ctrl-C typed on it."""

import fcntl
import os
import pty
import select
import signal
import socket
import subprocess
import sys
import tempfile
import termios
import time
import unittest

from tests import ROOT
from tests.pueue import world
from tests.test_runtest import HOME, OUT, SRC, built, made
from wk import webkit, workspace
from wk.cmd.samply import ROUTE
from wk.core import conf
from wk.core.machine import Result
from wk.core.vars import VARS
from wk.workspace.drivers import INSIDE

SAMPLY = "%s/cache/samply-%s/samply" % (HOME, VARS["wk_samply_version"])
PINNED = SAMPLY.rsplit("/", 1)[0]     # the samply role builds the Mac's unsandbox-exec and its library there
PROFILE, SYMS = OUT + "/profile.json.gz", OUT + "/profile.json.syms.json"
ADDRESS = "100.64.0.7"
ASK = ("python3", "-I", "-c", ROUTE)        # this machine's tailnet address, the source of its route to the tailnet
WIPE = ["[%s] remove " + PROFILE, "[%s] remove " + SYMS]
RECORD = SAMPLY + " record --save-only --unstable-presymbolicate --output " + PROFILE
JSC = ("[lin] fake-exec -t x %s %s -- sh -c 'export LD_LIBRARY_PATH=\"$0/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}\" && "
       "exec \"$0/bin/jsc\" \"$@\"' %s/JSCOnly/Release --validateOptions=1" % (SRC, RECORD, OUT))
SERVE = "[%s] " + SAMPLY + " load --no-open --address " + ADDRESS + " " + PROFILE
SERVING = "==> serving the profile on the tailnet: the URL below opens on any of your devices, until ctrl-C here\n"


def server(w, on="lin", rc=0, profile=True, paranoid="1\n", mlock="1028\n"):
    """`on` as its setup leaves it for samply: on the tailnet, the pinned samply in its cache, a kernel that lets a user
    profile. The recording exits `rc` and leaves a profile, or none."""
    m = w.machines[on]
    m.files[SAMPLY] = "samply"
    if w.confs[on].kind == "linux":
        m.files["/proc/sys/kernel/perf_event_paranoid"] = paranoid
        m.files["/proc/sys/kernel/perf_event_mlock_kb"] = mlock
    m.on(ASK, ADDRESS + "\n")

    def record(call):
        if profile:
            m.files[PROFILE] = "a profile"
        return Result(rc)
    m.on(("fake-exec", "-t", "x", SRC), record)
    m.on(("fake-exec", "x", SRC, SAMPLY), record)
    m.on(("fake-exec", "x", SRC, "env", "DYLD_FRAMEWORK_PATH=%s/cmake-mac/Release" % OUT, SAMPLY), record)
    return w


def interrupted(call):
    raise KeyboardInterrupt


class TestSamply(unittest.TestCase):
    def test_it_records_the_jsc_wk_run_would_start_in_the_workspace_then_serves_the_profile_on_the_servers_tailnet_address(self):
        w = server(built())
        w.machines["lin"].files.update({PROFILE: "the last run's", SYMS: "the last run's"})
        before = len(w.machines["lin"].calls)
        r = w.wk("samply", "x", "--", "-e", "print(1)", tty=True)
        self.assertEqual((r.code, r.err), (0, SERVING))
        self.assertEqual(r.effects, [line % "lin" for line in WIPE] + [JSC + " -e 'print(1)'", SERVE % "lin"])
        self.assertEqual((w.machines["lin"].files[PROFILE], SYMS in w.machines["lin"].files), ("a profile", False))
        self.assertEqual([(call.argv[0], call.tty) for call in w.machines["lin"].calls[before:]][-3:], [("python3", False), ("fake-exec", True), (SAMPLY, True)])

    def test_ctrl_c_at_the_server_ends_the_command_and_the_exit_code_is_the_recordings(self):
        for rc in (0, 3):
            w = server(built(), rc=rc)
            w.machines["lin"].on((SAMPLY, "load"), interrupted)
            r = w.wk("samply", "x", tty=True)
            self.assertEqual((r.code, r.err, r.effects[-1]), (rc, SERVING, SERVE % "lin"))

    def test_ctrl_c_while_the_program_is_recorded_is_the_programs_and_wk_goes_on_to_serve_what_samply_saved(self):
        w, before = server(built()), signal.getsignal(signal.SIGINT)

        def record(call):
            os.kill(os.getpid(), signal.SIGINT)
            w.machines["lin"].files[PROFILE] = "what was recorded until then"
        w.machines["lin"].on(("fake-exec", "-t", "x", SRC), record)
        r = w.wk("samply", "x", tty=True)
        self.assertEqual((r.code, r.effects[-1], signal.getsignal(signal.SIGINT) is before), (0, SERVE % "lin", True))

    def test_preset_chooses_another_build_and_a_linux_port_is_recorded_from_its_browsers_script_on(self):
        r = server(built()).wk("samply", "x", "--preset", "gtk-debug", "--", "https://webkit.org", tty=True)
        self.assertEqual((r.code, r.effects[2:]), (0, ["[lin] fake-exec -t x %s env WEBKIT_OUTPUTDIR=%s/GTK/Debug %s -- "
                                                       "Tools/Scripts/run-minibrowser --gtk --debug https://webkit.org" % (SRC, OUT, RECORD), SERVE % "lin"]))

    def test_on_a_mac_samply_is_given_jsc_itself_with_the_framework_path_set_outside_it(self):
        r = server(made("jsc-release", "mac"), on="mac").wk("samply", "x", "--", "-e", "print(1+1)", tty=True)
        self.assertEqual((r.code, r.effects), (0, [line % "mac" for line in WIPE] + [
            "[mac] fake-exec -t x %s env DYLD_FRAMEWORK_PATH=%s/cmake-mac/Release %s -- %s/cmake-mac/Release/jsc --validateOptions=1 -e 'print(1+1)'"
            % (SRC, OUT, RECORD, OUT), SERVE % "mac"]))

    def test_a_macs_whole_port_is_the_apps_own_binary_with_the_launchers_environment_set_outside_samply(self):
        # Not run-minibrowser, a script of the system's perl, into which macOS lets samply nothing: the app itself, the
        # framework paths with the __XPC_ copies XPC hands the web processes, and none of the preset's build flags; and
        # through the samply role's unsandbox-exec, whose library keeps the app out of its sandbox, where samply's library
        # could not register it (tolken, 2026-12-09).
        r = server(made("mac-release", "mac"), on="mac").wk("samply", "x", "--", "https://webkit.org", tty=True)
        built = OUT + "/Release/Release"
        self.assertEqual((r.code, r.effects), (0, [line % "mac" for line in WIPE] + [
            "[mac] fake-exec -t x %s env DYLD_FRAMEWORK_PATH=%s __XPC_DYLD_FRAMEWORK_PATH=%s DYLD_LIBRARY_PATH=%s __XPC_DYLD_LIBRARY_PATH=%s "
            "WEBKIT_UNSET_DYLD_FRAMEWORK_PATH=YES %s -- %s/unsandbox-exec %s/libunsandbox.dylib %s/MiniBrowser.app/Contents/MacOS/MiniBrowser "
            "https://webkit.org" % (SRC, built, built, built, built, RECORD, PINNED, PINNED, built), SERVE % "mac"]))

    def test_without_a_terminal_it_records_the_same_program_prints_where_the_profile_is_and_ends_serving_nothing(self):
        for on, rc in (("lin", 0), ("mac", 3)):
            w = server(made("jsc-release", on), on=on, rc=rc)
            w.machines[on].on(ASK, Result(127, "", "not asked"))
            r = w.wk("samply", "x", "--", "-e", "print(1)")
            self.assertEqual((r.code, r.err, r.out), (rc, "", "profile %s\nsymbols %s\n" % (PROFILE, SYMS)), on)
            self.assertEqual(r.effects[2:], [{"lin": JSC.replace(" -t x ", " x ") + " -e 'print(1)'",
                                              "mac": "[mac] fake-exec x %s env DYLD_FRAMEWORK_PATH=%s/cmake-mac/Release %s -- %s/cmake-mac/Release/jsc "
                                                     "--validateOptions=1 -e 'print(1)'" % (SRC, OUT, RECORD, OUT)}[on]])
            self.assertEqual([c for c in r.calls if ROUTE in c or " load " in c], [])

    def test_an_agent_in_the_workspaces_own_container_records_there_as_wk_run_runs_there(self):
        w = server(built())
        m = w.machines["lin"]
        w.seams["driver"] = workspace.driver
        m.files[INSIDE] = ""
        direct = ("sh", "-c", 'cd "$0" && exec "$@"', SRC)
        m.on(direct, lambda call: None)
        ran = w.wk("run", "x", "--", "-e", "1", env={"WK_WORKSPACE": "x"}).effects
        m.on(direct + (SAMPLY,), lambda call: m.files.update({PROFILE: "a profile"}))
        r = w.wk("samply", "x", "--", "-e", "1", env={"WK_WORKSPACE": "x"})
        self.assertEqual((r.code, r.out, r.err), (0, "profile %s\nsymbols %s\n" % (PROFILE, SYMS), ""))
        # The same line as `wk run`'s there, with samply's words before the program's.
        self.assertEqual((len(ran), r.effects[2:]), (1, [ran[0].replace(" %s sh -c " % SRC, " %s %s -- sh -c " % (SRC, RECORD))]))
        self.assertEqual([c for c in r.calls if "podman" in c or ROUTE in c], [])

    def test_typed_on_a_terminal_in_the_workspaces_container_it_records_and_serves_there_on_the_servers_tailnet_address(self):
        """The container is in the server's network (upstream's wkdev-create), so samply inside binds the server's own
        tailnet address, read from the route, as outside: it has no tailscale."""
        w = server(built())
        m = w.machines["lin"]
        w.seams["driver"] = workspace.driver
        m.files[INSIDE] = ""
        direct = ("sh", "-c", 'cd "$0" && exec "$@"', SRC)
        m.on(direct + (SAMPLY,), lambda call: m.files.update({PROFILE: "a profile"}))
        r = w.wk("samply", "x", "--", "-e", "1", env={"WK_WORKSPACE": "x"}, tty=True)
        self.assertEqual((r.code, r.err, r.effects[-1]), (0, SERVING, SERVE % "lin"))
        self.assertEqual([c for c in r.calls if "podman" in c or "tailscale" in c], [])

    def test_a_machine_with_no_route_to_the_tailnet_is_refused_before_anything_is_recorded(self):
        w = server(built())
        w.machines["lin"].on(ASK, Result(1, "", "Traceback (most recent call last):\nOSError: [Errno 101] Network is unreachable\n"))
        r = w.wk("samply", "x", tty=True)
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertEqual(r.err, "error: lin has no route to the tailnet to serve a profile on, so no device could open it: OSError: [Errno 101] "
                                "Network is unreachable\n    with no terminal (`wk samply x ... < /dev/null`) it records and serves nothing\n")

    def test_a_shared_machine_off_the_tailnet_serves_nothing_and_its_kernel_is_named_as_its_admins(self):
        w = server(made("jsc-release", "lin"))
        w.confs["lin"] = conf.parse("lin", "kind=linux\ngateway=gate.example:6789\nmemory=64G\ncores=64")
        r = w.wk("samply", "x", tty=True)
        self.assertEqual((r.code, r.effects, [c for c in r.calls if ROUTE in c]), (1, [], []))
        self.assertEqual(r.err, "error: lin is off the tailnet, so no device could open a profile served there\n"
                                "    with no terminal (`wk samply x ... < /dev/null`) it records and serves nothing\n")
        self.assertEqual(w.wk("samply", "x").code, 0)
        w.machines["lin"].files["/proc/sys/kernel/perf_event_paranoid"] = "3\n"
        r = w.wk("samply", "x")
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertEqual(r.err, "error: the kernel of lin lets no user profile: kernel.perf_event_paranoid is 3, and samply needs 1 or lower\n"
                                "    it is a shared machine's, set by its admins and not by wk\n")

    def test_a_linux_kernel_that_lets_no_user_profile_is_refused_naming_the_stage_that_sets_it_and_a_mac_is_not_asked(self):
        r = server(built(), paranoid="4\n").wk("samply", "x", tty=True)
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertEqual(r.err, "error: the kernel of lin lets no user profile: kernel.perf_event_paranoid is 4, and samply needs 1 or lower\n"
                                "    `wk machine setup lin --stage samply`, typed on vault, sets it\n")
        for paranoid in ("1\n", "-1\n"):
            self.assertEqual(server(built(), paranoid=paranoid).wk("samply", "x", tty=True).code, 0)
        # The kernel's own 516 kB of buffer for each core, where samply maps 1028: on many cores a mapping is refused.
        r = server(built(), mlock="516\n").wk("samply", "x", tty=True)
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertEqual(r.err, "error: the kernel of lin gives a user 516 kB of perf buffer for each core, and samply maps 1028: kernel.perf_event_mlock_kb\n"
                                "    `wk machine setup lin --stage samply`, typed on vault, sets it\n")
        self.assertEqual(server(built(), mlock="4096\n").wk("samply", "x", tty=True).code, 0)
        self.assertEqual(server(made("jsc-debug", "mac"), on="mac").wk("samply", "x", tty=True).code, 0)

    def test_a_server_without_the_pinned_samply_is_refused_naming_the_stage_that_installs_it(self):
        w = server(built())
        del w.machines["lin"].files[SAMPLY]
        r = w.wk("samply", "x", tty=True)
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertEqual(r.err, "error: lin has no %s\n    `wk machine setup lin --stage samply`, typed on vault, installs it\n" % SAMPLY)

    def test_a_recording_that_leaves_no_profile_ends_with_samplys_exit_code_and_nothing_is_served(self):
        for rc, code in ((1, 1), (0, 1)):
            w = server(built(), rc=rc, profile=False)
            w.machines["lin"].files[PROFILE] = "the last run's"
            r = w.wk("samply", "x", tty=True)
            self.assertEqual((r.code, r.err, len(r.effects)), (code, "error: samply recorded no profile of x (exit %d): what it said is above\n" % rc, 3))

    def test_a_server_that_samply_does_not_start_is_said_with_its_exit_code(self):
        w = server(built())
        w.machines["lin"].on((SAMPLY, "load"), Result(2))
        r = w.wk("samply", "x", tty=True)
        self.assertEqual((r.code, r.err), (2, SERVING + "error: samply did not serve the profile of x (exit 2): what it said is above\n"))

    def test_it_is_refused_as_wk_run_is_with_nothing_built_and_for_a_workspace_of_another_repository(self):
        w = server(world())
        w.workspace("x")
        r = w.wk("samply", "x", tty=True)
        self.assertEqual((r.code, r.err[:67], r.effects), (1, "error: x has built nothing, so there is no preset to repeat: name o", []))
        w = server(world())
        w.workspace("x", origin="https://github.com/justinmichaud/jspi-tests.git")
        r = w.wk("samply", "x", tty=True)
        # The one call before it is K22's lockout, which reads the task queue for a benchmark that owns the machine.
        self.assertEqual((r.code, r.effects, [c for c in r.calls if "pueue" not in c]), (1, [], []))
        self.assertEqual(r.err, "error: x is a workspace of https://github.com/justinmichaud/jspi-tests.git, and `wk samply` is for WebKit's "
                                "alone: `wk enter x -- <command>` runs that repository's own commands in it\n")

    def test_a_dry_run_prints_the_recording_and_the_serving_and_runs_neither(self):
        r = server(built()).wk("samply", "x", "--dry-run", tty=True)
        self.assertEqual((r.code, r.effects, r.plan), (0, [], [line % "lin" for line in WIPE] + [JSC, SERVE % "lin"]))

    def test_its_help_lists_the_presets_as_wk_runs_does(self):
        out = world().wk("samply", "-h").out
        self.assertEqual(out.splitlines()[0], "usage: wk samply [--preset <preset>] <ws> [-- <args>]")
        self.assertIn("\n".join(webkit.presets_help()), out)


# samply as `wk samply` needs it: on a terminal `record` waits for ctrl-C as a program would run, and with none ends at
# once; it then saves a profile and exits 5; `load` listens on the address it is given, says so as samply does, and exits 0 at
# ctrl-C. Each writes its words to `said`, and `load` its pid and port to `serving`.
SHIM = '''#!/usr/bin/env python3
import os, signal, socket, sys, time
here = os.path.dirname(os.path.abspath(__file__))
with open(here + "/said", "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\\n")
if sys.argv[1] == "record":
    stopped = []
    signal.signal(signal.SIGINT, lambda number, frame: stopped.append(number))
    print("recording", flush=True)
    while not stopped and sys.stdin.isatty():
        time.sleep(0.02)
    with open(sys.argv[sys.argv.index("--output") + 1], "w") as f:
        f.write("a profile")
    sys.exit(5)
signal.signal(signal.SIGINT, lambda number, frame: sys.exit(0))
s = socket.socket()
s.bind((sys.argv[sys.argv.index("--address") + 1], 0))
s.listen()
with open(here + "/serving", "w") as f:
    f.write("%d %d" % (os.getpid(), s.getsockname()[1]))
print("Local server listening at http://%s:%d" % s.getsockname(), flush=True)
print("Press Ctrl+C to stop.", flush=True)
while True:
    time.sleep(1)
'''
# wk itself, typed on a server whose machine is this one: a Mac's plain driver, so what it starts runs here.
TYPED = '''import sys
sys.path.insert(0, %(lib)r)
import wk.cmd
from wk.core import conf, dispatch, fakes
from wk.core.clock import Clock
from wk.core.fleet import Fleet
from wk.core.inv import SEAMS, Inv
from wk.core.machine import Local
confs = {"srv": conf.parse("srv", "kind=mac"), "vault": conf.parse("vault", "kind=controller")}
here, clock = Local(), Clock()
tasks = fakes.FakeTasks(here, clock, fakes.Journal())
inv = Inv(%(root)r, {"WK_HOME": %(home)r}, Fleet(lambda: confs, "srv", lambda name: None, here), clock, sys.stdin,
          dispatch.discover(wk.cmd), dict(SEAMS, tasks=lambda inv, machine: tasks))
sys.exit(dispatch.main(["samply", "x", "--preset", "jsc-release", "--", "-e", "1"], inv))
'''


class TestAsARealProcess(unittest.TestCase):
    """The command as a process. On a pseudo-terminal ctrl-C is the byte a person types, and the kernel signals the
    terminal's foreground processes: wk, and the samply it started. On a pipe, as an agent types it, nothing is served."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = os.path.realpath(tmp.name)
        self.home = self.tmp + "/wk"
        self.samply = webkit.samply_bin(self.home)
        for path, text in ((self.home + "/ws/x/src/.git/config", '[remote "origin"]\n\turl = https://github.com/WebKit/WebKit.git\n'),
                           (self.home + "/ws/x/.ready", ""), (self.home + "/ws/x/build/keep", ""), (self.samply, SHIM),
                           (self.tmp + "/bin/python3", '#!/bin/sh\n[ "$1 $2" = "-I -c" ] && echo 127.0.0.1 && exit\nexec %s "$@"\n' % sys.executable),
                           (self.tmp + "/typed.py", TYPED % {"lib": ROOT + "/lib", "root": ROOT, "home": self.home})):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(text)
        for path in (self.samply, self.tmp + "/bin/python3"):
            os.chmod(path, 0o755)
        self.typed = [sys.executable, "-I", self.tmp + "/typed.py"]
        self.env = dict(os.environ, PATH=self.tmp + "/bin" + os.pathsep + os.environ["PATH"])
        self.master = self.wk = None
        self.seen = b""
        self.addCleanup(self.end)

    def terminal(self):
        self.master, slave = pty.openpty()
        # A session of its own whose terminal is the pseudo-terminal: what is typed there is typed at wk.
        self.wk = subprocess.Popen(self.typed, stdin=slave, stdout=slave, stderr=slave, start_new_session=True,
                                   preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0), env=self.env)
        os.close(slave)

    def end(self):
        if self.master is not None:
            os.close(self.master)
        if self.wk is not None:
            if self.wk.poll() is None:
                self.wk.kill()
            self.wk.wait()

    def until(self, text):
        """Read the terminal until it has shown `text`."""
        while text not in self.seen:
            self.assertTrue(select.select([self.master], [], [], 20)[0], "the terminal never showed %r: %r" % (text, self.seen))
            self.seen += os.read(self.master, 4096)

    def serving(self):
        """(samply's pid, the port it listens on), once it serves."""
        self.until(b"Press Ctrl+C to stop.")
        with open(os.path.dirname(self.samply) + "/serving") as f:
            pid, port = map(int, f.read().split())
        socket.create_connection(("127.0.0.1", port), 5).close()
        return pid, port

    def gone(self, pid, port):
        """Whether samply's process is no more and nothing listens where it did."""
        for _ in range(100):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            return False
        try:
            socket.create_connection(("127.0.0.1", port), 5).close()
        except ConnectionRefusedError:
            return True
        return False

    def test_ctrl_c_ends_the_program_then_the_server_and_wk_exits_with_the_recordings_code_leaving_nothing_listening(self):
        self.terminal()
        self.until(b"recording")
        os.write(self.master, b"\x03")
        pid, port = self.serving()
        self.assertIn(b"==> serving the profile on the tailnet", self.seen)
        os.write(self.master, b"\x03")
        self.assertEqual((self.wk.wait(20), self.gone(pid, port)), (5, True))
        out = self.home + "/ws/x/build"
        with open(os.path.dirname(self.samply) + "/said") as f:
            self.assertEqual(f.read().splitlines(), ["record --save-only --unstable-presymbolicate --output %s/profile.json.gz -- %s/cmake-mac/Release/jsc --validateOptions=1 -e 1" % (out, out),
                                                     "load --no-open --address 127.0.0.1 %s/profile.json.gz" % out])

    def test_a_terminal_that_goes_away_as_a_dropped_ssh_does_ends_the_server_too(self):
        self.terminal()
        self.until(b"recording")
        os.write(self.master, b"\x03")
        pid, port = self.serving()
        os.close(self.master)
        self.master = None
        self.assertEqual((self.wk.wait(20), self.gone(pid, port)), (-signal.SIGHUP, True))

    def test_on_a_pipe_it_records_prints_the_two_paths_last_and_exits_with_the_recordings_code_and_no_server_was_started(self):
        r = subprocess.run(self.typed, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env, timeout=60)
        out, beside = self.home + "/ws/x/build", os.path.dirname(self.samply)
        self.assertEqual((r.returncode, r.stdout.decode(), r.stderr.decode()),
                         (5, "recording\nprofile %s/profile.json.gz\nsymbols %s/profile.json.syms.json\n" % (out, out), ""))
        with open(out + "/profile.json.gz") as f:
            self.assertEqual(f.read(), "a profile")
        with open(beside + "/said") as f:
            self.assertEqual(f.read().splitlines(), ["record --save-only --unstable-presymbolicate --output %s/profile.json.gz -- %s/cmake-mac/Release/jsc "
                                                     "--validateOptions=1 -e 1" % (out, out)])
        self.assertFalse(os.path.exists(beside + "/serving"))

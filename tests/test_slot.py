"""A board's slot (PLAN.md K21b-5): the cross build's own task deploys it from the builder, and the `binary` guard reads
the running browser against it."""

import hashlib
import os
import shlex
import shutil
import subprocess
import tempfile
import time
import unittest

from tests import REAL_PATH
from tests.pueue import added
from tests.test_board_boot import LINE
from tests.test_cross import PRODUCTS, held, parts
from tests.world import CONFS, Board, World
from wk.bench import guards, slot
from wk.core.errors import Refused, Unreachable
from wk.core.machine import Result, Ssh, local_run

SLOT = "/var/wk/slots/x-wpe-release" + "_" * 27     # every slot's path is 40 characters long (K21b-18)
LIB = "libWPEWebKit-2.0.so.1.4.0"


def stub(answer):
    class Board:
        name = "pi"

        def run(self, argv):
            assert argv == ["sh", "-c", guards.RUNNING], argv
            if isinstance(answer, Exception):
                raise answer
            return answer
    return Board()


def maps(pid):
    with open("/proc/%d/maps" % pid) as f:
        return f.read()


def process(pid, exe=SLOT + "/bin/WPEWebProcess", lib=SLOT + "/lib/" + LIB, inode="77", now="77"):
    return "process\t%s\t%s\t%s\t%s\t%s\n" % (pid, exe, inode, lib, now)


class TheDeploy(unittest.TestCase):
    def test_the_build_task_ends_with_the_deploy_from_the_builder_over_ssh_to_the_slot(self):
        w = held()
        r = w.wk("build", "x", "wpe-release", "--on", "pi", "--detach")
        self.assertEqual(r.code, 0, r.err)
        build, deploy = parts(added(w, "lin")[0])
        self.assertEqual(build[:2], ["fake-exec", "x"], "the build in the workspace's container")
        self.assertEqual(deploy, ["sh", "-c", slot.PUSH, PRODUCTS] + Ssh("pi", "root", lan=True).argv(["sh", "-c", slot.LAND, SLOT]),
                         "the deploy on the builder: the products tarred to the board, as root, into its slot")
        self.assertEqual([c for c in r.calls if c.startswith("[pi]")], [], "nothing on the board until the task runs")

    def test_a_native_build_deploys_nothing(self):
        w = held()
        w.wk("build", "x", "wpe-release", "--detach")
        self.assertEqual(added(w, "lin")[0][0], "fake-exec")


class TheScripts(unittest.TestCase):
    """slot.PUSH and slot.LAND run by a real sh, find, tar and sha256sum in a scratch directory, the ssh between them left
    out: PUSH's "$@" is LAND itself."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.products, self.slot = tmp.name + "/build/WPE/Release_rpi5-64bits-mesa", tmp.name + "/board/var/wk/slots/x-wpe-release"
        self.files = {"bin/WPEWebProcess": b"web process", "bin/MiniBrowser": b"browser", "bin/jsc": b"jsc",
                      "lib/" + LIB: b"the library", "lib/injected-bundle/libWPEInjectedBundle.so": b"bundle"}
        for name, data in dict(self.files, **{"lib/libWebCore.a": b"static"}).items():
            os.makedirs(os.path.dirname(os.path.join(self.products, name)), exist_ok=True)
            with open(os.path.join(self.products, name), "wb") as f:
                f.write(data)
        os.symlink(LIB, self.products + "/lib/libWPEWebKit-2.0.so.1")
        with open(self.products + "/wk-built", "w") as f:
            f.write("0123abcd wpe-release\n%s\n" % LINE)

    def deploy(self, *between):
        """PUSH, then `between` (a filter of the tar stream) and LAND."""
        land = ["sh", "-c", slot.LAND, self.slot]
        then = ["sh", "-c", '"$@" | sh -c "$0" ' + shlex.quote(self.slot), slot.LAND] + list(between) if between else land
        return subprocess.run(["sh", "-c", slot.PUSH, self.products] + then, env={"PATH": REAL_PATH}, capture_output=True, text=True)

    def test_the_slot_holds_bin_lib_the_manifest_and_wk_built_and_no_static_archive(self):
        r = self.deploy()
        self.assertEqual(r.returncode, 0, r.stderr)
        expected = "".join("%s  %s\n" % (hashlib.sha256(data).hexdigest(), name) for name, data in sorted(self.files.items()))
        with open(self.slot + "/" + slot.MANIFEST) as f:
            self.assertEqual(f.read(), expected, "sha256sum lines alone, sorted by path")
        self.assertFalse(os.path.exists(self.slot + "/lib/libWebCore.a"))
        self.assertEqual(os.readlink(self.slot + "/lib/libWPEWebKit-2.0.so.1"), LIB, "the symlinks carried")
        with open(self.slot + "/wk-built") as f:
            self.assertEqual(f.read(), "0123abcd wpe-release\n%s\n" % LINE)
        self.assertFalse(os.path.exists(self.slot + ".part"))
        check = subprocess.run(["sha256sum", "-c", "--strict", slot.MANIFEST], cwd=self.slot, env={"PATH": REAL_PATH}, capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        busybox = shutil.which("busybox", path=REAL_PATH)
        if busybox:
            check = subprocess.run([busybox, "sha256sum", "-c", slot.MANIFEST], cwd=self.slot, capture_output=True, text=True)
            self.assertEqual(check.returncode, 0, "BusyBox's sha256sum takes it too: " + check.stdout + check.stderr)

    def test_the_test_programs_and_the_split_dwarf_debug_objects_are_left_out(self):
        # moose, 2026-12-18: the _dwo directories were 1.7 GB of a 2.2 GB measured slot, and the Pi 5's /var/wk filled.
        os.makedirs(self.products + "/bin/TestWebKitAPI/WPE")
        os.makedirs(self.products + "/lib/WPEAPITests")
        os.makedirs(self.products + "/bin/MiniBrowser_dwo")
        os.makedirs(self.products + "/lib/" + LIB + "_dwo")
        os.makedirs(self.products + "/lib/system/libmbmalloc.so_dwo")
        tests = ("bin/TestWebKitAPI/WPE/TestWebKitSettings", "bin/WebKitTestRunner", "bin/ImageDiff", "bin/testapi", "bin/testb3",
                 "lib/libTestRunnerInjectedBundle.so", "lib/WPEAPITests/libTest.so",
                 "bin/MiniBrowser_dwo/0.dwo", "lib/" + LIB + "_dwo/0.dwo", "lib/system/libmbmalloc.so_dwo/0.dwo")
        for name in tests:
            with open(os.path.join(self.products, name), "wb") as f:
                f.write(b"a test program")
        r = self.deploy()
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(self.slot + "/" + slot.MANIFEST) as f:
            manifest = f.read()
        for name in tests:
            self.assertFalse(os.path.exists(self.slot + "/" + name), name)
            self.assertNotIn(name.split("/")[1], manifest)
        self.assertFalse(os.path.exists(self.slot + "/lib/" + LIB + "_dwo"), "the directory itself is not sent")
        for name in self.files:
            self.assertTrue(os.path.exists(self.slot + "/" + name), name)
            self.assertIn(name, manifest)

    def test_the_stream_is_gzipped(self):
        # TOOLING-ISSUES.md 23 (2026-12-16): 1.1 MB/s uncompressed over the Pi 5's Wi-Fi, 25 minutes for one instrumented slot.
        copy = self.products + "/../stream"
        r = self.deploy("tee", copy)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(copy, "rb") as f:
            self.assertEqual(f.read(2), b"\x1f\x8b")
        self.assertTrue(os.path.exists(self.slot + "/bin/MiniBrowser"))

    def test_a_copy_that_does_not_match_its_manifest_is_never_the_slot(self):
        self.assertEqual(self.deploy().returncode, 0)
        with open(self.products + "/bin/jsc", "wb") as f:
            f.write(b"a newer jsc")
        tamper = 'd=$(mktemp -d) && gzip -dc | tar -xf - -C "$d" && echo changed >> "$d/bin/jsc" && tar -cf - -C "$d" . | gzip -1'
        r = self.deploy("sh", "-c", tamper)
        self.assertEqual(r.returncode, 1)
        self.assertIn("bin/jsc: FAILED", r.stderr)
        self.assertNotIn(": OK", r.stderr)
        self.assertIn("does not match its manifest: it is not made the slot", r.stderr)
        with open(self.slot + "/bin/jsc", "rb") as f:
            self.assertEqual(f.read(), b"jsc", "the slot is the last deploy's, whole")
        self.assertTrue(os.path.isdir(self.slot + ".part"))

    def test_a_copy_cut_short_is_never_the_slot(self):
        r = self.deploy("head", "-c", "64")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(os.path.exists(self.slot))

    def test_a_second_deploy_replaces_the_slot_whole(self):
        self.assertEqual(self.deploy().returncode, 0)
        os.remove(self.products + "/bin/MiniBrowser")
        r = self.deploy()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(self.slot + "/bin/MiniBrowser"))
        self.assertEqual(sorted(os.listdir(self.slot)), ["bin", "lib", "manifest", "wk-built"])

    def test_the_environment_runs_the_slots_programs(self):
        self.assertEqual(slot.env(SLOT), {"LD_LIBRARY_PATH": SLOT + "/lib", "WEBKIT_EXEC_PATH": SLOT + "/bin",
                                          "WEBKIT_INJECTED_BUNDLE_PATH": SLOT + "/lib"})
        self.assertEqual(slot.path("x", "wpe-release"), SLOT)
        self.assertEqual(len(slot.path("x", "wpe-release")), len(slot.path("aa-tolken-a", "wpe-release-pgo")), "one length, whatever the names")
        with self.assertRaises(Refused) as caught:
            slot.path("a-workspace-with-a-very-long-name", "wpe-release-pgo")
        self.assertEqual(str(caught.exception), "a-workspace-with-a-very-long-name-wpe-release-pgo is longer than a slot's name may be (40): a shorter workspace name")


class TheBinaryGuard(unittest.TestCase):
    def test_no_browser_running_is_ok(self):
        self.assertEqual(guards.running(stub(Result(0, "read\n")), SLOT), guards.DoctorRow("binary", guards.OK, "no browser running"))

    def test_every_web_process_of_the_slot_is_ok(self):
        row = guards.running(stub(Result(0, process(412) + process(415) + "read\n")), SLOT)
        self.assertEqual((row.status, row.detail), (guards.OK, "WPEWebProcess 412: %s/bin/WPEWebProcess with %s/lib/%s; 415: %s/bin/WPEWebProcess "
                                                                "with %s/lib/%s" % (SLOT, SLOT, LIB, SLOT, SLOT, LIB)))

    def test_with_no_slot_named_each_process_is_read_against_the_slot_its_executable_is_in(self):
        other = "/var/wk/slots/y-wpe-release"
        row = guards.running(stub(Result(0, process(412) + process(500, other + "/bin/WPEWebProcess", other + "/lib/" + LIB) + "read\n")))
        self.assertEqual(row.status, guards.OK, row.detail)
        row = guards.running(stub(Result(0, process(500, other + "/bin/WPEWebProcess") + "read\n")))
        self.assertEqual((row.status, row.detail), (guards.BAD, "WPEWebProcess 500 maps %s/lib/%s, not %s/lib's" % (SLOT, LIB, other)))

    def test_another_executable_or_library_is_bad_naming_it(self):
        for out, detail in (
                (process(412, "/usr/libexec/wpe-webkit-2.0/WPEWebProcess"),
                 "WPEWebProcess 412 runs /usr/libexec/wpe-webkit-2.0/WPEWebProcess, not %s/bin/WPEWebProcess" % SLOT),
                (process(412, lib="/usr/lib/" + LIB), "WPEWebProcess 412 maps /usr/lib/%s, not %s/lib's" % (LIB, SLOT)),
                (process(412, lib="", inode=""), "WPEWebProcess 412 maps no libWPEWebKit, not %s/lib's" % SLOT),
                (process(412, SLOT + "/bin/WPEWebProcess (deleted)"),
                 "WPEWebProcess 412 runs %s/bin/WPEWebProcess, removed since it started: its slot was replaced under it" % SLOT),
                (process(412, now="91"), "WPEWebProcess 412 maps a %s/lib/%s replaced since it started" % (SLOT, LIB))):
            row = guards.running(stub(Result(0, process(400) + out + "read\n")), SLOT)
            self.assertEqual((row.status, row.detail), (guards.BAD, detail))
            self.assertEqual(row.remedy, "end that browser on pi (`pkill -x WPEWebProcess` there), or `wk build <ws> wpe-release --on pi` to "
                                      "deploy the slot again")
        row = guards.running(stub(Result(0, process(412, "/usr/libexec/wpe-webkit-2.0/WPEWebProcess") + "read\n")))
        self.assertEqual(row.detail, "WPEWebProcess 412 runs /usr/libexec/wpe-webkit-2.0/WPEWebProcess, which is no slot's")

    def test_a_read_that_fails_or_is_cut_short_is_unknown(self):
        row = guards.running(stub(Unreachable("pi", "timed out")), SLOT)
        self.assertEqual((row.status, row.detail, row.remedy), (guards.UNKNOWN, "pi does not answer ssh", "wk board boot pi"))
        row = guards.running(stub(Result(0, process(412))), SLOT)
        self.assertEqual(row.status, guards.UNKNOWN, "no `read` line")
        row = guards.running(stub(Result(127, "", "sh: pgrep: not found")), SLOT)
        self.assertEqual((row.status, row.detail), (guards.UNKNOWN, "sh: pgrep: not found"))

    def test_wk_doctor_on_a_board_shows_the_row(self):
        w = World(here="lin", confs=dict(CONFS, pi="kind=board\nbuilder=lin\nimage=image-rpi5-64"))
        Board(w.machines["pi"])
        w.machines["pi"].files[guards.VERSION] = LINE + "\n"
        w.machines["pi"].on(("sh", "-c", guards.RUNNING), lambda call: Result(0, process(412) + "read\n"))
        r = w.wk("doctor", "--on", "pi")
        self.assertEqual((r.code, r.out.splitlines()[1:5:3]), (0, ["  ok       image          %s" % LINE, "  ok       binary         WPEWebProcess 412: "
                                                                 "%s/bin/WPEWebProcess with %s/lib/%s" % (SLOT, SLOT, LIB)]))
        w.machines["pi"].on(("sh", "-c", guards.RUNNING), lambda call: Result(0, process(412, lib="/usr/lib/" + LIB) + "read\n"))
        r = w.wk("doctor", "--on", "pi")
        self.assertEqual(r.code, 1)
        self.assertIn("  MISSING  binary         WPEWebProcess 412 maps /usr/lib/%s, not %s/lib's\n" % (LIB, SLOT), r.out)


@unittest.skipUnless(os.path.isdir("/proc/self/map_files") and shutil.which("pgrep", path=REAL_PATH), "Linux's /proc")
class TheRealReading(unittest.TestCase):
    """guards.RUNNING run by a real sh against a real process: a copy of sleep as the slot's WPEWebProcess, a copy of a
    shared library preloaded as its libWPEWebKit; pgrep a stand-in naming that process alone (a machine running the
    suite may run a real browser)."""

    def setUp(self):
        libm = next((p for p in ("/usr/lib/x86_64-linux-gnu/libm.so.6", "/lib/x86_64-linux-gnu/libm.so.6",
                                 "/usr/lib/aarch64-linux-gnu/libm.so.6", "/usr/lib64/libm.so.6") if os.path.exists(p)), None)
        if libm is None:
            self.skipTest("no libm to preload")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.slot, self.lib = tmp.name + "/slots/x-wpe-release", tmp.name + "/slots/x-wpe-release/lib/" + LIB
        os.makedirs(self.slot + "/bin")
        os.makedirs(self.slot + "/lib")
        shutil.copy(shutil.which("sleep", path=REAL_PATH), self.slot + "/bin/WPEWebProcess")
        shutil.copy(libm, self.lib)
        p = subprocess.Popen([self.slot + "/bin/WPEWebProcess", "60"], env={"LD_PRELOAD": self.lib})
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        deadline = time.monotonic() + 10
        while self.lib not in maps(p.pid):
            self.assertLess(time.monotonic(), deadline, "the process never mapped the library")
            time.sleep(0.01)
        os.makedirs(tmp.name + "/shim")
        with open(tmp.name + "/shim/pgrep", "w") as f:
            f.write("#!/bin/sh\necho %d\n" % p.pid)
        os.chmod(tmp.name + "/shim/pgrep", 0o755)
        path = tmp.name + "/shim:" + REAL_PATH

        class Board:
            name = "pi"

            def run(self, argv):
                return local_run(argv, env={"PATH": path})
        self.board, self.pid = Board(), p.pid

    def test_the_slots_own_process_is_ok_and_another_slot_is_bad(self):
        row = guards.running(self.board, self.slot)
        self.assertEqual((row.status, row.detail), (guards.OK, "WPEWebProcess %d: %s/bin/WPEWebProcess with %s" % (self.pid, self.slot, self.lib)))
        row = guards.running(self.board, self.slot + "-other")
        self.assertEqual(row.status, guards.BAD)

    def test_a_slot_replaced_under_its_running_browser_is_bad(self):
        moved = self.slot + ".old"
        shutil.copytree(self.slot, moved)
        shutil.rmtree(self.slot)
        os.rename(moved, self.slot)
        row = guards.running(self.board, self.slot)
        self.assertEqual((row.status, row.detail), (guards.BAD, "WPEWebProcess %d runs %s/bin/WPEWebProcess, removed since it started: its "
                                                                "slot was replaced under it" % (self.pid, self.slot)))


if __name__ == "__main__":
    unittest.main()

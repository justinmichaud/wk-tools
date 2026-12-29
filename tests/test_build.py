import dataclasses
import os
import pwd
import shlex
import subprocess
import tempfile
import unittest
from unittest import mock

import wk

from tests.killpoints import converges, dry_run_is_the_plan
from tests.pueue import added, world
from tests.world import DF
from wk import webkit
from wk.tasks import sizing

PUEUE = "/home/u/wk/cache/pueue-4.0.5/pueue --config /home/u/wk/pueue/pueue.yml"
HOME, SRC, OUT = "/home/u/wk", "/home/u/wk/ws/x/src", "/home/u/wk/ws/x/build"


def held(on="lin", **how):
    w = world(here=on, **how)
    w.workspace("x", on=on)
    return w


def effects(run):
    return [e.replace(PUEUE, "pueue").split(" -- ")[0] for e in run.effects]


class TestBuild(unittest.TestCase):
    def test_a_build_is_sized_queued_in_the_workspace_followed_and_its_success_returned(self):
        w = held()
        w.pueue["lin"].ending(0, "[1/2] a.o\n[2/2] jsc\n")
        r = w.wk("build", "x", "jsc-release")
        self.assertEqual((r.code, r.out), (0, "[1/2] a.o\n[2/2] jsc\n"))
        self.assertEqual(r.err, "==> x:build:jsc-release: 16 jobs at 1536 MB each\n==> x:build:jsc-release finished\n")
        self.assertEqual(effects(r), ["[lin] write /home/u/wk/ws/x/src/.clangd",
                                      "[lin] pueue group add build --parallel 1",
                                      "[lin] pueue add --print-task-id --group build --label x:build:jsc-release --working-directory /home/u"])
        preset = webkit.resolve("jsc-release", "linux")
        line = webkit.build_argv(preset, HOME, OUT, 16)
        self.assertEqual(added(w, "lin"), [["fake-exec", "x", SRC, "sh", "-c", webkit.RECORD, OUT + "/JSCOnly/Release/wk-built", "jsc-release",
                                                    webkit.configuration(preset, HOME, OUT), webkit.PATCHES, webkit.patches(webkit.resolve("jsc-release", "linux"))] + line])
        self.assertEqual([c for c in r.calls if c.startswith("[lin] fake-exec ")], ["[lin] fake-exec x %s %s" % (SRC, shlex.join(sizing.PROBE))])

    def test_a_build_leaves_clangd_reading_its_compilation_database_once_and_an_xcode_build_leaves_nothing(self):
        """`.clangd` in the checkout (WebKit's .gitignore has it) names the preset's build directory, where CMake writes
        compile_commands.json, which clangd would not find from a source file: Zed's clangd, in the container, reads
        the build typed last, written before it is queued (so a kill after the queue converges: test_it_converges)."""
        w = held()
        for _ in range(3):
            w.pueue["lin"].ending(0, "")
        w.wk("build", "x", "jsc-release")
        self.assertEqual(w.machines["lin"].files[SRC + "/.clangd"],
                         "# Written by `wk build jsc-release`: clangd reads the preset built last, as Zed's does in the container (`wk sshd`).\n"
                         "CompileFlags:\n  CompilationDatabase: /home/u/wk/ws/x/build/JSCOnly/Release\n")
        self.assertNotIn("[lin] write " + SRC + "/.clangd", w.wk("build", "x", "jsc-release").effects)
        self.assertIn("[lin] write " + SRC + "/.clangd", w.wk("build", "x", "jsc-debug").effects)
        self.assertIn("JSCOnly/Debug\n", w.machines["lin"].files[SRC + "/.clangd"])
        mac = held("mac")
        mac.pueue["mac"].ending(0, "")
        mac.wk("build", "x", "mac-release")
        self.assertNotIn("/home/u/wk/ws/x/src/.clangd", mac.machines["mac"].files)

    def test_detach_returns_once_queued_and_says_how_to_learn_the_outcome(self):
        w = held()
        r = w.wk("build", "x", "gtk-release", "--detach")
        self.assertEqual((r.code, r.err.splitlines()[-1]),
                         (0, "==> task 0 is queued: `wk status x --wait` is its outcome, `wk status x --log` its output"))
        self.assertEqual([(t["label"], list(t["status"])) for t in w.pueue["lin"].tasks.values()], [("x:build:gtk-release", ["Running"])])

    def test_too_little_disk_for_the_build_is_a_barrier_a_mac_ports_pgo_chain_needing_70_gb(self):
        # tolken, 2026-12-10 (extra-tooling-issues.md 6): the data volume filled under a PGO chain and every build died.
        w = held("mac")
        w.machines["mac"].on(("df", "-Pk"), DF % (50 * 2 ** 20))
        r = w.wk("build", "x", "mac-release-pgo", "--detach")
        self.assertEqual((r.code, r.err), (1, "error: 50 GB free under /home/u/wk/ws/x, and mac-release-pgo needs about 70\n"
                                              "    `wk gc`, or `wk rm` a workspace that is done\n    --force crosses this\n"))
        self.assertEqual(w.pueue["mac"].tasks, {})
        self.assertEqual(w.wk("build", "x", "mac-release", "--detach").code, 0)
        w.machines["mac"].on(("df", "-Pk"), DF % (19 * 2 ** 20))
        self.assertEqual(w.wk("build", "x", "jsc-release", "--detach").err.splitlines()[0], "error: 19 GB free under /home/u/wk/ws/x, and jsc-release needs about 20")
        self.assertEqual(w.wk("build", "x", "jsc-release", "--detach", "--force").code, 0)

    def test_on_a_mac_it_builds_with_xcode_sized_from_total_memory(self):
        w = held("mac")
        r = w.wk("build", "x", "mac-release", "--detach")
        self.assertEqual((r.code, added(w, "mac")[0][3:]), (0, ["sh", "-c", webkit.RECORD, OUT + "/Release/wk-built", "mac-release", webkit.configuration(webkit.resolve("mac-release", "mac"), HOME, OUT), webkit.PATCHES, webkit.patches(webkit.resolve("mac-release", "mac")), "env", "WEBKIT_OUTPUTDIR=" + OUT + "/Release", "Tools/Scripts/build-webkit", "--release", "-jobs", "10"]))

    def test_a_macs_jsc_is_a_cmake_build_including_the_file_in_the_servers_tools_sized_as_a_jsc_only_build(self):
        w = held("mac")
        r = w.wk("build", "x", "jsc-debug", "--detach")
        self.assertEqual((r.code, r.err.splitlines()[0]), (0, "==> x:build:jsc-debug: 10 jobs at 1536 MB each"))
        script = 'test -e "$0/build.ninja" || cmake -B "$0" "$@" || exit; exec cmake --build "$0" --target jsc -j10'
        self.assertEqual(added(w, "mac")[0][11:],
                         ["env", webkit.mac_path(HOME), "CCACHE_DIR=" + OUT + "/ccache", "sh", "-c", script,
                          OUT + "/cmake-mac/Debug", "--preset", "mac-dev-debug", "-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=" + webkit.FAST_BUILD])
        w.pueue["mac"].finish(0)
        w.wk("build", "x", "jsc-release", "--detach")
        self.assertEqual(added(w, "mac")[1][13:],
                         ["CCACHE_DIR=" + OUT + "/ccache", "sh", "-c", script,
                          OUT + "/cmake-mac/Release", "--preset", "mac-dev-release", "-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=" + webkit.FAST_BUILD])
        self.assertEqual(webkit.FAST_BUILD, os.path.join(os.path.dirname(os.path.abspath(wk.__file__)), "webkit", "webkit-fast-build.cmake"))

    def test_with_no_preset_it_repeats_the_workspaces_last_build(self):
        w = held()
        for preset in ("jsc-debug", "gtk-debug"):
            w.wk("build", "x", preset, "--detach")
            w.pueue["lin"].finish(max(w.pueue["lin"].tasks))
        r = w.wk("build", "x", "--detach")
        self.assertEqual((r.code, w.pueue["lin"].tasks[2]["label"]), (0, "x:build:gtk-debug"))

    def test_with_no_preset_and_no_build_remembered_it_is_refused_naming_the_presets_that_build_here(self):
        r = held("mac").wk("build", "x")
        self.assertEqual((r.code, r.err), (1, "error: x has built nothing, so there is no preset to repeat: name one of jsc-debug, jsc-release, "
                                              "mac-debug, mac-release, jsc-release-pgo, mac-release-pgo\n"))

    def test_an_unknown_preset_and_one_this_server_cannot_build_are_refused_before_anything_is_measured(self):
        w = held()
        for preset, said in (("jsc-fast", "error: no preset named jsc-fast: the presets are"), ("mac-debug", "error: mac-debug builds on a mac server")):
            r = w.wk("build", "x", preset)
            self.assertEqual((r.code, r.err[:len(said)], r.effects, [c for c in r.calls if "fake-exec" in c]), (1, said, [], []))

    def test_the_same_build_twice_in_the_workspace_is_refused_as_busy(self):
        w = held()
        w.wk("build", "x", "jsc-release", "--detach")
        r = w.wk("build", "x", "jsc-release")
        self.assertEqual((r.code, r.err, r.effects), (2, "error: x is already building (x:build:jsc-release)\n"
                                                         "    `wk status x --wait` waits for it, `wk build x --kill` ends it\n    --force crosses this\n", []))
        r = w.wk("build", "x", "jsc-release", "--detach", "--force")
        self.assertEqual((r.code, [t["label"] for t in w.pueue["lin"].tasks.values()]), (0, ["x:build:jsc-release", "x:build:jsc-release"]))
        self.assertIn("warning: this command was forced past: x is already building", r.err)

    def test_a_build_of_another_preset_is_queued_behind_the_workspaces_running_one(self):
        # tolken, 2026-12-06: `wk ab` types jsc-release-pgo then mac-release-pgo in each workspace, and the second was
        # refused as busy.
        w = held("mac")
        w.workspace("y", on="mac")
        for ws in ("x", "y"):
            w.wk("build", ws, "jsc-release-pgo", "--detach")
        r = w.wk("build", "x", "mac-release-pgo", "--detach")
        chain = lambda ws, preset: ", ".join("%s:build:%s:%s" % (ws, preset, phase) for phase in ("gen", "collect", "use"))
        self.assertEqual((r.code, r.err.splitlines()[0]), (0, "==> x runs %s: this build is queued behind it" % chain("x", "jsc-release-pgo")))
        self.assertEqual(w.wk("build", "y", "mac-release-pgo", "--detach").code, 0)
        self.assertEqual([(t["label"].rsplit(":", 1)[0], list(t["status"])) for t in w.pueue["mac"].tasks.values() if t["label"].endswith(":gen")],
                         [("x:build:jsc-release-pgo", ["Running"]), ("y:build:jsc-release-pgo", ["Queued"]),
                          ("x:build:mac-release-pgo", ["Queued"]), ("y:build:mac-release-pgo", ["Queued"])])

    def test_a_busy_server_queues_the_build_and_says_so(self):
        w = held()
        w.workspace("y")
        w.wk("build", "x", "jsc-release", "--detach")
        r = w.wk("build", "y", "jsc-release", "--detach")
        self.assertEqual((r.code, r.err.splitlines()[0]), (0, "==> lin runs x:build:jsc-release: this build is queued behind it"))
        self.assertEqual([list(t["status"]) for t in w.pueue["lin"].tasks.values()], [["Running"], ["Queued"]])

    def test_a_failed_build_exits_1_with_its_exit_code_the_last_30_lines_of_its_log_and_the_logs_path(self):
        w = held()
        log = "".join("[%d/40] c%d.o\n" % (n, n) for n in range(1, 40)) + "progress\rFAILED: a.o\n"
        w.pueue["lin"].ending(2, log)
        r = w.wk("build", "x", "jsc-release")
        self.assertEqual((r.code, r.out), (1, log))
        self.assertEqual(r.err.split("error: ")[1], "x:build:jsc-release failed (exit 2); the last 30 lines of its log, "
                         "/home/u/wk/pueue/task_logs/0.log:\n" + "".join("    | [%d/40] c%d.o\n" % (n, n) for n in range(11, 40))
                         + "    | FAILED: a.o\n")

    def test_a_build_killed_while_followed_exits_1_and_says_its_log_is_empty(self):
        w = held()
        w.machines["lin"].on(w.pueue["lin"].client.argv("follow"), lambda call: w.pueue["lin"].finish(0, result="Killed"))
        r = w.wk("build", "x", "jsc-release")
        self.assertEqual((r.code, r.err.splitlines()[-1]),
                         (1, "error: x:build:jsc-release killed; its log, /home/u/wk/pueue/task_logs/0.log, is empty"))

    def test_kill_ends_this_workspaces_build_and_no_other(self):
        w = held()
        w.workspace("y")
        w.wk("build", "y", "jsc-release", "--detach")
        w.wk("build", "x", "jsc-release", "--detach")
        r = w.wk("build", "x", "--kill")
        self.assertEqual((r.code, r.err, effects(r)), (0, "==> killed x:build:jsc-release\n", ["[lin] pueue remove 1"]))
        self.assertEqual(list(w.pueue["lin"].tasks), [0])

    def test_kill_with_nothing_building_says_so(self):
        r = held().wk("build", "x", "--kill")
        self.assertEqual((r.code, r.err, r.effects), (0, "==> x is not building\n", []))

    def test_an_unmeasurable_place_builds_nothing(self):
        w = held()
        w.probe["lin"] = "cores 16\navailable_kb \n"
        r = w.wk("build", "x", "jsc-release")
        self.assertEqual((r.code, r.effects, w.pueue["lin"].tasks), (1, ["[lin] write " + SRC + "/.clangd"], {}))
        self.assertIn("error: cannot read available_kb on lin (the probe printed ``): jobs are sized from it, and nothing is built from a guess", r.err)

    def test_a_workspace_that_is_not_ready_or_not_here_is_refused(self):
        w = world()
        w.workspace("half", state="broken")
        w.workspace("stopped")
        w.made.discard(("lin", "stopped"))
        for name, said in (("half", "error: workspace half on lin is not made (broken): wait for its `wk new`, or `wk new half` remakes a broken one\n"),
                           ("stopped", "error: workspace stopped on lin is broken, not ready\n    `wk enter stopped` starts its container\n"
                                       "    --force crosses this\n"),
                           ("gone", "error: no workspace named gone on lin: `wk ls` lists them, `wk new gone` makes it\n")):
            r = w.wk("build", name, "jsc-release")
            self.assertEqual((r.code, r.err), (1, said))

    def test_it_converges_killed_at_any_point_and_its_dry_run_is_its_plan(self):
        converges(self, held, "build", "x", "jsc-release", "--detach")
        dry_run_is_the_plan(self, held, "build", "x", "jsc-release", "--detach")

    def test_a_dry_run_without_detach_follows_nothing(self):
        r = held().wk("build", "x", "jsc-release", "--dry-run")
        self.assertEqual((r.code, len(r.plan), [c for c in r.calls if " follow " in c]), (0, 3, []))


CONFIG = webkit.configuration(webkit.resolve("jsc-release", "linux"), "/unused", "/unused")


class TestTheRecordOfWhatWasBuilt(unittest.TestCase):
    """The task's own sh, run in a scratch git checkout: the commit read as the build starts, written once it built."""

    def run_in(self, src, record, *build, patches=None):
        """The build's argv run in `src`, with wk's patches those in the directory `patches` (none by default)."""
        with mock.patch.object(webkit, "PATCHES", patches or os.path.join(src, "no-patches")):
            argv = webkit.recorded(webkit.resolve("jsc-release", "linux"), "/unused", "/unused", ["sh", "-c"] + list(build))
        argv[3] = record        # the file the record goes to, in the scratch directory
        return subprocess.run(argv, cwd=src, capture_output=True, text=True)

    def test_a_build_that_succeeds_records_the_commit_it_started_at_and_one_that_fails_keeps_the_last_record(self):
        with tempfile.TemporaryDirectory() as d:
            src, record = os.path.join(d, "src"), os.path.join(d, "wk-built")
            git = ["git", "-C", src, "-c", "user.name=t", "-c", "user.email=t@t"]
            subprocess.run(["git", "init", "-q", src], check=True)
            subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "one"], check=True)
            first = subprocess.run(git + ["rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            # The checkout moves under the build: the record is of the commit it started at.
            r = self.run_in(src, record, 'git -c user.name=t -c user.email=t@t commit -q --allow-empty -m two && echo built')
            self.assertEqual((r.returncode, r.stdout), (0, "built\n"))
            with open(record) as f:
                self.assertEqual(webkit.record(f.read()), (first, "jsc-release", "", CONFIG))
            r = self.run_in(src, record, "echo broke >&2; exit 3")
            self.assertEqual((r.returncode, r.stderr), (3, "broke\n"))
            with open(record) as f:
                self.assertEqual(webkit.record(f.read()), (first, "jsc-release", "", CONFIG))
            os.remove(record)
            self.assertEqual((self.run_in(d, record, "true").returncode, os.path.exists(record)), (128, False))    # no checkout

    def test_wks_patches_are_applied_fresh_before_every_build_and_recorded_and_one_that_does_not_fit_builds_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            src, record, patches = os.path.join(d, "src"), os.path.join(d, "wk-built"), os.path.join(d, "patches")
            git = ["git", "-C", src, "-c", "user.name=t", "-c", "user.email=t@t"]
            subprocess.run(["git", "init", "-q", src], check=True)
            with open(src + "/a.cmake", "w") as f:
                f.write("one\ntwo\nthree\n")
            subprocess.run(git + ["add", "a.cmake"], check=True)
            subprocess.run(git + ["commit", "-q", "-m", "one"], check=True)
            head = subprocess.run(git + ["rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            # An upstream-shaped patch, as `git format-patch` writes it, and the checkout back at upstream's commit.
            with open(src + "/a.cmake", "w") as f:
                f.write("one\nTWO\nthree\n")
            subprocess.run(git + ["commit", "-q", "-am", "Make two loud"], check=True)
            subprocess.run(git + ["format-patch", "-q", "-1", "-o", patches], check=True)
            subprocess.run(git + ["reset", "-q", "--hard", head], check=True)
            name = os.listdir(patches)[0]
            with mock.patch.object(webkit, "PATCHES", patches):
                words = webkit.patches()
            self.assertRegex(words, "^%s:[0-9a-f]{64}$" % name)
            build = 'grep -q TWO a.cmake && echo built'
            r = self.run_in(src, record, build, patches=patches)
            self.assertEqual((r.returncode, r.stdout), (0, "wk's patch %s applied\nbuilt\n" % name), r.stderr)
            status = subprocess.run(git + ["status", "--porcelain"], capture_output=True, text=True).stdout
            self.assertEqual(status, " M a.cmake\n")        # the patched file alone: the working tree otherwise untouched
            with open(record) as f:
                self.assertEqual(webkit.record(f.read()), (head, "jsc-release", words, CONFIG))
            # Applied already: the file put back as HEAD has it, and the patch applied again, so the tree is the same.
            r = self.run_in(src, record, build, patches=patches)
            self.assertEqual((r.returncode, r.stdout), (0, "wk's patch %s applied\nbuilt\n" % name), r.stderr)
            status = subprocess.run(git + ["status", "--porcelain"], capture_output=True, text=True).stdout
            self.assertEqual(status, " M a.cmake\n")
            # A checkout whose HEAD the patch does not fit: nothing is built, and the record stays the last build's.
            with open(src + "/a.cmake", "w") as f:
                f.write("one\nzwei\nthree\n")
            subprocess.run(git + ["commit", "-q", "-am", "Upstream changes two"], check=True)
            moved = subprocess.run(git + ["rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            r = self.run_in(src, record, "echo built", patches=patches)
            self.assertEqual((r.returncode, r.stdout), (1, ""))
            self.assertIn("NOT BUILT: wk's patch %s does not apply to %s" % (name, moved), r.stderr)
            with open(record) as f:
                self.assertEqual(webkit.record(f.read()), (head, "jsc-release", words, CONFIG))

    def test_a_patch_that_adds_a_file_applies_again_after_a_forced_checkout_and_after_it_was_revised(self):
        """tolken, 2026-12-06 (STATUS.md): patch 0002 adds a file; `wk ab`'s forced checkout put targets.conf back and
        left the added file untracked, so the patch neither applied (the file exists) nor reversed (targets.conf)."""
        with tempfile.TemporaryDirectory() as d:
            src, record = os.path.join(d, "src"), os.path.join(d, "wk-built")
            first, second = os.path.join(d, "first"), os.path.join(d, "second")
            git = ["git", "-C", src, "-c", "user.name=t", "-c", "user.email=t@t"]
            subprocess.run(["git", "init", "-q", src], check=True)
            with open(src + "/targets.conf", "w") as f:
                f.write("[a]\n")
            subprocess.run(git + ["add", "targets.conf"], check=True)
            subprocess.run(git + ["commit", "-q", "-m", "one"], check=True)
            head = subprocess.run(git + ["rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            # Two revisions of one patch (the same name): each adds rpi/new.conf and names it in targets.conf.
            for out, text in ((first, "one\n"), (second, "two\n")):
                os.makedirs(src + "/rpi", exist_ok=True)
                with open(src + "/rpi/new.conf", "w") as f:
                    f.write(text)
                with open(src + "/targets.conf", "a") as f:
                    f.write("[new]\n")
                subprocess.run(git + ["add", "-A"], check=True)
                subprocess.run(git + ["commit", "-q", "-m", "Add a target"], check=True)
                subprocess.run(git + ["format-patch", "-q", "-1", "-o", out], check=True)
                subprocess.run(git + ["reset", "-q", "--hard", head], check=True)
            name = os.listdir(first)[0]
            status = lambda: subprocess.run(git + ["status", "--porcelain"], capture_output=True, text=True).stdout
            build = 'grep -q new targets.conf && cat rpi/new.conf'
            for patches, why in ((first, "fresh"), (first, "applied already"), (second, "the first revision applied")):
                r = self.run_in(src, record, build, patches=patches)
                self.assertEqual((r.returncode, r.stdout), (0, "wk's patch %s applied\n%s" % (name, "two\n" if patches == second else "one\n")),
                                 why + ": " + r.stderr)
                self.assertEqual(status(), " M targets.conf\n?? rpi/\n", why)
            # wk ab's checkout: the tracked file put back, the added one left untracked. The patch applies again.
            subprocess.run(git + ["checkout", "-q", "--force", "--detach", head], check=True)
            self.assertEqual(status(), "?? rpi/\n")
            r = self.run_in(src, record, build, patches=second)
            self.assertEqual((r.returncode, r.stdout), (0, "wk's patch %s applied\ntwo\n" % name), r.stderr)
            with mock.patch.object(webkit, "PATCHES", second):
                words = webkit.patches()
            with open(record) as f:
                self.assertEqual(webkit.record(f.read()), (head, "jsc-release", words, CONFIG))

    def test_a_patch_since_an_upstream_commit_is_skipped_and_recorded_where_head_lacks_it_and_applied_where_it_has_it(self):
        with tempfile.TemporaryDirectory() as d:
            src, record, patches = os.path.join(d, "src"), os.path.join(d, "wk-built"), os.path.join(d, "patches")
            git = ["git", "-C", src, "-c", "user.name=t", "-c", "user.email=t@t"]
            subprocess.run(["git", "init", "-q", src], check=True)
            subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "before"], check=True)
            before = subprocess.run(git + ["rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            # Upstream's commit that introduces the file, then wk's patch to it, which says it needs that commit.
            with open(src + "/a.cmake", "w") as f:
                f.write("one\ntwo\nthree\n")
            subprocess.run(git + ["add", "a.cmake"], check=True)
            subprocess.run(git + ["commit", "-q", "-m", "Introduce a.cmake"], check=True)
            since = subprocess.run(git + ["rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            with open(src + "/a.cmake", "w") as f:
                f.write("one\nTWO\nthree\n")
            subprocess.run(git + ["commit", "-q", "-am", "Make two loud\n\nSince: %s (Introduce a.cmake)" % since], check=True)
            subprocess.run(git + ["format-patch", "-q", "-1", "-o", patches], check=True)
            name = os.listdir(patches)[0]
            with mock.patch.object(webkit, "PATCHES", patches):
                words = webkit.patches()
            # A tree before the commit (a release branch older than it): skipped, recorded so, and the build goes on.
            subprocess.run(git + ["checkout", "-q", before], check=True)
            r = self.run_in(src, record, "echo built", patches=patches)
            self.assertEqual((r.returncode, r.stdout), (0, "wk's patch %s is skipped: %s does not contain %s\nbuilt\n" % (name, before, since)), r.stderr)
            with open(record) as f:
                self.assertEqual(webkit.record(f.read()), (before, "jsc-release", name + ":skipped", CONFIG))
            with mock.patch.object(webkit, "PATCHES", patches):
                self.assertTrue(webkit.same_patches(name + ":skipped"))
                self.assertTrue(webkit.same_patches(words))
                self.assertFalse(webkit.same_patches(""))
            # A tree with it: the patch must apply, as one with no Since line does.
            subprocess.run(git + ["checkout", "-q", since], check=True)
            r = self.run_in(src, record, "grep -q TWO a.cmake && echo built", patches=patches)
            self.assertEqual((r.returncode, r.stdout), (0, "wk's patch %s applied\nbuilt\n" % name), r.stderr)
            with open(record) as f:
                self.assertEqual(webkit.record(f.read()), (since, "jsc-release", words, CONFIG))


# The upstream commit wk's patches are made against (PLAN.md, Patches), in the person's checkout of WebKit.
UPSTREAM, PATCHED_AT = os.path.join(pwd.getpwuid(os.getuid()).pw_dir, "src", "WebKit"), "c192da3a"


class TestWhichPatchesABuildTakes(unittest.TestCase):
    """A patch is applied where what it touches is read (the person, 2026-12-08): one of Tools/yocto alone by an image's and
    a cross build, never by a Mac's or a Linux build, whose checkout it only dirtied (tolken's jspi-mac)."""

    def test_a_patch_of_tools_yocto_alone_is_an_image_and_cross_builds_alone_and_one_for_pgo_a_profile_guided_builds_so_a_plain_build_applies_none(self):
        # The person, 2026-12-28: an agent in the person's checkout (Zed's terminal in the container) types `wk build`,
        # and the patches it applied were the person's uncommitted changes ("wk build should not require changing the cwd").
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        yocto = ("From 1 Mon Sep 17 00:00:00 2001\nSubject: [PATCH] a target\n\n---\n"
                 "diff --git a/Tools/yocto/targets.conf b/Tools/yocto/targets.conf\n--- a/Tools/yocto/targets.conf\n+++ b/Tools/yocto/targets.conf\n"
                 "@@ -1 +1,2 @@\n [a]\n+[b]\n"
                 "diff --git a/Tools/yocto/rpi/local-b.conf b/Tools/yocto/rpi/local-b.conf\nnew file mode 100644\n--- /dev/null\n+++ b/Tools/yocto/rpi/local-b.conf\n@@ -0,0 +1 @@\n+MACHINE = b\n")
        cmake = ("From 2 Mon Sep 17 00:00:00 2001\nSubject: [PATCH] flags\n\n---\n"
                 "diff --git a/Source/cmake/WebKitCommon.cmake b/Source/cmake/WebKitCommon.cmake\n--- a/Source/cmake/WebKitCommon.cmake\n+++ b/Source/cmake/WebKitCommon.cmake\n"
                 "@@ -1 +1,2 @@\n a\n+b\n"
                 "diff --git a/Tools/yocto/x.conf b/Tools/yocto/x.conf\n--- a/Tools/yocto/x.conf\n+++ b/Tools/yocto/x.conf\n@@ -1 +1,2 @@\n a\n+b\n")
        pgo = ("From 3 Mon Sep 17 00:00:00 2001\nSubject: [PATCH] profile flags\n\nWhy.\n\nFor: pgo\n---\n"
               "diff --git a/Source/cmake/WebKitMacros.cmake b/Source/cmake/WebKitMacros.cmake\n--- a/Source/cmake/WebKitMacros.cmake\n+++ b/Source/cmake/WebKitMacros.cmake\n"
               "@@ -1 +1,2 @@\n a\n+For: pgo in the diff is no mark\n")
        for name, text in (("0001-flags.patch", cmake), ("0002-target.patch", yocto), ("0003-pgo.patch", pgo)):
            with open(os.path.join(tmp.name, name), "w") as f:
                f.write(text)
        wpe = webkit.resolve("wpe-release", "linux")
        CROSS = dataclasses.replace(wpe, flags=wpe.flags + (webkit.CROSS_TARGET + "rpi5-64bits-mesa",))
        CROSS_PGO = dataclasses.replace(webkit.resolve("wpe-release-pgo", "linux"), flags=wpe.flags + (webkit.CROSS_TARGET + "rpi5-64bits-mesa",))
        with mock.patch.object(webkit, "PATCHES", tmp.name):
            every = webkit.patches()
            flags, target, pgo = every.split()
            self.assertEqual([w.split(":")[0] for w in every.split()], ["0001-flags.patch", "0002-target.patch", "0003-pgo.patch"])
            for name, kind in (("jsc-release", "linux"), ("mac-release", "mac"), ("gtk-release", "linux"), ("image-rpi3-32-buildroot", "linux")):
                self.assertEqual(webkit.patches(webkit.resolve(name, kind)), flags, name)
            for preset in (webkit.resolve("image-rpi4-64", "linux"), webkit.resolve("image-rpi5-32", "linux"), CROSS):
                self.assertEqual(webkit.patches(preset), flags + " " + target, preset.name)
            # A profile-guided preset's builds, each phase's, read the PGO patch; a board's PGO build every patch.
            from wk.bench import pgo as chain
            for preset in (webkit.resolve("jsc-release-pgo", "linux"), webkit.resolve("jsc-release-pgo", "mac"), webkit.resolve("mac-release-pgo", "mac"),
                           chain.instrumented(webkit.resolve("jsc-release-pgo", "linux"), "linux"),
                           chain.measured(webkit.resolve("mac-release-pgo", "mac"), "mac", "/pgo", "/pgo/p")):
                self.assertEqual(webkit.patches(preset), flags + " " + pgo, preset.name)
            self.assertEqual(webkit.patches(CROSS_PGO), every)
            # The record of a Linux build names the one patch, and is current for it; the record of a cross build both.
            self.assertTrue(webkit.same_patches(flags, webkit.resolve("jsc-release", "linux")))
            self.assertFalse(webkit.same_patches(every, webkit.resolve("jsc-release", "linux")))
            self.assertFalse(webkit.same_patches(flags, webkit.resolve("jsc-release-pgo", "linux")))
            self.assertTrue(webkit.same_patches(flags + " " + target, CROSS))
        # wk's own: the two PGO patches are a profile-guided build's, and a plain build of any kind applies none.
        self.assertEqual([w.split(":")[0] for w in webkit.patches(webkit.resolve("jsc-release-pgo", "linux")).split()],
                         ["0001-cmake-pgo-flags-to-c-family-languages-only.patch", "0003-run-benchmark-terminates-the-linux-browser-before-killing-it.patch"])
        for name, kind in (("jsc-release", "linux"), ("jsc-debug", "linux"), ("gtk-release", "linux"), ("wpe-release", "linux"), ("mac-release", "mac"), ("jsc-release", "mac")):
            self.assertEqual(webkit.patches(webkit.resolve(name, kind)), "", name)


class TestWksPatchesApplyUpstream(unittest.TestCase):
    """Every file in patches/ applies to WebKit at PATCHED_AT, by `git apply --check` against that commit's tree in an
    index of the test's own: read-only, the checkout's working tree and its index untouched. A stale patch fails here."""

    def test_live_every_patch_applies_to_upstream_at_its_commit(self):
        names = sorted(n for n in os.listdir(webkit.PATCHES) if n.endswith(".patch"))
        self.assertTrue(names)
        if subprocess.run(["git", "-C", UPSTREAM, "cat-file", "-e", PATCHED_AT + "^{commit}"], capture_output=True).returncode:
            self.skipTest("live: no checkout of WebKit holding %s at %s" % (PATCHED_AT, UPSTREAM))
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ, GIT_INDEX_FILE=os.path.join(d, "index"))
            subprocess.run(["git", "-C", UPSTREAM, "read-tree", PATCHED_AT], env=env, check=True)
            for name in names:
                r = subprocess.run(["git", "-C", UPSTREAM, "apply", "--check", "--cached", os.path.join(webkit.PATCHES, name)],
                                   env=env, capture_output=True, text=True)
                self.assertEqual((name, r.returncode), (name, 0), r.stderr)

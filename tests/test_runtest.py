import unittest

from tests.killpoints import converges, dry_run_is_the_plan
from tests.pueue import added, world
from wk import webkit
from wk.core.machine import Result

HOME, SRC, OUT = "/home/u/wk", "/home/u/wk/ws/x/src", "/home/u/wk/ws/x/build"
EXEC = "[lin] fake-exec x %s " % SRC
JSC = EXEC + "sh -c 'export LD_LIBRARY_PATH=\"$0/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}\" && exec \"$0/bin/jsc\" \"$@\"' %s/JSCOnly/Release --validateOptions=1" % OUT


def made(preset, on):
    w = world(here=on)
    w.workspace("x", on=on)
    w.wk("build", "x", preset, "--detach")
    w.pueue[on].finish(0)
    return w


def built(preset="jsc-release"):
    return made(preset, "lin")


class TestRun(unittest.TestCase):
    def test_it_runs_the_last_built_jsc_in_the_workspace_and_returns_its_status(self):
        w = built()
        w.machines["lin"].on(["fake-exec", "x", SRC, "sh"], Result(3))
        r = w.wk("run", "x", "--", "-e", "print(1)")
        self.assertEqual((r.code, r.effects), (3, [JSC + " -e 'print(1)'"]))

    def test_jsc_is_given_a_terminal_only_when_its_input_and_its_output_are_both_one(self):
        """`wk run x -- a.js > out` typed at a terminal: the file holds what jsc printed, with no carriage returns."""
        on_one = built().wk("run", "x", "--", "a.js", tty=True)
        self.assertEqual(on_one.effects, [JSC.replace("fake-exec x", "fake-exec -t x") + " a.js"])
        self.assertEqual(built().wk("run", "x", "--", "a.js", tty=True, piped=True).effects, [JSC + " a.js"])

    def test_preset_chooses_another_build_and_a_full_port_runs_its_browser(self):
        r = built().wk("run", "x", "--preset", "gtk-debug")
        self.assertEqual((r.code, r.effects), (0, [EXEC + "env WEBKIT_OUTPUTDIR=%s/GTK/Debug Tools/Scripts/run-minibrowser --gtk --debug" % OUT]))

    def test_on_a_mac_it_runs_the_cmake_builds_jsc_against_the_framework_beside_it(self):
        for preset, built in (("jsc-debug", "Debug"), ("jsc-release", "Release")):
            r = made(preset, "mac").wk("run", "x", "--", "-e", "print(1+1)")
            self.assertEqual((r.code, r.effects), (0, ["[mac] fake-exec x %s env DYLD_FRAMEWORK_PATH=%s/cmake-mac/%s %s/cmake-mac/%s/jsc "
                                                       "--validateOptions=1 -e 'print(1+1)'" % (SRC, OUT, built, OUT, built)]))

    def test_with_nothing_built_and_no_preset_it_is_refused(self):
        w = world()
        w.workspace("x")
        r = w.wk("run", "x")
        self.assertEqual((r.code, r.err[:67], r.effects), (1, "error: x has built nothing, so there is no preset to repeat: name o", []))

    def test_a_dry_run_prints_the_command_and_runs_nothing(self):
        r = built().wk("run", "x", "--dry-run")
        self.assertEqual((r.code, r.effects, r.plan), (0, [], [JSC]))


class TestTest(unittest.TestCase):
    def test_jsc_tests_run_as_a_task_in_the_one_group_of_builds_sized_and_followed(self):
        w = built()
        w.pueue["lin"].ending(0, "Ran 100 tests\n")
        r = w.wk("test", "x", "--", "stress/a.js")
        self.assertEqual((r.code, r.out, r.err), (0, "Ran 100 tests\n", "==> x:test:jsc-release: 16 jobs at 1536 MB each\n"
                                                                        "==> x:test:jsc-release finished\n"))
        self.assertEqual(added(w, "lin")[1], ["fake-exec", "x", SRC, "env", "WEBKIT_OUTPUTDIR=" + OUT + "/JSCOnly/Release",
                                              "Tools/Scripts/run-javascriptcore-tests", "--jsc-only", "--release", "--no-build", "--no-fail-fast",
                                              "--child-processes=16", "--jsc-stress", "--mozilla-tests", "--filter", r"^(stress/a\.js)(\..*)?$"])
        self.assertEqual([(t["group"], t["label"]) for t in w.pueue["lin"].tasks.values()], [("build", "x:build:jsc-release"), ("build", "x:test:jsc-release")])

    def test_on_a_mac_the_jsc_tests_are_given_the_cmake_builds_directory_and_the_whole_suite_builds_its_test_programs(self):
        for preset, flag, built in (("jsc-debug", "--debug", "Debug"), ("jsc-release", "--release", "Release")):
            w = made(preset, "mac")
            r = w.wk("test", "x", "--detach", "--", "JSTests/stress/a.js")
            self.assertEqual((r.code, added(w, "mac")[1][3:]),
                             (0, ["env", "WEBKIT_OUTPUTDIR=%s/cmake-mac/%s" % (OUT, built), "Tools/Scripts/run-javascriptcore-tests", flag, "--no-build",
                                  "--no-fail-fast", "--child-processes=10", "--jsc-stress", "--mozilla-tests", "--filter", r"^(stress/a\.js)(\..*)?$"]))
            # The test programs built by CMake first: the script takes no --cmake or --makeargs (tolken, 2026-12-10).
            w.wk("test", "x", "--detach", "--", "--filter=stress/a")
            self.assertEqual(added(w, "mac")[2][3:], ["env", webkit.mac_path(HOME), "CCACHE_DIR=%s/ccache" % OUT, "sh", "-c",
                                                      'cmake --build "$0" --target jsc-all -j10 && exec "$@"', "%s/cmake-mac/%s" % (OUT, built),
                                                      "env", "WEBKIT_OUTPUTDIR=%s/cmake-mac/%s" % (OUT, built),
                                                      "Tools/Scripts/run-javascriptcore-tests", flag, "--no-build", "--no-fail-fast",
                                                      "--child-processes=10", "--filter=stress/a"])

    def test_the_full_suite_runs_unless_a_person_asks_for_the_memory_limited_one_after_the_dash_dash(self):
        w = built()
        w.wk("test", "x", "--detach", "--", "--memory-limited", "stress/a.js")
        self.assertEqual(added(w, "lin")[1][-6:], ["--child-processes=16", "--jsc-stress", "--mozilla-tests", "--filter", r"^(stress/a\.js)(\..*)?$",
                                                   "--memory-limited"])
        w.wk("test", "x", "--detach", "--", "--memory-limited")
        self.assertEqual(added(w, "lin")[2][-4:], ["--no-build", "--no-fail-fast", "--child-processes=16", "--memory-limited"])

    def test_failing_tests_exit_1_and_detach_returns_at_once(self):
        w = built()
        w.pueue["lin"].ending(4)
        self.assertEqual(w.wk("test", "x").code, 1)
        r = w.wk("test", "x", "--detach")
        self.assertEqual((r.code, r.err.splitlines()[-1]), (0, "==> task 2 is queued: `wk status x --wait` is its outcome, `wk status x --log` its output"))

    def test_layout_tests_are_checked_to_exist_first_then_run_for_the_preset_named(self):
        w = built()
        r = w.wk("test", "x", "--preset", "gtk-release", "--detach", "--", "fast/dom/a.html?x=1", "--verbose")
        check = [c for c in r.calls if c.startswith(EXEC + "sh -c 'for t in")]
        self.assertEqual((r.code, len(check), check[0].endswith(" %s LayoutTests 'fast/dom/a.html?x=1'" % SRC)), (0, 1, True))
        self.assertEqual(added(w, "lin")[1][-7:], ["--gtk", "--release", "--no-build", "--no-retry-failures", "--child-processes=13", "fast/dom/a.html?x=1", "--verbose"])

    def test_a_layout_test_that_does_not_exist_is_refused_because_the_runner_would_pass(self):
        w = built("gtk-release")
        w.missing["lin"] = "fast/gone.html\nnope\n"
        r = w.wk("test", "x", "--", "fast/gone.html", "nope", "fast/a.html")
        self.assertEqual((r.code, r.err, r.effects), (1, "error: no such test in x: fast/gone.html, nope\n"
                                                         "    a test is named relative to LayoutTests/ or to the checkout\n", []))

    def test_a_jsc_test_that_does_not_exist_is_refused_too_under_jstests(self):
        # tolken, 2026-12-10 (extra-tooling-issues.md 3): a file that is no test ended the run with ruby's LoadError.
        w = built()
        w.missing["lin"] = "JSTests/wasm/debugger/resources/x\n"
        r = w.wk("test", "x", "--", "stress/a.js", "JSTests/wasm/debugger/resources/x")
        self.assertEqual((r.code, r.err, r.effects), (1, "error: no such test in x: JSTests/wasm/debugger/resources/x\n"
                                                         "    a test is named relative to JSTests/ or to the checkout\n", []))
        self.assertEqual([c for c in r.calls if "for t in" in c][0].split(" -- ")[0][-40:].count("JSTests"), 1)

    def test_an_existence_check_that_fails_is_not_read_as_all_present(self):
        w = built("gtk-release")
        w.missing["lin"] = Result(125, "", "no such container")
        r = w.wk("test", "x", "--", "fast/a.html")
        self.assertEqual((r.code, r.err.splitlines()[0]), (1, "error: cannot check that the tests named exist in x: no such container"))
        self.assertEqual((w.wk("test", "x", "--detach", "--force", "--", "fast/a.html").code, len(added(w, "lin"))), (0, 2))

    def test_layout_tests_with_no_test_named_check_nothing(self):
        r = built("gtk-release").wk("test", "x", "--detach")
        self.assertEqual((r.code, [c for c in r.calls if "for t in" in c]), (0, []))

    def test_it_converges_killed_at_any_point_and_its_dry_run_is_its_plan(self):
        converges(self, built, "test", "x", "--detach")
        dry_run_is_the_plan(self, built, "test", "x", "--detach")


class TestAWorkspaceOfAnotherRepository(unittest.TestCase):
    """Build, run and test are WebKit's: each refuses a workspace whose origin is another repository's, and queues nothing."""

    def setUp(self):
        self.w = world(here="lin")
        self.w.workspace("x", origin="https://github.com/justinmichaud/jspi-tests.git")

    def test_each_is_refused_in_one_line_that_names_wk_enter_and_nothing_is_queued_or_asked_of_the_tasks(self):
        for words in (["build", "x", "jsc-release"], ["build", "x"], ["build", "x", "--kill"], ["run", "x", "--", "-e", "1"], ["test", "x", "--detach"]):
            r = self.w.wk(*words)
            # `wk run`'s one call before it is K22's lockout, which reads the task queue for a benchmark that owns the machine.
            self.assertEqual((r.code, r.effects, [c for c in r.calls if "pueue" not in c]), (1, [], []), words)
            self.assertEqual(r.err, "error: x is a workspace of https://github.com/justinmichaud/jspi-tests.git, and `wk %s` is for WebKit's "
                                    "alone: `wk enter x -- <command>` runs that repository's own commands in it\n" % words[0], words)
        self.assertEqual(self.w.pueue["lin"].tasks, {})

    def test_it_is_refused_so_whether_its_container_runs_or_not_and_force_crosses_nothing(self):
        self.w.made.clear()
        r = self.w.wk("build", "x", "jsc-release", "--force")
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertIn("is for WebKit's alone", r.err)

    def test_a_checkout_with_no_origin_is_refused_too(self):
        self.w.machines["lin"].files["/home/u/wk/ws/x/src/.git/config"] = "[core]\n\tbare = false\n"
        self.assertIn("error: x is a workspace of no repository git names an origin for, and `wk test` is for WebKit's alone", self.w.wk("test", "x").err)

    def test_webkits_own_origin_in_any_case_with_git_or_without_is_webkits(self):
        for origin, owned in (("https://github.com/WebKit/WebKit.git", True), ("https://github.com/webkit/webkit", True),
                              ("https://github.com/WebKit/WebKit.git/", True), ("https://github.com/justinmichaud/WebKit.git", False),
                              ("https://example.org/WebKit/WebKit.git", False), ("", False), (None, False)):
            self.assertEqual(webkit.owns(origin), owned, origin)

"""`wk bench`: before it queues (K2), the suite, the preset, the guards read, a bad or unread one refused unless forced,
an agent's force refused; and its task, wk re-entered in it, which runs upstream's commands between two readings of the
guards and keeps what they wrote."""

import dataclasses
import json
import os
import pwd
import shutil
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from tests import REAL_PATH
from tests.provision import CLAMSHELL, DISPLAY, LID, THERMAL, mac, mac_top, provisioned, server
from tests.world import CONFS, World
from wk import webkit
from wk.bench import guards, hooks as bench_hooks, suites
from wk.core.conf import parse
from wk.core.machine import Result
from wk.core.vars import VARS

JSC = {"mac": "/home/u/wk/ws/x/build/cmake-mac/Release-pgo/jsc", "lin": "/home/u/wk/ws/x/build/JSCOnly/Release-pgo/bin/jsc"}
BUILT = {"mac": "/home/u/wk/ws/x/build/cmake-mac/Release-pgo/wk-built", "lin": "/home/u/wk/ws/x/build/JSCOnly/Release-pgo/wk-built"}
HEAD, OLD = "c0ffee" * 6 + "abcd", "decade" * 6 + "1234"
ADD = "[mac] task add x:bench:js3: /home/u/wk/bin/wk bench x js3 --preset jsc-release-pgo --rounds 6%s"
REFUSED = ("error: mac is not as a benchmark needs it:\n    lid: closed, with no display attached: a benchmark run is void\n        fix: attach a display to mac, or open its lid, at it\n"
           "    --force crosses this\n")


# micro as it was before 2026-12-22, guarded and of the PGO preset: the task's guard machinery (the waits, the fixes, a
# void leg run again) is tested on its one leg. micro itself reads the products alone (TestMicroReadsTheProductsAlone).
GUARDED_MICRO = tuple(dataclasses.replace(s, guarded=True, preset="jsc-release-pgo") if s.name == "micro" else s for s in suites.SUITES)


class Bench(unittest.TestCase):
    here = "mac"
    suites = GUARDED_MICRO

    def setUp(self):
        patched = mock.patch.object(suites, "SUITES", self.suites)
        patched.start()
        self.addCleanup(patched.stop)
        self.w = World(here=self.here)
        self.m = self.w.machines[self.here]
        server(self.m)
        provisioned(self.m)
        if self.here == "mac":
            mac(self.m)
        self.w.workspace("x", on=self.here)
        self.m.files[JSC[self.here]] = ""
        self.m.files[BUILT[self.here]] = "%s jsc-release-pgo %s\n" % (HEAD, webkit.patches(webkit.resolve("jsc-release-pgo", "linux")))
        self.m.on(("git", "-C", "/home/u/wk/ws/x/src", "rev-parse", "HEAD"), HEAD + "\n")

    def bench(self, *words, **how):
        r = self.w.wk(*words, **how)
        self.assertEqual((r.effects, self.w.tasks(self.here).status()), ([], []))
        return r


class TestNoBenchmarkOnASharedMachine(unittest.TestCase):
    """The person, 2026-12-04: "Ab tasks won't happen on shared boxes"."""

    def test_it_is_refused_before_any_guard_is_read_or_task_queued_and_forcing_does_not_cross_it(self):
        w = World(confs=dict(CONFS, lin="kind=linux\ngateway=gate.example:6789"), here="lin")
        m = w.machines["lin"]
        server(m)
        provisioned(m)
        w.workspace("x", on="lin")
        before = len(m.calls)
        for force in ((), ("--force",)):
            r = w.wk("bench", "x", "micro", *force)
            self.assertEqual((r.code, r.effects, w.tasks("lin").status()), (1, [], []))
            self.assertEqual(r.err, "error: lin is a shared machine (its conf names a gateway), and no benchmark runs on one: its "
                                    "other users' work is the benchmark's noise\n    a server of wk's own runs it\n")
        self.assertEqual(m.calls[before:], [])

    def test_doctor_has_no_benchmark_row_there_and_the_setup_gives_it_no_jetstream(self):
        w = World(confs=dict(CONFS, lin="kind=linux\ngateway=gate.example:6789"))
        shared, own = w.confs["lin"], parse("moose", "kind=linux")
        self.assertEqual((bench_hooks.doctor(w.inv("lin"), shared, None), bench_hooks.pins(w.inv("lin"), shared)), ([], []))
        self.assertEqual(bench_hooks.pins(w.inv("lin"), own), [suites.pinned("jetstream3"), suites.pinned("speedometer3")])


class TestTheGuardsBeforeQueuing(Bench):
    def test_a_closed_lid_refuses_naming_it_and_its_remedy_and_queues_nothing(self):
        self.m.on(LID, CLAMSHELL % "Yes")
        r = self.bench("bench", "x", "js3")
        self.assertEqual((r.code, r.err), (1, REFUSED))

    def test_a_guard_wk_puts_right_itself_is_no_refusal_and_it_says_wk_sets_it_at_the_start(self):
        self.m.on(tuple(guards.DISPLAY), DISPLAY % (0.5, 0))
        r = self.bench("--dry-run", "bench", "x", "js3")
        self.assertEqual((r.code, r.plan), (0, [ADD % ""]))
        self.assertIn("the display: the brightness is 0.5000, not 0.0; wk sets it at the start\n", r.err)
        self.assertNotIn("forced", r.err)
        # Unread, it is refused as any guard.
        self.m.on(tuple(guards.DISPLAY), "?\n")
        self.assertEqual(self.bench("--dry-run", "bench", "x", "js3").code, 1)

    def test_forced_it_says_what_it_was_forced_past_and_a_dry_run_says_what_it_would_queue(self):
        self.m.on(LID, CLAMSHELL % "Yes")
        r = self.bench("--dry-run", "bench", "x", "js3", "--force")
        self.assertEqual(r.code, 0)
        forced = "mac is not as a benchmark needs it:\n    lid: closed, with no display attached: a benchmark run is void\n        fix: attach a display to mac, or open its lid, at it\n"
        self.assertEqual(r.err, "warning: forced past: " + forced + "==> x:bench:js3: JetStream 3 in jsc, the shell of jsc-release-pgo, 6 rounds\n"
                         "would: %s\nwarning: this command was forced past: " % ADD % " --force" + forced)
        self.assertEqual(r.plan, [ADD % " --force"])

    def test_screen_recording_which_the_panels_images_need_refuses_every_suite_a_browsers_and_the_shells(self):
        self.m.on(tuple(guards.SCREEN), "0\n")
        self.m.files[PORT % "x"] = ""
        self.m.files["/home/u/wk/ws/x/build/Release-pgo/wk-built"] = "%s mac-release-pgo %s\n" % (HEAD, webkit.patches(webkit.resolve("jsc-release-pgo", "linux")))
        for suite in ("sp3", "js3"):
            r = self.bench("bench", "x", suite)
            self.assertEqual(r.code, 1)
            self.assertIn("    screen capture: pueued may not record the screen, and the panels guard reads windows' images\n"
                          "        fix: at the screen of mac, answer the panel pueued raises during `wk machine setup mac`", r.err)
            self.assertEqual(self.w.tasks("mac").reads, [tuple(guards.SCREEN), tuple(guards.ACCESSIBILITY), tuple(guards.PANELS), tuple(guards.PANELS)])
            self.w.tasks("mac").reads.clear()

    def test_a_panel_on_screen_is_dismissed_at_the_start_for_every_suite_and_the_accessibility_it_needs_refuses(self):
        self.m.on(tuple(guards.PANELS), "panel\tNotification Center\tNotification Center\nread 7\n")
        self.m.files[PORT % "x"] = ""
        self.m.files["/home/u/wk/ws/x/build/Release-pgo/wk-built"] = "%s mac-release-pgo %s\n" % (HEAD, webkit.patches(webkit.resolve("jsc-release-pgo", "linux")))
        for suite in ("sp3", "js3"):
            r = self.bench("--dry-run", "bench", "x", suite)
            self.assertEqual(r.code, 0, r.err)
            self.assertIn("==> the panels: on screen: Notification Center's 'Notification Center'; wk sets it at the start\n", r.err)
        self.m.on(tuple(guards.ACCESSIBILITY), "0\n")
        r = self.bench("bench", "x", "js3")
        self.assertEqual(r.code, 1)
        self.assertIn("    accessibility: pueued may not use the Accessibility API, and wk dismisses notifications through it\n"
                      "        fix: at the screen of mac, answer the panel pueued raises during `wk machine setup mac`", r.err)

    def test_an_agents_force_is_refused_before_anything_is_read_and_the_persons_is_not(self):
        self.m.on(LID, CLAMSHELL % "Yes")
        r = self.bench("--dry-run", "bench", "x", "js3", "--force", env={"WK_AGENT": "claude"})
        self.assertEqual((r.code, r.err), (4, "error: this is the session of an agent (claude), and forcing a benchmark's guards is the person's: "
                                              "nothing is queued\n    say which guard refuses it, and its remedy, to the person\n"))
        self.assertNotIn(LID, [c.argv for c in self.m.calls])
        self.assertEqual(self.bench("bench", "x", "js3", env={"WK_AGENT": "claude"}).err, REFUSED)
        self.assertEqual(self.bench("--dry-run", "bench", "x", "js3", "--force").code, 0)

    def test_an_agents_force_typed_on_another_machine_is_refused_there_as_its_session_travels_on_wks_line(self):
        self.m.on(LID, CLAMSHELL % "Yes")
        for words in (("--dry-run", "bench", "x", "js3", "--force", "--on", "mac"), ("--on", "mac", "--", "wk", "--dry-run", "bench", "x", "js3", "--force")):
            r = self.w.wk(*words, on="desk", env={"WK_AGENT": "claude"})
            self.assertEqual((r.code, self.w.tasks("mac").status()), (4, []), words)
            self.assertEqual([c.env for c in self.m.calls if c.argv[0] == "wk"][-1], {"WK_AGENT": "claude"})
            self.assertNotIn(LID, [c.argv for c in self.m.calls])
        r = self.w.wk("--dry-run", "bench", "x", "js3", "--force", "--on", "mac", on="desk")
        self.assertEqual((r.code, [c.env for c in self.m.calls if c.argv[0] == "wk"][-1]), (0, None))

    def test_a_guard_that_could_not_be_read_refuses_too(self):
        self.m.on(tuple(guards.THERMAL), Result(1, "", "sudo: a password is required\n"))
        r = self.bench("bench", "x", "js3")
        self.assertEqual((r.code, r.err), (1, "error: mac is not as a benchmark needs it:\n    thermal: not read, sudo: a password is required\n"
                                              "        fix: `wk doctor` on mac shows the reading\n    --force crosses this\n"))

    def test_every_guard_that_refuses_is_named_and_one_only_time_ends_is_waited_for(self):
        self.m.on(tuple(guards.THERMAL), THERMAL % "Heavy")
        del self.m.files[JSC["mac"]]
        tasks = self.w.tasks("mac")
        tasks.finish(tasks.add(["true"], "x:build:jsc-release-pgo", group="build"))
        self.w.clock.sleep(120)
        r = self.w.wk("bench", "x", "js3")
        self.assertEqual((r.code, r.err), (1, "==> the task waits for the rest: 2 min since x:build:jsc-release-pgo ended, and a benchmark rests 8 min after a jsc build\n"
                                              "error: mac is not as a benchmark needs it:\n    thermal: the pressure is Heavy\n        fix: let mac cool until the pressure is Nominal\n"
                                              "    products: x has no %s\n        fix: wk build x jsc-release-pgo\n    --force crosses this\n" % JSC["mac"]))

    def test_a_busy_process_is_waited_for_not_refused_during_a_build_or_not(self):
        # tolken, 2026-12-11 (extra-tooling-issues.md 15): launchd's spike of a second refused a collection on an idle Mac.
        self.m.on(tuple(guards.MAC_TOP), mac_top(88.0))
        r = self.w.wk("bench", "x", "js3", "--detach")
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("==> the task waits for the cpu: sysmond takes 88% of a core\n", r.err)
        self.w.tasks("mac").finish(0)
        self.w.tasks("mac").add(["true"], "y:build:mac-release-pgo", group="build")
        r = self.w.wk("bench", "x", "js3", "--detach")
        self.assertEqual(r.code, 0)
        self.assertIn("==> the task waits for the cpu: sysmond takes 88% of a core, while y:build:mac-release-pgo runs\n", r.err)
        self.assertEqual([t.label for t in self.w.tasks("mac").status()][-2:], ["y:build:mac-release-pgo", "x:bench:js3"])

    def test_typed_during_a_build_a_pressure_above_nominal_is_waited_for_and_the_bench_queues(self):
        self.m.on(tuple(guards.THERMAL), THERMAL % "Heavy")
        self.w.tasks("mac").add(["true"], "aa-tolken-a:build:jsc-release-pgo:gen", group="build")
        r = self.w.wk("bench", "x", "js3", "--detach")
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("==> the task waits for the thermal: the pressure is Heavy, while aa-tolken-a:build:jsc-release-pgo:gen runs\n", r.err)
        self.assertEqual([t.label for t in self.w.tasks("mac").status()], ["aa-tolken-a:build:jsc-release-pgo:gen", "x:bench:js3"])

    def test_past_the_guards_it_queues_itself_in_the_one_group_of_builds_and_tests_and_detached_says_how_to_learn_the_outcome(self):
        r = self.w.wk("bench", "x", "js3", "--rounds", "3", "--detach")
        self.assertEqual((r.code, r.effects), (0, ["[mac] task add x:bench:js3: /home/u/wk/bin/wk bench x js3 --preset jsc-release-pgo --rounds 3"]))
        self.assertEqual(r.err.splitlines()[-1], "==> task 0 is queued: `wk status x --wait` is its outcome, `wk bench x --last` its summary")
        self.assertEqual([(t.label, t.group) for t in self.w.tasks("mac").status()], [("x:bench:js3", "build")])

    def test_followed_its_outcome_is_the_tasks(self):
        tasks = self.w.tasks("mac")
        self.w.clock.after(1, lambda: tasks.finish(0, 1, "NOT MEASURED: both runs were void\n"))
        r = self.w.wk("bench", "x", "js3")
        self.assertEqual((r.code, r.err.split("error: ")[1]),
                         (1, "x:bench:js3 failed (exit 1) (`wk bench x --last` has its summary); the last 1 lines of its log, "
                             "/home/u/wk/pueue/task_logs/0.log:\n    | NOT MEASURED: both runs were void\n"))
        self.w.clock.after(1, lambda: tasks.finish(1, 0))
        self.assertEqual(self.w.wk("bench", "x", "js3").code, 0)

    def test_names_go_to_micro_and_jetstream_alone_and_rounds_are_a_number(self):
        r = self.w.wk("--dry-run", "bench", "x", "micro", "--", "a-b", "c")
        self.assertEqual(r.plan, ["[mac] task add x:bench:micro: /home/u/wk/bin/wk bench x micro --preset jsc-release-pgo --rounds 6 -- a-b c"])
        r = self.w.wk("--dry-run", "bench", "x", "js3", "--", "Box2D", "richards")
        self.assertEqual(r.plan, ["[mac] task add x:bench:js3: /home/u/wk/bin/wk bench x js3 --preset jsc-release-pgo --rounds 6 -- Box2D richards"])
        self.assertEqual(self.bench("bench", "x", "sp3", "--", "a").err, "error: sp3 takes no names after `--`\n")
        self.assertEqual(self.bench("bench", "x", "js3", "--rounds", "0").err, "error: --rounds takes a number of runs, at least 1: 0 is not one\n")
        self.assertEqual(self.bench("bench", "x").err, "error: which suite? `wk bench x <suite>`, or `wk bench x --last`\n")


class TestTheProductsGuard(Bench):
    def test_a_build_of_the_preset_queued_ahead_is_waited_for_so_a_chain_of_builds_and_benches_queues_at_once(self):
        self.m.files.pop(JSC["mac"])
        self.w.tasks("mac").add(["wk"], "x:build:jsc-release-pgo", group="build")
        r = self.w.wk("--dry-run", "bench", "x", "js3")
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("==> the task waits for the products: x:build:jsc-release-pgo is running, and the task is queued after it\n", r.err)
        # Queued after the build's task (pueue's --after: K21b-8, one path with a board's), which fails it if the build fails.
        self.assertEqual(r.plan, ["[mac] task add x:bench:js3 after 0: /home/u/wk/bin/wk bench x js3 --preset jsc-release-pgo --rounds 6"])

    def products(self):
        r = self.bench("bench", "x", "js3")
        self.assertEqual(r.code, 1)
        return r.err

    def test_products_of_another_commit_than_the_checkouts_or_of_none_recorded_refuse_and_a_build_is_the_remedy(self):
        self.assertEqual(self.w.wk("--dry-run", "bench", "x", "js3").code, 0)
        self.m.files[BUILT["mac"]] = "%s jsc-release-pgo %s\n" % (OLD, webkit.patches(webkit.resolve("jsc-release-pgo", "linux")))
        self.assertEqual(self.products(), "error: mac is not as a benchmark needs it:\n    products: %s is of decadedecade, and x is at c0ffeec0ffee\n"
                                          "        fix: wk build x jsc-release-pgo\n    --force crosses this\n" % JSC["mac"])
        # wk's patches are part of what was built: a build of the commit without them, or with other versions, is not this one.
        for was, said in (("", "none"), ("0001-x.patch:" + "0" * 64, "0001-x.patch:" + "0" * 64)):
            self.m.files[BUILT["mac"]] = "%s jsc-release-pgo %s\n" % (HEAD, was)
            self.assertIn("    products: %s was built with wk's patches as they were (%s), not as they are\n        fix: wk build x jsc-release-pgo\n"
                          % (JSC["mac"], said), self.products())
        del self.m.files[BUILT["mac"]]
        self.assertIn("    products: %s records no commit it was built of\n        fix: wk build x jsc-release-pgo\n" % JSC["mac"], self.products())
        self.m.on(("git", "-C", "/home/u/wk/ws/x/src", "rev-parse", "HEAD"), Result(128, "", "fatal: not a git repository\n"))
        self.assertIn("    products: not read, fatal: not a git repository\n", self.products())


class TestTheSuites(Bench):
    def test_a_suite_is_a_row_of_the_table_and_its_preset_of_its_kind(self):
        for words, said in ((("nope",), "no suite named nope: the suites are js3, js2, micro, sp2, sp3, motionmark"),
                            (("js3", "--preset", "mac-release-pgo"), "js3 measures a jsc preset, and mac-release-pgo is not one"),
                            (("sp3", "--preset", "jsc-release-pgo"), "sp3 measures a port's preset, and jsc-release-pgo is not one")):
            self.assertEqual(self.bench("bench", "x", *words).err, "error: %s\n" % said)
        self.assertIn("  js3         JetStream 3 in jsc, the shell; on linux, mac and board, jsc-release-pgo by default\n",
                      self.w.wk("bench", "--help").out)


class TestOnLinux(Bench):
    here = "lin"

    def test_a_linux_server_reads_its_own_guards_and_its_jsc_under_bin(self):
        r = self.bench("--dry-run", "bench", "x", "js3")
        self.assertEqual((r.code, r.plan), (0, ["[lin] task add x:bench:js3: /home/u/wk/bin/wk bench x js3 --preset jsc-release-pgo --rounds 6"]))
        self.assertEqual(self.bench("bench", "x", "sp3").err, "error: sp3 runs on a Mac server or a bench board, and lin is a Linux server\n")


RUN = "/home/u/wk/ws/x/build/bench"
JS3 = "/home/u/wk/cache/jetstream3-" + VARS["wk_jetstream3"]["commit"]
REPORT = "Benchmark report for Microbenchmarks on mac (MacBookAir).\n\n   A   B\n\na-b   10.0+-0.1 ^ 9.0+-0.1 ^ definitely 1.1111x faster\n"
SCORE = "Running...\nOverall Score                                  %s pts\nOverall Wall-Time   1.00 ms\n"
COMPARED = "a mean = 100.00000\nb mean = 101.00000\npValue = 0.2000000000\n(Bigger means are better.)\n1.010 times better\nResults ARE NOT significant\n"
TASK = {"PUEUE_GROUP": "build"}     # what pueue gives a task of wk's group
MAC_JSC = "/home/u/wk/ws/x/build/cmake-mac/Release-pgo"


class Task(Bench):
    """`wk bench` re-entered in its task. Each upstream command is answered by `upstream(cwd, argv)`, which returns what it
    prints, or (exit code, what it prints), and may write files as the real one would; cwd is None for one run on the
    server itself."""

    def upstream(self, answer):
        self.ran = []

        def step(call):
            argv = list(call.argv)
            if argv[:2] == ["sh", "-c"]:
                cwd, out, cmd = None, argv[3], argv[4:]
            elif argv[3:5] == ["sh", "-c"]:
                cwd, out, cmd = argv[2], argv[6], argv[7:]
            else:
                return None
            self.ran.append((cwd, cmd))
            said = answer(cwd, cmd)
            rc, text = said if isinstance(said, tuple) else (0, said)
            self.m.files[out] = text
            return Result(rc, text)     # through tee: to the file, and streamed
        self.m.on(("fake-exec",), step)
        self.m.on(("sh", "-c"), step)

    def micro(self, cwd, argv):
        self.m.files[argv[argv.index("--output-name") + 1] + "_report.txt"] = REPORT
        return "Running...\n"

    def task(self, *words, **how):
        return self.w.wk("bench", "x", *words, env=dict(TASK, **how.pop("env", {})), **how)

    def summary(self, n=1, suite="micro"):
        return self.m.files["%s/%d-%s/summary.txt" % (RUN, n, suite)]


class TestTheTask(Task):
    def test_micro_is_run_jsc_benchmarks_whose_report_is_the_summary_and_the_run_keeps_its_log_readings_and_outputs(self):
        self.upstream(self.micro)
        r = self.task("micro", "--preset", "jsc-release-pgo", "--rounds", "3", "--", "a-b", "c")
        self.assertEqual(r.code, 0, r.out)
        self.assertEqual(self.ran, [("/home/u/wk/ws/x/src", ["Tools/Scripts/run-jsc-benchmarks", "--outer", "3", "--microbenchmarks", "--output-name",
                                                             RUN + "/1-micro/micro/micro", "--benchmarks", r"^Microbenchmarks/(a\-b|c)$",
                                                             "A:" + MAC_JSC + "/jsc"])])
        summary = ("x:bench:micro, JSTests/microbenchmarks through run-jsc-benchmarks, of jsc-release-pgo at c0ffeec0ffee on mac, 3 rounds: a-b c\n"
                   "%sdirectory: %s/1-micro\n" % (REPORT, RUN))
        self.assertEqual(self.summary(), summary)
        self.assertTrue(r.out.endswith(summary), r.out)
        self.assertIn("results in %s/1-micro\nsets the panels: dismissed 0\nsets the windows: hidden 0\nsets the display: kept\nlegs: micro\nleg micro\nRunning...\n" % RUN, r.out)
        self.assertEqual(self.m.files[RUN + "/1-micro/log"], r.out)
        self.assertEqual(self.m.files[RUN + "/1-micro/micro/out"], "Running...\n")
        readings = json.loads(self.m.files[RUN + "/1-micro/guards.json"])
        self.assertEqual((list(readings), readings["start"]["lid"], readings["micro"]["thermal"]),
                         (["fixed", "start", "micro"], ["ok", "open"], ["ok", "Nominal"]))
        # It pauses nothing: pueue runs it alone in the group of builds and tests.
        self.assertEqual([e for e in r.effects if e.startswith("[mac] task ")], [])
        self.assertEqual(self.task("micro", "--rounds", "1").code, 0)
        self.assertIn("directory: %s/2-micro\n" % RUN, self.summary(2))
        r = self.w.wk("bench", "x", "--last")
        self.assertEqual((r.code, r.out), (0, self.summary(2)))

    def test_js3_alone_is_its_runner_run_rounds_times_from_the_pinned_jetstream_and_each_runs_score_line_is_the_result(self):
        self.upstream(lambda cwd, argv: SCORE % (100 + len(self.ran)))
        r = self.task("js3", "--rounds", "2")
        self.assertEqual(r.code, 0, r.out)
        self.assertEqual(self.ran, [(JS3, ["env", "DYLD_FRAMEWORK_PATH=" + MAC_JSC, MAC_JSC + "/jsc", "--validateOptions=1", "cli.js"])] * 2)
        self.assertEqual(self.summary(suite="js3").splitlines()[1:3], ["1-A: Overall Score                                  101 pts",
                                                                       "2-A: Overall Score                                  102 pts"])
        self.assertEqual(self.m.files[RUN + "/1-js3/2-A/out"], SCORE % 102)

    def test_a_leg_that_ends_under_a_bad_guard_is_void_moved_aside_and_run_once_more_and_a_second_void_leg_is_no_result(self):
        def closing(runs):
            """Each of the runs `runs` closes the lid, which the next reading alone sees closed."""
            def answer(cwd, argv):
                if len(self.ran) in runs:
                    read = []
                    self.m.on(LID, lambda call: read.append(call) or CLAMSHELL % ("Yes" if len(read) == 1 else "No"))
                return self.micro(cwd, argv)
            return answer
        self.upstream(closing({1}))
        r = self.task("micro", "--rounds", "1")
        self.assertEqual(r.code, 0, r.out)
        void = "VOID: leg micro (%s/1-micro/micro), at its end: lid: closed, with no display attached: a benchmark run is void" % RUN
        self.assertIn(void + "; it is run again\nsets the panels: dismissed 0\nsets the windows: hidden 0\nsets the display: kept\nleg micro\n", r.out)
        self.assertEqual(self.summary().splitlines()[1:3], [void, REPORT.splitlines()[0]])
        self.assertEqual(len(self.ran), 2)
        self.assertIn("[mac] mv %s/1-micro/micro %s/1-micro/void-micro" % (RUN, RUN), r.effects)
        self.assertEqual(list(json.loads(self.m.files[RUN + "/1-micro/guards.json"])), ["fixed", "start", "micro void", "micro fixed", "micro"])
        self.upstream(closing({1, 2}))
        r = self.task("micro", "--rounds", "1")
        self.assertEqual(r.code, 1, r.out)
        lines = self.summary(2).splitlines()
        self.assertEqual([line.split(" (")[0] for line in lines[1:3]], ["VOID: leg micro", "VOID: leg micro"])
        self.assertEqual(lines[3], "NOT MEASURED: 2 legs were void, more than the run's 1 rounds, and a void leg's numbers are never the result")
        self.assertNotIn("definitely", self.summary(2))
        # As many void legs as rounds are run again (tolken, 2026-12-11: a 36-round run ended at its 17th leg on two).
        self.upstream(closing({1, 2}))
        r = self.task("micro", "--rounds", "2")
        self.assertEqual((r.code, len(self.ran)), (0, 3), r.out)
        lines = self.summary(3).splitlines()
        self.assertEqual(([line.split(" (")[0] for line in lines[1:3]], lines[3]), (["VOID: leg micro", "VOID: leg micro"], REPORT.splitlines()[0]))

    def test_a_process_busy_over_the_whole_leg_voids_it_and_a_spike_at_its_end_does_not(self):
        # tolken, 2026-12-11 (extra-tooling-issues.md 13, 14): sandboxd at 91% as the browser exited voided a leg; an
        # agent's polling at 11% throughout spoiled another and was what should void it.
        def busy(cwd, argv):
            self.w.clock.sleep(100)
            if len(self.ran) == 1:
                self.m.on(tuple(guards.PS), "  PID      TIME COMM\n    1   1:02.03 /sbin/launchd\n  671   0:40.00 /usr/libexec/sysmond\n")
            else:
                self.m.on(tuple(guards.PS), "  PID      TIME COMM\n    1   1:02.03 /sbin/launchd\n  671   0:11.00 /usr/libexec/sysmond\n")
            self.m.on(tuple(guards.MAC_TOP), mac_top(91.0))     # the second after the leg: a spike, which is not read
            return self.micro(cwd, argv)
        self.upstream(busy)
        r = self.task("micro", "--rounds", "1")
        self.assertEqual(r.code, 0, r.out)
        self.assertIn("VOID: leg micro (%s/1-micro/micro), at its end: cpu: sysmond took 30%% of a core over the leg; it is run again\n" % RUN, r.out)
        self.assertEqual(len(self.ran), 2)
        self.assertEqual(json.loads(self.m.files[RUN + "/1-micro/guards.json"])["micro"]["cpu"], ["ok", "no process above 10% of a core over the leg (100 s)"])

    def test_a_bad_guard_at_its_start_runs_nothing_and_forced_it_runs_and_says_so_at_the_top(self):
        self.m.on(LID, CLAMSHELL % "Yes")
        self.upstream(self.micro)
        r = self.task("micro", "--rounds", "1")
        self.assertEqual((r.code, self.ran), (1, []))
        self.assertEqual(self.summary().splitlines()[1], "NOT RUN: at its start, lid: closed, with no display attached: a benchmark run is void")
        r = self.task("micro", "--rounds", "1", "--force")
        self.assertEqual((r.code, len(self.ran)), (0, 1))
        self.assertEqual(self.summary(2).splitlines()[1:3], ["FORCED past: lid: closed, with no display attached: a benchmark run is void", REPORT.splitlines()[0]])

    def test_the_display_is_set_back_at_each_runs_start_before_the_guards_are_read_and_the_log_and_readings_keep_it(self):
        pin = VARS["wk_display_brightness"]
        fix = ("/usr/bin/python3", "-I", guards.BRIGHTNESS, str(pin))
        self.m.on(tuple(guards.DISPLAY), DISPLAY % (0.5, 1))
        self.m.on(fix, lambda call: self.m.on(tuple(guards.DISPLAY), DISPLAY % (pin, 0)) or "set\n")
        self.upstream(self.micro)
        r = self.task("micro", "--rounds", "1")
        self.assertEqual(r.code, 0, r.out)
        self.assertIn("sets the display: set\n", r.out)
        self.assertTrue(os.path.isfile(guards.BRIGHTNESS), guards.BRIGHTNESS)
        self.assertEqual([c.argv for c in self.m.calls].count(fix), 1)
        readings = json.loads(self.m.files[RUN + "/1-micro/guards.json"])
        self.assertEqual((readings["fixed"], readings["start"]["display"][0]), ({"panels": "dismissed 0", "windows": "hidden 0", "display": "set"}, "ok"))
        # A fix that fails leaves the guard bad, and the run is not run.
        self.m.on(tuple(guards.DISPLAY), DISPLAY % (0.5, 0))
        self.m.on(fix, Result(1, "", "display 1 was set to %s, and reads 0.5000\n" % pin))
        r = self.task("micro", "--rounds", "1")
        self.assertEqual(r.code, 1, r.out)
        self.assertIn("sets the display: failed: display 1 was set to %s, and reads 0.5000\n" % pin, r.out)
        self.assertEqual(self.summary(2).splitlines()[1], "NOT RUN: at its start, display: the brightness is 0.5000, not %s" % pin)

    def test_the_load_is_read_again_until_it_falls_and_then_the_rest_is_slept_once_to_its_end(self):
        tasks = self.w.tasks("mac")
        tasks.finish(tasks.add(["true"], "y:build:jsc-release-pgo", group="build"))
        self.w.clock.sleep(120)
        self.m.on(("sysctl", "-n", "vm.loadavg"), "{ 7.50 3.10 2.00 }\n")
        self.w.clock.after(90, lambda: self.m.on(("sysctl", "-n", "vm.loadavg"), "{ 1.50 3.10 2.00 }\n"))
        self.upstream(self.micro)
        start = self.w.clock.now()
        r = self.task("micro", "--rounds", "1")
        self.assertEqual(r.code, 0, r.out)
        self.assertEqual(r.out.count("waits for the load: 7.50, and at rest it is below 4.0\n"), 2)
        self.assertIn("sleeps 4 min for the rest: 4 min since y:build:jsc-release-pgo ended, and a benchmark rests 8 min after a jsc build\n", r.out)
        self.assertEqual(self.w.clock.now() - start, 2 * 60 + 4 * 60)

    def test_another_task_that_ran_beside_it_voids_the_run(self):
        tasks = self.w.tasks("mac")

        def beside(cwd, argv):
            if len(self.ran) == 1:
                id = tasks.add(["true"], "y:test:x", group="nightly")
                self.w.clock.after(30, lambda: tasks.finish(id))
            return self.micro(cwd, argv)
        self.upstream(beside)
        r = self.task("micro", "--rounds", "1")
        self.assertEqual(r.code, 0, r.out)
        self.assertIn("VOID: leg micro (%s/1-micro/micro), at its end: other tasks: y:test:x running" % RUN, self.summary())

    def test_an_upstream_command_that_fails_ends_the_run_with_the_end_of_its_output_and_its_path(self):
        self.upstream(lambda cwd, argv: (1, "Running...\nFAILED: #<RuntimeError: no jsc>\n"))
        r = self.task("micro", "--rounds", "1")
        self.assertEqual(r.code, 1)
        self.assertEqual(self.summary().splitlines()[1:5], [
            "FAILED: Tools/Scripts/run-jsc-benchmarks exited 1; the last 2 lines of its log, %s/1-micro/micro/out:" % RUN,
            "    | Running...", "    | FAILED: #<RuntimeError: no jsc>", "directory: %s/1-micro" % RUN])
        self.assertIn("FAILED: #<RuntimeError: no jsc>\n", self.m.files[RUN + "/1-micro/log"])

    def test_last_with_no_run_or_no_summary_yet_says_so(self):
        self.assertEqual(self.w.wk("bench", "x", "--last").err, "error: x has no benchmark run: `wk bench x <suite>` makes one\n")
        self.m.files[RUN + "/1-js3/log"] = "x\n"
        self.assertEqual(self.w.wk("bench", "x", "--last").out, "no summary yet: the run has not ended, or ended before it wrote one "
                                                                "(its log is %s/1-js3/log)\ndirectory: %s/1-js3\n" % (RUN, RUN))


class TestTheTaskOnLinux(Task):
    here = "lin"

    def test_micro_runs_in_the_workspaces_container_its_jsc_given_the_products_libraries(self):
        self.upstream(self.micro)
        self.assertEqual(self.task("micro", "--rounds", "1").code, 0)
        built = "/home/u/wk/ws/x/build/JSCOnly/Release-pgo"
        self.assertEqual(self.ran[0][1][-1], "A:LD_LIBRARY_PATH=%s/lib:%s/bin/jsc" % (built, built))
        self.assertEqual([c.argv[1:3] for c in self.m.calls if c.argv[0] == "fake-exec"][-1], ("x", "/home/u/wk/ws/x/src"))


class TestMicroReadsTheProductsAlone(Task):
    """micro on a server, as it is (suites.guarded): of jsc-release by default, no guard read but the products, before
    queuing or in its task, no wait, no fix (the person, 2026-12-22: "microbenchmark runs on tolken should work without
    any special checks")."""
    suites = suites.SUITES

    def setUp(self):
        super().setUp()
        self.m.files["/home/u/wk/ws/x/build/cmake-mac/Release/jsc"] = ""
        self.m.files["/home/u/wk/ws/x/build/cmake-mac/Release/wk-built"] = "%s jsc-release %s\n" % (HEAD, webkit.patches(webkit.resolve("jsc-release", "mac")))
        # The machine as no other suite would run on it: the lid closed with no display, a panel on screen, the screen
        # unrecordable, a build that ended a second ago, another task's load.
        self.m.on(LID, CLAMSHELL % "Yes")
        self.m.on(tuple(guards.SCREEN), "0\n")
        self.m.on(tuple(guards.THERMAL), THERMAL % "Heavy")
        self.m.on(("sysctl", "-n", "vm.loadavg"), "{ 9.0 9.0 9.0 }\n")

    def test_it_queues_of_jsc_release_reading_the_products_alone(self):
        before = len(self.m.calls)
        r = self.w.wk("--dry-run", "bench", "x", "micro", "--", "a-b")
        self.assertEqual((r.code, r.plan), (0, ["[mac] task add x:bench:micro: /home/u/wk/bin/wk bench x micro --preset jsc-release --rounds 6 -- a-b"]))
        read = [c.argv for c in self.m.calls[before:]]
        self.assertEqual([argv for argv in read if argv in (LID, tuple(guards.THERMAL), tuple(guards.DISPLAY))], [])
        self.assertEqual(self.w.tasks("mac").reads, [])
        # Unbuilt, it is refused as any suite: the products are what it measures.
        del self.m.files["/home/u/wk/ws/x/build/cmake-mac/Release/jsc"]
        r = self.bench("bench", "x", "micro")
        self.assertEqual(r.code, 1)
        self.assertIn("    products: x has no /home/u/wk/ws/x/build/cmake-mac/Release/jsc\n        fix: wk build x jsc-release\n", r.err)

    def test_its_task_runs_at_once_with_no_wait_and_no_fix_and_keeps_the_products_reading(self):
        self.upstream(self.micro)
        r = self.task("micro", "--rounds", "2", "--", "a-b")
        self.assertEqual(r.code, 0, r.out)
        self.assertEqual(self.ran, [("/home/u/wk/ws/x/src", ["Tools/Scripts/run-jsc-benchmarks", "--outer", "2", "--microbenchmarks", "--output-name",
                                                             RUN + "/1-micro/micro/micro", "--benchmarks", r"^Microbenchmarks/(a\-b)$",
                                                             "A:/home/u/wk/ws/x/build/cmake-mac/Release/jsc"])])
        self.assertIn("results in %s/1-micro\nreads the products alone: micro interleaves its arms itself (suites.guarded)\nlegs: micro\n" % RUN, r.out)
        self.assertNotIn("sets the", r.out)
        self.assertNotIn("waits", r.out)
        self.assertNotIn("sleeps", r.out)
        self.assertNotIn("restores", r.out)
        readings = json.loads(self.m.files[RUN + "/1-micro/guards.json"])
        self.assertEqual((readings["fixed"], list(readings["start"]), list(readings["micro"])), ({}, ["products"], ["products"]))
        self.assertEqual(self.summary().splitlines()[1:], REPORT.splitlines() + ["directory: %s/1-micro" % RUN])

    def test_on_a_bench_board_it_is_guarded_as_every_suite(self):
        board = SimpleNamespace(name="rpi5")
        self.assertEqual((suites.guarded(suites.get("micro", self.w.confs["mac"]), None), suites.guarded(suites.get("micro", self.w.confs["mac"]), board)),
                         (False, True))
        self.assertTrue(all(suites.guarded(s, None) for s in suites.SUITES if s.name != "micro"))


class TestBuildsQueueBehindABenchmark(Bench):
    def test_a_build_typed_while_a_benchmark_runs_is_queued_behind_it_in_the_same_group(self):
        self.m.on(("fake-exec",), "cores 10\ntotal_bytes 34359738368\n")
        self.w.tasks("mac").add(["wk"], "x:bench:js3", group="build")
        r = self.w.wk("build", "x", "jsc-release-pgo", "--detach")
        self.assertIn("==> mac runs x:bench:js3: this build is queued behind it\n", r.err)
        self.assertEqual([(t.label, t.group) for t in self.w.tasks("mac").status()], [("x:bench:js3", "build")] + [("x:build:jsc-release-pgo:" + phase, "build") for phase in ("gen", "collect", "use")])

    def test_a_benchmark_owns_the_machine_so_a_command_that_would_run_a_process_beside_it_is_refused_until_it_ends(self):
        """K22's lockout: enter, run, samply, ai, new, sync and doctor are refused naming the task; a build or a bench queues; status reads."""
        id = self.w.tasks("mac").add(["wk"], "x:bench:js3", group="build")
        owned = "error: a benchmark owns mac: x:bench:js3 runs (task %d), and `wk %s` would run beside it, in its numbers; `wk status --wait` is its end\n    --force crosses this\n"
        for words in (("enter", "x"), ("run", "x"), ("samply", "x"), ("doctor",), ("new", "z"), ("sync", "x")):
            r = self.w.wk(*words)
            self.assertEqual((r.code, r.err), (1, owned % (id, words[0])), words)
        self.assertEqual(self.w.wk("status").code, 2)      # busy: a status reads, it is not refused
        self.assertEqual(self.w.wk("--dry-run", "bench", "x", "js3").code, 0)
        self.w.tasks("mac").finish(id)
        self.assertNotIn("a benchmark owns", self.w.wk("--dry-run", "sync", "x").err)


class AB(Task):
    """An A/B: x against y, both built of the commit each checkout is at."""

    def setUp(self):
        super().setUp()
        self.w.workspace("y", on=self.here)
        self.m.files[JSC[self.here].replace("/x/", "/y/")] = ""
        self.m.files[BUILT[self.here].replace("/x/", "/y/")] = "%s jsc-release-pgo %s\n" % (OLD, webkit.patches(webkit.resolve("jsc-release-pgo", "linux")))
        self.m.on(("git", "-C", "/home/u/wk/ws/y/src", "rev-parse", "HEAD"), OLD + "\n")


class TestAnAB(AB):
    def test_both_arms_must_be_built_and_the_task_is_queued_with_the_other(self):
        r = self.w.wk("--dry-run", "bench", "x", "micro", "--against", "y", "--rounds", "3", "--", "a")
        self.assertEqual((r.code, r.plan), (0, ["[mac] task add x:bench:micro: /home/u/wk/bin/wk bench x micro --preset jsc-release-pgo --rounds 3 "
                                                "--against y -- a"]))
        self.assertIn("==> x:bench:micro: JSTests/microbenchmarks through run-jsc-benchmarks of jsc-release-pgo against y, 3 rounds\n", r.err)
        self.m.files[BUILT["mac"].replace("/x/", "/y/")] = "%s jsc-release-pgo %s\n" % (HEAD, webkit.patches(webkit.resolve("jsc-release-pgo", "linux")))
        r = self.bench("bench", "x", "micro", "--against", "y")
        self.assertEqual((r.code, r.err), (1, "error: mac is not as a benchmark needs it:\n    products: %s is of c0ffeec0ffee, and y is at "
                                              "decadedecade\n        fix: wk build y jsc-release-pgo\n    --force crosses this\n" % JSC["mac"].replace("/x/", "/y/")))
        self.assertEqual(self.bench("bench", "x", "micro", "--against", "z").err, "error: no workspace named z on mac: `wk ls` lists them, `wk new z` makes it\n")

    def test_micro_gives_both_jsc_to_one_run_jsc_benchmarks_and_its_report_is_the_result(self):
        self.upstream(self.micro)
        r = self.task("micro", "--rounds", "4", "--against", "y")
        self.assertEqual(r.code, 0, r.out)
        y = MAC_JSC.replace("/x/", "/y/")
        self.assertEqual(self.ran, [("/home/u/wk/ws/x/src", ["Tools/Scripts/run-jsc-benchmarks", "--outer", "4", "--microbenchmarks", "--output-name",
                                                             RUN + "/1-micro/micro/micro", "A:%s/jsc" % MAC_JSC, "B:%s/jsc" % y])])
        lines = self.summary().splitlines()
        self.assertEqual(lines[0], "x:bench:micro, JSTests/microbenchmarks through run-jsc-benchmarks, of jsc-release-pgo on mac: "
                                   "A x at c0ffeec0ffee, B y at decadedecade, 4 rounds")
        self.assertIn("a-b   10.0+-0.1 ^ 9.0+-0.1 ^ definitely 1.1111x faster", lines)

    def test_js3_alternates_the_arms_between_legs_a_b_then_b_a_each_dumping_its_json_and_compare_results_over_them_is_the_result(self):
        def answer(cwd, argv):
            if argv[0] == "python3":
                return COMPARED
            return "Starting\n\n\n%s\n\n\n" % json.dumps({"JetStream3.0": {"n": len(self.ran)}})
        self.upstream(answer)
        r = self.task("js3", "--rounds", "2", "--against", "y")
        self.assertEqual(r.code, 0, r.out)
        y = MAC_JSC.replace("/x/", "/y/")
        run = ["--validateOptions=1", "cli.js", "--", "--dump-json-results"]
        jsons = ["%s/1-js3/%s/result.json" % (RUN, leg) for leg in ("1-A", "2-A", "1-B", "2-B")]
        a, b = (JS3, ["env", "DYLD_FRAMEWORK_PATH=" + MAC_JSC, MAC_JSC + "/jsc"] + run), (JS3, ["env", "DYLD_FRAMEWORK_PATH=" + y, y + "/jsc"] + run)
        legs = ["%d-%s" % (i, l) for i, letters in enumerate(suites.order(RUN + "/1-js3", 2), 1) for l in letters]
        self.assertEqual([n[-1] for n in legs], list("ABBA") if legs[0] == "1-A" else list("BAAB"), "a pair of rounds, drawn")
        self.assertEqual(self.ran, [{"A": a, "B": b}[n[-1]] for n in legs] + [(None, ["python3", "/home/u/wk/ws/x/src/Tools/Scripts/compare-results", "-a"] + jsons[:2] + ["-b"] + jsons[2:])])
        self.assertEqual([json.loads(self.m.files[path]) for path in jsons], [{"JetStream3.0": {"n": legs.index(leg) + 1}} for leg in ("1-A", "2-A", "1-B", "2-B")])
        self.assertEqual(self.summary(suite="js3").splitlines()[1:-1], COMPARED.splitlines())
        self.assertEqual([line for line in r.out.splitlines() if line.startswith("leg ")],
                         ["leg %d-%s" % (i, l) for i, letters in enumerate(suites.order(RUN + "/1-js3", 2), 1) for l in letters])

    def test_jetstream_runs_the_tests_typed_after_the_names_js3_by_test_after_jscs_dashes_js2_by_its_test_list(self):
        self.upstream(lambda cwd, argv: COMPARED if argv[0] == "python3" else '{"JetStream3.0": {}}\n')
        self.assertEqual(self.task("js3", "--rounds", "1", "--against", "y", "--", "Box2D", "richards").code, 0)
        self.assertEqual(self.ran[0][1][-4:], ["cli.js", "--", "--dump-json-results", "--test=Box2D,richards"])
        self.assertIn(": Box2D richards\n", self.summary(suite="js3"))
        self.upstream(lambda cwd, argv: SCORE % 100)
        self.assertEqual(self.task("js3", "--rounds", "1", "--", "Box2D").code, 0)
        self.assertEqual(self.ran[0][1][-3:], ["cli.js", "--", "--test=Box2D"])
        self.upstream(lambda cwd, argv: COMPARED if argv[0] == "python3" else '{"JetStream2.0": {}}\n')
        self.assertEqual(self.task("js2", "--rounds", "1", "--against", "y", "--", "Box2D", "a\"b").code, 0)
        self.assertEqual(self.ran[0][1][-5:], ["-e", "dumpJSONResults = true", "-e", 'testList = ["Box2D", "a\\"b"]', "cli.js"])

    def test_js2_runs_the_jetstream_of_as_checkout_for_both_arms_and_one_that_prints_no_json_fails(self):
        self.upstream(lambda cwd, argv: COMPARED if argv[0] == "python3" else '{"JetStream2.0": {}}\n')
        self.assertEqual(self.task("js2", "--rounds", "1", "--against", "y").code, 0)
        self.assertEqual({cwd for cwd, _ in self.ran[:2]}, {"/home/u/wk/ws/x/src/PerformanceTests/JetStream2"})
        self.assertEqual(self.ran[0][1][-3:], ["-e", "dumpJSONResults = true", "cli.js"])
        self.upstream(lambda cwd, argv: "JetStream2 failed: oops\n")
        self.assertEqual(self.task("js2", "--rounds", "1", "--against", "y").code, 1)
        self.assertIn("FAILED: %s/2-js2/1-A/out holds no line of JSON" % RUN, self.summary(2, "js2"))


class TestAnABOnLinux(AB):
    here = "lin"

    def test_each_arms_jsc_is_given_its_own_products_libraries(self):
        self.upstream(self.micro)
        self.assertEqual(self.task("micro", "--rounds", "1", "--against", "y").code, 0)
        built = "/home/u/wk/ws/%s/build/JSCOnly/Release-pgo"
        self.assertEqual(self.ran[0][1][-2:], ["%s:LD_LIBRARY_PATH=%s/lib:%s/bin/jsc" % (arm, built % ws, built % ws) for arm, ws in (("A", "x"), ("B", "y"))])


PORT = "/home/u/wk/ws/%s/build/Release-pgo/Release"
SP3 = "Speedometer-3:Score: 20.2pt stdev=1.5% per-iteration=[20.1, 20.5, 19.9]\n"


class TestTheBrowserSuites(AB):
    """sp2, sp3 and motionmark: run-benchmark in MiniBrowser of each arm's mac-release-pgo, from A's checkout."""

    def setUp(self):
        super().setUp()
        for ws, head in (("x", HEAD), ("y", OLD)):
            self.m.files[PORT % ws] = ""
            self.m.files["/home/u/wk/ws/%s/build/Release-pgo/wk-built" % ws] = "%s mac-release-pgo %s\n" % (head, webkit.patches(webkit.resolve("jsc-release-pgo", "linux")))

    def run_benchmark(self, ws, plan, out, leg, copy=None):
        return (["python3", suites.HARNESS, "--plan", plan, "--browser", "minibrowser", "--platform", "osx", "--build-directory", PORT % ws]
                + (["--local-copy", copy] if copy else []) + ["--diagnose-directory", out + leg + "/diagnose", "--output-file", out + leg + "/result.json"])

    def answer(self, cwd, argv):
        if "--read-results-json" in argv:
            return SP3
        if argv[:2] == ["python3", suites.HARNESS]:
            self.m.files[argv[-1]] = '{"Speedometer-3": {}}\n'
            return "Starting the benchmark\n"
        if argv[0] == "python3":
            return COMPARED

    def test_sp3_alone_is_a_leg_a_round_of_run_benchmark_at_the_plans_count_of_the_pinned_payload_and_upstreams_reading_of_each_json_is_the_result(self):
        r = self.w.wk("--dry-run", "bench", "x", "sp3")
        self.assertEqual(r.plan, ["[mac] task add x:bench:sp3: /home/u/wk/bin/wk bench x sp3 --preset mac-release-pgo --rounds 6"])
        self.upstream(self.answer)
        r = self.task("sp3", "--preset", "mac-release-pgo", "--rounds", "2")
        self.assertEqual(r.code, 0, r.out)
        out, src, copy = RUN + "/1-sp3/", "/home/u/wk/ws/x/src", "/home/u/wk/cache/speedometer3-" + VARS["wk_speedometer3"]["commit"]
        self.assertEqual(self.ran, [(src, self.run_benchmark("x", "speedometer3", out, "1-A", copy)), (src, self.run_benchmark("x", "speedometer3", out, "2-A", copy)),
                                    (src, ["Tools/Scripts/run-benchmark", "--read-results-json", out + "1-A/result.json"]),
                                    (src, ["Tools/Scripts/run-benchmark", "--read-results-json", out + "2-A/result.json"])])
        self.assertEqual(self.summary(suite="sp3").splitlines()[1:5], ["1-A:", SP3.strip(), "2-A:", SP3.strip()])

    def test_an_ab_runs_each_arm_and_compare_results_and_motionmark_and_sp2_are_their_plans(self):
        self.upstream(self.answer)
        r = self.task("motionmark", "--preset", "mac-release-pgo", "--rounds", "2", "--against", "y")
        self.assertEqual(r.code, 0, r.out)
        out, src = RUN + "/1-motionmark/", "/home/u/wk/ws/x/src"
        legs = ["%d-%s" % (i, l) for i, letters in enumerate(suites.order(RUN + "/1-motionmark", 2), 1) for l in letters]
        self.assertEqual(self.ran, [(src, self.run_benchmark({"A": "x", "B": "y"}[n[-1]], "motionmark1.3.1-60fps", out, n)) for n in legs] + [
                                    (None, ["python3", src + "/Tools/Scripts/compare-results", "-a", out + "1-A/result.json", out + "2-A/result.json",
                                            "-b", out + "1-B/result.json", out + "2-B/result.json"])])
        self.assertEqual(self.summary(suite="motionmark").splitlines()[1:-1], COMPARED.splitlines())
        self.upstream(self.answer)
        self.assertEqual(self.task("sp2", "--preset", "mac-release-pgo", "--rounds", "1").code, 0)
        self.assertEqual(self.ran[0][1][3], "speedometer2")


WEBKIT = pwd.getpwuid(os.getuid()).pw_dir + "/src/WebKit"     # the login's own home: the suite's HOME is a scratch one


class TestUpstreamsRunJscBenchmarks(unittest.TestCase):
    """The argv wk gives run-jsc-benchmarks, given to the real script with --prepare-only (it writes the shell script that
    would run the VMs, and runs nothing) in a scratch tree of its own: a copy of the script, and the checkout's
    microbenchmarks. Needs a WebKit checkout at ~/src/WebKit (ante's) and ruby."""

    def setUp(self):
        script = WEBKIT + "/Tools/Scripts/run-jsc-benchmarks"
        if not (os.path.exists(script) and shutil.which("ruby")):
            self.skipTest("live: no WebKit checkout at %s, or no ruby" % WEBKIT)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        os.makedirs(self.tmp + "/Tools/Scripts")
        shutil.copy(script, self.tmp + "/Tools/Scripts/")
        os.symlink(WEBKIT + "/JSTests", self.tmp + "/JSTests")
        os.symlink(WEBKIT + "/PerformanceTests", self.tmp + "/PerformanceTests")

    def test_live_two_arms_on_linux_are_run_each_with_its_own_libraries(self):
        preset = webkit.resolve("jsc-release", "linux")
        arms = [("A", SimpleNamespace(name="x", path=self.tmp + "/ws/x")), ("B", SimpleNamespace(name="y-z", path=self.tmp + "/ws/y-z"))]
        for _, ws in arms:
            built, jsc = suites.jsc(preset, ws)
            os.makedirs(built + "/bin")
            with open(jsc, "w") as f:
                f.write("#!/bin/sh\n")
            os.chmod(jsc, 0o755)
        run = SimpleNamespace(preset=preset, arms=arms, rounds=2, base=self.tmp + "/out/1", names=["ArrayBuffer-DataView-alloc-long-lived"], board=None)
        leg, = suites.micro(run)
        step, = leg.steps
        r = subprocess.run(["ruby", self.tmp + "/" + step.argv[0], "--prepare-only"] + step.argv[1:], cwd=self.tmp,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(r.returncode, 0, r.stdout.decode())
        with open(self.tmp + "/BenchmarkTemp/benchdata/runscript") as f:
            lines = f.read().splitlines()
        # Each invocation of a VM (its warmups of SunSpider among them), and the line before it: the library path the
        # script sets for that VM. Each VM runs as often as the other.
        runs = [(lines[i - 1], line.split()[0]) for i, line in enumerate(lines) if " bencher" in line and line.endswith("2>&1 || {")]
        built = [suites.jsc(preset, ws)[0] for _, ws in arms]
        self.assertEqual(set(runs), {("export LD_LIBRARY_PATH=%s/lib" % b, b + "/bin/jsc") for b in built})
        self.assertEqual(runs.count(runs[0]) * 2, len(runs))


class TestTheHarnessTakesNoScreenshot(unittest.TestCase):
    """wk's harness loaded as a leg loads it, in the WebKit checkout of the login's home: upstream's own driver classes,
    with a `screencapture` of the test's on the PATH that leaves the file it is asked for. The minibrowser driver's
    screenshot, which both runners take after a successful iteration (K22), leaves nothing; the safari driver's, which
    the harness leaves alone, reaches screencapture."""

    def test_live_the_minibrowser_drivers_screenshot_does_nothing_and_upstreams_still_runs_screencapture(self):
        if not os.path.exists(WEBKIT + "/Tools/Scripts/run-benchmark"):
            self.skipTest("live: no WebKit checkout at %s" % WEBKIT)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        os.mkdir(tmp.name + "/bin")
        with open(tmp.name + "/bin/screencapture", "w") as f:
            f.write('#!/bin/sh\necho shot > "$1"\n')
        os.chmod(tmp.name + "/bin/screencapture", 0o755)
        program = ("import runpy, sys\nns = runpy.run_path(sys.argv[1])\n"
                   "for name in ('MINIBROWSER', 'SAFARI'):\n"
                   "    ns[name]._save_screenshot_to_path(None, sys.argv[2], name + '.jpg')\n"
                   "print(ns['MINIBROWSER'].pgo_profile_output_directories is ns['SAFARI'].pgo_profile_output_directories)\n")
        r = subprocess.run([sys.executable, "-c", program, suites.HARNESS, tmp.name], cwd=WEBKIT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           env=dict(os.environ, PATH=tmp.name + "/bin" + os.pathsep + REAL_PATH))
        self.assertEqual((r.returncode, r.stdout.decode().splitlines()[-1:], sorted(os.listdir(tmp.name))), (0, ["True"], ["SAFARI.jpg", "bin"]), r.stdout.decode())


class TestUpstreamsRunBenchmarkReading(unittest.TestCase):
    """The result step of a browser suite alone, given to the real run-benchmark of ante's checkout (it autoinstalls its
    own modules there, once, from the network): it reads a Speedometer 3 JSON as run-benchmark writes it."""

    def test_live_run_benchmark_reads_the_json_a_run_wrote(self):
        if not os.path.exists(WEBKIT + "/Tools/Scripts/run-benchmark"):
            self.skipTest("live: no WebKit checkout at %s" % WEBKIT)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        os.mkdir(tmp.name + "/1-A")
        with open(tmp.name + "/1-A/result.json", "w") as f:
            json.dump({"Speedometer-3": {"metrics": {"Score": {"current": [[20.1], [20.5], [19.9]]}}}}, f)
        run = SimpleNamespace(preset=webkit.resolve("mac-release-pgo", "mac"), arms=[("A", SimpleNamespace(name="x", path=tmp.name))], rounds=1,
                              base=tmp.name, home=tmp.name, board=None)
        suite = suites.get("sp3", parse("mac", "kind=mac"))
        run.legs = suite.legs(run)
        step = suite.finish(run, {"A": [run.legs[0].json]})[-1]
        self.assertEqual(step.cwd, tmp.name + "/src")
        r = subprocess.run(step.argv, cwd=WEBKIT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=dict(os.environ, PATH=REAL_PATH))
        self.assertEqual((r.returncode, r.stdout.decode().strip().splitlines()[-1]), (0, SP3.strip()), r.stdout.decode())

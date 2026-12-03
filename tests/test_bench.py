"""`wk bench`: before it queues (K2), the suite, the preset, the guards read, a bad or unread one refused unless forced,
an agent's force refused; and its task (K3), wk re-entered in it, which runs the legs under the guards and writes the
run's directory."""

import json
import shlex
import unittest

from tests.provision import CLAMSHELL, LID, THERMAL, mac, provisioned, server
from tests.world import World
from wk.bench import guards, suites
from wk.core.machine import Result
from wk.core.vars import VARS

JSC = {"mac": "/home/u/wk/ws/x/build/cmake-mac/Release/jsc", "lin": "/home/u/wk/ws/x/build/JSCOnly/Release/bin/jsc"}
BUILT = {"mac": "/home/u/wk/ws/x/build/cmake-mac/Release/wk-built", "lin": "/home/u/wk/ws/x/build/JSCOnly/Release/wk-built"}
HEAD, OLD = "c0ffee" * 6 + "abcd", "decade" * 6 + "1234"
ADD = "[mac] task add x:bench:js3: /home/u/wk/bin/wk bench x js3 --preset jsc-release --rounds 5%s"
REFUSED = ("error: mac is not as a benchmark needs it:\n    lid: closed: a benchmark leg is void\n        fix: open the lid of mac, at it\n"
           "    --force crosses this\n")


class Bench(unittest.TestCase):
    here = "mac"

    def setUp(self):
        self.w = World(here=self.here)
        self.m = self.w.machines[self.here]
        server(self.m)
        provisioned(self.m)
        if self.here == "mac":
            mac(self.m)
        self.w.workspace("x", on=self.here)
        self.m.files[JSC[self.here]] = ""
        self.m.files[BUILT[self.here]] = "%s jsc-release\n" % HEAD
        self.m.on(("git", "-C", "/home/u/wk/ws/x/src", "rev-parse", "HEAD"), HEAD + "\n")

    def bench(self, *words, **how):
        r = self.w.wk(*words, **how)
        self.assertEqual((r.effects, self.w.tasks(self.here).status()), ([], []))
        return r


class TestTheGuardsBeforeQueuing(Bench):
    def test_a_closed_lid_refuses_naming_it_and_its_remedy_and_queues_nothing(self):
        self.m.on(LID, CLAMSHELL % "Yes")
        r = self.bench("bench", "x", "js3")
        self.assertEqual((r.code, r.err), (1, REFUSED))

    def test_forced_it_says_what_it_was_forced_past_and_a_dry_run_says_what_it_would_queue(self):
        self.m.on(LID, CLAMSHELL % "Yes")
        r = self.bench("--dry-run", "bench", "x", "js3", "--force")
        self.assertEqual(r.code, 0)
        forced = "mac is not as a benchmark needs it:\n    lid: closed: a benchmark leg is void\n        fix: open the lid of mac, at it\n"
        self.assertEqual(r.err, "warning: forced past: " + forced + "==> x:bench:js3: JetStream 3 in jsc, the shell of jsc-release, 5 rounds\n"
                         "would: %s\nwarning: this command was forced past: " % ADD % " --force" + forced)
        self.assertEqual(r.plan, [ADD % " --force"])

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
        tasks.finish(tasks.add(["true"], "x:build:jsc-release", group="build"))
        self.w.clock.sleep(120)
        r = self.w.wk("bench", "x", "js3")
        self.assertEqual((r.code, r.err), (1, "==> the task waits for the rest: 2 min since x:build:jsc-release ended, and a benchmark rests 8 min after a jsc build\n"
                                              "error: mac is not as a benchmark needs it:\n    thermal: the pressure is Heavy\n        fix: let mac cool until the pressure is Nominal\n"
                                              "    products: x has no %s\n        fix: wk build x jsc-release\n    --force crosses this\n" % JSC["mac"]))

    def test_past_the_guards_it_queues_itself_as_a_task_of_the_bench_group_and_detached_says_how_to_learn_the_outcome(self):
        r = self.w.wk("bench", "x", "js3", "--rounds", "3", "--detach")
        self.assertEqual((r.code, r.effects), (0, ["[mac] task add x:bench:js3: /home/u/wk/bin/wk bench x js3 --preset jsc-release --rounds 3"]))
        self.assertEqual(r.err.splitlines()[-1], "==> task 0 is queued: `wk status x --wait` is its outcome, `wk bench x --last` its summary")
        self.assertEqual([(t.label, t.group) for t in self.w.tasks("mac").status()], [("x:bench:js3", "bench")])

    def test_followed_its_outcome_is_the_tasks(self):
        tasks = self.w.tasks("mac")
        self.w.clock.after(1, lambda: tasks.finish(0, 1, "NOT MEASURED: round 1\n"))
        r = self.w.wk("bench", "x", "js3")
        self.assertEqual((r.code, r.err.split("error: ")[1]),
                         (1, "x:bench:js3 failed (exit 1) (`wk bench x --last` has its summary); the last 1 lines of its log, "
                             "/home/u/wk/pueue/task_logs/0.log:\n    | NOT MEASURED: round 1\n"))
        self.w.clock.after(1, lambda: tasks.finish(1, 0))
        self.assertEqual(self.w.wk("bench", "x", "js3").code, 0)

    def test_names_go_to_micro_alone_and_rounds_are_a_number(self):
        r = self.w.wk("--dry-run", "bench", "x", "micro", "--", "a-b", "c")
        self.assertEqual(r.plan, ["[mac] task add x:bench:micro: /home/u/wk/bin/wk bench x micro --preset jsc-release --rounds 5 -- a-b c"])
        self.assertEqual(self.bench("bench", "x", "js3", "--", "a").err, "error: js3 takes no names after `--`\n")
        self.assertEqual(self.bench("bench", "x", "js3", "--rounds", "0").err, "error: --rounds takes a number of legs, at least 1: 0 is not one\n")
        self.assertEqual(self.bench("bench", "x").err, "error: which suite? `wk bench x <suite>`, or `wk bench x --last`\n")


class TestTheProductsGuard(Bench):
    def products(self):
        r = self.bench("bench", "x", "js3")
        self.assertEqual(r.code, 1)
        return r.err

    def test_products_of_another_commit_than_the_checkouts_or_of_none_recorded_refuse_and_a_build_is_the_remedy(self):
        self.assertEqual(self.w.wk("--dry-run", "bench", "x", "js3").code, 0)
        self.m.files[BUILT["mac"]] = "%s jsc-release\n" % OLD
        self.assertEqual(self.products(), "error: mac is not as a benchmark needs it:\n    products: %s is of decadedecade, and x is at c0ffeec0ffee\n"
                                          "        fix: wk build x jsc-release\n    --force crosses this\n" % JSC["mac"])
        del self.m.files[BUILT["mac"]]
        self.assertIn("    products: %s records no commit it was built of\n        fix: wk build x jsc-release\n" % JSC["mac"], self.products())
        self.m.on(("git", "-C", "/home/u/wk/ws/x/src", "rev-parse", "HEAD"), Result(128, "", "fatal: not a git repository\n"))
        self.assertIn("    products: not read, fatal: not a git repository\n", self.products())


class TestTheSuites(Bench):
    def test_a_suite_is_a_row_of_the_table_and_one_not_yet_runnable_names_the_item_that_makes_it(self):
        for words, said in ((("nope",), "no suite named nope: the suites are js3, js2, micro, sp2, sp3, motionmark"),
                                            (("sp3",), "sp3 is not runnable yet: PLAN.md's K5 makes it so"),
                            (("js3", "--preset", "mac-release"), "js3 measures a jsc preset, and mac-release is not one")):
            self.assertEqual(self.bench("bench", "x", *words).err, "error: %s\n" % said)
        self.assertIn("  js3         JetStream 3 in jsc, the shell; on linux and mac, jsc-release by default\n",
                      self.w.wk("bench", "--help").out)


class TestOnLinux(Bench):
    here = "lin"

    def test_a_linux_server_reads_its_own_guards_and_its_jsc_under_bin(self):
        r = self.bench("--dry-run", "bench", "x", "js3")
        self.assertEqual((r.code, r.plan), (0, ["[lin] task add x:bench:js3: /home/u/wk/bin/wk bench x js3 --preset jsc-release --rounds 5"]))
        self.assertEqual(self.bench("bench", "x", "sp3").err, "error: sp3 runs on a mac server, and this one is linux\n")


RUN = "/home/u/wk/ws/x/build/bench"
JS3 = "/home/u/wk/cache/jetstream3-" + VARS["wk_jetstream3"]["commit"]
SCORE = "Running...\nOverall Score                                  %s pts\nOverall Wall-Time   1.00 ms\n"
TASK = {"PUEUE_GROUP": "bench"}     # what pueue gives a task of the bench group


class Task(Bench):
    """`wk bench` re-entered in its task: each leg's runner is scripted to print the next of `outs`."""

    def legs(self, *outs):
        queue, self.ran = list(outs), []

        def leg(call):
            argv = list(call.argv)
            if argv[3:5] != ["sh", "-c"]:
                return None
            item = queue.pop(0)
            if callable(item):
                item = item()
            rc, text = item if isinstance(item, tuple) else (0, item)
            self.ran.append((argv[2], argv[7:]))
            self.m.files[argv[6]] = text
            return Result(rc)
        self.m.on(("fake-exec",), leg)

    def task(self, *words, **how):
        return self.w.wk("bench", "x", *words, env=dict(TASK, **how.pop("env", {})), **how)

    def summary(self, n=1, suite="js3"):
        return self.m.files["%s/%d-%s/summary.txt" % (RUN, n, suite)]


class TestTheTask(Task):
    def test_it_runs_each_leg_in_the_benchmarks_directory_and_writes_the_log_the_legs_and_the_summary_it_prints_last(self):
        self.legs(SCORE % "100", SCORE % "102")
        r = self.task("js3", "--preset", "jsc-release", "--rounds", "2")
        self.assertEqual(r.code, 0, r.err)
        built = "/home/u/wk/ws/x/build/cmake-mac/Release"
        self.assertEqual(self.ran, [(JS3, ["env", "DYLD_FRAMEWORK_PATH=" + built, built + "/jsc", "--validateOptions=1", "cli.js"])] * 2)
        summary = ("x:bench:js3, JetStream 3 in jsc, the shell, of jsc-release at c0ffeec0ffee on mac, 2 rounds\n"
                   "score: 101.000 pts (higher is better), the mean of 2 legs: 100, 102\n"
                   "spread: 1.40%% a round (sd 1.414); the mean is within +-12.58%% (95%%, 2 rounds)\n"
                   "void: none\ndirectory: %s/1-js3\n" % RUN)
        self.assertEqual(self.summary(), summary)
        self.assertTrue(r.out.endswith(summary), r.out)
        self.assertEqual(self.m.files[RUN + "/1-js3/log"], r.out)
        self.assertIn("leg 2 (round 2)\n" + SCORE % "102" + "leg 2 scored 102.0 pts\n", r.out)
        legs = json.loads(self.m.files[RUN + "/1-js3/legs.json"])
        self.assertEqual([(leg["leg"], leg["round"], leg["score"], leg["void"]) for leg in legs], [(1, 1, 100.0, None), (2, 2, 102.0, None)])
        self.assertEqual((legs[0]["before"]["lid"], legs[0]["after"]["thermal"]), (["ok", "open"], ["ok", "Nominal"]))
        # While it ran the build and test queues started nothing; it started them again at its end.
        self.assertEqual([e for e in r.effects if e.startswith("[mac] task ")],
                         ["[mac] task pause build", "[mac] task pause default", "[mac] task resume build", "[mac] task resume default"])
        self.assertEqual(self.w.tasks("mac").paused(), set())
        self.legs(SCORE % "99")
        self.assertEqual(self.task("js3", "--rounds", "1").code, 0)
        self.assertIn("directory: %s/2-js3\n" % RUN, self.summary(2))
        r = self.w.wk("bench", "x", "--last")
        self.assertEqual((r.code, r.out), (0, self.summary(2)))

    def test_a_leg_under_a_bad_guard_is_void_and_run_again_before_it_or_after_it(self):
        lid = lambda state: lambda: self.m.on(LID, CLAMSHELL % state)
        self.m.on(LID, CLAMSHELL % "Yes")
        self.w.clock.after(30, lid("No"))           # opened while the task waits to try again
        closed = lambda: (lid("Yes")(), self.w.clock.after(30, lid("No")), SCORE % "90")[2]      # closed during the leg, then opened
        self.legs(closed, SCORE % "100")
        r = self.task("js3", "--rounds", "1")
        self.assertEqual(r.code, 0, r.out)
        self.assertIn("leg 1 (round 1) is void and not run: before it, lid: closed: a benchmark leg is void\n", r.out)
        self.assertIn("leg 2 scored 90.0 pts, and is void: after it, lid: closed: a benchmark leg is void\n", r.out)
        self.assertEqual(self.summary().split("\n")[1:], ["score: 100.000 pts (higher is better), the mean of 1 legs: 100", "void: 2",
                                                          "    leg 1 (round 1): before it, lid: closed: a benchmark leg is void",
                                                          "    leg 2 (round 1): after it, lid: closed: a benchmark leg is void",
                                                          "directory: %s/1-js3" % RUN, ""])

    def test_a_round_whose_every_leg_is_void_ends_the_run_not_measured(self):
        self.m.on(tuple(guards.THERMAL), THERMAL % "Heavy")
        self.legs()
        r = self.task("js3", "--rounds", "2")
        self.assertEqual((r.code, self.ran), (1, []))
        self.assertIn("NOT MEASURED: round 1: every leg was void, the last before it, thermal: the pressure is Heavy\nvoid: %d\n"
                      % (VARS["wk_bench_retries"] + 1), self.summary())
        self.assertEqual(self.w.tasks("mac").paused(), set())

    def test_a_guard_only_time_ends_is_waited_for_and_logged_and_another_task_running_after_a_leg_voids_it(self):
        tasks = self.w.tasks("mac")
        build = tasks.add(["true"], "y:build:jsc-release", group="build")
        self.w.clock.after(90, lambda: tasks.finish(build))
        def test():     # started during the leg, ended soon after
            id = tasks.add(["true"], "y:test:jsc-release")
            self.w.clock.after(30, lambda: tasks.finish(id))
            return SCORE % "90"
        self.legs(test, SCORE % "100")
        r = self.task("js3", "--rounds", "1")
        self.assertEqual(r.code, 0, r.out)
        self.assertIn("waits for the other tasks: y:build:jsc-release running\n", r.out)
        self.assertIn("waits for the rest: 0 min since y:build:jsc-release ended, and a benchmark rests 8 min after a jsc build\n", r.out)
        self.assertIn("leg 1 scored 90.0 pts, and is void: after it, other tasks: y:test:jsc-release running\n", r.out)

    def test_forced_a_bad_guard_voids_nothing_and_the_results_say_what_was_forced_at_their_top_and_on_each_leg(self):
        self.m.on(LID, CLAMSHELL % "Yes")
        self.legs(SCORE % "100")
        r = self.task("js3", "--rounds", "1", "--force")
        self.assertEqual(r.code, 0, r.out)
        self.assertEqual(self.summary().split("\n")[1], "FORCED past: lid: closed: a benchmark leg is void")
        self.assertEqual(json.loads(self.m.files[RUN + "/1-js3/legs.json"])[0]["forced"], ["lid: closed: a benchmark leg is void"] * 2)

    def test_a_runner_that_fails_or_prints_no_score_ends_the_run(self):
        self.legs((2, "boom\n"))
        r = self.task("js3", "--rounds", "2")
        self.assertEqual(r.code, 1)
        self.assertIn("NOT MEASURED: round 1: leg 1's runner exited 2: %s/1-js3/leg-1.out holds what it printed\n" % RUN, self.summary())
        self.assertIn("boom\n", self.m.files[RUN + "/1-js3/log"])
        self.legs("nothing\n")
        self.assertEqual(self.task("js3", "--rounds", "1").code, 1)
        self.assertIn("NOT MEASURED: round 1: leg 1 printed no score", self.summary(2))

    def test_js2_is_the_checkouts_and_micro_is_run_jsc_benchmarks_one_round_a_leg_its_brief_mean_the_score(self):
        self.legs("Total Score:  150.5 \n")
        self.assertEqual(self.task("js2", "--rounds", "1").code, 0)
        self.assertEqual(self.ran[0][0], "/home/u/wk/ws/x/src/PerformanceTests/JetStream2")
        self.legs("Benchmark report\n\n12.5\t\n0.2\t\n")
        self.assertEqual(self.task("micro", "--rounds", "1", "--", "a-b", "c").code, 0)
        self.assertEqual(self.ran, [("/home/u/wk/ws/x/src", ["Tools/Scripts/run-jsc-benchmarks", "--outer", "1", "--microbenchmarks", "--brief",
                                                             "--output-name", RUN + "/2-micro/leg-1", "--benchmarks", r"^Microbenchmarks/(a\-b|c)$",
                                                             JSC["mac"]])])
        self.assertIn("score: 12.500 ms (lower is better)", self.summary(2, "micro"))

    def test_last_with_no_run_or_no_summary_yet_says_so(self):
        self.assertEqual(self.w.wk("bench", "x", "--last").err, "error: x has no benchmark run: `wk bench x <suite>` makes one\n")
        self.m.files[RUN + "/1-js3/log"] = "x\n"
        self.assertEqual(self.w.wk("bench", "x", "--last").out, "no summary yet: the run has not ended, or ended before it wrote one "
                                                                "(its log is %s/1-js3/log)\ndirectory: %s/1-js3\n" % (RUN, RUN))


class TestTheTaskOnLinux(Task):
    here = "lin"

    def test_a_leg_runs_in_the_container_with_the_products_libraries(self):
        self.legs("Benchmark report\n12.5\n0.2\n")
        self.assertEqual(self.task("micro", "--rounds", "1").code, 0)
        self.assertEqual(self.ran[0][1][:2], ["env", "LD_LIBRARY_PATH=/home/u/wk/ws/x/build/JSCOnly/Release/lib"])


class TestBuildsWaitForABenchmark(Bench):
    def test_a_build_typed_while_a_benchmark_runs_says_it_waits_and_a_queue_a_killed_benchmark_left_paused_is_started(self):
        self.m.on(("fake-exec",), "cores 10\ntotal_bytes 34359738368\n")
        tasks = self.w.tasks("mac")
        bench = tasks.add(["wk"], "x:bench:js3", group="bench")
        tasks.pause("build")
        r = self.w.wk("build", "x", "jsc-release", "--detach")
        self.assertIn("==> mac is benchmarking (x:bench:js3): x:build:jsc-release waits for it\n", r.err)
        self.assertNotIn("[mac] task resume build", r.effects)
        tasks.kill(bench)
        tasks.finish(1)
        r = self.w.wk("build", "x", "jsc-release", "--detach")
        self.assertIn("==> the build queue is paused and no benchmark runs (one was killed): it is started again\n", r.err)
        self.assertIn("[mac] task resume build", r.effects)

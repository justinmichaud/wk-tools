"""`wk bench` before it queues (K2): the suite, the preset, the guards read, a bad or unread one refused unless forced,
an agent's force refused, and nothing queued yet (the task is K3's)."""

import unittest

from tests.provision import CLAMSHELL, LID, THERMAL, mac, provisioned, server
from tests.world import World
from wk.bench import guards
from wk.core.machine import Result

JSC = {"mac": "/home/u/wk/ws/x/build/cmake-mac/Release/jsc", "lin": "/home/u/wk/ws/x/build/JSCOnly/Release/bin/jsc"}
BUILT = {"mac": "/home/u/wk/ws/x/build/cmake-mac/Release/wk-built", "lin": "/home/u/wk/ws/x/build/JSCOnly/Release/wk-built"}
HEAD, OLD = "c0ffee" * 6 + "abcd", "decade" * 6 + "1234"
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
        self.assertEqual(r.err, "warning: forced past: " + forced + "would: [mac] queue x:bench:js3, JetStream 3 in jsc, the shell of jsc-release\n"
                         "warning: this command was forced past: " + forced)
        self.assertEqual(r.plan, ["[mac] queue x:bench:js3, JetStream 3 in jsc, the shell of jsc-release"])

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

    def test_past_the_guards_nothing_is_queued_yet_the_task_is_k3s(self):
        r = self.bench("bench", "x", "js3")
        self.assertEqual((r.code, r.err), (1, "error: x:bench:js3 is not queued: the benchmark's task is PLAN.md's K3, not written yet\n"))


class TestTheProductsGuard(Bench):
    def products(self):
        r = self.bench("bench", "x", "js3")
        self.assertEqual(r.code, 1)
        return r.err

    def test_products_of_another_commit_than_the_checkouts_or_of_none_recorded_refuse_and_a_build_is_the_remedy(self):
        self.assertNotIn("products", self.products())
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
                            (("js2",), "js2 is not runnable yet: PLAN.md's K3 makes it so"),
                            (("sp3",), "sp3 is not runnable yet: PLAN.md's K5 makes it so"),
                            (("js3", "--preset", "mac-release"), "js3 measures a jsc preset, and mac-release is not one")):
            self.assertEqual(self.bench("bench", "x", *words).err, "error: %s\n" % said)
        self.assertIn("  js3         JetStream 3 in jsc, the shell; on linux and mac, jsc-release by default\n",
                      self.w.wk("bench", "--help").out)


class TestOnLinux(Bench):
    here = "lin"

    def test_a_linux_server_reads_its_own_guards_and_its_jsc_under_bin(self):
        r = self.bench("--dry-run", "bench", "x", "js3")
        self.assertEqual((r.code, r.plan), (0, ["[lin] queue x:bench:js3, JetStream 3 in jsc, the shell of jsc-release"]))
        self.assertEqual(self.bench("bench", "x", "sp3").err, "error: sp3 runs on a mac server, and this one is linux\n")

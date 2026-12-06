"""`wk ab` (wk.cmd.ab, PLAN.md K21a): an A/B of two refs queued as a chain on each server through the commands that
exist, and its report composed from their results."""

import unittest

from tests.world import World
from wk.core.machine import Result

A, B = "c0ffee" * 6 + "abcd", "decade" * 6 + "1234"


class Ab(unittest.TestCase):
    def setUp(self):
        self.w = World()       # typed on the workstation; lin, mac and box are the servers
        self.typed = {}
        for name in ("lin", "mac", "box"):
            self.w.machines[name].on(("wk",), self.answer(name))

    def answer(self, name):
        def answer(call):
            self.typed.setdefault(name, []).append(" ".join(call.argv[1:]))
            said = self.said.get((name, call.argv[1], call.argv[2] if len(call.argv) > 2 else ""), None) if hasattr(self, "said") else None
            return said if said is not None else Result(0, "")
        return answer

    def test_each_server_gets_two_workspaces_at_their_refs_the_suites_presets_built_and_a_bench_of_a_against_b_per_suite(self):
        r = self.w.wk("ab", "aa", A, B, "--suites", "js3,sp3", "--rounds", "3", "--machines", "mac,lin")
        self.assertEqual((r.code, r.effects), (0, []), r.err)
        self.assertNotIn("box", self.typed)
        self.assertEqual(self.typed["mac"], [
            "ls", "new aa-mac-a", "enter aa-mac-a -- git checkout --force --detach " + A, "new aa-mac-b", "enter aa-mac-b -- git checkout --force --detach " + B,
            "build aa-mac-a jsc-release-pgo --detach", "build aa-mac-b jsc-release-pgo --detach",
            "build aa-mac-a mac-release-pgo --detach", "build aa-mac-b mac-release-pgo --detach",
            "bench aa-mac-a js3 --against aa-mac-b --rounds 3 --detach", "bench aa-mac-a sp3 --against aa-mac-b --rounds 3 --detach"])
        self.assertEqual(self.typed["lin"], [
            "ls", "new aa-lin-a", "enter aa-lin-a -- git checkout --force --detach " + A, "new aa-lin-b", "enter aa-lin-b -- git checkout --force --detach " + B,
            "build aa-lin-a jsc-release-pgo --detach", "build aa-lin-b jsc-release-pgo --detach",
            "bench aa-lin-a js3 --against aa-lin-b --rounds 3 --detach"])
        self.assertIn("==> lin: linux has no sp3, left out\n", r.err)
        self.assertIn("==> mac: wk bench aa-mac-a sp3 --against aa-mac-b --rounds 3 --detach\n", r.err)
        self.assertIn("==> aa is queued: `wk ab aa --wait` waits for it and prints the report\n", r.err)

    def test_typed_again_it_makes_no_workspace_that_is_ready_checks_both_out_again_and_queues_the_builds_and_benches(self):
        # The person, 2026-12-06: "You shouldn't do anything manually!": a second `wk ab` is the same command.
        words = ("ab", "aa", A, B, "--suites", "js3", "--rounds", "3", "--machines", "lin")
        self.assertEqual(self.w.wk(*words).code, 0)
        first = self.typed.pop("lin")
        self.said = {("lin", "ls", ""): Result(0, "aa-lin-a                 lin              container  ready      https://github.com/WebKit/WebKit.git\n"
                                                   "aa-lin-b                 lin              container  creating\n")}
        r = self.w.wk(*words)
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(self.typed["lin"], [
            "ls", "enter aa-lin-a -- git checkout --force --detach " + A,
            "new aa-lin-b", "enter aa-lin-b -- git checkout --force --detach " + B,     # half-made: `wk new` remakes it
            "build aa-lin-a jsc-release-pgo --detach", "build aa-lin-b jsc-release-pgo --detach",
            "bench aa-lin-a js3 --against aa-lin-b --rounds 3 --detach"])
        self.assertEqual(first, ["ls", "new aa-lin-a", "enter aa-lin-a -- git checkout --force --detach " + A] + self.typed["lin"][2:])
        # A machine whose `wk ls` fails queues nothing.
        self.typed.clear()
        self.said = {("lin", "ls", ""): Result(4, "", "cannot reach lin\n")}
        r = self.w.wk(*words)
        self.assertEqual((r.code, r.err.splitlines()[-1], self.typed["lin"]), (4, "error: lin: `wk ls` exited 4: cannot reach lin", ["ls"]))

    def test_the_machines_named_alone_every_suite_by_default_and_the_first_step_that_fails_ends_it(self):
        self.said = {("mac", "build", "aa-mac-b"): Result(2, "", "error: aa-mac-b is already building (aa-mac-b:build:jsc-release-pgo)\n")}
        r = self.w.wk("ab", "aa", A, B, "--machines", "mac")
        self.assertEqual((r.code, r.err.splitlines()[-1]), (2, "error: mac: `wk build aa-mac-b jsc-release-pgo` exited 2; what was queued before it stays queued"))
        self.assertNotIn("lin", self.typed)
        self.assertEqual(self.typed["mac"][-1], "build aa-mac-b jsc-release-pgo --detach")
        r = self.w.wk("ab", "aa", A)
        self.assertEqual(r.err, "error: an A/B needs two refs: `wk ab aa <ref-a> <ref-b>`, or `wk ab aa --wait` / `--last` for its report\n")
        self.assertEqual(self.w.wk("ab", "aa", A, B, "--suites", "nope").err, "error: no suite named nope: the suites are js3, js2, micro, sp2, sp3, motionmark\n")
        # With no --machines, every server: lin, mac and box.
        self.said = {}
        self.typed.clear()
        self.assertEqual(self.w.wk("ab", "aa", A, B, "--suites", "js3").code, 0)
        self.assertEqual(sorted(self.typed), ["box", "lin", "mac"])

    def test_wait_waits_for_each_machines_chain_and_the_report_is_each_suites_latest_summary_a_failure_in_its_place(self):
        self.said = {("mac", "bench", "aa-mac-a"): Result(0, "aa-mac-a:bench:js3, JetStream 3 in jsc\nResults ARE NOT significant\ndirectory: /x\n"),
                     ("lin", "status", "aa-lin-b"): Result(1, "aa-lin-b:build:jsc-release-pgo failed 1m ago\n"),
                     ("lin", "bench", "aa-lin-a"): Result(1, "", "error: aa-lin-a has no benchmark run of js3: `wk bench aa-lin-a js3` makes one\n")}
        r = self.w.wk("ab", "aa", "--wait", "--suites", "js3", "--machines", "lin,mac")
        self.assertEqual(r.code, 1, r.out)
        self.assertEqual(self.typed["mac"], ["status aa-mac-a --wait", "status aa-mac-b --wait", "bench aa-mac-a js3 --last"])
        self.assertEqual(r.out, "== lin\nlin: the chain of aa-lin-b did not end measured (`wk status aa-lin-b --on lin` says how)\n-- js3\n"
                                "no result: error: aa-lin-a has no benchmark run of js3: `wk bench aa-lin-a js3` makes one\n"
                                "== mac\n-- js3\naa-mac-a:bench:js3, JetStream 3 in jsc\nResults ARE NOT significant\ndirectory: /x\n")
        self.said.pop(("lin", "status", "aa-lin-b"))
        self.said[("lin", "bench", "aa-lin-a")] = Result(0, "aa-lin-a:bench:js3\nNOT MEASURED: two legs were void, and a run with a void leg is no result\ndirectory: /y\n")
        r = self.w.wk("ab", "aa", "--last", "--suites", "js3", "--machines", "lin")
        self.assertEqual((r.code, r.out), (1, "== lin\n-- js3\naa-lin-a:bench:js3\nNOT MEASURED: two legs were void, and a run with a void leg is no result\ndirectory: /y\n"))
        self.assertEqual(self.typed["lin"][-1], "bench aa-lin-a js3 --last")
        self.said[("lin", "bench", "aa-lin-a")] = Result(0, "aa-lin-a:bench:js3\nResults ARE significant\ndirectory: /y\n")
        self.assertEqual(self.w.wk("ab", "aa", "--last", "--suites", "js3", "--machines", "lin").code, 0)

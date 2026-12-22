"""`wk ab` (wk.cmd.ab, PLAN.md K21a): an A/B of two refs queued as a chain on each server through the commands that
exist, and its report composed from their results."""

import json
import unittest

from wk.core.vars import VARS

from tests.pueue import added, world
from tests.test_bench_board import BOARDS
from tests.world import World
from wk.core.machine import Result

A, B = "c0ffee" * 6 + "abcd", "decade" * 6 + "1234"


class Ab(unittest.TestCase):
    def setUp(self):
        self.w = World(confs=BOARDS)       # typed on the workstation; lin, mac and box are the servers, lin the boards' builder
        self.typed, self.read, self.refs, self.heads, self.live, self.before, self.known, self.fetched = {}, [], {}, {}, [], set(), {A, B}, set()
        for name in ("lin", "mac", "box"):
            self.w.machines[name].on(("wk",), self.answer(name))
        # git in the workspace wk ab is typed in (desk's or lin's): a ref the test's `held` table names, or a full sha of it, resolves.
        self.held = {}
        for name in ("desk", "lin"):
            self.w.machines[name].on(("git", "-C"), self.source)

    def source(self, call):
        ref = call.argv[-1][:-len("^{commit}")]
        sha = self.held.get(ref, ref if ref in self.held.values() else None)
        return Result(0, sha + "\n") if sha else Result(1, "")

    def answer(self, name):
        def answer(call):
            if "merge-base" in call.argv:
                # Whether the arm's commit contains upstream's CMake PGO: those the test names do not.
                self.read.append((name, " ".join(call.argv[1:])))
                return Result(1 if call.argv[-1] in self.before else 0, "")
            if "rev-parse" in call.argv:
                # git in the workspace: a ref the test names resolves to its commit, a full sha to itself; HEAD is the arm's.
                self.read.append((name, " ".join(call.argv[1:])))
                if call.argv[-1] == "HEAD":
                    return Result(0, self.heads.get(call.argv[2], "?") + "\n")
                ref = call.argv[-1][:-len("^{commit}")]
                # A full sha resolves to itself where the mirror holds it (A, B, and what a fetch brought), a ref by the test's table.
                sha = self.refs.get(ref, ref if len(ref) == 40 and (ref in self.known or (name, call.argv[2], ref) in self.fetched) else None)
                return Result(0, getattr(self, "noise", "") + sha + "\n") if sha else Result(1, "")
            if call.argv[1] == "doctor":
                # The machine's readiness, read before anything is queued: ok unless the test says otherwise.
                self.read.append((name, " ".join(call.argv[1:])))
                return self.doctor.get(name, Result(0, "lin\n  ok  sdk  present\n")) if hasattr(self, "doctor") else Result(0, "")
            if "fetch" in call.argv:
                # A ref fetched from the workspace wk ab is typed in: known from then on.
                self.typed.setdefault(name, []).append(" ".join(call.argv[1:]))
                if call.argv[-1] in getattr(self, "fetchable", {}):
                    self.fetched.add((name, call.argv[2], call.argv[-1]))
                    return Result(0, "")
                return Result(128, "", "fatal: couldn't find remote ref\n")
            if call.argv[1] == "status" and "--json" in call.argv:
                # The workspace's tasks there: those the test says have not ended.
                self.read.append((name, " ".join(call.argv[1:])))
                return Result(2 if self.live else 0, json.dumps({"tasks": [{"label": label, "state": state} for label, state in self.live]}))
            self.typed.setdefault(name, []).append(" ".join(call.argv[1:]))
            said = self.said.get((name, call.argv[1], call.argv[2] if len(call.argv) > 2 else ""), None) if hasattr(self, "said") else None
            return said if said is not None else Result(0, "")
        return answer

    def test_each_server_gets_two_workspaces_at_their_refs_the_suites_presets_built_and_a_bench_of_a_against_b_per_suite(self):
        r = self.w.wk("ab", "aa", A, B, "--suites", "js3,sp3", "--rounds", "3", "--machines", "mac,lin")
        self.assertEqual((r.code, r.effects), (0, []), r.err)
        self.assertNotIn("box", self.typed)
        self.assertEqual(self.typed["mac"], [
            "ls", "new ab-aa-mac-a", "enter ab-aa-mac-a -- git checkout --force --detach " + A, "new ab-aa-mac-b", "enter ab-aa-mac-b -- git checkout --force --detach " + B,
            "build ab-aa-mac-a jsc-release-pgo --detach", "build ab-aa-mac-b jsc-release-pgo --detach",
            "build ab-aa-mac-a mac-release-pgo --detach", "build ab-aa-mac-b mac-release-pgo --detach",
            "bench ab-aa-mac-a js3 --against ab-aa-mac-b --rounds 3 --detach", "bench ab-aa-mac-a sp3 --against ab-aa-mac-b --rounds 3 --detach"])
        self.assertEqual(self.typed["lin"], [
            "ls", "new ab-aa-lin-a", "enter ab-aa-lin-a -- git checkout --force --detach " + A, "new ab-aa-lin-b", "enter ab-aa-lin-b -- git checkout --force --detach " + B,
            "build ab-aa-lin-a jsc-release-pgo --detach", "build ab-aa-lin-b jsc-release-pgo --detach",
            "bench ab-aa-lin-a js3 --against ab-aa-lin-b --rounds 3 --detach"])
        self.assertIn("==> lin: linux has no sp3, left out\n", r.err)
        self.assertIn("==> mac: wk bench ab-aa-mac-a sp3 --against ab-aa-mac-b --rounds 3 --detach\n", r.err)
        self.assertIn("==> aa is queued: `wk ab aa --wait` waits for it and prints the report\n", r.err)

    def test_each_ref_is_pinned_to_its_commit_once_and_every_machine_checks_out_the_commit(self):
        # The person, 2026-12-06: "we should make sure that wk takes a specific commit to test, so that pushing to a
        # branch can't invalidate a result".
        self.refs = {"main": A, "origin/fix": B}
        r = self.w.wk("ab", "aa", "main", "origin/fix", "--suites", "js3", "--machines", "mac,lin")
        self.assertEqual(r.code, 0, r.err)
        # Resolved once, in the first workspace; every other arm workspace is asked whether it holds the commit (fetched else).
        self.assertEqual([read for read in self.read if "rev-parse" in read[1]], [("mac", "enter ab-aa-mac-a -- git rev-parse --verify --quiet main^{commit}"),
                                     ("mac", "enter ab-aa-mac-a -- git rev-parse --verify --quiet origin/fix^{commit}"),
                                     ("mac", "enter ab-aa-mac-b -- git rev-parse --verify --quiet %s^{commit}" % B),
                                     ("lin", "enter ab-aa-lin-a -- git rev-parse --verify --quiet %s^{commit}" % A),
                                     ("lin", "enter ab-aa-lin-b -- git rev-parse --verify --quiet %s^{commit}" % B)])
        self.assertIn("==> a: main = %s\n==> b: origin/fix = %s\n" % (A, B), r.err)
        for name in ("mac", "lin"):
            self.assertEqual([t for t in self.typed[name] if "checkout" in t],
                             ["enter ab-aa-%s-a -- git checkout --force --detach %s" % (name, A), "enter ab-aa-%s-b -- git checkout --force --detach %s" % (name, B)])
        self.assertLess(self.typed["mac"].index("new ab-aa-mac-a"), self.typed["mac"].index("new ab-aa-mac-b"))
        # The report names the commits each workspace is at, read from its HEAD.
        self.heads = {"ab-aa-lin-a": A, "ab-aa-lin-b": B}
        r = self.w.wk("ab", "aa", "--last", "--suites", "js3", "--machines", "lin")
        self.assertEqual(r.out.splitlines()[:3], ["== lin", "a: ab-aa-lin-a at " + A, "b: ab-aa-lin-b at " + B])
        self.assertEqual(self.read[-2:], [("lin", "enter ab-aa-lin-a -- git rev-parse HEAD"), ("lin", "enter ab-aa-lin-b -- git rev-parse HEAD")])

    def test_a_ref_that_names_no_commit_queues_nothing(self):
        r = self.w.wk("ab", "aa", A, "no-such-branch", "--suites", "js3", "--machines", "lin,mac")
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: b: no-such-branch names no commit in ab-aa-lin-a on lin "
                                                               "(`git rev-parse --verify no-such-branch^{commit}`); typed in a workspace that holds it, "
                                                               "it is fetched from there: nothing is queued"))
        self.assertEqual(self.typed["lin"], ["ls", "new ab-aa-lin-a"])
        self.assertNotIn("mac", self.typed)

    def test_a_dry_run_types_each_change_with_dry_run_and_resolves_nothing_in_a_workspace_it_did_not_make(self):
        # moose, 2026-12-15: `wk ab --dry-run` printed "wk new ab-aa-rpi5-a" and cloned it (21 GB), then queued builds.
        local = "96cc5027cd3e" + "0" * 28
        self.held = {"tier-base": local}
        r = self.w.wk("ab", "--dry-run", "aa", "tier-base", B, "--suites", "js3", "--machines", "lin", on="lin", env={"WK_WORKSPACE": "optab"})
        self.assertEqual(r.code, 0, r.err)
        changes = [c for c in self.typed["lin"] if c.split()[0] != "ls"]
        self.assertTrue(changes and all(c.split()[1] == "--dry-run" for c in changes), changes)
        self.assertEqual(changes[:3], ["new --dry-run ab-aa-lin-a", "enter --dry-run ab-aa-lin-a -- git fetch --quiet /home/u/wk/ws/optab/src " + local,
                                       "enter --dry-run ab-aa-lin-a -- git checkout --force --detach tier-base"])
        self.assertIn("==> ab-aa-lin-a: tier-base is resolved in ab-aa-lin-a when this is typed for real\n", r.err)
        self.assertIn("build --dry-run ab-aa-lin-a jsc-release-pgo --detach", changes)
        self.assertIn("bench --dry-run ab-aa-lin-a js3 --against ab-aa-lin-b --rounds %d --detach" % VARS["wk_bench_rounds"], changes)
        self.assertNotIn("before upstream's CMake PGO", r.err)

    def test_what_a_first_enter_prints_before_git_does_not_hide_the_commit(self):
        # moose, 2026-12-15: a workspace's first `wk enter` ran git-webkit's setup, whose text came before git's answer.
        self.noise = "Setup is currently being run on tier-base. This may result in undefined behavior.\nSetup succeeded!\n"
        self.heads = {"ab-aa-lin-a": A, "ab-aa-lin-b": B}
        r = self.w.wk("ab", "aa", A, B, "--suites", "js3", "--machines", "lin")
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("==> a: %s = %s\n" % (A, A), r.err)
        self.assertIn("a: ab-aa-lin-a at %s\n" % A, self.w.wk("ab", "aa", "--last", "--suites", "js3", "--machines", "lin").out)

    def test_a_commit_the_mirror_lacks_is_fetched_from_the_workspace_wk_ab_is_typed_in_on_every_machine(self):
        """tolken, 2026-12-08: an A/B of a branch's own commit, in no remote; typed in the workspace that holds it."""
        local = "2a0abfbb34d757a983208006d3b9aa1370398b22"
        self.fetchable, self.held = {local: local}, {"eng/fast": local, local[:12]: local}
        # Named by its branch (tolken, 2026-12-09, `eng/fast-stack-visitor`): resolved in jspi on desk, fetched by its sha.
        r = self.w.wk("ab", "aa", "eng/fast", B, "--suites", "js3", "--machines", "lin,mac", env={"WK_WORKSPACE": "jspi"})
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("==> ab-aa-lin-a: fetches %s from jspi on desk\n" % local, r.err)
        self.assertIn("==> a: eng/fast = %s\n" % local, r.err)
        fetches = [(m, c) for m, calls in self.typed.items() for c in calls if "fetch" in c]
        # Every arm workspace that lacks the commit fetches it (the A arms: B's commit is the mirror's): from desk over wk's
        # ssh (desk's own path), the sha by name.
        self.assertEqual(sorted(m for m, _ in fetches), ["lin", "mac"])
        self.assertTrue(all("git fetch --quiet" in c and local in c and "@desk:" in c and "/wk/ws/jspi/src" in c and "GIT_SSH_COMMAND=ssh -o BatchMode=yes" in c for _, c in fetches), fetches)
        self.assertEqual([c for c in self.typed["lin"] if c.startswith("enter ab-aa-lin-a -- git checkout")], ["enter ab-aa-lin-a -- git checkout --force --detach " + local])

    def test_a_fetch_on_the_same_machine_is_by_path_and_a_commit_nowhere_ends_it_naming_the_source(self):
        local = "2a0abfbb34d757a983208006d3b9aa1370398b22"
        self.fetchable, self.held = {local: local}, {local[:12]: local}
        # A short sha (tolken, 2026-12-09, `1e53dea67270`), which no fetch can name: resolved in jspi first.
        r = self.w.wk("ab", "aa", local[:12], B, "--suites", "js3", "--machines", "lin", on="lin", env={"WK_WORKSPACE": "jspi"})
        self.assertEqual(r.code, 0, r.err)
        fetches = [c for c in self.typed["lin"] if "fetch" in c]
        self.assertEqual(fetches, ["enter ab-aa-lin-a -- git fetch --quiet /home/u/wk/ws/jspi/src " + local])
        self.assertIn("==> a: %s = %s\n" % (local[:12], local), r.err)
        self.setUp()
        r = self.w.wk("ab", "aa", "no-such", B, "--suites", "js3", "--machines", "lin", env={"WK_WORKSPACE": "jspi"})
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: a: no-such names no commit in ab-aa-lin-a on lin (`git rev-parse --verify no-such^{commit}`)"
                                                              ", nor in jspi, where this is typed: nothing is queued"))

    def test_a_machine_a_benchmark_owns_is_not_read_and_the_ab_is_queued_behind_it(self):
        # tolken, 2026-12-11 (extra-tooling-issues.md 11): `wk doctor` refused beside a running benchmark ended `wk ab` unqueued.
        self.doctor = {"mac": Result(1, "", "error: a benchmark owns mac: sv-mac-a:bench:sp3 runs (task 7), and `wk doctor` would run beside it, "
                                            "in its numbers; `wk status --wait` is its end\n    --force crosses this\n")}
        r = self.w.wk("ab", "aa", A, B, "--suites", "js3", "--machines", "mac")
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("==> mac: a benchmark owns mac: sv-mac-a:bench:sp3 runs (task 7), and `wk doctor` would run beside it, in its numbers; "
                      "`wk status --wait` is its end; the A/B is queued behind it\n", r.err)
        self.assertEqual(self.typed["mac"][-1], "bench ab-aa-mac-a js3 --against ab-aa-mac-b --rounds %d --detach" % VARS["wk_bench_rounds"])

    def test_a_boards_row_that_did_not_answer_ssh_is_read_once_more_before_refusing(self):
        # moose, 2026-12-16 (TOOLING-ISSUES.md 3, 14): "rpi5 does not answer ssh" on a row, and fine a minute later.
        reads = []
        self.w.machines["lin"].on(("wk", "doctor"), lambda call: (reads.append(self.w.clock.now()), Result(4, "rpi5\n  unknown  image  rpi5 does not answer ssh\n")
                                                                  if len(reads) == 1 else Result(0, "rpi5\n  ok  image  rpi5-64bits-mesa 0123\n"))[1])
        r = self.w.wk("ab", "aa", A, B, "--suites", "js3", "--machines", "rpi5")
        self.assertEqual((r.code, len(reads), reads[1] - reads[0]), (0, 2, 15), r.err)
        self.assertIn("==> rpi5: a row did not answer; read again in 15 s\n==> rpi5: ready\n", r.err)
        reads.clear()
        self.w.machines["lin"].on(("wk", "doctor"), lambda call: (reads.append(1), Result(4, "rpi5\n  unknown  image  rpi5 does not answer ssh\n"))[1])
        r = self.w.wk("ab", "aa", A, B, "--suites", "js3", "--machines", "rpi5")
        self.assertEqual((r.code, len(reads)), (4, 2))
        self.assertIn("error: rpi5 is not ready (`wk doctor --on rpi5` on lin exited 4): nothing is queued", r.err)

    def test_a_machine_that_is_not_ready_ends_it_with_the_doctors_report_and_nothing_queued_anywhere(self):
        """The person, 2026-12-08: validate, then walk away confident it will work."""
        self.doctor = {"mac": Result(1, "mac\n  MISSING  lid  closed\n    fix: open it\n")}
        r = self.w.wk("ab", "aa", A, B, "--suites", "js3", "--machines", "lin,mac")
        self.assertEqual((r.code, r.err.splitlines()[-4:]), (1, ["error: mac is not ready (`wk doctor` on mac exited 1): nothing is queued", "mac", "  MISSING  lid  closed", "    fix: open it"]))
        self.assertEqual(self.typed, {}, "nothing typed on any machine: every machine is read first")
        self.assertEqual([x for x in self.read if x[1] == "doctor"], [("lin", "doctor"), ("mac", "doctor")])

    def test_rm_removes_every_arm_workspace_after_one_question(self):
        self.w.wk("ab", "aa", A, B, "--suites", "js3", "--machines", "lin,mac")
        self.typed.clear()
        for name in ("lin", "mac"):
            self.said = getattr(self, "said", {})
            self.said[(name, "ls", "")] = Result(0, "ab-aa-%s-a   %s   container   ready\nab-aa-%s-b   %s   container   ready\nother   %s   container   ready\n" % (name, name, name, name, name))
        r = self.w.wk("ab", "aa", "--rm", "--machines", "lin,mac", "--yes")
        self.assertEqual(r.code, 0, r.err)
        # Each arm's own tasks end first (extra-tooling-issues.md 8), then the workspace goes.
        self.assertEqual(self.typed["lin"], ["ls", "stop ab-aa-lin-a --yes", "rm ab-aa-lin-a --yes", "stop ab-aa-lin-b --yes", "rm ab-aa-lin-b --yes"])
        self.assertEqual(self.typed["mac"], ["ls", "stop ab-aa-mac-a --yes", "rm ab-aa-mac-a --yes", "stop ab-aa-mac-b --yes", "rm ab-aa-mac-b --yes"])
        r = self.w.wk("ab", "aa", "--rm", "--machines", "lin,mac", stdin="n\n", tty=True)
        self.assertEqual(r.code, 1)
        self.assertTrue(r.err.splitlines()[-1].endswith("[y/N] error: declined: nothing is changed"), r.err)

    def test_typed_again_it_makes_no_workspace_that_is_ready_checks_both_out_again_and_queues_the_builds_and_benches(self):
        # The person, 2026-12-06: "You shouldn't do anything manually!": a second `wk ab` is the same command.
        words = ("ab", "aa", A, B, "--suites", "js3", "--rounds", "3", "--machines", "lin")
        self.assertEqual(self.w.wk(*words).code, 0)
        first = self.typed.pop("lin")
        self.said = {("lin", "ls", ""): Result(0, "ab-aa-lin-a                 lin              container  ready      https://github.com/WebKit/WebKit.git\n"
                                                   "ab-aa-lin-b                 lin              container  creating\n")}
        r = self.w.wk(*words)
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(self.typed["lin"], [
            "ls", "enter ab-aa-lin-a -- git checkout --force --detach " + A,
            "new ab-aa-lin-b", "enter ab-aa-lin-b -- git checkout --force --detach " + B,     # half-made: `wk new` remakes it
            "build ab-aa-lin-a jsc-release-pgo --detach", "build ab-aa-lin-b jsc-release-pgo --detach",
            "bench ab-aa-lin-a js3 --against ab-aa-lin-b --rounds 3 --detach"])
        self.assertEqual(first, ["ls", "new ab-aa-lin-a", "enter ab-aa-lin-a -- git checkout --force --detach " + A] + self.typed["lin"][2:])
        # A machine whose `wk ls` fails queues nothing.
        self.typed.clear()
        self.said = {("lin", "ls", ""): Result(4, "", "cannot reach lin\n")}
        r = self.w.wk(*words)
        self.assertEqual((r.code, r.err.splitlines()[-1], self.typed["lin"]), (4, "error: lin: `wk ls` exited 4: cannot reach lin", ["ls"]))

    def test_the_machines_named_alone_every_suite_by_default_and_the_first_step_that_fails_ends_it(self):
        self.said = {("mac", "build", "ab-aa-mac-b"): Result(1, "", "error: ab-aa-mac-b is a workspace of another repository\n")}
        r = self.w.wk("ab", "aa", A, B, "--machines", "mac")
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: mac: `wk build ab-aa-mac-b jsc-release-pgo` exited 1; what was queued before it stays queued"))
        self.assertNotIn("lin", self.typed)
        self.assertEqual(self.typed["mac"][-1], "build ab-aa-mac-b jsc-release-pgo --detach")
        r = self.w.wk("ab", "aa", A)
        self.assertEqual(r.err, "error: an A/B needs two refs: `wk ab aa <ref-a> <ref-b>`, or `wk ab aa --wait` / `--last` for its report\n")
        self.assertEqual(self.w.wk("ab", "aa", A, B, "--suites", "nope").err, "error: no suite named nope: the suites are js3, js2, micro, sp2, sp3, motionmark\n")
        # With no --machines, every server: lin, mac and box; never a board, which needs its person (its medium, a boot).
        self.said = {}
        self.typed.clear()
        self.assertEqual(self.w.wk("ab", "aa", A, B, "--suites", "js3").code, 0)
        self.assertEqual(sorted(self.typed), ["box", "lin", "mac"])
        self.assertEqual([t for t in self.typed["lin"] if "rpi" in t], [])

    def test_a_build_of_the_preset_already_running_is_kept_and_the_chain_goes_on(self):
        # tolken, 2026-12-06: `wk ab ghf ...` typed again while a workspace's mac-release-pgo ran stopped at its `wk build`.
        self.said = {("mac", "build", "ab-aa-mac-b"): Result(2, "", "error: ab-aa-mac-b is already building (ab-aa-mac-b:build:mac-release-pgo)\n")}
        r = self.w.wk("ab", "aa", A, B, "--suites", "js3,sp3", "--rounds", "3", "--machines", "mac")
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("==> ab-aa-mac-b: jsc-release-pgo is already building: kept\n==> mac: wk build ab-aa-mac-a mac-release-pgo --detach\n", r.err)
        self.assertIn("==> ab-aa-mac-b: mac-release-pgo is already building: kept\n", r.err)
        self.assertEqual(self.typed["mac"][-2:], ["bench ab-aa-mac-a js3 --against ab-aa-mac-b --rounds 3 --detach",
                                                  "bench ab-aa-mac-a sp3 --against ab-aa-mac-b --rounds 3 --detach"])

    def test_typed_again_a_bench_still_queued_is_kept_and_not_queued_twice(self):
        # tolken, 2026-12-06: the first `wk ab ghf`'s benches sat queued behind the builds; a second would double the night.
        words = ("ab", "aa", A, B, "--suites", "js3,sp3", "--rounds", "3", "--machines", "mac")
        self.assertEqual(self.w.wk(*words).code, 0)
        self.typed.clear()
        self.live = [("ab-aa-mac-a:build:mac-release-pgo:gen", "running"), ("ab-aa-mac-a:bench:js3", "queued"), ("ab-aa-mac-a:bench:sp3", "done")]
        r = self.w.wk(*words)
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("==> ab-aa-mac-a: bench js3 is already queued: kept\n", r.err)
        self.assertEqual([t for t in self.typed["mac"] if t.startswith("bench")], ["bench ab-aa-mac-a sp3 --against ab-aa-mac-b --rounds 3 --detach"])
        self.assertIn(("mac", "status ab-aa-mac-a --json"), self.read)

    def test_wait_waits_for_each_machines_chain_and_the_report_is_each_suites_latest_summary_a_failure_in_its_place(self):
        self.said = {("mac", "bench", "ab-aa-mac-a"): Result(0, "ab-aa-mac-a:bench:js3, JetStream 3 in jsc\nResults ARE NOT significant\ndirectory: /x\n"),
                     ("lin", "status", "ab-aa-lin-b"): Result(1, "ab-aa-lin-b:build:jsc-release-pgo failed 1m ago\n"),
                     ("lin", "bench", "ab-aa-lin-a"): Result(1, "", "error: ab-aa-lin-a has no benchmark run of js3: `wk bench ab-aa-lin-a js3` makes one\n")}
        self.heads = {"ab-aa-lin-a": A, "ab-aa-lin-b": B, "ab-aa-mac-a": A, "ab-aa-mac-b": B}
        r = self.w.wk("ab", "aa", "--wait", "--suites", "js3", "--machines", "lin,mac")
        self.assertEqual(r.code, 1, r.out)
        self.assertEqual(self.typed["mac"], ["status ab-aa-mac-a --wait", "status ab-aa-mac-b --wait", "bench ab-aa-mac-a js3 --last"])
        self.assertEqual(r.out, "== lin\nab-aa-lin-b:build:jsc-release-pgo failed 1m ago\n"
                                "lin: the chain of ab-aa-lin-b did not end measured (`wk status ab-aa-lin-b --on lin` says how)\n"
                                "ab-aa-lin-b: the end of its latest task's log (`wk status ab-aa-lin-b --log --on lin`):\n"
                                "    | ab-aa-lin-b:build:jsc-release-pgo failed 1m ago\n"
                                "a: ab-aa-lin-a at %s\nb: ab-aa-lin-b at %s\n-- js3\n" % (A, B) +
                                "no result: error: ab-aa-lin-a has no benchmark run of js3: `wk bench ab-aa-lin-a js3` makes one\n"
                                "== mac\na: ab-aa-mac-a at %s\nb: ab-aa-mac-b at %s\n-- js3\n" % (A, B) + "ab-aa-mac-a:bench:js3, JetStream 3 in jsc\nResults ARE NOT significant\ndirectory: /x\n")
        self.said.pop(("lin", "status", "ab-aa-lin-b"))
        self.said[("lin", "bench", "ab-aa-lin-a")] = Result(0, "ab-aa-lin-a:bench:js3\nNOT MEASURED: two legs were void, and a run with a void leg is no result\ndirectory: /y\n")
        r = self.w.wk("ab", "aa", "--last", "--suites", "js3", "--machines", "lin")
        self.assertEqual((r.code, r.out), (1, "== lin\na: ab-aa-lin-a at %s\nb: ab-aa-lin-b at %s\n-- js3\nab-aa-lin-a:bench:js3\nNOT MEASURED: two legs were void, and a run with a void leg is no result\ndirectory: /y\n" % (A, B)))
        self.assertEqual(self.typed["lin"][-1], "bench ab-aa-lin-a js3 --last")
        self.said[("lin", "bench", "ab-aa-lin-a")] = Result(0, "ab-aa-lin-a:bench:js3\nResults ARE significant\ndirectory: /y\n")
        self.assertEqual(self.w.wk("ab", "aa", "--last", "--suites", "js3", "--machines", "lin").code, 0)

    def test_wait_last_and_rm_without_machines_go_to_the_machines_whose_workspaces_the_controller_lists(self):
        # moose, 2026-12-15: `wk ab aa --wait` after `wk ab --machines rpi5` waited on moose and tolken, which held no aa.
        for ws in ("ab-aa-rpi5-a", "ab-aa-rpi5-b"):
            self.w.reserve(ws, "lin")
        self.said = {("lin", "bench", "ab-aa-rpi5-a"): Result(0, "ab-aa-rpi5-a:bench:js3\nResults ARE NOT significant\ndirectory: /x\n")}
        self.heads = {"ab-aa-rpi5-a": A, "ab-aa-rpi5-b": B}
        r = self.w.wk("ab", "aa", "--wait", "--suites", "js3")
        self.assertEqual((r.code, sorted(self.typed)), (0, ["lin"]), r.err)
        self.assertEqual(self.typed["lin"], ["status ab-aa-rpi5-a --wait", "status ab-aa-rpi5-b --wait", "bench ab-aa-rpi5-a js3 --last --on rpi5"])
        self.assertEqual(r.out.splitlines()[0], "== rpi5")
        self.typed.clear()
        self.said[("lin", "ls", "")] = Result(0, "ab-aa-rpi5-a   lin   container   ready\nab-aa-rpi5-b   lin   container   ready\n")
        r = self.w.wk("ab", "aa", "--rm", "--yes")
        self.assertEqual((r.code, self.typed), (0, {"lin": ["ls", "stop ab-aa-rpi5-a --yes", "rm ab-aa-rpi5-a --yes", "stop ab-aa-rpi5-b --yes", "rm ab-aa-rpi5-b --yes"]}), r.err)
        r = self.w.wk("ab", "nope", "--last")
        self.assertEqual((r.code, r.err), (1, "error: no machine holds a workspace of nope (none named ab-nope-<machine>-a): `wk ab nope <ref-a> <ref-b>` queues it\n"))

    def test_where_either_arm_is_before_upstreams_cmake_pgo_both_arms_build_and_measure_the_plain_presets(self):
        # The person, 2026-12-06: "Do not apply pgo to 2.46, only to 2.52 onward".
        self.before = {B}
        r = self.w.wk("ab", "aa", A, B, "--suites", "js3,sp3", "--rounds", "3", "--machines", "mac,rpi5")
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(self.typed["mac"][5:], [
            "build ab-aa-mac-a jsc-release --detach", "build ab-aa-mac-b jsc-release --detach",
            "build ab-aa-mac-a mac-release --detach", "build ab-aa-mac-b mac-release --detach",
            "bench ab-aa-mac-a js3 --against ab-aa-mac-b --rounds 3 --detach --preset jsc-release",
            "bench ab-aa-mac-a sp3 --against ab-aa-mac-b --rounds 3 --detach --preset mac-release"])
        self.assertEqual(self.typed["lin"][5:], [
            "build ab-aa-rpi5-a image-rpi5-64 --detach", "board flash rpi5 ab-aa-rpi5-a --slot a --detach",
            "build ab-aa-rpi5-b image-rpi5-64 --detach", "board flash rpi5 ab-aa-rpi5-b --slot b --detach",
            "build ab-aa-rpi5-a wpe-release --detach --on rpi5", "build ab-aa-rpi5-b wpe-release --detach --on rpi5",
            "bench ab-aa-rpi5-a js3 --against ab-aa-rpi5-b --rounds 3 --detach --preset wpe-release --on rpi5",
            "bench ab-aa-rpi5-a sp3 --against ab-aa-rpi5-b --rounds 3 --detach --preset wpe-release --on rpi5"])
        self.assertIn("==> mac: %s is before upstream's CMake PGO (94556bd2): both arms measure jsc-release, mac-release\n" % B, r.err)
        self.assertIn(("mac", "enter ab-aa-mac-b -- git merge-base --is-ancestor 94556bd2d2ae842db20073afba23f52412dc6d81 " + B), self.read)

    # K21b-8: a bench board in --machines is measured from its builder (lin).
    def test_a_boards_chain_is_on_its_builder_with_on_the_board_and_a_32_bit_boards_preset_is_the_plain_one(self):
        r = self.w.wk("ab", "aa", A, B, "--suites", "js3,sp3", "--rounds", "3", "--machines", "rpi5,rpi3,lin")
        self.assertEqual(r.code, 0, r.err)
        self.assertNotIn("rpi5", self.typed)
        self.assertEqual(self.typed["lin"], [
            "ls", "new ab-aa-rpi5-a", "enter ab-aa-rpi5-a -- git checkout --force --detach " + A, "new ab-aa-rpi5-b", "enter ab-aa-rpi5-b -- git checkout --force --detach " + B,
            "build ab-aa-rpi5-a image-rpi5-64 --detach", "board flash rpi5 ab-aa-rpi5-a --slot a --detach",
            "build ab-aa-rpi5-b image-rpi5-64 --detach", "board flash rpi5 ab-aa-rpi5-b --slot b --detach",
            "build ab-aa-rpi5-a wpe-release-pgo --detach --on rpi5", "build ab-aa-rpi5-b wpe-release-pgo --detach --on rpi5",
            "bench ab-aa-rpi5-a js3 --against ab-aa-rpi5-b --rounds 3 --detach --on rpi5", "bench ab-aa-rpi5-a sp3 --against ab-aa-rpi5-b --rounds 3 --detach --on rpi5",
            "ls", "new ab-aa-rpi3-a", "enter ab-aa-rpi3-a -- git checkout --force --detach " + A, "new ab-aa-rpi3-b", "enter ab-aa-rpi3-b -- git checkout --force --detach " + B,
            "build ab-aa-rpi3-a image-rpi3-32 --detach", "board flash rpi3 ab-aa-rpi3-a --slot a --detach",
            "build ab-aa-rpi3-b image-rpi3-32 --detach", "board flash rpi3 ab-aa-rpi3-b --slot b --detach",
            "build ab-aa-rpi3-a wpe-release --detach --on rpi3", "build ab-aa-rpi3-b wpe-release --detach --on rpi3",
            "bench ab-aa-rpi3-a js3 --against ab-aa-rpi3-b --rounds 3 --detach --on rpi3", "bench ab-aa-rpi3-a sp3 --against ab-aa-rpi3-b --rounds 3 --detach --on rpi3",
            "ls", "new ab-aa-lin-a", "enter ab-aa-lin-a -- git checkout --force --detach " + A, "new ab-aa-lin-b", "enter ab-aa-lin-b -- git checkout --force --detach " + B,
            "build ab-aa-lin-a jsc-release-pgo --detach", "build ab-aa-lin-b jsc-release-pgo --detach", "bench ab-aa-lin-a js3 --against ab-aa-lin-b --rounds 3 --detach"])
        self.assertIn(("lin", "status ab-aa-rpi5-a --json"), self.read)
        self.assertIn("==> lin: wk build ab-aa-rpi5-a wpe-release-pgo --detach --on rpi5\n", r.err)

    def test_the_report_reads_a_boards_runs_on_its_builder(self):
        self.said = {("lin", "bench", "ab-aa-rpi5-a"): Result(0, "ab-aa-rpi5-a:bench:js3, JetStream 3 in jsc, the shell, of wpe-release-pgo on rpi5\n"
                                                             "Results ARE significant\ndirectory: /x\n"),
                     ("lin", "status", "ab-aa-rpi5-b"): Result(1, "ab-aa-rpi5-b:build:wpe-release-pgo:collect failed 1m ago\n")}
        self.heads = {"ab-aa-rpi5-a": A, "ab-aa-rpi5-b": B}
        r = self.w.wk("ab", "aa", "--wait", "--suites", "js3", "--machines", "rpi5")
        self.assertEqual(r.code, 1, r.out)
        self.assertEqual(self.typed["lin"], ["status ab-aa-rpi5-a --wait", "status ab-aa-rpi5-b --wait", "status ab-aa-rpi5-b --log", "bench ab-aa-rpi5-a js3 --last --on rpi5"])
        # `wk status --wait` streams its last line (the failed task) into the report, as the real one does on a terminal;
        # then the end of the failing task's log (TOOLING-ISSUES.md 13).
        self.assertEqual(r.out, "== rpi5\nab-aa-rpi5-b:build:wpe-release-pgo:collect failed 1m ago\n"
                                "rpi5: the chain of ab-aa-rpi5-b did not end measured (`wk status ab-aa-rpi5-b --on lin` says how)\n"
                                "ab-aa-rpi5-b: the end of its latest task's log (`wk status ab-aa-rpi5-b --log --on lin`):\n"
                                "    | ab-aa-rpi5-b:build:wpe-release-pgo:collect failed 1m ago\n"
                                "a: ab-aa-rpi5-a at %s, image none\nb: ab-aa-rpi5-b at %s, image none\n-- js3\n" % (A, B) +
                                "ab-aa-rpi5-a:bench:js3, JetStream 3 in jsc, the shell, of wpe-release-pgo on rpi5\nResults ARE significant\ndirectory: /x\n")
        self.said.pop(("lin", "status", "ab-aa-rpi5-b"))
        self.assertEqual(self.w.wk("ab", "aa", "--last", "--suites", "js3", "--machines", "rpi5").code, 0)


class ABoardsChainThroughTheCommands(unittest.TestCase):
    def test_typed_on_the_workstation_it_is_forwarded_to_the_builder_whose_queue_holds_the_three_task_builds_and_the_benches_after_them(self):
        # The board is read first (`wk doctor --on rpi5` on its builder, ready here); off, it would end wk ab unqueued.
        # Nothing else of the chain reads it before its tasks run (the collection holds it first).
        w = world(confs=BOARDS)
        w.machines["rpi5"].down = True
        for ws in ("ab-aa-rpi5-a", "ab-aa-rpi5-b"):
            w.workspace(ws, on="lin")
        w.machines["lin"].on(("wk", "doctor"), "rpi5\n  ok  image  rpi5-64bits-mesa 0123\n")
        w.machines["lin"].on(("wk", "enter"), lambda call: call.argv[-1][:40] + "\n" if "rev-parse" in call.argv else "")
        r = w.wk("ab", "aa", A, B, "--machines", "rpi5", "--suites", "js3,sp3", "--rounds", "3")
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("[lin] wk build ab-aa-rpi5-a wpe-release-pgo --detach --on rpi5", r.calls)
        # Each arm's image built and flashed into its slot first (K21b-23), then the PGO chains, then the benches after
        # the flashes and the builds.
        self.assertEqual([(t["label"], t["group"], t["dependencies"]) for t in sorted(w.pueue["lin"].tasks.values(), key=lambda t: t["id"])], [
            ("ab-aa-rpi5-a:build:image-rpi5-64", "build", []), ("ab-aa-rpi5-a:flash:rpi5", "rpi5", [0]),
            ("ab-aa-rpi5-b:build:image-rpi5-64", "build", []), ("ab-aa-rpi5-b:flash:rpi5", "rpi5", [2]),
            ("ab-aa-rpi5-a:build:wpe-release-pgo:gen", "build", [0, 1]), ("ab-aa-rpi5-a:build:wpe-release-pgo:collect", "rpi5", [4]),
            ("ab-aa-rpi5-a:build:wpe-release-pgo:use", "build", [5]),
            ("ab-aa-rpi5-b:build:wpe-release-pgo:gen", "build", [2, 3]), ("ab-aa-rpi5-b:build:wpe-release-pgo:collect", "rpi5", [7]),
            ("ab-aa-rpi5-b:build:wpe-release-pgo:use", "build", [8]),
            ("ab-aa-rpi5-a:bench:js3", "rpi5", [1, 4, 5, 6, 3, 7, 8, 9]), ("ab-aa-rpi5-a:bench:sp3", "rpi5", [1, 4, 5, 6, 3, 7, 8, 9])])
        self.assertEqual(added(w, "lin")[10:], [["timeout", "--foreground", "--kill-after=60", str(VARS["wk_board_task_wait"]), "/home/u/wk/bin/wk", "bench", "ab-aa-rpi5-a", suite,
                                                "--preset", "wpe-release-pgo", "--rounds", "3", "--against", "ab-aa-rpi5-b", "--on", "rpi5"] for suite in ("js3", "sp3")])

import json
import unittest

from tests.killpoints import converges, dry_run_is_the_plan
from tests.pueue import world
from wk.core.machine import Result
from wk.core import act
from wk.tasks import status
from wk.core.seams import Task

PUEUE = "/home/u/wk/cache/pueue-4.0.5/pueue --config /home/u/wk/pueue/pueue.yml"


def row(state, **more):
    return dict({"id": 0, "label": "x:build:jsc-release", "group": "build", "state": state, "rc": None, "age": 65, "silent": None}, **more)


class TestRows(unittest.TestCase):
    def test_a_live_task_and_the_last_under_each_label_are_rows_and_older_endings_are_not(self):
        tasks = [Task(0, "x:build:a", "build", "failed", "", 2, 100.0), Task(1, "x:build:a", "build", "done", "", 0, 400.0),
                 Task(2, "x:test:a", "default", "running", "", None, 940.0), Task(3, "y:build:a", "build", "queued", "", None, 990.0)]
        self.assertEqual(status.rows(tasks, lambda: {2: 12.9}, 1000.0),
                         [{"id": 1, "label": "x:build:a", "group": "build", "state": "done", "rc": 0, "age": 600, "silent": None, "busy": None, "after": []},
                          {"id": 2, "label": "x:test:a", "group": "default", "state": "running", "rc": None, "age": 60, "silent": 12, "busy": None, "after": []},
                          {"id": 3, "label": "y:build:a", "group": "build", "state": "queued", "rc": None, "age": 10, "silent": None, "busy": None, "after": []}])

    def test_log_ages_are_not_asked_for_when_nothing_runs(self):
        self.assertEqual(len(status.rows([Task(0, "x", "build", "done", "", 0, 1.0)], None, 2.0)), 1)

    def test_silence_is_running_until_1800_s_then_stalled(self):
        run = [Task(0, "x", "build", "running", "", None, 0.0)]
        self.assertEqual([status.rows(run, lambda: {0: s}, 5000.0)[0]["state"] for s in (0, 1799.9, 1800, 9000)], ["running", "running", "stalled", "stalled"])

    def test_a_workspaces_tasks_are_those_whose_labels_first_field_is_its_name(self):
        tasks = [Task(i, label, "default", "done", "") for i, label in enumerate(("x:build:a", "xy:build:a", "x", "y:test:x"))]
        self.assertEqual([t.id for t in tasks if t.ws == "x"], [0, 2])


class TestCode(unittest.TestCase):
    def test_the_exit_code_of_each_state(self):
        self.assertEqual([status.code([row(s)]) for s in ("queued", "running", "stalled", "failed", "killed", "done")], [2, 2, 3, 1, 1, 0])

    def test_idle_is_0(self):
        self.assertEqual(status.code([]), 0)

    def test_what_is_live_outranks_how_older_runs_ended(self):
        self.assertEqual((status.code([row("failed"), row("running")]), status.code([row("failed"), row("stalled"), row("running")])), (2, 3))

    def test_with_nothing_live_a_workspaces_outcome_is_its_latest_tasks_whatever_its_preset(self):
        killed, built = row("killed", id=0, label="x:build:jsc-release"), row("done", id=3, label="x:build:jsc-debug")
        self.assertEqual((status.code([killed, built]), status.code([built, row("failed", id=4, label="x:test:jsc-debug")])), (0, 1))

    def test_on_the_server_each_workspace_counts_and_the_worst_of_them_is_the_code(self):
        self.assertEqual(status.code([row("failed", id=0, label="x:build:a"), row("done", id=1, label="y:build:a")]), 1)


class TestLine(unittest.TestCase):
    def test_a_line_is_the_label_the_state_and_the_age(self):
        self.assertEqual(status.line(row("running")), "x:build:jsc-release            running  1m05s")
        self.assertEqual(status.line(row("queued", age=7300)), "x:build:jsc-release            queued   2h01m")

    def test_an_ended_task_says_how_long_ago_and_a_failed_one_its_exit_code(self):
        self.assertEqual(status.line(row("done", rc=0)), "x:build:jsc-release            done     1m05s ago")
        self.assertEqual(status.line(row("failed", rc=2)), "x:build:jsc-release            failed   1m05s ago, exit 2")
        self.assertEqual(status.line(row("killed")), "x:build:jsc-release            killed   1m05s ago")

    def test_what_a_task_waits_for_is_said_after_its_state(self):
        self.assertEqual(status.line(row("queued", after=["x:build:a:gen"])), "x:build:jsc-release            queued   after x:build:a:gen, 1m05s")
        self.assertEqual(status.rows([Task(0, "x:build:a:gen", "build", "running", "", None, 1.0), Task(1, "x:build:a:use", "build", "queued", "", None, 1.0, (0, 7))],
                                     lambda: {0: 1}, 2.0)[1]["after"], ["x:build:a:gen", "7"])   # an id no row has left is said as its id

    def test_a_pgo_builds_chain_reads_as_each_task_after_the_one_before_from_pueues_dependencies(self):
        w = world(here="lin")
        w.workspace("x", on="lin")
        self.assertEqual(w.wk("build", "x", "jsc-release-pgo", "--detach").code, 0)
        self.assertEqual([t["dependencies"] for t in w.pueue["lin"].tasks.values()], [[], [0], [1]])     # pueue's JSON
        r = w.wk("status", "x")
        self.assertEqual(r.out.splitlines(), ["x:build:jsc-release-pgo:gen    running  0m00s",
                                              "x:build:jsc-release-pgo:collect queued   after x:build:jsc-release-pgo:gen, 0m00s",
                                              "x:build:jsc-release-pgo:use    queued   after x:build:jsc-release-pgo:collect, 0m00s"])

    def test_silence_is_said_from_300_s(self):
        self.assertEqual([status.line(row("running", silent=s))[40:] for s in (299, 300)], ["1m05s", "1m05s, silent for 300s"])
        self.assertEqual(status.line(row("stalled", silent=1900))[40:], "1m05s, silent for 1900s")

    def test_a_log_is_normalised_to_what_a_terminal_would_show(self):
        self.assertEqual(act.normalise("cmake\r\n[1/3] a\r[2/3] b\r[3/3] c\nFAILED\n"), "cmake\n[3/3] c\nFAILED\n")


def busy():
    w = world()
    w.workspace("x")
    w.workspace("y")
    w.wk("build", "x", "jsc-release", "--detach")
    w.wk("build", "y", "gtk-debug", "--detach")
    return w


class TestStatus(unittest.TestCase):
    def test_on_a_server_it_lists_that_servers_tasks_and_exits_2_while_one_is_busy(self):
        w = busy()
        w.clock.sleep(125)
        r = w.wk("status")
        self.assertEqual((r.code, r.out, r.err, r.effects), (2, "x:build:jsc-release            running  2m05s\n"
                                                                "y:build:gtk-debug              queued   2m05s\n", "", []))

    def test_a_workspace_names_its_own_tasks_only(self):
        r = busy().wk("status", "y")
        self.assertEqual((r.code, r.out), (2, "y:build:gtk-debug              queued   0m00s\n"))

    def test_idle_is_0_and_says_so(self):
        r = world().wk("status")
        self.assertEqual((r.code, r.out, r.err), (0, "", "==> no tasks on lin\n"))

    def test_a_failed_build_is_1_until_the_next_run_under_its_label_ends_well(self):
        w = busy()
        w.pueue["lin"].finish(0, rc=1)
        w.wk("build", "y", "--kill")
        r = w.wk("status")
        self.assertEqual((r.code, r.out), (1, "x:build:jsc-release            failed   0m00s ago, exit 1\n"
                                              "y:build:gtk-debug              killed   0m00s ago\n"))
        w.wk("build", "x", "--detach")
        w.pueue["lin"].finish(2)
        self.assertEqual((w.wk("status", "x").code, w.wk("status", "x").out), (0, "x:build:jsc-release            done     0m00s ago\n"))

    def test_a_silent_build_is_warned_about_from_300_s_and_stalled_and_3_from_1800_s(self):
        w = busy()
        w.clock.sleep(400)
        r = w.wk("status", "x")
        self.assertEqual((r.code, r.out, r.err), (2, "x:build:jsc-release            running  6m40s, silent for 400s\n",
                                                  "warning: x:build:jsc-release has printed nothing for 400s: after 1800s it is called stalled, unless the machine works meanwhile\n"))
        w.clock.sleep(1500)
        w.pueue["lin"].grew[0] = w.clock.now() - 20
        self.assertEqual(w.wk("status", "x").out, "x:build:jsc-release            running  31m40s\n")
        w.clock.sleep(1780)
        r = w.wk("status", "x")
        self.assertEqual((r.code, r.out, r.err), (3, "x:build:jsc-release            stalled  1h01m, silent for 1800s\n", ""))

    def test_a_silent_build_is_not_stalled_while_a_process_works_on_the_machine(self):
        w = busy()
        w.clock.sleep(1800)
        w.pueue["lin"].cpu = {"ld.lld": 1, "ninja": 0}
        r = w.wk("status", "x")
        self.assertEqual((r.code, r.out, r.err), (2, "x:build:jsc-release            running  30m00s, silent for 1800s, ld.lld at 100%\n",
                                                  "warning: x:build:jsc-release has printed nothing for 1800s: after 1800s it is called stalled, unless the "
                                                  "machine works meanwhile\n"))
        w.pueue["lin"].cpu = {"tailscaled": 0}
        self.assertEqual((w.wk("status", "x").code, w.wk("status", "x").out[31:38]), (3, "stalled"))
        w.pueue["lin"].cpu = {"ld.lld": 1}
        self.assertEqual(w.wk("status", "x", "--json").out.count('"busy": ["ld.lld", 100]'), 1)

    def test_what_gained_the_most_cpu_between_two_listings(self):
        before = "  PID     TIME COMMAND\n    1 00:00:01 init\n  100 1-02:03:04 ld.lld\n  200 00:10:00 ninja\n"
        after = "  PID     TIME COMMAND\n    1 00:00:01 init\n  100 1-02:03:05 ld.lld\n  200 00:10:00 ninja\n  300 00:00:00 ps\n"
        self.assertEqual(status.gained(before, after, 1), ("ld.lld", 100))
        self.assertEqual(status.gained(before, after, 2), ("ld.lld", 50))
        self.assertEqual(status.gained(before, before, 1), None, "nothing gained")
        self.assertEqual(status.gained(before, "garbage\nx y\n", 1), None, "not ps's")
        self.assertEqual(status.gained("  PID     TIME COMMAND\n  5 00:00.50 kernel_task\n", "  PID     TIME COMMAND\n  5 00:01.25 kernel_task\n", 1),
                         ("kernel_task", 75), "a Mac's TIME")

    def test_json_is_one_object_of_rows_with_their_server(self):
        r = busy().wk("status", "x", "--json")
        self.assertEqual((r.code, json.loads(r.out)), (2, {"tasks": [
            {"server": "lin", "id": 0, "label": "x:build:jsc-release", "group": "build", "state": "running", "rc": None, "age": 0, "silent": 0, "busy": None, "after": []}]}))

    def test_wait_blocks_in_one_pueue_wait_while_busy_and_reports_what_it_became(self):
        w = busy()
        w.clock.after(95, lambda: w.pueue["lin"].finish(0, rc=2))
        r = w.wk("status", "x", "--wait")
        self.assertEqual((r.code, r.out, w.clock.now()), (1, "x:build:jsc-release            failed   0m00s ago, exit 2\n", 1096.0))
        # One client blocks through the 95 s, polling the daemon from inside itself: no `pueue status` a poll.
        self.assertEqual([c for c in r.calls if "wait" in c or "status" in c],
                         ["[lin] %s status --json" % PUEUE, "[lin] %s wait --quiet 0" % PUEUE] + ["[lin] %s status --json" % PUEUE] * 3)

    def test_wait_exits_with_how_the_tasks_it_waited_on_ended_not_with_a_later_task_that_failed_before(self):
        # Measured: `wk status img --wait` exited 1 after its image build had ended well, as a flash of the workspace's,
        # added after the build, had failed before it ended.
        w = busy()
        w.pueue["lin"].client.add(["true"], "x:flash:rpi5", "pi")
        w.pueue["lin"].finish(2, rc=1)
        w.clock.after(95, lambda: w.pueue["lin"].finish(0))
        r = w.wk("status", "x", "--wait")
        self.assertEqual((r.code, r.out), (0, "x:build:jsc-release            done     0m00s ago\n"
                                              "x:flash:rpi5                   failed   1m36s ago, exit 1\n"))
        self.assertEqual(w.wk("status", "x").code, 1)

    def test_wait_returns_at_the_first_task_it_waited_on_that_fails_with_the_rest_still_queued(self):
        # tolken, 2026-12-10 (extra-tooling-issues.md 10): a wait went on behind what was queued after the failed chain.
        w = busy()
        w.clock.after(95, lambda: w.pueue["lin"].finish(0, rc=2))
        r = w.wk("status", "--wait")
        self.assertEqual((r.code, r.out, r.err, w.clock.now()), (1, "x:build:jsc-release            failed   0m00s ago, exit 2\n"
                                                                    "y:build:gtk-debug              running  0m00s\n",
                                                                    "==> a task waited on did not end well; y:build:gtk-debug still queued or running\n", 1096.0))

    def test_a_group_pueue_paused_is_said_and_start_starts_it(self):
        # tolken, 2026-12-10 (extra-tooling-issues.md 7): the build group paused after a task a full disk killed, the
        # tasks behind it "queued" for an hour, and no wk command for it.
        w = busy()
        w.pueue["lin"].finish(0, rc=1)
        state = w.pueue["lin"].state
        state["groups"]["build"]["status"] = "Paused"
        w.pueue["lin"].save(state)
        r = w.wk("status")
        self.assertEqual((r.code, r.err), (2, "warning: the group build is paused (by pueue: wk never pauses one), and nothing queued in it starts: "
                                              "`wk status --start` starts it\n"))
        r = w.wk("status", "--start")
        self.assertEqual((r.code, r.err), (2, "==> started the group build, which pueue had paused\n"))
        self.assertEqual([e.replace(PUEUE, "pueue") for e in r.effects], ["[lin] pueue start --group build"])
        self.assertIn("y:build:gtk-debug              running", r.out)

    def test_wait_reads_the_rows_every_300_s_and_stops_waiting_for_a_task_that_stalls(self):
        w = busy()
        r = w.wk("status", "x", "--wait")
        self.assertEqual((r.code, w.clock.now(), sum("wait --quiet 0" in c for c in r.calls)), (3, 2800.0, 6))

    def test_log_prints_the_end_of_the_latest_log_normalised_then_the_rows(self):
        w = busy()
        w.pueue["lin"].finish(0, rc=1, log="".join("line %d\n" % n for n in range(150)) + "[1/9] a\r[2/9] b\nFAILED: b.o\n")
        r = w.wk("status", "x", "--log")
        lines = r.out.splitlines()
        self.assertEqual((r.code, len(lines), lines[0], lines[-3:]),
                         (1, 101, "line 52", ["[2/9] b", "FAILED: b.o", "x:build:jsc-release            failed   0m00s ago, exit 1"]))

    def test_a_task_that_never_ran_for_a_failed_one_before_it_is_said_so_and_log_reads_the_one_that_ran(self):
        # moose, 2026-12-16 (TOOLING-ISSUES.md 13): `wk status aa-rpi5-a --log` failed on the bench's log, which pueue never
        # made, and the collection's had to be found by hand.
        w = busy()
        w.pueue["lin"].client.add(["true"], "x:bench:js3", "build", after=[0])
        w.pueue["lin"].finish(0, rc=1, log="collect: NOT BUILT\n")
        r = w.wk("status", "x", "--log")
        self.assertEqual((r.code, r.out), (1, "collect: NOT BUILT\n"
                                              "x:build:jsc-release            failed   0m00s ago, exit 1\n"
                                              "x:bench:js3                    failed   after x:build:jsc-release, 0m00s ago, not run: a task it waited for did not succeed\n"))

    def test_follow_streams_the_latest_task_until_it_ends_then_reports(self):
        w = busy()
        w.pueue["lin"].ending(0, "[9/9] jsc\n")
        r = w.wk("status", "x", "--follow")
        self.assertEqual((r.code, r.out), (0, "[9/9] jsc\nx:build:jsc-release            done     0m00s ago\n"))
        self.assertIn("[lin] %s follow 0" % PUEUE, r.calls)

    def test_log_and_follow_need_a_workspace_and_one_that_has_run_something(self):
        w = busy()
        w.workspace("z")
        for flag in ("--log", "--follow"):
            r = w.wk("status", flag)
            self.assertEqual((r.code, r.err.splitlines()[0]), (1, "error: --log and --follow read one workspace's task: name the workspace"))
            r = w.wk("status", "z", flag)
            self.assertEqual((r.code, r.err), (1, "error: z has run no task: `wk build z <preset>` starts one\n"))

    def test_off_a_server_with_no_workspace_named_it_is_typed_on_every_server_that_holds_one_and_exits_with_the_worst(self):
        for here in ("desk", "vault"):
            w = world(here=here)
            w.workspace("x", on="lin")
            w.workspace("y", on="mac")
            w.workspace("z", on="mac")
            r = w.wk("status", "--json")
            self.assertEqual((r.code, r.calls[:2], [c for c in r.calls if "] wk " in c]),
                             (0, ["[%s] tailscale ip -4 vault" % here, "[vault] GET /ws"], ["[lin] wk status --json", "[mac] wk status --json"]))
            w.machines["mac"].on(("wk",), Result(2))
            self.assertEqual(w.wk("status").code, 2)
            w.machines["lin"].down = True
            self.assertEqual(w.wk("status").code, 4)

    def test_off_a_server_when_no_server_holds_a_workspace_it_says_so(self):
        r = world(here="desk").wk("status")
        self.assertEqual((r.code, r.err), (0, "==> no server holds a workspace: `wk new <ws> --on <server>` makes one\n"))

    def test_off_a_server_a_workspaces_status_is_its_servers(self):
        w = world(here="desk")
        w.workspace("x", on="lin")
        self.assertEqual(w.wk("status", "x").calls[2], "[lin] wk status x")


class TestStop(unittest.TestCase):
    def test_it_asks_once_naming_the_tasks_then_removes_the_queued_and_kills_the_running(self):
        w = busy()
        r = w.wk("stop", "--tasks", stdin="y\n", tty=True)
        self.assertEqual((r.code, r.err), (0, "kill 2 task(s) on lin (x:build:jsc-release, y:build:gtk-debug)? [y/N] "))
        self.assertEqual([e.replace(PUEUE, "pueue") for e in r.effects], ["[lin] pueue remove 1", "[lin] pueue kill --signal sigterm 0"])
        self.assertEqual([(t["label"], t["status"]["Done"]["result"]) for t in w.pueue["lin"].tasks.values()], [("x:build:jsc-release", "Killed")])

    def test_queued_tasks_another_depends_on_are_removed_with_their_dependants_in_one_call(self):
        # tolken, 2026-12-06 17:45: `pueue remove 44` alone failed ("The command failed for tasks: 44": 45 and 46 were
        # --after 44), and `wk stop` ended 1 having removed nothing.
        w = world(here="lin")
        w.workspace("x", on="lin")
        self.assertEqual(w.wk("build", "x", "jsc-release-pgo", "--detach").code, 0)      # gen runs; collect after it, use after collect
        client = w.pueue["lin"].client
        self.assertEqual(w.machines["lin"].act(client.argv("remove", "1")).rc, 1, "the fake refuses as pueue 4.0.5 does")
        r = w.wk("stop", "--tasks", "--yes")
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual([e.replace(PUEUE, "pueue") for e in r.effects], ["[lin] pueue remove 1 2", "[lin] pueue kill --signal sigterm 0"])
        self.assertEqual([(t["label"], t["status"]["Done"]["result"]) for t in w.pueue["lin"].tasks.values()],
                         [("x:build:jsc-release-pgo:gen", "Killed")])

    def test_a_workspace_named_its_tasks_alone_are_killed(self):
        # tolken, 2026-12-10 (extra-tooling-issues.md 8): `wk stop --tasks` would have killed every A/B's tasks on the server.
        w = busy()
        r = w.wk("stop", "y", stdin="y\n", tty=True)
        self.assertEqual((r.code, r.err), (0, "kill 1 task(s) of y on lin (y:build:gtk-debug)? [y/N] "))
        self.assertEqual([e.replace(PUEUE, "pueue") for e in r.effects], ["[lin] pueue remove 1"])
        self.assertEqual([t["label"] for t in w.pueue["lin"].tasks.values()], ["x:build:jsc-release"])
        r = w.wk("stop", "y")
        self.assertEqual((r.code, r.err), (0, "==> no task of y is queued or running on lin\n"))

    def test_declined_or_without_a_terminal_nothing_is_killed(self):
        w = busy()
        self.assertEqual([(r.code, r.effects) for r in (w.wk("stop", "--tasks", stdin="n\n", tty=True), w.wk("stop", "--tasks"))], [(1, []), (4, [])])

    def test_with_nothing_live_it_asks_nothing(self):
        r = world().wk("stop", "--tasks")
        self.assertEqual((r.code, r.err), (0, "==> no task is queued or running on lin\n"))

    def test_bare_it_is_refused_with_the_usage(self):
        r = world().wk("stop")
        self.assertEqual((r.code, r.err), (1, "error: say what to stop: a workspace, `wk stop <ws>`, or --tasks for every task\nusage: wk stop [--tasks] [<ws>]\n"))

    def test_it_converges_killed_at_any_point_and_its_dry_run_is_its_plan(self):
        converges(self, busy, "stop", "--tasks", "--yes")
        dry_run_is_the_plan(self, busy, "stop", "--tasks", "--yes")

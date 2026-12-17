"""`wk board run <board> -- <argv>` (TOOLING-ISSUES.md 15): the argv typed on a bench board from its builder, as
`wk --on <machine> -- <argv>` types it on a machine that runs wk."""

import unittest

from tests.test_board_boot import BOARDS
from tests.world import World
from wk.core.machine import Result


class Run(unittest.TestCase):
    """The Pi 5 (pi) and the Pi 4 (four), up, built on lin."""

    def setUp(self):
        self.w = World(here="lin", confs=BOARDS)

    def test_typed_on_the_builder_it_types_the_argv_on_the_board_and_says_its_exit_code(self):
        self.w.machines["pi"].on(("df", "-h", "/data"), Result(3, "Filesystem Size Used Avail Use% Mounted on\n/dev/sda7 20G 1G 19G 5% /data\n"))
        r = self.w.wk("board", "run", "pi", "--", "df", "-h", "/data")
        self.assertEqual((r.code, r.calls, r.err), (3, ["[pi] df -h /data"], ""))
        self.assertEqual(r.out, "Filesystem Size Used Avail Use% Mounted on\n/dev/sda7 20G 1G 19G 5% /data\n", "streamed, not captured")
        self.assertEqual(self.w.wk("board", "run", "four", "--", "which", "chronyc").calls, ["[four] which chronyc"])

    def test_the_argv_is_typed_on_this_terminal_when_there_is_one(self):
        self.w.wk("board", "run", "pi", "--", "sh", tty=True)
        self.w.wk("board", "run", "pi", "--", "sh", tty=True, piped=True)
        self.assertEqual([call.tty for call in self.w.machines["pi"].calls], [True, False])

    def test_typed_on_the_workstation_it_is_typed_on_the_builder_for_the_board(self):
        r = self.w.wk("board", "run", "pi", "--", "wk-ab", "slot", on="desk")
        self.assertEqual((r.code, r.calls), (0, ["[lin] wk board run pi -- wk-ab slot", "[pi] wk-ab slot"]))

    def test_under_dry_run_the_argv_is_printed_and_not_typed(self):
        r = self.w.wk("board", "run", "pi", "--dry-run", "--", "rm", "-rf", "/data/x")
        self.assertEqual((r.code, r.effects, r.plan), (0, [], ["[pi] rm -rf /data/x"]))
        self.assertEqual(self.w.machines["pi"].calls, [])
        r = self.w.wk("--dry-run", "board", "run", "pi", "--", "rm", "-rf", "/data/x", on="desk")
        self.assertEqual((r.code, r.calls, r.effects), (0, ["[lin] wk --dry-run board run pi -- rm -rf /data/x"], []), "--dry-run travels to the builder")
        self.assertEqual(self.w.machines["pi"].calls, [])

    def test_nothing_after_the_dashes_is_a_usage_error(self):
        for words in (("board", "run", "pi", "--"), ("board", "run", "pi")):
            r = self.w.wk(*words)
            self.assertEqual((r.code, r.calls), (1, []), words)
            self.assertEqual(r.err, "error: wk board run <board> -- needs a command after `--`\nusage: wk board run <board> [-- <args>]\n")

    def test_what_is_not_a_board_is_refused(self):
        r = self.w.wk("board", "run", "lin", "--", "true")
        self.assertEqual((r.code, r.err, r.calls), (1, "error: lin is a Linux server, not a bench board: the boards are four, pi\n", []))

    def test_a_benchmark_on_the_board_locks_it_out_and_force_crosses_that(self):
        id = self.w.tasks("lin").add(["wk"], "x:bench:sp3", group="pi")
        r = self.w.wk("board", "run", "pi", "--", "df")
        self.assertEqual((r.code, r.err), (1, "error: a benchmark owns pi: x:bench:sp3 runs (task %d), and `wk board run` would run beside it, in "
                                              "its numbers; `wk status --wait` is its end\n    --force crosses this\n" % id))
        self.assertEqual(self.w.machines["pi"].calls, [])
        self.w.machines["pi"].on(("df",), "ok\n")
        self.assertEqual(self.w.wk("board", "run", "pi", "--force", "--", "df").code, 0)
        self.w.tasks("lin").add(["wk"], "x:build:wpe-release-pgo:collect", group="four")
        self.w.machines["four"].on(("df",), "ok\n")
        self.assertEqual(self.w.wk("board", "run", "four", "--", "df").code, 0, "a collection owns nothing")

    def test_a_board_that_does_not_answer_is_the_machine_layers_refusal(self):
        self.w.machines["pi"].down = True
        r = self.w.wk("board", "run", "pi", "--", "true")
        self.assertEqual((r.code, r.effects), (4, []))
        self.assertIn("error: cannot reach pi", r.err)


if __name__ == "__main__":
    unittest.main()

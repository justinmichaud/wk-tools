"""`wk board boot <board>` and the `image` guard (PLAN.md K21b-4): a bench board brought up on its bench image from its
builder, and read back by `wk doctor --on <board>`."""

import unittest

from tests.world import CONFS, Board, World
from wk.bench import guards
from wk.cmd import board_boot

PI5 = "kind=board\nbuilder=lin\nimage=image-rpi5-64"
PI4 = "kind=board\nbuilder=lin\nimage=image-rpi4-64"
BOARDS = dict(CONFS, pi=PI5, four=PI4)
LINE = "rpi5-64bits-mesa 0123456789abcdef0123456789abcdef"


class Boards(unittest.TestCase):
    """The Pi 5 (pi) and the Pi 4 (four), down, built on lin. Nothing is typed anywhere but on the board."""

    def setUp(self):
        self.w = World(here="lin", confs=BOARDS)
        for name in ("pi", "four"):
            self.w.machines[name].down = True

    def up(self, name, line=LINE):
        self.w.machines[name].down = False
        self.w.machines[name].board = Board(self.w.machines[name])
        if line is None:
            del self.w.machines[name].files[guards.VERSION]
        else:
            self.w.machines[name].files[guards.VERSION] = line + "\n"


class Boot(Boards):
    def test_every_board_the_pi_5_as_the_pi_4_is_waited_for_read_back_and_held(self):
        for name, line in (("pi", LINE), ("four", "rpi4-64bits-mesa 0123")):
            start = self.w.clock.now()
            self.w.clock.after(60, lambda: self.up(name, line))
            r = self.w.wk("board", "boot", name)
            self.assertEqual((r.code, r.out), (0, "%s runs its bench image, %s, slot a, committed; held (%s)\n" % (name, line, board_boot.HOLD)), r.err)
            self.assertIn("==> %s does not answer: it boots its bench image whenever it starts, so wk waits for it (power it on)\n" % name, r.err)
            self.assertIn("==> waiting up to 300 s for %s to answer ssh\n" % name, r.err)
            self.assertEqual(r.effects, ["[%s] write /run/wk-keep-running" % name], "nothing but the hold")
            self.assertEqual(self.w.machines[name].files[board_boot.HOLD], "")
            self.assertEqual(self.w.clock.now() - start, 60, "polled until it answered")

    def test_a_board_already_up_on_its_bench_image_is_only_held(self):
        self.up("pi")
        r = self.w.wk("board", "boot", "pi")
        self.assertEqual((r.code, r.out), (0, "pi runs its bench image, %s, slot a, committed; held (%s)\n" % (LINE, board_boot.HOLD)))
        self.assertIn("==> pi is up on its bench image already: it is only held\n", r.err)
        self.assertEqual(r.effects, ["[pi] write /run/wk-keep-running"])

    def test_a_board_that_does_not_come_up_in_time_exits_1_saying_what_to_check(self):
        for name in ("pi", "four"):
            start = self.w.clock.now()
            r = self.w.wk("board", "boot", name)
            self.assertEqual(r.code, 1)
            self.assertIn("error: %s did not answer ssh within 300 s: check its power and its Wi-Fi (it joins the tailnet as %s)\n"
                          % (name, name), r.err)
            self.assertEqual(self.w.clock.now() - start, 300)
            self.assertNotIn(board_boot.HOLD, self.w.machines[name].files)

    def test_a_board_that_answers_without_the_bench_images_file_is_not_rebooted(self):
        self.up("four", None)
        r = self.w.wk("board", "boot", "four")
        self.assertEqual(r.code, 1)
        self.assertEqual(r.err, "error: four answers and does not run its bench image: four has no %s: it is not the bench image\n"
                                "    a reboot boots the same medium: flash image-rpi4-64's image onto its medium (`wk build --help` says how)\n" % guards.VERSION)
        self.assertEqual(r.effects, [])

    def test_a_tried_slot_is_not_held_so_that_the_watchdog_returns_it(self):
        self.up("pi")
        self.w.machines["pi"].board.slot = "b tried"
        r = self.w.wk("board", "boot", "pi")
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: pi runs slot b tried and not committed: a flash that did not finish; not held, "
                                                              "so that the image's watchdog reboots it into its committed slot within minutes"))
        self.assertEqual(r.effects, [])

    def test_typed_on_the_workstation_it_is_typed_on_the_builder(self):
        self.up("pi")
        r = self.w.wk("board", "boot", "pi", on="desk")
        self.assertEqual((r.code, r.calls[0]), (0, "[lin] wk board boot pi"))
        self.assertEqual(self.w.machines["pi"].files[board_boot.HOLD], "")

    def test_what_is_not_a_board_is_refused(self):
        r = self.w.wk("board", "boot", "lin")
        self.assertEqual((r.code, r.err, r.calls), (1, "error: lin is a Linux server, not a bench board: the boards are four, pi\n", []))


class Doctor(Boards):
    def doctor(self):
        return self.w.wk("doctor", "--on", "pi")

    def test_the_image_row_is_ok_on_the_boards_target_read_from_the_builder(self):
        self.up("pi")
        r = self.doctor()
        self.assertEqual(r.code, 0, r.out)
        self.assertEqual(r.out.splitlines()[:3], ["pi", "  ok       image          %s" % LINE, "  ok       firmware       firmware Apr 30 2025 10:00:00 Copyright (c) 2012 Broadcom version abc123 (release) (clean); bootloader 2025/12/08 12:00:00; kernel 6.6.63-v8-16k, 16384 byte pages; cmdline coherent_pool=1M root=/dev/mmcblk0p2 panic=10; thp always [madvise] never"])
        self.assertEqual(self.w.wk("doctor", "--on", "pi", on="desk").calls[0], "[lin] wk doctor --on pi", "typed on the builder")

    def test_another_target_or_no_file_is_bad_naming_a_reflash(self):
        self.up("pi", "rpi4-64bits-mesa 0123")
        r = self.doctor()
        self.assertEqual(r.code, 1)
        self.assertEqual(r.out.splitlines()[:3], ["pi", "  MISSING  image          rpi4-64bits-mesa 0123, and pi runs rpi5-64bits-mesa's",
                                                  "           fix: flash image-rpi5-64's image onto its medium (`wk build --help` says how), then wk board boot pi"])
        del self.w.machines["pi"].files[guards.VERSION]
        r = self.doctor()
        self.assertEqual(r.code, 1)
        self.assertEqual(r.out.splitlines()[1:3], ["  MISSING  image          pi has no %s: it is not the bench image" % guards.VERSION,
                                                   "           fix: flash image-rpi5-64's image onto its medium (`wk build --help` says how), then wk board boot pi"])

    def test_a_board_that_does_not_answer_is_unknown_on_every_row(self):
        r = self.doctor()
        self.assertEqual(r.code, 4)
        self.assertEqual(r.out.splitlines()[:5], ["pi", "  unknown  image          pi does not answer ssh",
                                                  "           fix: wk board boot pi; if it still does not answer, check its power",
                                                  "  unknown  firmware       pi does not answer ssh", "           fix: wk board boot pi"])
        rows = [line.split()[:2] for line in r.out.splitlines()[1:] if not line.strip().startswith("fix:")]
        self.assertEqual({status for status, _ in rows}, {"unknown"})
        self.assertEqual([name for _, name in rows], ["image", "firmware", "binary", "governor", "throttled", "temperature", "clock", "swap", "processes",
                                                      "cache", "display", "gpu", "memory", "activity", "dmesg"])

    def test_a_board_holds_no_workspace(self):
        self.up("pi")
        r = self.w.wk("doctor", "--all", "--on", "pi")
        self.assertEqual(r.code, 1)
        self.assertIn("error: pi holds no workspace", r.err)


if __name__ == "__main__":
    unittest.main()

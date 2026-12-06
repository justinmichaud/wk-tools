"""`wk board boot <board>` and the `image` guard (PLAN.md K21b-4): a bench board brought up on its bench image from its
builder, and read back by `wk doctor --on <board>`."""

import unittest

from tests.world import CONFS, Board, World
from wk.bench import guards
from wk.cmd import board_boot
from wk.core.machine import Result, Ssh
from wk.core.vars import VARS

PI5 = "kind=board\nbuilder=lin\nimage=image-rpi5-64\nworkstation=me@desk5"
PI4 = "kind=board\nbuilder=lin\nimage=image-rpi4-64"
BOARDS = dict(CONFS, pi=PI5, four=PI4)
LINE = "rpi5-64bits-mesa 0123456789abcdef0123456789abcdef"
MAILBOX = "0x0000001c 0x80000000 0x0003808b 0x00000004 0x80000004 0x00000f64 0x00000000\n"
ORDER = Ssh("desk5", "me").argv(board_boot.ORDER)
REBOOT = Ssh("desk5", "me").argv(["sudo", "-n", "reboot"])


class Boards(unittest.TestCase):
    """The Pi 5 (pi, whose workstation is me@desk5) and the Pi 4 (four), down, built on lin."""

    def setUp(self):
        self.w = World(here="lin", confs=BOARDS)
        for name in ("pi", "four"):
            self.w.machines[name].down = True
        self.typed = []
        self.w.machines["lin"].on(("ssh",), self.workstation)

    def workstation(self, call, mailbox=Result(0, MAILBOX), boots=60):
        """The Pi 5's workstation, reached by ssh from the builder: the reboot ends the session (ssh's 255), and the
        firmware's one-shot boot order brings the bench image up `boots` seconds later."""
        self.typed.append(list(call.argv))
        if list(call.argv) == REBOOT:
            self.w.clock.after(boots, lambda: self.up("pi"))
            return Result(255, "", "Connection to desk5 closed by remote host.")
        return mailbox

    def up(self, name, line=LINE):
        self.w.machines[name].down = False
        Board(self.w.machines[name])
        if line is None:
            del self.w.machines[name].files[guards.VERSION]
        else:
            self.w.machines[name].files[guards.VERSION] = line + "\n"


class Boot(Boards):
    def test_the_pi_5_is_sent_to_its_usb_ssd_from_its_workstation_waited_for_read_back_and_held(self):
        start = self.w.clock.now()
        r = self.w.wk("board", "boot", "pi")
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(self.typed, [ORDER, REBOOT], "the one-shot boot order, then the reboot, on the workstation")
        self.assertIn("vcmailbox 0x0003808b 4 4 0xf64", ORDER[-1])
        self.assertEqual(r.out, "pi runs its bench image, %s; held (%s)\n" % (LINE, board_boot.HOLD))
        self.assertIn("==> waiting up to 300 s for pi to answer ssh\n", r.err)
        self.assertEqual(self.w.machines["pi"].files[board_boot.HOLD], "")
        self.assertEqual([e for e in r.effects if e.startswith("[pi]")], ["[pi] write /run/wk-keep-running"])
        self.assertEqual(self.w.clock.now() - start, 60, "polled until it answered")

    def test_a_board_already_up_on_its_bench_image_is_only_held(self):
        self.up("pi")
        r = self.w.wk("board", "boot", "pi")
        self.assertEqual((r.code, r.out), (0, "pi runs its bench image, %s; held (%s)\n" % (LINE, board_boot.HOLD)))
        self.assertIn("==> pi is up on its bench image already: it is only held\n", r.err)
        self.assertEqual(self.typed, [], "nothing typed on the workstation")
        self.assertEqual(r.effects, ["[pi] write /run/wk-keep-running"])

    def test_the_pi_4_is_only_waited_for_its_medium_holding_the_bench_image_alone(self):
        self.w.clock.after(30, lambda: self.up("four", "rpi4-64bits-mesa 0123"))
        r = self.w.wk("board", "boot", "four")
        self.assertEqual((r.code, r.out), (0, "four runs its bench image, rpi4-64bits-mesa 0123; held (%s)\n" % board_boot.HOLD))
        self.assertIn("==> four does not answer: it boots its bench image whenever it starts, so wk waits for it (power it on)\n", r.err)
        self.assertEqual(self.typed, [])
        self.assertEqual(r.effects, ["[four] write /run/wk-keep-running"], "nothing but the hold")

    def test_a_board_that_does_not_come_up_in_time_exits_1_saying_what_to_check(self):
        self.w.machines["lin"].on(("ssh",), lambda call: self.workstation(call, boots=VARS["wk_boot_wait"] + 1))
        start = self.w.clock.now()
        r = self.w.wk("board", "boot", "pi")
        self.assertEqual(r.code, 1)
        self.assertIn("error: pi did not answer ssh within 300 s: check its power and its Wi-Fi (it joins the tailnet as pi); "
                      "and that the workstation's bootloader is 2025.01.22 or later (`sudo rpi-eeprom-update` there): an older "
                      "one ignores the one-shot boot order and boots the workstation\n", r.err)
        self.assertEqual(self.w.clock.now() - start, 300)
        self.assertNotIn(board_boot.HOLD, self.w.machines["pi"].files)
        r = self.w.wk("board", "boot", "four")
        self.assertEqual(r.code, 1)
        self.assertIn("error: four did not answer ssh within 300 s: check its power and its Wi-Fi (it joins the tailnet as four)\n", r.err)

    def test_a_board_that_answers_without_the_bench_images_file_is_not_rebooted(self):
        self.up("four", None)
        r = self.w.wk("board", "boot", "four")
        self.assertEqual(r.code, 1)
        self.assertEqual(r.err, "error: four answers and does not run its bench image: four has no %s: it is not the bench image\n"
                                "    a reboot boots the same medium: flash image-rpi4-64's image onto its medium (`wk build --help` says how)\n" % guards.VERSION)
        self.assertEqual(r.effects, [])

    def test_a_workstation_that_refuses_the_mailbox_ends_it_before_any_reboot(self):
        self.w.machines["lin"].on(("ssh",), lambda call: self.workstation(call, Result(1, "", "sudo: a password is required")))
        r = self.w.wk("board", "boot", "pi")
        self.assertEqual(r.code, 1)
        self.assertIn("failed on desk5 (exit 1): sudo: a password is required\n    the workstation must answer ssh as me and let "
                      "that login run vcmailbox and reboot under `sudo -n`\n", r.err)
        self.assertEqual(self.typed, [ORDER])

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
        self.assertEqual(r.out.splitlines()[:3], ["pi", "  ok       image          %s" % LINE, "  ok       binary         no browser running"])
        self.assertEqual(self.w.wk("doctor", "--on", "pi", on="desk").calls[0], "[lin] wk doctor --on pi", "typed on the builder")

    def test_another_target_or_no_file_is_bad_naming_wk_board_boot(self):
        self.up("pi", "rpi4-64bits-mesa 0123")
        r = self.doctor()
        self.assertEqual(r.code, 1)
        self.assertEqual(r.out.splitlines()[:3], ["pi", "  MISSING  image          rpi4-64bits-mesa 0123, and pi runs rpi5-64bits-mesa's",
                                                  "           fix: flash image-rpi5-64's image onto its medium (`wk build --help` says how), then wk board boot pi"])
        del self.w.machines["pi"].files[guards.VERSION]
        r = self.doctor()
        self.assertEqual(r.code, 1)
        self.assertEqual(r.out.splitlines()[1:3], ["  MISSING  image          pi has no %s: it is not the bench image" % guards.VERSION,
                                                   "           fix: wk board boot pi"])

    def test_a_board_that_does_not_answer_is_unknown_on_every_row(self):
        r = self.doctor()
        self.assertEqual(r.code, 4)
        self.assertEqual(r.out.splitlines()[:5], ["pi", "  unknown  image          pi does not answer ssh",
                                                  "           fix: wk board boot pi; if it still does not answer, check its power",
                                                  "  unknown  binary         pi does not answer ssh", "           fix: wk board boot pi"])
        rows = [line.split()[:2] for line in r.out.splitlines()[1:] if not line.strip().startswith("fix:")]
        self.assertEqual({status for status, _ in rows}, {"unknown"})
        self.assertEqual([name for _, name in rows], ["image", "binary", "governor", "throttled", "temperature", "clock", "swap", "processes",
                                                      "cache", "display", "gpu", "memory", "dmesg"])

    def test_a_board_holds_no_workspace(self):
        self.up("pi")
        r = self.w.wk("doctor", "--all", "--on", "pi")
        self.assertEqual(r.code, 1)
        self.assertIn("error: pi holds no workspace", r.err)


if __name__ == "__main__":
    unittest.main()

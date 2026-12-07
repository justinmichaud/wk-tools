"""`wk board flash <board> <ws>` (PLAN.md K21b-15): a board's other slot written from the builder with the image a
workspace built, tried once, verified and committed, or the board left on its image."""

import shlex
import unittest

from tests.test_board_boot import BOARDS, LINE
from tests.pueue import added, world
from tests.world import Board
from wk.bench import guards
from wk.cmd import board_flash
from wk.core.machine import SSH, Result
from wk.core.vars import VARS

OUT = "/home/u/wk/ws/x/build/image-rpi5-64"
NEW = "rpi5-64bits-mesa fedcba9876543210fedcba9876543210"
BUILT = "c0ffee image-rpi5-64\n%s\nwebkit-dev-ci-tools.tar.xz\nwebkit-dev-ci-tools.wic.bmap\nwebkit-dev-ci-tools.wic.xz\n" % NEW
WIC = OUT + "/webkit-dev-ci-tools.wic.xz"
THERE = board_flash.IMAGES + "/webkit-dev-ci-tools.wic.xz"
TASK = {"PUEUE_GROUP": "pi"}
WRITTEN = "slot b written: root /dev/mmcblk0p3 (abc), kernel8.img cmdline root=/dev/mmcblk0p3\n"


class Flash(unittest.TestCase):
    """The Pi 5 (pi) up on its bench image's slot a, built on lin, where x built image-rpi5-64."""

    def setUp(self):
        self.w = world(here="lin", confs=BOARDS)
        self.w.workspace("x", on="lin")
        self.lin, self.pi = self.w.machines["lin"], self.w.machines["pi"]
        self.lin.files[OUT + "/wk-built"] = BUILT
        self.board = Board(self.pi)
        self.pi.files[guards.VERSION] = LINE + "\n"
        self.slot, self.state, self.written, self.boots = "a", "committed", [], 0
        self.lin.on(("rsync",), "")
        self.pi.on(("wk-ab", "slot"), lambda call: "%s %s\n" % (self.slot, self.state))
        self.pi.on(("sh", "-c", board_flash.WRITE), self.write)
        self.pi.on(("wk-ab", "try"), self.try_)
        self.pi.on(("wk-ab", "commit"), self.commit)
        # What the new slot comes up with: the version line and the slot's state, 40 s after the reboot.
        self.comes_up, self.after = (NEW, "tried"), 40

    def write(self, call):
        self.written.append(call.argv[3:])
        return Result(0, WRITTEN)

    def try_(self, call):
        self.boots += 1
        self.pi.down = True
        self.w.clock.after(self.after, self.up)
        return "trying slot b once\n"

    def up(self):
        if self.comes_up is None:
            return
        line, self.state = self.comes_up
        self.slot = "b" if self.state == "tried" else self.slot
        self.pi.files[guards.VERSION] = line + "\n"
        self.pi.down = False

    def commit(self, call):
        self.state = "committed"
        return "%s committed\n" % self.slot

    def flash(self, *words, env=TASK):
        return self.w.wk("board", "flash", "pi", "x", *words, env=env)

    def test_typed_it_is_queued_in_the_boards_group_and_followed(self):
        self.w.pueue["lin"].ending(0, "")
        r = self.flash(env={})
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(r.err.splitlines()[0], "==> x:flash:pi: webkit-dev-ci-tools.wic.xz (%s) onto pi's other slot, tried once, then committed" % NEW)
        task = self.w.pueue["lin"].tasks[0]
        self.assertEqual((task["label"], task["group"], added(self.w, "lin")[0]), ("x:flash:pi", "pi", ["timeout", "--kill-after=60", str(VARS["wk_flash_wait"]), "/home/u/wk/bin/wk", "board", "flash", "pi", "x"]))
        self.assertEqual(self.written, [], "the task does the writing")

    def test_detached_it_is_queued_and_the_task_named(self):
        r = self.flash("--detach", env={})
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("==> task 0 is queued in pi's group: `wk status --on lin` shows it", r.err)
        self.assertEqual(self.w.pueue["lin"].tasks[0]["label"], "x:flash:pi")

    def test_typed_on_the_workstation_it_is_typed_on_the_builder(self):
        r = self.w.wk("board", "flash", "pi", "x", "--detach", on="desk")
        self.assertEqual((r.code, r.calls[0]), (0, "[lin] wk board flash pi x --detach"))

    def test_forced_the_task_is_forced(self):
        self.flash("--force", "--detach", env={})
        self.assertEqual(added(self.w, "lin")[0][3:], ["/home/u/wk/bin/wk", "board", "flash", "pi", "x", "--force"])

    def test_the_task_sends_the_image_writes_the_other_slot_tries_it_waits_verifies_commits_and_holds(self):
        start = self.w.clock.now()
        r = self.flash()
        self.assertEqual((r.code, r.out), (0, "pi runs its bench image, %s, slot b, committed; held (%s)\n" % (NEW, guards.HOLD)), r.err)
        self.assertIn("==> pi runs slot a, %s; the image goes to slot b\n" % LINE, r.err)
        self.assertIn("==> slot b written: root /dev/mmcblk0p3 (abc), kernel8.img cmdline root=/dev/mmcblk0p3\n", r.err)
        self.assertIn("==> slot b tried: waiting up to 300 s for pi to go down, then up to 300 s for it to answer\n", r.err)
        rsync = [c for c in self.lin.calls if c.argv[0] == "rsync"]
        self.assertEqual([list(c.argv) for c in rsync], [["rsync", "-a", "--mkpath", "-e", shlex.join(["ssh"] + SSH), WIC, "root@pi:%s/" % board_flash.IMAGES]])
        self.assertEqual(self.written, [(THERE, "b", "")])
        self.assertEqual((self.boots, self.slot, self.state), (1, "b", "committed"))
        self.assertEqual(self.pi.files[guards.HOLD], "")
        self.assertEqual(self.w.clock.now() - start, self.after, "polled until it answered, and no longer")
        self.assertEqual([e for e in r.effects if "[pi]" in e][-2:], ["[pi] wk-ab commit", "[pi] write /run/wk-keep-running"])

    def test_from_slot_b_the_image_goes_to_slot_a(self):
        self.slot = "b"
        self.comes_up = (NEW, "tried")
        self.pi.on(("wk-ab", "slot"), lambda call: "%s %s\n" % ("a" if self.state == "tried" else self.slot, self.state))
        r = self.flash()
        self.assertEqual((r.code, r.out), (0, "pi runs its bench image, %s, slot a, committed; held (%s)\n" % (NEW, guards.HOLD)), r.err)
        self.assertEqual(self.written, [(THERE, "a", "")])

    def test_forced_the_shared_files_are_written_too(self):
        r = self.flash("--force")
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(self.written, [(THERE, "b", "shared")])

    def test_a_workspace_that_has_not_built_the_boards_image_is_refused_before_anything(self):
        del self.lin.files[OUT + "/wk-built"]
        r = self.flash(env={})
        self.assertEqual((r.code, r.err), (1, "error: x has not built image-rpi5-64 (no %s/wk-built names its image): `wk build x image-rpi5-64` makes it\n" % OUT))
        self.assertEqual(self.w.pueue["lin"].tasks, {})

    def test_a_board_that_does_not_answer_or_runs_another_image_is_refused(self):
        self.pi.down = True
        r = self.flash()
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: pi does not answer ssh: `wk board boot pi` first"))
        self.pi.down = False
        del self.pi.files[guards.VERSION]
        r = self.flash()
        self.assertEqual(r.code, 1)
        self.assertEqual(r.err.splitlines()[-2], "error: pi does not run its bench image, which alone can write a slot: pi has no %s: it is not the bench image" % guards.VERSION)
        self.assertEqual(self.written, [])

    def test_a_tried_boot_is_refused_the_watchdog_returns_it(self):
        self.state = "tried"
        r = self.flash()
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: pi runs slot a tried and not committed: a flash that did not finish; the image's "
                                                              "watchdog reboots it into its committed slot within minutes, then type this again"))
        self.assertEqual(self.written, [])

    def test_the_images_shared_files_differ_nothing_is_tried_and_force_is_named(self):
        self.pi.on(("sh", "-c", board_flash.WRITE), lambda call: Result(board_flash.SHARED, "", "the image changes the shared files, which the firmware reads before any slot: start4.elf config.txt\n"))
        r = self.flash()
        self.assertEqual(r.code, 1)
        self.assertEqual(r.err.splitlines()[-2:], ["error: the image changes the shared files, which the firmware reads before any slot: start4.elf config.txt",
                                                   "    the firmware reads them before any slot, so writing them is not fail-safe: `--force` (the person's) writes them too, "
                                                   "or the card at hand (`wk build --help`)"])
        self.assertEqual(self.boots, 0)

    def test_a_write_that_fails_ends_it_with_what_the_board_said(self):
        self.pi.on(("sh", "-c", board_flash.WRITE), lambda call: Result(1, "", "/dev/mmcblk0p3 reads back 123, not the image's root abc\n"))
        r = self.flash()
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: slot b of pi was not written: /dev/mmcblk0p3 reads back 123, not the image's root abc"))
        self.assertEqual(self.boots, 0)

    def test_a_board_that_never_comes_back_is_left_to_its_watchdog(self):
        self.comes_up = None
        start = self.w.clock.now()
        r = self.flash()
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: pi did not answer within 300 s of its reboot: its watchdog returns it to slot a, on its old "
                                                              "image, by itself (`wk board boot pi` waits for it)"))
        self.assertEqual(self.w.clock.now() - start, 300)
        self.assertEqual(self.state, "committed", "nothing committed")
        self.assertNotIn(guards.HOLD, self.pi.files)

    def test_a_board_that_does_not_go_down_did_not_reboot(self):
        self.pi.on(("wk-ab", "try"), "trying slot b once\n")
        r = self.flash()
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: pi still answers on slot a after 300 s: it did not reboot (its log says why); it is on its old image"))

    def test_a_board_back_on_its_old_slot_or_another_image_is_not_committed(self):
        self.comes_up = (LINE, "committed")
        r = self.flash()
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: pi came back on slot a, committed, running %s, where slot b tried with %s was expected: not "
                                                              "committed; it is on its old image" % (LINE, NEW)))
        self.setUp()
        self.comes_up = ("rpi5-64bits-mesa 0000", "tried")
        r = self.flash()
        self.assertEqual(r.code, 1)
        self.assertIn("running rpi5-64bits-mesa 0000, where slot b tried with %s was expected" % NEW, r.err)
        self.assertEqual(self.state, "tried", "not committed")

    def test_a_dry_run_writes_nothing_and_tries_nothing(self):
        r = self.flash("--dry-run")
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual((self.written, self.boots), ([], 0))
        self.assertIn("would: ", r.err)

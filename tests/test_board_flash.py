"""`wk board flash <board> <ws>` (PLAN.md K21b-15): a board's other slot written from the builder with the image a
workspace built, tried once, verified and committed, or the board left on its image."""

import hashlib
import os
import shlex
import shutil
import subprocess
import tempfile
import unittest

from tests.test_board_boot import BOARDS, LINE
from tests.pueue import added, world
from tests.world import Board, booted_slot
from wk.bench import guards, run
from wk.cmd import board_flash
from wk.core.machine import LAN, Result
from wk.core.vars import VARS

OUT = "/home/u/wk/ws/x/build/image-rpi5-64"
NEW = "rpi5-64bits-mesa fedcba9876543210fedcba9876543210"
BUILT = "c0ffee image-rpi5-64\n%s\nwebkit-dev-ci-tools.tar.xz\nwebkit-dev-ci-tools.wic.bmap\nwebkit-dev-ci-tools.wic.xz\n" % NEW
WIC = OUT + "/webkit-dev-ci-tools.wic.xz"
# The image's slot a partitions (sectors) and their sha256s, as the builder's TABLE, EBR and SUMS read them.
TABLE = "size 27262976000\n3 13246464 524288 c\n4 13770752 39458816 f\n"
LOGICAL = "13772800 12582912\n"
SUMS = "3" * 64 + "\n" + "5" * 64 + "\n"
TASK = {"PUEUE_GROUP": "pi"}
WRITTEN = "slot b written: boot partition 6, root /dev/mmcblk0p7\n"
# The fleet's network as wk writes it on a board: the country, then wpa_passphrase's block on 5 GHz first, then on any band.
WIFI = ("country=ES\nnetwork={\n\tssid=\"lab\"\n\tpsk=abc123\n\tpriority=2\n\tfreq_list=%s\n}\nnetwork={\n\tssid=\"lab\"\n\tpsk=abc123\n\tpriority=1\n}\n"
        % board_flash.FIVE_GHZ)


class Flash(unittest.TestCase):
    """The Pi 5 (pi) up on its bench image's slot a, built on lin, where x built image-rpi5-64."""

    def setUp(self):
        self.w = world(here="lin", confs=BOARDS)
        self.w.workspace("x", on="lin")
        self.lin, self.pi = self.w.machines["lin"], self.w.machines["pi"]
        self.lin.files[OUT + "/wk-built"] = BUILT
        self.board = Board(self.pi)
        self.pi.files[guards.VERSION] = LINE + "\n"
        self.slot, self.written, self.boots = "a", [], 0
        self.lin.files["/home/u/wk/secrets/wifi-ssid"] = "lab\n"
        self.lin.files["/home/u/wk/secrets/wifi-psk"] = "secret\n"
        self.lin.on(("wpa_passphrase", "lab", "secret"), "network={\n\tssid=\"lab\"\n\t#psk=\"secret\"\n\tpsk=abc123\n}\n")
        self.pi.files[board_flash.WIFI] = WIFI
        self.lin.on(("sh", "-c", board_flash.TABLE), TABLE)
        self.lin.on(("sh", "-c", board_flash.EBR), LOGICAL)
        self.lin.on(("sh", "-c", board_flash.SUMS), SUMS)
        self.pi.on(tuple(run.wk_ab("slot")), lambda call: self.slot + "\n")
        self.holds = {"a": LINE, "b": None}      # what each slot holds (None: no image)
        self.pi.on(tuple(run.wk_ab("version")), lambda call: Result(0, self.holds[call.argv[-1]] + "\n") if self.holds.get(call.argv[-1]) else Result(1, "", "no image\n"))
        # The write: the image streamed from the builder into the board's LAND_SLOT over ssh (its words in the ssh's last
        # argument), recorded as (the image, the slot).
        self.lin.on(("sh", "-c", board_flash.STREAM), self.write)
        self.pi.on(("systemctl", "reboot"), self.boot)
        # What the board comes up with: the version line and the slot, 40 s after the reboot; `sequence`, where set, one
        # pair for each boot in turn.
        self.comes_up, self.after, self.sequence = (NEW, "b"), 40, []
        # The board's EEPROM config as vcgencmd reports it; an update staged by STREAM_EEPROM is applied by the next boot,
        # leaving `applied`.
        self.eeprom = "[all]\nBOOT_ORDER=0xf614\nBOOT_WATCHDOG_TIMEOUT=60\n"
        self.applied, self.staged, self.stagings, self.order = self.eeprom + "PSU_MAX_CURRENT=5000\n", False, [], []
        self.pi.on(("vcgencmd", "bootloader_config"), lambda call: self.eeprom)
        self.pi.on(("sh", "-c", board_flash.ROOT), "/dev/mmcblk0p5\n")
        self.lin.on(("sh", "-c", board_flash.STREAM_EEPROM), self.stage)

    def write(self, call):
        remote = call.argv[-1]
        self.assertIn("root@pi.local", call.argv)
        words = remote[remote.index(" %s %s %s %s " % ("13246464", "524288", "13772800", "12582912")) - 1:].split()
        slot = words[0]
        self.assertEqual(words[1:], ["13246464", "524288", "13772800", "12582912", "3" * 64, "5" * 64 + "'"], "the offsets and the sums go with the slot")
        self.written.append((call.argv[3], slot))
        self.order.append("write" + (" held" if guards.HOLD in self.pi.files else " unheld"))
        self.holds[slot] = NEW      # the slot now holds the image
        return Result(0, WRITTEN)

    def stage(self, call):
        remote = call.argv[-1]
        self.assertIn("root@pi.local", call.argv)
        self.assertEqual(call.argv[3], OUT, "the update is taken beside the image")
        self.assertIn("pieeprom.upd", remote, "the board's STAGE_EEPROM, its partition the last word")
        self.stagings.append(remote.split()[-1:])
        self.staged = True
        self.order.append("stage")
        return Result(0, "staged\n")

    def boot(self, call):
        self.boots += 1
        self.pi.files.pop(guards.HOLD, None)       # a boot empties /run, the hold with it
        self.booted = booted_slot(call) if "--reboot-argument" in call.argv[-1] else "plain"
        self.order.append("boot " + self.booted)
        self.pi.down = True
        self.w.clock.after(self.after, self.up)
        return ""

    def up(self):
        if self.staged:
            self.eeprom, self.staged = self.applied, False
        if self.sequence:
            self.comes_up = self.sequence.pop(0)
        if self.comes_up is None:
            return
        line, self.slot = self.comes_up
        self.pi.files[guards.VERSION] = line + "\n"
        self.pi.down = False

    def flash(self, *words, env=TASK):
        return self.w.wk("board", "flash", "pi", "x", *words, env=env)

    def test_typed_it_is_queued_in_the_boards_group_and_followed(self):
        self.w.pueue["lin"].ending(0, "")
        r = self.flash(env={})
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(r.err.splitlines()[0], "==> x:flash:pi: webkit-dev-ci-tools.wic.xz (%s) onto pi's slot (the other arm's)" % NEW)
        task = self.w.pueue["lin"].tasks[0]
        self.assertEqual((task["label"], task["group"], added(self.w, "lin")[0]), ("x:flash:pi", "pi", ["timeout", "--foreground", "--kill-after=60", str(VARS["wk_flash_wait"]), "/home/u/wk/bin/wk", "board", "flash", "pi", "x"]))
        self.assertEqual(self.written, [], "the task does the writing")

    def test_detached_it_is_queued_and_the_task_named(self):
        r = self.flash("--detach", env={})
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("==> task 0 is queued in pi's group: `wk status --on lin` shows it", r.err)
        self.assertEqual(self.w.pueue["lin"].tasks[0]["label"], "x:flash:pi")

    def test_typed_on_the_workstation_it_is_typed_on_the_builder(self):
        r = self.w.wk("board", "flash", "pi", "x", "--detach", on="desk")
        self.assertEqual((r.code, r.calls[0]), (0, "[lin] wk board flash pi x --detach"))

    def test_a_boards_eeprom_without_the_images_lines_is_written_by_a_plain_boot_before_the_slot_is(self):
        # The image's config beside it: the firmware's own block, then wk's. The board's EEPROM lacks the last line.
        self.lin.files[OUT + "/wk-eeprom.txt"] = "[all]\nBOOT_UART=1\n\n[all]\nBOOT_ORDER=0xf614\nBOOT_WATCHDOG_TIMEOUT=60\nPSU_MAX_CURRENT=5000\n"
        self.sequence = [(LINE, "r"), (NEW, "a")]     # the plain boot lands in slot r; from there slot a is written and booted
        r = self.flash()
        self.assertEqual((r.code, r.out), (0, "pi runs its bench image, %s, slot a; held (%s)\n" % (NEW, guards.HOLD)), r.err)
        self.assertIn("==> pi's EEPROM has PSU_MAX_CURRENT=nothing, and the image's config PSU_MAX_CURRENT=5000: the image's update goes on "
                      "/dev/mmcblk0p1, the default boot partition, and a plain boot writes it\n", r.err)
        self.assertIn("==> pi's EEPROM is written: BOOT_ORDER=0xf614 BOOT_WATCHDOG_TIMEOUT=60 PSU_MAX_CURRENT=5000\n", r.err)
        self.assertIn("==> pi runs slot r, %s; slot a holds %s; the image goes there\n" % (LINE, LINE), r.err, "slot a, where it ran before the plain boot")
        self.assertEqual([words[-1] for words in self.stagings], ["/dev/mmcblk0p1'"], "the update goes on the medium's first partition")
        self.assertEqual(self.written, [(WIC, "a")])
        pi = [e for e in r.effects if "[pi]" in e]
        self.assertEqual([e for e in pi if "systemctl" in e], ["[pi] systemctl reboot --force", "[pi] systemctl reboot --reboot-argument=3"],
                         "the plain boot that writes the EEPROM, then the slot's")
        self.assertEqual(self.order, ["stage", "boot plain", "write held", "boot a"], "held again after the plain boot, which empties the hold")
        self.assertEqual((self.boots, self.booted, self.slot), (2, "a", "a"))

    def test_a_board_whose_eeprom_has_the_images_lines_or_an_image_with_no_config_stages_nothing(self):
        for config in (None, "[all]\nBOOT_UART=1\n\n[all]\nBOOT_ORDER=0xf614\nBOOT_WATCHDOG_TIMEOUT=60\n"):
            self.setUp()
            if config:
                self.lin.files[OUT + "/wk-eeprom.txt"] = config
            r = self.flash()
            self.assertEqual(r.code, 0, r.err)
            self.assertEqual((self.stagings, self.boots, [e for e in r.effects if e == "[pi] systemctl reboot --force"]), ([], 1, []))
            self.assertEqual([c for c in r.calls if "vcgencmd" in c], ["[pi] vcgencmd bootloader_config"] if config else [], "read where the image has a config")

    def test_an_eeprom_the_plain_boot_did_not_write_ends_the_flash_with_nothing_written(self):
        self.lin.files[OUT + "/wk-eeprom.txt"] = "[all]\nBOOT_ORDER=0xf614\nBOOT_WATCHDOG_TIMEOUT=60\nPSU_MAX_CURRENT=5000\n"
        self.applied, self.sequence = self.eeprom, [(LINE, "r")]
        r = self.flash()
        self.assertEqual((r.code, self.written), (1, []))
        self.assertEqual(r.err.splitlines()[-1], "error: pi rebooted and its EEPROM still has PSU_MAX_CURRENT=nothing: the update on /dev/mmcblk0p1 did not take "
                                                 "(the bootloader renames one it applied)")

    def test_the_task_sends_the_image_writes_the_other_slot_tries_it_waits_verifies_commits_and_holds(self):
        start = self.w.clock.now()
        r = self.flash()
        self.assertEqual((r.code, r.out), (0, "pi runs its bench image, %s, slot b; held (%s)\n" % (NEW, guards.HOLD)), r.err)
        self.assertIn("==> pi runs slot a, %s; slot b holds no image; the image goes there\n" % LINE, r.err)
        self.assertIn("==> slot b written: boot partition 6, root /dev/mmcblk0p7\n", r.err)
        self.assertIn("==> boots slot b of pi once (%s; it runs %s in slot a)\n" % (NEW, LINE), r.err)
        self.assertEqual([c for c in r.calls if c.endswith(("wk-ab version a", "wk-ab version b"))], ["[pi] " + shlex.join(run.wk_ab("version", "b"))],
                         "asked once, whether slot b holds the image already; the slot it then wrote and read back is booted without asking again")
        stream = [list(c.argv) for c in self.lin.calls if list(c.argv[:3]) == ["sh", "-c", board_flash.STREAM]]
        self.assertEqual(len(stream), 1)
        self.assertEqual(stream[0][3:5], [WIC, ""], "the image as it is, nothing before it (the login is root)")
        self.assertEqual(stream[0][5:5 + len(LAN) + 1], ["ssh"] + LAN)
        self.assertEqual(self.written, [(WIC, "b")])
        self.assertEqual(self.order, ["write held", "boot b"], "held before the stream (the slot's boot empties the hold, written again after)")
        self.assertEqual([c for c in self.lin.calls if c.argv[0] == "rsync"], [], "nothing is stored on the board")
        self.assertEqual((self.boots, self.booted, self.slot), (1, "b", "b"))
        self.assertEqual(self.pi.files[guards.HOLD], "")
        self.assertEqual(self.w.clock.now() - start, self.after, "polled until it answered, and no longer")
        self.assertEqual([e for e in r.effects if "[pi]" in e][-2:], ["[pi] systemctl reboot --reboot-argument=6", "[pi] write /run/wk-keep-running"])

    def test_wkdata_is_given_the_fleets_wifi_where_its_own_differs_and_the_board_boots_once_to_join_on_it(self):
        """The Pi 4, 2026-12-08: the first image's wk-wifi deleted wkdata's network once installed, and the rebuilt slot a
        came up with no Wi-Fi. The Pi 5, the same day: on the AP's 2.4 GHz radio, its stream took the link down; the
        block prefers 5 GHz now, and a board holding the old block gets the new and boots to join on it."""
        r = self.flash()
        self.assertEqual(r.code, 0, r.err)
        self.assertNotIn("[pi] write " + board_flash.WIFI, r.effects)
        for held, word in ((None, "none"), ("network={\n\tssid=\"lab\"\n\tpsk=abc123\n}\n", "another block")):
            self.setUp()
            self.pi.files.pop(board_flash.WIFI, None)
            if held:
                self.pi.files[board_flash.WIFI] = held
            self.sequence = [(LINE, "r"), (NEW, "a")]     # the plain boot lands in slot r; from there slot a is written and booted
            r = self.flash()
            self.assertEqual(r.code, 0, r.err)
            self.assertIn("==> pi: the fleet's Wi-Fi put on its wkdata (%s), which held %s: a plain boot joins as it says\n" % (board_flash.WIFI, word), r.err)
            self.assertEqual(self.pi.files[board_flash.WIFI], WIFI)
            self.assertEqual(self.order, ["boot plain", "write held", "boot a"], word)
            self.assertLess(r.effects.index("[pi] write " + board_flash.WIFI), r.effects.index("[pi] systemctl reboot --force"))

    def test_a_reboot_shorter_than_a_poll_is_seen_by_the_boards_boot_id(self):
        """The Pi 5, 2026-12-09: its forced plain boot was down and up again in under 30 s, between two polls, and the
        flash ended "pi still answers after 300 s: it did not reboot" while the board ran its new boot."""
        self.pi.files.pop(board_flash.WIFI, None)
        self.sequence = [(LINE, "r"), (NEW, "a")]

        def boot(call):
            self.boots += 1
            self.pi.files.pop(guards.HOLD, None)
            self.booted = booted_slot(call) if "--reboot-argument" in call.argv[-1] else "plain"
            self.order.append("boot " + self.booted)
            self.w.clock.after(1, lambda: setattr(self.pi, "down", True))
            self.w.clock.after(4, self.up)
            return ""
        self.pi.on(("systemctl", "reboot"), boot)
        r = self.flash()
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(self.order, ["boot plain", "write held", "boot a"])

    def test_the_slot_named_is_written_unless_it_holds_the_image_already_and_never_the_running_one(self):
        self.holds["b"] = NEW
        r = self.flash("--slot", "b")
        self.assertEqual((r.code, r.out), (0, "pi: slot b holds %s already\n" % NEW), r.err)
        self.assertEqual((self.written, self.boots), ([], 0))
        self.setUp()
        r = self.flash("--slot", "a")
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: pi runs slot a, which cannot be written from itself: `--slot b`, or from the rescue"))
        self.setUp()
        self.holds["a"] = NEW
        r = self.flash("--slot", "a")
        self.assertEqual((r.code, r.out, self.written), (0, "pi: slot a holds %s already\n" % NEW, []), "the running slot, holding the image: nothing to write")
        self.setUp()
        self.slot, self.comes_up = "r", (NEW, "b")
        r = self.flash("--slot", "b")
        self.assertEqual((r.code, self.written, self.booted), (0, [(WIC, "b")], "b"), r.err)
        r = self.flash("--slot", "c")
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: --slot takes a or b: c is neither"))

    def test_the_task_carries_the_slot(self):
        self.flash("--slot", "b", "--detach", env={})
        self.assertEqual(added(self.w, "lin")[0][4:], ["/home/u/wk/bin/wk", "board", "flash", "pi", "x", "--slot", "b"])

    def test_from_slot_b_or_the_rescue_the_image_goes_to_slot_a(self):
        for now in ("b", "r"):
            self.setUp()
            self.slot, self.comes_up = now, (NEW, "a")
            r = self.flash()
            self.assertEqual((r.code, r.out), (0, "pi runs its bench image, %s, slot a; held (%s)\n" % (NEW, guards.HOLD)), r.err)
            self.assertEqual((self.written, self.booted), ([(WIC, "a")], "a"))

    def test_a_workspace_that_has_not_built_the_boards_image_is_refused_unless_its_build_is_queued_which_the_flash_then_waits_for(self):
        del self.lin.files[OUT + "/wk-built"]
        r = self.flash(env={})
        self.assertEqual((r.code, r.err), (1, "error: x has not built image-rpi5-64 (no %s/wk-built names its image): `wk build x image-rpi5-64` makes it\n" % OUT))
        self.assertEqual(self.w.pueue["lin"].tasks, {})
        self.assertEqual(self.w.wk("build", "x", "image-rpi5-64", "--detach").code, 0, "the image build queued (task 0, running until ended)")
        r = self.flash("--slot", "a", "--detach", env={})
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("==> x:flash:pi: the image image-rpi5-64 builds onto pi's slot a, after its build\n", r.err)
        self.assertEqual((self.w.pueue["lin"].tasks[1]["label"], self.w.pueue["lin"].tasks[1]["dependencies"]), ("x:flash:pi", [0]))

    def test_a_flash_waits_for_the_images_build_and_not_for_another_boards_flash(self):
        """2026-12-08: the Pi 4's write queued behind the Pi 5's first install."""
        self.lin.files["/home/u/wk/ws/x/build/image-rpi4-64/wk-built"] = BUILT.replace("rpi5", "rpi4")
        self.assertEqual(self.flash("--slot", "a", "--detach", env={}).code, 0)
        r = self.w.wk("board", "flash", "four", "x", "--slot", "a", "--detach")
        self.assertEqual(r.code, 0, r.err)
        tasks = self.w.pueue["lin"].tasks
        self.assertEqual([(tasks[i]["label"], tasks[i]["dependencies"]) for i in sorted(tasks)], [("x:flash:pi", []), ("x:flash:four", [])])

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

    def test_a_write_that_fails_ends_it_with_what_the_board_said(self):
        self.lin.on(("sh", "-c", board_flash.STREAM), lambda call: Result(1, "", "/dev/mmcblk0p7 reads back 123, not the image's 555\n"))
        r = self.flash()
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: slot b of pi was not written: /dev/mmcblk0p7 reads back 123, not the image's 555"))
        self.assertEqual(self.boots, 0)

    def test_a_board_that_never_comes_back_is_left_to_its_watchdog(self):
        self.comes_up = None
        start = self.w.clock.now()
        r = self.flash()
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: pi did not answer within 600 s of its reboot: the one-shot expired, and its next "
                                                              "boot is the rescue; the slot is written and whole"))
        self.assertEqual(self.w.clock.now() - start, 600)
        self.assertNotIn(guards.HOLD, self.pi.files)

    def test_a_board_that_does_not_go_down_did_not_reboot(self):
        self.pi.on(("systemctl", "reboot"), "")
        r = self.flash()
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: pi still runs the boot it had after 600 s: it did not reboot; the slot is written and whole"))

    def test_a_board_back_on_its_old_slot_or_another_image_is_not_committed(self):
        self.comes_up = (LINE, "r")
        r = self.flash()
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: pi came back running %s, not %s; the slot is written and whole" % (LINE, NEW)))
        self.setUp()
        self.comes_up = ("rpi5-64bits-mesa 0000", "b")
        r = self.flash()
        self.assertEqual(r.code, 1)
        self.assertIn("error: pi came back running rpi5-64bits-mesa 0000, not %s" % NEW, r.err)
        self.assertNotIn(guards.HOLD, self.pi.files)

    def test_a_dry_run_writes_nothing_and_tries_nothing(self):
        r = self.flash("--dry-run")
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual((self.written, self.boots), ([], 0))
        self.assertIn("would: ", r.err)


RESCUED = dict(BOARDS, four="kind=board\nbuilder=lin\nimage=image-rpi4-64\nrescue=four-rescue\nmedium=/dev/sda",
               three="kind=board\nbuilder=lin\nimage=image-rpi3-32\narch=armhf\nrescue=three-rescue\nmedium=/dev/mmcblk0",
               five="kind=board\nbuilder=lin\nimage=image-rpi5-64\nrescue=five-rescue\nmedium=/dev/sda",
               **{"four-rescue": "kind=remote\nuser=root\nlan=yes", "three-rescue": "kind=remote\nuser=root\nlan=yes",
                  # The Pi 5's: Ubuntu on its NVMe, the person's login at a LAN address, root through sudo (2026-12-07).
                  "five-rescue": "kind=remote\nuser=jmichaud\nlan=yes\nhost=192.168.1.45\npassword=1\nsudo=yes"})
TABLE = "size 27262976000\n3 13246464 524288 c\n4 13770752 39458816 f\n"
SHA = "a" * 64


class FirstInstall(unittest.TestCase):
    """A board not yet on the tailnet, whose rescue is (K21b-22): the image streamed from the builder to the rescue, written
    whole (the Pi 4's SSD) or behind the rescue's own partitions (the Pi 3's card), read back, the two files put on wkdata,
    slot a booted once, the board waited for under its own name."""

    def setUp(self):
        self.w = world(here="lin", confs=RESCUED)
        self.lin = self.w.machines["lin"]
        for ws, image in (("x", "image-rpi4-64"), ("z", "image-rpi3-32"), ("v", "image-rpi5-64")):
            self.w.workspace(ws, on="lin")
            self.lin.files["/home/u/wk/ws/%s/build/%s/wk-built" % (ws, image)] = "c0ffee %s\n%s\nwebkit-dev-ci-tools.wic.xz\n" % (image, NEW)
        self.lin.files["/home/u/wk/secrets/wifi-ssid"] = "lab\n"
        self.lin.files["/home/u/wk/secrets/wifi-psk"] = "secret\n"
        self.lin.on(("wpa_passphrase", "lab", "secret"), "network={\n\tssid=\"lab\"\n\t#psk=\"secret\"\n\tpsk=abc123\n}\n")
        self.lin.on(("sh", "-c", board_flash.TABLE), TABLE)
        self.lin.on(("sh", "-c", board_flash.SUM), SHA + "\n")
        for name, root in (("four-rescue", "/dev/mmcblk0p2"), ("three-rescue", "/dev/mmcblk0p2"), ("five-rescue", "/dev/nvme0n1p2")):
            rescue = self.w.machines[name]
            rescue.on(("sh", "-c", board_flash.ROOT), root + "\n")
            rescue.on(("sh", "-c", board_flash.READ), SHA + "\n")
            rescue.on(("sfdisk", "-d", "/dev/mmcblk0"), "/dev/mmcblk0p1 : start= 8192, size= 262144, type=c, bootable\n/dev/mmcblk0p2 : start= 270336, size= 4194304, type=83\n")
            # The Pi 4's and 5's images carry the EEPROM update (wk-ab.bb), the Pi 3's none: the rescue's plain reboot
            # applies it and boots the medium's rescue, slot r; the Pi 3's rescue boots slot a once.
            rescue.on(("sh", "-c", board_flash.EEPROM), "" if name == "three-rescue" else "staged\n")
            rescue.on(("systemctl", "reboot"), self.rebooted(name, "r"))
            rescue.on(("systemctl", "reboot", "--reboot-argument=3"), self.rebooted(name, "a"))
        for board in ("four", "three", "five"):
            self.w.machines[board].down = True

    def rebooted(self, rescue, slot):
        board = rescue.split("-")[0]

        def up():
            m = self.w.machines[board]
            m.down = False
            b = Board(m, {"four": "rpi4-64bits-mesa", "three": "rpi3-32bits-mesa", "five": "rpi5-64bits-mesa"}[board])
            b.slot = slot
            m.files[guards.VERSION] = NEW + "\n"
            for s in "ab":
                m.on(tuple(run.wk_ab("version", s)), NEW + "\n")        # every slot of a first install holds the image

            def boot(call):
                m.down = True
                self.boots.append(booted_slot(call))
                self.w.clock.after(30, lambda: (b.set(slot=booted_slot(call)), m.files.pop(guards.HOLD, None), setattr(m, "down", False)))
                return ""
            m.on(("systemctl", "reboot"), boot)

        def answer(call):
            self.w.clock.after(50, up)
            return ""
        return answer

    def flash(self, board, ws, *words):
        self.boots = []
        return self.w.wk("board", "flash", board, ws, *words, env={"PUEUE_GROUP": board})

    def test_the_pi_4s_ssd_is_written_whole_from_its_rescue_read_back_given_the_files_its_eeprom_written_and_slot_a_booted(self):
        r = self.flash("four", "x")
        self.assertEqual((r.code, r.out), (0, "four runs its bench image, %s, slot a; held (%s); its rescue is now slot r, the medium's default boot "
                                              "(four-rescue second in the boot order)\n" % (NEW, guards.HOLD)), r.err)
        self.assertIn("==> four does not answer: its first install, from its rescue four-rescue\n", r.err)
        self.assertIn("==> four-rescue runs on /dev/mmcblk0p2: the whole image goes to /dev/sda\n", r.err)
        self.assertIn("==> /dev/sda written and read back (%s, 27262976000 bytes from 0)\n" % SHA, r.err)
        stream = [e for e in r.effects if e.startswith("[lin] sh -c") and "xz -dc" in e]
        self.assertEqual(len(stream), 1)
        self.assertIn("/home/u/wk/ws/x/build/image-rpi4-64/webkit-dev-ci-tools.wic.xz '' ssh", stream[0], "nothing before the bytes: the login is root")
        self.assertIn("root@four-rescue.local", stream[0])
        self.assertIn("/dev/sda 1 0", stream[0], "the rescue decompresses the stream and lands it whole from its first byte")
        rescue = [e for e in r.effects if e.startswith("[four-rescue]")]
        self.assertEqual(len(rescue), 3, rescue)
        self.assertIn("/dev/sda8", rescue[0])
        self.assertIn("psk=abc123", rescue[0])
        self.assertNotIn("#psk", rescue[0], "the plaintext line of wpa_passphrase's is dropped")
        self.assertTrue(rescue[0].endswith(" four"), "the board's name, for its hostname")
        # The EEPROM update, from the image's slot a boot partition to the rescue's own (the card's p1), then a plain reboot.
        self.assertTrue(rescue[1].endswith(" /dev/sda3 /dev/mmcblk0p1"), rescue[1])
        self.assertIn("wk-pieeprom.upd", rescue[1])
        self.assertEqual(rescue[2], "[four-rescue] systemctl reboot")
        self.assertIn("==> the image's EEPROM update is on /dev/mmcblk0p1, four-rescue's boot partition: its next boot writes the EEPROM (the boot order: "
                      "/dev/sda first), and the medium's own rescue, slot r, comes up as four.local\n", r.err)
        self.assertIn("==> four runs slot r, the medium's own rescue: the EEPROM is written; slot a next\n", r.err)
        self.assertEqual(self.boots, ["a"])
        self.assertEqual(self.w.machines["four"].files[guards.HOLD], "")

    def test_the_pi_5s_rescue_takes_every_command_under_sudo_and_the_stream_after_the_passwords_line(self):
        r = self.flash("five", "v")
        self.assertEqual((r.code, r.out), (0, "five runs its bench image, %s, slot a; held (%s); its rescue is now slot r, the medium's default boot "
                                              "(five-rescue second in the boot order)\n" % (NEW, guards.HOLD)), r.err)
        self.assertIn("==> five-rescue runs on /dev/nvme0n1p2: the whole image goes to /dev/sda\n", r.err)
        stream = [e for e in r.effects if e.startswith("[lin] sh -c") and "xz -dc" in e][0]
        self.assertIn("jmichaud@192.168.1.45", stream)
        self.assertIn("sudo -S -k -p", stream)
        self.assertIn("webkit-dev-ci-tools.wic.xz '1\n' ssh", stream, "the password's line goes down the stream before the bytes")
        rescue = [e for e in r.effects if e.startswith("[five-rescue]")]
        self.assertTrue(rescue[1].endswith(" /dev/sda3 /dev/nvme0n1p1"), "the update goes on the NVMe's boot partition, the rescue's own")
        self.assertEqual(rescue[2], "[five-rescue] systemctl reboot")

    def test_a_pi_4_that_comes_up_elsewhere_than_slot_r_after_the_eeprom_boot_is_reported(self):
        self.w.machines["four-rescue"].on(("systemctl", "reboot"), self.rebooted("four-rescue", "b"))
        r = self.flash("four", "x")
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: four came up in slot b, where the EEPROM's write was to boot the medium's default, slot r"))
        self.assertEqual(self.boots, [])

    def test_the_pi_3_without_an_eeprom_is_booted_into_slot_a_once_and_held(self):
        r = self.flash("three", "z")
        self.assertEqual((r.code, r.out), (0, "three runs its bench image, %s, slot a; held (%s); its rescue three-rescue is the next boot after it\n" % (NEW, guards.HOLD)), r.err)
        self.assertIn("==> the image carries no EEPROM update (three has no EEPROM): slot a booted once from three-rescue; three answers three.local on the LAN\n", r.err)
        self.assertEqual(self.boots, [])
        self.assertEqual(self.w.machines["three"].files[guards.HOLD], "")

    def test_the_pi_3s_card_takes_the_layout_behind_its_rescue_and_the_two_entries(self):
        r = self.flash("three", "z")
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("==> three-rescue runs on /dev/mmcblk0: the image's partitions 3 to 8 go behind its rescue, at the image's own offsets\n", r.err)
        offset = 13246464 * 512
        stream = [e for e in r.effects if e.startswith("[lin] sh -c") and "xz -dc" in e][0]
        self.assertIn("webkit-dev-ci-tools.wic.xz '' ssh", stream)
        self.assertIn("/dev/mmcblk0 %d %d" % (offset + 1, offset // board_flash.MIB), stream, "the rescue lands the bytes from the image's third partition on")
        self.assertIn("==> /dev/mmcblk0 written and read back (%s, %d bytes from %d)\n" % (SHA, 27262976000 - offset, offset), r.err)
        rescue = [e for e in r.effects if e.startswith("[three-rescue]")]
        self.assertEqual(len(rescue), 5, rescue)
        self.assertIn("13246464,524288,c 13770752,39458816,f", rescue[0])
        self.assertLess(r.effects.index(rescue[0]), r.effects.index(stream), "the entries before the bytes: sfdisk's empty EBR is under the image's")
        self.assertIn("partx -a --nr 3:", rescue[1])
        self.assertGreater(r.effects.index(rescue[1]), r.effects.index(stream), "the kernel told after the bytes, the image's EBRs in place")
        self.assertIn("/dev/mmcblk0p8", rescue[2])
        self.assertTrue(rescue[3].endswith(" /dev/mmcblk0p3 /dev/mmcblk0p1"), rescue[3])
        self.assertEqual(rescue[4], "[three-rescue] systemctl reboot --reboot-argument=3")

    def test_a_card_whose_rescue_reaches_past_the_images_third_partition_is_refused(self):
        self.w.machines["three-rescue"].on(("sfdisk", "-d", "/dev/mmcblk0"), "/dev/mmcblk0p1 : start= 8192, size= 262144, type=c, bootable\n/dev/mmcblk0p2 : start= 270336, size= 16777216, type=83\n")
        r = self.flash("three", "z")
        self.assertEqual(r.code, 1)
        self.assertIn("error: three-rescue runs its rescue on /dev/mmcblk0, whose partitions 1 and 2 end at sector 17047552, past the image's third partition at 13246464", r.err)
        self.assertEqual([e for e in r.effects if "xz -dc" in e], [])

    def test_a_read_back_that_differs_is_not_booted(self):
        self.w.machines["four-rescue"].on(("sh", "-c", board_flash.READ), "b" * 64 + "\n")
        r = self.flash("four", "x")
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: /dev/sda reads back %s, not the image's %s: not booted" % ("b" * 64, SHA)))
        self.assertEqual([e for e in r.effects if "reboot" in e], [])

    def test_without_the_fleets_wifi_on_the_builder_nothing_is_written(self):
        del self.lin.files["/home/u/wk/secrets/wifi-psk"]
        r = self.flash("four", "x")
        self.assertEqual(r.code, 1)
        self.assertIn("error: the fleet's Wi-Fi is not on lin: `wk key set wifi-ssid` and `wk key set wifi-psk`", r.err)
        self.assertEqual([e for e in r.effects if "xz -dc" in e], [])

    def test_a_board_that_does_not_come_up_under_its_name_names_its_wifi_and_key(self):
        self.w.machines["three-rescue"].on(("systemctl", "reboot", "--reboot-argument=3"), "")
        r = self.flash("three", "z")
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: three did not answer within 300 s of its first boot: the one-shot expired, and its next boot "
                                                              "is the rescue (three-rescue); its Wi-Fi is what to check"))

    def test_a_pi_4_that_does_not_come_up_after_the_eeprom_boot_names_the_boot_order_and_the_wifi(self):
        self.w.machines["four-rescue"].on(("systemctl", "reboot"), "")
        r = self.flash("four", "x")
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: four did not answer within 300 s of the boot that writes its EEPROM: the boot order did "
                                                              "not take (four-rescue, its rescue, answers then, /dev/mmcblk0 still first) or its Wi-Fi did not"))

    def test_a_rescue_whose_root_is_not_a_device_writes_nothing(self):
        """Whether the image goes whole or behind the rescue depends on it: /dev/root unresolved would send the Pi 3's whole
        image over the card it runs from."""
        self.w.machines["three-rescue"].on(("sh", "-c", board_flash.ROOT), "/dev/root\n")
        r = self.flash("three", "z")
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: three-rescue does not say which device its root is on (/dev/root): nothing written, "
                                                              "since whether the image goes whole to /dev/mmcblk0 or behind the rescue depends on it"))
        self.assertEqual([e for e in r.effects if "xz" in e or "dd" in e], [])

    def test_a_rescue_that_does_not_answer_is_named_with_its_address_and_nothing_is_written(self):
        """The Pi 4's SD rescue, 2026-12-08: behind a bootable SSD in the boot order, it no longer boots."""
        self.w.machines["four-rescue"].down = True
        r = self.flash("four", "x")
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: four-rescue, four's rescue, does not answer ssh at root@four-rescue.local: the first "
                                                              "install needs it up (its conf's host= and password=; an old SD rescue boots only while no bench "
                                                              "medium is bootable ahead of it in the boot order)"))
        self.assertEqual([e for e in r.effects if "xz" in e], [])

    def test_an_update_that_cannot_be_copied_ends_before_any_boot(self):
        self.w.machines["four-rescue"].on(("sh", "-c", board_flash.EEPROM), Result(1, "", "mount: /dev/sda3: can't read superblock\n"))
        r = self.flash("four", "x")
        self.assertEqual(r.code, 1)
        self.assertIn("error: the image's EEPROM update was not read from /dev/sda3 or put on /dev/mmcblk0p1: ", r.err)
        self.assertEqual([e for e in r.effects if "reboot" in e], [])


class TestTheStreamScripts(unittest.TestCase):
    """STREAM on the builder and LAND on the rescue run by a real sh with a real xz: the bytes the medium gets are the image's
    from the first byte asked, after the password's line where there is one (the stream never ran live before 2026-12-07
    night: its `shift` had dropped the ssh word itself)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.image = bytes(range(256)) * 4096 + b"tail"
        with open(self.tmp + "/img", "wb") as f:
            f.write(self.image)
        subprocess.run(["xz", "-k", self.tmp + "/img"], check=True)

    def test_the_stream_sends_the_compressed_bytes_after_the_prefix_to_the_command_after_it(self):
        r = subprocess.run(["sh", "-c", board_flash.STREAM, self.tmp + "/img.xz", "1\n", "sh", "-c", 'cat > "$0"', self.tmp + "/got"], capture_output=True)
        self.assertEqual((r.returncode, r.stderr), (0, b""))
        with open(self.tmp + "/img.xz", "rb") as f, open(self.tmp + "/got", "rb") as g:
            self.assertEqual(g.read(), b"1\n" + f.read())

    def test_the_landing_decompresses_from_the_first_byte_asked_into_the_medium_at_its_mib(self):
        with open(self.tmp + "/img.xz", "rb") as f:
            r = subprocess.run(["sh", "-c", board_flash.LAND, self.tmp + "/medium", "1", "0"], stdin=f, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(self.tmp + "/medium", "rb") as g:
            self.assertEqual(g.read(), self.image)
        offset = 1024 * 1024
        with open(self.tmp + "/img.xz", "rb") as f:
            r = subprocess.run(["sh", "-c", board_flash.LAND, self.tmp + "/card", str(offset + 1), "1"], stdin=f, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(self.tmp + "/card", "rb") as g:
            got = g.read()
        self.assertEqual((got[:offset], got[offset:]), (bytes(offset), self.image[offset:]), "the bytes from the offset land at the same offset")


SFDISK = shutil.which("sfdisk") or shutil.which("sfdisk", path="/usr/sbin:/sbin")


@unittest.skipUnless(SFDISK, "sfdisk is not on this machine")
class TestTheSlotWrite(unittest.TestCase):
    """The builder's TABLE, EBR and SUMS and the board's LAND_SLOT, run by a real sh, sfdisk, xz and dd on an image of wk's
    layout made small (its partitions 3 and 5 filled with bytes of their own), the board's devices files (the seams
    WK_FLASH_CHOSEN and WK_FLASH_BASE): slot b's two files get the image's partitions 3 and 5, read back."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.img = self.tmp + "/img"
        mib = 1024 * 1024
        with open(self.img, "wb") as f:
            f.truncate(40 * mib)
        # The layout in miniature: p1, p2 primaries, p3 primary, p4 extended with p5 (and p6, p7, p8) logical, 2 MiB each.
        script = "".join("start=%d, size=4096, type=%s\n" % (2048 + 4096 * i, t) for i, t in enumerate(("c", "83", "c")))
        script += "start=%d, size=%d, type=f\n" % (2048 + 4096 * 3, 4096 * 6 + 2048 * 4)
        for i in range(4):
            script += "start=%d, size=4096, type=%s\n" % (2048 + 4096 * 3 + 2048 + (4096 + 2048) * i, "83" if i % 2 == 0 else "c")
        r = subprocess.run([SFDISK, "--no-reread", "--no-tell-kernel", "-q", self.img], input=script.encode(), capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        table = subprocess.run([SFDISK, "-d", self.img], capture_output=True, text=True).stdout
        self.parts = {}
        for line in table.splitlines():
            if line.startswith(self.img):
                words = line.replace(",", "").split()
                self.parts[int(words[0][len(self.img):])] = (int(words[words.index("start=") + 1]), int(words[words.index("size=") + 1]))
        self.assertEqual(sorted(self.parts), [1, 2, 3, 4, 5, 6, 7, 8])
        self.bytes = {}
        with open(self.img, "r+b") as f:
            for n in (3, 5):
                start, size = self.parts[n]
                self.bytes[n] = bytes([n]) * (size * 512 - 7) + b"end%d..." % n
                f.seek(start * 512)
                f.write(self.bytes[n])
        subprocess.run(["xz", "-0", self.img], check=True)
        self.xz = self.img + ".xz"

    def sh(self, script, *args, stdin=None, env=None):
        env = dict(env or os.environ)
        env["PATH"] = env.get("PATH", "") + ":/usr/sbin:/sbin"       # sfdisk, which a builder has on its PATH
        return subprocess.run(["sh", "-c", script] + list(args), stdin=stdin, capture_output=True, text=True, env=env)

    def test_the_builder_reads_the_slot_a_partitions_and_their_sums_and_the_board_lands_them_in_slot_b_and_reads_them_back(self):
        r = self.sh(board_flash.TABLE, self.xz)
        self.assertEqual(r.returncode, 0, r.stderr)
        found = {line.split()[0]: line.split()[1:] for line in r.stdout.splitlines()}
        self.assertEqual((found["3"][:2], found["4"][:2]), ([str(v) for v in self.parts[3]], [str(v) for v in self.parts[4]]))
        # The types too, which sfdisk prints as one token (`type=c`): the Pi 3's SD got 83 for both without them (STATUS.md, 2026-12-08).
        self.assertEqual((found["3"][2:], found["4"][2:]), (["c"], ["f"]))
        r = self.sh(board_flash.EBR, self.xz, found["4"][0])
        self.assertEqual((r.returncode, r.stdout.split()), (0, [str(v) for v in self.parts[5]]), r.stderr)
        s3, n3 = found["3"][:2]
        s5, n5 = r.stdout.split()
        r = self.sh(board_flash.SUMS, self.xz, s3, n3, s5, n5)
        self.assertEqual(r.returncode, 0, r.stderr)
        want = [hashlib.sha256(self.bytes[3]).hexdigest(), hashlib.sha256(self.bytes[5]).hexdigest()]
        self.assertEqual(r.stdout.split(), want)
        # The board: booted from partition 1 (slot r), its medium's partitions the files base6 and base7.
        chosen = self.tmp + "/chosen"
        os.makedirs(chosen)
        with open(chosen + "/partition", "wb") as f:
            f.write(b"\0\0\0\1")
        env = dict(os.environ, WK_FLASH_CHOSEN=chosen, WK_FLASH_BASE=self.tmp + "/dev")
        with open(self.xz, "rb") as f:
            r = self.sh(board_flash.LAND_SLOT, "b", s3, n3, s5, n5, want[0], want[1], stdin=f, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.splitlines()[-1], "slot b written: boot partition 6, root %s/dev7" % self.tmp)
        for n, dev in ((3, "dev6"), (5, "dev7")):
            with open("%s/%s" % (self.tmp, dev), "rb") as g:
                self.assertEqual(g.read(), self.bytes[n])
        # The running system's own slot is refused, and a sum that differs ends it after the read-back.
        with open(chosen + "/partition", "wb") as f:
            f.write(b"\0\0\0\6")
        with open(self.xz, "rb") as f:
            r = self.sh(board_flash.LAND_SLOT, "b", s3, n3, s5, n5, want[0], want[1], stdin=f, env=env)
        self.assertEqual((r.returncode, r.stderr.strip()), (1, "slot b is the running system (boot partition 6): a slot is written from another"))
        with open(chosen + "/partition", "wb") as f:
            f.write(b"\0\0\0\1")
        with open(self.xz, "rb") as f:
            r = self.sh(board_flash.LAND_SLOT, "a", s3, n3, s5, n5, want[0], "f" * 64, stdin=f, env=env)
        self.assertEqual((r.returncode, r.stderr.strip()), (1, "%s/dev5 reads back %s, not the image's %s" % (self.tmp, want[1], "f" * 64)))

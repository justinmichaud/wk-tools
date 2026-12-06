"""Bring a bench board up on its bench image and hold it there.

`wk board boot <board>` runs on the board's builder (typed anywhere, it is typed there), which reaches the board over
the tailnet (PLAN.md K21b-4). The board is the command's positional, not `--on <board>`: the board is what the command
acts on, not where it runs, and dispatch reads a positional named <board> as it reads `--on <board>`, so nothing else
changes there.

A board's medium holds one bench image, which hosts every WebKit version (AB-STATUS.md K21b), so any boot of it is the
bench image again, and an image change is a reflash (`wk build --help`). So:
  - the board answers ssh with the bench image's version file (/usr/share/cross-target-info-version): it is only held;
  - the board answers and the file is missing or names another target: it runs something else, which no reboot of it
    changes, so nothing is done and the exit is 1 (reflash it);
  - the board does not answer: a board whose conf names a `workstation=` (the Pi 5, whose default boot is the person's
    workstation on its NVMe, never written) is sent to its USB SSD once: on the workstation, over ssh as its login,
    `sudo -n vcmailbox 0x0003808b 4 4 0xf64` (rpi-eeprom's set_reboot_order, bootloader 2025.01.22 or later: USB, then
    NVMe, then restart; a one-shot the bootloader clears, the EEPROM's BOOT_ORDER untouched), then `sudo -n reboot`.
    Another board (the Pi 3, the Pi 4) has nothing to type to while it does not answer, and boots its bench image
    whenever it starts: wk waits for it (power it on).
Then wk waits up to wk_boot_wait seconds for the board to answer, prints the version line it reads back, and holds the
board: /run/wk-keep-running, without which the image's watchdog reboots it (from 10 minutes after boot, each minute:
lib/wk/bench/yocto/wk-bench.bb), the Pi 5 back to its workstation. A bench or a collection task asserts the hold again
at its start and removes it at its end (K21b-6), so an idle board falls back.

Exit code: 0 the board is up on its bench image and held, 1 it did not come up in time, or it runs another image."""

import shlex

from wk.bench import guards
from wk.core import act
from wk.core.act import die, info
from wk.core.decl import Command
from wk.core.hooks import OK, UNKNOWN
from wk.core.machine import Ssh
from wk.core.vars import VARS

COMMAND = Command(on=("linux",), takes=("board",), board=True)
HOLD = "/run/wk-keep-running"
FLASH = "flash %s's image onto its medium (`wk build --help` says how)"
# rpi-eeprom's set_reboot_order (v2025.01.22): the mailbox tag 0x0003808b, one word of order read from its lowest nibble
# up: 4 USB, 6 NVMe, f restart. The old tree's value, which booted the Pi 5's USB SSD (2026-09).
ORDER = ["sudo", "-n", "vcmailbox", "0x0003808b", "4", "4", "0xf64"]
# A board that is starting answers ssh once its sshd and Tailscale are up; each probe of one that is not is bounded by
# ssh's own ConnectTimeout (lib/wk/core/machine.py), so a probe every 10 s costs at most that again.
POLL = 10
# ssh exits 255 when the session ends under it, which is what a reboot does to the session that typed it (the old
# tree's boot helper detached its reboot for that reason); it is not a failure of the reboot.
SSH_FAILED = 255


def workstation(board, here):
    """Set the Pi 5's one-shot boot order on its workstation and reboot it there; ssh from this builder."""
    user, _, host = board.get("workstation").rpartition("@")
    to = Ssh(host, user or None)
    info("%s boots its workstation by default: on %s, the one-shot boot order to its USB SSD, then a reboot" % (board.name, host))
    r = here.act(to.argv(ORDER))
    if not r.ok:
        die("`%s` failed on %s (exit %d): %s\n    the workstation must answer ssh as %s and let that login run vcmailbox and "
            "reboot under `sudo -n`" % (shlex.join(ORDER), host, r.rc, (r.err or r.out).strip(), user or "this login"))
    if r.out.strip():
        info("vcmailbox: %s" % r.out.strip())
    r = here.act(to.argv(["sudo", "-n", "reboot"]))
    if not r.ok and r.rc != SSH_FAILED:
        die("`sudo -n reboot` failed on %s (exit %d): %s" % (host, r.rc, (r.err or r.out).strip()))


def main(args, inv):
    board = args.board
    c = guards.context(inv, board)
    row = guards.image(c)
    if row.status not in (OK, UNKNOWN):
        die("%s answers and does not run its bench image: %s\n    a reboot boots the same medium: %s" % (board.name, row.detail, FLASH % board.get("image")))
    if row.status == OK:
        info("%s is up on its bench image already: it is only held" % board.name)
    else:
        if board.get("workstation"):
            workstation(board, inv.here)
        else:
            info("%s does not answer: it boots its bench image whenever it starts, so wk waits for it (power it on)" % board.name)
        if act.flags.dry_run:
            return 0
        wait = VARS["wk_boot_wait"]
        info("waiting up to %d s for %s to answer ssh" % (wait, board.name))
        read = []
        inv.clock.wait_until(lambda: read.append(guards.image(c)) or read[-1].status != UNKNOWN, wait, POLL)
        row = read[-1]
        if row.status == UNKNOWN:
            die("%s did not answer ssh within %d s: check its power and its Wi-Fi (it joins the tailnet as %s)%s"
                % (board.name, wait, board.name, "; and that the workstation's bootloader is 2025.01.22 or later "
                   "(`sudo rpi-eeprom-update` there): an older one ignores the one-shot boot order and boots the workstation"
                   if board.get("workstation") else ""))
        if row.status != OK:
            die("%s came up and does not run its bench image: %s\n    %s" % (board.name, row.detail, FLASH % board.get("image")))
    c.m.write(HOLD, "")
    print("%s runs its bench image, %s; held (%s)" % (board.name, row.detail, HOLD))

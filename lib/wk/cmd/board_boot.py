"""Bring a bench board up on its bench image and hold it there.

`wk board boot <board>` runs on the board's builder (typed anywhere, it is typed there), which reaches the board over
the tailnet (PLAN.md K21b-4). The board is the command's positional, not `--on <board>`: the board is what the command
acts on, not where it runs, and dispatch reads a positional named <board> as it reads `--on <board>`, so nothing else
changes there.

A board's medium holds one bench image, which hosts every WebKit version (AB-STATUS.md K21b), so any boot of it is the
bench image again, and an image change is a reflash (`wk build --help`). Every board is the same (the Pi 5 too, from its
SD card, since 2026-12-06): wk has nothing to type to a board that does not answer. So:
  - the board answers ssh with the bench image's version file (/usr/share/cross-target-info-version): it is only held;
  - the board answers and the file is missing or names another target: it runs something else, which no reboot of it
    changes, so nothing is done and the exit is 1 (reflash it);
  - the board does not answer: it boots its bench image whenever it starts, so wk waits for it (power it on).
Then wk waits up to wk_boot_wait seconds for the board to answer, prints the version line it reads back, and holds the
board: /run/wk-keep-running, without which the image's watchdog reboots it into the same image (from 10 minutes after
boot, each minute: lib/wk/bench/yocto/wk-bench.bb). A bench or a collection task asserts the hold again at its start
and removes it at its end (K21b-6), so an idle board reboots.

Since K21b-15 the medium holds two slots (lib/wk/bench/yocto/wk-ab.sh): the line names the slot the board runs and
whether it is committed, and a tried slot (a flash that did not finish, which the image's watchdog returns to the
committed slot by itself) is not held, so that it is returned.

Exit code: 0 the board is up on its bench image and held, 1 it did not come up in time, it runs another image, or it
runs a tried slot."""

from wk.bench import guards
from wk.cmd import board_flash
from wk.core import act
from wk.core.act import die, info
from wk.core.decl import Command
from wk.core.hooks import OK, UNKNOWN
from wk.core.vars import VARS

COMMAND = Command(on=("linux",), takes=("board",), board=True)
HOLD = guards.HOLD
FLASH = "flash %s's image onto its medium (`wk build --help` says how)"
# A board that is starting answers ssh once its sshd and Tailscale are up; each probe of one that is not is bounded by
# ssh's own ConnectTimeout (lib/wk/core/machine.py), so a probe every 10 s costs at most that again.
POLL = 10


def main(args, inv):
    board = args.board
    c = guards.context(inv, board)
    row = guards.image(c)
    if row.status not in (OK, UNKNOWN):
        die("%s answers and does not run its bench image: %s\n    a reboot boots the same medium: %s" % (board.name, row.detail, FLASH % board.get("image")))
    if row.status == OK:
        info("%s is up on its bench image already: it is only held" % board.name)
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
            die("%s did not answer ssh within %d s: check its power and its Wi-Fi (it joins the tailnet as %s)"
                % (board.name, wait, board.name))
        if row.status != OK:
            die("%s came up and does not run its bench image: %s\n    %s" % (board.name, row.detail, FLASH % board.get("image")))
    slot, state = board_flash.slot_of(c)
    if state == "tried":
        die("%s runs slot %s tried and not committed: a flash that did not finish; not held, so that the image's watchdog reboots it into its "
            "committed slot within minutes" % (board.name, slot))
    c.m.write(HOLD, "")
    print("%s runs its bench image, %s, slot %s, committed; held (%s)" % (board.name, row.detail, slot, HOLD))

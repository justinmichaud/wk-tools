"""A bench board's other slot written with the image a workspace built, over the tailnet, tried once, verified, and
committed, or the board stays on its image (PLAN.md K21b-15; AB-STATUS.md "Media, remote flashing and recovery").

`wk board flash <board> <ws>` is typed on the board's builder (typed anywhere, it is typed there), where the workspace
built the board's image (`wk build <ws> <the board's image preset>`), and runs as a task in the board's group, one at a
time there, so nothing else touches the board meanwhile; the command is re-entered inside the task. The steps:
  1. the image: the workspace's `wk-built` of the board's image preset names the .wic.xz and upstream's version line
     (`<target> <hash>`, which the image carries as /usr/share/cross-target-info-version);
  2. which system the board runs (`wk-ab slot`, lib/wk/bench/yocto/wk-ab.sh: the rescue, a or b) and what the slot to
     write holds (`wk-ab version`): the slot named by --slot, else the other arm's (from the rescue, a), never the
     running one's own; a slot that holds this image's hash already is left as it is;
  3. the .wic.xz is sent whole to the board's wkdata (rsync over wk's ssh options: the bytes a first install writes,
     nothing of wk's cut from them), and the board writes the other arm's slot from it with its own tools (WRITE, typed
     over ssh as the guards' scripts are): the image decompressed sparse beside it, its partition table read (sfdisk
     -d), its slot a's boot partition and root copied with dd into the arm's two partitions and each read back by
     sha256. A slot is whole: its own firmware, kernel, cmdline and root, so any change of the image is fail-safe;
     the running system's own slot is never written (from the rescue the image goes to slot a, from an arm to the
     other);
  4. `wk-ab boot <slot>`: the slot, once. The board is waited for as `wk board boot` waits it: until it stops
     answering, then until it answers again, up to wk_boot_wait each;
  5. it answers in that slot (`wk-ab slot`) with the image's own version line (the `image` guard), and the board is
     held (/run/wk-keep-running) as `wk board boot` holds it. Anything else ends the task failed naming what was read:
     the one-shot expired or will, and the board's next boot is the rescue. Nothing to recover.
Never typed by `wk ab`: an A/B runs on the image the board has, and never reboots a board.

Exit code: 0 the board runs the image in that slot and is held, 1 otherwise (the log's end and path in the
failure). With --detach it is 0 once the task is queued, and `wk status --on <builder>` shows it."""

import os
import shlex

from wk import webkit
from wk.bench import guards
from wk.core import act, seams
from wk.core.act import die, info
from wk.core.decl import Command, Opt
from wk.core.errors import Unreachable
from wk.core.hooks import OK, UNKNOWN
from wk.core.machine import SSH, Ssh
from wk.core.vars import VARS
from wk.tasks import launch

COMMAND = Command(on=("linux",), takes=("board", "ws"), board=True,
                  opts=(Opt("--slot", "the slot to write, a or b (the other arm's by default: from the rescue, a)", "slot"),
                        Opt("--detach", "return once the flash is queued")))
# On the board: where the image lands, under wkdata (wk-ab.bb binds /var/wk from it), beside the slots and the payloads.
IMAGES = "/var/wk/image"
POLL = 10
# On the board, as root: $0 the .wic.xz there, $1 the slot to write (a or b). POSIX sh and what BusyBox has, with xz and
# sfdisk (ab.conf). A slot is two partitions of the medium the running system booted from (/proc/device-tree/chosen/
# bootloader names the boot partition; the medium is the boot partition's device): a's are 2 and 6, b's 3 and 7. The
# image's slot a (its partitions 2 and 6) is what every slot of it holds, so it is the source for either slot; wic
# aligns every partition to 4 MiB, so the copies are in MiB where the sizes allow and in sectors otherwise (a boot
# partition wic sized to its files: 681574 sectors on the first image, moose, 2026-12-08). Each partition is read back
# by sha256 over its length. dd's own chatter goes nowhere (BusyBox's dd has no status=).
WRITE = r"""set -eu
xz=$0 slot=$1
case $slot in a) boot=2 root=6;; b) boot=3 root=7;; *) echo "no slot $slot" >&2; exit 1;; esac
chosen=/proc/device-tree/chosen/bootloader
[ -e "$chosen/partition" ] || { echo "not booted by the Pi firmware: no $chosen/partition" >&2; exit 1; }
mine=$(printf '%d' "0x$(od -An -tx1 "$chosen/partition" | tr -d ' \n')")
[ "$mine" != "$boot" ] || { echo "slot $slot is the running system (boot partition $boot): a slot is written from another" >&2; exit 1; }
dev=$(awk '$2 == "/" { print $1 }' /proc/mounts | head -n 1)
case $dev in /dev/mmcblk*p[0-9]|/dev/nvme*p[0-9]) base=${dev%p[0-9]}p;; /dev/sd[a-z][0-9]) base=${dev%[0-9]};; *) echo "the root is $dev, not a partition of a medium wk knows" >&2; exit 1;; esac
img=${xz%.xz}
rm -f "$img"
xz -dc "$xz" | dd of="$img" bs=1M conv=sparse 2>/dev/null
part() { sfdisk -d "$img" | awk -v p="$img$1" -v k="$2=" '$1 == p { for (i = 3; i < NF; i++) if ($i == k) { sub(",", "", $(i+1)); print $(i+1) } }'; }
copy() {     # the image's partition $1 into the medium's partition $2, read back
    s=$(part "$1" start) n=$(part "$1" size)
    [ -n "$s" ] && [ -n "$n" ] || { echo "the image's partition table has no partition $1" >&2; exit 1; }
    if [ $((s % 2048)) = 0 ] && [ $((n % 2048)) = 0 ]; then bs=1M s=$((s / 2048)) n=$((n / 2048)); else bs=512; fi
    dd if="$img" of="$base$2" bs=$bs skip=$s count=$n conv=fsync 2>/dev/null
    want=$(dd if="$img" bs=$bs skip=$s count=$n 2>/dev/null | sha256sum | cut -d' ' -f1)
    got=$(dd if="$base$2" bs=$bs count=$n 2>/dev/null | sha256sum | cut -d' ' -f1)
    [ "$want" = "$got" ] || { echo "$base$2 reads back $got, not the image's partition $1 $want" >&2; exit 1; }
    echo "$base$2 written from the image's partition $1 ($got)"
}
copy 2 $boot
copy 6 $root
sync
rm -f "$img"
echo "slot $slot written: boot partition $boot, root $base$root"
"""


def slot_of(c):
    """The system the board runs now, by its `wk-ab slot`: r (the rescue), a or b."""
    r = c.m.run(["wk-ab", "slot"])
    words = r.out.split()
    if not r.ok or len(words) != 1 or words[0] not in ("r", "a", "b"):
        die("%s does not say which slot it runs: %s" % (c.conf.name, guards.said(r, "wk-ab slot")))
    return words[0]


def main(args, inv):
    board = args.board
    ws = launch.workspace(inv, args.ws, "board flash")
    if args.slot not in (None, "a", "b"):
        die("--slot takes a or b: %s is neither" % args.slot)
    preset = webkit.resolve(board.get("image"), inv.fleet.here.kind)
    out = ws.path + "/build"
    record = inv.here.read(webkit.built(preset, out))
    lines = (record or "").splitlines()
    wic = [f for f in lines[2:] if f.endswith(".wic.xz")]
    if len(lines) < 3 or not wic:
        die("%s has not built %s (no %s names its image): `wk build %s %s` makes it" % (ws.name, preset.name, webkit.built(preset, out), ws.name, preset.name))
    version, image = lines[1], "%s/%s" % (webkit.output(preset, out), wic[0])
    label = "%s:flash:%s" % (ws.name, board.name)
    if inv.env.get("PUEUE_GROUP") != board.name:
        info("%s: %s (%s) onto %s's other slot, tried once, then committed" % (label, wic[0], version, board.name))
        tasks = inv.tasks(inv.here)
        argv = launch.bounded([os.path.join(inv.wk_home, "bin", "wk"), "board", "flash", board.name, ws.name] + (["--slot", args.slot] if args.slot else []),
                              VARS["wk_flash_wait"])
        id = tasks.add(argv, label, group=board.name)
        if id is None:
            return 0
        if args.detach:
            info("task %d is queued in %s's group: `wk status --on %s` shows it" % (id, board.name, inv.fleet.hostname))
            return 0
        tasks.follow(id)
        task = tasks.wait(id)
        if task.state != seams.DONE:
            launch.failed(tasks, task, label)
        return 0
    c = guards.context(inv, board)
    row = guards.image(c)
    if row.status == UNKNOWN:
        die("%s does not answer ssh: `wk board boot %s` first" % (board.name, board.name))
    if row.status != OK:
        die("%s does not run its bench image, which alone can write a slot: %s\n    %s" % (board.name, row.detail, row.remedy))
    now = slot_of(c)
    # The slot named, else from the rescue slot a and from an arm the other arm; never the running system's own.
    other = args.slot or ("b" if now == "a" else "a")
    if other == now:
        die("%s runs slot %s, which cannot be written from itself: `--slot %s`, or from the rescue" % (board.name, now, "b" if now == "a" else "a"))
    held = c.m.run(["wk-ab", "version", other])
    if held.ok and held.out.strip() == version:
        info("%s: slot %s holds %s already: nothing written" % (board.name, other, version))
        c.m.write(guards.HOLD, "") if now == other else None
        print("%s: slot %s holds %s already" % (board.name, other, version))
        return 0
    info("%s runs slot %s, %s; slot %s holds %s; the image goes there" % (board.name, now, row.detail, other, held.out.strip() or "no image"))
    there = "%s/%s" % (IMAGES, wic[0])
    r = inv.here.act(["rsync", "-a", "--mkpath", "-e", shlex.join(["ssh"] + SSH), image, "%s:%s/" % (Ssh(board.name, board.get("user")).to, IMAGES)])
    if not r.ok:
        die("the image did not reach %s: %s" % (board.name, guards.said(r, "rsync")))
    r = c.m.act(["sh", "-c", WRITE, there, other])
    if not r.ok:
        die("slot %s of %s was not written: %s" % (other, board.name, guards.said(r, "the write")))
    info(r.out.strip())
    if act.flags.dry_run:
        return 0
    try:
        c.m.act(["wk-ab", "boot", other])
    except Unreachable:
        pass     # the reboot cut the ssh session: expected
    wait = VARS["wk_boot_wait"]
    info("slot %s booted once: waiting up to %d s for %s to go down, then up to %d s for it to answer" % (other, wait, board.name, wait))
    if not inv.clock.wait_until(lambda: guards.image(c).status == UNKNOWN, wait, POLL):
        die("%s still answers on slot %s after %d s: it did not reboot (its log says why); it is on its old image" % (board.name, now, wait))
    read = []
    inv.clock.wait_until(lambda: read.append(guards.image(c)) or read[-1].status != UNKNOWN, wait, POLL)
    row = read[-1]
    if row.status == UNKNOWN:
        die("%s did not answer within %d s of its reboot: the one-shot expired, and its next boot is the rescue (`wk board boot %s` "
            "waits for it)" % (board.name, wait, board.name))
    came = slot_of(c)
    if came != other or row.detail != version:
        die("%s came back in slot %s running %s, where slot %s with %s was expected: it is on its old image"
            % (board.name, came, row.detail, other, version))
    c.m.write(guards.HOLD, "")
    print("%s runs its bench image, %s, slot %s; held (%s)" % (board.name, version, other, guards.HOLD))

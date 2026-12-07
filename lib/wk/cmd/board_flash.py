"""A bench board's other slot written with the image a workspace built, over the tailnet, tried once, verified, and
committed, or the board stays on its image (PLAN.md K21b-15; AB-STATUS.md "Media, remote flashing and recovery").

`wk board flash <board> <ws>` is typed on the board's builder (typed anywhere, it is typed there), where the workspace
built the board's image (`wk build <ws> <the board's image preset>`), and runs as a task in the board's group, one at a
time there, so nothing else touches the board meanwhile; the command is re-entered inside the task. The steps:
  1. the image: the workspace's `wk-built` of the board's image preset names the .wic.xz and upstream's version line
     (`<target> <hash>`, which the image carries as /usr/share/cross-target-info-version);
  2. the board runs a committed slot (`wk-ab slot`, lib/wk/bench/yocto/wk-ab.sh): a tried boot is a flash that did not
     finish, which the image's watchdog returns to the committed slot by itself; then this is typed again;
  3. the .wic.xz is sent whole to the board's wkdata (rsync over wk's ssh options: the bytes a person flashes, nothing
     of wk's cut from them), and the board writes its other slot from it with its own tools (WRITE, typed over ssh as the
     guards' scripts are): the image decompressed sparse beside it, its partition table read (sfdisk -d), its first root
     partition copied with dd into the other slot's root partition and both read back by sha256, its boot partition
     copied out and mounted, and the slot's OS files (the kernel, the device trees, overlays with a README so the
     firmware takes the slot's own, cmdline.txt with the slot's root=) put in the other slot's place on the boot
     partition. The shared files, which the firmware reads before any slot (its own blobs, config.txt without the
     os_prefix line), must be the board's already, byte for byte: a change of them is not fail-safe, so it is refused
     naming the files, and `--force` (the person's) writes them too;
  4. `wk-ab try`: the other slot, once. The board is waited for as `wk board boot` waits it: until it stops answering,
     then until it answers again, up to wk_boot_wait each;
  5. it answers on the tried slot (`wk-ab slot`) with the image's own version line (the `image` guard): `wk-ab commit`,
     and the board is held (/run/wk-keep-running) as `wk board boot` holds it. Anything else ends the task failed naming
     what was read, and the board is on its old image: an uncommitted slot nobody holds is rebooted by the image's
     watchdog into the committed one. Nothing to recover.
Never typed by `wk ab`: an A/B runs on the image the board has, and never reboots a board.

Exit code: 0 the board runs the image on its committed slot and is held, 1 otherwise (the log's end and path in the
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

COMMAND = Command(on=("linux",), takes=("board", "ws"), board=True, opts=(Opt("--detach", "return once the flash is queued"),))
# On the board: where the image lands, under wkdata (wk-ab.bb binds /var/wk from it), beside the slots and the payloads.
IMAGES = "/var/wk/image"
POLL = 10
SHARED = 3     # WRITE's exit: the image changes the shared files
# On the board, as root: $0 the .wic.xz there, $1 the slot to write (a: the boot partition's root and the medium's second
# partition; b: its b/ and the third), $2 "shared" to write the shared files too. POSIX sh and what BusyBox has, with xz
# and sfdisk (ab.conf). The medium is the boot partition's: /run/wk/boot is mounted from its first partition
# (run-wk-boot.mount, by label). The image's layout is wk-ab.wks's: the boot partition first, slot a's root second.
# dd's own chatter goes nowhere (BusyBox's dd has no status=); the root's copy is in MiB (wic aligns every partition to
# 4 MiB, and the roots are a whole number of MiB: moose, 2026-12-08, the first image: p2 at sector 696320, 16777216
# long), the boot partition's in sectors (wic sizes it to its files: 681574 sectors, no whole MiB). The boot partition is copied out and mounted from its own file: a
# loop mount at an offset is not promised by BusyBox's mount.
WRITE = r"""set -eu
xz=$0 slot=$1 force=$2 boot=/run/wk/boot
[ -e "$boot/config.txt" ] || { echo "the boot partition is not mounted at $boot" >&2; exit 1; }
dev=$(awk -v m="$boot" '$2 == m { print $1 }' /proc/mounts)
case $dev in /dev/*1) ;; *) echo "the boot partition is $dev, not a medium's first partition" >&2; exit 1;; esac
base=${dev%1}
case $slot in a) dest=${base}2 to=$boot;; b) dest=${base}3 to=$boot/b;; *) echo "no slot $slot" >&2; exit 1;; esac
img=${xz%.xz}
rm -f "$img" "$img.boot"
xz -dc "$xz" | dd of="$img" bs=1M conv=sparse 2>/dev/null
part() { sfdisk -d "$img" | awk -v p="$img$1" -v k="$2=" '$1 == p { for (i = 3; i < NF; i++) if ($i == k) { sub(",", "", $(i+1)); print $(i+1) } }'; }
s1=$(part 1 start) n1=$(part 1 size) s2=$(part 2 start) n2=$(part 2 size)
[ -n "$s1" ] && [ -n "$n1" ] && [ -n "$s2" ] && [ -n "$n2" ] || { echo "the image's partition table names no boot and root partition" >&2; exit 1; }
[ $((s2 % 2048)) = 0 ] && [ $((n2 % 2048)) = 0 ] || { echo "the image's root partition is not whole MiB: start $s2, $n2 sectors" >&2; exit 1; }
dd if="$img" of="$img.boot" bs=512 skip=$s1 count=$n1 2>/dev/null
m=/run/wk/image
mkdir -p "$m"
mount -o ro,loop -t vfat "$img.boot" "$m"
trap 'umount "$m"' EXIT
differ=
for f in $(cd "$m" && ls | grep -v -e '^kernel.*\.img$' -e '\.dtb$' -e '^overlays$' -e '^cmdline\.txt$' -e '^config\.txt$'); do
    cmp -s "$m/$f" "$boot/$f" || differ="$differ $f"
done
sed '/^os_prefix=/d' "$boot/config.txt" | cmp -s - "$m/config.txt" || differ="$differ config.txt"
if [ -n "$differ" ] && [ "$force" != shared ]; then echo "the image changes the shared files, which the firmware reads before any slot:$differ" >&2; exit 3; fi
dd if="$img" of="$dest" bs=1M skip=$((s2 / 2048)) count=$((n2 / 2048)) conv=fsync 2>/dev/null
want=$(dd if="$img" bs=1M skip=$((s2 / 2048)) count=$((n2 / 2048)) 2>/dev/null | sha256sum | cut -d' ' -f1)
got=$(dd if="$dest" bs=1M count=$((n2 / 2048)) 2>/dev/null | sha256sum | cut -d' ' -f1)
[ "$want" = "$got" ] || { echo "$dest reads back $got, not the image's root $want" >&2; exit 1; }
if [ "$slot" = b ]; then rm -rf /run/wk/boot/b && mkdir /run/wk/boot/b; else rm -rf /run/wk/boot/overlays /run/wk/boot/*.dtb /run/wk/boot/kernel*.img; fi
cp -r "$m"/overlays "$to"/ && cp "$m"/*.dtb "$m"/kernel*.img "$to"/ && touch "$to"/overlays/README
sed "s|root=[^ ]*|root=$dest|" "$m/cmdline.txt" > "$to/cmdline.txt"
for f in $differ; do
    if [ "$f" = config.txt ]; then { cat "$m/config.txt"; grep '^os_prefix=' "$boot/config.txt" || true; } > "$boot/config.txt.new" && mv "$boot/config.txt.new" "$boot/config.txt"
    else rm -rf "/run/wk/boot/$f" && cp -r "$m/$f" "/run/wk/boot/$f"; fi
done
sync
echo "slot $slot written: root $dest ($got), $(cd "$to" && ls kernel*.img | tr '\n' ' ')cmdline root=$dest${differ:+; the shared files written too:$differ}"
"""


def slot_of(c):
    """(the slot, "committed" or "tried") the board runs now, by its `wk-ab slot`."""
    r = c.m.run(["wk-ab", "slot"])
    words = r.out.split()
    if not r.ok or len(words) != 2 or words[0] not in ("a", "b") or words[1] not in ("committed", "tried"):
        die("%s does not say which slot it runs: %s" % (c.conf.name, guards.said(r, "wk-ab slot")))
    return words[0], words[1]


def main(args, inv):
    board = args.board
    ws = launch.workspace(inv, args.ws, "board flash")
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
        argv = launch.bounded([os.path.join(inv.wk_home, "bin", "wk"), "board", "flash", board.name, ws.name] + ["--force"] * act.flags.force,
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
    now, state = slot_of(c)
    if state == "tried":
        die("%s runs slot %s tried and not committed: a flash that did not finish; the image's watchdog reboots it into its committed "
            "slot within minutes, then type this again" % (board.name, now))
    other = "b" if now == "a" else "a"
    info("%s runs slot %s, %s; the image goes to slot %s" % (board.name, now, row.detail, other))
    there = "%s/%s" % (IMAGES, wic[0])
    r = inv.here.act(["rsync", "-a", "--mkpath", "-e", shlex.join(["ssh"] + SSH), image, "%s:%s/" % (Ssh(board.name, board.get("user")).to, IMAGES)])
    if not r.ok:
        die("the image did not reach %s: %s" % (board.name, guards.said(r, "rsync")))
    r = c.m.act(["sh", "-c", WRITE, there, other, "shared" if act.flags.force else ""])
    if r.rc == SHARED:
        die("%s\n    the firmware reads them before any slot, so writing them is not fail-safe: `--force` (the person's) writes them too, "
            "or the card at hand (`wk build --help`)" % r.err.strip())
    if not r.ok:
        die("slot %s of %s was not written: %s" % (other, board.name, guards.said(r, "the write")))
    info(r.out.strip())
    if act.flags.dry_run:
        return 0
    try:
        c.m.act(["wk-ab", "try"])
    except Unreachable:
        pass     # the reboot cut the ssh session: expected
    wait = VARS["wk_boot_wait"]
    info("slot %s tried: waiting up to %d s for %s to go down, then up to %d s for it to answer" % (other, wait, board.name, wait))
    if not inv.clock.wait_until(lambda: guards.image(c).status == UNKNOWN, wait, POLL):
        die("%s still answers on slot %s after %d s: it did not reboot (its log says why); it is on its old image" % (board.name, now, wait))
    read = []
    inv.clock.wait_until(lambda: read.append(guards.image(c)) or read[-1].status != UNKNOWN, wait, POLL)
    row = read[-1]
    if row.status == UNKNOWN:
        die("%s did not answer within %d s of its reboot: its watchdog returns it to slot %s, on its old image, by itself (`wk board boot %s` "
            "waits for it)" % (board.name, wait, now, board.name))
    came, state = slot_of(c)
    if (came, state) != (other, "tried") or row.detail != version:
        die("%s came back on slot %s, %s, running %s, where slot %s tried with %s was expected: not committed; it is on its old image"
            % (board.name, came, state, row.detail, other, version))
    r = c.m.act(["wk-ab", "commit"])
    if not r.ok:
        die("slot %s of %s was not committed: %s" % (other, board.name, guards.said(r, "wk-ab commit")))
    c.m.write(guards.HOLD, "")
    print("%s runs its bench image, %s, slot %s, committed; held (%s)" % (board.name, version, other, guards.HOLD))

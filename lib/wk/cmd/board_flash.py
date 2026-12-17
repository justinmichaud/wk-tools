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
  2b. the EEPROM (the Pi 4 and 5): where the board's config (`vcgencmd bootloader_config`) lacks a line of the
     image's (wk-eeprom.txt beside the image: wk-ab.bb's boot order, watchdog, the Pi 5's PSU_MAX_CURRENT), the
     image's update is put on the medium's first partition, the default boot's, under the bootloader's names
     (STAGE_EEPROM, the three files streamed as one tar) and a plain boot writes it, the board coming back in slot r;
     the config is read again and must have the lines. So a change of wk's EEPROM config reaches an installed board
     at its next flash, and the stream below runs under the EEPROM the image wants (the Pi 5, 2026-12-08: its USB
     SSD's current);
  2b'. the fleet's Wi-Fi (wkdata's wk-wifi.conf, which the slot's boot installs): where the board's block is not the
     fleet's (none, or one before the 5 GHz preference), the fleet's is written and the board boots once, plainly, to
     join as the block says, so the stream goes over that link (the Pi 5, 2026-12-08: its 2.4 GHz link fell under
     the stream to its USB 3 SSD);
  2c. the board held (/run/wk-keep-running, as a bench task holds it before its work; the image's watchdog reboots an
     unheld board ten minutes after its boot, and a boot empties the hold);
  3. the .wic.xz is streamed to the board over wk's ssh as it is (the bytes a first install writes, nothing of wk's
     cut from them) and the board lands the other arm's slot from the stream with its own tools (LAND_SLOT, typed
     over ssh as the guards' scripts are): the image's slot a boot partition and root (its partitions 3 and 5, which
     every slot of it holds: the builder reads their offsets from the image's MBR and first EBR, TABLE and EBR, and
     their sha256s from one pass over the bytes, SUMS) copied by dd into the arm's two partitions as the stream goes
     by, each read back by sha256 against the builder's. Nothing is stored on the board (wkdata is smaller than the
     image). A slot is whole: its own firmware, kernel, cmdline and root, so any change of the image is fail-safe;
     the running system's own slot is never written (from the rescue the image goes to slot a, from an arm to the
     other); wkdata is given the fleet's Wi-Fi network where it holds none (wk-ab.bb's wk-wifi installs it at every
     boot);
  4. the slot booted once (`systemctl reboot --reboot-argument=<its boot partition>`, run.reboot_into). The board is
     waited for as `wk board boot` waits it: until it stops
     answering, then until it answers again, up to wk_boot_wait each;
  5. it answers in that slot (`wk-ab slot`) with the image's own version line (the `image` guard), and the board is
     held (/run/wk-keep-running) as `wk board boot` holds it. Anything else ends the task failed naming what was read:
     the one-shot expired or will, and the board's next boot is the rescue. Nothing to recover.
Never typed by `wk ab`: an A/B runs on the image the board has, and never reboots a board.

Exit code: 0 the board runs the image in that slot and is held, 1 otherwise (the log's end and path in the
failure). With --detach it is 0 once the task is queued, and `wk status --on <builder>` shows it."""

import os

from wk import webkit
from wk.bench import guards, run
from wk.core import act, seams
from wk.core.act import die, info
from wk.core.decl import Command, Opt
from wk.core.errors import Unreachable
from wk.core.hooks import OK, UNKNOWN
from wk.core.machine import Ssh
from wk.core.vars import VARS
from wk.tasks import launch

COMMAND = Command(on=("linux",), takes=("board", "ws"), board=True,
                  opts=(Opt("--slot", "the slot to write, a or b (the other arm's by default: from the rescue, a)", "slot"),
                        Opt("--detach", "return once the flash is queued")))
POLL = 10
# On the board, as root, the .wic.xz on stdin: $0 the slot to write (a or b), $1 and $2 the image's boot partition's start
# and size, $3 and $4 its root's (sectors of 512 bytes, the builder's TABLE and EBR), $5 and $6 their sha256s (the
# builder's SUMS). coreutils' dd (the image's): `iflag=fullblock` reads a count exactly from a pipe, and two dds share
# the one stream in turn, each skipping to its partition. A slot is two partitions of the medium the running system
# booted from (/proc/device-tree/chosen/bootloader names the boot partition; the medium is the root's device, read as
# the first install's ROOT reads it, since a Yocto root says /dev/root): a's are 3 and 5, b's 6 and 7. Each written
# partition is read back by sha256 over its length. WK_FLASH_CHOSEN and WK_FLASH_BASE are the tests' seams.
LAND_SLOT = r"""set -eu
slot=$0 s3=$1 n3=$2 s5=$3 n5=$4 want3=$5 want5=$6
case $slot in a) boot=3 root=5;; b) boot=6 root=7;; *) echo "no slot $slot" >&2; exit 1;; esac
chosen=${WK_FLASH_CHOSEN:-/proc/device-tree/chosen/bootloader}
[ -e "$chosen/partition" ] || { echo "not booted by the Pi firmware: no $chosen/partition" >&2; exit 1; }
mine=$(printf '%d' "0x$(od -An -tx1 "$chosen/partition" | tr -d ' \n')")
[ "$mine" != "$boot" ] || { echo "slot $slot is the running system (boot partition $boot): a slot is written from another" >&2; exit 1; }
if [ -n "${WK_FLASH_BASE:-}" ]; then base=$WK_FLASH_BASE; else
    dev=$(awk '$2 == "/" { print $1 }' /proc/mounts | head -n 1)
    case $dev in /dev/sd*|/dev/mmcblk*|/dev/nvme*) ;; *) d=$(stat -c %d /) && n=$(readlink "/sys/dev/block/$((d / 256)):$((d % 256))") && dev=/dev/${n##*/};; esac
    case $dev in /dev/mmcblk*p[0-9]|/dev/nvme*p[0-9]) base=${dev%p[0-9]}p;; /dev/sd[a-z][0-9]) base=${dev%[0-9]};; *) echo "the root is $dev, not a partition of a medium wk knows" >&2; exit 1;; esac
fi
xz -dc | {
    dd ibs=512 obs=1M skip="$s3" count="$n3" iflag=fullblock of="$base$boot" conv=fsync status=none
    dd ibs=512 obs=1M skip="$((s5 - s3 - n3))" count="$n5" iflag=fullblock of="$base$root" conv=fsync status=none
}
for p in "$boot:$n3:$want3" "$root:$n5:$want5"; do
    n=${p%%:*} rest=${p#*:} count=${rest%%:*} want=${rest#*:}
    got=$(dd if="$base$n" bs=512 count="$count" status=none | sha256sum | cut -d' ' -f1)
    [ "$want" = "$got" ] || { echo "$base$n reads back $got, not the image's $want" >&2; exit 1; }
    echo "$base$n written ($got)"
done
echo "slot $slot written: boot partition $boot, root $base$root"
"""


# The first install (PLAN.md K21b-22), typed on the builder, written by the board's rescue (the conf's rescue=, a remote
# conf wk reaches as root): the image streamed from the builder over ssh, compressed as it is, and decompressed by the
# rescue into the medium (the conf's medium=), whole, or
# from its third partition on where the rescue runs on that medium (the Pi 3's one card: its p1 and p2 are the rescue,
# kept; the image's p3 to p8 land at the image's own offsets, and the MBR gains the image's entries 3 and 4, the extended
# one whose chain was copied with the bytes). Read back by sha256 over the written bytes (the builder's stream against
# the medium's), the Wi-Fi block (the fleet's one network, as wpa_passphrase prints it) and the board's name put on wkdata
# for the first boot. Then the EEPROM, where the image carries its update (wk-ab.bb: the Pi 4 and 5; K21b-24): copied
# from the image's slot a boot partition onto the rescue's own boot partition under the bootloader's names, and the
# rescue rebooted plainly: the bootloader writes the EEPROM (the boot order: the medium first), resets, and boots the
# medium's default partition, the image's own rescue (slot r), from which slot a is booted once as any flash boots a
# slot. Without one (the Pi 3), slot a is booted once from the rescue (`reboot "3"`). The board is waited for as
# <name>.local. Nothing is stored on the rescue but the EEPROM update, which the bootloader renames once applied.
# On the builder: $0 the .wic.xz; prints the image's size in bytes and its partitions 3 and 4 as sfdisk dumps them (the
# first MiB decompressed holds the MBR).
TABLE = r"""xz --robot -l "$0" | awk -F'\t' '$1 == "totals" { print "size", $5 }'
xz -dc "$0" 2>/dev/null | head -c 1048576 > "$0.mbr"
sfdisk -d "$0.mbr" 2>/dev/null | awk '$1 ~ /mbr[34]$/ { for (i = 3; i < NF; i++) { gsub(",", "", $(i+1)) }; n = substr($1, length($1)); s = ""; z = ""; y = ""
    for (i = 3; i <= NF; i++) { if ($i == "start=") s = $(i+1); if ($i == "size=") z = $(i+1); if ($i ~ /^type=./) { y = $i; sub("type=", "", y) } }; print n, s, z, y }'
rm -f "$0.mbr"
"""
# On the builder: $0 the .wic.xz, $1 the extended partition's start sector: the first logical partition's entry, from the
# EBR there (its first entry: the start relative to the EBR, the size), as "start size" in absolute sectors.
EBR = r"""xz -dc "$0" 2>/dev/null | tail -c +"$(($1 * 512 + 1))" | head -c 512 | od -An -tu4 -j454 -N8 | awk -v b="$1" '{ print b + $1, $2 }'"""
# On the builder: $0 the .wic.xz, $1 and $2 the boot partition's start and size, $3 and $4 the root's: their sha256s, one
# line each, from one pass over the bytes (the two dds take the stream in turn, as the board's do).
SUMS = r"""xz -dc "$0" 2>/dev/null | { dd bs=512 skip="$1" count="$2" iflag=fullblock status=none | sha256sum | cut -d' ' -f1
    dd bs=512 skip="$(($3 - $1 - $2))" count="$4" iflag=fullblock status=none | sha256sum | cut -d' ' -f1; }"""
# On the builder: $0 the .wic.xz, sent as it is (a tenth of the bytes it holds: the image is mostly its empty roots, and
# the Wi-Fi is the slow link; the rescue decompresses, xz being on every rescue), $1 what the rescue's ssh reads before
# the bytes (Ssh.stdin: the sudo password's line on a rescue whose login is not root, nothing elsewhere), then that ssh
# and its LAND.
STREAM = r"""{ printf '%s' "$1"; cat "$0"; } | { shift 1; exec "$@"; }"""
# On the builder: $0 the image's directory, holding the EEPROM update wk-ab.bb deployed beside it (the image's build
# copies it out): the three files sent as one tar, after the login line as STREAM sends the image.
# The tar carries root's ownership and one mode: a FAT partition takes no other (the Pi 5, 2026-12-08: "Cannot change
# ownership to uid 1000", the builder's user, and nothing staged).
STREAM_EEPROM = r"""{ printf '%s' "$1"; tar -C "$0" --owner=0 --group=0 --mode=0644 -cf - wk-pieeprom.upd wk-pieeprom.sig wk-recovery.bin; } | { shift 1; exec "$@"; }"""
# On the board, as root, the tar on stdin: $0 the medium's first partition, the boot partition the bootloader reads by
# default (slot r's), where the update goes under the bootloader's own names for the next plain boot to apply, as the
# first install puts it on the rescue's (EEPROM). Mounted here, and unmounted however it ends: the running system
# mounts no boot partition, and a run that failed leaves nothing mounted for the next.
STAGE_EEPROM = r"""b=/run/wk-eeprom && mkdir -p "$b" && { umount "$b" 2>/dev/null; mount "$0" "$b"; } || exit
trap 'umount "$b" 2>/dev/null' EXIT
tar -xf - -C "$b" --no-same-owner --no-same-permissions && mv "$b/wk-pieeprom.upd" "$b/pieeprom.upd" && mv "$b/wk-pieeprom.sig" "$b/pieeprom.sig" && mv "$b/wk-recovery.bin" "$b/recovery.bin" && sync && umount "$b" && echo staged"""
EEPROM_CONFIG = "wk-eeprom.txt"
# On the rescue: the .wic.xz on stdin; $0 the medium, $1 the first byte to write (1-based, tail's), $2 the MiB it lands at.
LAND = r"""xz -dc | tail -c +"$1" | dd of="$0" bs=1M seek="$2" conv=fsync,notrunc"""
SUM = r"""xz -dc "$0" | tail -c +"$1" | sha256sum | cut -d' ' -f1"""
# On the rescue: $0 the medium, $1 the first MiB written, $2 the bytes written.
READ = r"""dd if="$0" bs=1M skip="$1" 2>/dev/null | head -c "$2" | sha256sum | cut -d' ' -f1"""
# On the rescue: the device its root is on. A Yocto system mounts it as /dev/root (rpi4-rescue, 2026-12-07 night), which
# names no device: then the root's block number (stat) read through /sys/dev/block to the partition's name.
ROOT = r"""dev=$(awk '$2 == "/" { print $1 }' /proc/mounts | head -n 1)
case $dev in /dev/sd*|/dev/mmcblk*|/dev/nvme*) ;; *) d=$(stat -c %d /) && n=$(readlink "/sys/dev/block/$((d / 256)):$((d % 256))") && dev=/dev/${n##*/};; esac
echo "$dev"
"""
# On the rescue, before the bytes: $0 the medium, $1 and $2 the image's entries 3 and 4 (start,size,type). What the
# medium held as 3 and 4 goes first (the Pi 3's SD, 2026-12-08: an old extended 3). Before the bytes, since sfdisk
# writes an empty EBR at the start of the extended partition it creates, over the image's chain of logicals where the
# bytes are already there (the Pi 3's SD, 2026-12-08: no 5 to 8 in the kernel's view, the EBR sector zeros): the stream
# then lays the image's EBR over sfdisk's.
ENTRIES = r"""sfdisk --no-reread --delete "$0" 3 4 > /dev/null 2>&1
printf '%s\n' "$1" | sfdisk --no-reread -N 3 "$0" > /dev/null && printf '%s\n' "$2" | sfdisk --no-reread -N 4 "$0" > /dev/null
"""
# On the rescue, after the bytes: $0 the medium; the kernel's partitions from 3 up dropped and added again from the
# table and the image's EBRs (partx, the BLKPG calls, which a medium the rescue runs from takes: a whole re-read,
# BLKRRPART, it refuses as busy, and `partx -u` beside stale logicals of the old 3 added nothing). The rescue's own 1
# and 2 stay.
KERNEL = r"""partx -d --nr 3: "$0" > /dev/null 2>&1
partx -a --nr 3: "$0"
"""
# On the rescue: $0 wkdata's partition, $1 the Wi-Fi network block, $2 the tailnet line; a mount of its own, unmounted.
FILES = r"""m=/run/wk-first && mkdir -p "$m" && mount "$0" "$m" || exit
printf '%s\n' "$1" > "$m/wk-wifi.conf" && chmod 600 "$m/wk-wifi.conf" && printf '%s\n' "$2" > "$m/hostname"
sync; umount "$m"
"""
# On the rescue: $0 the image's slot a boot partition on the medium, $1 the rescue's own boot partition. The EEPROM update
# the image carries (wk-pieeprom.upd, wk-pieeprom.sig, wk-recovery.bin) copied under the bootloader's names, where its
# next boot applies it; prints "staged" where the image has one, nothing where not (the Pi 3's). Mounts of its own.
EEPROM = r"""i=/run/wk-first-image b=/run/wk-first-boot && mkdir -p "$i" "$b" && mount -o ro "$0" "$i" || exit
if [ -f "$i/wk-pieeprom.upd" ]; then
    mount "$1" "$b" || { umount "$i"; exit 1; }
    if cp "$i/wk-pieeprom.upd" "$b/pieeprom.upd" && cp "$i/wk-pieeprom.sig" "$b/pieeprom.sig" && cp "$i/wk-recovery.bin" "$b/recovery.bin" && sync; then
        umount "$b" "$i"; echo staged
    else
        umount "$b" "$i"; exit 1
    fi
else
    umount "$i"
fi
"""
MIB = 1048576


def partition(medium, n):
    """The device of partition `n` of `medium` (/dev/sda8, /dev/mmcblk0p8, /dev/nvme0n1p8)."""
    return "%s%s%d" % (medium, "p" if medium[-1].isdigit() else "", n)


def medium_of(part):
    """The medium of the partition device `part` (/dev/mmcblk0p2 is /dev/mmcblk0's, /dev/nvme0n1p1 /dev/nvme0n1's, /dev/sda2
    /dev/sda's)."""
    m = part.rstrip("0123456789")
    return m[:-1] if m.endswith("p") and m[:-1][-1:].isdigit() else m


def partitions(inv, image):
    """(the boot partition's start, its size, the root's start, its size) of the image's slot a, in sectors, as strings: its
    partitions 3 and 5, read on the builder from the image's MBR (TABLE) and its first EBR (EBR). Ends the task where
    the image's table is not what the layout makes."""
    r = inv.here.run(["sh", "-c", TABLE, image])
    found = {}
    for line in r.out.splitlines():
        words = line.split()
        if len(words) >= 2:
            found[words[0]] = words[1:]
    if not r.ok or "3" not in found or "4" not in found:
        die("the image's table was not read on %s: %s" % (inv.fleet.hostname, guards.said(r, "sfdisk -d of the image")))
    r = inv.here.run(["sh", "-c", EBR, image, found["4"][0]])
    words = r.out.split()
    if not r.ok or len(words) != 2 or not all(w.isdigit() for w in words):
        die("the image's first logical partition was not read on %s: %s" % (inv.fleet.hostname, guards.said(r, "the EBR")))
    return found["3"][0], found["3"][1], words[0], words[1]


# On the board: where wkdata holds the fleet's Wi-Fi network for wk-wifi.service (wk-ab.bb), which every boot installs.
WIFI = "/data/wk-wifi.conf"


# The 5 GHz channels (MHz), which a board joins the fleet's network on where it hears it: the Pi 5 (2026-12-08) sat on
# the AP's 2.4 GHz radio at 13 Mbit/s with the 5 GHz one at -49 dBm beside it, and its USB 3 SSD's stream took the
# 2.4 GHz link down (wpa_supplicant: "locally_generated=1") under every write. wpa_supplicant 2.10 picks by signal
# alone; a network block on these frequencies at the higher priority is joined first, the same block on any frequency
# after it (a Pi 3 B hears no 5 GHz).
FIVE_GHZ = "5180 5200 5220 5240 5260 5280 5300 5320 5500 5520 5540 5560 5580 5600 5620 5640 5660 5680 5700 5720 5745 5765 5785 5805 5825"


def network(inv):
    """The fleet's one Wi-Fi network as a wpa_supplicant config (wpa_passphrase on the builder, of the store's wifi-ssid
    and wifi-psk, which the credentials role delivers here), without the plaintext line: the regulatory country first
    (wk_wifi_country, the person's: Spain; a board starts in the world domain otherwise, where the 5 GHz DFS channels
    take no association until an AP's country IE arrives over 2.4 GHz), then the network on 5 GHz (FIVE_GHZ), then on
    any band. Ends the task where the builder lacks either or wpa_passphrase makes none."""
    ssid, password = (inv.here.read("%s/secrets/%s" % (inv.wk_home, key)) for key in ("wifi-ssid", "wifi-psk"))
    if not ssid or not password:
        die("the fleet's Wi-Fi is not on %s: `wk key set wifi-ssid` and `wk key set wifi-psk` on the controller (the network moose and "
            "tolken are on), which its setup delivers here" % inv.fleet.hostname)
    block = inv.here.run(["wpa_passphrase", ssid.strip(), password.strip()])
    if not block.ok or "psk=" not in block.out:
        die("wpa_passphrase on %s made no network block: %s" % (inv.fleet.hostname, guards.said(block, "wpa_passphrase")))
    lines = [line for line in block.out.splitlines() if not line.strip().startswith("#")]
    body = "\n".join(lines[:-1])
    return "country=%s\n%s\n\tpriority=2\n\tfreq_list=%s\n}\n%s\n\tpriority=1\n}" % (VARS["wk_wifi_country"], body, FIVE_GHZ, body)


def plain_boot(inv, board, c, why):
    """The board rebooted plainly (into the medium's default, slot r) and waited for, down and up again, for `why`;
    nothing in a dry run. Forced: the manager's own reboot waits for every unit's stop, which took the Pi 5 ten minutes
    under a failing link (2026-12-08 23:23 to 23:33, timesyncd and the user manager timing out), past the wait here; a
    board keeps nothing a forced reboot would lose (the journal and the holds are on wkdata, synced and unmounted by
    it all the same)."""
    info("%s: %s" % (board.name, why))
    before = run.boot_of(c.m)
    try:
        r = c.m.act(["systemctl", "reboot", "--force"])
    except Unreachable:
        r = None     # the reboot cut the session: expected
    if r is not None and not r.ok:
        die("%s did not take `systemctl reboot`: %s" % (board.name, guards.said(r, "systemctl reboot")))
    if act.flags.dry_run:
        return
    late = run.rebooted(inv, inv.machine(board.name), before)
    if late:
        die("%s %s%s" % (board.name, late, ": its Wi-Fi, or the boot order, is what to check" if late.startswith("did not answer") else ""))


def first(inv, board, version, image):
    """The first install of `image` (the .wic.xz on the builder, of the version line `version`) onto `board`, by its rescue:
    the board's own node is then up in slot a, held. Ends the task on any failure, naming it; the rescue stays as it was,
    the medium written or half-written (no system boots from it before the first `reboot "3"`)."""
    name = board.get("rescue")
    medium = board.get("medium")
    if not medium:
        die("%s has no medium= in its conf: the device its rescue writes (/dev/sda, /dev/mmcblk0, /dev/nvme0n1)" % board.name)
    wifi = network(inv)
    rescue = inv.machine(name)
    r = inv.here.run(["sh", "-c", TABLE, image])
    found = {}
    for line in r.out.splitlines():
        words = line.split()
        if len(words) >= 2:
            found[words[0]] = words[1:]
    if not r.ok or "size" not in found or "3" not in found or "4" not in found:
        die("the image's table was not read on %s: %s" % (inv.fleet.hostname, guards.said(r, "sfdisk -d of the image")))
    size, (p3, p4) = int(found["size"][0]), (found["3"], found["4"])
    try:
        root = rescue.run(["sh", "-c", ROOT]).out.strip()
    except Unreachable:
        die("%s, %s's rescue, does not answer ssh at %s: the first install needs it up (its conf's host= and password=; an old SD rescue "
            "boots only while no bench medium is bootable ahead of it in the boot order)" % (name, board.name, Ssh.of(inv.fleet.get(name)).to))
    if not root.startswith(("/dev/sd", "/dev/mmcblk", "/dev/nvme")):
        die("%s does not say which device its root is on (%s): nothing written, since whether the image goes whole to %s or behind the rescue "
            "depends on it" % (name, root or "nothing", medium))
    partial = root.startswith(medium)
    offset = int(p3[0]) * 512 if partial else 0
    if partial:
        table = rescue.run(["sfdisk", "-d", medium]).out
        ends = [int(w[w.index("start=") + 1].rstrip(",")) + int(w[w.index("size=") + 1].rstrip(",")) for w in (line.split() for line in table.splitlines())
                if w[:1] and w[0].startswith(medium) and "start=" in w and w[0][len(medium):].lstrip("p") in ("1", "2")]
        if not ends or max(ends) * 512 > offset:
            die("%s runs its rescue on %s, whose partitions 1 and 2 end at sector %s, past the image's third partition at %s: the card is too small for "
                "the layout behind the rescue" % (name, medium, max(ends) if ends else "?", p3[0]))
        info("%s runs on %s: the image's partitions 3 to 8 go behind its rescue, at the image's own offsets" % (name, medium))
        r = rescue.act(["sh", "-c", ENTRIES, medium, ",".join(p3), ",".join(p4)])
        if not r.ok:
            die("the partition entries 3 and 4 were not written on %s: %s" % (medium, guards.said(r, "sfdisk -N")))
    else:
        info("%s runs on %s: the whole image goes to %s" % (name, root, medium))
    ssh = Ssh.of(inv.fleet.get(name))
    to = ssh.argv(["sh", "-c", LAND, medium, str(offset + 1), str(offset // MIB)])
    r = inv.here.act(["sh", "-c", STREAM, image, ssh.stdin] + to, env=ssh.env or None)
    if not r.ok:
        die("the image did not reach %s: %s" % (medium, guards.said(r, "the stream")))
    want = inv.here.run(["sh", "-c", SUM, image, str(offset + 1)]).out.strip()
    got = rescue.run(["sh", "-c", READ, medium, str(offset // MIB), str(size - offset)]).out.strip()
    if not want or want != got:
        die("%s reads back %s, not the image's %s: not booted" % (medium, got or "nothing", want or "nothing"))
    info("%s written and read back (%s, %d bytes from %d)" % (medium, want, size - offset, offset))
    if partial:
        r = rescue.act(["sh", "-c", KERNEL, medium])
        if not r.ok:
            die("the kernel of %s was not told the partitions of %s: %s" % (name, medium, guards.said(r, "partx -a")))
    r = rescue.act(["sh", "-c", FILES, partition(medium, 8), wifi.strip(), board.name])
    if not r.ok:
        die("the first boot's files were not put on %s: %s" % (partition(medium, 8), guards.said(r, "the mount of wkdata")))
    boot = partition(medium_of(root), 1)
    r = rescue.act(["sh", "-c", EEPROM, partition(medium, 3), boot])
    if not r.ok:
        die("the image's EEPROM update was not read from %s or put on %s: %s" % (partition(medium, 3), boot, guards.said(r, "the copy")))
    staged = r.out.strip() == "staged"
    if staged:
        info("the image's EEPROM update is on %s, %s's boot partition: its next boot writes the EEPROM (the boot order: %s first), and the medium's "
             "own rescue, slot r, comes up as %s.local" % (boot, name, medium, board.name))
        argv = ["systemctl", "reboot"]
    else:
        info("the image carries no EEPROM update (%s has no EEPROM): slot a booted once from %s; %s answers %s.local on the LAN"
             % (board.name, name, board.name, board.name))
        argv = run.reboot_into("a")
    try:
        rescue.act(argv)
    except Unreachable:
        pass
    if act.flags.dry_run:
        return 0
    m = inv.machine(board.name)
    wait = VARS["wk_boot_wait"]
    if not inv.clock.wait_until(lambda: run.answers(m), wait, POLL):
        if staged:
            die("%s did not answer within %d s of the boot that writes its EEPROM: the boot order did not take (%s, its rescue, answers then, "
                "%s still first) or its Wi-Fi did not" % (board.name, wait, name, medium_of(root)))
        die("%s did not answer within %d s of its first boot: the one-shot expired, and its next boot is the rescue (%s); its Wi-Fi is what "
            "to check" % (board.name, wait, name))
    now = (m.read(guards.VERSION) or "").strip()
    if now != version:
        die("%s came up running %s, not %s" % (board.name, now, version))
    if not staged:
        m.write(guards.HOLD, "")
        print("%s runs its bench image, %s, slot a; held (%s); its rescue %s is the next boot after it" % (board.name, version, guards.HOLD, name))
        return 0
    came = slot_of(guards.context(inv, board))
    if came != "r":
        die("%s came up in slot %s, where the EEPROM's write was to boot the medium's default, slot r" % (board.name, came))
    info("%s runs slot r, the medium's own rescue: the EEPROM is written; slot a next" % board.name)
    rebooted, failed = run.on_image(inv, board, version, info, slot="a", known=True)
    if failed:
        die(failed)
    if not rebooted:
        die("%s was not booted into slot a: wk-ab slot says %s" % (board.name, slot_of(guards.context(inv, board))))
    print("%s runs its bench image, %s, slot a; held (%s); its rescue is now slot r, the medium's default boot (%s second in the boot order)"
          % (board.name, version, guards.HOLD, name))
    return 0


def eeprom_wanted(inv, image):
    """wk's lines of the image's EEPROM config, the [all] block wk-ab.bb appends to the firmware's own (BOOT_ORDER, the
    watchdog, the Pi 5's PSU_MAX_CURRENT), as {name: value}, read beside `image` on the builder; {} where the image
    carries none (the Pi 3's, or one built before the build copied it out)."""
    text = inv.here.read(os.path.join(os.path.dirname(image), EEPROM_CONFIG))
    if text is None or "[all]" not in text:
        return {}
    block = text[text.rindex("[all]") + len("[all]"):]
    return dict(line.strip().split("=", 1) for line in block.splitlines() if "=" in line)


def eeprom_of(c, board):
    """The board's EEPROM config as the bootloader reports it, {name: value}: a reading, the last line of a name wins."""
    r = c.m.run(["vcgencmd", "bootloader_config"])
    if not r.ok:
        die("the EEPROM config of %s was not read: %s" % (board.name, guards.said(r, "vcgencmd bootloader_config")))
    return dict(line.strip().split("=", 1) for line in r.out.splitlines() if "=" in line)


def eeprom(inv, board, c, image):
    """The board's EEPROM brought to the image's config before a slot is written, where it differs (the Pi 5, 2026-12-08:
    its first image's EEPROM let the ports 600 mA, and the stream to its USB SSD took the board down; the config gained
    PSU_MAX_CURRENT, which no slot write could reach under the old EEPROM). The image's update is put on the medium's
    default boot partition, a plain boot applies it (the bootloader's self-update, which then boots the default, slot
    r), and the config is read again. Nothing where the image carries no config or the board's has its lines."""
    wanted = eeprom_wanted(inv, image)
    if not wanted:
        return
    have = eeprom_of(c, board)
    differs = sorted(n for n, v in wanted.items() if have.get(n) != v)
    if not differs:
        return
    # The medium is the running system's root's, read as the first install reads a rescue's (ROOT), not the conf's
    # medium=, which names what the rescue writes.
    r = c.m.run(["sh", "-c", ROOT])
    root = r.out.strip()
    if not r.ok or not root.startswith("/dev/"):
        die("the medium %s runs from was not read: %s" % (board.name, guards.said(r, "the root's device")))
    boot = partition(medium_of(root), 1)
    info("%s's EEPROM has %s, and the image's config %s: the image's update goes on %s, the default boot partition, and a plain boot writes it"
         % (board.name, " ".join("%s=%s" % (n, have.get(n, "nothing")) for n in differs), " ".join("%s=%s" % (n, wanted[n]) for n in differs), boot))
    ssh = Ssh.of(board)
    to = ssh.argv(["sh", "-c", STAGE_EEPROM, boot])
    r = inv.here.act(["sh", "-c", STREAM_EEPROM, os.path.dirname(image), ssh.stdin] + to, env=ssh.env or None)
    if not r.ok or r.out.strip() != "staged":
        die("the image's EEPROM update was not put on %s of %s: %s" % (boot, board.name, guards.said(r, "the copy")))
    plain_boot(inv, board, c, "a plain boot writes the EEPROM")
    if act.flags.dry_run:
        return
    have = eeprom_of(guards.context(inv, board), board)
    left = sorted(n for n, v in wanted.items() if have.get(n) != v)
    if left:
        die("%s rebooted and its EEPROM still has %s: the update on %s did not take (the bootloader renames one it applied)"
            % (board.name, " ".join("%s=%s" % (n, have.get(n, "nothing")) for n in left), boot))
    info("%s's EEPROM is written: %s" % (board.name, " ".join("%s=%s" % (n, wanted[n]) for n in sorted(wanted))))


def slot_of(c):
    """The system the board runs now, by its `wk-ab slot`: r (the rescue), a or b."""
    r = c.m.run(run.wk_ab("slot"))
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
    label = "%s:flash:%s" % (ws.name, board.name)
    tasks = inv.tasks(inv.here)
    if inv.env.get("PUEUE_GROUP") != board.name:
        # Queued `--after` an image build of the workspace that has not ended (K21b-23: `wk ab` types the build, then this),
        # and only refused where there is neither a record nor a build to wait for.
        after = [t.id for t in guards.ahead(inv, inv.here, ws, preset, flashes=False)]
        if (len(lines) < 3 or not wic) and not after:
            die("%s has not built %s (no %s names its image): `wk build %s %s` makes it" % (ws.name, preset.name, webkit.built(preset, out), ws.name, preset.name))
        info("%s: %s onto %s's slot %s%s" % (label, "%s (%s)" % (wic[0], lines[1]) if wic else "the image %s builds" % preset.name, board.name,
                                           args.slot or "(the other arm's)", ", after its build" if after else ""))
        argv = launch.bounded([os.path.join(inv.wk_home, "bin", "wk"), "board", "flash", board.name, ws.name] + (["--slot", args.slot] if args.slot else []),
                              VARS["wk_flash_wait"])
        id = tasks.add(argv, label, group=board.name, after=after)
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
    if len(lines) < 3 or not wic:
        die("%s has not built %s (no %s names its image): its build did not end well" % (ws.name, preset.name, webkit.built(preset, out)))
    version, image = lines[1], "%s/%s" % (webkit.output(preset, out), wic[0])
    c = guards.context(inv, board)
    row = guards.image(c)
    if row.status == UNKNOWN and board.get("rescue"):
        info("%s does not answer: its first install, from its rescue %s" % (board.name, board.get("rescue")))
        return first(inv, board, version, image)
    if row.status == UNKNOWN:
        die("%s does not answer ssh: `wk board boot %s` first" % (board.name, board.name))
    if row.status != OK:
        die("%s does not run its bench image, which alone can write a slot: %s\n    %s" % (board.name, row.detail, row.remedy))
    eeprom(inv, board, c, image)
    # wkdata holds the network the slot's boot installs; the first image's wk-wifi deleted it once installed (the Pi 4,
    # 2026-12-08: its slot a came up with no Wi-Fi), and the fleet's block changes (the 5 GHz preference, the same day):
    # so the board is given the fleet's block whenever its own differs, and boots once to join as the block says, so the
    # stream below goes over that link.
    wifi, block = network(inv) + "\n", c.m.read(WIFI)
    if block != wifi:
        c.m.write(WIFI, wifi)
        plain_boot(inv, board, c, "the fleet's Wi-Fi put on its wkdata (%s), which held %s: a plain boot joins as it says"
                   % (WIFI, "none" if block is None else "another block"))
    c = guards.context(inv, board)
    # Held through the write, as a bench task holds the board before its work: the image's watchdog reboots an unheld
    # board ten minutes after its boot (wk-ab.bb), and a boot empties the hold (the Pi 5, 2026-12-08: unheld since a
    # power-cycle and since the EEPROM's plain boot, it rebooted under two streams, "the write did not answer").
    unheld = run.hold(inv, board)
    if unheld:
        die(unheld)
    info("%s held (%s) through the write" % (board.name, guards.HOLD))
    now = slot_of(c)
    # The slot named, else from the rescue slot a and from an arm the other arm; never the running system's own, unless
    # it holds this image already, when nothing is written whichever slot runs (moose, 2026-12-17: an A/B typed again
    # with the board left in slot a by its collection failed its flash of slot a, "cannot be written from itself", for
    # an image the slot held; the chain behind it did not run).
    other = args.slot or ("b" if now == "a" else "a")
    held = c.m.run(run.wk_ab("version", other))
    if held.ok and held.out.strip() == version:
        info("%s: slot %s holds %s already: nothing written" % (board.name, other, version))
        c.m.write(guards.HOLD, "") if now == other else None
        print("%s: slot %s holds %s already" % (board.name, other, version))
        return 0
    if other == now:
        die("%s runs slot %s, which cannot be written from itself: `--slot %s`, or from the rescue" % (board.name, now, "b" if now == "a" else "a"))
    info("%s runs slot %s, %s; slot %s holds %s; the image goes there" % (board.name, now, row.detail, other, held.out.strip() or "no image"))
    s3, n3, s5, n5 = partitions(inv, image)
    r = inv.here.run(["sh", "-c", SUMS, image, s3, n3, s5, n5])
    sums = r.out.split()
    if not r.ok or len(sums) != 2 or len(set(len(s) for s in sums)) != 1 or len(sums[0]) != 64:
        die("the image's partitions were not summed on %s: %s" % (inv.fleet.hostname, guards.said(r, "the sums")))
    ssh = Ssh.of(board)
    to = ssh.argv(["sh", "-c", LAND_SLOT, other, s3, n3, s5, n5, sums[0], sums[1]])
    r = inv.here.act(["sh", "-c", STREAM, image, ssh.stdin] + to, env=ssh.env or None)
    if not r.ok:
        die("slot %s of %s was not written: %s" % (other, board.name, guards.said(r, "the write")))
    info(r.out.strip())
    if act.flags.dry_run:
        return 0
    rebooted, failed = run.on_image(inv, board, version, info, slot=other, known=True)
    if failed:
        die(failed + "; the slot is written and whole")
    if not rebooted:
        die("%s runs %s already, where slot %s was to be booted: wk-ab slot says %s" % (board.name, version, other, slot_of(c)))
    came = slot_of(c)
    if came != other:
        die("%s came back in slot %s running %s, where slot %s was booted: it holds the image too" % (board.name, came, version, other))
    print("%s runs its bench image, %s, slot %s; held (%s)" % (board.name, version, other, guards.HOLD))

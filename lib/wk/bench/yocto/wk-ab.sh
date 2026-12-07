#!/bin/sh
# wk-ab: a bench board's two slots and the firmware's one-shot tryboot (wk, PLAN.md K21b-14; AB-STATUS.md "Media,
# remote flashing and recovery"). Slot a is the boot partition's root (no os_prefix), slot b its b/ directory
# (os_prefix=b/); a slot's OS files are its kernel, device trees, overlays and cmdline.txt, which names its root partition.
#   slot    prints the booted slot and whether it is committed (config.txt's) or tried (tryboot.txt's, this boot only)
#   try     boots the other slot once: tryboot.txt is config.txt with the other prefix, and `reboot "0 tryboot"` makes
#           the firmware read it instead of config.txt exactly once (the flag is cleared before the firmware starts, so a
#           panic, a hang's watchdog reset or a power cut boots config.txt's slot again)
#   commit  makes the tried slot config.txt's: tryboot.txt copied over config.txt, synced
# The tryboot flag is the firmware's /proc/device-tree/chosen/bootloader/tryboot. The two paths are variables so that
# a test runs it on a scratch directory (WK_AB_BOOT, WK_AB_CHOSEN); nothing else reads them.
set -eu
boot=${WK_AB_BOOT:-/run/wk/boot}
chosen=${WK_AB_CHOSEN:-/proc/device-tree/chosen/bootloader}

prefix() { sed -n 's/^os_prefix=//p' "$boot/$1" | tail -n 1; }
name() {
    case "$1" in
    "") echo a;;
    b/) echo b;;
    *) echo "wk-ab: os_prefix=$1 is no slot of wk's" >&2; return 1;;
    esac
}
flag() {
    if [ -e "$chosen/tryboot" ] && [ "$(od -An -tx1 "$chosen/tryboot" | tr -d ' \n')" != 00000000 ]; then echo 1; else echo 0; fi
}

[ -e "$boot/config.txt" ] || { echo "wk-ab: no config.txt in $boot: the boot partition is not mounted there" >&2; exit 1; }
case ${1-} in
slot)
    if [ "$(flag)" = 1 ]; then n=$(name "$(prefix tryboot.txt)") && echo "$n tried"; else n=$(name "$(prefix config.txt)") && echo "$n committed"; fi;;
try)
    [ "$(flag)" = 0 ] || { echo "wk-ab: this boot is a tried slot: commit it, or reboot, first" >&2; exit 1; }
    now=$(name "$(prefix config.txt)")
    { sed '/^os_prefix=/d' "$boot/config.txt"; [ "$now" = b ] || echo os_prefix=b/; } > "$boot/tryboot.txt"
    sync
    echo "trying slot $([ "$now" = b ] && echo a || echo b) once"
    exec systemctl reboot "0 tryboot";;
commit)
    [ "$(flag)" = 1 ] || { echo "wk-ab: this boot is config.txt's slot already: nothing to commit" >&2; exit 1; }
    cp "$boot/tryboot.txt" "$boot/config.txt.new" && sync && mv "$boot/config.txt.new" "$boot/config.txt" && sync
    n=$(name "$(prefix config.txt)") && echo "$n committed";;
*) echo "usage: wk-ab slot|try|commit" >&2; exit 2;;
esac

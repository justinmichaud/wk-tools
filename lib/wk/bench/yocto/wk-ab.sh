#!/bin/sh
# wk-ab: which of a bench board's three systems runs, and a one-shot boot of an arm's (wk, PLAN.md K21b-21; AB-STATUS.md
# "Media, remote flashing and recovery"). The medium holds the rescue (r: boot partition 1, the default) and the arms a
# (2) and b (3), each a boot partition and a root; `autoboot.txt` on partition 1 names the rescue, and `reboot "<n>"`
# boots partition n exactly once, in registers that survive the reset, so a panic, a hang's watchdog reset or a power
# cut boots the rescue again. Nothing is ever committed.
#   slot      prints r, a or b: the boot partition this system was started from (the firmware's device-tree property)
#   boot a|b  reboots into that arm's boot partition, once
# The property's path is a variable so that a test runs it on a scratch directory (WK_AB_CHOSEN); nothing else reads it.
set -eu
chosen=${WK_AB_CHOSEN:-/proc/device-tree/chosen/bootloader}

partition() {
    [ -e "$chosen/partition" ] || { echo "wk-ab: no $chosen/partition: not booted by the Pi firmware" >&2; exit 1; }
    printf '%d' "0x$(od -An -tx1 "$chosen/partition" | tr -d ' \n')"
}

case ${1-} in
slot)
    n=$(partition) || exit 1
    case $n in
    1) echo r;;
    2) echo a;;
    3) echo b;;
    *) echo "wk-ab: booted from partition $n, no system of wk's" >&2; exit 1;;
    esac;;
boot)
    case ${2-} in
    a) n=2;;
    b) n=3;;
    *) echo "usage: wk-ab boot a|b" >&2; exit 2;;
    esac
    echo "booting slot $2 once (partition $n); the rescue is the next boot after it"
    exec systemctl reboot "$n";;
*) echo "usage: wk-ab slot|boot a|b" >&2; exit 2;;
esac

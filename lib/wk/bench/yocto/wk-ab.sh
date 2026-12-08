#!/bin/sh
# wk-ab: which of a bench board's three systems runs, and a one-shot boot of an arm's (wk, PLAN.md K21b-21; AB-STATUS.md
# "Media, remote flashing and recovery"). The medium holds the rescue (r: boot partition 1, root 2, the default) and the
# arms a (boot 3, root 5) and b (boot 6, root 7); `autoboot.txt` on partition 1 names the rescue, and `reboot "<n>"`
# boots partition n exactly once, in registers that survive the reset, so a panic, a hang's watchdog reset or a power
# cut boots the rescue again. Nothing is ever committed.
#   slot          prints r, a or b: the boot partition this system was started from (the firmware's device-tree property)
#   boot a|b      reboots into that arm's boot partition, once (systemd 255 takes the partition as --reboot-argument alone)
#   version r|a|b prints the version line of the image in that slot (upstream's /usr/share/cross-target-info-version:
#                 `<target> <hash>`), the running slot's read directly, another's root mounted read-only for the read;
#                 nothing where the slot holds no image
# The roots are partitions 2, 5, 7 of the medium the running root is on: /proc/mounts names it /dev/root on this image
# (Yocto's), so the root's block number is read through /sys/dev/block to the partition's name (the Pi 5's first
# install, 2026-12-08: "the root is /dev/root"). The paths are variables so that a test runs it on a scratch directory
# (WK_AB_CHOSEN; WK_AB_ROOT, the running root's device as /proc/mounts names it; WK_AB_ROOTNUM and WK_AB_SYS, the
# root's block number and /sys/dev/block; WK_AB_VERSION, the file); nothing else reads them.
set -eu
chosen=${WK_AB_CHOSEN:-/proc/device-tree/chosen/bootloader}
version=${WK_AB_VERSION:-/usr/share/cross-target-info-version}

root_device() {
    dev=${WK_AB_ROOT:-$(awk '$2 == "/" { print $1 }' /proc/mounts | head -n 1)}
    case $dev in /dev/sd*|/dev/mmcblk*|/dev/nvme*) ;;
    *) d=${WK_AB_ROOTNUM:-$(stat -c %d /)}; n=$(readlink "${WK_AB_SYS:-/sys/dev/block}/$((d / 256)):$((d % 256))") || { echo "wk-ab: the root is $dev, and /sys names no device for it" >&2; exit 1; }; dev=/dev/${n##*/};;
    esac
    echo "$dev"
}

partition() {
    [ -e "$chosen/partition" ] || { echo "wk-ab: no $chosen/partition: not booted by the Pi firmware" >&2; exit 1; }
    printf '%d' "0x$(od -An -tx1 "$chosen/partition" | tr -d ' \n')"
}

case ${1-} in
slot)
    n=$(partition) || exit 1
    case $n in
    1) echo r;;
    3) echo a;;
    6) echo b;;
    *) echo "wk-ab: booted from partition $n, no system of wk's" >&2; exit 1;;
    esac;;
boot)
    case ${2-} in
    a) n=3;;
    b) n=6;;
    *) echo "usage: wk-ab boot a|b" >&2; exit 2;;
    esac
    echo "booting slot $2 once (partition $n); the rescue is the next boot after it"
    exec systemctl reboot --reboot-argument="$n";;
version)
    case ${2-} in r) n=2;; a) n=5;; b) n=7;; *) echo "usage: wk-ab version r|a|b" >&2; exit 2;; esac
    dev=$(root_device) || exit 1
    case $dev in /dev/mmcblk*p[0-9]|/dev/nvme*p[0-9]) base=${dev%p[0-9]}p;; /dev/sd[a-z][0-9]) base=${dev%[0-9]};; *) echo "wk-ab: the root is $dev, not a partition of a medium wk knows" >&2; exit 1;; esac
    if [ "$base$n" = "$dev" ]; then cat "$version"; exit 0; fi
    m=/run/wk/slot-$2
    mkdir -p "$m"
    mount -o ro "$base$n" "$m" 2>/dev/null || { echo "wk-ab: slot $2 ($base$n) mounts no filesystem: it holds no image" >&2; exit 1; }
    trap 'umount "$m"' EXIT
    [ -e "$m$version" ] && cat "$m$version" || { echo "wk-ab: slot $2 ($base$n) has no $version: not an image of wk's" >&2; exit 1; };;
*) echo "usage: wk-ab slot|boot a|b|version r|a|b" >&2; exit 2;;
esac

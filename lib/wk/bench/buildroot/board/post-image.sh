#!/bin/sh
# wk's step before the fork's board/raspberrypi/post-image.sh, which assembles sdcard.img with genimage from
# $BINARIES_DIR/rpi-firmware/: `--wk-board=<b>` (in BR2_ROOTFS_POST_SCRIPT_ARGS, which the fork's script ignores) puts
# this directory's <b>/cmdline.txt in place of rpi-firmware's and appends <b>/config.txt to its config.txt. Both are the
# Yocto images' choices (lib/wk/bench/yocto/bench.conf), so a board is configured alike under either system.
set -e
for arg in "$@"; do
    case "$arg" in
        --wk-board=*)
            b=$(dirname "$0")/${arg#--wk-board=}
            cp "$b/cmdline.txt" "$BINARIES_DIR/rpi-firmware/cmdline.txt"
            cat "$b/config.txt" >> "$BINARIES_DIR/rpi-firmware/config.txt"
            ;;
    esac
done

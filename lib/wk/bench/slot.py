"""A slot: one cross build of WebKit on a bench board, beside others on the board's one image (PLAN.md K21b-5).

A board's image holds WebKit's dependencies and no WebKit (AB-STATUS.md K21b), so a build runs from a slot:
/var/wk/slots/<ws>-<preset>/ holds the build's `bin` and `lib`, its `manifest` and its `wk-built`. Two workspaces' builds
are two slots on one image, and an A/B runs both with no reboot.

The deploy is the last step of the build's own task (`wk build <ws> wpe-release --on <board>`, on the board's builder):
a build that succeeded is a deployed slot, so nothing later has to decide whether the board holds what was built. It
runs on the builder, not in the workspace's container, because ssh to a board needs the tailnet's host keys
(lib/wk/core/known_hosts.py, through the tailscale CLI), which the container does not have. The products' regular files
under bin/ and lib/ are hashed into `manifest`, then `bin`, `lib`, `manifest` and `wk-built` are tarred, gzipped
(`gzip -1` on the builder, BusyBox's `gzip -d` on the board: an uncompressed stream went at 1.1 MB/s over the Pi 5's
Wi-Fi, 25 minutes for one instrumented slot and about 1.5 hours of an A/B's chain, 2026-12-16, TOOLING-ISSUES.md 23)
over ssh into `<slot>.part`, checked there with `sha256sum -c manifest`, and only then moved to `<slot>`: a copy cut
short, or one whose files differ, is never a slot (the `.part` is left, and the next deploy removes it). Static
archives (`*.a`: lib/ holds WebCore's and the other static libraries the link consumed) are left out: nothing loads
them, and they would be most of the bytes sent to the board. So are the test programs (LEFT_OUT: bin/TestWebKitAPI,
the API tests' binaries, 2.5 GB of the Pi 5's 4.6 GB instrumented slot, whose /data (5.8 GB) two such slots overfilled
on 2026-12-15; WebKitTestRunner and its injected bundle, ImageDiff, jsc's test programs), which no benchmark or
collection runs. So are the split-DWARF debug objects (`*_dwo` directories beside each program and library, DEBUG_FISSION
in Source/cmake/WebKitCompilerFlags.cmake, which a Release build writes too): nothing on the board reads them, and they
were 1.7 GB of a 2.2 GB measured slot, a slot of 478 MB without (moose, 2026-12-18 00:50: the Pi 5's /var/wk filled on
an A/A's second measured deploy, "tar: lib/libWPEWebKit-2.0.so.1.12.0_dwo/0.dwo: Cannot write: No space left on device").

`manifest` is `sha256sum` lines alone (`<sha256>  bin/WPEWebProcess`), sorted by path. The build's commit, preset and the
SDK's version line are `wk-built`, the build's own record (webkit.CROSS), copied beside it; K21b-7 adds the profile's sha
there. They are not comment lines of the manifest: GNU coreutils' `sha256sum -c` skips a line that starts with `#`, but
BusyBox's reads it as a file name and fails it (both measured 2026-12-06, coreutils 9.7 and BusyBox 1.37), and the board's
image is not promised coreutils. Everything typed on the board is POSIX sh and tools BusyBox has.

What a slot is run with is `env`: the old tree's (origin/main lib/wkslot.py, `wkslot env`): the libraries from the slot's
lib/, the auxiliary processes (WPEWebProcess, WPENetworkProcess) from its bin/, the injected bundle from its lib/. A
build-webkit tree's binaries carry the builder's lib/ as RPATH, which does not exist on the board, so LD_LIBRARY_PATH is
what finds the slot's libraries."""

from wk.core.errors import Refused
from wk.core.machine import Ssh

ROOT = "/var/wk/slots"
# Every slot's path is the same length (K21b-18): the path is in the browser's and jsc's environment and argv, and on a
# 32-bit kernel, whose ASLR moves the stack by whole pages only, the environment's size is a fixed stack offset that
# would differ between arms whose names differ in length (Mytkowicz et al., 2009). Padded with underscores.
WIDTH = 40
MANIFEST = "manifest"
# What no benchmark or collection runs, left out of the slot: each a path under the products directory, a shell pattern.
LEFT_OUT = ("bin/TestWebKitAPI", "bin/WebKitTestRunner", "bin/ImageDiff", "bin/test*", "lib/libTestRunnerInjectedBundle.so", "lib/WPEAPITests",
            "*_dwo")
# On the builder, in the products directory ($0): the manifest, then the tar, gzipped, to "$@", the board's ssh. The
# manifest is written whole before the pipe starts, so a failed find stops it; the pipe's status is ssh's, and a tar
# cut short shows on the board as files that fail the check.
PUSH = r"""cd "$0" || exit
find bin lib \( %s \) -prune -o -type f ! -name '*.a' -exec sha256sum {} + > manifest.part && LC_ALL=C sort -k 2 manifest.part > manifest && rm manifest.part || exit
tar -cf - --exclude='*.a' %s bin lib manifest wk-built | gzip -1 | "$@"
""" % (" -o ".join("-path '%s'" % p for p in LEFT_OUT), " ".join("--exclude='%s'" % p for p in LEFT_OUT))
# On the board, as root, the slot $0: the whole copy into <slot>.part, checked, then moved into place. sha256sum's OK lines
# are dropped and its failures kept.
LAND = r"""s=$0
rm -rf "$s.part" && mkdir -p "$s.part" && gzip -dc | tar -xf - -C "$s.part" && cd "$s.part" || exit
r=$(sha256sum -c manifest 2>&1) || { printf '%s\n' "$r" | grep -v ': OK$' >&2; echo "the copy into $s.part does not match its manifest: it is not made the slot" >&2; exit 1; }
cd / && rm -rf "$s" && mv "$s.part" "$s"
"""


# The compositor a browser of a slot draws on: the image's weston, as poky's weston-init runs it, as the user weston (the
# image's first user, 1000) on its socket wayland-1 (the old tree's Yocto boards, origin/main claude/skills/rpi3). Root's
# ssh session names neither.
WESTON = {"XDG_RUNTIME_DIR": "/run/user/1000", "WAYLAND_DISPLAY": "wayland-1"}


def path(ws, preset):
    """The slot of `preset` built in the workspace `ws`, on its board: `<ws>-<preset>` padded to WIDTH."""
    name = "%s-%s" % (ws, preset)
    if len(name) > WIDTH:
        raise Refused("%s is longer than a slot's name may be (%d): a shorter workspace name" % (name, WIDTH))
    return "%s/%s" % (ROOT, name.ljust(WIDTH, "_"))


def env(slot):
    """What a program of the slot runs with on the board (K21b-6's legs and K21b-7's collection)."""
    return {"LD_LIBRARY_PATH": slot + "/lib", "WEBKIT_EXEC_PATH": slot + "/bin", "WEBKIT_INJECTED_BUNDLE_PATH": slot + "/lib"}


def deploy(products, board, slot):
    """The argv, on the board's builder, that makes the products directory `products` the slot `slot` on `board` (its
    Conf), over ssh as the board's user."""
    return ["sh", "-c", PUSH, products] + Ssh.of(board).argv(["sh", "-c", LAND, slot])

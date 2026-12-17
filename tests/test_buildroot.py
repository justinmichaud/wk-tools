"""A board's Buildroot image (PLAN.md K21b-9): `wk build <ws> image-rpi3-32-buildroot` (and the Pi 4's), the WPE fork's
defconfig of wk's external tree built in a container of its own, the WebKit the workspace's checkout."""

import os
import subprocess
import tempfile
import unittest

from tests import REAL_PATH
from tests.pueue import added, world
from tests.test_image import target_patch
from wk import webkit

HOME, SRC, OUT = "/home/u/wk", "/home/u/wk/ws/x/src", "/home/u/wk/ws/x/build"
FORK = "d8ce43b0e3c4a4739e96a84b4e6b7da8185e133a"


def held(on="lin"):
    w = world(here=on)
    w.workspace("x", on=on)
    return w


class TestTheTask(unittest.TestCase):
    def test_it_is_one_task_in_the_workspace_sized_as_an_image_and_its_last_lines_the_flash(self):
        w = held()
        w.pueue["lin"].ending(0, "")
        r = w.wk("build", "x", "image-rpi3-32-buildroot")
        self.assertEqual(r.code, 0)
        self.assertEqual(r.err.splitlines()[0], "==> x:build:image-rpi3-32-buildroot: 13 jobs at 4608 MB each")
        self.assertEqual(r.err.splitlines()[2:4], ["==> the image is in %s/image-rpi3-32-buildroot (wk-built names its files)" % OUT,
                                                   "    install it: `wk board flash <board> <ws>` (from the board's rescue the first time, into an arm's slot "
                                                   "after; `wk build --help` says more)"])
        self.assertEqual(added(w, "lin"), [["fake-exec", "x", SRC, "sh", "-c", webkit.BUILDROOT_IMAGE, OUT + "/image-rpi3-32-buildroot",
                                            "image-rpi3-32-buildroot", "raspberrypi3_wpe_2_46_cog_defconfig", webkit.BR_EXTERNAL,
                                            OUT + "/buildroot/image-rpi3-32-buildroot", HOME + "/cache/buildroot", "13",
                                            webkit.PATCHES, webkit.patches(webkit.resolve("jsc-release", "linux"))]])

    def test_each_image_names_its_defconfig_of_wks_external_tree(self):
        presets = [p for p in webkit.PRESETS if p.system == webkit.BUILDROOT]
        self.assertEqual({p.name: p.flags for p in presets}, {"image-rpi3-32-buildroot": ("raspberrypi3_wpe_2_46_cog_defconfig",),
                                                             "image-rpi4-32-buildroot": ("raspberrypi4_wpe_2_46_cog_defconfig",)})
        self.assertEqual([os.path.exists(os.path.join(webkit.BR_EXTERNAL, "configs", p.flags[0])) for p in presets], [True, True])

    def test_on_a_mac_it_is_refused_naming_where_it_builds(self):
        r = held("mac").wk("build", "x", "image-rpi4-32-buildroot")
        self.assertEqual((r.code, r.err.splitlines()[0].split(": the presets")[0]),
                         (1, "error: image-rpi4-32-buildroot builds on a linux server, and this one is mac"))
        self.assertEqual(r.effects, [])

    def test_no_other_command_takes_one(self):
        w = held()
        r = w.wk("run", "x", "--preset", "image-rpi4-32-buildroot")
        self.assertEqual((r.code, r.err), (1, "error: image-rpi4-32-buildroot is a board's image, which `wk build` alone makes: `wk run` "
                                              "takes a preset of WebKit's\n"))


# Stand-ins: the host's podman as the workspace's container reaches it, which runs the container's command here with
# make and git in front of it on PATH: make leaves the image an `all` would, git names the fork's commit.
PODMAN = """#!/bin/sh
echo "podman-host $*" >> "$CALLS"
case "$1" in
image) exit "${HAVE:-1}" ;;
build) exit 0 ;;
run)
    shift
    while [ "$1" != sh ]; do
        case "$1" in -e) export "$2"; shift 2 ;; -v) shift 2 ;; *) shift ;; esac
    done
    PATH="$STUBS:$PATH" exec "$@" ;;
esac
exit 2
"""
MAKE = """#!/bin/sh
echo "make $* BR2_DL_DIR=$BR2_DL_DIR BR2_CCACHE_DIR=$BR2_CCACHE_DIR" >> "$CALLS"
for a; do case "$a" in O=*) o=${a#O=} ;; esac; done
case " $* " in *" all "*) mkdir -p "$o/images" && echo image > "$o/images/sdcard.img" ;; esac
exit "${MAKE_EXIT:-0}"
"""
GIT = """#!/bin/sh
echo "git $*" >> "$CALLS"
echo %s
""" % FORK


class TestTheScript(unittest.TestCase):
    """webkit.BUILDROOT run by a real sh and git in a scratch checkout, the host's podman, make and the container's git
    stand-ins."""

    def run_it(self, have=1, make=0, patches=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        src, self.out, self.o, self.cache = tmp.name + "/src", tmp.name + "/build/image-rpi3-32-buildroot", tmp.name + "/build/buildroot/x", tmp.name + "/cache"
        stubs, self.calls = tmp.name + "/stubs", tmp.name + "/calls"
        os.makedirs(src)
        os.makedirs(stubs)
        for name, text in (("podman-host", PODMAN), ("make", MAKE), ("git", GIT)):
            with open(os.path.join(stubs if name != "podman-host" else tmp.name, name), "w") as f:
                f.write(text)
            os.chmod(os.path.join(stubs if name != "podman-host" else tmp.name, name), 0o755)
        env = {"PATH": tmp.name + ":" + REAL_PATH, "STUBS": stubs, "CALLS": self.calls, "HAVE": str(have), "MAKE_EXIT": str(make),
               "GIT_CONFIG_GLOBAL": "/dev/null"}
        for argv in (["git", "init", "-q"], ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "c"]):
            subprocess.run(argv, cwd=src, env=env, check=True)
        self.sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=src, env=env, capture_output=True, text=True).stdout.strip()
        self.src = os.path.realpath(src)
        d, l = patches(src, env) if patches else (tmp.name + "/no-patches", "")
        return subprocess.run(["sh", "-c", webkit.BUILDROOT_IMAGE, self.out, "image-rpi3-32-buildroot", "raspberrypi3_wpe_2_46_cog_defconfig",
                               webkit.BR_EXTERNAL, self.o, self.cache, "7", d, l], cwd=src, env=env, capture_output=True, text=True)

    def read(self, path):
        with open(path) as f:
            return f.read()

    def tag(self):
        with open(os.path.join(webkit.BR_EXTERNAL, "Containerfile"), "rb") as f:
            return "localhost/wk-buildroot:" + __import__("hashlib").sha256(f.read()).hexdigest()[:12]

    def test_the_container_is_built_once_then_the_defconfig_and_the_build_run_in_it_the_webkit_the_checkouts(self):
        r = self.run_it()
        self.assertEqual(r.returncode, 0, r.stderr)
        tag, ext = self.tag(), webkit.BR_EXTERNAL
        self.assertEqual(self.read(self.calls).splitlines(), [
            "podman-host image exists " + tag,
            "podman-host build -t %s -f %s/Containerfile %s" % (tag, ext, ext),
            "podman-host run --rm --userns=keep-id -v %s:%s:ro -v %s:%s:ro -v %s:%s -v %s:%s -e BR2_DL_DIR=%s/downloads "
            "-e BR2_CCACHE_DIR=%s/ccache %s sh -c %s %s %s raspberrypi3_wpe_2_46_cog_defconfig 7"
            % (self.src, self.src, ext, ext, self.o, self.o, self.cache, self.cache, self.cache, self.cache, tag, webkit.BR_MAKE, self.o, ext),
            "make -C /buildroot O=%s BR2_EXTERNAL=%s raspberrypi3_wpe_2_46_cog_defconfig BR2_DL_DIR=%s/downloads BR2_CCACHE_DIR=%s/ccache"
            % (self.o, ext, self.cache, self.cache),
            "make -C /buildroot O=%s BR2_JLEVEL=7 wpewebkit-rebuild all BR2_DL_DIR=%s/downloads BR2_CCACHE_DIR=%s/ccache"
            % (self.o, self.cache, self.cache),
            "git -C /buildroot rev-parse HEAD"])
        self.assertEqual(self.read(self.o + "/local.mk").splitlines()[0], "WPEWEBKIT_OVERRIDE_SRCDIR = " + self.src)
        self.assertEqual(sorted(os.listdir(self.out)), ["sdcard.img", "wk-built"])
        built = self.read(self.out + "/wk-built")
        self.assertEqual(built, "%s image-rpi3-32-buildroot\n%s raspberrypi3_wpe_2_46_cog_defconfig\nsdcard.img\n" % (self.sha, FORK))
        self.assertEqual(webkit.record(built), (self.sha, "image-rpi3-32-buildroot", "", ""))
        self.assertEqual(sorted(os.listdir(self.cache)), ["ccache", "downloads"])

    def test_a_container_that_exists_is_not_built_again(self):
        self.assertEqual(self.run_it(have=0).returncode, 0)
        self.assertEqual([line.split()[1] for line in self.read(self.calls).splitlines() if line.startswith("podman-host")], ["image", "run"])

    def test_wks_patches_are_applied_to_the_checkout_first_and_named_in_wk_built(self):
        r = self.run_it(patches=target_patch)
        self.assertEqual((r.returncode, r.stdout.splitlines()[0]), (0, "wk's patch 0002-target.patch applied"), r.stderr)
        self.assertEqual(webkit.record(self.read(self.out + "/wk-built"))[2], "0002-target.patch:" + target_patch.sha)

    def test_a_failed_build_writes_no_image_and_no_record(self):
        r = self.run_it(make=2)
        self.assertEqual(r.returncode, 2)
        self.assertFalse(os.path.exists(self.out))

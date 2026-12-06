"""A board's image (PLAN.md K21b-2): `wk build <ws> image-<board>`, upstream's cross-toolchain-helper with wk's image
extras, one task in the build group of a Linux server."""

import hashlib
import os
import subprocess
import tempfile
import unittest

from tests import REAL_PATH
from tests.pueue import added, world
from wk import webkit
from wk.core import conf

HOME, SRC, OUT = "/home/u/wk", "/home/u/wk/ws/x/src", "/home/u/wk/ws/x/build"
EXTRAS = sorted(os.listdir(webkit.YOCTO_EXTRAS))


def held(on="lin"):
    w = world(here=on)
    w.workspace("x", on=on)
    return w


class TestTheTask(unittest.TestCase):
    def test_it_is_one_task_of_the_helper_with_wks_extras_its_caches_in_the_wk_home_and_its_last_lines_the_flash(self):
        w = held()
        w.pueue["lin"].ending(0, "cross-toolchain-helper INFO: Image built\n")
        r = w.wk("build", "x", "image-rpi5-64")
        self.assertEqual(r.code, 0)
        self.assertEqual(r.err.splitlines()[:2], ["==> x:build:image-rpi5-64: 13 jobs at 4608 MB each", "==> x:build:image-rpi5-64 finished"])
        self.assertEqual(r.err.splitlines()[2:4], ["==> the image is in %s/image-rpi5-64 (wk-built names its files)" % OUT,
                                                   "    flash it: bmaptool copy %s/image-rpi5-64/<image>.wic.xz /dev/<the board's medium>" % OUT])
        self.assertEqual(w.pueue["lin"].tasks[0]["label"], "x:build:image-rpi5-64")
        self.assertEqual(added(w, "lin"), [["fake-exec", "x", SRC, "env", "WEBKIT_CROSS_IMAGE_EXTRAS=pgo+tailscale+bench",
                                            HOME.join(["DL_DIR=", "/cache/yocto/downloads"]),
                                            "SSTATE_DIR=%s/cache/yocto/sstate" % HOME, "BB_NUMBER_THREADS=13", "PARALLEL_MAKE=-j 13",
                                            "BB_ENV_PASSTHROUGH_ADDITIONS=DL_DIR SSTATE_DIR BB_NUMBER_THREADS PARALLEL_MAKE",
                                            "sh", "-c", webkit.IMAGE, OUT + "/image-rpi5-64", "image-rpi5-64", "rpi5-64bits-mesa",
                                            webkit.YOCTO_EXTRAS]])

    def test_each_image_names_its_upstream_target(self):
        self.assertEqual({p.name: webkit.target(p) for p in webkit.PRESETS if p.system == webkit.YOCTO},
                         {"image-rpi5-64": "rpi5-64bits-mesa", "image-rpi4-64": "rpi4-64bits-mesa", "image-rpi4-32": "rpi4-32bits-mesa",
                          "image-rpi3-32": "rpi3-32bits-mesa"})

    def test_on_a_mac_it_is_refused_naming_where_it_builds(self):
        r = held("mac").wk("build", "x", "image-rpi5-64")
        self.assertEqual((r.code, r.err.splitlines()[0].split(": the presets")[0]),
                         (1, "error: image-rpi5-64 builds on a linux server, and this one is mac"))
        self.assertEqual(r.effects, [])

    def test_no_other_command_takes_one(self):
        w = held()
        w.wk("build", "x", "image-rpi3-32", "--detach")
        w.pueue["lin"].finish(0)
        for words in (("run", "x"), ("test", "x"), ("run", "x", "--preset", "image-rpi3-32")):
            r = w.wk(*words)
            self.assertEqual((r.code, r.err), (1, "error: image-rpi3-32 is a board's image, which `wk build` alone makes: `wk %s` takes a "
                                                  "preset of WebKit's\n" % words[0]), words)

    def test_a_boards_conf_must_name_an_image_preset(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in (("lin", "kind=linux"), ("pi", "kind=board\nbuilder=lin\nimage=wpe-release")):
                with open(os.path.join(tmp, name + ".conf"), "w") as f:
                    f.write(text)
            with self.assertRaises(conf.ConfError) as caught:
                conf.load(tmp)
        self.assertEqual(str(caught.exception), "%s/pi.conf: image=wpe-release is not an image preset: set image= to one of "
                                                "image-rpi5-64, image-rpi4-64, image-rpi4-32, image-rpi3-32" % tmp)


HELPER = """#!/bin/sh
# A stand-in for upstream's cross-toolchain-helper: it records the extras it is given and its arguments, and does what the
# real one leaves behind.
echo "$WEBKIT_CROSS_IMAGE_EXTRAS $*" >> ../helper.calls
w=WebKitBuild/CrossToolChains/rpi5-64bits-mesa
mkdir -p $w/build/image
echo "rpi5-64bits-mesa 0123456789abcdef0123456789abcdef" > $w/.target-info-version
case "$*" in *--build-image*) for e in tar.xz wic.xz wic.bmap; do echo $e > $w/build/image/webkit-dev-ci-tools.$e; done;; esac
exit ${HELPER_EXIT:-0}
"""


class TestTheScript(unittest.TestCase):
    """webkit.IMAGE run by a real sh and git in a scratch checkout, the helper a stand-in."""

    def run_it(self, exit=0):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        src, self.out = tmp.name + "/src", tmp.name + "/build/image-rpi5-64"
        os.makedirs(src + "/Tools/Scripts")
        with open(src + "/Tools/Scripts/cross-toolchain-helper", "w") as f:
            f.write(HELPER)
        os.chmod(src + "/Tools/Scripts/cross-toolchain-helper", 0o755)
        env = {"PATH": REAL_PATH, "HELPER_EXIT": str(exit), "GIT_CONFIG_GLOBAL": "/dev/null", "WEBKIT_CROSS_IMAGE_EXTRAS": webkit.EXTRAS}
        for argv in (["git", "init", "-q"], ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "c"]):
            subprocess.run(argv, cwd=src, env=env, check=True)
        self.sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=src, env=env, capture_output=True, text=True).stdout.strip()
        self.src, self.tmp = src, tmp.name
        return subprocess.run(["sh", "-c", webkit.IMAGE, self.out, "image-rpi5-64", "rpi5-64bits-mesa", webkit.YOCTO_EXTRAS],
                              cwd=src, env=env, capture_output=True, text=True)

    def read(self, path):
        with open(path) as f:
            return f.read()

    def test_the_extras_are_placed_each_recipe_beside_them_and_named_by_its_sha256_in_its_fragment(self):
        self.assertEqual(self.run_it().returncode, 0)
        placed = self.src + "/Tools/yocto/image_extras/"
        self.assertEqual(sorted(os.listdir(placed)), EXTRAS)
        for name in EXTRAS:
            ours = self.read(os.path.join(webkit.YOCTO_EXTRAS, name))
            recipe = os.path.join(webkit.YOCTO_EXTRAS, "wk-" + name[:-len(".conf")] + ".bb")
            tail = "# %s sha256 %s\n" % (os.path.basename(recipe), hashlib.sha256(self.read(recipe).encode()).hexdigest()) if os.path.exists(recipe) else ""
            self.assertEqual(self.read(placed + name), ours + tail, name)
        self.assertEqual(sorted(n for n in EXTRAS if n.endswith(".conf")), ["bench.conf", "pgo.conf", "tailscale.conf"])

    def test_the_helper_builds_the_sdk_then_the_image_and_wk_built_names_the_commit_the_version_line_and_the_files(self):
        self.assertEqual(self.run_it().returncode, 0)
        self.assertEqual(self.read(self.tmp + "/helper.calls"),
                         "pgo+tailscale+bench --cross-target=rpi5-64bits-mesa --build-toolchain\n"
                         "pgo+tailscale+bench --cross-target=rpi5-64bits-mesa --build-image\n")
        self.assertEqual(sorted(os.listdir(self.out)), ["webkit-dev-ci-tools.tar.xz", "webkit-dev-ci-tools.wic.bmap", "webkit-dev-ci-tools.wic.xz", "wk-built"])
        built = self.read(self.out + "/wk-built")
        self.assertEqual(built, "%s image-rpi5-64\nrpi5-64bits-mesa 0123456789abcdef0123456789abcdef\nwebkit-dev-ci-tools.tar.xz\n"
                                "webkit-dev-ci-tools.wic.bmap\nwebkit-dev-ci-tools.wic.xz\n" % self.sha)
        self.assertEqual(webkit.record(built), (self.sha, "image-rpi5-64", ""))

    def test_a_failed_helper_ends_it_before_the_image_and_writes_no_record(self):
        r = self.run_it(exit=1)
        self.assertEqual((r.returncode, self.read(self.tmp + "/helper.calls").count("\n")), (1, 1))
        self.assertFalse(os.path.exists(self.out + "/wk-built"))

"""A board's image (PLAN.md K21b-2): `wk build <ws> image-<board>`, upstream's cross-toolchain-helper with wk's image
extras, one task in the build group of a Linux server."""

import ast
import configparser
import hashlib
import logging
import os
import subprocess
import tempfile
import unittest

from tests import REAL_PATH
from tests.pueue import added, world
from tests.test_build import PATCHED_AT, UPSTREAM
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
                                                   "    install it: `wk board flash <board> <ws>` (from the board's rescue the first time, into an arm's slot after; "
                                                   "`wk build --help` says more)"])
        self.assertEqual((w.pueue["lin"].tasks[0]["label"], w.pueue["lin"].tasks[0]["priority"]), ("x:build:image-rpi5-64", 10), "first among the ready")
        self.assertIn("--priority", w.machines["lin"].calls[-1].argv if "add" in w.machines["lin"].calls[-1].argv else [c for c in w.machines["lin"].calls if "add" in c.argv][-1].argv)
        self.assertEqual(added(w, "lin"), [["fake-exec", "x", SRC, "env", "WEBKIT_CROSS_IMAGE_EXTRAS=bench+ab",
                                            HOME.join(["DL_DIR=", "/cache/yocto/downloads"]),
                                            "SSTATE_DIR=%s/cache/yocto/sstate" % HOME, "BB_NUMBER_THREADS=13", "PARALLEL_MAKE=-j 13",
                                            "BB_ENV_PASSTHROUGH_ADDITIONS=DL_DIR SSTATE_DIR BB_NUMBER_THREADS PARALLEL_MAKE",
                                            "sh", "-c", webkit.IMAGE, OUT + "/image-rpi5-64", "image-rpi5-64", "rpi5-64bits-mesa",
                                            webkit.YOCTO_EXTRAS, webkit.PATCHES, webkit.patches(webkit.resolve("image-rpi5-64", "linux"))]])

    def test_each_image_names_its_upstream_target(self):
        self.assertEqual({p.name: webkit.target(p) for p in webkit.PRESETS if p.system == webkit.YOCTO},
                         {"image-rpi5-64": "rpi5-64bits-mesa", "image-rpi4-64": "rpi4-64bits-mesa", "image-rpi4-32": "rpi4-32bits-mesa",
                          "image-rpi3-32": "rpi3-32bits-mesa", "image-rpi5-32": "rpi5-32bits-mesa"})

    def test_the_pi_5s_32_bit_image_is_one_task_of_the_target_wks_patch_adds(self):
        w = held()
        r = w.wk("build", "x", "image-rpi5-32", "--detach")
        self.assertEqual((r.code, w.pueue["lin"].tasks[0]["label"]), (0, "x:build:image-rpi5-32"))
        line = added(w, "lin")[0]
        at = line.index(webkit.IMAGE)
        self.assertEqual(line[at:], [webkit.IMAGE, OUT + "/image-rpi5-32", "image-rpi5-32", "rpi5-32bits-mesa", webkit.YOCTO_EXTRAS,
                                     webkit.PATCHES, webkit.patches(webkit.resolve("image-rpi5-32", "linux"))])
        # The image's build applies the target's patch and no other (the PGO ones are a profile-guided build's).
        self.assertEqual([w.split(":")[0] for w in webkit.patches(webkit.resolve("image-rpi5-32", "linux")).split()],
                         ["0002-yocto-rpi5-32bits-mesa-target.patch"])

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
                                                "image-rpi5-64, image-rpi4-64, image-rpi4-32, image-rpi3-32, image-rpi5-32" % tmp)


HELPER = """#!/bin/sh
# A stand-in for upstream's cross-toolchain-helper: it records the extras it is given and its arguments, and does what the
# real one leaves behind.
echo "$WEBKIT_CROSS_IMAGE_EXTRAS $*" >> ../helper.calls
w=WebKitBuild/CrossToolChains/rpi5-64bits-mesa
mkdir -p $w/build/image
echo "rpi5-64bits-mesa 0123456789abcdef0123456789abcdef" > $w/.target-info-version
case "$*" in *--build-image*) for e in tar.xz wic.xz wic.bmap; do echo $e > $w/build/image/webkit-dev-ci-tools.$e; done
    b=$w/build/tmp/deploy/images/raspberrypi5/bootfiles; mkdir -p $b; echo "[all]\nboot_partition=1" > $b/autoboot.txt
    for e in wk-eeprom.txt wk-pieeprom.upd wk-pieeprom.sig wk-recovery.bin; do echo $e > $b/$e; done;; esac
exit ${HELPER_EXIT:-0}
"""


def target_patch(src, env):
    """(a directory, the words wk passes) of one patch made in `src` as `git format-patch` makes it, adding a target: the
    checkout left at its commit."""
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
    os.makedirs(src + "/Tools/yocto", exist_ok=True)
    with open(src + "/Tools/yocto/targets.conf", "w") as f:
        f.write("[rpi5-64bits-mesa]\n")
    subprocess.run(git + ["add", "-A"], cwd=src, env=env, check=True)
    subprocess.run(git + ["commit", "-q", "-m", "target"], cwd=src, env=env, check=True)
    directory = os.path.dirname(src) + "/patches"
    subprocess.run(git + ["format-patch", "-q", "-1", "-o", directory], cwd=src, env=env, check=True)
    subprocess.run(["git", "reset", "-q", "--hard", "HEAD~1"], cwd=src, env=env, check=True)
    name = os.listdir(directory)[0]
    os.rename(os.path.join(directory, name), os.path.join(directory, "0002-target.patch"))
    with open(os.path.join(directory, "0002-target.patch"), "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    target_patch.sha = sha
    return directory, "0002-target.patch:" + sha


class TestTheScript(unittest.TestCase):
    """webkit.IMAGE run by a real sh and git in a scratch checkout, the helper a stand-in."""

    def run_it(self, exit=0, patches=None, src=None):
        if src is None:
            tmp = tempfile.TemporaryDirectory()
            self.addCleanup(tmp.cleanup)
            src = tmp.name + "/src"
        tmp_name = os.path.dirname(src)
        self.out = tmp_name + "/build/image-rpi5-64"
        os.makedirs(src + "/Tools/Scripts")
        with open(src + "/Tools/Scripts/cross-toolchain-helper", "w") as f:
            f.write(HELPER)
        os.chmod(src + "/Tools/Scripts/cross-toolchain-helper", 0o755)
        env = {"PATH": REAL_PATH, "HELPER_EXIT": str(exit), "GIT_CONFIG_GLOBAL": "/dev/null", "WEBKIT_CROSS_IMAGE_EXTRAS": webkit.EXTRAS}
        for argv in (["git", "init", "-q"], ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "c"]):
            subprocess.run(argv, cwd=src, env=env, check=True)
        self.sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=src, env=env, capture_output=True, text=True).stdout.strip()
        self.src, self.tmp = src, tmp_name
        d, l = patches(src, env) if patches else (tmp_name + "/no-patches", "")
        return subprocess.run(["sh", "-c", webkit.IMAGE, self.out, "image-rpi5-64", "rpi5-64bits-mesa", webkit.YOCTO_EXTRAS, d, l],
                              cwd=src, env=env, capture_output=True, text=True)

    def read(self, path):
        with open(path) as f:
            return f.read()

    def test_the_extras_are_placed_each_companion_beside_them_and_named_by_its_sha256_in_its_fragment(self):
        self.assertEqual(self.run_it().returncode, 0)
        placed = self.src + "/Tools/yocto/image_extras/"
        self.assertEqual(sorted(os.listdir(placed)), EXTRAS)
        for name in EXTRAS:
            ours = self.read(os.path.join(webkit.YOCTO_EXTRAS, name))
            if not name.endswith(".conf"):
                self.assertEqual(self.read(placed + name), ours, name)
                continue
            companions = sorted(n for n in EXTRAS if n.startswith("wk-" + name[:-len(".conf")] + "."))
            tail = "".join("# %s sha256 %s\n" % (c, hashlib.sha256(self.read(os.path.join(webkit.YOCTO_EXTRAS, c)).encode()).hexdigest())
                           for c in companions)
            self.assertEqual(self.read(placed + name), ours + tail, name)
        self.assertEqual(sorted(n for n in EXTRAS if n.endswith(".conf")), ["ab.conf", "bench.conf"])
        self.assertEqual([n for n in EXTRAS if n.startswith("wk-ab.")], ["wk-ab.bb", "wk-ab.sh", "wk-ab.wks"])
        self.assertEqual(self.read(self.tmp + "/helper.calls").split("\n")[0].split()[0], "bench+ab")

    def test_the_helper_builds_the_sdk_then_the_image_and_wk_built_names_the_commit_the_version_line_and_the_files(self):
        self.assertEqual(self.run_it().returncode, 0)
        self.assertEqual(self.read(self.tmp + "/helper.calls"),
                         "bench+ab --cross-target=rpi5-64bits-mesa --build-toolchain\n"
                         "bench+ab --cross-target=rpi5-64bits-mesa --build-image\n")
        # The image's files, and the EEPROM update and its config wk-ab.bb deploys beside the boot files (a flash reads the
        # config, and stages the update on a board whose EEPROM differs); the boot files themselves stay where they are.
        self.assertEqual(sorted(os.listdir(self.out)), ["webkit-dev-ci-tools.tar.xz", "webkit-dev-ci-tools.wic.bmap", "webkit-dev-ci-tools.wic.xz",
                                                        "wk-built", "wk-eeprom.txt", "wk-pieeprom.sig", "wk-pieeprom.upd", "wk-recovery.bin"])
        built = self.read(self.out + "/wk-built")
        self.assertEqual(built, "%s image-rpi5-64\nrpi5-64bits-mesa 0123456789abcdef0123456789abcdef\nwebkit-dev-ci-tools.tar.xz\n"
                                "webkit-dev-ci-tools.wic.bmap\nwebkit-dev-ci-tools.wic.xz\nwk-eeprom.txt\nwk-pieeprom.sig\nwk-pieeprom.upd\nwk-recovery.bin\n" % self.sha)
        self.assertEqual(webkit.record(built), (self.sha, "image-rpi5-64", "", ""))

    def test_wks_patches_are_applied_before_the_helper_runs_and_named_in_wk_built(self):
        r = self.run_it(patches=target_patch)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.splitlines()[0], "wk's patch 0002-target.patch applied")
        self.assertEqual(self.read(self.src + "/Tools/yocto/targets.conf"), "[rpi5-64bits-mesa]\n", "in the checkout before the helper")
        self.assertEqual(webkit.record(self.read(self.out + "/wk-built"))[2], "0002-target.patch:" + target_patch.sha)

    def test_a_failed_helper_ends_it_before_the_image_and_writes_no_record(self):
        r = self.run_it(exit=1)
        self.assertEqual((r.returncode, self.read(self.tmp + "/helper.calls").count("\n")), (1, 1))
        self.assertFalse(os.path.exists(self.out + "/wk-built"))

    def cooker(self, src, lines, env_script="bitbake() { echo \"$*\" >> \"$BUILDDIR/../bitbake.calls\"; }\nBUILDDIR=$1\n"):
        """A last bitbake run's console log in the scratch checkout's Yocto workdir, and poky's oe-init-build-env a stub
        that defines `bitbake` to record its words (the real one sets the environment the command then runs in)."""
        wd = src + "/WebKitBuild/CrossToolChains/rpi5-64bits-mesa"
        os.makedirs(wd + "/build/tmp/log/cooker/raspberrypi5")
        os.makedirs(wd + "/sources/poky")
        with open(wd + "/build/tmp/log/cooker/raspberrypi5/console-latest.log", "w") as f:
            f.write(lines)
        with open(wd + "/sources/poky/oe-init-build-env", "w") as f:
            f.write(env_script)
        return wd

    def test_the_recipes_whose_tasks_failed_in_the_last_run_are_cleaned_before_the_helper(self):
        """moose, 2026-12-07: a retry of openjpeg's failed compile would reuse the configure that took the native zlib."""
        lines = ("NOTE: Running task 8238 of 13309 (/w/sources/meta-oe/recipes-graphics/openjpeg/openjpeg_2.5.4.bb:do_configure)\n"
                 "ERROR: Task (/w/sources/meta-openembedded/meta-oe/recipes-graphics/openjpeg/openjpeg_2.5.4.bb:do_compile) failed with exit code '1'\n"
                 "ERROR: Task (virtual:native:/w/sources/poky/meta/recipes-devtools/cmake/cmake_3.28.3.bb:do_compile) failed with exit code '1'\n"
                 "ERROR: Task (virtual:nativesdk:/w/sources/poky/meta/recipes-core/glib-2.0/glib-2.0_2.78.bb:do_install) failed with exit code '1'\n"
                 "ERROR: Task (/w/sources/meta-openembedded/meta-oe/recipes-graphics/openjpeg/openjpeg_2.5.4.bb:do_compile) failed with exit code '1'\n"
                 "NOTE: Tasks Summary: Attempted 9643 tasks of which 3966 didn't need to be rerun and 3 failed.\n")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        src = tmp.name + "/src"
        os.makedirs(src)
        wd = self.cooker(src, lines)
        r = self.run_it(src=src)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read(wd + "/bitbake.calls"), "-c clean cmake-native nativesdk-glib-2.0 openjpeg\n")
        self.assertIn("==> cleans what failed in the last run: cmake-native nativesdk-glib-2.0 openjpeg\n", r.stdout)
        self.assertEqual(self.read(self.tmp + "/helper.calls").count("\n"), 2, "then the helper's two builds")

    def test_a_last_run_without_failures_cleans_nothing_and_a_clean_that_fails_ends_the_build(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        src = tmp.name + "/src"
        os.makedirs(src)
        wd = self.cooker(src, "NOTE: Tasks Summary: Attempted 9643 tasks of which 3966 didn't need to be rerun and all succeeded.\n")
        r = self.run_it(src=src)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(wd + "/bitbake.calls"))
        tmp2 = tempfile.TemporaryDirectory()
        self.addCleanup(tmp2.cleanup)
        src2 = tmp2.name + "/src"
        os.makedirs(src2)
        self.cooker(src2, "ERROR: Task (/w/x/openjpeg_2.5.4.bb:do_compile) failed with exit code '1'\n", "bitbake() { echo \"no such recipe: $*\" >&2; return 1; }\n")
        r = self.run_it(src=src2)
        self.assertEqual(r.returncode, 1)
        self.assertIn("no such recipe: -c clean openjpeg", r.stderr)
        self.assertFalse(os.path.exists(self.tmp + "/helper.calls"), "nothing built after a clean that failed")


SYSTEMCTL = "#!/bin/sh\nprintf '%s\\n' \"$@\" > \"$(dirname \"$0\")/../systemctl.argv\"\n"


class TestTheSlotScript(unittest.TestCase):
    """wk-ab (lib/wk/bench/yocto/wk-ab.sh, the board's two verbs) run by a real sh on a scratch
    /proc/device-tree/chosen/bootloader, systemctl a stub on PATH."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.chosen, stubs = tmp.name + "/chosen", tmp.name + "/bin"
        for d in (self.chosen, stubs):
            os.makedirs(d)
        with open(stubs + "/systemctl", "w") as f:
            f.write(SYSTEMCTL)
        os.chmod(stubs + "/systemctl", 0o755)
        self.env = {"PATH": stubs + ":" + REAL_PATH, "WK_AB_CHOSEN": self.chosen}
        self.booted(1)

    def booted(self, partition):
        with open(self.chosen + "/partition", "wb") as f:
            f.write(partition.to_bytes(4, "big"))

    def ab(self, *words):
        r = subprocess.run(["sh", os.path.join(webkit.YOCTO_EXTRAS, "wk-ab.sh")] + list(words), env=self.env, capture_output=True, text=True)
        return r.returncode, r.stdout, r.stderr

    def test_slot_is_the_boot_partition_the_firmware_started_from(self):
        for partition, name in ((1, "r"), (3, "a"), (6, "b")):
            self.booted(partition)
            self.assertEqual(self.ab("slot"), (0, name + "\n", ""))
        self.booted(2)
        self.assertEqual(self.ab("slot"), (1, "", "wk-ab: booted from partition 2, no system of wk's\n"))
        os.remove(self.chosen + "/partition")
        self.assertEqual(self.ab("slot"), (1, "", "wk-ab: no %s/partition: not booted by the Pi firmware\n" % self.chosen))

    def test_version_reads_the_running_slots_file_and_refuses_what_it_cannot_name(self):
        with open(self.tmp + "/version", "w") as f:
            f.write("rpi5-64bits-mesa 0123\n")
        env = dict(self.env, WK_AB_ROOT="/dev/mmcblk0p5", WK_AB_VERSION=self.tmp + "/version")
        r = subprocess.run(["sh", os.path.join(webkit.YOCTO_EXTRAS, "wk-ab.sh"), "version", "a"], env=env, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, "rpi5-64bits-mesa 0123\n"), "slot a is the running root: read directly")
        env["WK_AB_ROOT"] = "/dev/sda7"
        r = subprocess.run(["sh", os.path.join(webkit.YOCTO_EXTRAS, "wk-ab.sh"), "version", "b"], env=env, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, "rpi5-64bits-mesa 0123\n"), "sda7 is slot b's root")
        # A root /proc/mounts names /dev/root (Yocto's): its block number, through /sys/dev/block, names the partition.
        os.makedirs(self.tmp + "/block")
        os.symlink("../../devices/platform/mmc/mmcblk0/mmcblk0p5", self.tmp + "/block/179:5")
        env.update(WK_AB_ROOT="/dev/root", WK_AB_ROOTNUM=str(179 * 256 + 5), WK_AB_SYS=self.tmp + "/block")
        r = subprocess.run(["sh", os.path.join(webkit.YOCTO_EXTRAS, "wk-ab.sh"), "version", "a"], env=env, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, "rpi5-64bits-mesa 0123\n"), "/dev/root resolved to mmcblk0p5, slot a's root, read directly")
        env.update(WK_AB_ROOT="/dev/loop0", WK_AB_ROOTNUM="1792")
        r = subprocess.run(["sh", os.path.join(webkit.YOCTO_EXTRAS, "wk-ab.sh"), "version", "b"], env=env, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stderr), (1, "wk-ab: the root is /dev/loop0, and /sys names no device for it\n"))
        os.symlink("../../devices/virtual/block/dm-0", self.tmp + "/block/7:0")
        r = subprocess.run(["sh", os.path.join(webkit.YOCTO_EXTRAS, "wk-ab.sh"), "version", "b"], env=env, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stderr), (1, "wk-ab: the root is /dev/dm-0, not a partition of a medium wk knows\n"))
        self.assertEqual(self.ab("version", "x")[0], 2)

    def test_boot_reboots_once_into_the_arms_boot_partition(self):
        self.assertEqual(self.ab("boot", "b"), (0, "booting slot b once (partition 6); the rescue is the next boot after it\n", ""))
        with open(self.tmp + "/systemctl.argv") as f:
            self.assertEqual(f.read(), "reboot\n--reboot-argument=6\n")
        self.assertEqual(self.ab("boot", "a")[0], 0)
        with open(self.tmp + "/systemctl.argv") as f:
            self.assertEqual(f.read(), "reboot\n--reboot-argument=3\n")
        self.assertEqual(self.ab("boot", "r")[0], 2, "the rescue is never booted by name: it is every unarmed boot")
        self.assertEqual(self.ab()[0], 2)


class TestThePi5s32BitTarget(unittest.TestCase):
    """wk's patch 0002 against upstream at the commit it was made for, read by upstream's own parser of targets.conf
    (cross-toolchain-helper's YoctoTargetsConfig, its class alone run here: the script imports requests): read-only, the
    person's checkout untouched."""

    def tree(self, top, patch=None):
        """Tools/yocto of WebKit at PATCHED_AT, with `patch` applied, written under `top`."""
        env = dict(os.environ, GIT_INDEX_FILE=top + ".index")
        git = ["git", "-C", UPSTREAM]
        subprocess.run(git + ["read-tree", PATCHED_AT], env=env, check=True)
        if patch:
            subprocess.run(git + ["apply", "--cached", patch], env=env, check=True)
        files = subprocess.run(git + ["ls-files", "--", "Tools/yocto"], env=env, check=True, capture_output=True, text=True).stdout.split()
        subprocess.run(git + ["checkout-index", "--prefix=%s/" % top, "--"] + files, env=env, check=True)
        return top + "/Tools/yocto/targets.conf"

    def test_live_upstreams_parser_offers_rpi5_32bits_mesa_and_every_other_targets_hash_is_unchanged(self):
        if subprocess.run(["git", "-C", UPSTREAM, "cat-file", "-e", PATCHED_AT + "^{commit}"], capture_output=True).returncode:
            self.skipTest("live: no checkout of WebKit holding %s at %s" % (PATCHED_AT, UPSTREAM))
        helper = subprocess.run(["git", "-C", UPSTREAM, "show", PATCHED_AT + ":Tools/Scripts/cross-toolchain-helper"],
                                check=True, capture_output=True, text=True).stdout
        [cls] = [n for n in ast.parse(helper).body if isinstance(n, ast.ClassDef) and n.name == "YoctoTargetsConfig"]
        space = {"configparser": configparser, "os": os, "hashlib": hashlib, "_log": logging.getLogger("cross-toolchain-helper")}
        exec(compile(ast.Module([cls], []), "cross-toolchain-helper", "exec"), space)
        patch = os.path.join(webkit.PATCHES, "0002-yocto-rpi5-32bits-mesa-target.patch")
        with tempfile.TemporaryDirectory() as tmp:
            before = space["YoctoTargetsConfig"](self.tree(tmp + "/before"), [])
            after = space["YoctoTargetsConfig"](self.tree(tmp + "/after", patch), [])
            self.assertEqual(sorted(after.list_target_configs_available()), sorted(before.list_target_configs_available() + ["rpi5-32bits-mesa"]))
            self.assertEqual((after.get_image_basename("rpi5-32bits-mesa"), os.path.basename(after.get_conf_local("rpi5-32bits-mesa"))),
                             ("lib32-webkit-dev-ci-tools", "local-rpi5-32bits-mesa.conf"))
            self.assertEqual(after.get_environment("rpi5-32bits-mesa"), after.get_environment("rpi5-64bits-mesa"))
            none = tmp + "/no-extras"
            self.assertEqual({t: after.get_hash_for_target(t, none) for t in before.list_target_configs_available()},
                             {t: before.get_hash_for_target(t, none) for t in before.list_target_configs_available()},
                             "an image built before the patch is still of its hash")

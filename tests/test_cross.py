"""A board's cross build (PLAN.md K21b-3): `wk build <ws> wpe-release --on <board>`, typed anywhere, built on the
board's builder by upstream's build-webkit --cross-target in the SDK of the board's image."""

import os
import shlex
import subprocess
import tempfile
import unittest

from tests import REAL_PATH
from tests.pueue import added, world
from tests.test_image import HELPER, target_patch
from tests.world import CONFS
from wk import webkit
from wk.bench import pgo
from wk.core import conf

HOME, SRC, OUT = "/home/u/wk", "/home/u/wk/ws/x/src", "/home/u/wk/ws/x/build"
PRODUCTS = OUT + "/WPE/Release_rpi5-64bits-mesa"
BOARDS = dict(CONFS, pi="kind=board\nbuilder=lin\nimage=image-rpi5-64", old="kind=board\nbuilder=lin\nimage=image-rpi3-32\narch=armhf")
REFUSED = ("error: %s is not built for a board: `--on pi` builds wpe-release, wpe-release-pgo, cross-compiled on lin for its image's target, "
           "rpi5-64bits-mesa\n")


def parts(argv):
    """(the build, the deploy) of a board's build task: one shell line, the deploy once the build has succeeded
    (lib/wk/bench/slot.py)."""
    assert argv[:2] == ["sh", "-c"], argv
    words = shlex.split(argv[2])
    at = words.index("&&")
    assert words[at + 1] == "exec", words
    return words[:at], words[at + 2:]


def held(here="lin"):
    w = world(here=here, confs=BOARDS)
    w.workspace("x", on="lin")
    return w


class TestTheBuild(unittest.TestCase):
    def test_typed_on_a_workstation_it_is_typed_on_the_builder_which_queues_upstreams_cross_build(self):
        w = held("desk")
        w.pueue["lin"].ending(0, "Enabling cross-build for target machine: 'rpi5-64bits-mesa'\n")
        r = w.wk("build", "x", "wpe-release", "--on", "pi")
        self.assertEqual(r.code, 0)
        self.assertEqual(r.calls[0], "[lin] wk build x wpe-release --on pi")
        self.assertEqual(w.pueue["lin"].tasks[0]["label"], "x:build:wpe-release")
        self.assertEqual([c for c in r.calls if c.startswith("[pi]")], [], "nothing on the board")
        self.assertEqual([parts(line)[0] for line in added(w, "lin")], [[
            "fake-exec", "x", SRC, "sh", "-c", webkit.CROSS, PRODUCTS + "/wk-built", "wpe-release",
            webkit.configuration(webkit.cross(webkit.resolve("wpe-release", "linux"), w.confs["pi"]), HOME, OUT), "rpi5-64bits-mesa", webkit.YOCTO_EXTRAS,
            webkit.PATCHES, webkit.patches(webkit.cross(webkit.resolve("wpe-release", "linux"), w.confs["pi"])), "env", "CC=clang", "CXX=clang++", "WEBKIT_OUTPUTDIR=" + PRODUCTS] + webkit.linux_ccache(OUT) + [
            "NUMBER_OF_PROCESSORS=13", "WEBKIT_NINJA_LINK_MAX=1", "WEBKIT_CROSS_IMAGE_EXTRAS=bench+ab",
            "DL_DIR=%s/cache/yocto/downloads" % HOME, "SSTATE_DIR=%s/cache/yocto/sstate" % HOME, "BB_NUMBER_THREADS=13", "PARALLEL_MAKE=-j 13",
            "BB_ENV_PASSTHROUGH_ADDITIONS=DL_DIR SSTATE_DIR BB_NUMBER_THREADS PARALLEL_MAKE",
            "Tools/Scripts/build-webkit", "--no-fatal-warnings", "--wpe", "--release", "--cross-target=rpi5-64bits-mesa",
            "--cmakeargs=" + (webkit.COMMON + " " + webkit.RELEASE + " -DENABLE_WPE_PLATFORM=ON").replace('"', "'")]])

    def test_every_cmake_argument_survives_the_helpers_rejoining_of_the_argv(self):
        """cross-toolchain-helper's maybe_quote_run_cmd (upstream, copied as it is) joins build-webkit's argv into one bash
        line, an argument with a space in bare double quotes; bash then splits it. The --cmakeargs build-webkit gets back
        is wk's whole, a PGO preset's profile and LTO flags too."""
        def maybe_quote_run_cmd(argv):
            command = argv[0]
            for arg in argv[1:]:
                command += ' "%s"' % arg if " " in arg else " " + arg
            return command

        pi, pgo_preset = conf.parse("pi", BOARDS["pi"]), webkit.resolve("wpe-release-pgo", "linux")
        last = {"wpe-release": "-DENABLE_WPE_PLATFORM=ON", "wpe-release-pgo-gen": "-DENABLE_LLVM_PROFILE_GENERATION=ON",
                "wpe-release-pgo": "-DENABLE_LAYOUT_TESTS=OFF"}
        for preset in (webkit.cross(webkit.resolve("wpe-release", "linux"), pi), pgo.instrumented(pgo_preset, "linux", pi),
                       pgo.measured(pgo_preset, "linux", "/p", "/p/merged.profdata", pi)):
            argv = webkit.build_argv(preset, HOME, OUT, 4)
            sent = [a for a in argv if a.startswith("--cmakeargs=")]
            got = subprocess.run(["bash", "-c", maybe_quote_run_cmd(["printf", "%s:::"] + sent)], capture_output=True, text=True,
                                 env={"PATH": REAL_PATH}).stdout.split(":::")[:-1]
            self.assertEqual(got, sent, preset.name)
            # build-webkit hands them to a shell, which reads the quotes: the flags with spaces arrive whole.
            words = shlex.split(sent[0][len("--cmakeargs="):])
            self.assertIn("-DCMAKE_CXX_FLAGS_RELWITHDEBINFO=-O3 -g -DNDEBUG", words, preset.name)
            self.assertEqual(words[-1], last[preset.name], "the last flag arrives: nothing after a quote was cut")

    def test_each_board_builds_for_its_own_images_target(self):
        w = held()
        r = w.wk("build", "x", "wpe-release", "--on", "old", "--detach")
        self.assertEqual(r.err.splitlines()[0], "==> x:build:wpe-release: 13 jobs at 4608 MB each", "sized as a port's compile")
        line = parts(added(w, "lin")[0])[0]
        self.assertEqual(line[6:8] + line[9:11], [OUT + "/WPE/Release_rpi3-32bits-mesa/wk-built", "wpe-release", "rpi3-32bits-mesa", webkit.YOCTO_EXTRAS])
        self.assertIn("--cross-target=rpi3-32bits-mesa", line)

    def test_with_no_preset_it_repeats_the_last_one_for_the_board(self):
        w = held()
        w.wk("build", "x", "wpe-release", "--detach")
        w.pueue["lin"].finish(0)
        self.assertEqual(w.wk("build", "x", "--on", "pi", "--detach").code, 0)
        native, cross = added(w, "lin")
        self.assertNotIn("--cross-target=rpi5-64bits-mesa", native)
        self.assertIn("--cross-target=rpi5-64bits-mesa", parts(cross)[0])

    def test_what_a_board_does_not_run_is_refused_naming_what_it_builds_wherever_it_is_typed(self):
        for preset in ("jsc-release", "gtk-release", "image-rpi5-64", "jsc-release-pgo"):
            w = held()
            r = w.wk("build", "x", preset, "--on", "pi")
            self.assertEqual((r.code, r.err), (1, REFUSED % preset), preset)
            w = held("desk")
            r = w.wk("build", "x", preset, "--on", "pi")
            self.assertEqual((r.code, r.calls[0]), (1, "[lin] wk build x %s --on pi" % preset), "the builder refuses it")
            self.assertEqual(added(w, "lin"), [])

    def test_a_command_that_does_nothing_for_a_board_is_refused_as_before(self):
        w = held("desk")
        for words in (("run", "x", "--on", "pi"), ("test", "x", "--on", "pi"), ("status", "--on", "pi"), ("--on", "pi", "--", "true")):
            r = w.wk(*words)
            self.assertEqual((r.code, r.err, r.calls), (1, "error: pi is a bench board, which runs its image and no wk: its builder, lin, "
                                                           "reaches it\n", []), words)


BUILD = """#!/bin/sh
# A stand-in for build-webkit --cross-target: the helper it runs leaves the SDK's version line; then the products.
echo "$*" >> ../build.calls
mkdir -p WebKitBuild/CrossToolChains/rpi5-64bits-mesa "$WEBKIT_OUTPUTDIR/bin"
echo "rpi5-64bits-mesa 0123456789abcdef0123456789abcdef" > WebKitBuild/CrossToolChains/rpi5-64bits-mesa/.target-info-version
exit ${BUILD_EXIT:-0}
"""


class TestTheScript(unittest.TestCase):
    """webkit.CROSS run by a real sh and git in a scratch checkout, build-webkit a stand-in; webkit.IMAGE beside it."""

    def checkout(self, exit=0):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        src = tmp.name + "/src"
        os.makedirs(src + "/Tools/Scripts")
        for name, text in (("build-webkit", BUILD), ("cross-toolchain-helper", HELPER)):
            with open(src + "/Tools/Scripts/" + name, "w") as f:
                f.write(text)
            os.chmod(src + "/Tools/Scripts/" + name, 0o755)
        env = {"PATH": REAL_PATH, "BUILD_EXIT": str(exit), "GIT_CONFIG_GLOBAL": "/dev/null"}
        for argv in (["git", "init", "-q"], ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "c"]):
            subprocess.run(argv, cwd=src, env=env, check=True)
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=src, env=env, capture_output=True, text=True).stdout.strip()
        return tmp.name, src, env, sha

    def cross(self, exit=0, patches=None):
        self.tmp, src, env, self.sha = self.checkout(exit)
        self.out = self.tmp + "/build/WPE/Release_rpi5-64bits-mesa"
        d, l = patches(src, env) if patches else (self.tmp + "/no-patches", "")
        argv = ["env", "WEBKIT_OUTPUTDIR=" + self.out, "Tools/Scripts/build-webkit", "--wpe", "--release", "--cross-target=rpi5-64bits-mesa"]
        r = subprocess.run(["sh", "-c", webkit.CROSS, self.out + "/wk-built", "wpe-release", "c0ffee000000", "rpi5-64bits-mesa", webkit.YOCTO_EXTRAS,
                            d, l] + argv,
                           cwd=src, env=env, capture_output=True, text=True)
        return r, src

    def tree(self, top):
        found = {}
        for name in sorted(os.listdir(top)):
            with open(os.path.join(top, name)) as f:
                found[name] = f.read()
        return found

    def test_the_extras_are_placed_as_the_images_build_places_them_then_the_build_runs_and_wk_built_names_the_sdk(self):
        r, src = self.cross()
        self.assertEqual(r.returncode, 0, r.stderr)
        _, image, env, _ = self.checkout()
        subprocess.run(["sh", "-c", webkit.IMAGE, image + "/../image", "image-rpi5-64", "rpi5-64bits-mesa", webkit.YOCTO_EXTRAS, "", ""],
                       cwd=image, env=env, check=True, capture_output=True)
        placed = self.tree(src + "/Tools/yocto/image_extras")
        self.assertEqual(placed, self.tree(image + "/Tools/yocto/image_extras"), "one SDK hash for the image and the build")
        self.assertEqual(sorted(placed), sorted(os.listdir(webkit.YOCTO_EXTRAS)))
        with open(self.tmp + "/build.calls") as f:
            self.assertEqual(f.read(), "--wpe --release --cross-target=rpi5-64bits-mesa\n")
        with open(self.out + "/wk-built") as f:
            built = f.read()
        self.assertEqual(built, "%s wpe-release c0ffee000000\nrpi5-64bits-mesa 0123456789abcdef0123456789abcdef\n" % self.sha)
        self.assertEqual(webkit.record(built), (self.sha, "wpe-release", "", "c0ffee000000"))

    def test_a_failed_build_writes_no_record(self):
        r, _ = self.cross(exit=1)
        self.assertEqual(r.returncode, 1)
        self.assertFalse(os.path.exists(self.out + "/wk-built"))

    def test_wks_patches_are_applied_from_their_own_directory_beside_the_extras_and_named_in_wk_built(self):
        # The extras' directory was once $d too, which the patches' loop then read: every cross build with a patch ended
        # NOT BUILT.
        r, src = self.cross(patches=target_patch)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.splitlines()[0], "wk's patch 0002-target.patch applied")
        self.assertTrue(os.path.exists(src + "/Tools/yocto/targets.conf"))
        with open(self.out + "/wk-built") as f:
            self.assertEqual(webkit.record(f.read())[2], "0002-target.patch:" + target_patch.sha)


class TestASecondBuilder(unittest.TestCase):
    """`builder=lin,bb` (PLAN.md K21b-9, Q17): `wk build --on <board>` typed on the second builder builds there."""

    CONFS = dict(CONFS, bb="kind=linux", pi="kind=board\nbuilder=lin,bb\nimage=image-rpi5-64")

    def test_the_conf_names_two_builders_the_first_the_default_and_each_a_linux_server(self):
        from wk.core import conf
        c = conf.parse("pi", self.CONFS["pi"])
        self.assertEqual((c.builders, c.builder), (["lin", "bb"], "lin"))
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in dict(self.CONFS, pi="kind=board\nbuilder=lin,mac\nimage=image-rpi5-64").items():
                with open(os.path.join(tmp, name + ".conf"), "w") as f:
                    f.write(text)
            with self.assertRaises(conf.ConfError) as caught:
                conf.load(tmp)
        self.assertEqual(str(caught.exception), "%s/pi.conf: builder=mac is not a Linux server: set builder= to one of bb, lin" % tmp)

    def test_typed_on_the_second_builder_the_build_is_queued_there_as_on_the_first_the_sdk_built_by_build_webkit(self):
        built = {}
        for here in ("lin", "bb"):
            w = world(here=here, confs=self.CONFS)
            w.workspace("x", on=here)
            r = w.wk("build", "x", "wpe-release", "--on", "pi", "--detach")
            self.assertEqual((r.code, [c for c in r.calls if "] wk " in c]), (0, []), here)        # typed nowhere else
            built[here] = parts(added(w, here)[0])[0]
        # The same argv: build-webkit runs the helper's --build-toolchain itself, so a builder without the image's SDK
        # builds it, from the downloads and shared state of its own wk home.
        self.assertEqual(built["bb"], built["lin"])
        self.assertIn("SSTATE_DIR=%s/cache/yocto/sstate" % HOME, built["bb"])

    def test_typed_elsewhere_a_build_goes_to_the_first_builder_and_a_bench_always_does(self):
        w = world(here="desk", confs=self.CONFS)
        w.workspace("x", on="bb")
        self.assertEqual(w.wk("build", "x", "wpe-release", "--on", "pi").calls[0], "[lin] wk build x wpe-release --on pi")
        w = world(here="bb", confs=self.CONFS)
        w.workspace("x", on="bb")
        self.assertEqual(w.wk("bench", "x", "js3", "--on", "pi").calls[0], "[lin] wk bench x js3 --on pi")

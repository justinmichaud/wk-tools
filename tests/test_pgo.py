"""A profile-guided build (wk.bench.pgo, PLAN.md K20): `wk build <ws> <pgo preset>` queued as a task that re-enters wk,
and in the task the three phases' upstream commands against the fake world, the collection gated by the guards and by
the profile read back."""

import unittest

from tests.provision import CLAMSHELL, LID, mac, provisioned, server
from tests.test_bench import HEAD, TASK
from tests.world import World
from wk import webkit
from wk.bench import pgo
from wk.core.machine import Result
from wk.core.vars import VARS

SRC, OUT = "/home/u/wk/ws/x/src", "/home/u/wk/ws/x/build"
JS3 = "/home/u/wk/cache/jetstream3-" + VARS["wk_jetstream3"]["commit"]
SP3 = "/home/u/wk/cache/speedometer3-" + VARS["wk_speedometer3"]["commit"]
PROBE = "cores 10\ntotal_bytes 34359738368\n"
PROFILE = "Tools/Scripts/pgo-profile"


def summary(functions, top=90):
    return "Instrumentation level: IR  entry_first = 0\nTotal functions: %d\nMaximum function count: %d\nTotal count: 7983\n" % (functions, top)


class Pgo(unittest.TestCase):
    here = "mac"

    def setUp(self):
        self.w = World(here=self.here)
        self.m = self.w.machines[self.here]
        server(self.m)
        provisioned(self.m)
        if self.here == "mac":
            mac(self.m)
        self.w.workspace("x", on=self.here)
        self.m.on(("git", "-C", SRC, "rev-parse", "HEAD"), HEAD + "\n")
        self.ran, self.functions, self.smoke = [], 1500, "1\n"

        def step(call):
            argv = list(call.argv)
            if argv[:2] == ["sh", "-c"] and len(argv) > 3 and "exec" in argv[2]:
                cwd, out, cmd = None, argv[3], argv[4:]
            elif argv[3:5] == ["sh", "-c"] and len(argv) > 6 and "exec" in argv[5]:
                cwd, out, cmd = argv[2], argv[6], argv[7:]
            else:
                return PROBE
            self.ran.append((cwd, cmd))
            said = self.answer(cwd, cmd)
            rc, text = said if isinstance(said, tuple) else (0, said)
            self.m.files[out] = text
            return Result(rc)
        self.m.on(("fake-exec",), step)
        self.m.on(("sh", "-c"), step)

    def answer(self, cwd, cmd):
        if cmd[-2:] == ["-e", "1"]:
            return self.smoke
        if cmd[:3] == ["sh", "-c", webkit.RECORD]:
            # A build: its products and its record, as the real one leaves them.
            built, preset = cmd[3], cmd[4]
            where = built.rsplit("/", 1)[0]
            for path in (where + "/jsc", where + "/bin/jsc", where + "/Release/MiniBrowser.app"):
                self.m.files[path] = ""
            self.m.files[built] = "%s %s\n" % (HEAD, preset)
        if cmd[:3] == ["sh", "-c", pgo.SHOW]:
            return summary(self.functions)
        if "run-benchmark" in cmd[0]:
            self.m.files[cmd[-1]] = "{}\n"
        return "done\n"

    def build(self, preset):
        # As in the task itself: its own label runs in the build group while it re-enters wk (moose, 2026-12-05: the first
        # live task ended at once on "x is already building").
        self.w.tasks(self.here).add(["wk"], "x:build:" + preset, group="build")
        return self.w.wk("build", "x", preset, env=TASK)

    def commands(self):
        return [(cwd, " ".join(cmd)) for cwd, cmd in self.ran]

    def outputs(self):
        return self.m.files[pgo.root(webkit.resolve(self.preset, self.kind), OUT) + "/summary.txt"]


class TestAJscBuild(Pgo):
    preset, kind = "jsc-release-pgo", "mac"

    def test_it_is_queued_as_a_task_that_re_enters_wk_and_bench_measures_it_by_default(self):
        self.m.on(("fake-exec",), PROBE)
        r = self.w.wk("--dry-run", "build", "x", "jsc-release-pgo")
        self.assertEqual((r.code, r.plan), (0, ["[mac] task add x:build:jsc-release-pgo: /home/u/wk/bin/wk build x jsc-release-pgo"]), r.err)
        self.assertIn("  jsc-release-pgo", self.w.wk("build", "--help").out)
        self.m.files[OUT + "/cmake-mac/Release-pgo/jsc"] = ""
        self.m.files[OUT + "/cmake-mac/Release-pgo/wk-built"] = "%s jsc-release-pgo\n" % HEAD
        r = self.w.wk("--dry-run", "bench", "x", "js3")
        self.assertEqual(r.plan, ["[mac] task add x:bench:js3: /home/u/wk/bin/wk bench x js3 --preset jsc-release-pgo --rounds 5"])

    def test_the_three_phases_are_the_instrumented_build_one_jetstream_leg_merged_and_read_back_and_the_measured_build(self):
        r = self.build("jsc-release-pgo")
        self.assertEqual(r.code, 0, r.out + r.err)
        gen, raw = OUT + "/cmake-mac/Release-gen", OUT + "/cmake-mac/Release.pgo/jetstream3/raw"
        ran = self.commands()
        self.assertEqual([c[0] for c in ran], [SRC, None, JS3, SRC, SRC, SRC, SRC])
        self.assertTrue(ran[6][1].endswith("%s/cmake-mac/Release-pgo/jsc --validateOptions=1 -e 1" % OUT), ran[6][1])
        self.assertIn("-DENABLE_LLVM_PROFILE_GENERATION=ON", ran[0][1])
        self.assertIn("%s/wk-built jsc-release-pgo-gen" % gen, ran[0][1])
        self.assertEqual(ran[1][1], 'sh -c mkdir -p "$0" ' + raw)
        self.assertEqual(ran[2][1][:len("env LLVM_PROFILE_FILE=")], "env LLVM_PROFILE_FILE=")
        self.assertIn("%s/JavaScriptCore_%%m_pid%%p.profraw env DYLD_FRAMEWORK_PATH=%s %s/jsc" % (raw, gen, gen), ran[2][1])
        self.assertTrue(ran[2][1].endswith(" cli.js"))
        self.assertEqual(ran[3][1], "sh -c %s %s/JavaScriptCore.profdata %s" % (pgo.MERGE, raw, raw))
        self.assertEqual(ran[4][1], "sh -c %s %s/JavaScriptCore.profdata" % (pgo.SHOW, raw))
        self.assertIn("-DUSE_PGO_PROFILE=ON -DPGO_PROFILE_PATH=%s/JavaScriptCore.profdata %s -DLTO_MODE=full" % (raw, pgo.SWIFT_OFF), ran[5][1])
        self.assertNotIn("-fuse-ld=lld", ran[5][1])
        self.assertIn("%s/cmake-mac/Release-pgo/wk-built jsc-release-pgo" % OUT, ran[5][1])
        self.assertIn("profile JavaScriptCore: 1500 functions counted, the top count 90\n", r.out)
        self.assertEqual(self.outputs().splitlines()[1:], ["built: %s/cmake-mac/Release-pgo" % OUT, "directory: %s/cmake-mac/Release.pgo" % OUT])

    def test_a_measured_jsc_that_crashes_is_not_built(self):
        self.smoke = (139, "Segmentation fault\n")
        r = self.build("jsc-release-pgo")
        self.assertEqual(r.code, 1)
        self.assertEqual(self.outputs().splitlines()[1].split(";")[0], "NOT BUILT: the measured jsc crashes: env exited 139")

    def test_a_thin_profile_stops_it_not_built_before_the_measured_build(self):
        self.functions = 300
        r = self.build("jsc-release-pgo")
        self.assertEqual(r.code, 1)
        self.assertEqual(len(self.ran), 5)
        self.assertEqual(self.outputs().splitlines()[1], "NOT BUILT: JavaScriptCore: 300 functions counted (more than 1000 wanted), the top count 90")

    def test_a_bad_guard_stops_the_collection_not_built_after_the_instrumented_build(self):
        self.m.on(LID, CLAMSHELL % "Yes")
        r = self.build("jsc-release-pgo")
        self.assertEqual(r.code, 1)
        self.assertEqual(len(self.ran), 1)
        self.assertEqual(self.outputs().splitlines()[1], "NOT BUILT: the collection needs the machine as a benchmark does, and lid: closed: a benchmark run is void")
        self.assertIn("sets the display: kept\n", r.out)


class TestAMacBuild(Pgo):
    preset, kind = "mac-release-pgo", "mac"

    def test_the_collection_is_the_three_plans_in_minibrowser_of_the_pinned_payloads_combined_and_compressed(self):
        r = self.build("mac-release-pgo")
        self.assertEqual(r.code, 0, r.out + r.err)
        gen, base = OUT + "/Release-gen/Release", OUT + "/Release.pgo"
        ran = self.commands()
        self.assertIn("ENABLE_LLVM_PROFILE_GENERATION=YES", ran[0][1])
        self.assertIn("WEBKIT_OUTPUTDIR=%s/Release-gen" % OUT, ran[0][1])
        legs = [c for c in ran if "run-benchmark" in c[1]]
        self.assertEqual([c[0] for c in legs], [SRC] * 3)
        self.assertEqual(legs[0][1], "Tools/Scripts/run-benchmark --plan speedometer3 --browser minibrowser --platform osx --build-directory %s --timeout 7200 "
                                     "--local-copy %s --diagnose-directory %s/speedometer3/diagnose --output-file %s/speedometer3/result.json" % (gen, SP3, base, base))
        self.assertIn("--plan jetstream3 ", legs[1][1])
        self.assertIn("--local-copy " + JS3, legs[1][1])
        self.assertIn("--plan motionmark ", legs[2][1])
        self.assertNotIn("--local-copy", legs[2][1])
        self.assertEqual(ran[1][1], 'sh -c rm -rf "$0" && mkdir -p "$0" ' + pgo.MAC_PROFILES)
        self.assertEqual(ran[3][1], 'sh -c rm -rf "$1" && mv "$0" "$1" %s %s/speedometer3/raw' % (pgo.MAC_PROFILES, base))
        self.assertEqual(ran[4][1], "%s merge %s/speedometer3/raw" % (PROFILE, base))
        self.assertIn((SRC, "%s combine --speedometer3 %s/speedometer3/raw --jetstream3 %s/jetstream3/raw --motionmark %s/motionmark/raw --output %s/combined"
                       % (PROFILE, base, base, base, base)), ran)
        self.assertIn((SRC, "%s compress --input %s/combined --output %s/compressed/arm64" % (PROFILE, base, base)), ran)
        self.assertEqual([c[1] for c in ran if c[1].startswith("sh -c " + pgo.SHOW)], ["sh -c %s %s/combined/%s.profdata" % (pgo.SHOW, base, f) for f in ("JavaScriptCore", "WebCore", "WebKit")])
        self.assertIn("--release --lto-mode=full WK_ENABLE_CLANG_PGO_USE=YES WK_COMPRESSED_OPTIMIZATION_PROFILE_FOLDER=%s/compressed -jobs" % base, ran[-1][1])
        self.assertIn("WEBKIT_OUTPUTDIR=%s/Release-pgo " % OUT, ran[-1][1])
        self.assertEqual(self.outputs().splitlines()[1], "built: %s/Release-pgo/Release" % OUT)


class TestAJscBuildOnLinux(Pgo):
    here, preset, kind = "lin", "jsc-release-pgo", "linux"

    def test_the_instrumented_and_measured_builds_are_build_webkit_in_the_container_and_the_leg_runs_its_jsc(self):
        r = self.build("jsc-release-pgo")
        self.assertEqual(r.code, 0, r.out + r.err)
        ran = self.commands()
        self.assertIn("WEBKIT_OUTPUTDIR=%s/JSCOnly/Release-gen" % OUT, ran[0][1])
        self.assertIn("-DENABLE_LLVM_PROFILE_GENERATION=ON " + pgo.SWIFT_OFF, ran[0][1])
        self.assertIn("-DUSE_PGO_PROFILE=ON -DPGO_PROFILE_PATH=%s/JSCOnly/Release.pgo/jetstream3/raw/JavaScriptCore.profdata %s" % (OUT, pgo.SWIFT_OFF), ran[5][1])
        self.assertIn("-DLTO_MODE=full " + pgo.LINK, ran[5][1])     # N19: full LTO, lld and eager binding (preserve_most under LTO)
        self.assertIn('-DCMAKE_EXE_LINKER_FLAGS="-fuse-ld=lld -Wl,-z,now"', ran[5][1])
        self.assertIn('exec "$0/bin/jsc" "$@" %s/JSCOnly/Release-gen --validateOptions=1 cli.js' % OUT, ran[2][1])
        self.assertIn("WEBKIT_OUTPUTDIR=%s/JSCOnly/Release-pgo" % OUT, ran[5][1])

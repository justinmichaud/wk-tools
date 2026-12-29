"""A profile-guided build (wk.bench.pgo, PLAN.md K20): `wk build <ws> <pgo preset>` queued as a task that re-enters wk,
and in the task the three phases' upstream commands against the fake world, the collection gated by the guards and by
the profile read back."""

import dataclasses
import os
import subprocess
import sys
import tempfile
import unittest

from tests.provision import CLAMSHELL, LID, THERMAL, mac, provisioned, server
from tests.test_bench import HEAD, TASK
from tests.pueue import added, world
from tests.world import World
from wk import webkit
from wk.bench import run, guards, pgo, suites
from wk.core.machine import Result
from wk.core.vars import VARS

SRC, OUT = "/home/u/wk/ws/x/src", "/home/u/wk/ws/x/build"
JS3 = "/home/u/wk/cache/jetstream3-" + VARS["wk_jetstream3"]["commit"]
SP3 = "/home/u/wk/cache/speedometer3-" + VARS["wk_speedometer3"]["commit"]
PROBE = "cores 10\ntotal_bytes 34359738368\n"
PROFILE_SHA = "5a" * 32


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
            if argv[:2] == ["sh", "-c"] and len(argv) > 3 and argv[2] == run.STEP:
                cwd, out, cmd = None, argv[3], argv[4:]
            elif argv[3:5] == ["sh", "-c"] and len(argv) > 6 and argv[5] == run.STEP:
                cwd, out, cmd = argv[2], argv[6], argv[7:]
            else:
                return PROBE
            self.ran.append((cwd, cmd))
            said = self.answer(cwd, cmd)
            rc, text = said if isinstance(said, tuple) else (0, said)
            self.m.files[out] = text
            return Result(rc, text)     # through tee: to the file, and streamed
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
            self.m.files[built] = "%s %s %s %s\n" % (HEAD, preset, cmd[5], cmd[7])
        if cmd[:3] == ["sh", "-c", pgo.SHOW]:
            return summary(self.functions)
        if "run-benchmark" in cmd[0]:
            self.m.files[cmd[-1]] = "{}\n"
        if cmd[:4] == ["python3", "-I", "-c", pgo.SHA]:
            return "".join("%s  %s\n" % (PROFILE_SHA, path) for path in cmd[4:])
        return "done\n"

    def build(self, preset):
        """The three tasks in turn, each re-entering wk as its task does: its own label runs in the build group while it
        does (moose, 2026-12-05: the first live task ended at once on "x is already building"), and it ends before the next
        starts. Their outputs one after the other; the first that fails ends it."""
        tasks, out, effects = self.w.tasks(self.here), "", []
        for phase in pgo.PHASES:
            id = tasks.add(["wk"], "x:build:%s:%s" % (preset, phase), group="build")
            r = self.w.wk("build", "x", preset, env=TASK)
            tasks.finish(id, r.code)
            out, effects = out + r.out, effects + r.effects
            if r.code:
                break
        return dataclasses.replace(r, out=out, effects=effects)

    def commands(self):
        return [(cwd, " ".join(cmd)) for cwd, cmd in self.ran]

    def outputs(self):
        return self.m.files[pgo.root(webkit.resolve(self.preset, self.kind), OUT) + "/summary.txt"]


class TestAJscBuild(Pgo):
    preset, kind = "jsc-release-pgo", "mac"

    def test_it_is_queued_as_a_task_that_re_enters_wk_and_bench_measures_it_by_default(self):
        self.m.on(("fake-exec",), PROBE)
        r = self.w.wk("--dry-run", "build", "x", "jsc-release-pgo")
        self.assertEqual((r.code, r.plan), (0, ["[mac] write /home/u/wk/ws/x/src/update-compile-commands-symlink.conf"]     # upstream's clangd setup's conf, before the queue
                                            + ["[mac] task add x:build:jsc-release-pgo:%s: /home/u/wk/bin/wk build x jsc-release-pgo" % phase
                                               for phase in pgo.PHASES]), r.err)
        self.assertIn("  jsc-release-pgo", self.w.wk("build", "--help").out)
        self.m.files[OUT + "/cmake-mac/Release-pgo/jsc"] = ""
        self.m.files[OUT + "/cmake-mac/Release-pgo/wk-built"] = "%s jsc-release-pgo %s\n" % (HEAD, webkit.patches(webkit.resolve("jsc-release-pgo", "linux")))
        r = self.w.wk("--dry-run", "bench", "x", "js3")
        self.assertEqual(r.plan, ["[mac] task add x:bench:js3: /home/u/wk/bin/wk bench x js3 --preset jsc-release-pgo --rounds 6"])

    def test_built_already_of_this_commit_with_its_profile_it_queues_nothing_and_a_phase_that_failed_queues_the_chain(self):
        self.m.on(("fake-exec",), PROBE)
        self.m.on(("git", "-C", OUT[:-len("/build")] + "/src", "rev-parse", "HEAD"), HEAD + "\n")
        done = pgo.Build(self.w.inv("mac", {}, None, None), self.w.workspace("x", on="mac"), webkit.resolve("jsc-release-pgo", "mac")).done()
        self.m.files[OUT + "/cmake-mac/Release-pgo/wk-built"] = "%s jsc-release-pgo %s %s\nprofile default.profdata:abc\n" % (HEAD, webkit.configuration(done, "/home/u/wk", OUT), webkit.patches(webkit.resolve("jsc-release-pgo", "linux")))
        r = self.w.wk("--dry-run", "build", "x", "jsc-release-pgo")
        self.assertEqual((r.code, r.plan), (0, ["[mac] write /home/u/wk/ws/x/src/update-compile-commands-symlink.conf"]))     # the conf alone; nothing queued
        # A record from before configurations were written, or of other flags (TOOLING-ISSUES.md 22): the chain.
        self.m.files[OUT + "/cmake-mac/Release-pgo/wk-built"] = "%s jsc-release-pgo %s\nprofile default.profdata:abc\n" % (HEAD, webkit.patches(webkit.resolve("jsc-release-pgo", "linux")))
        self.assertEqual(len(self.w.wk("--dry-run", "build", "x", "jsc-release-pgo").plan), 4)
        self.m.files[OUT + "/cmake-mac/Release-pgo/wk-built"] = "%s jsc-release-pgo %s %s\nprofile default.profdata:abc\n" % (HEAD, "0" * 12, webkit.patches(webkit.resolve("jsc-release-pgo", "linux")))
        self.assertEqual(len(self.w.wk("--dry-run", "build", "x", "jsc-release-pgo").plan), 4)
        self.assertIn("==> x: jsc-release-pgo is built already, of %s with its profile (%s/cmake-mac/Release-pgo): nothing queued\n" % (HEAD[:12], OUT), r.err)
        # No profile line: the use phase did not end, so the chain runs again from gen.
        self.m.files[OUT + "/cmake-mac/Release-pgo/wk-built"] = "%s jsc-release-pgo %s\n" % (HEAD, webkit.patches(webkit.resolve("jsc-release-pgo", "linux")))
        self.assertEqual(len(self.w.wk("--dry-run", "build", "x", "jsc-release-pgo").plan), 4)
        # Another commit: the chain.
        self.m.files[OUT + "/cmake-mac/Release-pgo/wk-built"] = "%s jsc-release-pgo %s\nprofile default.profdata:abc\n" % ("0" * 40, webkit.patches(webkit.resolve("jsc-release-pgo", "linux")))
        self.assertEqual(len(self.w.wk("--dry-run", "build", "x", "jsc-release-pgo").plan), 4)

    def test_typed_again_the_chain_resumes_where_the_record_stands_at_the_collection_or_the_measured_build(self):
        self.m.on(("fake-exec",), PROBE)
        gen, base = OUT + "/cmake-mac/Release-gen", OUT + "/cmake-mac/Release.pgo"
        config = webkit.configuration(pgo.instrumented(webkit.resolve("jsc-release-pgo", "mac"), "mac"), "/home/u/wk", OUT)
        # Instrumented products recorded with other flags, or before configurations were written: the whole chain
        # (moose, 2026-12-16, TOOLING-ISSUES.md 22: the cross build's flags fixed, the uninstrumented gen products still "current").
        for stale in ("%s jsc-release-pgo-gen %s\n", "%s jsc-release-pgo-gen 000000000000 %s\n"):
            self.m.files[gen + "/wk-built"] = stale % (HEAD, webkit.patches(webkit.resolve("jsc-release-pgo", "linux")))
            self.assertEqual(len(self.w.wk("--dry-run", "build", "x", "jsc-release-pgo").plan), 4)
        record = "%s jsc-release-pgo-gen %s %s\n" % (HEAD, config, webkit.patches(webkit.resolve("jsc-release-pgo", "linux")))
        self.m.files[gen + "/wk-built"] = record
        r = self.w.wk("--dry-run", "build", "x", "jsc-release-pgo")
        self.assertEqual([line.split(": ")[0].split()[-1] for line in r.plan if " task add " in line],
                         ["x:build:jsc-release-pgo:collect", "x:build:jsc-release-pgo:use"])
        self.assertIn("==> a profile-guided build whose instrumented products stand of this commit: it resumes at collect", r.err)
        self.m.files[base + "/profile.sha256"] = "abc  %s/default.profdata\n" % base
        self.m.files[base + "/collected"] = record
        r = self.w.wk("--dry-run", "build", "x", "jsc-release-pgo")
        self.assertEqual([line.split(": ")[0].split()[-1] for line in r.plan if " task add " in line], ["x:build:jsc-release-pgo:use"])
        # The profile of other instrumented products (another commit's): the collection again.
        self.m.files[base + "/collected"] = "other\n"
        self.assertEqual(len(self.w.wk("--dry-run", "build", "x", "jsc-release-pgo").plan), 3)
        # Instrumented products of another commit: the whole chain.
        self.m.files[gen + "/wk-built"] = "%s jsc-release-pgo-gen %s\n" % ("0" * 40, webkit.patches(webkit.resolve("jsc-release-pgo", "linux")))
        self.assertEqual(len(self.w.wk("--dry-run", "build", "x", "jsc-release-pgo").plan), 4)

    def test_the_three_phases_are_the_instrumented_build_one_jetstream_leg_merged_and_read_back_and_the_measured_build(self):
        r = self.build("jsc-release-pgo")
        self.assertEqual(r.code, 0, r.out + r.err)
        gen, raw = OUT + "/cmake-mac/Release-gen", OUT + "/cmake-mac/Release.pgo/jetstream3/raw"
        ran = self.commands()
        self.assertEqual([c[0] for c in ran], [SRC, None, JS3, SRC, SRC, None, SRC, SRC])
        self.assertEqual(ran[5][1], "python3 -I -c %s %s/JavaScriptCore.profdata" % (pgo.SHA, raw))
        del ran[5]
        self.assertTrue(ran[6][1].endswith("%s/cmake-mac/Release-pgo/jsc --validateOptions=1 -e 1" % OUT), ran[6][1])
        self.assertIn("-DENABLE_LLVM_PROFILE_GENERATION=ON", ran[0][1])
        self.assertIn("%s/wk-built jsc-release-pgo-gen" % gen, ran[0][1])
        self.assertEqual(ran[1][1], 'sh -c mkdir -p "$0" ' + raw)
        self.assertEqual(ran[2][1][:len("env LLVM_PROFILE_FILE=")], "env LLVM_PROFILE_FILE=")
        self.assertIn("%s/JavaScriptCore_%%m_pid%%p.profraw env DYLD_FRAMEWORK_PATH=%s %s/jsc" % (raw, gen, gen), ran[2][1])
        self.assertTrue(ran[2][1].endswith(" cli.js"))
        self.assertEqual(ran[3][1], "sh -c %s %s/JavaScriptCore.profdata %s" % (pgo.MERGE, raw, raw))
        self.assertEqual(ran[4][1], "sh -c %s %s/JavaScriptCore.profdata" % (pgo.SHOW, raw))
        self.assertIn("-DUSE_PGO_PROFILE=ON -DPGO_PROFILE_PATH=%s/JavaScriptCore.profdata -DLTO_MODE=full" % raw, ran[5][1])
        # Each build applies wk's patches first (the Swift one, N24), and turns no Swift feature off.
        for build in (ran[0][1], ran[5][1]):
            self.assertIn(" %s %s " % (webkit.PATCHES, webkit.patches(webkit.resolve("jsc-release-pgo", "linux"))), build)
            self.assertNotIn("SWIFT", build)
        self.assertNotIn("-fuse-ld=lld", ran[5][1])
        self.assertIn("%s/cmake-mac/Release-pgo/wk-built jsc-release-pgo" % OUT, ran[5][1])
        self.assertIn("profile JavaScriptCore: 1500 functions counted, the top count 90\n", r.out)
        self.assertEqual(self.outputs().splitlines()[1:], ["built: %s/cmake-mac/Release-pgo, profile JavaScriptCore.profdata:%s" % (OUT, PROFILE_SHA),
                                                           "removed: %s/cmake-mac/Release-gen, the instrumented tree, which the measured build no longer needs" % OUT,
                                                           "directory: %s/cmake-mac/Release.pgo" % OUT])
        # The instrumented tree is gone with the measured build made (tolken, 2026-12-10: 32 to 34 GB per arm, kept forever).
        self.assertIn("[mac] remove %s/cmake-mac/Release-gen" % OUT, r.effects)
        self.assertFalse([p for p in self.m.files if p.startswith(OUT + "/cmake-mac/Release-gen/")])
        # The measured build's record ends with its profile's sha256, which the collection kept.
        self.assertEqual(self.m.files[OUT + "/cmake-mac/Release-pgo/wk-built"].splitlines()[-1], "profile JavaScriptCore.profdata:" + PROFILE_SHA)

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
        self.assertEqual(self.outputs().splitlines()[1], "NOT BUILT: the collection needs the machine as a benchmark does, and lid: closed, with no display attached: a benchmark run is void")
        self.assertIn("sets the display: kept\n", r.out)

    def test_the_collection_starts_as_a_bench_does_the_rest_after_its_build_waited_out_then_every_guard_read(self):
        # tolken, 2026-12-06 15:54: read at once after the instrumented build, "NOT BUILT: the collection needs the machine
        # as a benchmark does, and thermal: the pressure is Moderate"; the rest a benchmark waits for ends it.
        start = self.w.clock.now()
        self.m.on(tuple(guards.THERMAL), lambda call: THERMAL % ("Moderate" if self.w.clock.now() - start < VARS["wk_bench_rest"]["jsc"] else "Nominal"))
        r = self.build("jsc-release-pgo")
        self.assertEqual(r.code, 0, r.out)
        self.assertIn("sleeps 8 min for the rest: 0 min since x:build:jsc-release-pgo:gen ended, and a benchmark rests 8 min after a jsc build\n", r.out)
        self.assertGreaterEqual(self.w.clock.now() - start, VARS["wk_bench_rest"]["jsc"])
        self.assertLess(r.out.index("sleeps 8 min"), r.out.index("sets the display"))
        self.assertIn("profile JavaScriptCore: 1500 functions counted, the top count 90\n", r.out)

    def test_a_reading_the_rest_does_not_end_still_ends_the_collection_not_built(self):
        self.m.on(tuple(guards.THERMAL), THERMAL % "Moderate")
        r = self.build("jsc-release-pgo")
        self.assertEqual(r.code, 1)
        self.assertIn("sleeps 8 min for the rest", r.out)
        self.assertEqual(self.outputs().splitlines()[1], "NOT BUILT: the collection needs the machine as a benchmark does, and thermal: the pressure is Moderate")


class TestAMacBuild(Pgo):
    preset, kind = "mac-release-pgo", "mac"

    def test_the_collection_is_upstreams_collect_pgo_profiles_of_the_three_plans_in_minibrowser_of_the_pinned_payloads(self):
        r = self.build("mac-release-pgo")
        self.assertEqual(r.code, 0, r.out + r.err)
        gen, base = OUT + "/Release-gen/Release", OUT + "/Release.pgo"
        ran = self.commands()
        self.assertEqual(len(ran), 8, ran)     # the instrumented build, the clear, the collection, three profiles read back, their sha256, the measured build
        del ran[6]
        self.assertIn("ENABLE_LLVM_PROFILE_GENERATION=YES", ran[0][1])
        self.assertIn("WEBKIT_OUTPUTDIR=%s/Release-gen" % OUT, ran[0][1])
        self.assertEqual(ran[1], (None, 'sh -c rm -rf "$0" %s/profiles' % base))
        self.assertEqual(ran[2], (SRC, "Tools/Scripts/collect-pgo-profiles --run-benchmark-harness %s --benchmarks speedometer3 jetstream3 motionmark "
                                       "--output-directory %s/profiles --compressed-profile-sub-path compressed/arm64 "
                                       "--benchmark-custom-options speedometer3 timeout:7200 http-server-type:builtin local-copy:%s "
                                       "--benchmark-custom-options jetstream3 timeout:7200 http-server-type:builtin local-copy:%s "
                                       "--benchmark-custom-options motionmark timeout:7200 http-server-type:builtin "
                                       "--build-directory %s --browser minibrowser --platform osx" % (suites.HARNESS, base, SP3, JS3, gen)))
        self.assertEqual([c[1] for c in ran[3:6]], ["sh -c %s %s/profiles/output/%s.profdata" % (pgo.SHOW, base, f) for f in ("JavaScriptCore", "WebCore", "WebKit")])
        self.assertIn("--release --lto-mode=thin WK_ENABLE_CLANG_PGO_USE=YES WK_COMPRESSED_OPTIMIZATION_PROFILE_FOLDER=%s/profiles/compressed "
                      "ENABLE_USER_SCRIPT_SANDBOXING=NO -jobs" % base, ran[6][1])
        self.assertIn("WEBKIT_OUTPUTDIR=%s/Release-pgo " % OUT, ran[6][1])
        self.assertEqual(self.outputs().splitlines()[1], "built: %s/Release-pgo/Release, profile %s" % (
            OUT, " ".join("%s.profdata:%s" % (f, PROFILE_SHA) for f in ("JavaScriptCore", "WebCore", "WebKit"))))

    def test_the_harness_is_run_benchmark_from_the_checkout_and_says_so_elsewhere(self):
        self.assertTrue(os.path.isfile(suites.HARNESS) and suites.HARNESS.endswith("/lib/wk/bench/harness.py"), suites.HARNESS)
        with tempfile.TemporaryDirectory() as empty:
            r = subprocess.run([sys.executable, "-I", suites.HARNESS, "--plan", "speedometer3"], cwd=empty, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stderr), (1, "harness: not run from a WebKit checkout, there is no Tools/Scripts/run-benchmark under %s\n" % empty))


    def stale(self, products, record):
        """A products directory an earlier attempt left: an object of its, and `record` as its wk-built (None: none)."""
        self.m.files[products + "/JavaScriptCore.build/Release/testLibJSCToolsHelper.build/Objects-normal/arm64/testLibJSCToolsHelper_lto.o"] = ""
        if record is not None:
            self.m.files[products + "/wk-built"] = record

    def test_products_without_a_complete_record_are_removed_before_their_phase_builds(self):
        # tolken, 2026-12-07 02:40: Release-pgo had served a full-LTO measured build, whose `<target>_lto.o` file the
        # thin-LTO link then took for a directory ("LLVM ERROR: Unexistent dir"); the use phase starts clean.
        gen, use = OUT + "/Release-gen", OUT + "/Release-pgo"
        self.stale(gen, None)
        self.stale(use, "%s mac-release-pgo %s\n" % ("0" * 40, webkit.patches(webkit.resolve("jsc-release-pgo", "linux"))))     # of another commit
        r = self.build("mac-release-pgo")
        self.assertEqual(r.code, 0, r.out + r.err)
        self.assertIn("removed %s: no complete record\n" % gen, r.out)
        self.assertIn("removed %s: no complete record\n" % use, r.out)
        removes = [e for e in r.effects if " remove " in e and "/Release.pgo" not in e]
        self.assertEqual(removes, ["[mac] remove " + gen, "[mac] remove " + use, "[mac] remove " + gen], r.effects)
        log = self.m.files[OUT + "/Release.pgo/log"]
        self.assertLess(log.index("removed %s" % gen), log.index("phase 2"))
        self.assertLess(log.index("phase 3"), log.index("removed %s" % use))
        self.assertFalse([p for p in self.m.files if p.endswith("_lto.o")])

    def test_products_whose_record_is_of_this_build_are_kept_for_the_incremental_build(self):
        gen = OUT + "/Release-gen"
        self.stale(gen, "%s mac-release-pgo-gen %s %s\n" % (HEAD, webkit.configuration(pgo.instrumented(webkit.resolve("mac-release-pgo", "mac"), "mac"), "/home/u/wk", OUT),
                                                        webkit.patches(webkit.resolve("jsc-release-pgo", "linux"))))
        r = self.build("mac-release-pgo")
        self.assertEqual(r.code, 0, r.out + r.err)
        self.assertNotIn("no complete record", r.out)
        self.assertEqual([e for e in r.effects if e.endswith(" remove " + gen)], ["[mac] remove " + gen], "once, at the measured build's end")
        log = self.m.files[OUT + "/Release.pgo/log"]
        self.assertLess(log.index("phase 3"), log.index("removed: " + gen), "kept through the instrumented build, for its incremental build")


class TestAJscBuildOnLinux(Pgo):
    here, preset, kind = "lin", "jsc-release-pgo", "linux"

    def test_the_instrumented_and_measured_builds_are_build_webkit_in_the_container_and_the_leg_runs_its_jsc(self):
        r = self.build("jsc-release-pgo")
        self.assertEqual(r.code, 0, r.out + r.err)
        ran = self.commands()
        del ran[5]      # the profile's sha256
        self.assertIn("WEBKIT_OUTPUTDIR=%s/JSCOnly/Release-gen" % OUT, ran[0][1])
        self.assertIn("-DENABLE_LLVM_PROFILE_GENERATION=ON", ran[0][1])
        self.assertIn("-DUSE_PGO_PROFILE=ON -DPGO_PROFILE_PATH=%s/JSCOnly/Release.pgo/jetstream3/raw/JavaScriptCore.profdata" % OUT, ran[5][1])
        self.assertNotIn("SWIFT", ran[0][1] + ran[5][1])
        self.assertIn("-DLTO_MODE=full " + pgo.LINK, ran[5][1])     # N19: full LTO, lld and eager binding (preserve_most under LTO)
        self.assertIn('-DCMAKE_EXE_LINKER_FLAGS="-fuse-ld=lld -Wl,-z,now"', ran[5][1])
        self.assertIn('exec "$0/bin/jsc" "$@" %s/JSCOnly/Release-gen --validateOptions=1 cli.js' % OUT, ran[2][1])
        self.assertIn("WEBKIT_OUTPUTDIR=%s/JSCOnly/Release-pgo" % OUT, ran[5][1])


class TheThreeTasks(unittest.TestCase):
    """A PGO build is three tasks, each `--after` the one before, in the build group on the Mac and on moose (the person,
    2026-12-06, Q16): queued, listed, killed and followed through the real pueue client."""

    def queued(self, here, preset):
        w = world(here=here)
        w.workspace("x", on=here)
        r = w.wk("build", "x", preset, "--detach")
        self.assertEqual(r.code, 0, r.err)
        return w, r

    def test_on_the_mac_and_on_moose_each_task_reenters_wk_after_the_one_before_in_the_build_group(self):
        for here, preset in (("mac", "jsc-release-pgo"), ("mac", "mac-release-pgo"), ("lin", "jsc-release-pgo")):
            w, r = self.queued(here, preset)
            labels = ["x:build:%s:%s" % (preset, phase) for phase in pgo.PHASES]
            self.assertIn("==> a profile-guided build, three tasks each after the one before: %s\n" % ", ".join(labels), r.err)
            self.assertEqual([(t["label"], t["group"], t["dependencies"], list(t["status"])) for t in w.pueue[here].tasks.values()],
                             [(labels[0], "build", [], ["Running"]), (labels[1], "build", [0], ["Queued"]), (labels[2], "build", [1], ["Queued"])])
            self.assertEqual(added(w, here), [["/home/u/wk/bin/wk", "build", "x", preset]] * 3)
            adds = [c.argv for c in w.machines[here].calls if c.argv[3:4] == ("add",)]
            self.assertEqual([a[a.index("--working-directory") + 2:a.index("--")] for a in adds], [(), ("--after", "0"), ("--after", "1")])
            self.assertEqual([line.split()[:2] for line in w.wk("status", "x").out.splitlines()],
                             [[labels[0], "running"], [labels[1], "queued"], [labels[2], "queued"]])

    def test_a_checkout_before_upstreams_cmake_pgo_is_refused_naming_the_plain_preset(self):
        # The person, 2026-12-06: "Do not apply pgo to 2.46, only to 2.52 onward".
        for here, preset, plain in (("lin", "jsc-release-pgo", "jsc-release"), ("mac", "mac-release-pgo", "mac-release")):
            w = world(here=here)
            w.workspace("x", on=here)
            w.machines[here].on(("fake-exec", "x", SRC, "git", "merge-base", "--is-ancestor", webkit.PGO_SINCE, "HEAD"), Result(1, ""))
            r = w.wk("build", "x", preset, "--detach")
            self.assertEqual((r.code, r.err), (1, "error: x is at a commit before upstream's CMake PGO (94556bd2): profile-guided builds are "
                                                  "for 2.52 onward (the person, 2026-12-06); `wk build x %s` builds it plain\n" % plain))
            self.assertEqual(w.pueue[here].tasks, {})

    def test_the_same_build_again_is_refused_and_kill_ends_all_three(self):
        w, _ = self.queued("lin", "jsc-release-pgo")
        r = w.wk("build", "x", "jsc-release-pgo")
        self.assertEqual((r.code, r.err.splitlines()[0]), (2, "error: x is already building (x:build:jsc-release-pgo)"))
        r = w.wk("build", "x", "--kill")
        self.assertEqual((r.code, r.err), (0, "==> killed x:build:jsc-release-pgo:gen, x:build:jsc-release-pgo:collect, x:build:jsc-release-pgo:use\n"))
        self.assertEqual([e.split(" -- ")[0].rsplit(" ", 3)[-3:] for e in r.effects], [["remove", "1", "2"], ["--signal", "sigterm", "0"]])     # SIGTERM: wk ends its children's sessions on it, pueue's SIGKILL runs no handler
        self.assertEqual([(t["label"], t["status"]["Done"]["result"]) for t in w.pueue["lin"].tasks.values()], [("x:build:jsc-release-pgo:gen", "Killed")])

    def test_followed_each_in_turn_and_the_first_that_fails_ends_it_the_rest_failed_by_pueue(self):
        w = world(here="mac")
        w.workspace("x", on="mac")
        for rc, log in ((0, "gen\n"), (0, "collect\n"), (0, "use\n")):
            w.pueue["mac"].ending(rc, log)
        r = w.wk("build", "x", "jsc-release-pgo")
        self.assertEqual((r.code, r.out), (0, "gen\ncollect\nuse\n"), r.err)
        self.assertEqual(r.err.splitlines()[-1], "==> x:build:jsc-release-pgo:gen, x:build:jsc-release-pgo:collect, x:build:jsc-release-pgo:use finished")
        w = world(here="mac")
        w.workspace("x", on="mac")
        w.pueue["mac"].ending(1, "NOT BUILT: a thin profile\n")
        r = w.wk("build", "x", "jsc-release-pgo")
        self.assertEqual(r.code, 1)
        self.assertIn("error: x:build:jsc-release-pgo:gen failed (exit 1)", r.err)
        self.assertEqual([t["status"]["Done"]["result"] for t in w.pueue["mac"].tasks.values()], [{"Failed": 1}, "DependencyFailed", "DependencyFailed"])
        self.assertEqual(w.wk("status", "x").code, 1)

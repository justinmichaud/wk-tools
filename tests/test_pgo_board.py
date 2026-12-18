"""`wpe-release-pgo` for a 64-bit bench board (PLAN.md K21b-7): three tasks on the board's builder, the instrumented and
measured cross builds in the build group, the collection in the board's group with its legs on the board, merged by
the SDK's llvm-profdata through upstream's helper; a 32-bit board refuses it."""

import shlex
import unittest

from tests.world import booted_slot
from tests.pueue import added, world
from tests.test_bench_board import BOARDS, HEAD, OnABoard, remote
from wk import webkit
from wk.bench import guards, pgo, run, slot, suites
from wk.core.machine import LAN
from wk.core.vars import VARS
from wk.tasks import sizing

WS, OUT, SRC = "/home/u/wk/ws", "/home/u/wk/ws/x/build", "/home/u/wk/ws/x/src"
T = "rpi5-64bits-mesa"
GEN, USE, BASE = OUT + "/WPE/Release_%s-gen" % T, OUT + "/WPE/Release_%s-pgo" % T, OUT + "/WPE/Release_%s.pgo" % T
SHA = "5a" * 32
LINUX_PROBE = "cores 16\navailable_kb 67108864\n"


class TheCollectionOnItsImage(OnABoard):
    """The collection boots the workspace's image first where the board runs another (K21b-23)."""

    def test_collect_boots_the_slot_holding_its_workspaces_image(self):
        preset = webkit.resolve("image-rpi5-64", "linux")
        self.m.files[webkit.built(preset, WS + "/x/build")] = "c0ffee image-rpi5-64\nrpi5-64bits-mesa 2222\nwebkit-dev-ci-tools.wic.xz\n"
        self.b.files[guards.VERSION] = "rpi5-64bits-mesa 1111\n"
        holds, boots = {"a": "rpi5-64bits-mesa 1111", "b": "rpi5-64bits-mesa 2222"}, []
        self.b.on(tuple(run.wk_ab("version")), lambda call: holds[call.argv[-1]] + "\n")

        def boot(call):
            boots.append(booted_slot(call))
            self.b.down = True

            def up():
                self.b.down = False
                self.b.files[guards.VERSION] = holds[booted_slot(call)] + "\n"
            self.w.clock.after(30, up)
            return "booting\n"
        self.b.on(("systemctl", "reboot"), boot)
        self.answer = lambda cmd: ""        # the deploy, the syncs and the legs answer nothing: the boot is what is read
        self.w.tasks("lin").add(["wk"], "x:build:wpe-release-pgo:collect", group="rpi5")
        r = self.w.wk("build", "x", "wpe-release-pgo", "--on", "rpi5", env={"PUEUE_GROUP": "rpi5"})
        self.assertEqual(boots, ["b"], r.out)
        self.assertIn("boots slot b of rpi5 once (rpi5-64bits-mesa 2222; it runs rpi5-64bits-mesa 1111 in slot ?)\n", r.out)


class TheTasks(unittest.TestCase):
    def test_built_already_and_deployed_as_its_slot_it_queues_nothing(self):
        w = world(here="lin", confs=BOARDS)
        w.workspace("x", on="lin")
        lin, pi = w.machines["lin"], w.machines["rpi5"]
        lin.on(("git", "-C", "/home/u/wk/ws/x/src", "rev-parse", "HEAD"), HEAD + "\n")
        preset = webkit.cross(webkit.resolve("wpe-release-pgo", "linux"), w.confs["rpi5"])
        done = pgo.Build(w.inv("lin", {}, None, None), w.workspace("x", on="lin"), preset, w.confs["rpi5"]).done()
        built = "%s wpe-release-pgo %s %s\nrpi5-64bits-mesa 0123\nprofile merged.profdata:abc\n" % (HEAD, webkit.configuration(done, "/home/u/wk", "/home/u/wk/ws/x/build"), webkit.patches())
        lin.files[webkit.built(preset, "/home/u/wk/ws/x/build")] = built
        pi.files[slot.path("x", "wpe-release-pgo") + "/wk-built"] = built
        r = w.wk("build", "x", "wpe-release-pgo", "--on", "rpi5", "--detach")
        self.assertEqual((r.code, w.pueue["lin"].tasks), (0, {}), r.err)
        self.assertIn("is built already, of %s with its profile (%s on rpi5): nothing queued" % (HEAD[:12], slot.path("x", "wpe-release-pgo")), r.err)
        # The slot holds another build (or none): the chain, which deploys.
        pi.files[slot.path("x", "wpe-release-pgo") + "/wk-built"] = "other\n"
        w.wk("build", "x", "wpe-release-pgo", "--on", "rpi5", "--detach")
        self.assertEqual(len(w.pueue["lin"].tasks), 3)

    def test_typed_for_a_64_bit_board_it_is_three_tasks_gen_and_use_in_the_build_group_the_collection_in_the_boards(self):
        w = world(here="lin", confs=BOARDS)
        w.workspace("x", on="lin")
        r = w.wk("build", "x", "wpe-release-pgo", "--on", "rpi5", "--detach")
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual([(t["label"], t["group"], t["dependencies"]) for t in w.pueue["lin"].tasks.values()],
                         [("x:build:wpe-release-pgo:gen", "build", []), ("x:build:wpe-release-pgo:collect", "rpi5", [0]),
                          ("x:build:wpe-release-pgo:use", "build", [1])])
        build = ["/home/u/wk/bin/wk", "build", "x", "wpe-release-pgo", "--on", "rpi5"]
        self.assertEqual(added(w, "lin"), [build, ["timeout", "--foreground", "--kill-after=60", str(VARS["wk_board_task_wait"])] + build, build],
                         "the collection, on the board, bounded")
        r = w.wk("build", "x", "--kill", "--on", "rpi5")
        self.assertEqual(r.err, "==> killed x:build:wpe-release-pgo:gen, x:build:wpe-release-pgo:collect, x:build:wpe-release-pgo:use\n")

    def test_a_chain_is_queued_after_the_workspaces_image_build_and_flash_resumed_or_not(self):
        # moose, 2026-12-16 (TOOLING-ISSUES.md 18): a second `wk ab aa` found the gen products standing, resumed at collect,
        # and pueue ran the collection at once, before the image build and flash queued ahead of it had rebuilt the slot.
        for resumed in (False, True):
            w = world(here="lin", confs=BOARDS)
            w.workspace("x", on="lin")
            lin = w.machines["lin"]
            lin.on(("git", "-C", "/home/u/wk/ws/x/src", "rev-parse", "HEAD"), HEAD + "\n")
            gen = pgo.instrumented(webkit.cross(webkit.resolve("wpe-release-pgo", "linux"), w.confs["rpi5"]), "linux", w.confs["rpi5"])
            if resumed:
                lin.files[webkit.built(gen, "/home/u/wk/ws/x/build")] = "%s wpe-release-gen %s %s\nrpi5-64bits-mesa 0123\n" % (HEAD, webkit.configuration(gen, "/home/u/wk", "/home/u/wk/ws/x/build"), webkit.patches(gen))
            image = w.pueue["lin"].client.add(["wk"], "x:build:image-rpi5-64", group="build")
            flash = w.pueue["lin"].client.add(["wk"], "x:flash:rpi5", group="rpi5", after=[image])
            r = w.wk("build", "x", "wpe-release-pgo", "--on", "rpi5", "--detach")
            self.assertEqual(r.code, 0, r.err)
            self.assertIn("it resumes at collect" if resumed else "three tasks each after the one before", r.err)
            self.assertIn("==> queued after x:build:image-rpi5-64, x:flash:rpi5\n", r.err)
            chain = [(t["label"].rsplit(":", 1)[1], t["dependencies"]) for t in w.pueue["lin"].tasks.values() if "pgo" in t["label"]]
            self.assertEqual(chain, [("collect", [image, flash]), ("use", [2])] if resumed else [("gen", [image, flash]), ("collect", [2]), ("use", [3])])

    def test_a_32_bit_board_refuses_it_and_without_a_board_it_names_the_boards(self):
        w = world(here="lin", confs=BOARDS)
        w.workspace("x", on="lin")
        r = w.wk("build", "x", "wpe-release-pgo", "--on", "rpi3")
        self.assertEqual((r.code, r.err), (1, "error: wpe-release-pgo is for a 64-bit board, and rpi3 is armhf: profile-guided builds are for "
                                              "64-bit boards alone (the person, 2026-12-06: \"PGO is only needed for 64-bit\"); `--on rpi3` builds wpe-release\n"))
        r = w.wk("build", "x", "wpe-release-pgo")
        self.assertEqual((r.code, r.err), (1, "error: wpe-release-pgo is built for a 64-bit bench board, whose collection runs on the board: "
                                              "`wk build x wpe-release-pgo --on <board>` (the 64-bit boards: rpi5)\n"))
        self.assertEqual(w.pueue["lin"].tasks, {})

    def test_a_bench_measures_the_pgo_build_on_a_64_bit_board_and_the_plain_one_on_a_32_bit_one(self):
        w = world(here="lin", confs=BOARDS)
        for board, preset in (("rpi5", "wpe-release-pgo"), ("rpi3", "wpe-release")):
            self.assertEqual(suites.board_preset(w.confs[board]), preset)
        self.assertIn("wpe-release-pgo on a 64-bit board, wpe-release on a 32-bit one", w.wk("bench", "--help").out)


class InTheTasks(OnABoard):
    """Each task re-entered as pueue runs it: its own label running in its group."""

    def setUp(self):
        super().setUp()
        self.functions = 1500
        self.disk_full = False

    def step(self, call):
        argv = list(call.argv)
        if argv[0] == "fake-exec" and argv[3:] == sizing.PROBE:
            return LINUX_PROBE
        return super().step(call)

    def upstream(self, cmd):
        if cmd[:3] in (["sh", "-c", webkit.CROSS],):
            # A cross build: its record, as CROSS writes it.
            self.m.files[cmd[3]] = "%s %s %s %s\n%s 0123\n" % (HEAD, cmd[4], cmd[5], cmd[9], T)
            return "built\n"
        if cmd[:3] == ["sh", "-c", slot.PUSH]:
            if self.disk_full:
                return (2, "tar: lib/libWPEWebKit-2.0.so.1.12.0_dwo/0.dwo: Cannot write: No space left on device\n")
            # The deploy: the slot's wk-built is the products' own.
            self.b.files[remote(cmd)[1][-1] + "/wk-built"] = self.m.files[cmd[3] + "/wk-built"]
            return ""
        if cmd[:3] == ["sh", "-c", pgo.PULL]:
            return "14 .profraw files in %s\n" % cmd[3]
        if cmd[0] == "env" and "show" in cmd:
            return "Total functions: %d\nMaximum function count: 90\n" % self.functions
        if cmd[0] == "env":
            return "merged\n"
        if cmd[:4] == ["python3", "-I", "-c", pgo.SHA]:
            return "".join("%s  %s\n" % (SHA, p) for p in cmd[4:])
        if cmd[0] == "ssh" and remote(cmd)[1][:1] == ["cat"]:
            return '{"Speedometer-3": {}}\n'
        if cmd[0] in ("ssh", "rsync"):
            return "ok\n"
        raise AssertionError(cmd)

    def phase(self, phase, group="build"):
        tasks = self.w.tasks("lin")
        id = tasks.add(["wk"], "x:build:wpe-release-pgo:" + phase, group=group)
        r = self.w.wk("build", "x", "wpe-release-pgo", "--on", "rpi5", env={"PUEUE_GROUP": group})
        tasks.finish(id, r.code)
        return r

    def test_gen_is_the_instrumented_cross_build_into_its_own_products(self):
        r = self.phase("gen")
        self.assertEqual(r.code, 0, r.out)
        build, = self.ran
        self.assertEqual(build[:10], ["sh", "-c", webkit.CROSS, GEN + "/wk-built", "wpe-release-pgo-gen", webkit.configuration(pgo.instrumented(webkit.cross(webkit.resolve("wpe-release-pgo", "linux"), self.w.confs["rpi5"]), "linux", self.w.confs["rpi5"]), "/home/u/wk", OUT), T, webkit.YOCTO_EXTRAS, webkit.PATCHES, webkit.patches()])
        self.assertIn("WEBKIT_OUTPUTDIR=" + GEN, build)
        self.assertIn("--cross-target=" + T, build)
        self.assertTrue(build[-1].endswith(" -DENABLE_LLVM_PROFILE_GENERATION=ON"), build[-1])
        self.assertNotIn("-DUSE_PGO_PROFILE=ON", build[-1])
        self.assertIn("instrumented: %s; the collection follows (x:build:wpe-release-pgo:collect)" % GEN, self.m.files[BASE + "/summary.txt"])

    def collected(self):
        self.phase("gen")
        self.ran.clear()
        return self.phase("collect", "rpi5")

    def test_collect_deploys_the_gen_slot_runs_each_plan_on_the_board_pulls_merges_weighs_gates_and_keeps_the_sha(self):
        r = self.collected()
        self.assertEqual(r.code, 0, r.out)
        ssh = shlex.join(["ssh"] + LAN)
        gen_slot = slot.path("x", "wpe-release-pgo-gen")
        # The instrumented products deployed as their slot, then what the legs read synced, as a bench's ready.
        self.assertEqual(self.ran[0][:4], ["sh", "-c", slot.PUSH, GEN])
        self.assertEqual(remote(self.ran[0])[1], ["sh", "-c", slot.LAND, gen_slot])
        self.assertEqual([cmd[-1] for cmd in self.ran[1:4]], ["root@rpi5.local:/var/wk/tools/x/Tools/Scripts/"] + [
            "root@rpi5.local:/var/wk/payloads/%s-%s/" % (name, VARS["wk_" + name]["commit"]) for name in ("speedometer3", "jetstream3")])
        self.assertEqual(self.ran[1][:8], ["rsync", "-a", "--delete", "--mkpath", "--exclude=__pycache__", "--exclude=/libraries/autoinstalled/", "-e", ssh])
        helper = ["env"] + webkit.yocto_env("/home/u/wk", 1) + ["Tools/Scripts/cross-toolchain-helper", "--cross-target=" + T, "--cross-toolchain-run-cmd"]
        at = 4
        for plan, copy in (("speedometer3", "speedometer3"), ("jetstream3", "jetstream3"), ("motionmark", None)):
            clear, leg, read, counts, pull, merge = self.ran[at:at + 6]
            at += 6
            profiles = "/var/wk/pgo/" + plan
            self.assertEqual(remote(clear)[1], ["sh", "-c", 'rm -rf "$0" && mkdir -p "$0"', profiles])
            where, words = remote(leg)
            on = "/var/wk/bench/x/Release_%s.pgo/%s" % (T, plan)
            env = ["LD_LIBRARY_PATH=%s/lib" % gen_slot, "LLVM_PROFILE_FILE=%s/%%m_pid%%p.profraw" % profiles, "PATH=%s/bin:%s" % (gen_slot, suites.PATH),
                   "TMPDIR=" + suites.TMP, "WAYLAND_DISPLAY=wayland-1", "WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS=1", "WEBKIT_EXEC_PATH=%s/bin" % gen_slot,
                   "WEBKIT_INJECTED_BUNDLE_PATH=%s/lib" % gen_slot, "XDG_RUNTIME_DIR=/run/user/1000"]
            local = ["--local-copy", "/var/wk/payloads/%s-%s" % (copy, VARS["wk_" + copy]["commit"])] if copy else []
            self.assertEqual(words, ["env"] + env + ["sh", "-c", suites.LEG, on, suites.TMP, "python3",
                                                     "/var/wk/tools/x/Tools/Scripts/run-benchmark", "--plan", plan, "--browser", "minibrowser-wpe",
                                                     "--platform", "linux", "--timeout", "7200", "--count", "1"] + local
                             + ["--diagnose-directory", on + "/diagnose", "--output-file", on + "/result.json"])
            self.assertEqual(remote(read)[1], ["cat", on + "/result.json"])
            self.assertEqual(remote(counts)[1], ["cat", on + "/perf.txt"], "the leg's counts read back too, one code path with a bench's legs")
            self.assertEqual(pull[:4], ["sh", "-c", pgo.PULL, "%s/%s/raw" % (BASE, plan)])
            self.assertEqual(remote(pull)[1], ["tar", "-cf", "-", "-C", profiles, "."])
            self.assertEqual(merge, helper + ["llvm-profdata", "merge", "--sparse", "--output", "%s/%s/%s.profdata" % (BASE, plan, plan),
                                              "%s/%s/raw/*.profraw" % (BASE, plan)])
        weighed, show, sha = self.ran[at:]
        self.assertEqual(weighed, helper + ["llvm-profdata", "merge", "--sparse", "--output", BASE + "/merged.profdata"]
                         + ["--weighted-input=%d,%s/%s/%s.profdata" % (w, BASE, p, p) for p, w in (("speedometer3", 3), ("jetstream3", 1), ("motionmark", 1))])
        self.assertEqual(show, helper + ["llvm-profdata", "show", BASE + "/merged.profdata"])
        self.assertEqual(sha, ["python3", "-I", "-c", pgo.SHA, BASE + "/merged.profdata"])
        self.assertIn("14 .profraw files in %s/speedometer3/raw\n" % BASE, r.out)
        self.assertIn("profile WPE: 1500 functions counted, the top count 90\n", r.out)
        self.assertIn("collected: profile merged.profdata:%s" % SHA, self.m.files[BASE + "/summary.txt"])
        # The board held, fixed and put back as a bench's task does; the log is the two tasks' one after the other.
        self.assertIn("holds rpi5 (%s)\n" % guards.HOLD, r.out)
        self.assertIn("sets the governor: performance, the floor at 2400000 kHz\n", r.out)
        self.assertIn("restores the clock: chronyd started\nremoves %s from rpi5\nreleases rpi5 (%s)\n" % (gen_slot, guards.HOLD), r.out)
        self.assertNotIn(guards.HOLD, self.b.files)
        self.assertTrue(self.m.files[BASE + "/log"].startswith("x:build:wpe-release-pgo:gen on lin"))

    def test_the_instrumented_slot_is_removed_once_the_collection_ends_well_or_not(self):
        gen_slot = slot.path("x", "wpe-release-pgo-gen")
        self.b.files[gen_slot + ".part/bin/jsc"] = "a cut copy"
        r = self.collected()
        self.assertEqual(r.code, 0, r.out)
        self.assertFalse([f for f in self.b.files if f.startswith(gen_slot)], "neither the slot nor a .part is left")
        self.assertIn("removes %s from rpi5\nreleases rpi5" % gen_slot, r.out)
        self.functions = 200
        r = self.collected()
        self.assertEqual(r.code, 1)
        self.assertFalse([f for f in self.b.files if f.startswith(gen_slot)])
        self.assertIn("removes %s from rpi5\n" % gen_slot, r.out)

    def test_a_thin_profile_ends_collect_not_built_and_the_board_is_put_back(self):
        self.functions = 200
        r = self.collected()
        self.assertEqual(r.code, 1)
        self.assertEqual(self.m.files[BASE + "/summary.txt"].splitlines()[1], "NOT BUILT: WPE: 200 functions counted (more than 1000 wanted), the top count 90")
        self.assertEqual(self.pi.chronyd, "active")
        r = self.phase("use")
        self.assertEqual(r.code, 1, "no profile, no measured build")
        self.assertIn("names no profile", self.m.files[BASE + "/summary.txt"])

    def test_a_use_typed_again_after_its_deploy_failed_deploys_the_products_it_has_and_records_the_profile_once(self):
        # moose, 2026-12-18 00:50: the second arm's deploy filled the Pi 5's /var/wk; the measured build (2h15m) stood,
        # recorded, and the chain typed again resumed at use.
        self.collected()
        self.disk_full = True
        r = self.phase("use")
        self.assertEqual(r.code, 1)
        self.assertEqual(self.m.files[BASE + "/summary.txt"].splitlines()[1], "NOT BUILT: the deploy of wpe-release-pgo to rpi5 exited 2; the last 1 lines of its log, %s/deploy.out:" % BASE)
        self.assertTrue([p for p in self.m.files if p.startswith(GEN + "/")], "the instrumented tree stays: the chain is not done")
        self.disk_full = False
        self.ran.clear()
        r = self.phase("use")
        self.assertEqual(r.code, 0, r.out)
        deploy, = self.ran      # no build step: upstream's incremental build relinked WebKit under full LTO, 80 minutes, for nothing
        self.assertIn("the measured products stand, recorded of this commit: nothing is built anew\n", r.out)
        record = self.m.files[USE + "/wk-built"]
        self.assertEqual(record.count("profile merged.profdata:"), 1, record)
        self.assertEqual(self.b.files[slot.path("x", "wpe-release-pgo") + "/wk-built"], record)
        self.assertFalse([p for p in self.m.files if p.startswith(GEN + "/")])

    def test_use_is_the_measured_cross_build_with_the_profile_full_lto_lld_and_z_now_deployed_with_the_profiles_sha(self):
        self.collected()
        self.ran.clear()
        r = self.phase("use")
        self.assertEqual(r.code, 0, r.out)
        build, deploy = self.ran
        self.assertEqual(build[3:5], [USE + "/wk-built", "wpe-release-pgo"])
        self.assertIn("WEBKIT_OUTPUTDIR=" + USE, build)
        # A cross build's --cmakeargs in single quotes (webkit.build_argv: the helper's double quotes would cut it).
        self.assertTrue(build[-1].endswith(" -DUSE_PGO_PROFILE=ON -DPGO_PROFILE_PATH=%s/merged.profdata -DLTO_MODE=full %s %s"
                                           % (BASE, pgo.LINK.replace('"', "'"), pgo.NO_TESTS)), build[-1])   # no test program: each is an LTO link of WebKit
        self.assertIn("-DCMAKE_SHARED_LINKER_FLAGS='-fuse-ld=lld -Wl,-z,now'", build[-1])
        self.assertNotIn("PROFILE_GENERATION", build[-1])
        self.assertEqual(self.m.files[USE + "/wk-built"], "%s wpe-release-pgo %s %s\n%s 0123\nprofile merged.profdata:%s\n" % (HEAD, webkit.configuration(pgo.Build(self.w.inv("lin", {}, None, None), self.w.workspace("x", on="lin"), webkit.cross(webkit.resolve("wpe-release-pgo", "linux"), self.w.confs["rpi5"]), self.w.confs["rpi5"]).done(), "/home/u/wk", OUT), webkit.patches(), T, SHA))
        self.assertEqual(deploy[:4], ["sh", "-c", slot.PUSH, USE])
        self.assertEqual(remote(deploy)[1], ["sh", "-c", slot.LAND, slot.path("x", "wpe-release-pgo")])
        self.assertEqual(self.b.files[slot.path("x", "wpe-release-pgo") + "/wk-built"], self.m.files[USE + "/wk-built"])
        self.assertEqual(self.m.files[BASE + "/summary.txt"].splitlines()[1:4], [
            "built: %s, profile merged.profdata:%s" % (USE, SHA), "deployed: %s on rpi5" % slot.path("x", "wpe-release-pgo"),
            "removed: %s, the instrumented tree, which the measured build no longer needs" % GEN])
        self.assertFalse([p for p in self.m.files if p.startswith(GEN + "/")])


if __name__ == "__main__":
    unittest.main()

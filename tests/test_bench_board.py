"""`wk bench <ws> <suite> --on <board>` (PLAN.md K21b-6): the task on the board's builder, in the board's group, its legs
typed on the board over ssh, the board's guards read, fixed and restored, and the lockout the board's."""

import json
import shlex
import unittest

from tests.world import CONFS, Board, World, booted_slot
from wk import webkit
from wk.bench import guards, run, slot, suites
from wk.core.machine import LAN, Result, Ssh
from wk.core.vars import VARS

BOARDS = dict(CONFS, rpi5="kind=board\nbuilder=lin\nimage=image-rpi5-64\narch=arm64", rpi3="kind=board\nbuilder=lin\nimage=image-rpi3-32\narch=armhf")
HEAD = "c0ffee" * 6 + "abcd"
WS = "/home/u/wk/ws"
TASK = {"PUEUE_GROUP": "rpi5"}
SP3 = '{"Speedometer-3": {"metrics": {"Score": {"current": [[2.1], [2.2], [2.0], [2.1]]}}}}'
JS3 = '{"JetStream3": {"metrics": {"Score": ["Geometric"]}}}'
# perf stat -x, of a leg on the board: 2.4 GHz over 10 s of cpu.
PERF = "# started on Sun Dec  7 2026\n\n24000000000,,cycles,10000000000,100.00,,\n10000.00,msec,task-clock,10000000000,100.00,4.000,CPUs utilized\n"
COMPARED = "a mean = 2.10000\nb mean = 2.20000\npValue = 0.0100000000\nResults ARE significant\n"
JETSTREAM = "/var/wk/payloads/jetstream3-" + VARS["wk_jetstream3"]["commit"]
SPEEDOMETER = "speedometer3-" + VARS["wk_speedometer3"]["commit"]


def products(ws, target="rpi5-64bits-mesa", preset="wpe-release-pgo"):
    return "%s/%s/build/WPE/Release_%s%s" % (WS, ws, target, "-pgo" if preset.endswith("-pgo") else "")


def remote(cmd):
    """The words typed on the board by an ssh argv of wk's: (the directory it is typed in or None, its words)."""
    line = shlex.split(cmd[-1])[-1]
    cwd = None
    if line.startswith("cd "):
        where, _, line = line.partition(" && ")
        cwd = shlex.split(where)[1]
    return cwd, shlex.split(line)


class OnABoard(unittest.TestCase):
    # What every suite measures there by default (K21b-7): the PGO build on a 64-bit board, the plain one on a 32-bit one.
    board, target, preset = "rpi5", "rpi5-64bits-mesa", "wpe-release-pgo"

    def setUp(self):
        self.w = World(here="lin", confs=BOARDS)
        self.m, self.b = self.w.machines["lin"], self.w.machines[self.board]
        self.pi = Board(self.b, self.target, 1400000 if self.board == "rpi3" else 2400000)
        for ws in ("x", "y"):
            self.w.workspace(ws, on="lin")
            built = "%s %s %s\n%s 0123\n" % (HEAD, self.preset, webkit.patches(webkit.cross(webkit.resolve(self.preset, "linux"), self.w.confs[self.board])), self.target)
            self.m.files[products(ws, self.target, self.preset) + "/wk-built"] = built
            self.b.files[slot.path(ws, self.preset) + "/wk-built"] = built
            self.m.on(("git", "-C", "%s/%s/src" % (WS, ws), "rev-parse", "HEAD"), HEAD + "\n")
        self.ran, self.answer = [], self.upstream
        self.m.on(("sh", "-c"), self.step)
        self.m.on(("fake-exec",), self.step)

    def step(self, call):
        """A step of the task, on the builder: (its output file, its command) kept; the command answered by `answer`."""
        argv = list(call.argv)
        if argv[0] == "fake-exec":     # in the workspace's container
            argv = argv[3:]
        if argv[:2] != ["sh", "-c"] or not argv[2].startswith('mkdir -p "${0%/*}"'):
            return None
        out, cmd = argv[3], argv[4:]
        self.ran.append(cmd)
        said = self.answer(cmd)
        rc, text = said if isinstance(said, tuple) else (0, said)
        self.m.files[out] = text
        return Result(rc, text)     # through tee: to the file, and streamed

    def upstream(self, cmd):
        if cmd[0] == "rsync":
            return ""
        if cmd[0] == "ssh":
            cwd, words = remote(cmd)
            if words[:1] == ["cat"] and words[1].endswith("/perf.txt"):
                return PERF
            if words[:1] == ["cat"]:
                return SP3 + "\n"
            if "--dump-test-list" in words:
                return "Air\nargon2-wasm\nBox2D\ndotnet-aot-wasm\ndotnet-interp-wasm\ntransformersjs-bert-wasm\nzlib-wasm\n"
            if "cli.js" in words:
                return "Running...\n" + JS3 + "\n"
            return "Running...\n"
        if cmd[0].endswith("run-jsc-benchmarks"):
            self.m.files[cmd[cmd.index("--output-name") + 1] + "_report.txt"] = "Benchmark report for Microbenchmarks on rpi5.\n"
            return "Running...\n"
        if cmd[0] == "python3":
            return COMPARED
        if cmd[0] == "Tools/Scripts/run-benchmark":
            return "Speedometer-3: 2.1 runs/min\n"
        raise AssertionError(cmd)

    def task(self, *words):
        return self.w.wk("bench", "x", *words, "--on", self.board, env={"PUEUE_GROUP": self.board})

    def run_dir(self, n=1, suite="sp3"):
        return "%s/x/build/bench/%d-%s" % (WS, n, suite)

    def legs(self, what):
        """The ssh'd commands among the steps run that `what` picks, as (cwd, words) on the board."""
        return [remote(cmd) for cmd in self.ran if cmd[0] == "ssh" and what(remote(cmd)[1])]


class TheSteps(OnABoard):
    def test_a_3_round_sp3_ab_syncs_holds_fixes_alternates_reads_after_each_leg_compares_on_the_builder_and_restores(self):
        r = self.task("sp3", "--against", "y", "--rounds", "3")
        self.assertEqual(r.code, 0, r.out)
        base = self.run_dir()
        # Before anything: the hold, then what the legs read synced by rsync over wk's ssh.
        self.assertEqual([e for e in r.effects if e.startswith("[rpi5]")], ["[rpi5] write %s" % guards.HOLD, "[rpi5] remove %s" % guards.HOLD])
        ssh = shlex.join(["ssh"] + LAN)
        self.assertEqual(self.ran[:2], [
            ["rsync", "-a", "--delete", "--mkpath", "--exclude=__pycache__", "--exclude=/libraries/autoinstalled/", "-e", ssh,
             WS + "/x/src/Tools/Scripts/", "root@rpi5.local:/var/wk/tools/x/Tools/Scripts/"],
            ["rsync", "-a", "--delete", "--mkpath", "--exclude=__pycache__", "--exclude=/libraries/autoinstalled/", "-e", ssh,
             "/home/u/wk/cache/%s/" % SPEEDOMETER, "root@rpi5.local:/var/wk/payloads/%s/" % SPEEDOMETER]])
        # The fixes, on the board, before the start's reading.
        board = [c.argv for c in self.b.calls]
        fixes = [board.index(("sh", "-c", guards.CPUFREQ_FIX)), board.index(tuple(guards.CHRONYD_FIX)), board.index(tuple(guards.PROCESSES_FIX))]
        self.assertEqual(fixes, sorted(fixes))
        self.assertIn("sets the governor: performance, the floor at 2400000 kHz\nsets the clock: synchronised, chronyd stopped\nsets the processes: killed 0\n", r.out)
        # The legs: the warm-ups B A, then A B, B A, A B: run-benchmark of the arm's slot on the board under perf stat, then its
        # JSON and its counts read back.
        benchmarks = self.legs(lambda words: "--plan" in words)
        names = ["0-B", "0-A"] + ["%d-%s" % (i, l) for i, letters in enumerate(suites.order(base, 3), 1) for l in letters]
        self.assertEqual([words[words.index("sh") + 3].rsplit("/", 1)[-1] for _, words in benchmarks], names)
        self.assertEqual([n[-1] for n in names[2:4]], list(reversed([n[-1] for n in names[4:6]])), "a pair of rounds is AB BA or BA AB")
        k = names.index("1-B")
        at = "/var/wk/bench/x/1-sp3/1-B"
        slot_y = slot.path("y", "wpe-release-pgo")
        env = ["LD_LIBRARY_PATH=%s/lib" % slot_y, "PATH=%s/bin:%s" % (slot_y, suites.PATH), "TMPDIR=" + suites.TMP, "WAYLAND_DISPLAY=wayland-1",
               "WEBKIT_EXEC_PATH=%s/bin" % slot_y, "WEBKIT_INJECTED_BUNDLE_PATH=%s/lib" % slot_y, "XDG_RUNTIME_DIR=/run/user/1000"]
        self.assertEqual(benchmarks[k], (None, ["env"] + env + ["sh", "-c", suites.LEG, at, suites.TMP, "python3",
                                                                 "/var/wk/tools/x/Tools/Scripts/run-benchmark", "--plan", "speedometer3", "--browser",
                                                                 "minibrowser-wpe", "--platform", "linux", "--timeout", str(VARS["wk_bench_timeout"]),
                                                                 "--local-copy", "/var/wk/payloads/" + SPEEDOMETER, "--diagnose-directory", at + "/diagnose",
                                                                 "--output-file", at + "/result.json"]))
        self.assertEqual(self.legs(lambda words: words[:1] == ["cat"])[2 * k:2 * k + 2], [(None, ["cat", at + "/result.json"]), (None, ["cat", at + "/perf.txt"])])
        self.assertEqual(self.m.files[base + "/1-B/result.json"], SP3 + "\n")
        self.assertEqual(self.m.files[base + "/1-B/perf.txt"], PERF)
        # A reading after every leg, with the clock the leg ran at; compare-results on the builder over A's legs against B's,
        # the warm-ups left out.
        readings = json.loads(self.m.files[base + "/guards.json"])
        self.assertEqual(list(readings), ["fixed", "start"] + names)
        self.assertIn("legs: " + " ".join(names) + "\n", r.out)
        self.assertEqual(readings["1-B"]["clock over the leg"], ["ok", "2.400 GHz over 10.0 s of cpu (cycles over task-clock)"])
        self.assertEqual(readings["1-B"]["activity"], ["ok", "allocstall=0(+0) irq-brcmfmac=500(+0) irq-mmc1=20(+0) pgmajfault=12(+0) psi-memory=0(+0) pswpout=0(+0)"])
        self.assertIn("warm-up legs 0-B 0-A: run, read and discarded\n", r.out)
        self.assertIn("clock over the leg: 2.400 GHz over 10.0 s of cpu (cycles over task-clock)\n", r.out)
        self.assertEqual(self.ran[-1], ["python3", WS + "/x/src/Tools/Scripts/compare-results", "-a"] + ["%s/%s/result.json" % (base, n) for n in ("1-A", "2-A", "3-A")]
                         + ["-b"] + ["%s/%s/result.json" % (base, n) for n in ("1-B", "2-B", "3-B")])
        self.assertIn(COMPARED, self.m.files[base + "/summary.txt"])
        # At the end: what the fixes changed put back, and the hold released.
        self.assertEqual([c.argv for c in self.b.calls][-2:], [("sh", "-c", guards.CPUFREQ_RESTORE), tuple(guards.CHRONYD_RESTORE)])
        self.assertEqual((self.pi.floor, self.pi.chronyd), (1500000, "active"))
        self.assertIn("restores the governor: the floor back at 1500000 kHz\nrestores the clock: chronyd started\nreleases rpi5 (%s)\n" % guards.HOLD, r.out)
        self.assertIn("x:bench:sp3, Speedometer 3 in MiniBrowser through run-benchmark, of wpe-release-pgo on rpi5", r.out)

    def test_the_hold_is_kept_while_another_task_waits_in_the_boards_group(self):
        self.w.tasks("lin").add(["wk"], "x:bench:sp3", group="rpi5")
        self.w.tasks("lin").add(["wk"], "x:bench:js3", group="rpi5")
        self.w.tasks("lin")._set(1, state="queued")
        r = self.task("sp3", "--rounds", "1")
        self.assertEqual(r.code, 0, r.out)
        self.assertIn("keeps rpi5 held: x:bench:js3 waits\n", r.out)
        self.assertEqual(self.b.files[guards.HOLD], "")

    def test_js3_is_cli_js_in_the_slots_jsc_from_the_payload_on_the_board(self):
        r = self.task("js3", "--against", "y", "--rounds", "1")
        self.assertEqual(r.code, 0, r.out)
        self.assertEqual([cmd[-2:] for cmd in self.ran[:1]], [["/home/u/wk/cache/jetstream3-%s/" % VARS["wk_jetstream3"]["commit"], "root@rpi5.local:%s/" % JETSTREAM]])
        legs = self.legs(lambda words: "cli.js" in words)
        base = "/var/wk/bench/x/1-js3/"
        names = ["0-B", "0-A"] + ["1-%s" % l for l in suites.order(self.run_dir(suite="js3"), 1)[0]]
        self.assertEqual(legs, [(JETSTREAM, ["sh", "-c", 'mkdir -p "$0" && exec perf stat -x, -e cycles,task-clock -o "$0/perf.txt" -- "$@"', base + name]
                                 + webkit.linux_jsc(slot.path({"A": "x", "B": "y"}[name[-1]], "wpe-release-pgo"), ["cli.js", "--", "--dump-json-results"]))
                                for name in names])
        self.assertEqual(self.m.files[self.run_dir(suite="js3") + "/1-A/result.json"], JS3 + "\n")
        self.assertEqual(self.ran[-1][:3], ["python3", WS + "/x/src/Tools/Scripts/compare-results", "-a"])

    def test_micro_is_run_jsc_benchmarks_remote_mode_on_the_builder_its_vms_the_products_linked_to_the_slots_on_the_board(self):
        r = self.task("micro", "--against", "y", "--rounds", "2")
        self.assertEqual(r.code, 0, r.out)
        ready, = self.legs(lambda words: words[:2] == ["sh", "-c"])
        self.assertEqual(ready, (None, ["sh", "-c", suites.BENCHED, suites.BENCHER, products("x"), slot.path("x", "wpe-release-pgo"),
                                        products("y"), slot.path("y", "wpe-release-pgo")]))
        out = self.run_dir(suite="micro") + "/micro"
        self.assertEqual(self.ran[-1], [WS + "/x/src/Tools/Scripts/run-jsc-benchmarks", "--outer", "2", "--microbenchmarks", "--output-name", out + "/micro",
                                        "--remote", "root@rpi5.local", "--dont-copy-vms"] + ["--ssh-options=-o" + o for o in LAN[1::2]]
                         + ["%s:LD_LIBRARY_PATH=%s/lib:%s/bin/jsc" % (letter, products(ws), products(ws)) for letter, ws in (("A", "x"), ("B", "y"))])
        self.assertIn("Benchmark report for Microbenchmarks on rpi5.", self.m.files[self.run_dir(suite="micro") + "/summary.txt"])

    def test_a_board_that_does_not_answer_runs_nothing(self):
        self.b.down = True
        r = self.task("sp3", "--rounds", "1")
        self.assertEqual((r.code, self.ran), (1, []))
        self.assertIn("NOT RUN: rpi5 does not answer ssh: `wk board boot rpi5`", self.m.files[self.run_dir() + "/summary.txt"])


class TheVoids(OnABoard):
    def throttling(self, legs):
        """The run-benchmark runs numbered in `legs` (from 1) leave new "has occurred" bits."""
        count = []

        def answer(cmd):
            if cmd[0] == "ssh" and "--plan" in remote(cmd)[1]:
                count.append(1)
                if len(count) in legs:
                    self.pi.throttled = self.pi.throttled << 1 | 0x10000
            return self.upstream(cmd)
        self.answer = answer
        return count

    def test_a_changed_throttle_reading_voids_the_leg_which_runs_once_more(self):
        count = self.throttling({2})
        r = self.task("sp3", "--rounds", "1")
        self.assertEqual((r.code, len(count)), (0, 3), r.out)
        summary = self.m.files[self.run_dir() + "/summary.txt"]
        self.assertIn("VOID: leg 1-A (%s/1-A), at its end: throttled: 0x10000: during the leg, under-voltage" % self.run_dir(), summary)
        self.assertIn("[lin] mv %s/1-A %s/void-1-A" % (self.run_dir(), self.run_dir()), r.effects)
        self.assertEqual(list(json.loads(self.m.files[self.run_dir() + "/guards.json"])), ["fixed", "start", "0-A", "1-A void", "1-A fixed", "1-A"])

    def test_a_second_void_ends_the_run_not_measured(self):
        count = self.throttling({2, 3})
        r = self.task("sp3", "--rounds", "1")
        self.assertEqual((r.code, len(count)), (1, 3))
        summary = self.m.files[self.run_dir() + "/summary.txt"]
        self.assertEqual([line.split(" (")[0] for line in summary.splitlines()[1:3]], ["VOID: leg 1-A", "VOID: leg 1-A"])
        self.assertIn("NOT MEASURED: 2 legs were void, more than the run's 1 rounds", summary)
        self.assertEqual(self.pi.chronyd, "active", "restored all the same")

    def test_a_voiding_kernel_line_during_a_leg_voids_it_and_is_kept(self):
        runs = []

        def answer(cmd):
            if cmd[0] == "ssh" and "--plan" in remote(cmd)[1]:
                runs.append(1)
                if len(runs) == 2:      # the first measured leg, after the warm-up
                    self.pi.log(30, "usb 2-1: reset SuperSpeed USB device number 2 using xhci-hcd")
            return self.upstream(cmd)
        self.answer = answer
        r = self.task("sp3", "--rounds", "1")
        self.assertEqual(r.code, 0, r.out)
        readings = json.loads(self.m.files[self.run_dir() + "/guards.json"])
        self.assertEqual(readings["1-A void"]["dmesg"][0], "missing")
        self.assertIn("using xhci-hcd", readings["1-A void"]["dmesg"][1])
        self.assertEqual(readings["1-A"]["dmesg"], ["ok", "at 630.00 s: 0 lines since 630.00 s"])

    def test_a_warm_up_leg_is_never_void_and_the_temperature_band_is_waited_for_between_legs(self):
        count = self.throttling({1})      # the warm-up leg trips a sticky bit: read, kept, no void
        waits = []

        def temp(call):
            waits.append(self.pi.temp)
            if len([w for w in waits if w > 60]) >= 2:    # read hot after the leg, then hot once by the wait, then cooled
                self.pi.temp = 55.0
            return "temp=%.1f'C\n" % waits[-1]
        self.b.on(tuple(guards.TEMPERATURE), temp)
        self.pi.temp = 45.0
        throttling = self.answer

        def answer(cmd):
            if cmd[0] == "ssh" and "--plan" in remote(cmd)[1]:
                self.pi.temp = 68.0       # a leg heats the board; it cools to 55 by the next reading
            return throttling(cmd)
        self.answer = answer
        r = self.task("sp3", "--rounds", "1")
        self.assertEqual((r.code, len(count)), (0, 2), r.out)
        readings = json.loads(self.m.files[self.run_dir() + "/guards.json"])
        self.assertEqual(list(readings), ["fixed", "start", "0-A", "1-A"])
        self.assertEqual(readings["0-A"]["throttled"][0], "missing", "read and kept, not void")
        self.assertEqual(readings["start"]["temperature"], ["ok", "45.0 °C"], "a cold start waits for nothing but the ceiling")
        self.assertIn("waits for the temperature: 68.0 °C, and a leg starts within 2 of 55\n", r.out)
        self.assertEqual(readings["1-A"]["temperature"], ["waits", "68.0 °C, and a leg starts within 2 of 55"], "read after the leg, a wait, never a void")
        self.assertEqual(readings["1-A"]["activity"][0], "ok")


    def test_a_leg_whose_connection_is_lost_is_void_and_run_again_and_a_leg_that_fails_ends_the_run(self):
        # rpi5, 2026-12-18 03:03 and 04:37: the Pi 5's Wi-Fi dropped for the keep-alives' 45 s, run-benchmark's ssh exited
        # 255 with the board up, and the run FAILED at one leg of 13.
        for rc, ends in ((255, False), (1, True)):
            self.setUp()
            runs = []
            upstream = self.answer

            def answer(cmd):
                if cmd[0] == "ssh" and "--plan" in remote(cmd)[1]:
                    runs.append(1)
                    if len(runs) == 2:      # the first measured leg, after the warm-up
                        return (rc, "the output so far\n")
                return upstream(cmd)
            self.answer = answer
            r = self.task("sp3", "--rounds", "1")
            self.assertEqual(r.code, 1 if ends else 0, r.out)
            if ends:
                self.assertIn("FAILED: run-benchmark on rpi5 exited 1; ", r.out)
                self.assertEqual(len(runs), 2)
                continue
            self.assertIn("VOID: leg 1-A (%s/1-A): the connection to rpi5 was lost during it (ssh exited 255); it is run again\n" % self.run_dir(), r.out)
            self.assertIn("sets the processes: killed 0\n", r.out.split("it is run again\n")[1], "the fixes set again before the leg's second run")
            self.assertEqual(len(runs), 3)
            readings = json.loads(self.m.files[self.run_dir() + "/guards.json"])
            self.assertEqual([k for k in readings if k.startswith("1-A")], ["1-A void", "1-A fixed", "1-A"])
            self.assertIn("[lin] mv %s/1-A %s/void-1-A" % (self.run_dir(), self.run_dir()), r.effects, "the lost leg's files moved aside")

    def test_a_board_under_the_band_is_not_waited_for_between_legs(self):
        # moose, 2026-12-18 02:3x: the Pi 5 idled at 46 °C and ended a Speedometer leg at 49.9, under 55's band, and
        # the task waited, the board cooling meanwhile, for wk_bench_wait (two hours) before every leg.
        self.throttling(set())
        self.pi.temp = 46.0
        throttling = self.answer

        def answer(cmd):
            if cmd[0] == "ssh" and "--plan" in remote(cmd)[1]:
                self.pi.temp = 49.9
            return throttling(cmd)
        self.answer = answer
        r = self.task("sp3", "--rounds", "1")
        self.assertEqual(r.code, 0, r.out)
        self.assertNotIn("waits for the temperature", r.out)
        readings = json.loads(self.m.files[self.run_dir() + "/guards.json"])
        self.assertEqual(readings["1-A"]["temperature"], ["ok", "49.9 °C, under 55: as warm as the leg before left it"])


class TwoImages(OnABoard):
    """x and y each built the board's image (K21b-23): x's is in slot a and runs, y's in slot b. A leg of y boots slot b
    once, a warm-up leg follows the boot, and the legs alternate with a boot each; the collection boots its image too."""
    X, Y = "rpi5-64bits-mesa 1111", "rpi5-64bits-mesa 2222"

    def setUp(self):
        super().setUp()
        preset = webkit.resolve("image-rpi5-64", "linux")
        for ws, line in (("x", self.X), ("y", self.Y)):
            self.m.files[webkit.built(preset, "%s/%s/build" % (WS, ws))] = "c0ffee image-rpi5-64\n%s\nwebkit-dev-ci-tools.wic.xz\n" % line
        self.holds, self.slot, self.boots = {"a": self.X, "b": self.Y}, "a", []
        self.b.files[guards.VERSION] = self.X + "\n"
        self.b.on(tuple(run.wk_ab("slot")), lambda call: self.slot + "\n")
        self.b.on(tuple(run.wk_ab("version")), lambda call: self.holds[call.argv[-1]] + "\n")
        self.b.on(("systemctl", "reboot"), self.boot)

    def boot(self, call):
        slot = booted_slot(call)
        self.boots.append(slot)
        self.b.down = True

        def up():
            self.slot, self.b.down = slot, False
            self.b.files[guards.VERSION] = self.holds[slot] + "\n"
            del self.b.files[guards.HOLD]       # a boot empties /run
            self.pi.chronyd = "active"          # the image starts chronyd
        self.w.clock.after(30, up)
        return "booting slot %s once\n" % slot

    def test_the_arms_images_differ_so_each_leg_of_the_other_arm_boots_its_slot_and_warms_up_first(self):
        r = self.task("sp3", "--against", "y", "--rounds", "2")
        self.assertEqual(r.code, 0, r.out)
        names = ["0-B", "0-A"] + ["%d-%s" % (i, l) for i, letters in enumerate(suites.order(self.run_dir(), 2), 1) for l in letters]
        # Every change of arm is a boot: the warm-up 0-B first (from a), then 0-A (back to a), then each change.
        changes = ["B"] + [n[-1] for i, n in enumerate(names[1:], 1) if n[-1] != names[i - 1][-1]]
        self.assertEqual(self.boots, [{"A": "a", "B": "b"}[c] for c in changes])
        readings = json.loads(self.m.files[self.run_dir() + "/guards.json"])
        measured = [n for n in names[2:]]
        # A measured leg after a boot is run once as a warm-up first and kept as "<leg> warm".
        warmed = [n for i, n in enumerate(names) if i >= 2 and n[-1] != names[i - 1][-1]]
        for n in warmed:
            self.assertIn(n + " warm", readings)
        self.assertEqual([k for k in readings if k.endswith(" warm")], [n + " warm" for n in warmed])
        self.assertIn("boots slot b of rpi5 once (%s; it runs %s in slot a)\n" % (self.Y, self.X), r.out)
        self.assertIn("releases rpi5 (%s)\n" % guards.HOLD, r.out, "held again after each boot, released at the end")
        # The fixes are set again after each boot (moose, 2026-12-18: the first measured leg after each boot was void, chronyd ran).
        self.assertNotIn("VOID", r.out)
        self.assertEqual([k for k in readings if k == "fixed" or k.endswith(" fixed")], ["fixed"] + [n + " fixed" for n in ["0-B", "0-A"] + warmed])
        self.assertEqual(r.out.count("sets the clock: synchronised, chronyd stopped\n"), 1 + len(self.boots))
        self.assertEqual(self.ran[-1][:3], ["python3", WS + "/x/src/Tools/Scripts/compare-results", "-a"])

    def test_one_image_in_both_arms_still_boots_at_every_change_of_arm(self):
        preset = webkit.resolve("image-rpi5-64", "linux")
        self.m.files[webkit.built(preset, WS + "/y/build")] = "c0ffee image-rpi5-64\n%s\nwebkit-dev-ci-tools.wic.xz\n" % self.X
        self.holds["b"] = self.X
        r = self.task("sp3", "--against", "y", "--rounds", "2")
        self.assertEqual(r.code, 0, r.out)
        self.assertGreater(len(self.boots), 2, "the person, Q35: an A/B is of whole images, a slot an arm, whatever the hashes")

    def test_an_image_no_slot_holds_is_not_run_naming_the_flash(self):
        self.holds["b"] = "rpi5-64bits-mesa 3333"
        r = self.task("sp3", "--against", "y", "--rounds", "2")
        self.assertEqual(r.code, 1)
        self.assertIn("NOT RUN: no slot of rpi5 holds %s in slot b (a: %s; b: rpi5-64bits-mesa 3333): `wk board flash rpi5 <ws> --slot a|b` puts it there" % (self.Y, self.X),
                      self.m.files[self.run_dir() + "/summary.txt"])


class The32BitBoard(OnABoard):
    board, target, preset = "rpi3", "rpi3-32bits-mesa", "wpe-release"

    def test_jetstream_3s_simd_subtests_are_left_out_on_both_arms(self):
        r = self.task("js3", "--against", "y", "--rounds", "1")
        self.assertEqual(r.code, 0, r.out)
        listed, = self.legs(lambda words: "--dump-test-list" in words)
        self.assertEqual(listed, (JETSTREAM, webkit.linux_jsc(slot.path("x", "wpe-release"), ["cli.js", "--", "--dump-test-list"])))
        legs = self.legs(lambda words: "--dump-json-results" in words)
        self.assertEqual([words[-1] for _, words in legs], ["--test=Air,Box2D,zlib-wasm"] * 4)
        order = suites.order(self.run_dir(suite="js3"), 1)[0]
        slots = [next(w for w in words if w.startswith(slot.ROOT + "/")) for _, words in legs]
        self.assertEqual(slots, [slot.path(ws, "wpe-release") for ws in ["y", "x"] + [{"A": "x", "B": "y"}[l] for l in order]])
        # On a 32-bit kernel each leg's environment carries a padding of its own random length (K21b-18, Q28).
        pads = [next(w for w in words if w.startswith("WK_PAD=")) for _, words in legs]
        self.assertEqual([w[:7] for w in pads], ["WK_PAD="] * 4)
        self.assertTrue(all(len(w) - 7 < 4096 for w in pads), pads)
        self.assertGreater(len(set(pads)), 1, "drawn per leg")

    def test_the_pi_3s_zram_is_no_swap_another_device_is(self):
        self.b.files["/proc/swaps"] += "/dev/zram0  partition  476160  0  100\n"
        self.assertIn("  ok       swap           zram alone: /dev/zram0\n", self.w.wk("doctor", "--on", "rpi3").out)
        self.b.files["/proc/swaps"] += "/dev/sda3  partition  1000000  0  -2\n"
        self.assertIn("  MISSING  swap           swap on: /dev/sda3\n", self.w.wk("doctor", "--on", "rpi3").out)


class TheGroupAndTheLockout(OnABoard):
    def test_it_queues_in_the_builders_group_named_for_the_board_and_typed_anywhere_it_is_typed_there(self):
        r = self.w.wk("bench", "x", "sp3", "--against", "y", "--detach", "--on", "rpi5")
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(r.effects, ["[lin] task add x:bench:sp3: timeout --foreground --kill-after=60 %d /home/u/wk/bin/wk bench x sp3 --preset wpe-release-pgo --rounds 6 "
                                     "--against y --on rpi5" % VARS["wk_board_task_wait"]], "bounded: a board that vanishes cannot hold its group")
        self.assertEqual([(t.label, t.group) for t in self.w.tasks("lin").status()], [("x:bench:sp3", "rpi5")])
        r = self.w.wk("--dry-run", "bench", "x", "js3", "--on", "rpi5", on="desk")
        self.assertEqual((r.code, r.calls[0]), (0, "[lin] wk --dry-run bench x js3 --on rpi5"))

    def test_a_slot_not_of_the_workspaces_build_refuses_naming_the_build(self):
        self.b.files[slot.path("x", "wpe-release-pgo") + "/wk-built"] = "decade wpe-release-pgo\n"
        r = self.w.wk("bench", "x", "sp3", "--on", "rpi5")
        self.assertEqual(r.code, 1)
        self.assertIn("    products: " + slot.path("x", "wpe-release-pgo") + " on rpi5 is another build, not x's build\n        fix: wk build x wpe-release-pgo --on rpi5\n", r.err)
        self.assertEqual(self.w.tasks("lin").status(), [])

    def test_a_benchmark_on_the_board_locks_the_board_out_and_not_its_builder(self):
        id = self.w.tasks("lin").add(["wk"], "x:bench:sp3", group="rpi5")
        r = self.w.wk("doctor", "--on", "rpi5")
        self.assertEqual((r.code, r.err), (1, "error: a benchmark owns rpi5: x:bench:sp3 runs (task %d), and `wk doctor` would run beside it, in its "
                                              "numbers; `wk status --wait` is its end\n    --force crosses this\n" % id))
        self.assertNotIn("a benchmark owns", self.w.wk("--dry-run", "sync", "x").err)
        Board(self.w.machines["rpi3"], "rpi3-32bits-mesa", 1400000)
        self.assertNotIn("a benchmark owns", self.w.wk("doctor", "--on", "rpi3").err)


class TheDoctor(OnABoard):
    def test_typed_in_a_workspaces_container_it_is_read_on_the_server_as_a_task(self):
        # moose, 2026-12-15 (TOOLING-ISSUES.md 6): the container resolves no rpi5.local, so every row read "does not answer ssh".
        from tests.pueue import world
        from wk.workspace.drivers import INSIDE
        w = world(here="lin", confs=BOARDS)
        w.workspace("x", on="lin")
        w.machines["lin"].files[INSIDE] = ""
        w.machines["lin"].on(("/home/u/wk/bin/wk", "doctor", "--on", "rpi5"), "rpi5\n  ok       image          rpi5-64bits-mesa 0123\n")
        r = w.wk("doctor", "--on", "rpi5")
        self.assertEqual((r.code, r.out), (0, "rpi5\n  ok       image          rpi5-64bits-mesa 0123\n"), r.err)
        self.assertEqual([c for c in r.calls if c.startswith("[rpi5]")], [], "nothing over ssh from the container")
        self.assertEqual([t["label"] for t in w.pueue["lin"].tasks.values()], [], "the read task is removed once read")

    def rows(self):
        r = self.w.wk("doctor", "--on", "rpi5")
        return r.code, {line.split()[1]: line.split(None, 2)[0::2] for line in r.out.splitlines()[1:] if not line.strip().startswith("fix:")}

    def test_every_reading_row_ok_on_a_quiet_board(self):
        code, rows = self.rows()
        self.assertEqual(code, 0)
        self.assertEqual(list(rows), ["image", "firmware", "eeprom", "binary", "governor", "throttled", "temperature", "clock", "swap", "processes", "cache", "display", "gpu", "memory", "activity", "dmesg"])
        self.assertEqual({row[0] for row in rows.values()}, {"ok"})
        self.assertEqual(rows["display"][1], "card1-HDMI-A-1, 1920x1080 at 60.00 Hz, weston's socket")

    def test_each_row_bad_from_its_reading(self):
        self.pi.set(throttled=0x50005, temp=83.5, hz=1500000000, socket=False, top="  900     1 root     R     9000   1%   2  97% /usr/bin/cog --webprocess\n")
        self.b.files["/proc/meminfo"] = "MemAvailable:      51200 kB\n"
        self.b.on(tuple(guards.CACHE), "/root/.cache\n")
        self.b.on(("sh", "-c", guards.CARDS), "card0 simpledrm\ndev card0 \n")
        code, rows = self.rows()
        self.assertEqual(code, 1)
        found = {name: row[0] for name, row in rows.items()}
        self.assertEqual(found, dict(image="ok", firmware="ok", eeprom="ok", binary="ok", governor="MISSING", throttled="MISSING", temperature="waits", clock="ok", swap="ok",
                                     processes="MISSING", cache="MISSING", display="MISSING", gpu="MISSING", memory="MISSING", activity="ok", dmesg="ok"))
        self.assertIn("the cores run at 1500 MHz, not 2400", rows["governor"][1])
        self.assertIn("0x50005: now under-voltage, throttling", rows["throttled"][1])
        self.assertIn("/usr/bin/cog --webprocess takes 97% of a core", rows["processes"][1])
        self.assertIn("50 MB available, below 100", rows["memory"][1])

    def test_the_edid_mode_is_read_from_its_first_detailed_timing(self):
        from tests.world import EDID
        self.assertEqual(guards.mode(EDID), (1920, 1080, 60.0))
        self.assertIsNone(guards.mode(EDID[:60]))


if __name__ == "__main__":
    unittest.main()


class TheChain(unittest.TestCase):
    """K21b-8: a benchmark typed behind the builds for its board (as `wk ab` types them) waits for them through pueue."""

    def test_behind_a_build_for_the_board_it_is_queued_after_its_three_tasks_whatever_the_board_says(self):
        from tests.pueue import world
        w = world(here="lin", confs=BOARDS)
        for ws in ("x", "y"):
            w.workspace(ws, on="lin")
            w.machines["lin"].on(("git", "-C", "%s/%s/src" % (WS, ws), "rev-parse", "HEAD"), HEAD + "\n")
        w.machines["rpi5"].down = True      # off until `wk board boot rpi5`
        bench = ("bench", "x", "sp3", "--against", "y", "--detach", "--on", "rpi5")
        # With no build ahead, an off board refuses before anything is queued (K21b-6).
        r = w.wk(*bench)
        self.assertEqual(r.code, 1)
        self.assertIn("    image: not read, rpi5 does not answer ssh\n", r.err)
        for ws in ("x", "y"):
            self.assertEqual(w.wk("build", ws, "wpe-release-pgo", "--on", "rpi5", "--detach").code, 0)
        # Behind them it queues: the products wait, and the board is not read (its collection and deploy come first).
        r = w.wk(*bench)
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("==> the task waits for the products: x:build:wpe-release-pgo:gen is running, and the task is queued after it\n", r.err)
        self.assertNotIn("does not answer", r.err)
        tasks = w.pueue["lin"].tasks
        self.assertEqual((tasks[6]["label"], tasks[6]["group"], tasks[6]["dependencies"]), ("x:bench:sp3", "rpi5", [0, 1, 2, 3, 4, 5]))

        def state(id):
            return next(iter(w.pueue["lin"].tasks[id]["status"]))

        # Its group is empty until a collection runs, and without --after pueue would start it now, before any slot is
        # deployed; it starts only once both arms' `use` (each deploying its slot) has succeeded.
        for id in (0, 1, 3, 2, 4):     # as the groups run them: gen x; collect x beside gen y; use x beside collect y
            self.assertEqual((state(id), state(6)), ("Running", "Queued"))
            w.pueue["lin"].finish(id)
        self.assertEqual((state(5), state(6)), ("Running", "Queued"))
        w.pueue["lin"].finish(5)
        self.assertEqual(state(6), "Running")

    def test_a_build_ahead_that_fails_fails_the_benchmark(self):
        from tests.pueue import world
        w = world(here="lin", confs=BOARDS)
        w.workspace("x", on="lin")
        self.assertEqual(w.wk("build", "x", "wpe-release-pgo", "--on", "rpi5", "--detach").code, 0)
        self.assertEqual(w.wk("bench", "x", "js3", "--detach", "--on", "rpi5").code, 0)
        w.pueue["lin"].finish(0, rc=1)
        self.assertEqual(w.pueue["lin"].tasks[3]["status"]["Done"]["result"], "DependencyFailed")
        self.assertEqual(w.wk("status", "x").code, 1)

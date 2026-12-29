"""A profile-guided build (PLAN.md K20, K21b-7; the person, 2026-12-04: "all perf builds should be pgo builds"): `wk build
<ws> <preset>` of a PGO preset (webkit.PRESETS, a row whose `pgo` names the plain preset it instruments) is three tasks,
each `--after` the one before (the person, 2026-12-06, Q16: "sure"; pueue fails a task whose dependency failed or was
killed), labelled `<ws>:build:<preset>:<phase>`, each re-entering `wk build <ws> <preset>` (with `--on <board>` for a
board), which reads its phase from its own label (`phase`):

  1. gen, in the build group: the plain preset built with profile generation (`ENABLE_LLVM_PROFILE_GENERATION=YES` for
     Xcode, `-DENABLE_LLVM_PROFILE_GENERATION=ON` for CMake) into products of its own, `<products>-gen`, so a killed
     build re-runs where it stopped (when its products carry a complete record of this build; without one they are
     removed first, `Build.fresh`);
  2. collect, in the build group, and for a board in the board's group on its builder (one task at a time per board, as
     its benchmarks, so a collection does not hold the build slot idle): for a Mac's port, upstream's own
     `Tools/Scripts/collect-pgo-profiles` (the person, 2026-12-05: "PGO when using the upstream collection script is
     very significant, and works already. You shouldn't need to do anything special, it's already shipping"; the
     previous tree's build/mac-pgo.sh ran it too), one command under the instrumented products: run-benchmark's
     speedometer3, jetstream3 and motionmark plans once each with `--generate-pgo-profiles` (the driver clears
     `/private/tmp/WebKitPGO`, the path the instrumented frameworks compile in, before a plan and copies the profiles
     into the plan's directory after it), `pgo-profile merge` per plan, `pgo-profile combine` of the plans (weights 0.6,
     0.2, 0.2) and `pgo-profile compress` into the folder the build reads. wk hands it what a `wk bench` leg runs with,
     as `--benchmark-custom-options`: the pinned payloads (`local-copy`), `timeout` 7200 (an instrumented run is several
     times slower, and is not timed), the built-in http server; and run-benchmark through lib/wk/bench/harness.py
     (upstream's harness hook: the minibrowser driver does not name the profile directories, N21, and takes no
     screenshot, as every leg of `wk bench`, K22). For jsc, which upstream collects nothing for, JetStream 3's cli.js once
     in the shell with `LLVM_PROFILE_FILE`, merged by llvm-profdata. For a 64-bit board (wpe-release-pgo), WPE's own
     procedure (Lauro Moura's, STATUS.md 2026-12-05), on the board: the instrumented products deployed as the slot
     `<ws>-<preset>-gen` (lib/wk/bench/slot.py), the board held as a benchmark holds it, the same three plans as a bench's
     board legs at count 1 (suites.on_board: upstream's run-benchmark typed on the board) with `LLVM_PROFILE_FILE`
     naming a directory of the plan's, cleared before, tarred back to the builder after, then merged per plan and across
     the plans with upstream's weights by the SDK's own llvm-profdata (the toolchain that wrote the files: a `.profraw`
     is readable by its own, bug 326053), through upstream's `cross-toolchain-helper --cross-toolchain-run-cmd`. Then
     every port's and jsc's profile is read back by `llvm-profdata show` as the gate the previous tree kept: more than
     wk_pgo_functions functions counted, the top count above zero (a throttled or covered browser profiles the wrong
     code and writes every file the build expects); a bad profile ends collect, so use never runs. The profiles' sha256
     are kept in `profile.sha256`;
  3. use, in the build group: the plain preset built with the profile and full LTO (the person, Q10: full LTO, otherwise
     upstream's defaults, and on the Mac thin LTO while full does not link, MAC_LTO: `--lto-mode=thin WK_ENABLE_CLANG_PGO_USE=YES WK_COMPRESSED_OPTIMIZATION_PROFILE_FOLDER=<pgo>/
     compressed` for Xcode, `-DLTO_MODE=full -DUSE_PGO_PROFILE=ON -DPGO_PROFILE_PATH=<merged>` for CMake, with lld and
     `-z now` on Linux, N19), into the PGO preset's products (removed first when they carry no complete record of this
     build, `Build.fresh`), recorded in `wk-built` as any build, with a last line
     `profile <file>:<sha256> ...`; for a board then deployed as its slot, `<ws>-<preset>`, wk-built and that line with it.

The collection starts as a benchmark's task does (run.start): the waits waited out (the rest after its own instrumented
build, the load, other tasks), the fixes run (put back at its end), every guard read; one bad ends collect NOT BUILT,
naming it. A profile counts rather than times, but what it needs (a browser not throttled, the thermal pressure nominal)
is only true after the rest. Everything lands under `<ws>/build/<the plain output>.pgo/`: `log` (the three tasks' output, one after
the other), `summary.txt` (the last phase's end), the builds' outputs, `profile.sha256`; for a Mac's port `profiles/`,
collect-pgo-profiles' output directory (`<plan>/`: the run's outputs, its profiles and merged `<Framework>.profdata`;
`output/`: the combined profiles; `compressed/<arch>/`); for jsc `jetstream3/` (the run's output and `raw/`, its profile
and the merged `JavaScriptCore.profdata`); for a board `<plan>/` (the leg's outputs, `raw/` its `.profraw` files and
`<plan>.profdata`) and `merged.profdata`."""

import dataclasses
import json
import re
import sys

from wk import webkit
from wk.bench import guards, run, slot, suites
from wk.core import seams
from wk.core.act import die, logged
from wk.core.errors import Unreachable
from wk.core.hooks import OK
from wk.core.machine import Ssh
from wk.core.vars import VARS
from wk.tasks import sizing

COLLECT = "Tools/Scripts/collect-pgo-profiles"
TIMEOUT = "7200"
# collect-pgo-profiles asks run-benchmark for the twisted http server, which the Mac's python has not (tolken,
# 2026-12-05: "No module named 'twisted'"); a `wk bench` leg runs run-benchmark's built-in one, so a collection does too.
SERVER = "http-server-type:builtin"
# The measured Xcode build's "Copy Profiling Data" phases (bmalloc's, WTF's, JavaScriptCore's; bmalloc's
# Scripts/copy-profiling-data.py) read `<folder>/<arch>/<Framework>.profdata.compressed` under Xcode's script sandbox,
# whose declared inputs name arm64e and x86_64 alone, so an arm64 build's read is denied (the previous tree's
# build/mac-pgo.sh found it); that build runs its scripts unsandboxed, as libJavaScriptCore's own xcconfig has them.
SANDBOX_OFF = "ENABLE_USER_SCRIPT_SANDBOXING=NO"
# A port's plans, with the pinned payload each is given (None: the plan pins its own) and its weight in the combined
# profile: upstream's pgo-profile's (BENCHMARK_GROUP_WEIGHTS: 0.6, 0.2, 0.2) as its simplify_profile_weights hands them
# to `llvm-profdata merge --weighted-input`, which takes whole numbers (webkitpy/llvm_profile_utils.py, read 2026-12-06 at
# f07000f2: 3, 1, 1). A jsc build profiles JetStream 3 in the shell.
PLANS = (("speedometer3", "speedometer3", 3), ("jetstream3", "jetstream3", 1), ("motionmark", None, 1))
# The three tasks of a PGO build, in order, each the last word of its label.
PHASES = ("gen", "collect", "use")
# On a board (K21b-7): where the collection's processes write their profiles, a directory per plan, and the name of each
# file (the jsc leg's RAW_NAME's form: the binary's signature, then the process). WPE's procedure runs with the bwrap
# sandbox off (STATUS.md 2026-12-05, "it interfered": a sandboxed web process cannot write outside it), upstream's variable.
BOARD_RAW = "/var/wk/pgo"
BOARD_ENV = {"WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS": "1"}
# On the builder: the directory $0 made anew and filled with what "$@" (tar over ssh on the board) sends, then the count of
# `.profraw` files said (none fails: a plan whose processes dumped nothing gave no profile).
PULL = r"""d=$0
rm -rf "$d" && mkdir -p "$d" || exit
"$@" | tar -xf - -C "$d" || exit
n=$(find "$d" -name '*.profraw' | wc -l)
echo "$n .profraw files in $d"
[ "$n" -gt 0 ]
"""
# The sha256 of each file named, as sha256sum prints it (a Mac has no sha256sum of coreutils' to rely on).
SHA = "import hashlib, sys\nfor p in sys.argv[1:]:\n    print('%s  %s' % (hashlib.sha256(open(p, 'rb').read()).hexdigest(), p))"
ARCH = "arm64"
# The jsc leg's profile name: the framework first, as upstream's merge resolves it; no `%c` (Darwin's compiled-in names
# have it: continuous mode, which on Linux needs runtime counter relocation the build lacks, and the runtime then
# writes nothing: "Neither __llvm_profile_counter_bias nor __llvm_profile_bitmap_bias is defined", moose 2026-12-05).
RAW_NAME = "JavaScriptCore_%m_pid%p.profraw"
# Upstream's CMake hands its PGO compile option to every language of a library target, and swiftc refuses
# `-fprofile-generate` (moose, 2026-12-05: WTF's Swift module ended the instrumented build; tolken, 2026-12-06, the same
# on a Mac, where OptionsCocoa.cmake sets SWIFT_REQUIRED whatever the options say). wk's patch
# patches/0001-cmake-pgo-flags-to-c-family-languages-only.patch, which a profile-guided build applies (`For: pgo`; webkit.PATCHES; N24),
# limits the option to the C-family languages, on both platforms; the two Swift features are no longer turned off.
# A jsc build's one profile, merged by the toolchain's own llvm-profdata (on PATH in the SDK container, Xcode's through
# xcrun), as upstream's pgo-profile merge calls it: that script insists on WebCore's and WebKit's profiles too (moose,
# 2026-12-05: "Processing JavaScriptCore, WebCore, WebKit as required", JavaScriptCore merged, WebCore "no input files"),
# which a jsc build has not. A port's profiles go through pgo-profile as before.
MERGE = 'exec "$(command -v llvm-profdata || xcrun --find llvm-profdata)" merge --sparse --output "$0" "$1"/*.profraw'
# The gate reads the toolchain's own `llvm-profdata show` of a merged profile ("Total functions", "Maximum function
# count"), as the previous tree did: upstream's `pgo-profile summarize` printed nothing for a good profile (moose,
# 2026-12-05: 23703 functions, a top count of 361830369, and its output empty).
SHOW = 'exec "$(command -v llvm-profdata || xcrun --find llvm-profdata)" show "$0"'
# A Linux LTO build's linker flags, from CMake's first check on: lld, which upstream picks for the build itself
# (OptionsCommon.cmake) but not for CMake's first checks, which the container's ld.bfd fails on for want of an LLVM
# gold plugin (moose, 2026-12-05: "Could NOT find Threads"); and eager binding (`-z now`), without which an LTO build
# of WebKit on Linux is unsound: under LTO upstream defines HAVE_PRESERVE_MOST (WebKitCompilerFlags.cmake), fastMalloc
# and the rest of FastMalloc.h take the preserve_most calling convention on arm64, a caller keeps live values in
# x9-x15 across the call, and the first call of each through a lazily bound PLT runs glibc's resolver, which keeps
# only the argument registers (moose, 2026-12-05, N19: the measured jsc's Vector<Script>::reserveCapacity held
# newCapacity in x10 across fastMalloc@plt and crashed on the garbage; LD_BIND_NOW=1 ran the same binary; LLVM issue
# 105588 describes exactly this). Why no one else sees it: PRESERVE_MOST is empty but on aarch64 (Compiler.h), the
# definition needs clang and an LTO_MODE, which build-webkit passes none of by default, and on Ubuntu GCC links with
# `-z now` by default where clang does not (the SDK container, 2026-12-05: a hello world's dynamic section); Yocto's
# default LDFLAGS carry `-z relro -z now` too. So it takes clang, LTO and arm64 Linux at once. A plain jsc-release has
# no LTO and so no preserve_most. A Mac's ld64 links LTO itself and dyld binds eagerly.
LINK = " ".join('-DCMAKE_%s_LINKER_FLAGS="-fuse-ld=lld -Wl,-z,now"' % w for w in ("EXE", "SHARED", "MODULE"))
# The Linux measured build's LTO: full (the person, Q10; N19 investigated and kept, 2026-12-05).
LINUX_LTO = "-DLTO_MODE=full"
# The Mac's measured build: thin, upstream's default for a Release build (WK_DEFAULT_LTO_MODE in Source/WebKit/Configurations/
# Base.xcconfig), not the full LTO of Q10: at c192da3a a full-LTO link of WebKit.framework fails on `LTO codegen error:
# Linking globals named 'WKIdentityDocumentPresentmentError': symbol multiply defined!` (tolken, 2026-12-06 21:30, the
# aa A/A's measured build after a good instrumented build and collection; the class is compiled into two targets of
# WebKit.xcodeproj, which full LTO's one module cannot hold twice). Upstream's for the person to report (PLAN.md N26);
# full again when a full-LTO Release links at the tree measured.
MAC_LTO = "--lto-mode=thin"
# The Linux measured build builds no test program: under full LTO each of TestWebKitAPI's binaries and WebKitTestRunner
# is a link of most of WebKit again (moose, 2026-12-17, the Pi 5's A/A: libWPEWebKit-2.0.so took 80 minutes at one
# core and 54 GB, then TestWebCore another hour, with TestWebKit, TestJSC, TestJavaScriptCore, TestIPC,
# WebKitTestRunner and the two injected bundles still to link), and nothing runs them: the slot leaves them out
# (slot.LEFT_OUT). DEVELOPER_MODE stays on, so the library is built as it is in every other preset.
NO_TESTS = "-DENABLE_API_TESTS=OFF -DENABLE_LAYOUT_TESTS=OFF"


def root(preset, out):
    """The build's own directory, beside the plain preset's output: `<plain output>.pgo`."""
    output = webkit.output(preset, out)
    return (output[:-4] if output.endswith("-pgo") else output) + ".pgo"


def label(ws, preset, phase):
    return "%s:build:%s:%s" % (ws, preset.name, phase)


def phase(tasks, group, ws, preset):
    """The phase of the task re-entering `wk build <ws> <preset>`: the last word of its own label, the one task of its
    group that runs (each group of wk's runs one at a time, pueue.py). pueue gives a task its group (PUEUE_GROUP) and
    not its label or id, and `wk build` takes no phase: the label is what `wk status` shows, so it is the one name."""
    mine = [t.label.rsplit(":", 1)[1] for t in tasks.status() if t.group == group and t.state == seams.RUNNING
            and t.label.rsplit(":", 1)[0] == "%s:build:%s" % (ws.name, preset.name) and t.label.rsplit(":", 1)[1] in PHASES]
    if len(mine) != 1:
        die("no task of %s's group %s runs as %s:build:%s:<%s>, so this is not one of its PGO build's tasks"
            % (ws.name, group, ws.name, preset.name, "|".join(PHASES)))
    return mine[0]


def plain(preset, kind, board=None):
    p = webkit.resolve(preset.pgo, kind)
    return webkit.cross(p, board) if board else p


def instrumented(preset, kind, board=None):
    """The plain preset with profile generation, into `<products>-gen`; a profile-guided build (its `pgo`), as the measured
    one is: both apply wk's patches marked `For: pgo` (webkit.patches), which the collection between them reads too."""
    p = plain(preset, kind, board)
    if p.system == webkit.XCODE:
        return dataclasses.replace(p, pgo=preset.pgo, name=preset.name + "-gen", products=p.products + "-gen", flags=p.flags + ("ENABLE_LLVM_PROFILE_GENERATION=YES",))
    return dataclasses.replace(p, pgo=preset.pgo, name=preset.name + "-gen", products=p.products + "-gen", cmake="%s -DENABLE_LLVM_PROFILE_GENERATION=ON" % p.cmake)


def measured(preset, kind, pgo, profile, board=None):
    """The plain preset with the profile under `pgo` (a CMake build's one merged `profile`) and full LTO, into the PGO
    preset's products; on Linux without the test programs (NO_TESTS)."""
    p = plain(preset, kind, board)
    if p.system == webkit.XCODE:
        return dataclasses.replace(p, pgo=preset.pgo, name=preset.name, products=preset.products, flags=p.flags + (
            MAC_LTO, "WK_ENABLE_CLANG_PGO_USE=YES", "WK_COMPRESSED_OPTIMIZATION_PROFILE_FOLDER=%s/profiles/compressed" % pgo, SANDBOX_OFF))
    return dataclasses.replace(p, pgo=preset.pgo, name=preset.name, products=preset.products,
                               cmake=" ".join(filter(None, [p.cmake, "-DUSE_PGO_PROFILE=ON -DPGO_PROFILE_PATH=" + profile,
                                                            LINUX_LTO + " " + LINK + " " + NO_TESTS if p.kinds == webkit.LINUX else "-DLTO_MODE=full"])))


STEP = run.STEP     # one upstream command's shell line, the run's (K14)


class Build:
    def __init__(self, inv, ws, preset, board=None):
        """`preset`: the PGO preset, crossed for `board` (its Conf) when the build is for a bench board."""
        self.inv, self.m, self.ws, self.preset, self.conf, self.board = inv, inv.here, ws, preset, inv.fleet.here, board
        self.home, self.out, self.src = inv.wk_home, ws.path + "/build", ws.path + "/src"
        self.base = root(preset, self.out)
        self.kind = self.conf.kind
        self.gen, self.text, self.readings = instrumented(preset, self.kind, board), "", {}
        self.arms, self.rounds, self.names = [("A", ws)], 1, []     # as a suite's leg reads a run

    def say(self, text):
        sys.stdout.write(text + "\n")
        sys.stdout.flush()
        self.text += text + "\n"
        self.m.write(self.base + "/log", self.text)

    def step(self, step):
        """Run one upstream command, its output to its file and to the log; None, or why the build failed."""
        sh = ["sh", "-c", STEP, step.out] + step.argv
        argv = self.inv.driver(self.ws.driver, self.m).exec_argv(self.ws, sh, cwd=step.cwd, task=True) if step.cwd else sh
        r = self.m.run(argv, stream=True, timeout=VARS["wk_bench_timeout"], env=Ssh.of(self.board).env if self.board else None)
        out = self.m.read(step.out) or r.err
        self.text += out if out.endswith("\n") or not out else out + "\n"
        return logged("%s exited %d; " % (step.name or (step.argv[0] if step.cwd else " ".join(step.argv[:2])), r.rc), out, step.out) if r.rc else None

    def steps(self, steps):
        for step in steps:
            failed = self.step(step)
            if failed:
                return failed
        return None

    def build(self, preset, jobs):
        """One build of `preset`, recorded as `wk build` records it, in the checkout."""
        argv = webkit.recorded(preset, self.home, self.out, webkit.build_argv(preset, self.home, self.out, jobs))
        return suites.Step(argv, "%s/%s.out" % (self.base, preset.name), self.src)

    def sdk(self, argv):
        """`argv` in the cross SDK's environment, through upstream's helper, in the checkout: the SDK's own llvm-profdata
        (nativesdk-clang's, on the PATH its environment-setup gives), with the extras a cross build places, so the helper
        finds the SDK of the same hash and builds nothing."""
        return (["env"] + webkit.yocto_env(self.home, 1) + ["Tools/Scripts/cross-toolchain-helper", webkit.CROSS_TARGET + webkit.target(self.preset),
                                                           "--cross-toolchain-run-cmd"] + argv)

    def legs(self):
        """The collection's steps: for a Mac's port, upstream's collect-pgo-profiles of the plans under the instrumented
        products, into `profiles/` (which it insists on finding absent or empty); for jsc, one JetStream 3 run, merged; on
        a board, each plan's leg on the board with its profile directory cleared before and pulled back after, merged per
        plan, then the plans merged with their weights."""
        if self.board:
            return self.board_legs()
        gen = webkit.products(self.gen, self.out)
        out = []
        if self.gen.jsc_only:
            raw = "%s/jetstream3/raw" % self.base
            argv = ["env", "LLVM_PROFILE_FILE=%s/%s" % (raw, RAW_NAME)] + webkit.run_argv(self.gen, self.out, ["cli.js"])
            out.append(suites.Step(["sh", "-c", 'mkdir -p "$0"', raw], self.base + "/jetstream3/clear.out"))
            out.append(suites.Step(argv, self.base + "/jetstream3/out", "%s/cache/%s" % (self.home, suites.pinned("jetstream3"))))
            out.append(suites.Step(["sh", "-c", MERGE, raw + "/JavaScriptCore.profdata", raw], self.base + "/jetstream3/merge.out", self.src))
            return out
        profiles = self.base + "/profiles"
        custom = [w for plan, copy, _ in PLANS
                  for w in ["--benchmark-custom-options", plan, "timeout:" + TIMEOUT, SERVER] + (["local-copy:" + suites.payload(self, copy)] if copy else [])]
        return [suites.Step(["sh", "-c", 'rm -rf "$0"', profiles], self.base + "/clear.out"),
                suites.Step([COLLECT, "--run-benchmark-harness", suites.HARNESS, "--benchmarks"] + [plan for plan, _, _ in PLANS]
                            + ["--output-directory", profiles, "--compressed-profile-sub-path", "compressed/" + ARCH] + custom
                            + ["--build-directory", gen, "--browser", "minibrowser", "--platform", "osx"], self.base + "/collect.out", self.src)]

    def board_legs(self):
        built, out = slot.path(self.ws.name, self.gen.name), []
        for plan, copy, _ in PLANS:
            raw, at = "%s/%s/raw" % (self.base, plan), "%s/%s" % (BOARD_RAW, plan)
            env = dict(BOARD_ENV, LLVM_PROFILE_FILE=at + "/%m_pid%p.profraw")
            out.append(suites.Step(suites.typed(self, ["sh", "-c", 'rm -rf "$0" && mkdir -p "$0"', at]), "%s/%s/clear.out" % (self.base, plan),
                                   name="the clear of %s on %s" % (at, self.board.name)))
            out += suites.on_board(self, plan, copy, plan, built, TIMEOUT, env, ["--count", "1"])
            out.append(suites.Step(["sh", "-c", PULL, raw] + suites.typed(self, ["tar", "-cf", "-", "-C", at, "."]), "%s/%s/pull.out" % (self.base, plan),
                                   name="the pull of %s from %s" % (at, self.board.name)))
            out.append(suites.Step(self.sdk(["llvm-profdata", "merge", "--sparse", "--output", "%s/%s/%s.profdata" % (self.base, plan, plan), raw + "/*.profraw"]),
                                   "%s/%s/merge.out" % (self.base, plan), self.src))
        out.append(suites.Step(self.sdk(["llvm-profdata", "merge", "--sparse", "--output", self.base + "/merged.profdata"]
                                        + ["--weighted-input=%d,%s/%s/%s.profdata" % (weight, self.base, plan, plan) for plan, _, weight in PLANS]),
                               self.base + "/merge.out", self.src))
        return out

    def ready(self):
        """On a board, before the collection: the instrumented products deployed as their slot, then what the legs read
        synced there, as a bench's `ready`."""
        if not self.board:
            return []
        deploy = suites.Step(slot.deploy(webkit.products(self.gen, self.out), self.board, slot.path(self.ws.name, self.gen.name)),
                             self.base + "/deploy-gen.out", name="the deploy of %s to %s" % (self.gen.name, self.board.name))
        return [deploy] + suites.synced(self, suites.checkout(self, "Tools/Scripts"), *[suites.staged(self, copy) for _, copy, _ in PLANS if copy])

    def profiles(self):
        """The merged profiles the gate reads: [(framework, its .profdata)]."""
        if self.board:
            return [("WPE", self.base + "/merged.profdata")]
        if self.gen.jsc_only:
            return [("JavaScriptCore", "%s/jetstream3/raw/JavaScriptCore.profdata" % self.base)]
        return [(name, "%s/profiles/output/%s.profdata" % (self.base, name)) for name in VARS["wk_pgo_frameworks"]]

    def gate(self):
        """Each merged profile read back with llvm-profdata show: None, or why the profile is not one to build with
        (fewer functions than wk_pgo_functions, or a top count of zero: a throttled or covered browser's)."""
        bad = []
        for name, path in self.profiles():
            out = "%s/show-%s.out" % (self.base, name)
            failed = self.step(suites.Step(self.sdk(["llvm-profdata", "show", path]) if self.board else ["sh", "-c", SHOW, path], out, self.src))
            if failed:
                return failed
            found = dict(re.findall(r"^(Total functions|Maximum function count): (\d+)", self.m.read(out) or "", re.M))
            functions, top = int(found.get("Total functions", 0)), int(found.get("Maximum function count", 0))
            if functions <= VARS["wk_pgo_functions"] or top <= 0:
                bad.append("%s: %d functions counted (more than %d wanted), the top count %d" % (name, functions, VARS["wk_pgo_functions"], top))
            else:
                self.say("profile %s: %d functions counted, the top count %d" % (name, functions, top))
        return "; ".join(bad) or None

    def main(self, phase):
        """One of the three tasks' bodies: `phase` is gen, collect or use."""
        if phase != "gen":
            self.text = self.m.read(self.base + "/log") or ""
        self.head = "%s on %s: %s" % (label(self.ws.name, self.preset, phase), self.conf.name, {
            "gen": "a profile-guided build's instrumented build", "collect": "a profile-guided build's collection",
            "use": "a profile-guided build's measured build"}[phase])
        self.say(self.head)
        self.say("profiles in " + self.base)
        return {"gen": self.generate, "collect": self.collect, "use": self.use}[phase]()

    def jobs(self):
        driver = self.inv.driver(self.ws.driver, self.m)
        jobs = sizing.jobs(sizing.measure(self.m, driver.exec_argv(self.ws, sizing.PROBE)), self.preset.mb_per_job)
        self.say("%d jobs" % jobs)
        return jobs

    def fresh(self, preset):
        """A phase whose products carry no complete record starts from a clean products directory: the directory (the
        build's WEBKIT_OUTPUTDIR, which holds `wk-built`) removed when it is there and its record is not of this build (the
        products guard's judgement, webkit.current: this commit, wk's patches as they are), because it then holds what a
        failed or other attempt left, built with other flags, and upstream's incremental build does not recover from that
        (tolken, 2026-12-07 02:40, aa-tolken-a's mac-release-pgo:use, twice: Release-pgo had first served a full-LTO
        measured build, which left `testLibJSCToolsHelper_lto.o` a file, full LTO's object_path_lto, and the thin-LTO link
        then ended on "LLVM ERROR: Unexistent dir: '.../testLibJSCToolsHelper_lto.o'"; arm B's, which never saw full
        LTO, linked). A directory whose record is of this build is left to upstream's incremental build. None, or why not."""
        where = webkit.output(preset, self.out)
        if not self.m.exists(where):
            return None
        head = self.m.run(["git", "-C", self.src, "rev-parse", "HEAD"])
        if not head.ok:
            return "git rev-parse HEAD in %s exited %d: %s" % (self.src, head.rc, (head.err or head.out).strip())
        if self.current(preset, head.out.strip()):
            return None
        self.m.remove(where)
        self.say("removed %s: no complete record" % where)
        return None

    def current(self, preset, head=None):
        """The products of `preset` carry a complete record of this build (the products guard's judgement, webkit.current:
        this commit, wk's patches as they are, the configuration as it is): they are built."""
        if head is None:
            r = self.m.run(["git", "-C", self.src, "rev-parse", "HEAD"])
            if not r.ok:
                return False
            head = r.out.strip()
        return webkit.current(webkit.record(self.m.read(webkit.built(preset, self.out))), head, preset, webkit.configuration(preset, self.home, self.out))

    def done(self):
        """The measured build's preset: the plain one with the merged profile and full LTO (measured), as the use phase
        builds and records it."""
        return measured(self.preset, self.kind, self.base, self.profiles()[0][1], self.board)

    def generate(self):
        self.say("phase 1, the instrumented build: " + self.gen.name)
        failed = self.fresh(self.gen) or self.step(self.build(self.gen, self.jobs()))
        if failed:
            return self.end(["NOT BUILT: " + failed], 1)
        return self.end(["instrumented: %s; the collection follows (%s)" % (webkit.products(self.gen, self.out), label(self.ws.name, self.preset, "collect"))], 0)

    def collect(self):
        self.say("phase 2, the collection" + (" on " + self.board.name if self.board else ""))
        machine = self.board or self.conf
        if self.board:
            want = run.image_of(self.inv, self.board, self.ws)
            if want:
                _, failed = run.on_image(self.inv, self.board, want, self.say)
                if failed:
                    return self.end(["NOT BUILT: " + failed], 1)
            unheld = run.hold(self.inv, self.board)
            if unheld:
                return self.end(["NOT BUILT: " + unheld], 1)
            self.say("holds %s (%s)" % (self.board.name, guards.HOLD))
        try:
            failed = self.steps(self.ready())
            if failed:
                return self.end(["NOT BUILT: " + failed], 1)
            # A benchmark's task's start, waits and all (tolken, 2026-12-06: read without them, a collection right after
            # its 45-minute instrumented build ended at once on "thermal: the pressure is Moderate", which the rest ends).
            _, found = run.start(self.inv, machine, lambda which=lambda g: True: guards.read(
                self.inv, machine, self.ws, self.gen, task=True, which=which), self.say)
            self.m.write(self.base + "/guards.json", json.dumps({row.name: [row.status, row.detail] for _, row in found}, indent=1) + "\n")
            bad = ["%s: %s" % (row.name, row.detail) for _, row in found if row.status != OK]
            if bad:
                return self.end(["NOT BUILT: the collection needs the machine as a benchmark does, and " + "; ".join(bad)], 1)
            failed = self.steps(self.legs()) or self.gate()
            if failed:
                return self.end(["NOT BUILT: " + failed], 1)
            failed = self.step(suites.Step(["python3", "-I", "-c", SHA] + [path for _, path in self.profiles()], self.base + "/profile.sha256"))
            if failed:
                return self.end(["NOT BUILT: " + failed], 1)
            # What the profile is of: the instrumented products' record, so that a chain typed again resumes at the measured
            # build only while those products stand (K21c).
            self.m.write(self.base + "/collected", self.m.read(webkit.built(self.gen, self.out)) or "")
            return self.end(["collected: %s; the measured build follows (%s)" % (self.recorded(), label(self.ws.name, self.preset, "use"))], 0)
        finally:
            for name, said in guards.fix(self.inv, machine, "restore"):
                self.say("restores the %s: %s" % (name, said))
            if self.board:
                self.say(self.unslot())
                self.say(run.release(self.inv, self.board))

    def unslot(self):
        """The instrumented slot removed from the board, the collection over, whatever its end: nothing but the collection
        runs it, a chain typed again deploys it anew, and two arms' would fill the Pi 5's /data (5.8 GB) beside the measured
        slots (2026-12-15: "No space left on device" in the second arm's deploy); the line that says so."""
        gen = slot.path(self.ws.name, self.gen.name)
        try:
            for path in (gen, gen + ".part"):
                self.inv.machine(self.board.name).remove(path)
            return "removes %s from %s" % (gen, self.board.name)
        except Unreachable:
            return "cannot remove %s from %s, which does not answer ssh: the next deploy of it replaces it" % (gen, self.board.name)

    def resume(self):
        """The phase a chain typed again starts at (PLAN.md K21c, the second half; a chain whose measured build is made
        and recorded is not typed again at all, wk.cmd.build.already, and its instrumented tree is gone): `use` where the instrumented products
        are of this commit with wk's patches as they are and the instrumented build's configuration as it is (a record
        from before configurations were written, or of other flags, is not: moose 2026-12-16, TOOLING-ISSUES.md 22) and
        the collection's profile is recorded of those products (`collected`, written at its end); `collect` where the
        instrumented products alone are; else `gen`. A phase that failed leaves no such record, so nothing of its own is
        reused."""
        gen = self.m.read(webkit.built(self.gen, self.out))
        if webkit.record(gen) is None:
            return "gen"
        head = self.m.run(["git", "-C", self.src, "rev-parse", "HEAD"])
        if not head.ok or not webkit.current(webkit.record(gen), head.out.strip(), self.preset, webkit.configuration(self.gen, self.home, self.out)):
            return "gen"
        if self.recorded() and self.m.read(self.base + "/collected") == gen:
            return "use"
        return "collect"

    def recorded(self):
        """The profiles' line of `wk-built`, from what the collection kept: `profile <file>:<sha256> ...`, or None."""
        lines = [line.split() for line in (self.m.read(self.base + "/profile.sha256") or "").splitlines()]
        found = ["%s:%s" % (words[1].rsplit("/", 1)[-1], words[0]) for words in lines if len(words) == 2]
        return "profile " + " ".join(found) if found else None

    def use(self):
        self.say("phase 3, the measured build: " + self.preset.name)
        profile = self.recorded()
        if profile is None:
            return self.end(["NOT BUILT: %s/profile.sha256 names no profile: the collection (%s) did not end well"
                             % (self.base, label(self.ws.name, self.preset, "collect"))], 1)
        done = self.done()
        failed = self.fresh(done)
        if not failed and self.current(done):
            # Products built and recorded are deployed as they stand: a use typed again after its deploy failed (moose,
            # 2026-12-18 00:59, the board's disk full) ran upstream's incremental build, whose cmake rewrote BuildRevision.h
            # (configure_file, Source/WebKit/PlatformWPE.cmake), and two objects and the full-LTO link, 80 minutes, ran again.
            self.say("the measured products stand, recorded of this commit: nothing is built anew")
        else:
            failed = failed or self.step(self.build(done, self.jobs()))
        if failed:
            return self.end(["NOT BUILT: " + failed], 1)
        # The profile's line once: a use typed again after its deploy failed (moose, 2026-12-18: the board's disk full)
        # builds nothing anew and records the same profile, and the record is read to the byte against the slot's.
        built = webkit.built(done, self.out)
        text = self.m.read(built) or ""
        if profile not in text.splitlines():
            self.m.write(built, text + profile + "\n")
        failed = self.smoke(done)
        if not failed and self.board:
            failed = self.step(suites.Step(slot.deploy(webkit.products(done, self.out), self.board, slot.path(self.ws.name, done.name)),
                                           self.base + "/deploy.out", name="the deploy of %s to %s" % (done.name, self.board.name)))
        if failed:
            return self.end(["NOT BUILT: " + failed], 1)
        # The instrumented tree is the collection's alone, and the measured build is made of what it collected: it goes (on
        # tolken, 2026-12-10, each arm's Release-gen held 32 to 34 GB until the workspace was removed, and the data volume
        # filled; extra-tooling-issues.md 6). A chain typed again at this commit is built already (wk.cmd.build.already).
        gen = webkit.output(self.gen, self.out)
        self.m.remove(gen)
        return self.end(["built: %s, %s" % (webkit.products(self.preset, self.out), profile)]
                        + (["deployed: %s on %s" % (slot.path(self.ws.name, done.name), self.board.name)] if self.board else [])
                        + ["removed: %s, the instrumented tree, which the measured build no longer needs" % gen], 0)

    def smoke(self, done):
        """The measured jsc run once (`-e 1`): a build that crashes is NOT BUILT here, not a leg's failure (moose,
        2026-12-05: the first full-LTO jsc-release-pgo crashed in its argument parsing). A port's browser is not run."""
        if not done.jsc_only:
            return None
        failed = self.step(suites.Step(webkit.run_argv(done, self.out, ["-e", "1"]), self.base + "/smoke.out", self.src))
        return "the measured jsc crashes: " + failed if failed else None

    def end(self, lines, code):
        summary = "\n".join([self.head] + lines + ["directory: " + self.base]) + "\n"
        self.m.write(self.base + "/summary.txt", summary)
        for line in summary.splitlines():
            self.say(line)
        return code

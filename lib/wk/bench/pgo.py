"""A profile-guided build (PLAN.md, K20; the person, 2026-12-04: "all perf builds should be pgo builds"): `wk build <ws>
<preset>` of a PGO preset (webkit.PRESETS, a row whose `pgo` names the plain preset it instruments), re-entered in the
task `wk build` queued, is three phases of upstream commands, one task in the build group:

  1. instrumented: the plain preset built with profile generation (`ENABLE_LLVM_PROFILE_GENERATION=YES` for Xcode,
     `-DENABLE_LLVM_PROFILE_GENERATION=ON` for CMake) into products of its own, `<products>-gen`, so a killed build
     re-runs where it stopped;
  2. collection: for a port, upstream's own `Tools/Scripts/collect-pgo-profiles` (the person, 2026-12-05: "PGO when
     using the upstream collection script is very significant, and works already. You shouldn't need to do anything
     special, it's already shipping"; the previous tree's build/mac-pgo.sh ran it too), one command under the
     instrumented products: run-benchmark's speedometer3, jetstream3 and motionmark plans once each with
     `--generate-pgo-profiles` (the driver clears `/private/tmp/WebKitPGO`, the path the instrumented frameworks
     compile in, before a plan and copies the profiles into the plan's directory after it), `pgo-profile merge` per
     plan, `pgo-profile combine` of the plans (weights 0.6, 0.2, 0.2) and `pgo-profile compress` into the folder the
     build reads. wk hands it what a `wk bench` leg runs with, as `--benchmark-custom-options`: the pinned payloads
     (`local-copy`), `timeout` 7200 (an instrumented run is several times slower, and is not timed), the built-in
     http server; and run-benchmark through lib/wk/bench/pgo_run_benchmark.py (upstream's harness hook: the
     minibrowser driver does not name the profile directories, N21). For jsc, which upstream collects nothing for,
     JetStream 3's cli.js once in the shell with `LLVM_PROFILE_FILE`, merged by llvm-profdata. Then `llvm-profdata
     show` of each framework's profile is read back as the gate the previous tree kept: more than wk_pgo_functions
     functions counted, the top count above zero (a throttled or covered browser profiles the wrong code and writes
     every file the build expects);
  3. measured: the plain preset built with the profile and full LTO (the person, Q10: full LTO, otherwise upstream's
     defaults: `--lto-mode=full WK_ENABLE_CLANG_PGO_USE=YES WK_COMPRESSED_OPTIMIZATION_PROFILE_FOLDER=<pgo>/compressed`
     for Xcode, `-DLTO_MODE=full -DUSE_PGO_PROFILE=ON -DPGO_PROFILE_PATH=<merged>` for CMake), into the PGO preset's
     products, recorded in `wk-built` as any build.

The collection reads the benchmark guards first, as a benchmark's task does at its start (a profile counts, it does
not time, so the waits are not waited for, and the fixes run): one bad ends the build NOT BUILT, naming it. Everything
lands under `<ws>/build/<the plain output>.pgo/`: `log`, `summary.txt`, the builds' outputs; for a port `profiles/`,
collect-pgo-profiles' output directory (`<plan>/`: the run's outputs, its profiles and merged `<Framework>.profdata`;
`output/`: the combined profiles; `compressed/<arch>/`); for jsc `jetstream3/` (the run's output and `raw/`, its
profile and the merged `JavaScriptCore.profdata`)."""

import dataclasses
import json
import os
import re
import sys

from wk import webkit
from wk.bench import guards, suites
from wk.core.act import logged
from wk.core.hooks import OK
from wk.core.vars import VARS
from wk.tasks import sizing

COLLECT = "Tools/Scripts/collect-pgo-profiles"
# run-benchmark as collect-pgo-profiles runs it, through wk's own harness (its docstring: the minibrowser driver names
# no profile directories, N21); the checkout is the step's working directory, which the harness reads.
HARNESS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pgo_run_benchmark.py")
TIMEOUT = "7200"
# collect-pgo-profiles asks run-benchmark for the twisted http server, which the Mac's python has not (tolken,
# 2026-12-05: "No module named 'twisted'"); a `wk bench` leg runs run-benchmark's built-in one, so a collection does too.
SERVER = "http-server-type:builtin"
# The measured Xcode build's "Copy Profiling Data" phases (bmalloc's, WTF's, JavaScriptCore's; bmalloc's
# Scripts/copy-profiling-data.py) read `<folder>/<arch>/<Framework>.profdata.compressed` under Xcode's script sandbox,
# whose declared inputs name arm64e and x86_64 alone, so an arm64 build's read is denied (the previous tree's
# build/mac-pgo.sh found it); that build runs its scripts unsandboxed, as libJavaScriptCore's own xcconfig has them.
SANDBOX_OFF = "ENABLE_USER_SCRIPT_SANDBOXING=NO"
# A port's plans, as upstream's pgo-profile weights them, with the pinned payload each is given (None: the plan pins its
# own); a jsc build profiles JetStream 3 in the shell.
PLANS = (("speedometer3", "speedometer3"), ("jetstream3", "jetstream3"), ("motionmark", None))
ARCH = "arm64"
# The jsc leg's profile name: the framework first, as upstream's merge resolves it; no `%c` (Darwin's compiled-in names
# have it: continuous mode, which on Linux needs runtime counter relocation the build lacks, and the runtime then
# writes nothing: "Neither __llvm_profile_counter_bias nor __llvm_profile_bitmap_bias is defined", moose 2026-12-05).
RAW_NAME = "JavaScriptCore_%m_pid%p.profraw"
# Upstream's CMake hands its PGO compile option to every language of a library target, and swiftc refuses
# `-fprofile-generate` (moose, 2026-12-05: WTF's Swift module ended the instrumented build). Upstream met none of it:
# its CMake PGO (2026-04-10) predates WTF's Swift sources on Linux (2026-11-24, on by default where a Swift 6.3
# toolchain is found). The person's call (N18, 2026-12-05): no upstream fix; a CMake PGO build leaves out the two
# prototype features that pull Swift in, in both of its builds alike, so the measured code is the instrumented code;
# neither is JavaScriptCore's.
SWIFT_OFF = "-DENABLE_BACK_FORWARD_LIST_SWIFT=OFF -DENABLE_IPC_TESTING_SWIFT=OFF"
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
# The Linux measured build's LTO: full (the person, Q10; N19 investigated and kept, 2026-12-05). The Mac's measured
# build keeps --lto-mode=full.
LINUX_LTO = "-DLTO_MODE=full"


def root(preset, out):
    """The build's own directory, beside the plain preset's output: `<plain output>.pgo`."""
    output = webkit.output(preset, out)
    return (output[:-4] if output.endswith("-pgo") else output) + ".pgo"


def plain(preset, kind):
    return webkit.resolve(preset.pgo, kind)


def instrumented(preset, kind):
    """The plain preset with profile generation, into `<products>-gen`."""
    p = plain(preset, kind)
    if p.system == webkit.XCODE:
        return dataclasses.replace(p, name=preset.name + "-gen", products=p.products + "-gen", flags=p.flags + ("ENABLE_LLVM_PROFILE_GENERATION=YES",))
    return dataclasses.replace(p, name=preset.name + "-gen", products=p.products + "-gen", cmake="%s -DENABLE_LLVM_PROFILE_GENERATION=ON %s" % (p.cmake, SWIFT_OFF))


def measured(preset, kind, pgo):
    """The plain preset with the profile under `pgo` and full LTO, into the PGO preset's products."""
    p = plain(preset, kind)
    if p.system == webkit.XCODE:
        return dataclasses.replace(p, name=preset.name, products=preset.products, flags=p.flags + (
            "--lto-mode=full", "WK_ENABLE_CLANG_PGO_USE=YES", "WK_COMPRESSED_OPTIMIZATION_PROFILE_FOLDER=%s/profiles/compressed" % pgo, SANDBOX_OFF))
    return dataclasses.replace(p, name=preset.name, products=preset.products,
                               cmake=" ".join(filter(None, [p.cmake, "-DUSE_PGO_PROFILE=ON -DPGO_PROFILE_PATH=%s/jetstream3/raw/JavaScriptCore.profdata" % pgo,
                                                            SWIFT_OFF, LINUX_LTO + " " + LINK if p.kinds == webkit.LINUX else "-DLTO_MODE=full"])))


class Build:
    def __init__(self, inv, ws, preset):
        self.inv, self.m, self.ws, self.preset, self.conf = inv, inv.here, ws, preset, inv.fleet.here
        self.home, self.out, self.src = inv.wk_home, ws.path + "/build", ws.path + "/src"
        self.base = root(preset, self.out)
        self.kind = self.conf.kind
        self.gen, self.text, self.readings = instrumented(preset, self.kind), "", {}
        self.arms, self.rounds, self.names = [("A", ws)], 1, []     # as a suite's leg reads a run

    def say(self, text):
        sys.stdout.write(text + "\n")
        sys.stdout.flush()
        self.text += text + "\n"
        self.m.write(self.base + "/log", self.text)

    def step(self, step):
        """Run one upstream command, its output to its file and to the log; None, or why the build failed."""
        sh = ["sh", "-c", 'mkdir -p "${0%/*}" && exec "$@" > "$0" 2>&1', step.out] + step.argv
        argv = self.inv.driver(self.ws.driver, self.m).exec_argv(self.ws, sh, cwd=step.cwd, task=True) if step.cwd else sh
        r = self.m.run(argv, stream=True, timeout=VARS["wk_bench_timeout"])
        out = self.m.read(step.out) or r.err
        self.text += out if out.endswith("\n") or not out else out + "\n"
        sys.stdout.write(out)
        return logged("%s exited %d; " % (step.argv[0] if step.cwd else " ".join(step.argv[:2]), r.rc), out, step.out) if r.rc else None

    def steps(self, steps):
        for step in steps:
            failed = self.step(step)
            if failed:
                return failed
        return None

    def build(self, preset, jobs):
        """One build of `preset`, recorded as `wk build` records it, in the checkout."""
        argv = webkit.recorded(preset, self.out, webkit.build_argv(preset, self.home, self.out, jobs))
        return suites.Step(argv, "%s/%s.out" % (self.base, preset.name), self.src)

    def legs(self):
        """The collection's steps: for a port, upstream's collect-pgo-profiles of the plans under the instrumented
        products, into `profiles/` (which it insists on finding absent or empty); for jsc, one JetStream 3 run, merged."""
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
        custom = [w for plan, copy in PLANS
                  for w in ["--benchmark-custom-options", plan, "timeout:" + TIMEOUT, SERVER] + (["local-copy:" + suites.payload(self, copy)] if copy else [])]
        return [suites.Step(["sh", "-c", 'rm -rf "$0"', profiles], self.base + "/clear.out"),
                suites.Step([COLLECT, "--run-benchmark-harness", HARNESS, "--benchmarks"] + [plan for plan, _ in PLANS]
                            + ["--output-directory", profiles, "--compressed-profile-sub-path", "compressed/" + ARCH] + custom
                            + ["--build-directory", gen, "--browser", "minibrowser", "--platform", "osx"], self.base + "/collect.out", self.src)]

    def profiles(self):
        """The merged profiles the gate reads: [(framework, its .profdata)]."""
        if self.gen.jsc_only:
            return [("JavaScriptCore", "%s/jetstream3/raw/JavaScriptCore.profdata" % self.base)]
        return [(name, "%s/profiles/output/%s.profdata" % (self.base, name)) for name in VARS["wk_pgo_frameworks"]]

    def gate(self):
        """Each merged profile read back with llvm-profdata show: None, or why the profile is not one to build with
        (fewer functions than wk_pgo_functions, or a top count of zero: a throttled or covered browser's)."""
        bad = []
        for name, path in self.profiles():
            out = "%s/show-%s.out" % (self.base, name)
            failed = self.step(suites.Step(["sh", "-c", SHOW, path], out, self.src))
            if failed:
                return failed
            found = dict(re.findall(r"^(Total functions|Maximum function count): (\d+)", self.m.read(out) or "", re.M))
            functions, top = int(found.get("Total functions", 0)), int(found.get("Maximum function count", 0))
            if functions <= VARS["wk_pgo_functions"] or top <= 0:
                bad.append("%s: %d functions counted (more than %d wanted), the top count %d" % (name, functions, VARS["wk_pgo_functions"], top))
            else:
                self.say("profile %s: %d functions counted, the top count %d" % (name, functions, top))
        return "; ".join(bad) or None

    def main(self):
        driver = self.inv.driver(self.ws.driver, self.m)
        jobs = sizing.jobs(sizing.measure(self.m, driver.exec_argv(self.ws, sizing.PROBE)), self.preset.mb_per_job)
        head = "%s:build:%s on %s: a profile-guided build, %d jobs" % (self.ws.name, self.preset.name, self.conf.name, jobs)
        self.say(head)
        self.say("profiles in " + self.base)
        self.say("phase 1, the instrumented build: " + self.gen.name)
        failed = self.step(self.build(self.gen, jobs))
        if failed:
            return self.end(head, ["NOT BUILT: " + failed], 1)
        self.say("phase 2, the collection")
        for name, said in guards.fix(self.inv, self.conf):
            self.say("sets the %s: %s" % (name, said))
        found = guards.read(self.inv, self.conf, self.ws, self.gen, task=True, which=lambda g: not g.waits)
        self.m.write(self.base + "/guards.json", json.dumps({row.name: [row.status, row.detail] for _, row in found}, indent=1) + "\n")
        bad = ["%s: %s" % (row.name, row.detail) for _, row in found if row.status != OK]
        if bad:
            return self.end(head, ["NOT BUILT: the collection needs the machine as a benchmark does, and " + "; ".join(bad)], 1)
        failed = self.steps(self.legs()) or self.gate()
        if failed:
            return self.end(head, ["NOT BUILT: " + failed], 1)
        self.say("phase 3, the measured build: " + self.preset.name)
        done = measured(self.preset, self.kind, self.base)
        failed = self.step(self.build(done, jobs)) or self.smoke(done)
        if failed:
            return self.end(head, ["NOT BUILT: " + failed], 1)
        return self.end(head, ["built: " + webkit.products(self.preset, self.out)], 0)

    def smoke(self, done):
        """The measured jsc run once (`-e 1`): a build that crashes is NOT BUILT here, not a leg's failure (moose,
        2026-12-05: the first full-LTO jsc-release-pgo crashed in its argument parsing). A port's browser is not run."""
        if not done.jsc_only:
            return None
        failed = self.step(suites.Step(webkit.run_argv(done, self.out, ["-e", "1"]), self.base + "/smoke.out", self.src))
        return "the measured jsc crashes: " + failed if failed else None

    def end(self, head, lines, code):
        summary = "\n".join([head] + lines + ["directory: " + self.base]) + "\n"
        self.m.write(self.base + "/summary.txt", summary)
        for line in summary.splitlines():
            self.say(line)
        return code

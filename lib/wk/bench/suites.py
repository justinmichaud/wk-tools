"""The suites `wk bench` runs, as a table (PLAN.md, Track K): a new suite is a row. A row names where the suite runs, the
build it measures (a jsc preset, the shell's; or a port's, a browser's), the preset it measures by default, the legs one
run of it is, what follows them, and which of their outputs is the result.

What runs is upstream's, as upstream runs it; wk adds the guards around it (lib/wk/bench/run.py) and nothing between.
A run is legs: one upstream run of one arm each, which a reading of the guards follows. In an A/B the legs alternate
between outer upstream runs (the person, 2026-12-04: "WebKit should alternate, but run-benchmark isn't the place to do
it; multiple run-benchmark runs should be stitched together"): `--rounds` rounds of one leg per arm, the order flipped
each round (A B, B A, A B, ...) so drift cancels instead of landing on one arm; alone, `--rounds` legs of the one arm.
- micro: one leg, `Tools/Scripts/run-jsc-benchmarks --outer <rounds> --microbenchmarks`, given one jsc, or A's and B's
  in an A/B, which it runs interleaved in random order itself. Its report (`<base>_report.txt`: each benchmark's mean
  and 95% interval per VM, and "definitely" faster or slower where they do not overlap) is the result. Of jsc-release
  by default, and on a server it reads the products guard alone (`guarded`).
- js2, js3: run-jsc-benchmarks runs neither JetStream (its suites are SunSpider, V8, Kraken, Octane, JSBench, the
  microbenchmarks and a few more), and run-benchmark runs them only in a browser. So a leg is JetStream's own shell
  runner, `cli.js` in jsc, from A's checkout for JetStream 2 and from its own repository at the bench role's pin for
  JetStream 3 (which no checkout holds), of the subtests named after `--` where some are (`tests`). Alone, each leg's
  score line is the result. In an A/B each leg dumps its
  results in run-benchmark's JSON (JetStream's own flag) and `Tools/Scripts/compare-results -a <A's> -b <B's>` over
  every leg's file (it pools the files' iterations itself, benchmark_json_merge, and runs Welch's t over them: each
  mean, the p-value, "Results ARE (NOT) significant") is the result. compare-results runs on the server itself, with
  the scipy the bench role gives it.
- sp2, sp3, motionmark: a leg is `Tools/Scripts/run-benchmark --plan <plan> --browser minibrowser --platform osx` of
  the arm's products (MiniBrowser.app and its frameworks), from A's checkout, as a task of the logged-in session's
  pueued, at the plan's own count (its iterations restart the browser each; 4 for Speedometer, 3 for MotionMark), with
  `--diagnose-directory <leg>/diagnose`, where upstream keeps a failure's diagnostics (and which it lists after each
  iteration: with no directory it crashes, WebKit bug 292793). run-benchmark runs through wk's harness (HARNESS), as a
  PGO collection's does, which takes no screenshot: upstream's wants pueued's Screen Recording (K22). Speedometer 3's
  plan names a moving branch, so the leg is given
  `--local-copy` of the bench role's pinned copy (wk_speedometer3): every leg of both arms sees one revision, and no
  leg clones over the network; Speedometer 2's and MotionMark's plans pin their payloads themselves. Its JSON to
  `<leg>/result.json`. Alone, `run-benchmark --read-results-json` of each leg's is the result (upstream's own table of
  the plan's metrics); in an A/B, compare-results of A's legs and B's.

On a bench board (`--on <board>`, PLAN.md K21b-6) every suite measures the slots of a board preset (wpe-release-pgo on a
64-bit board, wpe-release on a 32-bit one: the workspace's cross build deployed by `wk build <ws> <preset> --on <board>`:
its bin/jsc and its MiniBrowser), and the
upstream commands are the same, typed from the board's builder: the task runs on the builder, outside the workspace's
container, whose ssh has no tailnet host keys (as the slot's deploy, slot.py). Before the first leg the board is given
what its legs read (`ready`), by rsync over wk's ssh: A's Tools/Scripts into /var/wk/tools/<ws>/ (`--delete`, but not
webkitpy's autoinstalled packages, which are the board's own: they are keyed by the machine's architecture), and a
pinned payload into /var/wk/payloads/<name>-<commit>/ (rsync's quick check makes an unchanged one a no-op).
- sp2, sp3, motionmark: upstream's run-benchmark run on the board, `--browser minibrowser-wpe --platform linux`, from the
  synced Tools/Scripts, in a directory of the leg's on the board where no Tools/Scripts/run-minibrowser is (the linux
  driver looks for that first, from the current directory, then for MiniBrowser on PATH, which is the slot's bin/ first);
  with the slot's environment (slot.env) and weston's socket (slot.WESTON), `--timeout wk_bench_timeout` (a plan's own,
  600 s for Speedometer, is a desktop's), its JSON then read back with `cat` into the leg's result.json on the builder.
  Not through wk's harness: the linux driver takes no screenshot (it keeps BrowserDriver's, which does nothing) and a
  benchmark needs no profile directory, so the board runs upstream's script and nothing of wk's. The binary a launch maps
  is read by the `binary` guard after the leg, when the browser has closed (no hook of upstream's script runs wk's code
  on the board): the `products` guard is what ties the slot to the build.
- js2, js3: cli.js in the slot's jsc, as on Linux, in the payload synced to the board (JetStream 2 from A's checkout,
  synced beside its Tools/Scripts). On a 32-bit board (arch=armhf) JetStream 3's WebAssembly SIMD subtests, which a
  32-bit JSC does not run, are left out on both arms: cli.js has no exclusion, so `ready` asks A's jsc for the default
  list (`--dump-test-list`) and each leg is given the rest by `--test=`.
- micro: run-jsc-benchmarks' own remote mode, `--remote <user>@<board>` with wk's ssh options, on the builder, the VMs
  not copied (`--dont-copy-vms`: its copy bundles a VM with the builder's ldd, which reads the builder's libraries, not
  the image's). It resolves each VM on the machine it runs on (Pathname#realpath, even with --dont-copy-vms) and runs that
  path on the board, so the VM is each arm's products on the builder, and `ready` makes that path on the board a link to
  the arm's slot, and writes the ~/.bencher its remote mode reads (`tempPath`)."""

import dataclasses
import json
import os
import random
import re
import shlex
from typing import Callable

from wk import webkit
from wk.bench import slot
from wk.core.act import die
from wk.core.conf import THE
from wk.core.machine import Ssh
from wk.core.vars import VARS

JSC, PORT = "jsc", "port"
# Upstream's run-benchmark through wk's own harness (its docstring: the minibrowser driver names its profile
# directories and takes no screenshot), for a browser leg and a PGO collection alike; the checkout is the step's
# working directory, which the harness reads.
HARNESS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "harness.py")
COMPARE = "Tools/Scripts/compare-results"


# The payloads a checkout does not hold, which the bench role fetches at their pins (wk_<name>: its commit and its
# archive's sha256) into the wk home's cache, each as `<name>-<commit>`.
PAYLOADS = ("jetstream3", "speedometer3")


def pinned(name):
    """The bench role's directory name of the payload `name` under the wk home's cache."""
    return "%s-%s" % (name, VARS["wk_" + name]["commit"])


def payload(run, name):
    return "%s/%s" % (PAYLOADS_ON_BOARD, pinned(name)) if run.board else "%s/cache/%s" % (run.home, pinned(name))


def board_preset(board):
    """The preset every suite measures on a bench board by default: the profile-guided build on a 64-bit board (PLAN.md
    K21b-7), the plain one on a 32-bit board (the person, Q14: "PGO is only needed for 64-bit")."""
    return "wpe-release-pgo" if webkit.wide(board) else "wpe-release"


# A bench board's side (PLAN.md K21b-6).
TOOLS, PAYLOADS_ON_BOARD, LEGS, BENCHER = "/var/wk/tools", "/var/wk/payloads", "/var/wk/bench", "/var/wk/bencher"
# The image's own PATH, after the slot's bin/.
PATH = "/usr/local/bin:/usr/bin:/bin:/usr/local/sbin:/usr/sbin:/sbin"
# JetStream 3's subtests built for WebAssembly SIMD, which a 32-bit JSC does not run, each a default-tagged test of the
# pinned JetStream (wk_jetstream3, JetStreamDriver.js read at 06785cf861ac on 2026-12-06): the old tree's list
# (origin/main bench/subtest-exclusions.conf). transformersjs-whisper-wasm and tfjs-wasm-simd use SIMD too, and are not
# default: no leg runs them.
SIMD = ("argon2-wasm", "dotnet-aot-wasm", "dotnet-interp-wasm", "transformersjs-bert-wasm")


def board(run):
    return Ssh.of(run.board)


def typed(run, argv, cwd=None, env=None):
    """The argv, on the builder, that types `argv` on the run's board (in `cwd`, with `env`), over wk's ssh."""
    return board(run).argv(argv, cwd, env)


def there(run, name):
    """The directory a leg named `name` writes in on the board."""
    return "%s/%s/%s/%s" % (LEGS, run.ws.name, os.path.basename(run.base), name)


def tools(run):
    """A's checkout as the board holds it: its Tools/Scripts and what a suite reads of it."""
    return "%s/%s" % (TOOLS, run.ws.name)


def rsync(run, source, to):
    """The tree `source` on the builder made `to` on the board: rsync over wk's ssh options, from the builder."""
    return ["rsync", "-a", "--delete", "--mkpath", "--exclude=__pycache__", "--exclude=/libraries/autoinstalled/", "-e", shlex.join(board(run).command),
            source + "/", "%s:%s/" % (board(run).to, to)]


def synced(run, *trees):
    """The steps that sync `trees`, each (its path on the builder, its path on the board)."""
    return [Step(rsync(run, source, to), "%s/ready/%s.out" % (run.base, os.path.basename(to)), name="rsync of %s to %s" % (source, run.board.name))
            for source, to in trees]


def checkout(run, sub):
    """(A's `sub` on the builder, on the board)."""
    return run.arms[0][1].path + "/src/" + sub, tools(run) + "/" + sub


def staged(run, name):
    """(The pinned payload `name` on the builder, on the board)."""
    return "%s/cache/%s" % (run.home, pinned(name)), payload(run, name)


def ready(*parts):
    """The steps before the first leg on a board, each part a function of the run giving some; none elsewhere."""
    return lambda run: [step for part in parts for step in part(run)] if run.board else []


@dataclasses.dataclass(frozen=True)
class Step:
    """One upstream command: its argv, the file its output goes to, and the directory it runs in through the workspace's
    driver; with no `cwd` it runs on the server itself. `json`: the file that gets the JSON line it printed. `name`: what
    a failure calls it, where its first words do not say (ssh to a board)."""
    argv: list
    out: str
    cwd: str = None
    json: str = None
    name: str = None


@dataclasses.dataclass(frozen=True)
class Leg:
    """One upstream run of one arm (`letter`), which a reading of the guards follows: its steps, which write under
    `<run>/<name>/`, and `json`, the file it keeps for what follows the legs (None where nothing does)."""
    name: str
    letter: str
    steps: list
    json: str = None
    warm: bool = False     # a warm-up leg: run, read, never a result, never void (K21b-16)

    def dir(self, run):
        return "%s/%s" % (run.base, self.name)


def alternating(one):
    """The legs of a run: on a board, first one warm-up leg per arm, B then A, run and discarded (K21b-16: a board's
    first leg after a pause or a reboot reads high, the Pi 5's sp2 at 51.0 then 45.7, a cold SoC's SDRAM refresh, and
    with the order flipped it would land on A alone; the warm-up also fills the page cache with both slots and the
    payload, and brings the board into its temperature band; a Mac's and a Linux server's A/As read not significant
    without one, so they keep every leg); then `--rounds` rounds of one leg per arm by `one(run, name, letter, ws)`, the
    arms' order flipped every round (A B, B A, ...); alone, a leg a round."""
    def legs(run):
        out = [dataclasses.replace(one(run, "0-%s" % letter, letter, ws), json=None, warm=True) for letter, ws in run.arms[::-1]] if run.board else []
        arms = dict(run.arms)
        for i, letters in enumerate(order(run.base, run.rounds), 1):
            for letter in letters:
                if letter in arms:
                    out.append(one(run, "%d-%s" % (i, letter), letter, arms[letter]))
        return out
    return legs


def order(base, rounds):
    """The arms' order of each round: each pair of rounds is AB BA or BA AB, drawn from the run's name (`base`: the same
    run, the same order, and the record says which), so that linear drift cancels in every pair as a strict flip gives
    and a periodic disturbance (a fan step, a daemon's timer) no longer lands on one arm (K21b-18: Abedi and Brecht's
    randomised interleaved trials); an odd last round is drawn alone."""
    draw, out = random.Random(base), []
    for i in range(rounds):
        out.append(draw.choice(["AB", "BA"]) if i % 2 == 0 else out[-1][::-1])
    return out


def pad(run, name):
    """On a 32-bit board, one environment variable of a random length for the leg `name` (hyperfine's and LLVM's lld
    benchmark script's measure; drawn from the run's and the leg's names): a 32-bit kernel's ASLR moves the stack by
    whole pages only, so each leg samples its own stack offset (K21b-18, Q28). Nothing on a 64-bit kernel, whose
    arch_align_stack draws the offset itself."""
    if not run.board or run.board.get("arch") != "armhf":
        return {}
    return {"WK_PAD": "x" * random.Random("%s/%s" % (run.base, name)).randrange(4096)}


def nothing(run, kept):
    return []


def measured(run):
    """The run's legs that are a result: every leg but the warm-ups."""
    return [leg for leg in run.legs if not leg.warm]


def jsc(preset, ws):
    built = webkit.products(preset, ws.path + "/build")
    return built, built + ("/jsc" if preset.kinds == webkit.MAC else "/bin/jsc")


def micro(run):
    """run-jsc-benchmarks in A's checkout. An arm is a VM named by its letter (the script's names allow no `-`, which a
    workspace's may hold); on Linux its jsc's libraries are its products' lib/, which the script sets for that VM alone.
    On a board it runs on the builder itself, in its remote mode (the module's docstring)."""
    def vm(letter, ws):
        built, path = jsc(run.preset, ws)
        return "%s:%s%s" % (letter, "" if run.preset.kinds == webkit.MAC else "LD_LIBRARY_PATH=%s/lib:" % built, path)
    # The script matches its pattern against "<suite>/<benchmark>".
    pick = ["--benchmarks", "^Microbenchmarks/(%s)$" % "|".join(re.escape(n) for n in run.names)] if run.names else []
    out, src = run.base + "/micro", run.arms[0][1].path + "/src"
    remote = ["--remote", board(run).to, "--dont-copy-vms"] + ["--ssh-options=-o" + o for o in board(run).command[2::2]] if run.board else []
    return [Leg("micro", "A", [Step([(src + "/" if run.board else "") + "Tools/Scripts/run-jsc-benchmarks", "--outer", str(run.rounds), "--microbenchmarks",
                                     "--output-name", out + "/micro"] + pick + remote + [vm(letter, ws) for letter, ws in run.arms], out + "/out",
                                    None if run.board else src)])]


# On a board, before micro's leg: the ~/.bencher run-jsc-benchmarks' remote mode reads, its tempPath made; then each pair
# of words after it, (a path, a slot), the path made a link to the slot.
BENCHED = r"""mkdir -p "$0" && printf '{"tempPath": "%s"}\n' "$0" > ~/.bencher || exit
while [ $# -gt 0 ]; do
    mkdir -p "${1%/*}" && ln -sfn "$2" "$1" || exit
    shift 2
done
"""


def benched(run):
    pairs = [word for _, ws in run.arms for word in (webkit.products(run.preset, ws.path + "/build"), slot.path(ws.name, run.preset.name))]
    return [Step(typed(run, ["sh", "-c", BENCHED, BENCHER] + pairs), run.base + "/ready/bencher.out", name="the bencher's paths on " + run.board.name)]


def report(run):
    return run.m.read(run.base + "/micro/micro_report.txt")


def compare(run, kept):
    """compare-results of A's legs' JSON files against B's, on the server itself, from A's checkout."""
    a = run.arms[0][1]
    return [Step(["python3", a.path + "/src/" + COMPARE, "-a"] + kept["A"] + ["-b"] + kept["B"], run.base + "/result.out")]


def last(run):
    """The result: what the last step printed."""
    return run.m.read(run.base + "/result.out")


def jetstream(source, dump):
    """A leg is one run of cli.js in jsc, from the directory `source(run)` names (on the builder, on the board); in an
    A/B with `dump`, the arguments that make it print run-benchmark's JSON, and compare-results over every leg's last. On
    a 32-bit board, JetStream 3 is given the tests `ready` listed but SIMD's."""
    def one(run, name, letter, ws):
        ab, out = len(run.arms) > 1, "%s/%s" % (run.base, name)
        json = out + "/result.json" if ab else None
        args = tests(run, dump if ab else ["cli.js"])
        if run.board:
            return Leg(name, letter, [Step(typed(run, counted(run, name, webkit.linux_jsc(slot.path(ws.name, run.preset.name), args)), source(run)[1],
                                                 env=pad(run, name) or None), out + "/out", json=json, name="jsc on " + run.board.name), counts(run, name)], json)
        return Leg(name, letter, [Step(webkit.run_argv(run.preset, ws.path + "/build", args), out + "/out", source(run)[0], json)], json)
    return alternating(one)


TESTS = "ready/tests.out"


def narrowed(run):
    """A run of JetStream 3 on a 32-bit board."""
    return run.board is not None and run.board.get("arch") == "armhf" and run.suite.name == "js3"


def listed(source):
    """On a 32-bit board, A's jsc lists JetStream 3's default tests into the run's TESTS, before the legs are made."""
    def steps(run):
        if not narrowed(run):
            return []
        a = run.arms[0][1]
        return [Step(typed(run, webkit.linux_jsc(slot.path(a.name, run.preset.name), ["cli.js", "--", "--dump-test-list"]), source(run)[1]),
                     "%s/%s" % (run.base, TESTS), name="jsc's test list on " + run.board.name)]
    return steps


def tests(run, args):
    """cli.js's arguments `args` given the tests a leg runs: those typed after `--` (`wk bench <ws> js3 -- <test>...`), JetStream
    3's by `--test=` (its cli.js: "a specific test or comma-separated list of tests"), JetStream 2's by the `testList` global
    its cli.js reads, set by `-e` before it; with none typed, where the run is `narrowed`, every test `listed` wrote but
    SIMD's; else every default test, as JetStream runs them. On a narrowed run the typed tests are kept but SIMD's, unless
    every one is SIMD's (then jsc says what it does with them)."""
    names = list(run.names or [])
    if run.suite.name == "js2":
        at = args.index("cli.js")
        return args[:at] + ["-e", "testList = %s" % json.dumps(names)] + args[at:] if names else args
    if narrowed(run):
        listed_ = [line.strip() for line in (run.m.read("%s/%s" % (run.base, TESTS)) or "").splitlines() if re.fullmatch(r"[\w.-]+", line.strip())]
        names = [n for n in (names or listed_) if n not in SIMD] or names
    # After jsc's `--`, cli.js's own: before it, jsc takes `--test=` for one of its options and refuses it.
    return args + ([] if "--" in args else ["--"]) + ["--test=" + ",".join(names)] if names else args


def compared(run, kept):
    return compare(run, kept) if len(run.arms) > 1 else []


def scores(pattern):
    """The result alone: each leg's score line, as JetStream printed it; in an A/B, compare-results' output."""
    def result(run):
        if len(run.arms) > 1:
            return last(run)
        lines = []
        for leg in measured(run):
            found = re.findall(pattern, run.m.read(leg.dir(run) + "/out") or "", re.M)
            lines.append("%s: %s" % (leg.name, found[-1].strip() if found else "no score line"))
        return "\n".join(lines) + "\n"
    return result


# Each board leg runs under `perf stat` in counting mode (nothing polls: the kernel counts), its cycles and task-clock
# to <leg>/perf.txt on the board, read back beside the result: cycles over task-clock is the clock the leg really ran
# at, which catches a firmware cap that scaling_cur_freq hides and the sticky bits miss (K21b-16; AB-STATUS.md "Noise
# and perturbation, revised", item 1). `-x,` is one line an event: value,unit,event,...
PERF = ["perf", "stat", "-x,", "-e", "cycles,task-clock", "-o"]
# Where a board leg's browser keeps its temporary files: /run is tmpfs on the image.
TMP = "/run/wk/tmp"


def counted(run, name, argv):
    """`argv` on the board under perf stat, its counts in the leg's directory there."""
    at = there(run, name)
    return ["sh", "-c", 'mkdir -p "$0" && exec perf stat -x, -e cycles,task-clock -o "$0/perf.txt" -- "$@"', at] + argv


def counts(run, name):
    """The step that reads a board leg's counts back into <leg>/perf.txt on the builder."""
    return Step(typed(run, ["cat", there(run, name) + "/perf.txt"]), "%s/%s/perf.txt" % (run.base, name), name="the read of %s's counts on %s" % (name, run.board.name))


# On the board, a leg: its directory ($0) and the browser's tmpfs ($1) made anew, then the leg's argv (the rest) under perf
# stat, from its directory. $1 is shifted off before the exec: unshifted, "$@" began with the tmpfs and perf ran a
# directory ("Workload failed: Permission denied", the Pi 5's first collection, 2026-12-16).
LEG = 'rm -rf "$0" "$1" && mkdir -p "$0" "$1" && cd "$0" && shift && exec perf stat -x, -e cycles,task-clock -o "$0/perf.txt" -- "$@"'


def on_board(run, plan, copy, name, built, timeout, env=None, more=()):
    """A leg's steps on the run's board: upstream's run-benchmark of `plan` in MiniBrowser of the slot `built`, of the
    pinned payload `copy` where the plan names none, with `timeout` and the run-benchmark arguments `more`, the slot's
    environment and `env`; then its JSON read back into `<leg>/result.json` on the builder. A bench's legs, and a PGO
    build's collection (lib/wk/bench/pgo.py: `--count 1`, LLVM_PROFILE_FILE)."""
    at, out = there(run, name), "%s/%s" % (run.base, name)
    local = ["--local-copy", payload(run, copy)] if copy else []
    # The browser's profile (its cache and data: upstream's linux driver gives each launch a fresh HOME under TMPDIR)
    # on tmpfs (TMP, under /run), never the card: an SD card's garbage-collection stalls are no WebKit change's (K21b-17).
    env = dict(slot.env(built), PATH=built + "/bin:" + PATH, TMPDIR=TMP, **slot.WESTON, **pad(run, name), **(env or {}))
    return [Step(typed(run, ["sh", "-c", LEG, at, TMP,
                             "python3", tools(run) + "/Tools/Scripts/run-benchmark",
                             "--plan", plan, "--browser", "minibrowser-wpe", "--platform", "linux", "--timeout", str(timeout)] + list(more)
                       + local + ["--diagnose-directory", at + "/diagnose", "--output-file", at + "/result.json"], env=env),
                 out + "/out", name="run-benchmark on " + run.board.name),
            Step(typed(run, ["cat", at + "/result.json"]), out + "/pulled.out", json=out + "/result.json", name="the read of %s on %s" % (at, run.board.name)),
            counts(run, name)]


def browser(plan, copy=None):
    """A leg is run-benchmark of `plan` in MiniBrowser of the arm's products at the plan's own count, of the pinned
    payload `copy` where the plan names none itself; then upstream's reading of each leg's JSON alone, compare-results
    over A's and B's in an A/B."""
    def one(run, name, letter, ws):
        out = "%s/%s" % (run.base, name)
        local = ["--local-copy", payload(run, copy)] if copy else []
        if run.board:
            return Leg(name, letter, on_board(run, plan, copy, name, slot.path(ws.name, run.preset.name), VARS["wk_bench_timeout"]), out + "/result.json")
        return Leg(name, letter, [Step(["python3", HARNESS, "--plan", plan, "--browser", "minibrowser", "--platform", "osx",
                                        "--build-directory", webkit.products(run.preset, ws.path + "/build")]
                                       + local + ["--diagnose-directory", out + "/diagnose", "--output-file", out + "/result.json"],
                                       out + "/out", run.arms[0][1].path + "/src")], out + "/result.json")

    def finish(run, kept):
        if len(run.arms) > 1:
            return compare(run, kept)
        src = run.arms[0][1].path + "/src"
        return [Step(["Tools/Scripts/run-benchmark", "--read-results-json", leg.json], leg.dir(run) + "/read.out", src) for leg in measured(run)]

    def result(run):
        if len(run.arms) > 1:
            return last(run)
        return "".join("%s:\n%s" % (leg.name, run.m.read(leg.dir(run) + "/read.out") or "") for leg in measured(run))
    return alternating(one), finish, result, False, ready(lambda run: synced(run, checkout(run, "Tools/Scripts"), *([staged(run, copy)] if copy else [])))


@dataclasses.dataclass(frozen=True)
class Suite:
    name: str
    about: str
    kinds: tuple
    build: str
    preset: str
    legs: Callable = None       # legs(run): the run's legs, in order
    finish: Callable = None     # finish(run, kept): the steps after the legs, given {letter: [the kept legs' JSON files]}
    result: Callable = None     # result(run): the text of the result
    names: bool = False
    ready: Callable = ready()   # ready(run): the steps before the first leg, on a board
    guarded: bool = True        # False: on a server, the products guard alone is read (micro; `guarded`)


def guarded(suite, board):
    """Whether a run of `suite` reads the machine's guards, or the products guard alone: micro on a server reads only
    its products (the person, 2026-12-22: "microbenchmark runs on tolken should work without any special checks ... this
    should be super fast and easy"). run-jsc-benchmarks interleaves its VMs in a random order itself, so what the machine
    does meanwhile lands on both arms, and upstream runs it on a developer's own machine as it is. No wait (a rest after
    a build, the load, the uptime), no fix, no reading of the screen. On a bench board every suite is guarded: its
    governor and clock are set by the guards' fixes, and its slots are what is measured."""
    return suite.guarded or board is not None


JS3, JS2 = (lambda run: staged(run, "jetstream3")), (lambda run: checkout(run, "PerformanceTests/JetStream2"))
SUITES = (
    Suite("js3", "JetStream 3 in jsc, the shell", ("linux", "mac", "board"), JSC, "jsc-release-pgo",
          jetstream(JS3, ["cli.js", "--", "--dump-json-results"]), compared, scores(r"^Overall Score\s.*$"),
          names=True, ready=ready(lambda run: synced(run, JS3(run)), listed(JS3))),
    Suite("js2", "JetStream 2 in jsc, the shell", ("linux", "mac", "board"), JSC, "jsc-release-pgo",
          jetstream(JS2, ["-e", "dumpJSONResults = true", "cli.js"]), compared, scores(r"^Total Score:.*$"),
          names=True, ready=ready(lambda run: synced(run, JS2(run)))),
    # Plain jsc-release by default, built in minutes, not a PGO build's three phases: what upstream's developers run it on.
    Suite("micro", "JSTests/microbenchmarks through run-jsc-benchmarks", ("linux", "mac", "board"), JSC, "jsc-release", micro, nothing, report,
          names=True, ready=ready(benched), guarded=False),
    Suite("sp2", "Speedometer 2 in MiniBrowser through run-benchmark", ("mac", "board"), PORT, "mac-release-pgo", *browser("speedometer2")),
    Suite("sp3", "Speedometer 3 in MiniBrowser through run-benchmark", ("mac", "board"), PORT, "mac-release-pgo", *browser("speedometer3", "speedometer3")),
    # MotionMark's explicit 60 fps plan (upstream's motionmark1.3.1-60fps: the 1.3.1 plan with its frame-rate detection
    # replaced by 60; K21b-17): a plug's or a compositor's detected rate is never a variable between arms, and the score is
    # its rAF rate's at 60 on every machine alike.
    Suite("motionmark", "MotionMark in MiniBrowser through run-benchmark", ("mac", "board"), PORT, "mac-release-pgo", *browser("motionmark1.3.1-60fps")),
)


def get(name, conf):
    """The suite `name`, which runs on a machine of its kinds, and never on a shared machine (its conf names a gateway):
    the person, 2026-12-04, "Ab tasks won't happen on shared boxes"."""
    if conf.gateway:
        die("%s is a shared machine (its conf names a gateway), and no benchmark runs on one: its other users' work is the "
            "benchmark's noise\n    a server of wk's own runs it" % conf.name)
    found = [s for s in SUITES if s.name == name]
    if not found:
        die("no suite named %s: the suites are %s" % (name, ", ".join(s.name for s in SUITES)))
    suite = found[0]
    if conf.kind not in suite.kinds:
        die("%s runs on %s, and %s is %s" % (name, " or ".join(THE[k] for k in suite.kinds), conf.name, THE[conf.kind]))
    return suite


def help():
    width = max(len(s.name) for s in SUITES)
    kinds = lambda s: ", ".join(s.kinds[:-1]) + " and " + s.kinds[-1]
    return (["suites:"] + ["  %-*s  %s; on %s, %s by default" % (width, s.name, s.about, kinds(s), s.preset) for s in SUITES]
            + ["  on a bench board (`--on <board>`) every suite measures the slots of wpe-release-pgo on a 64-bit board, wpe-release on a 32-bit one"])

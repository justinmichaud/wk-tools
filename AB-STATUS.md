# A/B benchmarking on the Mac: where it stands, and what is left

For the agent who finishes A/B testing on the Mac (tolken). Written 2026-12-04; the designs of K12, K19, K20 and K21
and the questions for the person were added the same evening, from the research recorded at the end, and the
person's answers the same night ("This looks good"; the boards; exclusive use; PGO worked; Wi-Fi) are folded in. Read this
first, then PLAN.md's Track K (K1 to K21), DESIGN.md's benchmark sections, and STATUS.md's entries from "Track K"
on (newest last). When this work is done, its record goes in STATUS.md and PLAN.md as usual, and this file is deleted.

## The rules (the person's, not negotiable)

- **wk benchmarks; agents don't.** An agent submits `wk bench` jobs, reads the results, and warns if anything went
  wrong. Never time, loop, or compute statistics by hand. Never pass `--force` (an agent's is refused anyway, exit 4);
  report the guard to the person instead.
- **Favour upstream.** wk wraps WebKit's `run-jsc-benchmarks`, `run-benchmark`, `compare-results`,
  `collect-pgo-profiles`, `pgo-profile` and JetStream's `cli.js`, and pueue (`pueue wait`, `pueue add --after`,
  never a polling loop or a scheduler of wk's own). It adds only what nothing upstream does: guards, queueing, logs,
  and the order of legs. Never reimplement statistics.
- **Guards, not lists.** wk guards benchmark conditions by design. The person does not enumerate cases. A guard
  refuses before queuing, is read again at the task's start and end, voids a run whose end reading is bad, and is
  crossed only by the person's `--force`.
- **Logs.** Every failure prints the log's last 30 lines and its path.
- **Everything reproducible through wk/Ansible**; nothing set by hand on a machine.
- **The Mac's screen:** whatever reads windows or the screen runs as a pueue task (TCC attributes it to `pueued`,
  which holds Screen Recording). Never read the screen over ssh: macOS asks the person on behalf of `tailscaled`.
  Consent panels are always the person's to answer.
- **The machines:** tolken's `bench` workspace was wk's, and is gone (2026-12-04 evening: tolken holds `myamac` and
  `myastack`, both the person's). Make throwaway workspaces and `wk rm` them afterwards. `jspi` on tolken and every
  workspace on moose are the person's: don't touch them. Never run `wk machine install`. Do nothing on buildbox4.
- **Work:** one agent at a time in `/home/jmichaud/wk/tools` (branch `rewrite`), no worktrees. One PLAN item per
  commit (`git commit -o <paths>`), tests that run the code, stdlib-only Python. `./wk selftest` passes on ante, and
  `LC_ALL=C.UTF-8 ./wk selftest` passes in an alce scratch clone. Publish with
  `ssh alce 'cd ~/wk/tools && git fetch -q jmichaud@ante:wk/tools rewrite && git merge -q --ff-only FETCH_HEAD && git push -q origin rewrite'`,
  then deploy with `wk machine setup tolken` typed on alce. Never claim what wasn't seen live.
- **A benchmark task owns the machine** (the person, 2026-12-04 evening): it may set the governor or whatever else
  it needs for exclusive use of the hardware, wk locks other tasks out while it runs, quiesces aggressively, and
  confirms the quiescing again between legs, so nothing falsifies a result (K22).
- **Simple.** No flag, conf key or command that no item asks for. One code path for the Mac, Linux and a board
  wherever the upstream tool is the same. A measure is adopted only where an A/A's spread falls.

## What works today (proven live on tolken)

- `wk bench <ws> <suite> [--against <ws>] [--rounds N] [--detach]` with suites js2, js3 and micro (the shell's) and
  sp2, sp3 and motionmark (the browser's, through `run-benchmark --browser minibrowser`).
  Code: `lib/wk/cmd/bench.py`, `lib/wk/bench/{guards,suites,run}.py`.
- **The guards** (`lib/wk/bench/guards.py`, also `wk doctor`'s rows): lid, session unlocked, screen capture, panels,
  charger, low power, thermal, display (with a `fix` the task runs), spotlight, updates, uptime, load, rest, other
  tasks, cpu (which waits during a wk task, K10) and products. The rest's history survives `wk rm` (K11).
- **K7's numbers** (STATUS.md, 2026-12-03 evening):
  - js3 alone ranges 475.6 to 486.4 over 30 legs of one build.
  - A js3 A/A finds no significant difference (p 0.116 and 0.307).
  - micro A/A has no "definitely", and is resolved to about ±0.3% at 40 rounds.
  - **Drift:** within 10 consecutive js3 legs the score falls by about 0.5%, at Nominal pressure throughout.
  - micro's geometric mean moved about 2.4% between runs 30 minutes apart, so A and B are only comparable within one
    run.
- **The previous tree's PGO worked** (the person, 2026-12-04 evening; origin/main README.md line 862: "Every macOS
  number is taken from a profile-guided build: mac-release-pgo", and "Every number from a 2.52 board is a
  profile-guided build's"). Its shape is K20's model: three phases in one command, a profile per arm, the payloads
  pinned, the collection gated at both ends. The one record of a measured build stopping for disk was a Tart
  guest's run of 2026-09-06, not the tree's state.
- **The previous tree's numbers** (origin/main, `docs/HANDOFF-mac-ab-first-result.md`, tolken, 2026-09): one leg of
  mac-release-pgo costs about 30 s for sp3, 60 s for js3 and 335 s for motionmark. sp3's per-round spread was 0.36 to
  0.40% of the score, so 0.3% needs about 29 rounds a side; motionmark's run-to-run spread was 3.5%, and its first
  A/B's minimal detectable effect at 2 rounds was 29%.
- tolken: Mac16,12 (M4, 10 cores, 32 GB), 926 GB disk with 598 GB free (2026-12-04 evening; the person: it should
  have lots of disk, so `wk ab` never refuses for space). A mac-release build's products are 30 GB; cold
  mac-release 51 min, warm 44 min, jsc-release 3 min (STATUS.md).
- **Every device is on the tailnet over Wi-Fi, always** (the person, 2026-12-04 evening): tolken, moose and the
  boards. Nothing of wk's turns Wi-Fi off or expects Ethernet; the A/As measure the floor with it on, and nothing
  of wk's talks to a machine while a leg runs.

## What is left, in order

The order: K12 and K13 (the Mac's A/B is honest), K5, K22 on the Mac (exclusive use, quiescing confirmed), K20 on
the Mac (PGO), the Mac's build-level A/A (the noise floor declared), K16 to K18 as A/As allow, K22 on moose, then
K21a (Mac and moose together) and K21b (the boards: images first, then the chain). The person answered Q1 to Q9 on
2026-12-04 evening and Q10 to Q13 at 22:30 (recorded under Questions); nothing is open.

### K12. A and B alternate, by stitching upstream runs together (in code 2026-12-04 night; live checks pending the lid)

The person, 2026-12-04: "WebKit should alternate, but run-benchmark isn't the place to do it; multiple run-benchmark
runs should be stitched together", and the same evening: alternate A/B between outer run-benchmark runs, but let
run-benchmark run with a few iterations inside each.

**Verified upstream (2026-12-04, WebKit main):**
- `compare-results -a <files...> -b <files...>` takes several files per arm. It merges them with
  `webkitpy/benchmark_runner/benchmark_json_merge.py` (`mergeJSONs`: lists concatenated, same shape as one file), then
  computes one scalar per iteration (sp: the mean of the iteration's scores; js3 and motionmark: the geometric mean of
  the subtests) and runs Welch's t-test over the pooled iterations of each arm. So stitching is a list of files; no
  statistics of wk's own, and no merged file to write.
- `run-benchmark --count N` restarts the browser (and its http server) for every iteration, and writes one JSON whose
  metrics hold N values. So a leg of count 1 and a leg of count N cost the same per iteration; the only per-leg cost
  is the payload's preparation (a copy of `--local-copy`, or a `git clone` of the plan's branch when no local copy is
  given, plus the plan's patch, applied in both cases: `benchmark_builder.py`).
- The plans' own counts: jetstream3 5 (timeout 1200 s), speedometer3 (3.1) 4 (600 s), motionmark (1.3.1) 3 (1800 s).
  jetstream3's and speedometer3's plans name a moving branch (`JetStream3.0`, `release/3.1`), motionmark's a commit.

**The design:**
- An A/B is `--rounds N` rounds. A round is one leg per arm, and the order flips every round: A B, B A, A B, B A, ...
  so drift cancels instead of landing on B. The order is wk's only addition, fixed, written once in `Run.steps` and
  used by every suite but micro (run-jsc-benchmarks interleaves its VMs itself; leave it alone).
- A leg is one upstream run:
  - browser suites: `run-benchmark --plan <p> --count <the plan's own count> --local-copy <payload>
    --output-file <run>/<round>-<arm>/result.json --diagnose-directory <run>/<round>-<arm>/diagnose`.
    The inner count is upstream's own, so no flag is added; `--rounds` becomes the number of outer rounds (today it
    is passed as `--count`). The payload is a copy pinned by its upstream commit, as `~/wk/cache/jetstream3-<commit>`
    already is for cli.js: both arms and every leg then see one revision, and no leg clones from GitHub.
  - js2, js3 in jsc: one `cli.js` run, its JSON, as today.
- Alone (no `--against`): N legs of one arm, the same files.
- Then `compare-results -a <every A leg's JSON> -b <every B leg's JSON>`, and `--breakdown` kept in the run directory
  for the subtests (its Benjamini-Hochberg significance is upstream's).
- **Guards between legs.** After every leg, the task reads every guard that is a reading and not a wait (all but
  uptime, load, rest and other tasks), the way the run's end reading works today. A bad reading voids that leg alone:
  its directory moves to `void-<leg>/`, the waits are waited out again, the guard's `fix` runs (K13's dismisser, the
  display), and the leg runs once more. A second void leg in the same run ends it NOT MEASURED, naming both. Nothing reads anything while a leg
  runs. One rule for every guard, so K13's panels need no case of their own. The run's start and end readings stay.
- **The first leg is not thrown away.** K7's first legs were within range (the highest, in fact). The old tree's
  "first run after a build is not like the rest" (code-signature validation, dyld closures, a cold cache) is a
  question for the build-level A/A below: every leg's score is in the log, so a first-leg effect is read there and
  becomes a K18 item if it shows.
- DESIGN.md's benchmark section, `wk bench --help`'s A/B method and PLAN K3/K4/K5's wording change to match.
  `tests/test_bench.py`: the steps for a 3-round A/B are A B, B A, A B, then compare; a void leg is rerun once; a
  second void ends the run; nothing reads the screen while a leg runs.
- **Live:**
  1. A js3 A/A with `--against` the same workspace shows no significant difference, and no longer always puts B
     lower.
  2. A real A/B resolves a real difference: a throwaway workspace with a deliberate slowdown (revert a known JIT
     improvement, or a slow path in something JetStream exercises). compare-results calls it significant, in the
     right direction. Remove the workspace afterwards.
  3. The cost of one round per suite, measured and written in STATUS.md (the table under K21a needs it).

### K13. Notifications are dismissed automatically, and a run stops when one appears (in code 2026-12-04 night; live pending the setup's consent panel)

The person, 2026-12-04: "Notifications must be dismissed automatically, and we must stop runs when we detect them."
This replaces K8's "dismiss each at the screen", which asked the person.

**Today (K8):**
- The `panels` guard runs `PANELS` (`lib/wk/bench/guards.py`, about line 78) as a one-shot pueue task.
- It lists the windows on screen through CoreGraphics and names each notification, alert or system panel by its
  owner and title.
- It is read for the browser suites only, before queuing and at the task's start and end.
- tolken's screen still holds notifications in Notification Center (the three of 2026-12-03, and one since the setup
  of 2026-12-04, likely "Background Items Added" for wk.sshd). They are the first live test of whatever dismisses them.

**Ruled out (STATUS.md, "Notifications and panels on a Mac's screen"):** setup cannot prevent notifications on macOS
27.2.1. Focus/DND, the ncprefs domain and the usernoted database are all blocked by TCC or absent, and the USB-C
accessory prompt has no preference. Prevention is not the way; dismissal is.

**To do:**
1. **Dismiss.** wk's own way to close what Notification Center shows. Find the supported mechanism first, and
   check what upstream WebKit's bots do on their Macs.
   - The likely way: the Accessibility API. From a pueue task, Notification Center's windows expose AX elements
     whose actions include "Close" / "Clear All". Use AppleScript/JXA through System Events, or pyobjc's
     `ApplicationServices` AX calls (pyobjc is already in `wheels.yml`).
   - This needs **Accessibility** for pueued, a TCC grant like Screen Recording. The setup must *request* it from a
     pueue task, so the person's consent panel names pueued: `AXIsProcessTrustedWithOptions` with the prompt option,
     as `ansible/roles/bench/tasks/screen.yml` does with `CGRequestScreenCaptureAccess`.
   - Add an `accessibility` guard row, read the way `screen capture` is, whose remedy is the setup's panel.
   - The person answers the panel; wk never clicks a consent panel. Consent panels (TCC, SecurityAgent) are not
     notifications. The panels guard must keep reporting them, and the dismisser must leave them alone.
   - Make the dismisser the `panels` guard's `fix` (K9's mechanism: the task runs a guard's fix at its start, then
     reads the guard). Before queuing, `wk bench` then says "wk dismisses them at the start", as for the display.
   - What cannot be dismissed (a consent panel, an alert with no close action) stays bad, and the run does not
     start.
   - Log what was dismissed, by owner and title, in the run's log and `guards.json`.
2. **Stop on detection, between legs only:** K12's rule, nothing of K13's own. A banner that comes and goes within
   a leg is still caught afterwards, because macOS keeps it in Notification Center. Check this live with the test
   notification in step 5. The reading runs from the benchmark's task, so it has pueued's grants; check live that a
   process the task spawns is attributed to pueued.
3. **Which suites:** the person said "runs", not "browser runs". Reading `panels` for every Mac suite is the simple
   answer (a notification's animation costs WindowServer and CPU time), unless a measurement says the cost is
   visible. Note `PANEL_ALLOWED` and the cpu guard's WindowServer exception.
4. **Tests:** the fix's command and its log; consent panels are never dismissed; the request in setup, against the
   fake world (`tests/test_bench_guards.py`, `tests/test_bench.py`). K12's tests cover the void and the rerun.
5. **Live on tolken:**
   1. `wk machine setup tolken` raises the Accessibility panel for pueued. Ask the person to answer it, and tell them
      exactly what they will see. Run the setup again: unchanged.
   2. `wk doctor --on tolken`: `panels` reads ok, or "wk dismisses at the start".
   3. `wk bench <ws> sp3 --rounds 2 --on tolken` dismisses the notifications (logged), runs, and ends with
      upstream's result. This is also K5's first full browser result.
   4. A notification raised during a leg is caught by the reading after it: the leg is voided, the notification
      dismissed and the leg rerun. Raising one must be reproducible and harmless, and must not need the person:
      `osascript -e 'display notification ...'` run *as a pueue task* (never over ssh). Check first that it really
      lands in Notification Center as a banner.
   5. Prove the open K8 item: an empty Notification Center reads as no panel.

### K5 (open). The browser suites' first full result

- K5 is unblocked by K13.
- `run-benchmark` crashed on the first try (`4-sp3`) taking its success screenshot without a diagnose directory
  (WebKit bug 292793). wk now always passes `--diagnose-directory`, and pueued holds Screen Recording. Neither is
  proven in a full run yet.
- After K13, run sp3, then sp2 and motionmark, alone. Then an sp3 A/A through K12's stitching.

### K14. Loose ends found on the way

- `wk bench <ws> micro` with no names runs every microbenchmark. At 39d44ee622db, upstream's report then gives
  `<geometric>` ERROR, because six microbenchmarks fail (`finalizationRegistryCleanup`,
  `regexp-buffer-boundary-anchor-start`, `regexp-buffer-boundary-anchor-end`, `property-replace-and-setter-on-js-proxy`,
  `exceptions-simd`, one row with no name). Not wk's bug. Either report it upstream (draft it for the person; don't
  file it) or make `--help` say to name microbenchmarks.
- The literal `-e` in `run-jsc-benchmarks`' progress lines is upstream's own, not wk's (read 2026-12-04): the Ruby
  writes `echo -e "...\c"` into the `runscript` it runs with `sh`, and where `/bin/sh` is dash (Debian, Ubuntu, the
  SDK container) `echo` prints `-e` literally. Nothing of wk's to fix; a one-line upstream fix (`printf`) is the
  person's to send if they care.
- The uptime guard (900 s after a restart) has never been measured, because tolken wasn't restarted. Leave it unless
  the person restarts tolken.

### K16, K17. Bluetooth off, widgets hidden (PLAN.md has each)

Each: the setup sets it and reads it back, `wk doctor` reports it, and a same-build A/A before and after records
what it changed. Do them after K12, so the A/As alternate.

### K18. Drive the noise down further: the candidates, in order (standing item)

The method, the person's: one measure at a time, adopted only where an A/A's spread falls, recorded as measured,
adopted or left. Each is an Ansible step read back by `wk doctor` or a guard, never a hand setting. From the research
(sources at the end), in the order of expected gain:

K22 (below) is where the quiescing itself lives, decided by the person; K18 is what remains after it: what still
moves an A/A once a task owns the machine.

**The Mac**
1. **The build-level A/A first** (below, under K20): until it is run, nothing says how much of the spread is the
   build's. Everything under this item is judged against it.
2. **The first launch after a build**: read from the build-level A/A's per-leg scores (K12). If the first leg of a
   fresh build is low, the remedy is one discarded launch of each new build before the first round, never a rule
   about "the first N iterations" (Barrett et al.: warmup assumptions fail).
3. **App Nap** (`NSAppSleepDisabled`) only if an A/A shows the browser napping; MiniBrowser is frontmost, so likely
   nothing.
4. Not done, on purpose: `taskpolicy` (it can only demote; nothing pins to P-cores), `SIGSTOP` of daemons (the old
   tree's quiesce deadlocked mdutil, pgrep and tmutil, and SIP refuses it for XProtect), a second volume, SIP off,
   ASLR off (K19).

**moose (Linux)**: after K22, transparent huge pages fixed at one setting (`madvise`) for both arms, read by
`wk doctor`; then whatever the A/A still shows.

**The boards** (K21b): after K22, the temperature at rest before a leg, swap read at each leg's end on the Pi 3,
and the Wi-Fi's interrupt load measured by an A/A with the radio associated and idle (it cannot be off: the tailnet).

### K19. Randomise what biases a measurement (decided shape, pending the person's answer: Q4)

The person, 2026-12-04: "look into randomizing things like the environment vars or code layout to get extra
confidence".

**What the literature says (sources at the end):** the environment's size moves the stack and changed run times by
up to 33% (Mytkowicz); link order flipped -O3 against -O2 by ±8%; once layout is randomised between samples, layout
luck becomes noise that Welch's test sees instead of a hidden bias (Stabilizer, whose tool is dead); repeat at the
level where the variance is (Kalibera and Jones: if build-level variance matters, more builds per arm beat more runs
per build); ASLR must stay on (pyperf).

**The shape:**
1. **Per process, free, already there: ASLR**, on by default on macOS and Linux. It moves the stack, heap, libraries
   and (on Linux) the stack pointer's offset for every process, so every leg of every arm samples a layout, which is
   what the t-test needs. wk never disables it; `wk doctor` reads it on Linux (`randomize_va_space` 2). No
   environment padding of wk's own: ASLR's per-process stack offset already covers what Mytkowicz's padding did, and
   padding would be a tool of wk's.
2. **Per build, measured before added.** What ASLR cannot vary is the order and alignment of code within a binary,
   fixed at link time, and with PGO also driven by the profile. The honest reading of that bias is the **build-level
   A/A**: two separately built (and, with K20, separately profiled) products of one commit, compared with the same
   rounds as a real A/B. If it shows what the same-build A/A does not, layout (or profile) bias is real at that
   size, and the noise floor declared is the build-level one, never the same-build one ("as low as possible, not
   lower").
3. **Only then, if the build-level A/A asks for it:** on Linux and the boards, lld's
   `--randomize-section-padding=<seed>` (LLVM 20, written for exactly this; a relink, not a recompile; needs
   `-ffunction-sections`), one seed per arm per round, so each round of an A/B measures a fresh layout of the same
   code: Kalibera's "more builds per arm". On the Mac, Apple's linker has no such flag; the equivalent (a random
   `-order_file` per link) would be a tool of wk's and fights PGO's own ordering, so the Mac keeps measuring the
   build-level A/A and reporting its floor. None of this is built before the measurement says it is needed.

### K20. Every performance build is a PGO build (design; Q1 to Q3 and Q10 answered)

The person, 2026-12-04: "all perf builds should be pgo builds (the previous version of wk did this)".

**Verified upstream (2026-12-04, WebKit main):**
- **Xcode (the Mac port).** An instrumented build is `ENABLE_LLVM_PROFILE_GENERATION=YES` (upstream adds
  `-fprofile-generate` to CFLAGS and LDFLAGS itself; Makefile.shared spells it `make release
  ENABLE_LLVM_PROFILE_GENERATION=ON`). A build that uses a profile needs `WK_ENABLE_CLANG_PGO_USE=YES`, which
  upstream's xcconfigs compute as YES only with Apple's internal SDK, and `WK_COMPRESSED_OPTIMIZATION_PROFILE_FOLDER`
  pointing at a folder holding `<arch>/<Project>.profdata.compressed` for JavaScriptCore, WebCore and WebKit (WTF
  reads JavaScriptCore's; bmalloc's is reused). The "Copy Profiling Data" phase (`Source/bmalloc/Scripts/copy-profiling-data.py`)
  decompresses them with `/usr/bin/compression_tool`. **A plain `build-webkit --release` is not PGO-optimised:** the
  open-source tree checks in no profile (only `Tools/Profiling/Empty.profdata`); so mac-release today measures code
  Apple never ships, and K20 is the only way to a representative build.
- **`collect-pgo-profiles`** runs, per benchmark, `run-benchmark --plan <b> --count 1 --generate-pgo-profiles
  --http-server-type twisted ...`, then `pgo-profile merge`, `pgo-profile combine` (weights speedometer3 0.6,
  jetstream3 0.2, motionmark 0.2; the plan names must be exactly those) and `pgo-profile compress` (the Mac's
  `compression_tool`, so the Mac only). `--benchmark-custom-options <plan> key:value...` passes per-plan
  run-benchmark options (`local-copy`, `timeout`). It refuses an output directory that is not empty.
- **The MiniBrowser driver lacks the hook.** `--generate-pgo-profiles` needs the driver's
  `pgo_profile_output_directories`; `osx_safari_driver.py` has it (`/private/tmp/WebKitPGO`), `osx_minibrowser_driver.py`
  does not, so `collect-pgo-profiles --browser minibrowser` raises NotImplementedError; the Linux drivers lack it
  too. The previous tree monkey-patched it through `--run-benchmark-harness` and called that "exists to be deleted".
  The hook only clears the profile directory before a run and copies it into the diagnose directory after: the
  instrumented frameworks write their `.profraw` there whether or not run-benchmark knows. So the collection below
  runs the plans without `--generate-pgo-profiles` and reads the directory itself, on every machine alike, and
  `collect-pgo-profiles` (macOS-only by its compress step anyway) is not used. The few-line upstream fix is still
  worth sending (N15), but blocks nothing.
- **CMake (Linux, the boards, and the Mac's jsc-release).** Upstream since 310954@main (2026-04, bug 309318):
  `-DENABLE_LLVM_PROFILE_GENERATION=ON [-DPGO_PROFILE_DIR=<dir>]` (clang only; needs `libclang_rt.profile`;
  `LLVM_PROFILE_FILE` overrides the directory at run time) and `-DUSE_PGO_PROFILE=ON -DPGO_PROFILE_PATH=<merged
  .profdata>` (adds `-fprofile-use=` and `-Wno-error=backend-plugin`); the two conflict, so a build directory is one
  or the other. `Source/cmake/WebKitCommon.cmake` lines 374 to 440. Open upstream: WPE with GNU ld and profile
  generation fails to link (bug 326282); the SDK links with lld.
- A `.profraw` is readable only by the `llvm-profdata` of the toolchain that wrote it (bug 326053: mixed versions
  gave unreadable profiles), so merging runs where the build does: Xcode's on the Mac, the SDK container's on Linux,
  for a board's profile too.

**What the previous tree did, and it worked** (the person; origin/main `build/mac-pgo.sh`, `lib/wkpgo.py`,
README.md 862 to 905, `docs/HANDOFF-board-pgo.md`; read 2026-12-04):
- `mac-release-pgo` was three phases in one `wk build`: an instrumented thin-LTO build into `<products>-instr`
  (`--lto-mode=thin ENABLE_LLVM_PROFILE_GENERATION=YES`), `collect-pgo-profiles` driving Speedometer 3, JetStream 3
  and MotionMark through it, then the measured build: `--lto-mode=full`, `-O3` on every framework
  (`WK_DEFAULT_GCC_OPTIMIZATION_LEVEL=3`), `-fprofile-use` (`WK_ENABLE_CLANG_PGO_USE=YES
  WK_COMPRESSED_OPTIMIZATION_PROFILE_FOLDER=<pgo>`), `ENABLE_USER_SCRIPT_SANDBOXING=NO` (the "Copy Profiling Data"
  phase's sandbox declares arm64e and x86_64 only), real dSYMs (`DEBUG_INFORMATION_FORMAT=dwarf-with-dsym`) and
  `-fno-omit-frame-pointer`. The instrumented build took 65 min in a Tart guest; profiles: JavaScriptCore 24k
  functions 1.8 MB, WebCore 33k 2.2 MB, WebKit 15k 0.9 MB; products about 56 GB instrumented and 45 GB measured.
- **A covered or throttled browser profiles the wrong code and writes every file the build expects.** One 2026-09
  collection ran four hours behind a Screen Recording consent panel; MiniBrowser out of focus is rAF-throttled to
  about 1 Hz. So it was gated at both ends, and the gates are kept (below): before, the instrumented build driven at
  a page through run-benchmark's own launch path, requiring a WebGL context (WebKit has no software fallback on
  macOS), a GPU process holding a client on the IOAccelerator, and a requestAnimationFrame rate above the throttle
  floor (44 to 58 Hz seen in front, about 1 Hz behind); after, the profile read back with `llvm-profdata show`:
  every library and benchmark present, functions > 1000, a non-zero peak, each benchmark touching at least 25% of
  the functions the combined profile knows (the thinnest leg seen was 53%): coverage, not counts.
- **Never share a profile between arms**: "one arm's profile leaves the other arm's new functions cold, which reads as
  a regression that is not there". Chromium shares profiles (collected periodically, developers rebase onto the
  profile's commit); Firefox's CI profiles every build in three tasks. An A/B of a change is the Firefox case.
- The benchmark payloads were pinned by commit so both arms profiled one revision (jetstream3 and speedometer3 are
  moving branches); the per-leg timeout was 7200 s (an instrumented run is several times slower; it is not timed).
- ccache hits across arms on the instrumented builds; a changed profile at an unchanged path is a miss, so the
  measured builds are cold.
- On the boards (rpi5, 2026-09): the instrumented products ran on the board with `LLVM_PROFILE_FILE=<dir>/
  WPEWebKit_%p.profraw`, the directory was pulled back and merged inside the cross toolchain; the three plans took
  15 min on the board; `collect-pgo-profiles` could not be used off the Mac (its compress step), so the lane drove
  run-benchmark itself.

**The design:**
- **Three presets, one shape.** `mac-release-pgo` (Xcode, the Mac), `jsc-release-pgo` (CMake; Linux and the Mac)
  and `wpe-release-pgo` (CMake, cross, for a board: K21b), rows of `PRESETS` beside the plain ones, which stay for
  development. `wk bench` measures the PGO preset by default, `--preset` names the plain one when wanted. A PGO
  preset's `wk build` is one task of three phases, each of upstream commands, in the build group as today:
  1. **instrumented**: the plain preset's flags plus `ENABLE_LLVM_PROFILE_GENERATION=YES` (Xcode) or
     `-DENABLE_LLVM_PROFILE_GENERATION=ON -DPGO_PROFILE_DIR=<profiles>` (CMake), into products of its own (`-gen`
     beside the preset's, so a killed build re-runs, not rebuilds);
  2. **collection**: the suites' own legs (K12's `Step`s, so one code path on every machine), each at count 1 under
     the instrumented products, with the profile directory cleared before and read after: for a port, sp3, js3 and
     motionmark through run-benchmark (`--timeout 7200`: an instrumented run is several times slower and is not
     timed) with `--local-copy` of the pinned payloads; for jsc, one JetStream 3 `cli.js` run. Then upstream's
     `pgo-profile merge <dir>` per plan, `pgo-profile combine --speedometer3 ... --jetstream3 ... --motionmark ...`
     (its weights 0.6/0.2/0.2; a jsc profile is one merge, no combine) and, on the Mac, `pgo-profile compress` into
     `<profiles>/arm64/`. The profile directory is what the instrumented build writes: `/private/tmp/WebKitPGO` for
     the Mac's frameworks (verified at the first live collection), `PGO_PROFILE_DIR` for CMake. The `llvm-profdata`
     is the build's own toolchain's (Xcode's, the SDK container's, the cross SDK's): a `.profraw` is readable by the
     toolchain that wrote it.
  3. **measured**: the plain flags plus `WK_ENABLE_CLANG_PGO_USE=YES WK_COMPRESSED_OPTIMIZATION_PROFILE_FOLDER=
     <profiles>` and `--lto-mode=full` (Xcode), or `-DUSE_PGO_PROFILE=ON -DPGO_PROFILE_PATH=<profiles>/merged.profdata
     -DLTO_MODE=full` (CMake), into the preset's products. **Full LTO, otherwise upstream's defaults** (the person,
     Q10): no `-O3`, no dSYMs, no frame pointers of the previous tree's. `ENABLE_USER_SCRIPT_SANDBOXING=NO` only if
     the "Copy Profiling Data" phase refuses its sandbox on arm64 at the first live measured build (a build mechanic,
     not codegen; recorded in STATUS when seen). The measured phase of every arm, on every machine, is one line.
- **The collection is gated at both ends, as the previous tree's was, and the gates are guards.** Before: the guards
  a browser suite reads (session, lid, screen capture, panels with its fix, display with its fix, cpu, charger, low
  power, thermal), not the waits (a profile counts, it does not time), plus a `browser` guard that drives the
  instrumented build at a page through run-benchmark's own launch path and reads a WebGL context, a GPU process on
  the accelerator and the rAF rate (the previous tree's `mac-browser-check.py`, kept as a guard with a `wk doctor`
  row that reads the plain build). A bad reading stops the build NOT BUILT, naming the guard, as a bench says NOT
  RUN. After: a `profile` guard reads the merged profile back with `llvm-profdata show` (through upstream's
  `pgo-profile summarize` where it prints enough): every library present, functions above 1000, a non-zero peak,
  each plan's leg touching at least 25% of the combined profile's functions. A bad profile stops the build NOT
  BUILT, with the readings. The same guard table, read by one more caller; the thresholds are the previous tree's,
  measured then.
- **What is shown.** `pgo-profile summarize`'s output and the collection's own scores in the build's log and the
  bench summary (a throttled collection shows as a score far below a plain run's). `wk-built` in the products records
  the sha, the preset and the profile's sha (the instrumented build's), and the products guard refuses a profile of
  another commit as it refuses products of another commit.
- **Where it runs:** the build on the builder, the collection on the machine the products are for (a profile is the
  machine's: the Mac's on tolken, moose's on moose, a board's on the board, K21b).
- **Cost on tolken, estimated** (to be measured in the first live build; the plain numbers are STATUS.md's and the
  previous tree's): mac-release-pgo per arm: instrumented build 50 to 65 min (cold: new flags), collection 25 to 35
  min (count 1 of each plan at 3 to 5 times plain: sp3 2 min, js3 4 min, motionmark 20 min, merges), measured build
  about 51 min (cold: a new profile) = about 2 h 15 per arm, 4 h 30 for an A/B's two arms; about 100 GB per arm.
  jsc-release-pgo per arm: 3 + 8 + 3 min = about 15 min.
- **The noise floor declared: the build-level A/A** (K19's measurement, and K18's first item). Two workspaces at one
  commit, each with its own mac-release-pgo, compared with `wk bench a sp3 --against b --rounds 5` (and js3,
  motionmark). Its result beside the same-build A/A's says how much the profile and the layout move a score; that
  number is the A/B's floor, and goes in STATUS.md and `wk bench --help`'s method.
- Tests: the three phases' argv for both presets against the fake world; a killed instrumented build re-runs; a bad
  guard stops the collection NOT BUILT; the products guard refuses a profile of another commit; `wk bench`'s default
  preset.
- **Live, in order:** jsc-release-pgo on tolken (cheap, proves CMake's path and `pgo-profile merge`); jsc-release-pgo
  on moose (the container's clang and `libclang_rt.profile`: S-track if missing); mac-release-pgo on tolken; then
  the build-level A/A.

### K21. A/B runs scheduled across several machines, overnight (design; Q5 to Q9 and Q11 to Q13 answered)

The person, 2026-12-04: "Make sure that the A/B track also includes scheduling AB runs across multiple machines",
and: how one overnight run across the Mac, Linux and the Raspberry Pi 5, 4 and 3 should look, with PGO; manage the
dependency graph well; use upstream and real projects, not tools of wk's own ("should we use CI planning tools?").

**The dependency graph, per target machine.** Everything a target needs is a chain in that machine's own pueue:

    build a:gen → collect a → build a:use → build b:gen → collect b → build b:use → bench suite₁ (a vs b) → bench suite₂ → ...

The group runs one task at a time in order, so FIFO is already the chain; `pueue add --after <ids>` (pueue 4.0.5,
read 2026-12-04: "as soon as one of the dependencies fails, this task will fail as well") makes a failed build fail
its benches at once instead of each waiting its settle time and refusing on the products guard. wk queues with
`--after` only when it queues a chain. The three phases of a PGO build are one task (K20), so the chain is two builds
and the benches. Targets are independent of each other: the Mac's chain and moose's run at the same time, and one's
failure loses nothing of the other's.

**Cross-machine edges exist only for a board** (a Pi cannot build): its builder's build, then the products copied to
the board, then the collection on the board, then the raw profiles copied back, the measured build on the builder,
the products copied again, then the benches on the board. See K21b for how that stays one chain.

**No CI tool.** Buildbot (upstream's), GitHub Actions self-hosted runners, Jenkins, Nomad, Argo and Airflow each
bring a daemon on every machine and a server, a second place where ssh and credentials live, a second queue beside
pueue, and conflict with "nothing runs on a schedule" (DESIGN.md) and "the least maintained here". Snakemake and
make-over-ssh would be a DAG of wk's own beside pueue's. pueue, already on every machine, holds the whole graph but
the board edges, and those are one blocking `--on` command inside a board's task. Research table at the end.

**K21a. The Mac and moose together: `wk ab`.** One command typed on the workstation or the controller:

    wk ab <name> <ref-a> <ref-b> [--suites js3,sp3,...] [--on tolken,moose] [--rounds N]

- For each machine it makes two workspaces, `<name>-<machine>-a` and `<name>-<machine>-b` (`wk new` through the
  controller, fleet-unique as N10 decided), checks each out at its ref, and queues the chain above in that machine's
  pueue with `--after`, each step the existing `wk build` and `wk bench` (`--detach`) through `--on`: a loop over
  machines, as `wk status` everywhere already is, nothing that runs on a schedule and no state of its own. The
  suites are those the machine's kind has (moose: js2, js3, micro; tolken: all), the PGO presets by default.
  `wk ab` returns once everything is queued, printing each machine's task ids.
- `wk ab <name> --wait` waits for each machine's last task (`pueue wait`, through `--on`), then prints **the
  morning's report**: per machine, per suite, the bench's `summary.txt` (compare-results' lines; voids and forced
  guards at its top, as today), the guard readings that voided legs, and for a failed task the log's last 30 lines
  and its path; a machine that failed shows its failure where its results would be, and the others' results stand.
  Exit code: 0 when every machine measured. `wk ab <name> --last` prints it again. The report is composed from the
  machines' run directories each time: no file of wk's own.
- Beside each suite's result, the report prints the latest build-level A/A's summary for that suite and machine when
  one exists (K20): the reader sees the floor next to the number, and wk computes nothing.
- The workspaces stay (the results are in them); `wk rm` them when read. Disk is not refused for (Q7: tolken has plenty).
- **One night on tolken, estimated** (K20's and K12's numbers; measured in K12's live step 3): both arms built with
  jsc-release-pgo (30 min) and mac-release-pgo (4 h 30); then, at 5 rounds, js3 in jsc 10 legs of about 2 min = 20
  min, sp3 10 legs of 2.5 min = 25 min, js3 in the browser 10 legs of 5.5 min = 55 min, motionmark 10 legs of 17 min
  = 2 h 50. Total about 9 h 30: typed at 18:00, the benches start about 23:00 and end about 04:00. moose: both arms
  of jsc-release-pgo 30 min, js3 and micro about 2 h. moose's chain ends first; the Mac's bounds the night. If a night
  is 8 h, motionmark gets 3 rounds, or the builds are typed in the afternoon.
- Tests: the chain's argv per machine with `--after`; the report with one machine failed; fleet-unique names.
- Live: an A/A `wk ab aa <sha> <sha> --on tolken,moose` overnight; then a real A/B with K12's deliberate slowdown.

**K21b. The boards (Raspberry Pi 5, 4, 3): images, cross builds, and the chain.** The person, 2026-12-04 evening:
the Pi 3, 4 and 5 exist and had handling in the old design, with both Yocto and Buildroot images (not every Pi
supported both, but both must still work; the Pi 4 and 5 take 32- and 64-bit builds); every board runs the full
browser and the jsc cli as options; all are on the tailnet over Wi-Fi. The old design's facts, read 2026-12-04 from
origin/main and origin/python-core, and the person's rules then, are the base. The rules that stand: "no netboot, at
all" (a network root sits inside the measurement); bench mode "always lives on media of its own"; "A/B testing is
one image, two webkits. There should not be a reboot between them"; "Never write the overclock to the EEPROM";
"stick runs are never compared with SSD runs"; "Every number from a 2.52 board is a profile-guided build's"; a
profile per arm, never shared; the same code on both sides, verified in the running binary.

- **The images** (upstream's and a real project's, built on moose, each a workspace's `wk build <ws> <image preset>`
  (the person, Q11): the image pins that workspace's WebKit, as `webkit-dev-ci-tools` does, and lands under the
  workspace's `build/` like any preset's products. **Yocto rpi5-64 first**, then Yocto rpi3-32 and rpi4-64, then
  Buildroot rpi3, then the Pi 4's and a Pi 5's Buildroot):
  - **Yocto: WebKit's own `Tools/yocto` through `Tools/Scripts/cross-toolchain-helper`**, the image recipe
    `webkit-dev-ci-tools` (`lib32-` for a 32-bit userland), targets `rpi3-32bits-mesa`, `rpi4-64bits-mesa`,
    `rpi5-64bits-mesa` and the derived `rpi5-32bits-mesa` (a 32-bit userland on the 64-bit kernel; a 4K-page kernel,
    `bcm2712d0.dtbo`, `os_check=0`). The image pins the commits of the WebKit that runs on it, and its toolchain
    (`populate_sdk`) is the cross build's. The old tree's layers on top are kept as layers, not tools: meta-wk
    (clang's link cap), meta-wk-tailnet (tailscale and a join unit), meta-wk-wifi, meta-wk-multilib. Yocto
    scarthgap's supported host stops at Ubuntu 24.04 and the SDK image is 26.04, so the image builds in a second
    container (`ubuntu:24.04`), as before; `YOC_CHROMIUM=0`. Hours per image stage; clang alone 146 min.
  - **Buildroot: WebPlatformForEmbedded's `buildroot` fork, branch `wpe`** (pinned; the 2020.02 tag lacks the cog
    defconfigs), the old tree's external defconfigs `raspberrypi3_wpe_2_46_cog` (and 2.38) and the derived
    `raspberrypi4_wpe_2_38_cog`: wpa_supplicant, OpenSSH (dropbear refuses ed25519), TUN and netfilter for
    tailscaled, iptables, python3. No Buildroot defconfig ever existed for the Pi 5, and the Pi 4's never booted (a
    Pi 2/3 kernel config, an LZ4 zImage, 2020-01 firmware on a rev 1.4 board): both are work, after the Yocto images.
    The Pi 3's graphics stack on Buildroot is wpebackend-rdk on dispmanx; the Pi 4's must be KMS (no vchiq GL on
    VideoCore VI): wpebackend-fdo, mesa v3d, weston on DRM.
  - Which image on which board: Pi 3 (armv7, 931 MB): Yocto 32 and Buildroot 32 (zram so Speedometer 3 fits;
    Speedometer 3 did not complete in 10 min at 2.52: the web process held 74% of 623 MB; Speedometer 2 did, 11.27).
    Pi 4 (4 GB): Yocto 64, Buildroot 32 (to be made to boot). Pi 5 (16 GB, D0): Yocto 64 and Yocto 32; Buildroot
    none yet.
  - Every image carries: sshd for root, tailscale with the join unit, Wi-Fi, python3 (run-benchmark, the seat shim),
    weston or cage where the browser needs a compositor, cog and MiniBrowser, a watchdog that reboots unless a run
    holds the board (`/run/wk-keep-running`), `/etc/wk-image` naming itself, the governor at `performance` with the
    clock pinned, disk swap off, `perf_event_paranoid` -1. The Pi 4's config.txt: `arm_freq=1500 arm_freq_min=1500
    arm_boost=0` (it throttles at boost without a heatsink); the overclock only in a per-image config.txt.
- **Boot selection: the old tree's drivers, ported (Q12).** They worked without a smart plug (the person: "boot
  selection was working just fine"): the Pi 3's `os_prefix` line in the rescue's config.txt, the Pi 4's tryboot
  staging, the Pi 5's one-shot `vcmailbox` boot order and `boot_partition`; each armed system disarms itself after
  one boot, so the boot after it is the rescue again whatever happened (origin/main README 567 to 591, `wk boot`,
  `board_driver.py`). They come back as `wk board boot <machine> <image>`: one boot into the named image, waited
  for over the tailnet, `/etc/wk-image` read back. An A/B still never reboots (the rule): selection is between runs,
  queued as the first step of a board's chain when the run names an image the board is not on, and the `image`
  guard refuses a board on the wrong image. No power control is needed; none is planned (N16).
- **The cross build**, on moose, in the image's own toolchain: `build-webkit --wpe --release --cross-target=<target>`
  through `cross-toolchain-helper` (upstream's; the target's `BUILD_WEBKIT_ARGS`, `-DENABLE_WPE_PLATFORM=ON`), as
  preset `wpe-release` for a target and `wpe-release-pgo` (K20's three phases; the instrumented products run on the
  board, its `.profraw` pulled back and merged with the cross SDK's `llvm-profdata`, upstream's `pgo-profile`; the
  SDK's clang: GCC stops at `HAVE_CLANG_PROFILE_RUNTIME`; lld, bug 326282); jobs sized (the old tree: `-j8` at 2560
  MB, unified sources OOM at `-j$(nproc)`). A Buildroot build is `WPEWEBKIT_OVERRIDE_SRCDIR` and `make
  wpewebkit-rebuild` in the fork's tree. Products land in the workspace as a slot: `bin` and `lib` with a manifest
  (sha256 per file, the commit, the preset), copied to the board as `<slot>.part`, checked with `sha256sum -c` on
  the board, then moved into place: an A/B is two slots on one image, no reboot. Full LTO as everywhere (Q10; the
  old tree's boards had none: if the cross link does not fit a job's memory on moose, STATUS records it and the
  board's preset says so).
- **A board is a device of its builder, as an iPhone is of its Mac** (the person, Q13: "adapt upstream's driver,
  not make our own; it already supports iPhones internally"). run-benchmark runs on moose (`kind=board`,
  `builder=moose`, `image=<name>`): its http server there, the board's browser loading from it over the tailnet
  (Wi-Fi, always; the old tree's tunnel did the same), the plan's own count and timeouts, `--local-copy` of the
  pinned payload. The driver is upstream's, adapted: upstream has, since 2026, `browser_driver_manual.py`
  (Igalia: "testing a browser from another device (like an embedded board) than where the server runs"; it rewrites
  `0.0.0.0` to the host's route address and prints the URL) and `linux_minibrowserwpe_driver.py` (MiniBrowser's
  args, `--fullscreen`, the kill of the browser's tree). The adaptation is one subclass, `minibrowser-wpe-remote`,
  registered with `BrowserDriverFactory` as every driver is: `launch_url` runs MiniBrowser on the board over ssh
  (the slot's binary, the URL rewritten to the builder's tailnet address), `close_browsers` kills it over ssh,
  `prepare_env` removes the cache directory, `collect_pgo_profile` pulls the board's `.profraw` (K20; the base class
  declares the hooks). It goes upstream (the same bug as N15's hook), and until it lands it is a patch on the
  workspace's Tools tree, never a file of wk's. Nothing runs on the board but sshd, tailscaled, the compositor and
  the browser: no pueue, no wk, no python of wk's (the image's python3 serves run-jsc-benchmarks' `--remote` for
  the jsc suites, upstream's, from moose). A board's chain is a group in moose's pueue (`pueue group add rpi5`,
  one slot), so three boards run in parallel with moose's own group; `wk bench <ws> sp3 --on rpi5` is a task in
  that group. One code path: the guards table gets the board's rows (clock pinned, `get_throttled`, image, swap,
  display), read over ssh by the same reader, and the quiescing is K22's. The old tree's `board_driver.py`,
  `wk_board_driver.py` and `bench/board.py` are the record, not the code.
- **Suites on a board:** js2, js3 and micro in jsc (cli.js and run-jsc-benchmarks: Ruby on the image, or
  run-jsc-benchmarks' own `--remote` from the builder), and sp2, sp3 and motionmark in the browser. On a 32-bit arm
  JetStream 3's four wasm SIMD tests cannot run (argon2, dotnet-aot, dotnet-interp, transformersjs-bert: JSC enables
  wasm SIMD on x86_64 and arm64 only), so the old tree's subtest exclusions apply to both arms when either is 32-bit
  (`--subtests` is upstream's).
- **What the old lab verified in the running binary, kept as guards:** the reporting WPEWebProcess's executable and
  the mapped library against the slot's manifest, no other libWPEWebKit mapped (`binary`); the ELF class, the
  `*_dri.so` mapped (v3d, not swrast), `/dev/dri` open (`gpu`); the JIT tiers reached, counted from
  `JSC_reportFTLCompileTimes`/`DFG` lines of a warmup leg (FTL 1465/DFG 7317 on the Pi 5's 64-bit arm, DFG 40/FTL 0
  on its 32-bit arm; a 64-bit arm with no FTL or a 32-bit arm with no DFG refused) but read from the warmup leg
  only: the reporting crashed the web process (JITWorker sig=11, 2 of 2 legs); the cache directory removed before
  every launch (4 of 6 Speedometer 3 failures on the Pi 5 were a warm cache; a cached load on the Pi 3 never
  starts); `dmesg` saved on failure. A forced display or a software-composited run "proves the path", never a
  number.
- **A night on the boards, estimated** (the old lab's: sp3 153 s plain on the Pi 5, 7.3 min on the Pi 3; a Pi 5 PGO
  collection of the three plans 15 min): the cross builds are moose's (an arm's three phases about 1 h with the
  collection on the board); then at 5 rounds, the Pi 5 about 4 h for all suites, the Pi 4 about 6, the Pi 3 (jsc,
  sp2, no sp3) about 5. Everything fits one night in parallel with the Mac's.
- **What the person must provide (N16):** the three boards on the tailnet with their media (the Pi 5's NVMe
  workstation install is never written; bench media of its own: SSD, not a stick, for comparable numbers), the
  official supplies and cooling, and a monitor or dummy plug on each board that runs the browser suites (the Pi 4
  was headless, forcing a mode hung its vc4 probe). No power control: the boot drivers never needed it (Q12).

### K22. A benchmark task owns the machine: lockout, aggressive quiescing, confirmed between legs (design)

The person, 2026-12-04 evening: all tasks may set the governor or do whatever they need to ensure exclusive use of
the hardware; the planner accounts for it and locks out other tasks; aggressive quiescing; confirmed repeatedly
between runs so nothing falsifies the results. This replaces K18's per-measure caution for the quiescing itself (an
A/A still records what each changed, so STATUS.md keeps the evidence); K18 keeps what is left after it.

- **Lockout.** While a bench or a collection task runs on a machine, every wk command that would run a process
  there (`wk enter`, `wk run`, `wk test`, `wk samply`, `wk zed`, `wk doctor`'s tasks) is refused naming the task
  and its workspace (`--force` crosses it, the person's); builds and benches typed meanwhile queue behind it, as
  today (one slot), and a chain `wk ab` queues is queued at once, so nothing of another's interleaves with it. The
  cpu guard, read between legs, names anything that ran anyway, and voids the leg.
- **Quiescing, by the task at its start, each a guard with a `fix` (K9), read back, logged in `guards.json`, and
  restored at the task's end** (the fixes are declared once per machine kind in the bench role; `wk doctor` reports
  each as it is):
  - **Linux (moose):** the governor `performance` with `scaling_min_freq` = max (the task's `fix`, root's; moose
    runs `ondemand` today); `irqbalance` stopped and IRQs steered to the housekeeping cores; the system's timers
    stopped for the duration (`apt-daily`, `unattended-upgrades`, `fstrim`, `man-db`, `logrotate`, `e2scrub`, and
    whatever `systemctl list-timers` shows that the role lists); `system.slice`, `user.slice` and every other
    slice but `wk.slice` confined to a few housekeeping cores with `AllowedCPUs=` for the duration (`systemctl
    set-property --runtime`, upstream's shielding on cgroup v2; the task keeps every other core); swap off; THP
    fixed; ASLR on. Each is a `fix` whose read-back is the guard, and the end of the task restores what it changed.
  - **The Mac:** every supported quieting the setup already declares (pmset, Spotlight, updates, screen, the
    wallpaper, brightness, K16's Bluetooth, K17's widgets), Time Machine off (`tmutil disable`, read back), no
    iCloud login (the person's), notifications dismissed (K13), and the user's launch agents that a `launchctl
    bootout gui/<uid>/<label>` really stops (measured once, the list declared in the bench role; the old tree found
    17 of 21 running again within a second after `disable`, so only what stays stopped is listed) booted out at the
    start and bootstrapped back at the end; never `SIGSTOP` (deadlocks), nothing SIP refuses. macOS has no
    governor and no cpusets: the Mac's exclusivity is the browser frontmost on an otherwise empty screen, nothing
    else above a share of a core, and the thermal pressure Nominal.
  - **A board:** the image is quiet by construction (BusyBox init or a minimal systemd, nothing but sshd, tailscaled
    and the compositor); the task kills foreign processes (every process of another ssh login, cog, MiniBrowser and
    the WPE processes, netdata: the old `clear.sh`), pins the clock, holds the watchdog, clears the browser cache.
- **Confirmed repeatedly.** The readings are taken at the task's start (after the fixes), **after every leg**
  (K12's rule) and at the end: the governor and clocks as set, the services and timers still stopped, the slices'
  `AllowedCPUs` as set, `get_throttled`'s "has occurred" bits unchanged, the thermal pressure, the cpu guard's list
  of what ran above a share, the load, the panels and the display on a Mac, the `binary` and `gpu` rows on a board,
  and, on Linux and a board, `dmesg` since the leg's start (Krun's rule: a line is a reading first, a void once a
  measured list says which lines matter: throttling, OOM, USB resets, a Wi-Fi reassociation). A reading that differs
  from the set state voids that leg, the fix re-applies, the leg runs again; a second void ends the run NOT
  MEASURED, naming both. Nothing reads while a leg runs.
- Tests: the lockout's refusals and `--force`; each fix's command, read-back and restore in the fake world; a
  reading that drifted between legs voids the leg and re-applies; the end restores everything.
- Live: on tolken (K22 before K20's collection, since the collection is a browser run), then on moose with an A/A
  before and after the governor and the shielding, each recorded.

## Questions for the person (N14), and the answers so far

Answered 2026-12-04 evening ("This looks good", the boards, exclusive use, PGO worked, Wi-Fi):

- **Q1 (K12). Inner count:** the plan's own count per leg, `--rounds` outer, no new flag. **Accepted.**
- **Q2 (K20). Presets:** `mac-release-pgo` and `jsc-release-pgo` (and `wpe-release-pgo` for the boards) beside the
  plain ones, `wk bench` measuring PGO by default. **Accepted.**
- **Q3 (K20). A profile per arm.** **Accepted** (the previous tree's rule, and it worked).
- **Q4 (K19). ASLR on, nothing more until the build-level A/A asks.** **Accepted.**
- **Q5 (K21). No CI tool; pueue's `--after`, `wk ab` as a loop over machines.** **Accepted.**
- **Q6 (K21a). `wk ab`'s names** `<name>-<machine>-a`/`-b`, kept until `wk rm`. **Accepted.**
- **Q7. Disk on tolken:** "should have lots of disk space": `wk ab` never refuses for space.
- **Q8. The boards:** the Pi 3, 4 and 5 exist; both Yocto and Buildroot must work; the Pi 4 and 5 take 32- and
  64-bit builds; every board runs the full browser and the jsc cli; every device is on the tailnet over Wi-Fi,
  always. K21b is rewritten on that.
- **Q9. The governor, and more:** a task may set the governor and whatever else it needs for exclusive use; wk locks
  out other tasks, quiesces aggressively, and confirms it between runs. K22.

Answered 2026-12-04, 22:30 (the person: "Full lto, otherwise upstream defaults; images are built in workspaces via
wk build preset, yocto rpi5 first. Previously, boot selection was working just fine without a smart plug. We should
adapt upstream's driver, not make our own (note that it already supports iphones internally)"):

- **Q10 (K20). The measured build's flags: full LTO, otherwise upstream's defaults.** `--lto-mode=full` /
  `-DLTO_MODE=full` and nothing else of the previous tree's (`-O3`, dSYMs, frame pointers dropped).
- **Q11 (K21b). An image is a workspace's `wk build <ws> <image preset>`.** Yocto rpi5-64 first.
- **Q12 (K21b). Boot selection by the old tree's drivers, ported** as `wk board boot`; they worked without power
  control. (My reading that they hung was wrong: corrected above.)
- **Q13 (K21b). run-benchmark on the builder with upstream's driver adapted** (the manual driver's URL rewrite,
  the WPE MiniBrowser driver's launch, over ssh), sent upstream; nothing of wk's on the board.

## For the person, not the agent

- Answer pueued's Accessibility panel when K13's setup raises it (the agent says when).
- **N15 (optional, blocks nothing):** send upstream the MiniBrowser driver's PGO hook (`pgo_profile_output_directories`
  on `OSXMiniDriver`, as `osx_safari_driver.py` has it), so `collect-pgo-profiles --browser minibrowser` works for
  everyone; and, if you care, the `echo -e` in `run-jsc-benchmarks`' runscript (K14).
- **N16:** the boards on the tailnet with their bench media, supplies, cooling, a display or dummy plug each (K21b).
  No smart plug: boot selection never needed one.
- Optionally, switch off tailscaled's Screen Recording on tolken: an earlier agent's mistake caused it, and nothing of
  wk's reads the screen over ssh now.

## Research record (2026-12-04 evening; the agents' reading, sources named; nothing here was run)

- **Upstream WebKit main**: `Tools/Scripts/compare-results` (Welch's t over pooled iterations, `-a`/`-b` several files,
  `benchmark_json_merge.mergeJSONs`, Benjamini-Hochberg for the breakdown), `run-benchmark` (`--count`, `--local-copy`,
  `--generate-pgo-profiles`, the browser restarted every iteration, `benchmark_builder.py` applies the plan's patch to
  a local copy too), the plans' counts, `collect-pgo-profiles` and `pgo-profile` (weights 0.6/0.2/0.2, `compression_tool`),
  the xcconfigs (`WK_ENABLE_CLANG_PGO_USE`, `WK_COMPRESSED_OPTIMIZATION_PROFILE_FOLDER`, `copy-profiling-data.py`),
  `Source/cmake/WebKitCommon.cmake` (the CMake PGO options), `osx_minibrowser_driver.py` (no PGO hook),
  `run-jsc-benchmarks` (`--outer`, shuffled plans, "definitely" is non-overlapping 95% intervals; the `echo -e`).
  pueue 4.0.0 `cli.rs` (`--after`).
- **Measurement bias:** Mytkowicz et al., ASPLOS 2009 (environment size, link order; randomise the setup);
  Curtsinger and Berger, Stabilizer, ASPLOS 2013 (layout randomised, the tool unmaintained); Kalibera and Jones, ISMM
  2013 (repeat at the level with the variance; dimension once); Barrett et al., OOPSLA 2017 (warmup is not a given;
  Krun's dmesg invalidation); Blackburn et al., CACM 2008. ASLR on: pyperf's `system tune` documentation.
- **The infrastructures:** Chromium Pinpoint (A and B on one device per iteration, the first arm randomised; the
  smaller of Mann-Whitney U and Kolmogorov-Smirnov; a three-way verdict that asks for more runs); Mozilla Perfherder
  and PerfCompare (t-test against 12 points, 2% thresholds, Mann-Whitney with Cliff's delta, identical pushes
  flagging 13 regressions: the multiple-comparisons problem); Chromium's and Firefox's PGO (shared vs per-build).
- **The OS:** pyperf `system tune` (governor, min = max, irqbalance, turbo; checks ASLR and isolcpus); LLVM's
  benchmarking guide; Ubuntu's and SUSE's shielding with systemd `AllowedCPUs=` (cset dead on cgroup v2); temci
  unmaintained; Raspberry Pi's `config.txt` and `vcgencmd get_throttled` documentation (bits 0 to 3 now, 16 to 19
  has occurred; `arm_boost`, `force_turbo`, `temp_limit` 85 °C); Apple silicon QoS (taskpolicy demotes only; no
  pinning), `powermetrics` thermal pressure, Low Power Mode.
- **Layout tools:** lld `--shuffle-sections` and `--randomize-section-padding` (LLVM 20, written for A/B testing;
  ELF only); Apple's linker has neither.
- **Orchestration (for a six-machine fleet):** pueue (`--after`, groups, `wait`; within one daemon) low burden;
  make-over-ssh very low but a DAG of its own; Snakemake and Nextflow medium, no ssh executor; Buildbot, GitHub
  Actions runners, Jenkins, Nomad, Argo, Airflow: a daemon per machine and a server.
- **The previous tree** (origin/main, origin/python-core): `build/mac-pgo.sh`, `lib/wkpgo.py`, `docs/HANDOFF-*.md`,
  `docs/Urgent/*`, `bench/mac-ab.sh`; the numbers and lessons quoted under K20 and "What works today". The bench lab
  (read the same night): `image/yocto.sh`, `image/yocto-build.sh`, `image/buildroot/external/configs/README`,
  `image/boards/rpi5/*`, `boot/*` (`pi-sd`, `pi-tryboot`, `rpi5-usb`, `rpi-eeprom.sh`), `bench/onboard/*.sh`,
  `bench/wk_board_driver.py`, python-core's `lib/wk/bench/board.py`, `boot/machines/rpi{3,4,5}.conf`,
  `docs/HANDOFF-boot.md`, `docs/HANDOFF-netboot.md`; the facts and rules quoted under K21b.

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
  which holds Screen Recording, for the panels guard's window images, and Accessibility, for the dismissal). Never
  read the screen over ssh: macOS asks the person on behalf of the ssh server. Consent panels are always the person's
  to answer, once per Mac: since K22 (in code 2026-12-06) pueued is a copy at one path signed by wk's own identity,
  so its grants outlive a pueue pin, and run-benchmark's screenshots are skipped by wk's harness.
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
2026-12-04 evening and Q10 to Q13 at 22:30 (recorded under Questions). Q14 to Q22 (the boards) were answered the same
day they were asked, 2026-12-06, and Q23 and Q24 the same evening. Q26 to Q36 were answered 2026-12-07; Q37 (the rescues' LAN addresses) was read, not asked, 2026-12-07 night. K21b is written on the answers.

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

Since K22 (in code 2026-12-06, not run on a Mac): the consent panels (Accessibility, and Screen Recording, which
the panels guard's window images keep needing) are asked for the signed pueued at `~/wk/pueue/pueued`, once per Mac
and never again at a pueue pin; the first setup after K22 asks both once more. run-benchmark's screenshot no longer
wants Screen Recording: wk's harness skips it.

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
  (WebKit bug 292793). wk now always passes `--diagnose-directory`, and since K22 (in code 2026-12-06) its legs run
  through wk's harness, which takes no screenshot. Neither is proven in a full run yet.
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

**The boards** (K21b, rewritten 2026-12-06): after K22's board fixes (the clock pinned and read as the real
clock, the throttle's sticky bits, chronyd stopped, Wi-Fi power save off, the cache cleared), what the first A/As
still show: the first launch of a new slot (the Pi 5's round-1 effect), a clock pinned below the maximum against
the Pi 5's fan steps, Bluetooth and Wi-Fi power save each measured by an A/A, `MemAvailable` on the Pi 3; never
core isolation on four cores (below the floor).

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

**K21b. The boards (Raspberry Pi 5, 4, 3): the matrix, images, cross PGO builds, the chain (rewritten 2026-12-06; the person's answers of the same day folded in; Q23 and Q24 answered the same evening).**

Rewritten 2026-12-06 after four readings (the research record, at the end): the old tree's board record on origin/main
and origin/python-core, including the deleted `docs/HANDOFF-release-ab-2.46.md`, `HANDOFF-pi-deploy.md` and
`HANDOFF-netboot.md`, read from history; upstream WebKit at c192da3a (2026-12-04: `Tools/yocto`,
`cross-toolchain-helper`, the CMake options, the drivers, the perf bots' config, and the webkitglib/2.46 to 2.54
branches); the WPE Buildroot fork, upstream Buildroot, meta-webkit, meta-clang and meta-raspberrypi; the Pi's own
firmware documentation; and the noise literature as it applies to a four-core board. The person's rules of 2026-12-04
stand: no netboot, bench media of its own, one image two WebKits and no reboot between them, no overclock in the
EEPROM, stick runs never compared with SSD runs, a profile per arm, the running binary verified. Nothing here was run.

**The old tree's record, corrected.** PGO ran end to end on a board once: the Pi 5, 64-bit, Yocto, 2.52, 2026-09-09
(the collection of sp3, js3 and motionmark 15 min on the board; about 2 MB of profile a plan; the measured build
without LTO). The Pi 3 and the Pi 4 never had a PGO build (their profiles existed as presets, "owed"); no
PGO-against-plain score exists for any board; no board A/A was ever run; the jsc shell suites never ran on a board.
What ran: sp2 on every board (the Pi 3 at 2.38, 2.46 and 2.52; the Pi 4 64-bit at 2.46, 2.48 and 2.52; the Pi 5
64-bit at 2.46 and 2.52, 32-bit at 2.46), sp3 on the Pi 4 (22 min at 4 iterations, software-rendered, no display) and
the Pi 5 (two legs of three failed on a warm cache), motionmark only inside the Pi 5's collection. The release A/Bs
2.46 against 2.52 (two images, a reboot between arms): the Pi 3 13.6% slower at 2.52 (p 0.0000), the Pi 4 1.6%
slower, the Pi 5 32-bit against 64-bit not significant. Spreads: sp2 about ±1 to 2% on the Pi 3, ±2.4% on the Pi 4,
1.8% within a run on the Pi 5, with a first-round effect (51.0, then 45.8, 45.2, 45.6, 45.9) whose removal flipped
the sign of a 0.8% result, and about 2% between sessions of one build. The Pi 3's sp3 never completed (the web
process held 74% of 623 MB; a 10 min timeout), its js2 ran 34 min and OOMed without swap. The Pi 4 (rev 1.4, 4 GB)
cannot run the dispmanx stack at all (every web process died registering vchiq on both kernels), its Buildroot
image never reached userspace, its stick fell off the USB bus under write load, and it wedged after about 20
reboots in one A/B (raspberrypi/firmware#1559). The Pi 5's 32-bit userland took four fixes of the old tree's own
(a 4K-page kernel: meta-raspberrypi's 16K one segfaults every 32-bit binary; `bcm2712d0.dtbo`; `os_check=0`; a
glibc multilib header).

**The matrix (Q14).** Read 2026-12-06. "PGO" means upstream's CMake PGO (`ENABLE_LLVM_PROFILE_GENERATION`,
`USE_PGO_PROFILE`, clang only), which exists on main and on 2.52 (94556bd2, 2026-04-10, cherry-picked) and on
neither 2.46 (upstream's nor the WPE fork's wpe-2.46: the option is declared and not wired). ToT's 32-bit ARM is
CLoop: the ARMv7 JIT was disabled at runtime on 2026-03-13 (in 2.54) and removed on 2026-08-01 (857bd433), and
`ENABLE_C_LOOP` turns WebAssembly off; 2.52's is Baseline and DFG (no OMG, no YarrJIT). Every webkitglib branch
from 2.46 to main pins the same Yocto scarthgap layers (poky 5.0.18, meta-raspberrypi, meta-webkit c2ff9fad,
meta-clang's scarthgap-clang20: clang 20.1.1 and lld), the image installs the dependencies and not WebKit
(`packagegroup-wpewebkit-depends`), and `build-webkit --cross-target` builds the checkout's WebKit in the SDK; so one
image per board and width hosts 2.46, 2.52 and ToT alike, and a cross-version A/B is one image, two WebKits, no
reboot (the old tree's `--ab-systems` reboot goes). **The person, 2026-12-06:** PGO is only needed for 64-bit; the
Pi 5 at 2.52 should work with Yocto on 64 and 32-bit; 32-bit ToT is not wanted, only the builds before CLoop (2.46
and 2.52); Buildroot should work for the Pi 3 and the Pi 4, from Igalia's Buildroot repository on the right branch
(below); 2.46 is Igalia's own branch (`webkitglib/2.46` in WebKit/WebKit), never the WPE fork's. So the matrix:

| Board, width | 2.52 and ToT, 64-bit: Yocto, PGO | 2.46 and 2.52, 32-bit: Yocto, plain | 2.46: Yocto, plain | Buildroot (plain; 2.46 and 2.52 where the repository has them) |
|---|---|---|---|---|
| Pi 5, 64 | yes: `rpi5-64bits-mesa` (since 2026-05-19; no upstream CI); the one cell PGO ran in | (64-bit) | with work: 2.46's tooling has no Pi 5 target, so 2.46 sources build in the image's SDK (unverified) | no: no Pi 5 of any Buildroot WPE tree read |
| Pi 5, 32 | (32-bit: no PGO) | with work: no upstream target; a target of wk's own in the workspace's `Tools/yocto`, derived as the old tree's (poky lib32 multilib under the 64-bit kernel, `armv7vethf-neon-vfpv4`, a 4K-page kernel, `bcm2712d0.dtbo`, `os_check=0`, the glibc header), sent upstream when it works (N22); 2.52 (Baseline and DFG) and 2.46 | same | impossible: no Buildroot config builds a 64-bit kernel under a 32-bit userland |
| Pi 4, 64 | yes: `rpi4-64bits-mesa`, **upstream's perf bots' own target** (`WPE-Linux-RPi4-64bits-Mesa-Release-Perf` for main, v252 and v254; 14 Pi 4 workers run run-benchmark on the board) | (64-bit) | with work (no PGO wiring; plain) | see below |
| Pi 4, 32 | (32-bit: no PGO) | yes: `rpi4-32bits-mesa` (a 32-bit kernel and userland, cortex-a7 tune); 2.52 and 2.46 | yes | see below |
| Pi 3, 32 | (32-bit: no PGO) | yes: `rpi3-32bits-mesa` (mesa vc4 on KMS); 2.52 and 2.46; **every suite, zram making sp3 and js2 fit** (the person; the old tree's sp3 never completed at 623 MB free and its js2 OOMed without swap: the zram's size is found live) | yes | see below |
| Pi 3, 64 | not wanted (never booted; 931 MB) | | | |

Not built: any 32-bit ToT (CLoop since 857bd433; no WebAssembly), any 32-bit PGO, the Pi 3 64-bit. A 32-bit arm
at 2.52 is Baseline and DFG (no OMG, no YarrJIT); 2.46's is Baseline and DFG with YarrJIT. 2.46's armv7 LLInt fix
for clang 20 (e2307d2a) is in 2.52 and not in `webkitglib/2.46` (2.46.7, 2025-03), so a 2.46 32-bit build may need
the SDK's GCC (`build-webkit --cross-target` takes `CC`/`CXX`; a plain build, so GCC is fine): the first 2.46 live
step says. JetStream's wasm SIMD subtests are excluded on both arms where either is 32-bit (`--subtests`).

**Buildroot for the Pi 3 and the Pi 4 (Q14, Q24).** The person: "confirm you are using the Igalia buildroot repo on
the correct branch". Read 2026-12-06: **no Igalia Buildroot repository is alive.** `Igalia/buildroot-wpe` (a
BR2_EXTERNAL overlay: raspberrypi2 and 3 defconfigs of the dispmanx era) last changed 2018-11, `buildroot-wpe-old`
2018-05, and there is no `Igalia/buildroot`; wpewebkit.org's "get WPE" page names Yocto (meta-webkit, and Igalia's
`meta-wpe-image`, a kas BSP for the Pi 3, 4 and 5, pushed 2026-12-02) and no Buildroot. What Igalia maintains for
Buildroot is **upstream buildroot.org's packages**: `package/wpewebkit`, `cog`, `libwpe` and `wpebackend-fdo` are
Adrian Perez de Castro's in DEVELOPERS (wpewebkit 2.50.5, cog 0.18.5, wpebackend-fdo 1.16.1 on master and the
2026.02 LTS; no 2.52 yet), beside upstream's own `raspberrypi3`, `raspberrypi4`, `raspberrypi4_64` and `raspberrypi5`
defconfigs, which carry no WPE or graphics. The other tree is the one the old tree used, WebPlatformForEmbedded's
fork, branch `wpe` (Buildroot 2020.02, GCC 11 and 12, kernel 5.15; the Pi 3's release-pinned
`raspberrypi3_wpe_2_46_cog` and `2_50_cog`, dispmanx; the Pi 4's `raspberrypi4_wpe` on Mesa and KMS with no release
pin, whose 2020-era firmware never booted the old tree's rev 1.4 board; Igalia people push branches to it; no 2.52).
**The person, the same evening (Q24): "upstream means WebKit upstream, so wpewebkit": the WPE WebKit project's own
tree, WebPlatformForEmbedded/buildroot, branch `wpe`, as the old tree had it** (read as such; the alternative below
is not taken). Its Pi 3 is the release-pinned `raspberrypi3_wpe_2_46_cog` plus the old external's four additions
(wpa_supplicant, OpenSSH, TUN and netfilter, iptables); its Pi 4 is `raspberrypi4_wpe` (Mesa and KMS, cog on DRM,
no release pin) given the WebKit release by the external's defconfig as the old tree derived it, and made to boot on
a rev 1.4 board (the old tree's never did: a 2020-01 firmware and an LZ4 zImage; the kernel and firmware pins are
the first live step). The alternative that was offered and not taken: (b) **upstream Buildroot's 2026.02 LTS with a
BR2_EXTERNAL tree of ours** (a defconfig per board on upstream's `raspberrypi3` and
`raspberrypi4`: Igalia's `wpewebkit` and `cog` packages, weston on DRM, mesa, wpa_supplicant, OpenSSH, tailscale's
needs; data files, as the old tree's external was), the WebKit version the workspace's checkout through
`WPEWEBKIT_OVERRIDE_SRCDIR` (2.46 and 2.52 both build with Buildroot's GCC 14; ToT would too but is not wanted at
32-bit), and the external sent upstream where it is general. Either way a Buildroot image is 32-bit, plain (GCC: no clang in either), its cog or
MiniBrowser on the image's compositor, and it is `image-rpi3-32-buildroot` and `image-rpi4-32-buildroot`, built in a
container of the base's own release as before. Whether the image is Yocto's or Buildroot's, the board runs the same
suites the same way (run-benchmark on the board), and a Buildroot number is compared with a Buildroot number.

**Images: `wk build <ws> <image preset>` (Q11), one per board and width, upstream's helper and nothing else.**
`image-rpi5-64`, `image-rpi4-64`, `image-rpi4-32`, `image-rpi3-32` are `Tools/Scripts/cross-toolchain-helper
--cross-target=<target> --build-image --image-extras <wk's fragments>` run in the SDK container on moose (the helper
special-cases `WEBKIT_CONTAINER_SDK=1`; 18a9a4ac fixed pseudo for the 26.04 SDK's glibc; hours per image, about 120
GB a lane in the old tree), the SDK built the same way (`--build-toolchain`), the `.wic.xz` and `.tar.xz` under the
workspace's `build/`; `image-rpi3-32-buildroot` is the fork's defconfig built in its own container as before. What
the old tree added as layers of its own (meta-wk, meta-wk-tailnet, meta-wk-wifi, meta-wk-multilib) becomes
**upstream's image-extras fragments** (`Tools/yocto/image_extras/<name>.conf`, chosen with `--image-extras a+b`,
each a few lines of `IMAGE_INSTALL:append` or `PACKAGECONFIG`, as upstream's `netdata.conf` and `chromium.conf`
are), in the workspace's tree and sent upstream (N22): (the profile runtime a PGO build links needs no fragment: upstream's SDK holds libclang_rt.profile through
compiler-rt-sanitizers' staticdev package, as the old tree found; a `pgo` fragment that added compiler-rt's own was
refused by dnf as a duplicate file, 2026-12-07) `tailscale` (the package and the
join unit, the Wi-Fi credentials the wifi role already holds), `bench` (chrony, the watchdog unit that reboots unless
`/run/wk-keep-running` exists, the governor at `performance`, swap off, zram only on the Pi 3,
`perf_event_paranoid` -1, Wi-Fi power save off, Bluetooth off, and the board's `config.txt` pins below). The image's
identity is upstream's own: `/usr/share/cross-target-info-version` ("<target> <hash>", the hash over the target's
confs, the patch, the helper and the fragments' contents) and `/usr/share/cross-target-info-image-extras`, which
`cross-toolchain-helper --check-if-image-is-updated running` reads on the board; the `image` guard reads those two
files, not a marker of wk's. A fragment's change changes the hash, so an A/B's two arms are on one image by
construction. The image also records what two arms must share and a result must name: the kernel's page size (the
Pi 5's default `kernel_2712.img` is 16K, `kernel8.img` 4K), the firmware's and the EEPROM's versions (the Pi 5's
2024-09 bootloader retuned SDRAM by 10 to 20%), and `config.txt`.

`config.txt`, per image, the old tree's and the research's: the Pi 4 `arm_freq=1500 arm_freq_min=1500 arm_boost=0`
(boost throttles without a heatsink: "a run that throttles partway is quietly two measurements"); the Pi 5 at its
stock 2400 with the Active Cooler, `arm_freq_min=2400`; the Pi 3B+ `temp_soft_limit=70` (its default 60 °C soft
limit drops 1400 to 1200 MHz; the old tree saw `0x80000` during sp3) with a heatsink; every board
`core_freq_min=core_freq` (the core clock drives the L2 and the memory bus; a Pi 3 measurement lost 30% of memory
throughput at the minimum); `temp_limit` left at 85; never `force_turbo` with `over_voltage` (the warranty bit) and
never an overclock in the EEPROM; `dtoverlay=disable-bt`; no `video=` forcing (it hung the Pi 4's vc4 probe
headless; a dummy plug's EDID gives the mode, and the `display` guard requires 1920x1080 at 60 Hz: MotionMark's
score is its rAF rate's, and a 4K60 mode raises the Pi 4's core clock). The overclocked Pi 5 of the old tree's `-oc`
preset is not kept.

**Media, remote flashing and recovery (rewritten 2026-12-07 evening, after the person: "I'm not flashing the pi, wtf?
I told you, we need to be able to do this in an automated way! Our A/B testing needs to be able to test whole images,
not just WebKit versions").** Two readings of 2026-12-07 were wrong: the first flash was left to a person, and the A/B
was two WebKit builds on one image. What stands from that day: the image fragment, the slot layout's idea (two image
slots on the bench medium), `wk board flash`'s shape (the image streamed, written by the board, read back, booted once,
verified over the tailnet), the firmware's one-shot as the fallback, and the old tree's lessons. What changes: the
rescue is permanent and is the writer, the default boot is the rescue and every bench boot is a one-shot, the two
slots are the two arms of an image A/B, and a first install is `wk board flash` typed on the rescue the board runs today.

- **The boards are on the LAN, on no tailnet (the person, 2026-12-07 evening: "there is no reason for them to hold
  credentials. ssh with password auth and don't save their keys"; "the board doesn't need a separate tailnet, and it
  should use the same wifi credentials as moose and tolken"; "all passwords are their defaults except rpi5 which is 1";
  "rpi5 has a usb ssd plugged in").** A board and its rescue are on the fleet's one Wi-Fi with their builder, reached as
  root at `<name>.local` (the image's avahi) by password through OpenSSH's own askpass (`lib/wk/core/askpass.sh`,
  `SSH_ASKPASS_REQUIRE=force`: no terminal, no sshpass), their host keys never checked nor saved (`LAN` in machine.py; a
  Yocto debug image's root has no password, the Pi 5's system has `1`); a board holds the Wi-Fi password, nothing else of
  wk's. The Pi 5's rescue is the system on its NVMe today (`rpi5-rescue.conf`: host rpi5, password 1) and its bench
  medium is the USB SSD plugged into it, the Pi 4's shape. The tailscale fragment is gone; the first install writes the
  board's name and the fleet's Wi-Fi block (`wk key set wifi-ssid`, `wifi-password` on alce, delivered to every Linux
  server by the credentials role, the block made by `wpa_passphrase` on the builder) on wkdata, which the image's units
  read at the first boot. The builder resolves `.local` (libnss-mdns, the bench role). K21b-25.
- **The boards today (read 2026-12-07 evening from alce):** `rpi4-rescue` and `rpi3-rescue` are on the tailnet, the
  old tree's rescue systems on their SD cards (plain sshd: they publish no Tailscale SSH host key, so wk's ssh needs
  their keys once, Q34); the old `*-bench` nodes have been offline for two to three months; `rpi5` is on the tailnet
  and refuses ssh from alce under the tailnet policy, as root and as the person (Q33). These rescues are the way in:
  nothing is carried to a board.
- **The mechanism, the same on every board: the firmware's partition-level one-shot.** The bench medium holds three
  systems, each with its own boot partition and root: the rescue (r), arm a, arm b. `autoboot.txt` on the first
  partition names the rescue's boot partition as the default; `reboot "<n>"` boots slot a's or b's boot partition
  exactly once (the partition number travels in registers that survive the reset; the firmware consumes it), so a
  panic, a hang's watchdog reset or a power cut lands in the rescue. Nothing is ever committed: the rescue is the only
  committed system, and a bench system is always one failed boot from it. Documented for the Pi 4 and 5 (the EEPROM's
  `boot_partition` and `reboot <n>`), used by NOOBS for a decade, and stated for the Pi 3's bootcode.bin by a Pi
  engineer (2026-08-04: `autoboot.txt` "is loaded by bootcode.bin on Pi3 ... supported on all models and was used to
  support NOOBS"); the Pi 3's bootcode.bin must sit on partition 1, which is the rescue's boot partition. The file-level
  `tryboot` and `os_prefix` of the morning's design go: a slot is a partition pair, and the firmware blobs are per
  slot, so a firmware change is fail-safe too.
- **One layout, MBR, seven partitions, the rescue first** (revised 2026-12-08 for the Pi 3's one card): p1 `boot-r`
  vfat, active, with `autoboot.txt` (`[all] boot_partition=1`) and the rescue's firmware, kernel, device trees,
  overlays and cmdline; p2 `root-r`; p3 `boot-a`; p4 the extended partition wic makes; p5 `root-a`; p6 `boot-b`; p7
  `root-b`; p8 `wkdata`, what no flash loses (tailscale's state, the Wi-Fi network, the journal, `/var/wk`), shared by
  the three systems. The boot partitions carry the same files, with `cmdline-r/a/b.txt` naming each system's root (2,
  5, 7) and `config.txt` choosing one by the firmware's `[boot_partition=N]` filter (1, 3, 6); the roots are the
  image's rootfs at build time, 6 GiB each. The firmware boots a partition by number whether primary or logical, which
  is NOOBS's layout and `reboot "<n>"` on every model. The rescue first means a board whose one card carries an old
  rescue on p1 and p2 (the Pi 3 today) takes p3 to p8 from the image and keeps that rescue; a board with its own
  medium takes the whole image. The rescue slot is the bench image in a role: never benchmarked, rewritten only by a
  `wk board flash --rescue` typed from a bench slot, rarely. Roots by device name, one medium per board as before (the
  Pi 4's SSD `sda`, the Pi 5's NVMe `nvme0n1p`, the Pi 3's card `mmcblk0p`). The first layout of 2026-12-07 (three
  boot primaries first, 8 GiB roots) was built once (16:33) and is superseded.
- **The medium per board** (revised 2026-12-07 night, K21b-24 read from the firmware's documentation). The Pi 4: its
  USB SSD, written whole; its rescue SD card stays in as the last-ditch fallback behind it. The Pi 5: its USB SSD,
  written whole (the person: "rpi5 has a usb ssd plugged in"; the NVMe holds the old system, which the order keeps
  last). The Pi 3: its one SD card, so the layout lives behind the running rescue: the first install writes partitions
  3 to 8 of the card the rescue runs from (the rescue's own p1 and p2 untouched: the old tree's pi-sd, which wrote "p3
  and up and never addressed p1-p2"), and the rescue slot is then the old rescue itself. The EEPROM's boot order is
  wk's, set once at the first install (Q36): the bench medium first, then the rescue's (`0xf14` on the Pi 4: USB, SD;
  `0xf614` on the Pi 5: USB, SD, NVMe), with `BOOT_WATCHDOG_TIMEOUT=60` (the bootloader's own watchdog, cancelled once
  the kernel starts, which `kernel_watchdog_timeout` in config.txt then takes over seamlessly: a board that wedges in
  the firmware stage resets into the default partition, the rescue). It has to be first: the one-shot `reboot "3"`
  from the SD rescue would not reach the SSD's partition 3 (the firmware's PARTITION_WALK walks the partitions of the
  medium it is on, the card's, and boots the rescue again), so no image boots from a second medium before the order
  is the medium's. The old rescues carry no rpi-eeprom (read 2026-12-07), so the update is a file the image carries:
  wk-ab.bb makes it at build time with upstream's own `rpi-eeprom-config` and `rpi-eeprom-digest` from the firmware
  rpi-eeprom ships (its default config, less its order, plus wk's two lines; deployed as `wk-pieeprom.upd`,
  `wk-pieeprom.sig`, `wk-recovery.bin` and the readable `wk-eeprom.txt` in every boot partition, under names the
  bootloader ignores), and the first install copies them onto the rescue's own boot partition under the bootloader's
  names (`pieeprom.upd`, `pieeprom.sig`, `recovery.bin`) and reboots plainly: the ROM runs recovery.bin from an SD
  card (the Pi 4), the bootloader self-updates from any other medium (the Pi 5's NVMe, ENABLE_SELF_UPDATE's default),
  the EEPROM is written and the board resets into the new order: the medium's partition 1, the image's own rescue
  (slot r), from which slot a is booted once as any flash boots a slot. The image carries no rpi-eeprom itself (the
  `eeprom` row of `wk doctor` reads `vcgencmd bootloader_config`), and the Pi 3's image carries no update (no EEPROM):
  its first install boots slot a from the rescue directly.
- **First install, zero-touch (K21b-22):** `wk board flash <board> <ws>` typed on the builder reaches the board's rescue
  (`rpi4-rescue`, `rpi3-rescue` by their tailnet names; the Pi 5's by its LAN address, Q37), streams the workspace's
  `.wic.xz` over ssh, and the rescue writes it: on the Pi 4 and 5 the whole bench medium (`xz -dc | dd of=/dev/<medium>
  conv=fsync`, nothing stored on the board, read back by sha256 over the written length as the old tree's helper did),
  on the Pi 3 its partitions behind the rescue (the image's p3 to p8 copied by offset into the card, the MBR given the
  image's entries 3 and 4: the one board-specific step, since the Pi 3 has one medium); the Wi-Fi network and the
  board's name put on wkdata; then the EEPROM step above where the image carries it, the plain reboot, slot r waited
  for as `<name>.local` and `wk-ab boot a`, or on the Pi 3 `reboot "3"` (slot a) once; the board waited for, the
  version file read back; the rescue is where it returns otherwise, said with what to look at (the boot order or the
  Wi-Fi). Later flashes, from a bench slot or the rescue slot into one arm's two partitions, as the morning's WRITE
  did with its read-back.
- **The A/B of whole images (K21b-23).** `wk ab` compares each arm's image hash (upstream's version line, computed
  from the ref's `Tools/yocto`, the patch and the fragments, what the image build records in `wk-built`): equal, one
  image is on the board, both arms are WebKit slots on it, no reboot, as built; different, each arm is an image, A in
  slot a and B in slot b (both flashed from the rescue if they are not there: the `image` guard reads each slot's
  version file), and a leg is: `reboot "<the arm's boot partition>"` from whatever runs, the tailnet waited for, the
  warm-up leg (every boot is a new machine state), the leg, the readings, the next arm. A boot per leg, as the old
  tree's `--ab-systems` ran (n*2+2 boots; the Pi 4 wedged in the firmware stage after about twenty, raspberrypi/
  firmware#1559, which `BOOT_WATCHDOG_TIMEOUT` in the EEPROM returns from: Q36). The rounds, the drawn pairs, the
  guards and compare-results are the same code; the leg gains a boot step.
- **Recovery:** a bench slot that does not come up is a one-shot that expired: the rescue is up, as `<name>.local`, and
  `wk board boot` reads it; a bench medium with no bootable partition falls to the old rescue (the Pi 4's SD card, the
  Pi 5's NVMe), second and third in the order; the Pi 3's rescue partitions are never written by a bench flash.
  Nothing on the fleet powers a board on: a wedge in the firmware stage is the EEPROM watchdog's on the Pi 4 and 5
  (Q36, `BOOT_WATCHDOG_TIMEOUT=60`, reset into the rescue) and a person's on the Pi 3.
- **What the morning's code keeps:** `ab.conf` and `wk-ab.bb` (the units, wkdata, the watchdog drop-in; the wks and
  the script change: K21b-21), `wk board flash`'s task, waits and verification (its WRITE changes: K21b-22), `wk board
  boot`'s hold, the noise work, `wk ab`'s chain. The images built 2026-12-07 15:07 and 15:42 are of the file-level
  layout and are not flashed.

**The cross build: `wpe-release` and `wpe-release-pgo` for a board, as upstream builds it.** A board is a machine
of `kind=board` with `builder=moose` and `image=<preset>`; `wk build <ws> wpe-release --on rpi5` runs on the builder,
in the SDK container, as `build-webkit --wpe --release --cross-target=<the image's target>` through
`cross-toolchain-helper` in the image's own SDK (the helper exports the target's `BUILD_WEBKIT_ARGS`; clang 20 by
default; `ENABLE_WPE_PLATFORM` is forced on at ToT and defaults on at 2.52, so no flag), jobs sized by memory as
`sizing` does, the products under the helper's own `WebKitBuild/<target>/` layout. The measured phase: full LTO with
lld and `-z now` (Q10, N19; Yocto's default LDFLAGS carry `-z relro -z now` already). The Buildroot build is the
fork's `WPEWEBKIT_OVERRIDE_SRCDIR` and `make wpewebkit-rebuild`, GCC, plain. **Deployment is a slot**: `bin` and
`lib` with a manifest (sha256 per file, the commit, the preset, the profile's sha) tarred over ssh to
`/var/wk/slots/<ws>-<preset>/`, checked with `sha256sum -c` on the board, two slots on one image; the `binary`
guard reads the running WPEWebProcess's executable and mapped library against the manifest at every leg, as the old
lab did. A board's 2.46 build is the WPE fork's `wpe-2.46` fetched into the WebKit workspace (any commit is a ref;
the workspace stays WebKit's).

**PGO on a 64-bit board: WPE's own procedure, the collection on the board.** `wpe-release-pgo --on rpi5` (the Pi 5
and the Pi 4 at 64-bit; a 32-bit board measures `wpe-release`, the person's) is K20's three phases, the Linux path's commands (STATUS.md 2026-12-05 evening, Lauro Moura's hackfest procedure): (1) the
instrumented cross build (`-DENABLE_LLVM_PROFILE_GENERATION=ON`, the SDK's profile runtime (compiler-rt-sanitizers'), the patch for Swift as on
moose) into `<products>-gen`, deployed as the `-gen` slot; (2) **the collection**: the board's own suites' legs at
count 1 (K12's `Leg`s, run where a bench's legs run, below) with `LLVM_PROFILE_FILE=/var/wk/pgo/%m_pid%p.profraw` in
MiniBrowser's environment (the processes dump in their SIGTERM handlers since 315631@main; the driver's kill is a
SIGTERM, then a wait, then SIGKILL: the old tree waited 1 s and never measured whether every process dumped, so the
gate counts `.profraw` files against the processes the run had), bwrap sandboxing off, the directory cleared before
and pulled back (`tar` over ssh) after each plan, `llvm-profdata merge` per plan and weighted across plans by the SDK
container's own `llvm-profdata` (the toolchain that wrote them), `llvm-profdata show` read as K20's gate (functions
above `wk_pgo_functions`, a non-zero top count, each plan's leg touching 25% of the whole: the 25% was calibrated on
the Mac and is read, not trusted, on the first board collection); for jsc, JetStream 3's `cli.js` in the slot's jsc
over ssh, as moose's is in the shell; (3) the measured cross build (`-DUSE_PGO_PROFILE=ON -DPGO_PROFILE_PATH=`, full
LTO, lld, `-z now`), deployed as the arm's slot. The collection is gated as every browser run is (the guards, the
`gpu` row: v3d mapped, not swrast, since a software-rendered collection profiles the wrong code and writes every file
the build expects). A profile per arm (Q3): a board A/B costs two collections. Nothing reads a driver hook:
`LLVM_PROFILE_FILE` is the whole mechanism, so N21's harness is the Mac's alone.

**Driving the suites (Q15, the person 2026-12-06: "match upstream"): run-benchmark on the board, as upstream's Pi 4
perf bots run it.** Upstream's
`CrossTargetDownloadAndPerfTestFactory` (Tools/CISupport/build-webkit-org, read 2026-12-06) runs on a worker that
*is* the Pi: it checks the running image with the helper, downloads the cross build, and runs
`browserperfdash-benchmark` (run-benchmark's plans) on the board, its http server local; the open tree has no
device, remote or iOS driver (`browser_driver/` at c192da3a: manual, the linux drivers, the osx drivers; the cog
driver removed 2026-09-28), and `browser_driver_manual.py` only prints the URL. So Q13 is revised:
a board's leg is `run-benchmark --browser minibrowser-wpe --plan <p> --local-copy <payload> --output-file ...` typed
over ssh on the board, from the workspace's `Tools/Scripts` synced to the board's medium (a sparse tree; the image
has python3), the plan's own count, the payloads synced once (JetStream 3 690 MB, Speedometer 3 119 MB, pinned as
the bench role pins them), the JSON pulled back; MiniBrowser from the slot (`run-minibrowser --wpe` or the binary,
`--fullscreen`, on the image's weston on DRM, the uinput seat the old lab needed for cog checked for MiniBrowser);
nothing of wk's on the board but upstream's scripts, and **the network out of the leg** (the old tree's reverse
tunnel and Wi-Fi page loads are gone; the rule "nothing talks to a machine while a leg runs" holds). The jsc suites:
`run-jsc-benchmarks --remote root@<board>` for micro (upstream's own remote mode: it tars the VMs and benchmarks,
runs `runscript` over ssh, reads the output), JetStream's `cli.js` over ssh for js2 and js3, compare-results on
moose as everywhere. Not done: a driver of wk's on moose (the manual driver's URL rewrite and the WPE driver's launch
over ssh), which was Q13's shape before the perf bots were read. On a 32-bit arm JetStream's wasm SIMD subtests are excluded on both arms (the old tree's list, `--subtests`
upstream's);

**The chain (K21; Q16, the person 2026-12-06: "sure").** A board's work is tasks in **moose's** pueue: its builds in the `build` group (one slot,
sized), everything that touches the board in a group of its own (`pueue group add rpi5`, one slot), each `--after`
the previous, so three boards run in parallel with each other, with moose's own chain and the Mac's:

    [build] gen a → [rpi5] deploy a-gen, collect a → [build] use a → [rpi5] deploy a
    [build] gen b → [rpi5] deploy b-gen, collect b → [build] use b → [rpi5] deploy b
    [rpi5] bench js3 (a vs b) → bench sp3 → bench motionmark → ...

A PGO build is three tasks everywhere, not K20's one: on a board the collection runs in the board's group (one task
would hold the build slot idle through a 15 to 30 min collection, three times over for three boards), and on the
Mac and moose the three run in their one group, the same shape (K20's code changes: one task becomes three
`--after` tasks, each re-entering wk for its phase). A
failed task fails its dependents at once (pueue 4.0.5). `wk ab ... --machines tolken,moose,rpi5,rpi4,rpi3` loops
the boards as it loops the servers; the report reads a board's run directories on moose.

**A night, estimated (Q17, the person 2026-12-06: serialise to prevent OOM; see whether buildbox4 can add
build slots).** The old tree never timed a cross build; take 30 to 50 min for the instrumented build
(ccache warm across arms), 15 to 30 min for the collection on the board (the Pi 5's measured 15; the Pi 3's several
times longer), 40 to 60 min for the measured build (the full-LTO link on one core: moose's jsc link took 30), about
2 h an arm and 4 h a board; three boards' six builds serialise on moose's one build slot (12 h): builds stay one at
a time per builder (the old tree's concurrent builds OOM-killed podman). **buildbox4 as a second builder for the
cross builds** (K15 forbids benchmarks there, not builds; its rules stand: never break other users, 64 GB, the shared
ccache): a board's `builder=` names one machine, and a workspace on buildbox4 can build for a board if the image's
SDK is there. The SDK is host-specific (moose's is aarch64-hosted; buildbox4 needs `SDKMACHINE=x86_64`), so the
image preset builds it there too, fast if Yocto's own sstate mirror from moose's build is reachable
(`SSTATE_MIRRORS`, upstream's mechanism, nothing of wk's); if it cannot, STATUS says so and the builds stay moose's.
Then `wk ab` gives each board's arms a builder each (a and b on different builders is still one image, one target,
one SDK version: the image's hash says so). The benches at 5 rounds, the old lab's per-leg numbers: the Pi 5 about 4 h,
the Pi 4 about 6, the Pi 3 (jsc, sp2) about 5, in parallel. So one board's A/B with PGO fits a night typed at 18:00;
three boards fit a night whose builds were typed in the afternoon, as K21a's Mac. Measured in the first live run,
and the table under K21a gets the row.

**Noise on a board: K22's fixes and readings, from the record and the research.** Each a guard with a `fix` the
task runs at its start, reads back after every leg, and restores at its end; adopted into the image only where an
A/A's spread falls (K18), except what the person already decided (a task owns the machine):
- the governor `performance`, `scaling_min_freq` = max, read as `vcgencmd measure_clock arm` (the real clock;
  `scaling_cur_freq` is the request, and they have differed on a Pi 4): a clock that will not pin refuses the run;
- `get_throttled`'s "has occurred" bits 16 to 19 read before and after each leg and **unchanged**: a cap, an
  undervoltage or a soft limit inside the leg shows there without polling during it; the temperature below 80 °C
  (throttling begins there on every model) at each leg's start, waited for as a rest;
- **the clock**: `chronyc waitsync` at the task's start, then chronyd stopped for the run and started at its end
  (CLOCK_MONOTONIC, which `performance.now()` and JSC's MonotonicTime read, is slewed by NTP: chrony's default
  `maxslewrate` is 83333 ppm, 8.3%; the Pi 3 and 4 have no RTC and start on a stale clock);
- swap off (zram too, except the Pi 3's), foreign processes killed (every other ssh login's, the image's own browser,
  netdata), the browser's cache directory removed before every launch (a warm cache never starts the benchmark on the
  Pi 3 and failed 4 of 6 Pi 5 sp3 legs), the watchdog held, Wi-Fi power save off (brcmfmac's gives second-long
  latencies; the radio stays associated: the tailnet) and no traffic of wk's during a leg;
- the `display` row: a connected DRM connector at 1920x1080 at 60 Hz (the plug's EDID), the `gpu` row (`v3d_dri`
  or `vc4_dri` mapped, `/dev/dri` open; pixman or swrast proves the path and is never a number), the `binary` row,
  `MemAvailable` on the Pi 3 at each leg's end, and `dmesg` since the leg's start (Krun's rule: a line is a reading
  first; USB resets, OOM kills, a Wi-Fi reassociation, brcmfmac and thermal lines become voids once a measured list
  says so);
- the JIT tiers reached (`JSC_reportDFG/FTLCompileTimes` from a warmup leg only: the reporting crashed the JITWorker
  on 2 of 2 Pi 5 legs) as a one-time check of a slot, not a per-leg reading: a 64-bit arm with no FTL or a 2.52
  32-bit arm with no DFG refused; at ToT a 32-bit arm has no JIT by design.
Not done, on purpose, each below the floor on a four-core board: `isolcpus`, `nohz_full`, `rcu_nocbs` and cpuset
shielding (pyperf's and Krun's are for hosts with cores to spare; here they take a core from the engine's own
concurrent JIT and GC threads and the WPE processes, and change what is measured), ASLR off (K19), `drop_caches`
before a leg (it puts cold I/O into the number), payloads on tmpfs (the Pi 3's 1 GB), `SIGSTOP` of anything. The
first-round effect (the Pi 5's sp2 round 1 at 51.0 against 45.7 after) is K18's item 2: read from every leg's score
in the first A/A, then one discarded launch per new slot if it shows, never a rule about the first N iterations.
Fan steps on the Pi 5 (30% at 50 °C, 50% at 60, 70% at 67.5, 100% at 75, 5 °C hysteresis) are periodic; the order
flipped each round (A B, B A) keeps a period from landing on one arm, and a pinned clock below the maximum
(Chromium's device labs cap at about 7/8 of max for the same reason) is K18's measure if the A/A asks.

**Statistics, said once.** compare-results pools every leg's iterations as independent samples (Welch's t); Kalibera
and Jones say that where the variance between process executions dominates, that test calls differences significant
that are not. Inside the rules (upstream's statistics, never wk's): every browser iteration is a fresh process
already (run-benchmark restarts the browser), `--rounds` is the outer repeat, and **the per-board A/A at the rounds
an A/B uses is read first**: its p-values are the false-positive rate at that size, the floor declared beside every
board result (the Mac's 3-round js3 A/A read p 0.048 on 2026-12-05: the same lesson). The breakdown's
Benjamini-Hochberg is upstream's, and only the suite's score is read uncorrected.

**Perturbation (K19, unchanged by the research).** ASLR on everywhere (each process samples its stack, heap, library
and JIT layout, which is what the t-test needs; Linux's `arch_align_stack` on arm64 varies the stack offset that
Mytkowicz's environment padding varied, so no padding of wk's own); the order flipped each round; the build-level
A/A (two separately built and profiled arms of one commit) declares the floor; and only if it shows what the
same-build A/A does not, lld's `--randomize-section-padding=<seed>` per round (LLVM 20, in the SDK; ELF; a relink)
makes each round a fresh layout of the same code. Nothing of it is built before that measurement asks.

**Noise and perturbation, revised 2026-12-07** (the person: "a deep dive into how to reduce noise, and research on how to
perturb the environment to eliminate false progressions and regressions; the noise floor should be as low as possible
but not lower"; an agent's reading of the literature and of the record, sources in the research record; nothing run).
What stands above stays unless named here. Corrections to the record first: the js3 A/A at p 0.048 ran on moose, not
the Mac (STATUS.md 4219), and js2, js3 and micro already feed compare-results one value per leg (JetStream's `cli.js`
writes one score a process), so one A/A in five under 0.05 is what α means, not an inflated test; the pooling question
is the browser suites' alone (sp2 and sp3 at 4 iterations a leg, MotionMark 3); the Pi 3B+ throttles at its 60 °C soft
limit, not 80; the arm64 stack-offset argument of K19 does not hold on a 32-bit ARM kernel (`arch_align_stack` is the
identity there), so on the Pi 3 and the Pi 4 32-bit the environment's size is a fixed stack offset, Mytkowicz's
mechanism, and the two arms' environments do differ today (the workspace name in the slot's paths and argv[0]);
Wi-Fi power save off is not quieter during a leg (every multicast frame is then an SDIO interrupt on CPU0), it helps
the control channel between legs; tolken is a fanless MacBook Air M4, so K7's 0.5% fall over ten legs "at Nominal" is
passive cooling, which thermal pressure's coarse states do not show.

"Not lower", said once: a measure is adopted where it removes measurement noise without changing what a user's board
does (the clock pinned at what a loaded board runs at anyway, the same thermal state at every leg's start, the page
cache warm, SD writes out of the leg), and refused where it changes what is measured (core isolation on four cores,
where JSC still sizes its GC and JIT threads to four and oversubscribes three; ASLR off, which turns layout luck into
a fixed bias; `--shuffle-sections`, which undoes PGO's ordering; `drop_caches`, which puts cold I/O into the number;
zram or swap set per arm; voiding on anything the build itself can cause: swap-ins, interrupt counts, instruction
counts, JIT tiers, since a memory regression would void its own evidence). Measures adopted, in order, each a guard
row with a `fix` where it is the task's and a line in the image where it is the image's (K21b-16, K21b-17):
1. **The clock, per model, and read across the whole leg.** The governor and the floor as above; the Pi 3B+ capped at
   `arm_freq=1200`, the clock a warm 3B+ runs at under its 60 °C soft limit, instead of a raised soft limit that needs
   cooling and that the documentation warns "might cause instability" (Q30, the agent's decision at the person's "you
   tell me": one clock for every leg; K18 revisits it only if bit 19 never trips at 1400 with the heatsink); the Pi 4 at its rated 1500 with boost
   off as above, boost kept only if a leg stays under 80 °C with its heatsink (read, not assumed); the Pi 5 stock.
   Each leg wrapped in `perf stat -e cycles,task-clock` in counting mode (no sampling, nothing polls): cycles over
   task-clock is the effective clock over the leg, which catches a firmware cap that `scaling_cur_freq` hides and the
   sticky bits miss (the core clock, a cap inside the 80 to 85 °C band). `measure_clock core` and `v3d` read at each
   leg's end; `core_freq_min` and `v3d_freq_min` pinned only if a loaded reading ever falls short (MotionMark's ramp-up
   is real behaviour: a pin is (iii), an A/A's).
2. **The thermal state at a leg's start is a band, not a ceiling**: a leg starts when the SoC is within ±2 °C of a
   target per board (the Pi 5's just under a fan step, about 55 °C; the rest guard's board form, waited for, bounded),
   Krun's rule. The firmware halves or quarters SDRAM refresh when cool, so memory bandwidth depends on temperature with
   no throttle bit set: the Pi 5's 51.0-then-45.7 first leg is most likely a cold board, not a warm cache alone.
3. **One discarded warm-up leg of each arm, order B A, at a run's start and after any pause or reboot** (the old
   tree's settle run after every boot): with the order flipped a +11% first leg lands on A alone and biases A's mean by
   about 11% over R legs; the warm-up also fills the page cache with both slots and the payload, and brings the board
   into its band. One leg per new machine state, never a rule about the first N iterations.
4. **The arms' environments identical in length**: the slot's path a fixed-length name (a hash of workspace and
   preset, K21b-5's `/var/wk/slots/<12 chars>/`), the environment the same but for that name; on a 32-bit kernel one
   environment variable of random length per leg (hyperfine's and LLVM's lld benchmark script's measure; Q28: yes).
5. **The order of a pair of rounds drawn at random, ABBA or BAAB, R even**: linear drift still cancels exactly, and a
   periodic disturbance (the Pi 5's fan steps, tailscaled's timers) no longer aliases with the arm (Abedi and Brecht's
   randomised multiple interleaved trials). A change in `suites.alternating` alone.
6. **The unit of analysis is the leg.** For the browser suites the plan's count stays (the person, 2026-12-04: "let
   run-benchmark run with a few iterations"), and the first per-board A/A reads Kalibera and Jones' variance components
   from the legs' JSON (the within-leg and the between-leg): if the between-leg component is near zero, pooled
   iterations are the right unit and nothing changes; if it dominates, compare-results' pooled Welch's t is inflated by
   about the square root of 1+(m−1)ρ (8.6% false positives at ρ 0.1 and m 4, 21.5% at ρ 0.5), and the remedy is more
   rounds, never a count below 2 (the person, Q31: "never count 1, at least 2"): the A/A's p-values, kept as the
   calibration below, say whether the rounds suffice.
7. **Readings that describe, not void**, per leg and per arm, kept in `guards.json` and printed in the summary:
   `/proc/interrupts` deltas (brcmfmac, xhci on the Pi 4), `pswpout`, `pgmajfault`, `allocstall` and PSI memory on the
   Pi 3 (zram makes its legs bimodal: compression runs in direct reclaim on the faulting thread), the journal since the
   leg's start. What voids stays as above: the sticky bits, a clock that did not hold, a foreign process, a changed
   binary or display.
8. **The image**: the browser's cache and data directories on tmpfs (run-benchmark empties them anyway; an SD card's
   garbage-collection stalls are not a WebKit change's), the payloads and slots on `wkdata` (the page cache holds them
   after the warm-up; tmpfs for them is the Pi 4's and 5's K18 item, not the Pi 3's), THP `madvise`, `weston.ini` with
   `mode=1920x1080@60` so a plug's EDID that prefers 4K never raises the Pi 4's core clock, MotionMark's explicit
   `60fps` plan, MiniBrowser fullscreen in both arms (weston scans a fullscreen surface out directly: fullscreen and
   windowed are two regimes), the 16K kernel kept on the 64-bit Pi 5 (Pi OS's default; Raspberry Pi's own numbers show
   a wider multi-core spread at 16K than 4K, so the floor is declared per kernel and the two are never mixed), the
   firmware and bootloader versions, the SDRAM config and the page size in `wk-built`.
9. **Layout perturbation, lld, after the build-level A/A asks** (K19 kept, its design fixed): `--randomize-section-
   padding=<seed>` keeps PGO's ordering (`--shuffle-sections` does not), one seed per round shared by A and B (the
   RFC's design: base and test linked with the same seed), so every round is a matched pair and the round-level
   variance carries the layout's with no new statistics; a relink per seed is seconds if the LTO object is kept
   (`--lto-obj-path`), half an hour if not; it matters for Speedometer and MotionMark (WebCore's and Skia's C++) far
   more than JetStream (JIT code, which ASLR moves per process). How many seeds: with σ_L the score's spread across
   seeds of one commit (about 8 seeds × 2 legs, read in the build-level A/A), K seeds an arm bound the layout bias at
   1.96·√(2/K)·σ_L: K 2 at σ_L 0.5%, 8 at 1%. One build-level A/A is a sample of size one of that bias, so it is run
   two or three times, and seeds, not profiles, give the replication.
10. **Choosing rounds, and reading p.** From the per-board A/A at the same design take s, the per-leg relative standard
    deviation, pooled over A/As (one A/A's s is luck: n 3 gave 0.26%, n 5 gave 0.55% on one moose build); the smallest
    even R with R ≥ 2(t_{1−α/2,2R−2} + t_{1−β,2R−2})²(s/δ)². At α 0.05 and power 0.8: s 0.19% (tolken's js3) needs R 3 for
    δ 1% and 8 for 0.3%; s 0.5% (moose's js3) R 6 and 45; s 1% (tolken's sp3 per iteration) R 17 and 176. About 30
    tests a night (six suites, five machines) make 1.5 "significant" A/As a night by design, Mozilla's thirteen
    regressions on identical pushes: the report is WebKit's compare tooling's output and nothing of wk's (the person, Q32), with the
    floor's own compare-results output beside it as K21a has it; the reader's rule, in `wk bench --help`'s method for
    agents: read a difference as a change only at p well below 0.05 and above the declared floor (the larger of δ and
    the layout bound); never stop on p (optional stopping inflates), only on an interval's width; and the A/As'
    p-values are kept as a running calibration (four or more of twenty under 0.05 has probability 0.016 under a
    correct test).
Also, outside the boards: moose at `performance` (it runs ondemand, 1.0 to 3.0 GHz), the same `perf stat` reading;
tolken's leg-to-leg gaps fixed and the warm-up leg, `powermetrics` sampled between legs if a reading is wanted (no new
public frequency or thermal API in macOS 26 was found).

**Live, in order (2026-12-07 evening):** (1) wk reaches `rpi4-rescue` and `rpi3-rescue` as root (Q34) and reads them:
their media, tools (xz, dd, sfdisk), free memory, the Pi 4's EEPROM order; `rpi5` after Q33. (2) `image-rpi4-64` with the
partition-level layout built on moose; `wk board flash rpi4 img` from the rescue: the SSD written and read back, slot a
booted once, read back over the tailnet; then the fallback with no image change: a `reboot "2"` with nothing held, the
watchdog's reboot lands in the rescue; a panic in slot a lands in the rescue. (3) The same on the Pi 3 (its partitions
behind the rescue; its first `reboot "2"` decides the partition one-shot under bootcode.bin) and the Pi 5 (the EEPROM
order first). (4) `wpe-release` cross-built, deployed as a WebKit slot, `wk bench` js3, sp3, motionmark alone on the
Pi 4; the cost of a leg. (5) The board fixes and readings live; the same-build A/A at R 6. (6) `wpe-release-pgo`, PGO
against plain, the build-level A/As. (7) An image A/B: two refs whose image hashes differ, a boot per leg, the A/A of
one image flashed as both arms first (the floor of the boot-per-leg method). (8) `wk ab` across the boards, tolken and
moose overnight. (9) The 32-bit images, 2.46, Buildroot (Q29), buildbox4 (K21b-20).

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

Asked 2026-12-06 (the board plan, K21b) and answered the same day (the person's words in quotes; K21b is written on
them):

- **Q14 (K21b). The matrix.** "PGO is only needed for 64-bit; pi 5 2.52 should work with yocto on 64 and 32-bit. We
  don't care about tot 32-bit, only the builds before cloop. Buildroot should work for pi 3 and 4, confirm you are
  using the Igalia buildroot repo on the correct branch." So: 64-bit (the Pi 5, the Pi 4) at 2.52 and ToT with PGO,
  2.46 plain; 32-bit (the Pi 5 by a derived target, the Pi 4, the Pi 3) at 2.46 and 2.52, plain, never ToT; Buildroot
  for the Pi 3 and the Pi 4 from Igalia's repository (K21b names it and the branch). The Pi 3 64-bit stays out.
- **Q15 (K21b). Where run-benchmark runs for a board.** "Match upstream": on the board, as upstream's Pi 4 perf
  bots run it. Q13's driver on moose is not built.
- **Q16 (K21b). The shape of a PGO build.** "Sure": three tasks chained with `--after`, on every machine alike.
- **Q17 (K21b). The night.** "Serialize to prevent oom, but see if buildbox4 can be added to do extra build slots":
  one build at a time per builder; buildbox4 as a second builder for cross builds, through Yocto's own sstate mirror
  for its SDK, measured before relied on.
- **Q18 (K21b). The Pi 3.** "It should run everything, and zram should make that happen": every suite, the zram sized
  live until sp3 and js2 complete; plain builds (32-bit).
- **Q19 (K21b). 32-bit at ToT.** "No": not measured; 32-bit is 2.46 and 2.52.
- **Q20 (K21b). 2.46.** "Use Igalia wpe branch only": `webkitglib/2.46` in WebKit/WebKit, never the WPE fork's
  `wpe-2.46`. Plain builds, compared with plain.
- **Q21.** Withdrawn: it stated the design and asked nothing. Restated as Q23.
- **Q22 (N16). The hardware.** "Yes": the Pi 5 Active Cooler and 27 W supply, heatsinks on the 3B+ and the 4, a
  1920x1080 60 Hz plug or display each, UASP SSDs for the Pi 4 and 5, a rescue SD each.

- **Q24 (K21b). Which Buildroot.** No Igalia Buildroot repository is alive. Offered: (a) the WebPlatformForEmbedded
  fork's `wpe` branch (Buildroot 2020.02; the old tree's), or (b) upstream buildroot.org's 2026.02 LTS with Igalia's
  packages and an external defconfig per board. **The person: "upstream means WebKit upstream, so wpewebkit": (a),
  the WPE project's tree, branch `wpe`.**
- **Q23 (K21b). The Pi 4's boot path.** "Either is fine, the usb fuse should already be set, so you should decide":
  decided, the SSD alone with the rescue and the bench as partitions, the Pi 3's shape, tryboot; nothing written to
  the EEPROM. Narrowed with K21b-4 (2026-12-06): the medium is the bench image whole, no rescue and no tryboot (Media).
- **Q25 (K21b-9, open). buildbox4's builds for a board.** A board's conf may now name `builder=moose,buildbox4` (the
  one conf addition K21b-9 allowed, flagged here): `wk build <ws> wpe-release --on <board>` typed with the workspace on
  buildbox4 builds there, its SDK built from nothing in its own wk home (moose's shared state cannot be reached from
  buildbox4, which is off the tailnet behind its gateway). But the build's own task then deploys the slot over the
  tailnet, which buildbox4 cannot reach either, and a board's bench reads both arms' products on one builder, so `wk ab`
  still builds both arms on the first builder. Giving arm b to buildbox4 needs a step that moves its products to moose
  (moose reaches buildbox4 through the gateway) before the deploy: a new step of wk's. Build it, or drop the second
  builder? (STATUS.md, K21b-9 part 3.)

Asked 2026-12-07 (the boards' media, flashing and noise; the research record of the same day) and answered the same
evening (the person's words in quotes; Q26 by the agent's recommendation after "tryboot does not work on rpi3 right?":
the file-level one-shot `tryboot` with `os_prefix` on every board, the form documented for every model, in place of
the partition-level `autoboot.txt` form first proposed; "Media" above is rewritten on it):

- **Q26 (K21b-14, -15). The mechanism: the firmware's A/B (`autoboot.txt`, one-shot `tryboot`) on every board, the slot
  written by the board itself with bmaptool from an image the builder sends over the tailnet, committed only after the
  builder reaches the new system and reads its hash, the watchdog's reboot the fallback; no RAUC, Mender, SWUpdate or
  U-Boot** (each adds a daemon or a bootloader stage, and RAUC's tryboot backend is an open upstream PR since 2025-01
  with a 500-line bash script of someone else's). One layout on the Pi 3, 4 and 5, one script of about thirty lines on the board. **Not answered as asked; the
  person's doubt about the Pi 3 ("tryboot does not work on rpi3 right?") answered by the file-level form, which the
  Pi 3 is documented to support, the layout now four primary partitions (p1 boot with `a/` and `b/`, p2/p3 roots, p4
  `wkdata`).**
- **Q27 (K21b-14). The EEPROM's `BOOT_WATCHDOG_TIMEOUT` on the Pi 4 and the Pi 5**: the one setting that would also
  return a board whose firmware stage hangs on a tried slot (before the kernel's own watchdog). wk never writes an
  EEPROM (your rule, and the old tree's "no Pi bench board arms the bootloader's own watchdog"). The plan leaves it
  unset: a tried slot's firmware files are the running slot's, written and read back, so the stage that would hang is
  the card's, not the image's. Leave it, or set it once by hand (`rpi-eeprom-config`), yours? **"You may write eprom if it is simpler": it is
  not (it covers only the firmware stage, which an update never changes, and adds rpi-eeprom's tools and a reboot to
  two boards' setup); it stays unset, the permission recorded.**
- **Q28 (noise 4). On the 32-bit kernels (the Pi 3, the Pi 4 32-bit), where ASLR moves the stack by whole pages only:
  one environment variable of random length per leg** (hyperfine's and LLVM's lld benchmark measure; nothing of wk's
  computes anything from it), or accept a fixed stack offset once the slot paths are of equal length? The plan says
  the equal-length paths everywhere and the padding on 32-bit only. **"Yes."**
- **Q29 (K21b-9). Buildroot.** The same A/B layout is possible (genimage, the same files) but needs an rpi-firmware newer
  than the WPE fork's 2020 one, which never booted the rev 1.4 Pi 4 anyway; PGO is Yocto-only; every target the matrix
  needs exists in Yocto. The plan puts the Buildroot images last, after the five Yocto images are live. Keep them in
  the matrix at all, and if so is the firmware bump in wk's external tree acceptable? **"Yes": kept, last, with the
  bump.**
- **Q30 (noise 1). The Pi 3B+: `arm_freq=1200`** (what a warm 3B+ runs at under its default 60 °C soft limit, one clock
  for every leg), instead of `temp_soft_limit=70` with the heatsink (the documentation warns of instability, and the
  leg still runs at 1400 until the limit trips). The plan says 1200. Accept? **"Not sure, you tell me": 1200, decided above (noise item 1).**
- **Q31 (noise 6). The browser suites' unit.** The plan's count stays per leg (your words) and the first A/A reads the
  between-leg variance component; if it dominates, the right unit inside upstream's tools is `--count 1` with legs as
  rounds (more run-benchmark overhead per leg, no new statistics). Decide then, with the numbers, or decide now? **"Never count 1, at least 2": the plan's count stays, a count
  below 2 is never run, and the remedy for a dominant between-leg component is rounds (noise item 6).**
- **Q32 (noise 10). The report's call.** compare-results prints upstream's p at 0.05. With about thirty tests a night,
  the plan has the report print beside it "called" only at p < 0.01 and |Δ| above the declared floor (the per-board
  A/A's and the layout bound's), two numbers wk reads from upstream's output and the floor's record, no statistics of
  wk's. Accept, or keep upstream's line alone? **"The report should be from WebKit's compare tooling": upstream's line
  alone, the floor's beside it; the reading rule goes to the agents' method in `--help` (noise item 10).**
- **Q25 (open since 2026-12-06), restated:** the second builder costs a step of wk's own (a proxy task on moose that
  waits on buildbox4's queue and moves the products). The orchestration record of 2026-12-07 says pueue holds the whole
  graph on moose without it. The plan's recommendation: drop buildbox4 as a builder for now, builds serial on moose,
  and read the night's real costs first (K21b-15's table). **"No, otherwise it will take 12 hours to do all the
  builds right? It can come after you test one build with moose": kept, as K21b-20, after the first cross build on
  moose is timed; the proxy task and the products' move are its design.**

Asked 2026-12-07 evening (after "I'm not flashing the pi"; the design above is rewritten on the answers assumed, each
marked, and stands or falls with them):

Answered 2026-12-07 evening (the person: "rpi5 should be wiped and replaced, it should look like other pis. We don't need
to be secure with the pis, but there is no reason for them to hold credentials. ssh with password auth and don't save
their keys. 3 isn't a question, ask it properly. We only need to support full image A/B tests for simplicity, and this
should be combined with the environmental noise controls. 4: also not a question. The board doesn't need a separate
tailnet, and it should use the same wifi credentials as moose and tolken"; then "rpi5 has a usb ssd plugged in if that
helps, all passwords are their defaults except rpi5 which is 1"): **Q33** the Pi 5's NVMe system is its rescue (root,
password 1, on the LAN) and its USB SSD the bench medium; **Q34** password ssh on the LAN, host keys never saved, no
tailnet on a board; **Q35** only A/Bs of whole images on a board, every leg on its arm's image with the noise controls
after each boot; **Q36** the EEPROM writes are wk's. **Q37, read rather than asked (2026-12-07 night):** the old
rescues announce no `.local`; `rpi4-rescue` and `rpi3-rescue` are reached by their tailnet names, which moose resolves
(192.168.1.41 and .37 on the LAN today); the Pi 5 is Ubuntu 26.04 on its NVMe at 192.168.1.45 (the tailnet's direct
endpoint to it, read by `tailscale ping` from moose), answering ssh as the person with the password 1, root only
through sudo (sudo-rs), which `rpi5-rescue.conf`'s `sudo=yes` gives wk (every command under `sudo -S -k`, the
password the first line of stdin, the stream after it). Its EEPROM reads `BOOT_ORDER=0xf461` (SD, NVMe, USB) and a
bootloader of 2025-12-08, which the image's update replaces by rpi-eeprom's latest at WebKit's pin, 2025-03-19
(older; the one-shot partition and the `[boot_partition=N]` filter are both older than it). **Its USB SSD is not
there**: lsblk and lsusb on it list the NVMe and the root hubs alone, and the kernel logged two USB disconnects two
minutes after boot (a day ago). The first install needs it back on the bus (a person's: re-seat it, or its power).

- **Q33. The Pi 5's node.** `rpi5` is on the tailnet and refuses ssh from alce as root and as the person ("tailnet
  policy does not permit you to SSH to this node"); the old `rpi5-bench` has been offline 81 days. What runs on `rpi5`
  (the old NVMe install?), and may alce's tag be allowed to it in the tailnet's SSH policy, or is the Pi 5 the one
  board whose first install is a card written by hand, once, since it has no reachable rescue?
- **Q34. The rescues' keys.** `rpi4-rescue` and `rpi3-rescue` run plain sshd and publish no Tailscale SSH host key:
  wk's ssh (which trusts keys through `tailscale status`) refuses them. May wk's known-hosts helper accept a board
  rescue's host key on first contact over the tailnet (the tailnet is the trust; recorded in the fleet's record), and
  does root on each rescue hold alce's key (the old tree's did for ante's)?
- **Q35. The A/B rule.** An A/B is of whole images when the two refs' image hashes differ (upstream's version line in
  each image build's `wk-built`), and of WebKit slots on one image when they are equal: decided by the hash, no flag.
  Accept?
- **Q36. The EEPROM watchdog, now.** With a boot per leg, `BOOT_WATCHDOG_TIMEOUT` (and `MAX_RESTARTS`) in the Pi 4's
  and 5's EEPROM is what returns a board the firmware stage wedged (the old tree's Pi 4, twenty reboots in one A/B,
  raspberrypi/firmware#1559), and the Pi 5's `BOOT_ORDER` must change once for its NVMe: wk writes both once with
  `rpi-eeprom-config`, read back by `wk doctor`. Accept?

## For the person, not the agent

- Answer pueued's Accessibility panel when K13's setup raises it (the agent says when).
- **N15 (optional, blocks nothing):** send upstream the MiniBrowser driver's PGO hook (`pgo_profile_output_directories`
  on `OSXMiniDriver`, as `osx_safari_driver.py` has it), so `collect-pgo-profiles --browser minibrowser` works for
  everyone; and, if you care, the `echo -e` in `run-jsc-benchmarks`' runscript (K14).
- **N16:** the boards on the tailnet with their bench media, supplies, cooling, a display or dummy plug each (K21b;
  Q22 lists what the plan assumes, confirmed 2026-12-06). No smart plug: boot selection never needed one.
- **N22 (2026-12-06, K21b):** the image-extras fragments for `Tools/yocto` (compiler-rt's profile runtime for PGO,
  tailscale, the bench settings) are upstream's shape and worth sending once the first image proves them; until then
  they are files in the workspace's tree. Yours to send or not.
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

**Added 2026-12-06 (the boards; four agents' reading, nothing run):**
- **The old tree's boards** (origin/main and origin/python-core, including the deleted `docs/HANDOFF-release-ab-2.46.md`
  at 15086348^, `HANDOFF-pi-deploy.md`, `TESTING.md`, `HANDOFF-netboot.md` at ce41b33a^; `image/pgo.sh`, `cmd/pi`,
  `bench/wk_board_driver.py`, `boot/*`, python-core's `bench/onboard/*`, `boot/firstboot/*`, `lib/wk/bench/board.py`):
  the matrix as it was, the one PGO run, the release A/Bs' numbers, the noise measures, the boot drivers, the timings:
  all quoted under K21b.
- **Upstream WebKit at c192da3a** (the local checkout `~/src/WebKit`): `Tools/yocto/targets.conf` (rpi3-32bits-mesa,
  rpi3-32bits-userland, rpi4-32bits-mesa, rpi3-64bits-mesa, rpi4-64bits-mesa, rpi5-64bits-mesa, qemu-riscv64),
  `rpi/manifest.xml` (scarthgap on every branch 2.46 to main; meta-clang scarthgap-clang20), `image_extras/*.conf`,
  `deploy_image_scripts/*`, `cross-toolchain-helper` (`--image-extras`, `--deploy-image-with-script`,
  `--check-if-image-is-updated running`, `/usr/share/cross-target-info-version`), `Tools/CISupport/build-webkit-org`
  (`CrossTargetDownloadAndPerfTestFactory`: the Pi 4 workers run `browserperfdash-benchmark` on the board; 14 of them
  for main, one each for v252 and v254), `browser_driver/` (no device driver; the cog driver removed in 2caf6d6e),
  `run-jsc-benchmarks --remote`; the commits 857bd433 (ARMv7 JIT removed), 65307538, 99bba86e, ec34093d, 3923c00a,
  e2307d2a, 94556bd2 (CMake PGO), 1fec4985 (GCC 13.1), 46991b93 (WPEPlatform forced), 18a9a4ac; the webkitglib/2.46,
  2.48, 2.50, 2.52, 2.54 branches' `Source/cmake` and `Tools/yocto`; the fork's wpe-2.46.
- **meta-clang f26bab34** (`compiler-rt_git.bb`: `PACKAGECONFIG ??= ""`, `profile` off), **meta-webkit** (scarthgap,
  scarthgap-latest 2.54.3, wrynose 2.52.6), **meta-raspberrypi scarthgap** (`raspberrypi5.conf` 64-bit only,
  `kernel_2712.img`), **WebPlatformForEmbedded/buildroot** `wpe` (Buildroot 2020.02, GCC 11/12, `raspberrypi3_wpe_2_46_cog`,
  2_50, next; wpebackend-rdk; no Pi 5), **upstream Buildroot** 2025.02 to 2026.11 (wpewebkit 2.50.5, `raspberrypi5_defconfig`,
  no clang target toolchain).
- **The Pi's firmware:** `config.txt` (tryboot on every model, `os_prefix`, `autoboot.txt`, `tryboot_a_b`, `temp_limit`,
  `temp_soft_limit`, `arm_boost`, `core_freq`, `force_turbo`), `get_throttled`'s bits, rpi-eeprom v2025.01.22
  (`set_reboot_order`, mailbox 0x0003808b), the Pi 5 cooling and USB-PD notes (the fan curve, `usb_max_current_enable`),
  the Pi 4 thermal test, the 2024-09 SDRAM retune.
- **The noise literature for a board:** Kalibera and Jones 2013 (the level of the variance), Barrett et al. 2017,
  Mytkowicz 2009, Stabilizer 2013, Georges 2007, Abedi and Brecht 2017 (interleaved trials), chrony.conf(5) and
  clock_gettime(3) (CLOCK_MONOTONIC slewed), pyperf `system tune`, LLVM's guide, Krun, Chromium's `perf_control.py`
  (devices capped at about 7/8 of max), Pinpoint's thresholds, PerfCompare, Mozilla's Talos write-up (Benjamini-Hochberg),
  MotionMark's about page (60 Hz), lld `--randomize-section-padding` (2024-12).
- **Board labs:** labgrid v26.0.1 (2026-10; drivers for power, serial, U-Boot and barebox; no fit for ssh-only
  boards), LAVA 2026.06 (a server, a database, a worker; overkill), KernelCI, Fuego, Phoronix, BenchExec, Krun,
  temci, hyperfine (none wraps run-benchmark's own statistics); pueue 4.0.5 (`--after`, groups, `wait`, no cross-host).
- **Buildroot, 2026-12-06 evening:** the GitHub listing of Igalia's repositories (`buildroot-wpe` 2018-11,
  `buildroot-wpe-old` 2018-05, `meta-wpe-image` 2026-12-02; no `Igalia/buildroot`), wpewebkit.org's get-wpe page,
  upstream Buildroot's DEVELOPERS (Adrian Perez de Castro for wpewebkit, cog, libwpe, wpebackend-fdo) and its 2026.02
  versions, the WPE fork's `wpe` branch (2020.02; `raspberrypi4_wpe` on Mesa and KMS, unpinned).

**Added 2026-12-07 (the boards' media and recovery, the noise floor, the orchestration; four agents' reading, nothing
run):**
- **The old tree's dual medium** (origin/main dbdc784e, origin/python-core 95d4371e; `README.md` "Hardware", `docs/HANDOFF-netboot.md`
  at ce41b33a^, `HANDOFF-boot.md`, `HANDOFF-fleet.md`, `HANDOFF-benchmarking.md`, `HANDOFF-ab-bench`, `TESTING.md` at
  568cfccd^, `boot/pi-sd.sh`, `pi-tryboot.sh`, `rpi5-usb.sh`, `admin/wk-card-priv`, `boot/disk.sh`, `cmd/sysimage`,
  `image/profiles.sh`, python-core's `lib/wk/boot/pi.py`): the rescue as the writer (`wk sysimage write`, the image
  streamed over ssh, `dd conv=fsync` by the board's helper, sha256 read back), one-shot arming per board (`os_prefix`
  on the Pi 3's card, `tryboot.txt` with the kernel staged on the Pi 4's SD, `vcmailbox` one-shot order and
  `autoboot.txt` pairs on the Pi 5), the self-return watchdog (`/run/wk-keep-running`, 300 s), `panic=10`, the
  incidents (the Pi 4's netboot halts 2026-08-20, the stick dropping off USB 2026-09-01, the wedge after about twenty
  reboots 2026-09-03 matching raspberrypi/firmware#1559, the Pi 5's 16K pages and D0 overlay 2026-09-04, the Pi 3's
  lost legs 2026-09-03), and the rules quoted above (a found-but-broken medium halts; undo is a command; the network
  cannot report its own failure; no first-boot resize-and-reboot; the persistent journal diagnosed every boot failure).
- **The Pi firmware's A/B** (raspberrypi/documentation dca9d9c, 2026-12-02: `config_txt/autoboot.adoc`,
  `raspberry-pi/bootflow-eeprom.adoc` "Fail-safe OS updates", `config_txt/boot.adoc` `kernel_watchdog_timeout`;
  rpi-eeprom release notes: `[tryboot]` and `tryboot_a_b` since 2022-10-18, PARTITION_WALK 2025-02-11, A/B fixes
  2026-11-17; firmware#1940 the `[boot_partition=N]` filter; forums.raspberrypi.com p=2384887, timg236, on
  `autoboot.txt` under bootcode.bin; Connect's `ab-boot-update.adoc`; rpi-image-gen 4656770 image-rota; Ubuntu 25.10's
  piboot). **The alternatives:** RAUC 1.15.2 (meta-rauc scarthgap; meta-rauc-raspberrypi U-Boot only; rauc#1599 the
  tryboot backend, open; Rtone's custom backend, 500 lines of bash, last push 2025-07; the WPE fork packages RAUC 1.2,
  before the custom backend of 1.4), Mender (meta-mender-raspberrypi, U-Boot), SWUpdate (no tryboot backend), U-Boot
  bootcount, systemd-sysupdate (GPT and systemd-boot), OSTree (aktualizr). **Yocto:** meta-raspberrypi 2c646d29
  `rpi-base.inc` `WKS_FILE ?=`, poky d4576e3c `image_types_wic.bbclass` (`wks_search` absolute), `bootimg-partition.py`
  (`IMAGE_BOOT_FILES_label-<label>`), wic's extended partition at 4; cross-toolchain-helper 387-393 (fragments appended
  to local.conf), 332-356 and 696-764 (the version file per rootfs). Wi-Fi throughput: Tom's Hardware and Geerling's
  Pi 5 figures (about 210 Mb/s on 5 GHz), NetBeez's 3B+.
- **Noise** (beyond 2026-12-04's and 06's): Kalibera and Jones' variance components (arXiv 2007.10899 §6.1, n₁ from
  the within- and between-level variances); Abedi and Brecht, ICPE 2017 (randomised multiple interleaved trials);
  Maricq et al., OSDI 2018 (CONFIRM is precision stopping for one median, not an A/B test); Laaber et al., EMSE 2019;
  Bulej et al. 2020 (duet benchmarking; not for two four-core browsers); the lld RFC on `--randomize-section-padding`
  (discourse.llvm.org 83334: N experiments, base and test linked with the same seed; `lld/utils/run_benchmark.py`'s
  environment padding); hyperfine's `randomized_environment_offset`; Linux v6.12 `arch_align_stack` (arm64 random
  0 to 4095, `asm-generic/exec.h` identity on ARM32); Geerling 2024 on the Pi 5's SDRAM refresh by temperature;
  Raspberry Pi's 16K against 4K benchmark spread; the 3B+'s 60 °C soft limit; Mozilla PerfCompare's 2026 move to
  Mann-Whitney and Cliff's delta; JetStreamDriver.js:486 (one score a process).
- **Orchestration** (pueue CHANGELOG to 4.0.5, 2026-11-18: nothing new for `--after`, no timeout option, a failed
  dependency fails its dependents, `restart` makes new tasks; coreutils `timeout(1)`; ssh keepalives): pueue kept,
  nothing added. Upstream's Pi perf bots (`Tools/CISupport/build-webkit-org` `config-template.yaml` 170-194,
  `steps.py` 2294-2363, `factories.py` 304-336; `Tools/yocto/deploy_image_scripts/tarball-to-nfsdir.sh`): a Buildbot
  worker on the board, NFS netboot over Ethernet, `--check-if-image-is-updated running` then `sudo reboot`, no reboot
  support in Buildbot (buildbot#4578), nothing for a wedged board, time series on one commit; browserperfdash archived
  2026-09-08 (Django 1.10), `browserperfdash-benchmark` alive (897352a4) with `--save-results-directory`;
  `Websites/perf.webkit.org` stores A/B test groups behind Apache, PHP, PostgreSQL and a Buildbot poller. GitHub
  Actions self-hosted pricing (changelog 2025-12-16, postponed), labgrid's ShellStrategy (power and console),
  LAVA's deploy actions (PDU, serial, fastboot), hawkBit and Mender servers (a poller on the board).
- **The Pi 3 and `tryboot`, 2026-12-07 evening** (the person's doubt): forums.raspberrypi.com t=297354 (timg236,
  2021-01-04: the one-shot flag in bootcode.bin for the Pi 3 and older, in registers that survive the reset),
  t=397484 (timg236, 2026-08-04/06: `autoboot.txt` loaded by bootcode.bin, "won't support recent pi4/pi5
  enhancements", A/B on the Pi 3 "should" work, untested; plugwash's Zero 2 W tests, the 0-byte `start.elf`),
  t=360842 (TRYBOOT_A_B needs start4.elf 2022-10-18 or later), wxalerts/pws-gateway#1 (a 3B+ A/B, "needs hardware");
  origin/main `docs/HANDOFF-boot.md:9` (the Pi 3's tryboot never measured), `docs/HANDOFF-ab-bench.md:96` (the Pi 4's
  file-level tryboot lane proven 2026-08-31).

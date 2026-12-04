# A/B benchmarking on the Mac: where it stands, and what is left

For the agent who finishes A/B testing on the Mac (tolken). Written 2026-12-04; the designs of K12, K19, K20 and K21
and the questions for the person were added the same evening, from the research recorded at the end. Read this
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
- **The previous tree's numbers** (origin/main, `docs/HANDOFF-mac-ab-first-result.md`, tolken, 2026-09): one leg of
  mac-release costs about 30 s for sp3, 60 s for js3 and 335 s for motionmark. sp3's per-round spread was 0.36 to
  0.40% of the score, so 0.3% needs about 29 rounds a side; motionmark's run-to-run spread was 3.5%, and its first
  A/B's minimal detectable effect at 2 rounds was 29%.
- tolken: Mac16,12 (M4, 10 cores, 32 GB), 926 GB disk with 598 GB free (2026-12-04 evening). A mac-release build's
  products are 30 GB; cold mac-release 51 min, warm 44 min, jsc-release 3 min (STATUS.md).

## What is left, in order

The order: K12 and K13 (the Mac's A/B is honest), K5, K20 on the Mac (PGO), the Mac's build-level A/A (the noise
floor declared), K16 to K18 as A/As allow, K19's decision, then K21a (Mac and moose together) and K21b (the boards).
The person's answers (Questions, below) are needed before K19, K20 and K21 are coded; K12, K13 and K5 need none.

### K12. A and B alternate, by stitching upstream runs together (design final)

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
    --output-file <run>/<attempt>/<round>-<arm>.json --diagnose-directory <run>/<attempt>/diagnose/<round>-<arm>`.
    The inner count is upstream's own, so no flag is added; `--rounds` becomes the number of outer rounds (today it
    is passed as `--count`). The payload is a copy pinned by its upstream commit, as `~/wk/cache/jetstream3-<commit>`
    already is for cli.js: both arms and every leg then see one revision, and no leg clones from GitHub.
  - js2, js3 in jsc: one `cli.js` run, its JSON, as today.
- Alone (no `--against`): N legs of one arm, the same files.
- Then `compare-results -a <every A leg's JSON> -b <every B leg's JSON>`, and `--breakdown` kept in the run directory
  for the subtests (its Benjamini-Hochberg significance is upstream's).
- **Guards between legs.** After every leg, the task reads every guard that is a reading and not a wait (all but
  uptime, load, rest and other tasks), the way the run's end reading works today. A bad reading voids that leg alone:
  its files move under `<attempt>/void/`, the guard's `fix` runs (K13's dismisser, the display), and the leg runs
  once more. A second void leg in the same run ends it NOT MEASURED, naming both. Nothing reads anything while a leg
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

### K13. Notifications are dismissed automatically, and a run stops when one appears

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

**The Mac**
1. **The build-level A/A first** (below, under K20): until it is run, nothing says how much of the spread is the
   build's. Everything under this item is judged against it.
2. **Wi-Fi off when on Ethernet** (candidate already listed). Ask the person whether tolken is on Ethernet.
3. **Time Machine off** (`tmutil disable`, read back by `tmutil status`), and **no iCloud login** on the bench Mac
   (photoanalysisd and its kin have no supported off switch; the person says whether tolken is signed in).
4. **App Nap off for the session** (`NSAppSleepDisabled` in the global domain) only if an A/A shows the browser
   napping; MiniBrowser is frontmost, so likely nothing.
5. **The first launch after a build**: read from the build-level A/A's per-leg scores (K12). If the first leg of a
   fresh build is low, the remedy is one discarded launch of each new build before the first round, never a rule
   about "the first N iterations" (Barrett et al.: warmup assumptions fail).
6. **A dmesg-like invalidation**: on the Mac the thermal guard already reads pressure at each leg's end (K12); a
   leg during which `powermetrics` would have said other than Nominal is already void.
7. Not done, on purpose: `taskpolicy` (it can only demote; nothing pins to P-cores), pausing daemons (the old tree's
   quiesce: deadlocks, no measured benefit), a second volume, SIP off, ASLR off (below).

**moose (Linux)**
1. **The governor**: moose runs `ondemand` (STATUS.md, 2026-11); a benchmark wants `performance` with
   `scaling_min_freq` = max. A `governor` guard with a `fix` (root's, sudo without a password is a server's) that the
   task sets at its start and restores at its end, and a `wk doctor` row. The single most reported measure
   (pyperf, LLVM's guide, Krun).
2. **IRQs and the system's timers off the measured cores**: `irqbalance` stopped for the run; `unattended-upgrades`,
   `apt-daily`, `fstrim` timers as `wk doctor` wants them. Then, if an A/A still shows it: the benchmark's task in a
   systemd slice with `AllowedCPUs=` and `system.slice` confined to the rest (SUSE's and Ubuntu's documented
   shielding; `cset` is dead on cgroup v2). wk already makes `wk.slice`; this would be one drop-in.
3. **Transparent huge pages**: one setting (`madvise`), the same for both arms, read by `wk doctor`.
4. ASLR stays on (pyperf: "must not be disabled").

**The boards** (K21b): the clock pinned (`performance`, min = max; `arm_boost=0` on a Pi 4 so every Pi 4 matches),
`vcgencmd get_throttled` read at each leg's end (any change in bits 16 to 19, "has occurred", voids the leg), the
temperature at rest, the official supply and an active cooler on the Pi 5, the products on NVMe or a USB SSD rather
than the SD card, swap read at each leg's end on the Pi 3.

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

### K20. Every performance build is a PGO build (design, pending Q1 to Q3)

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
  does not, so `collect-pgo-profiles --browser minibrowser` raises NotImplementedError. The previous tree
  monkey-patched it through `--run-benchmark-harness` and called that "exists to be deleted". The fix is a few lines
  upstream (the property on OSXMiniDriver, the frameworks write the same directory), and is the person's to send:
  **N15**. Until it lands, the workspaces an A/B builds carry it as a commit on top of each ref (both arms alike), or
  the collection does not run.
- **CMake (Linux, the boards, and the Mac's jsc-release).** Upstream since 310954@main (2026-04, bug 309318):
  `-DENABLE_LLVM_PROFILE_GENERATION=ON [-DPGO_PROFILE_DIR=<dir>]` (clang only; needs `libclang_rt.profile`;
  `LLVM_PROFILE_FILE` overrides the directory at run time) and `-DUSE_PGO_PROFILE=ON -DPGO_PROFILE_PATH=<merged
  .profdata>` (adds `-fprofile-use=` and `-Wno-error=backend-plugin`); the two conflict, so a build directory is one
  or the other. `Source/cmake/WebKitCommon.cmake` lines 374 to 440. Open upstream: WPE with GNU ld and profile
  generation fails to link (bug 326282); the SDK links with lld.
- A `.profraw` is readable only by the `llvm-profdata` of the toolchain that wrote it (bug 326053: mixed versions
  gave unreadable profiles), so merging runs where the build does: Xcode's on the Mac, the SDK container's on Linux,
  for a board's profile too.

**Lessons of the previous tree** (origin/main `build/mac-pgo.sh`, `lib/wkpgo.py`, `docs/HANDOFF-mac-perf-mode.md`,
`docs/HANDOFF-board-pgo.md`; read 2026-12-04):
- Its `mac-release-pgo` ran three phases in one `wk build`: the instrumented build into `<products>-instr`, the
  collection, the measured build. The instrumented build took 65 min in a Tart guest; the collection of all three
  benchmarks completed (profiles: JavaScriptCore 24k functions 1.8 MB, WebCore 33k 2.2 MB, WebKit 15k 0.9 MB); **the
  measured build never ran, for disk** (instrumented products 56 GB, measured 45 GB, DerivedData 71 GB). tolken has
  598 GB free: two arms fit, four do not.
- `ENABLE_USER_SCRIPT_SANDBOXING=NO` was needed for the "Copy Profiling Data" phase (its sandbox declares arm64e and
  x86_64 only). Whether it still is: the first live build says.
- **A covered or throttled browser profiles the wrong code and writes every file the build expects.** Its 2026-09
  baseline collection ran four hours behind a Screen Recording consent panel. MiniBrowser out of focus is
  rAF-throttled to about 1 Hz. Hence a gate before collecting (the console's owner, a main screen, nothing drawn
  over) and a check after (`llvm-profdata show`: functions > 1000, no zero peaks, each leg touching ≥ 25% of the
  library's functions).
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
- **Two presets, one shape.** `mac-release-pgo` (Xcode, the Mac) and `jsc-release-pgo` (CMake; Linux and the Mac),
  rows of `PRESETS` beside the plain ones, which stay for development. `wk bench` measures the PGO preset by default
  (sp2, sp3, motionmark: mac-release-pgo; js2, js3, micro: jsc-release-pgo), `--preset` names the plain one when
  wanted. A PGO preset's `wk build` is one task of three phases, each an upstream command, in the build group as
  today:
  1. **instrumented**: the plain preset's flags plus `ENABLE_LLVM_PROFILE_GENERATION=YES` (Xcode) or
     `-DENABLE_LLVM_PROFILE_GENERATION=ON -DPGO_PROFILE_DIR=<products>/pgo/raw` (CMake), into products of its own
     (`Release-gen` under the preset's directory, so a killed build re-runs, not rebuilds);
  2. **collection**, into `<products>/pgo/`: for mac-release-pgo, upstream's `collect-pgo-profiles --benchmarks
     speedometer3 jetstream3 motionmark --browser minibrowser --build-directory <gen> --output-directory
     <products>/pgo --compressed-profile-sub-path arm64 --benchmark-custom-options <plan> local-copy:<payload>
     timeout:7200` (one per plan), which merges, combines and compresses; for jsc-release-pgo, one JetStream 3
     `cli.js` run under the instrumented jsc with `LLVM_PROFILE_FILE=<products>/pgo/raw/jsc_%m_%p.profraw`, then
     upstream's `pgo-profile merge <products>/pgo/raw` (the SDK's or Xcode's `llvm-profdata`, on PATH). The workload
     is what the suites measure, as upstream's and Firefox's is.
  3. **measured**: the plain flags plus `WK_ENABLE_CLANG_PGO_USE=YES WK_COMPRESSED_OPTIMIZATION_PROFILE_FOLDER=
     <products>/pgo [ENABLE_USER_SCRIPT_SANDBOXING=NO]` (Xcode) or `-DUSE_PGO_PROFILE=ON -DPGO_PROFILE_PATH=
     <products>/pgo/raw/merged.profdata` (CMake), into the preset's products. LTO stays upstream's default (thin);
     no flag of wk's.
- **The collection is guarded like a benchmark.** Before it runs, the task reads the guards a browser suite reads
  (session, lid, screen capture, panels with its fix, display with its fix, cpu, charger, low power, thermal), not
  the waits (a profile counts, it does not time: rest, uptime, load). A bad reading stops the build NOT BUILT, naming
  the guard, exactly as a bench says NOT RUN. The same table, read by one more caller. For jsc-release-pgo on Linux
  only cpu and the products apply.
- **What is checked and shown.** After the collection: the profile files the measured build will read exist and are
  not empty, and `pgo-profile summarize` (upstream's) is printed into the build's log. `wk-built` in the products
  records the sha, the preset and the profile's sha (the instrumented build's), and the products guard refuses a
  profile of another commit as it refuses products of another commit. The collection's own run-benchmark JSONs are
  kept under `<products>/pgo/`: a throttled collection shows as a score far below a plain run's, in the summary,
  without a threshold of wk's own. The previous tree's coverage thresholds are not redone unless a live collection
  gets past the guards wrong.
- **Where it runs:** on the machine the products are for (K20: a profile is the machine's). For a board, K21b.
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
  on moose (the container's clang and `libclang_rt.profile`: S-track if missing); mac-release-pgo on tolken once N15
  is in the workspace; then the build-level A/A.

### K21. A/B runs scheduled across several machines, overnight (design, pending Q5 to Q8)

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
- The workspaces stay (the results are in them); `wk rm` them when read. Two A/Bs on tolken fill its disk (Q7).
- **One night on tolken, estimated** (K20's and K12's numbers; measured in K12's live step 3): both arms built with
  jsc-release-pgo (30 min) and mac-release-pgo (4 h 30); then, at 5 rounds, js3 in jsc 10 legs of about 2 min = 20
  min, sp3 10 legs of 2.5 min = 25 min, js3 in the browser 10 legs of 5.5 min = 55 min, motionmark 10 legs of 17 min
  = 2 h 50. Total about 9 h 30: typed at 18:00, the benches start about 23:00 and end about 04:00. moose: both arms
  of jsc-release-pgo 30 min, js3 and micro about 2 h. moose's chain ends first; the Mac's bounds the night. If a night
  is 8 h, motionmark gets 3 rounds, or the builds are typed in the afternoon.
- Tests: the chain's argv per machine with `--after`; the report with one machine failed; fleet-unique names.
- Live: an A/A `wk ab aa <sha> <sha> --on tolken,moose` overnight; then a real A/B with K12's deliberate slowdown.

**K21b. The boards (Raspberry Pi 5, 4, 3): what they need, and the shape.** Nothing here is built before the person
answers Q8; it is written so the questions are concrete.

- **The shape: a board is a Linux machine of the fleet whose builder is a server.** Its conf is `kind=linux` with
  `builder=moose` (one new key, the only one): same tailnet, same `wk machine setup` (pueue, podman, the SDK
  container, the bench role), no mirror and no builds of its own. The Pi 5 and Pi 4 run 64-bit Raspberry Pi OS, so
  **the SDK container image is the same arm64 image moose runs** (`wkdev-sdk:2.55-v5`): products built on moose
  inside it run on the board inside it unchanged, and the toolchain that merges a board's `.profraw` is the one that
  wrote it. No cross toolchain, no sysroot, no image of wk's own (the old tree's Yocto and buildroot lanes are not
  redone). One code path: a bench on a board is `wk bench` on a `kind=linux` machine.
- **A board's chain is one chain.** A workspace on a board holds no source: `wk new <ws> --on pi5` makes the
  workspace on the builder and the record names the board; `wk build <ws> <preset> --on pi5` is a task in the
  board's pueue that runs the builder's `wk build` through `--on` (blocking; the builder's pueue sees an ordinary
  build) and then pulls the products with rsync. A PGO build's collection phase runs on the board (the instrumented
  products pulled, the raw profiles pushed back, the measured build on the builder, the products pulled again): the
  same three phases, the copies between them. So the board's `--after` chain is K21a's, and `wk ab --on pi5` needs
  nothing new.
- **Suites on a board:** js2, js3 and micro in jsc (run-jsc-benchmarks and cli.js inside the container), first. The
  browser suites on a board (WPE's MiniBrowser or cog on DRM or under cage, in the container with `/dev/dri`, at a
  fixed 1080p60 mode on a real display or a dummy plug; `run-benchmark --browser minibrowser-wpe` needs the Tools
  tree on the board) are a later item of their own, after the jsc suites measure.
- **The Pi 3** (1 GB, and 32-bit unless the person installs the 64-bit OS): the SDK image is arm64 and 15 GB; jsc
  under JetStream 3 in 1 GB with no swap-free guard is a question, the browser is out. Either the Pi 3 runs the
  64-bit OS and the jsc suites alone, with a swap guard, or it is left out.
- **Guards of a board** (K18's list): clock pinned, `get_throttled`, temperature, swap; all readable in the
  container through `/sys` and `vcgencmd` (the latter needs `/dev/vcio` passed through).
- **What the person must provide** (Q8): the boards themselves, each with the official supply, an active cooler
  (Pi 5) or a fan case (Pi 4, 3), NVMe (Pi 5) or a USB SSD (Pi 4) for the container image and products, Ethernet
  (DESIGN.md said the boards are Wi-Fi only; Ethernet is steadier and is one less radio), the 64-bit OS installed and
  the tailnet joined; podman ≥ 4.9 is Debian 13's (Pi OS Trixie).
- **A night on the boards, estimated:** the builds are moose's (15 min per arm of jsc-release-pgo, plus the copies);
  the collection on the Pi 5 about 15 min per arm, the Pi 4 30, the Pi 3 an hour; js3 10 legs at perhaps 5 min
  (Pi 5), 10 (Pi 4), 20 (Pi 3): 50 min, 1 h 40, 3 h 20; micro at 40 rounds in the same order. The Pi 3 bounds the
  boards' night at about 5 h; everything fits one night, in parallel with the Mac's.

## Questions for the person (N14)

Answer in PLAN.md's N14, or here. K12, K13 and K5 go ahead without them.

- **Q1 (K12). Inner count.** A leg of a browser suite runs the plan's own count (sp3 4, js3 5, motionmark 3) with no
  new flag, and `--rounds` counts outer rounds. Recommended. The alternative is a second flag for the inner count.
- **Q2 (K20). Presets.** `mac-release-pgo` and `jsc-release-pgo` beside the plain presets, `wk bench` measuring the
  PGO ones by default, `--preset` for a plain one. Recommended (a plain mac-release stays 44 min for development;
  the PGO one is about 2 h 15). The alternative, every release build PGO, makes development builds 2 h.
- **Q3 (K20). Per-arm profiles.** Each arm profiled with its own instrumented build (the Firefox way; the previous
  tree's rule), at twice the build cost. Recommended. The alternative, one profile for both arms (Chromium's way),
  leaves the changed functions cold on one arm.
- **Q4 (K19). Randomisation.** ASLR on and nothing more until the build-level A/A says layout bias is visible; then
  lld's section padding per round on Linux and the boards; the Mac keeps reporting its build-level floor. Recommended.
  The alternative is environment padding and section shuffling from the start, measured by the same A/A.
- **Q5 (K21). No CI tool**: pueue's `--after` per machine, `wk ab` as a loop over machines through `--on`, the report
  composed from the run directories. Recommended. If you want a web UI and history of runs across the fleet,
  Buildbot is upstream's and the only one worth the daemons; say so and K21a is designed on it instead.
- **Q6 (K21a). `wk ab`'s names**: `<name>-<machine>-a` and `-b`, fleet-unique, kept until `wk rm`. Or do you prefer
  to make the workspaces yourself and give `wk ab` workspaces instead of refs?
- **Q7 (K20, K21a). Disk on tolken**: an A/B is about 200 GB; 598 GB is free. Fine to keep two A/Bs at a time, or
  should `wk ab` refuse when the free space is under one A/B's?
- **Q8 (K21b). The boards**: which Pis exist (RAM, storage, cooling, Ethernet), 64-bit OS on all three, and whether
  the Pi 3 runs the jsc suites alone or is left out; browser suites on the boards as a later item. And is tolken on
  Ethernet and signed into iCloud (K18's items 2 and 3)?
- **Q9 (K18). moose's governor**: may a benchmark task set `performance` for its duration (root's, restored at the
  end), with a doctor row, or is moose's governor yours?

## For the person, not the agent

- Answer pueued's Accessibility panel when K13's setup raises it (the agent says when).
- **N15:** send upstream the MiniBrowser driver's PGO hook (`pgo_profile_output_directories` on `OSXMiniDriver`,
  as `osx_safari_driver.py` has it), so `collect-pgo-profiles --browser minibrowser` works; and, if you care, the
  `echo -e` in `run-jsc-benchmarks`' runscript (K14).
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
  `docs/Urgent/*`, `bench/mac-ab.sh`; the numbers and lessons quoted under K20 and "What works today".

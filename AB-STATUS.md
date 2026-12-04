# A/B benchmarking on the Mac: where it stands, and what is left

For the agent who finishes A/B testing on the Mac (tolken). Written 2026-12-04. Read this first, then PLAN.md's
Track K (K1 to K20), DESIGN.md's benchmark sections, and STATUS.md's entries from "Track K" on (newest last). When
this work is done, its record goes in STATUS.md and PLAN.md as usual, and this file is deleted.

## The rules (the person's, not negotiable)

- **wk benchmarks; agents don't.** An agent submits `wk bench` jobs, reads the results, and warns if anything went
  wrong. Never time, loop, or compute statistics by hand. Never pass `--force` (an agent's is refused anyway, exit 4);
  report the guard to the person instead.
- **Favour upstream.** wk wraps WebKit's `run-jsc-benchmarks`, `run-benchmark`, `compare-results` and JetStream's
  `cli.js`, and pueue (`pueue wait`, never a polling loop). It adds only what nothing upstream does: guards, queueing,
  logs, and now ordering (below). Never reimplement statistics.
- **Guards, not lists.** wk guards benchmark conditions by design. The person does not enumerate cases. A guard
  refuses before queuing, is read again at the task's start and end, voids a run whose end reading is bad, and is
  crossed only by the person's `--force`.
- **Logs.** Every failure prints the log's last 30 lines and its path.
- **Everything reproducible through wk/Ansible**; nothing set by hand on a machine.
- **The Mac's screen:** whatever reads windows or the screen runs as a pueue task (TCC attributes it to `pueued`,
  which holds Screen Recording). Never read the screen over ssh: macOS asks the person on behalf of `tailscaled`.
  Consent panels are always the person's to answer.
- **The machines:** tolken's `bench` workspace is wk's (yours). `jspi` on tolken and every workspace on moose are the
  person's: don't touch them. Make throwaway workspaces and `wk rm` them afterwards. Never run `wk machine install`.
  Do nothing on buildbox4.
- **Work:** one agent at a time in `/home/jmichaud/wk/tools` (branch `rewrite`), no worktrees. One PLAN item per
  commit (`git commit -o <paths>`), tests that run the code, stdlib-only Python. `./wk selftest` passes on ante, and
  `LC_ALL=C.UTF-8 ./wk selftest` passes in an alce scratch clone. Publish with
  `ssh alce 'cd ~/wk/tools && git fetch -q jmichaud@ante:wk/tools rewrite && git merge -q --ff-only FETCH_HEAD && git push -q origin rewrite'`,
  then deploy with `wk machine setup tolken` typed on alce. Never claim what wasn't seen live.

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
- tolken's `bench` workspace is at 39d44ee622db, with `jsc-release` and `mac-release` built. Run directories are
  under `~/wk/ws/bench/build/bench/` on tolken (`1-js3` to `13-micro`; `4-sp3` is K5's failed first try).

## What is left

### K12. A and B alternate, by stitching upstream runs together

The person, 2026-12-04: "WebKit should alternate, but run-benchmark isn't the place to do it; multiple run-benchmark
runs should be stitched together."

**Today:**
- `suites.jetstream` (js2, js3) runs all of A's rounds, then all of B's.
- `suites.browser` (sp2, sp3, motionmark) runs one `run-benchmark --count N` per arm.

Either way, drift lands entirely on B: both of K7's A/As put B lower. micro is already right, because
`run-jsc-benchmarks` interleaves its VMs itself; leave it alone.

**To do:**
- An A/B becomes N rounds. Each round is one upstream run per arm, and the order flips every round (A B, B A, A B,
  ...), so drift cancels instead of accumulating on one arm.
  - Browser suites: each leg is `run-benchmark --count 1` (or a small count, if one iteration costs too much setup:
    measure, don't assume), with its own `--output-file` and `--diagnose-directory`.
  - JetStream: each leg is one `cli.js` run, with its own JSON, as today.
- Then `compare-results -a <A's leg JSONs...> -b <B's leg JSONs...>`. It already takes several files per arm (js3
  A/A does exactly this today), so stitching means a list of files, not a merged file, and no statistics of wk's own.
  Check that compare-results treats each file's iterations correctly for the browser plans before relying on it.
- The order is wk's only addition, and it is a fixed pattern, not a random one. Write it once and use it for both
  JetStream and the browser suites (`Run.steps` yields legs; `suites` says what one leg is).
- Consider throwing away the first leg of each arm. Measure it with K7's data first, and adopt it
  only if the first legs are measurably off. K7's first js3 legs were within range.
- The guards between legs: today they are read at the run's start and end only. With K13 (below), `panels` is read
  after every leg and voids that leg alone. Decide, with a reason, whether the other guards are also read between
  legs, and whether a bad one voids one leg or the whole run. Nothing is read while a leg runs.
- Alone (no `--against`), nothing changes: N legs of one arm.
- DESIGN.md's benchmark section, `wk bench --help`'s A/B method and PLAN K3/K4/K5's wording change to match.
  Update `tests/test_bench.py` for the order (the steps for a 3-round A/B are A B B A A B, then compare).
- **Live:**
  1. A js3 A/A with `--against bench` (same workspace) shows no significant difference, and no longer always puts B
     lower.
  2. A real A/B resolves a real difference: make a throwaway workspace with a known, deliberate slowdown (for
     instance, revert a known JIT improvement, or add a slow path to something JetStream exercises). Show
     compare-results calls it significant, in the right direction. Remove the workspace afterwards.

### K13. Notifications are dismissed automatically, and a run stops when one appears

The person, 2026-12-04: "Notifications must be dismissed automatically, and we must stop runs when we detect them."
This replaces K8's "dismiss each at the screen", which asked the person.

**Today (K8):**
- The `panels` guard runs `PANELS` (`lib/wk/bench/guards.py`, about line 78) as a one-shot pueue task.
- It lists the windows on screen through CoreGraphics and names each notification, alert or system panel by its
  owner and title.
- It is read for the browser suites only, before queuing and at the task's start and end.
- tolken's screen still holds three notifications in Notification Center:
  - Tips: "See what's new in macOS 27";
  - "App Background Activity: pueued can run in the background";
  - "Data Access Blocked: tailscaled tried to access your data".

  They are the first live test of whatever dismisses them.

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
2. **Stop on detection, between legs only.** Nothing watches the screen while a leg runs: reading windows costs
   CPU and WindowServer time, which would be the noise it guards against (the person, 2026-12-04: "Watching the
   screen would affect results, no? We should just check between runs"). With K12, each leg is its own upstream run,
   so `panels` is read after every leg. When the reading after a leg finds one:
   - wk voids that leg, saying which panel;
   - it dismisses the panel (the fix), and reruns the leg once, as a void run is today;
   - a second panel in the same run ends the run as NOT MEASURED, naming the panels.

   Notes for the design:
   - A banner that comes and goes within a leg is still caught afterwards, because macOS keeps it in Notification
     Center, which the reading sees. Check this live with the test notification in step 5.
   - The reading runs from the benchmark's task, so it already has pueued's grants. Check this live: a process the
     pueue task spawns is attributed to pueued.
3. **Which suites:** the person said "runs", not "browser runs". Decide whether `panels`, the dismisser and the
   watcher apply to the shell suites too: a notification's animation costs WindowServer and CPU time. Note
   `PANEL_ALLOWED` and the cpu guard's WindowServer exception. Reading `panels` for every Mac suite is the simple
   answer, unless a measurement says the cost is visible.
4. **Tests:**
   - the fix's command and its log;
   - a fake panel read after a leg voids the leg and reruns it, a second ends the run, and nothing reads the screen
     while a leg runs;
   - consent panels are never dismissed;
   - the request in setup, against the fake world (`tests/test_bench_guards.py`, `tests/test_bench.py`).
5. **Live on tolken:**
   1. `wk machine setup tolken` raises the Accessibility panel for pueued. Ask the person to answer it, and tell them
      exactly what they will see. Run the setup again: unchanged.
   2. `wk doctor --on tolken`: `panels` reads ok, or "wk dismisses at the start".
   3. `wk bench bench sp3 --rounds 2 --on tolken` dismisses the three notifications (logged), runs, and ends with
      upstream's result. This is also K5's first full browser result.
   4. A notification raised during a leg is caught by the reading after it: the leg is voided, the notification
      dismissed and the leg rerun.
      - Raising one must be reproducible and harmless, and must not need the person. For example,
        `osascript -e 'display notification ...'` run *as a pueue task* (never over ssh).
      - Check first that it really lands in Notification Center as a banner.
   5. Prove the open K8 item: an empty Notification Center reads as no panel.

### K5 (open). The browser suites' first full result

- K5 is unblocked by K13.
- `run-benchmark` crashed on the first try (`4-sp3`) taking its success screenshot without a diagnose directory
  (WebKit bug 292793). wk now always passes `--diagnose-directory <run>/diagnose/<arm>`, and pueued holds Screen
  Recording. Neither is proven in a full run yet.
- After K13, run sp3, then sp2 and motionmark, alone. Then an sp3 A/A through K12's stitching.

### K14. Loose ends found on the way

- `wk bench <ws> micro` with no names runs every microbenchmark. At 39d44ee622db, upstream's report then gives
  `<geometric>` ERROR, because six microbenchmarks fail:
  - `finalizationRegistryCleanup`
  - `regexp-buffer-boundary-anchor-start`
  - `regexp-buffer-boundary-anchor-end`
  - `property-replace-and-setter-on-js-proxy`
  - `exceptions-simd`
  - one row with no name

  Not wk's bug. Either report it upstream (draft it for the person; don't file it) or make `--help` say to name
  microbenchmarks.
- `run-jsc-benchmarks`' progress lines print a literal `-e`. Find out whether that is wk's invocation (a `sh` whose
  `echo` doesn't take `-e`) or upstream's own; fix it only if it is wk's.
- The uptime guard (900 s after a restart) has never been measured, because tolken wasn't restarted. Leave it unless
  the person restarts tolken.

### K16 to K20 (PLAN.md has each)

The person's decisions of 2026-12-04: Bluetooth off (K16) and desktop widgets hidden (K17) on a Mac, each checked by
an A/A before and after; a standing item to drive the noise down further (K18); randomising the environment and the
code layout between runs, so an A/B's confidence covers layout bias (K19); and every performance build a PGO build,
as the previous tree's `mac-release-pgo` was, on upstream's `collect-pgo-profiles` and `pgo-profile` (K20).

### K21. A/B across several machines, overnight, with PGO

The person, 2026-12-04: "Make sure that the A/B track also includes scheduling AB runs across multiple machines", and
the next agent is "to think about how running benchmarks across mac, linux, rpi5, 4 and 3 should look during one
overnight run, with PGO". Before building anything, write the design and bring it to the person:

- one A/B request (two refs or workspaces, the suites) turned into builds and `wk bench` runs on each machine, each
  queued in that machine's own pueue (no scheduler of wk's own where pueue does it), and one summary gathering every
  machine's upstream result, guard readings and failures;
- per machine: where each arm is built (the Pis cannot build WebKit themselves: cross builds, from which machine),
  where each PGO profile is collected (K20: on the machine it is for), which suites run there, the order, and the
  time each part takes, so the whole fits one night;
- what the morning's report shows, and how a failure on one machine is reported without losing the others;
- what the Raspberry Pi 5, 4 and 3 need that the fleet does not have yet (DESIGN.md's Pass 2, the bench lab, is the
  earlier sketch, and was out of scope until now), and what the person must provide;
- shared machines never run benchmarks (K15).

## For the person, not the agent

- Answer pueued's Accessibility panel when K13's setup raises it (the agent says when).
- Optionally, switch off tailscaled's Screen Recording on tolken: an earlier agent's mistake caused it, and nothing of
  wk's reads the screen over ssh now.

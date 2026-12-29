# wk: plan

What is left to do, in order. `DESIGN.md` says what wk is; `STATUS.md` says what was measured and when; this file
says what to do next. It was written on 2026-11-30 after an audit and a deletion round (STATUS.md, The deletion
round). Read "Rules for whoever works on this" before touching anything.

## Human todo notes, read the next item too
- wk commands when run inside the workspace should not ask for the workspace on the cli; the bash shell should say the workspace name as areminder
- Ensure that wk bench is working. It should let you test js2, js3, sp2, sp3 and motionmark, both in the cli (in the case of the js ones) and outside. It shuld also support testing js microbenchmarks in the cli, and should give a small instruction to agents on how to do a good a/b test for microbenchmarks.

## Handover, 2026-12-01 afternoon: tolken is freshly installed (read first)

The person erased tolken and asked for "a good, repeatable plan to initialize it for benchmarking and webkit
development", taking the lessons of the previous tree's quiescing and benchmarking, optimised for build speed and
repeatable quiet benchmarks, with the setup "something stable like ansible, not a bunch of delicate install
scripts (that's a general principle, fix anything you find)". The Mac holds no personal data and is for development
and benchmarking alone. Three agents read the previous tree (origin/main), audited this one, and read what Mozilla,
Chromium and WebKit publish; STATUS.md, "The Mac's initialisation, 2026-12-01", has what each found, with sources.
tolken did not answer ssh from ante when this was written (it is not yet on the tailnet).

The plan is Track M below, rewritten, with two new tracks: **Track A** (every delicate installer the audit found,
on any machine) and **Track Q** (the Mac's declared state). The decisions in them were made by the
agent from the person's words above, and each is the person's to overrule: they are marked **Decided here**.

What the lessons were, in one paragraph. The previous tree's quieting was mostly machinery with no measured
benefit: SIGSTOP of daemons deadlocked `mdutil`, `pgrep` and `tmutil` (one hang of 37 minutes) and SIP exempts the
worst (XProtect); `launchctl disable` of 21 user agents left 17 running within the second; the software-update
preferences were rewritten by `softwareupdated`; Do Not Disturb and Reduce Motion cannot be written at all; the
separate bench volume cost a second tailnet identity, a second macOS to keep level, and a planted agent that was
already owed a replacement. What was seen to matter: nothing on the screen but the browser, the browser in front
(an unfocused MiniBrowser draws at 1 Hz), no panel asking for anything, a discarded warmup leg, A and B interleaved
with the order flipped each round, a rest after login, and enough rounds (run-to-run sd was already about 1%; 8
rounds resolved 0.57% on Speedometer). tolken is a fanless laptop: throttling is detected (`pmset -g therm`), not
prevented. So the machine's part is small and declared once in Ansible (Track Q); benchmarks are wk's to run with
upstream's tools (Track K), and every further quieting measure is adopted only when a `wk bench` run says it lowers
the spread (K18).

## Handover, 2026-12-01 morning (superseded by the one above for tolken)

One night's session, 30 Nov 19:00 to 1 Dec 09:00 local, typed on ante. Every record is a dated section at the end
of STATUS.md. Where things are now:

- **wk on ante drives the servers.** A workspace's command typed on ante or alce runs on the server the controller
  says holds it; `--on <machine>` names one; a bare `wk status` asks every server that holds a workspace. A status
  line is name, state, age.
- **`wk new`** fetches the mirror, then clones: origin, wpe, fork and forkwpe wired and fetched, 12 s on moose and
  17 s on buildbox4. It holds a lock while it runs (no more `pgrep`).
- **ante is the way through**: its own `~/src/WebKit` (the setup's, seeded from moose's mirror, `seed=moose` in
  alce's conf), JavaScriptCore built by hand outside the container (602 s), the GitHub and Bugzilla logins at rest
  in `~/wk/secrets/env.sh`. `wk logins`, its podman and SDK image are gone from the design.
- **Builds on Linux** (B8): `jsc` alone, ccache's depend mode, no needless reconfigure, and the included file frees
  JavaScriptCore's generated sources: cold `jsc-debug` 191 s to 164 s, `jsc-release` 393 s to 332 s on moose.
- **A Claude session's shell commands** no longer go through the injector (`claude-env.sh`): proven on ante, moose
  and buildbox4 (70 MB/s in an agent's shell there).
- **Every playbook** now runs its commands as written: the command module had been expanding variables, so no
  setup ever read a login shell's real PATH.
- alce, ante, moose and buildbox4 are all set up from the final tree; `wk machine check --from ante` passes for
  moose and buildbox4 with every step the night added. tolken is untouched (old commit; N5).
- Left on the machines: workspaces `on-moose` and `on-buildbox4` (the person's Zed windows of 30 Nov; made before
  the four remotes, so `wk doctor` calls their remotes MISSING: `wk rm` them); ante's podman and two SDK images
  (B7 has the lines); moose's `~/b8-logs` (the deep dive's raw outputs, a Ruby build among them: remove when read).
- Two agents stopped at the model's usage limit at about 01:50 and nothing ran until 05:55; their work was
  finished by the main session afterwards.

**For the person, new this night** (none is worked around):

- **ante's Ethernet link is at 100 Mb/s** since about 18:10 on 30 Nov, when it renegotiated five times in a minute:
  reseat or replace the cable; everything on ante is under 12 MB/s until then.
- **Decide (B8):** adaptive unified sources on Linux's jsc presets (one edit 20 s to 9 to 13 s debug, 41 s to 13 to
  26 s release; not upstream's default for the port); `-g` or `-gline-tables-only` in release (60 s of a cold
  build against arguments, variables and types in lldb); the included file's new part on a Mac.
- **Look at:** the included CMake file's new part uses `variable_watch` to act inside JavaScriptCore's directory;
  it is the one thing adopted tonight that reads like a trick. 19 s of a cold release build rest on it.
- **Decide:** ante's `claude` still needs alce (the injector). A copy of the claude.ai login cannot be shared;
  independence is a sign-in of your own on ante and a setup that stops removing it.
- **Decide (B5):** the SDK pin read from the tree's `.wkdev-sdk-version`. `wk new` now fetches the mirror each
  time, so a pin read from the mirror's main can name an image no setup has pulled yet: it needs a pull on demand
  or a pin per workspace, and was left alone.
- **Zed's keymap on ante**: a setup put the saved one back over one Zed had rewritten; after Zed rewrites it
  again, `wk machine save ante` on alce.
- **Not done on purpose, with nobody awake to mend it:** a reboot of moose (L5) or alce (E8), the reinstall (L4),
  the governor on moose (root). alce's upload is 2.1 MB/s, which now matters only to what Claude Code itself sends.

Next, in order: Track A's items in code, the person's M-P, then Track M and Track Q on the Mac, and Track K; the decisions
above; Track R; then what is unticked in Tracks L, F and E.

## Handover, 2026-11-30 (superseded by the one above)

One long session did the audit, the deletion round, tracks C, G, W, H and most of B, and set up alce, moose, ante
and buildbox4 from this tree (STATUS.md has every record, newest last). When it ended, four agents were still
working; their results may not all be written here. For each, look for a dated section at the end of STATUS.md;
if there is none, the work below was not recorded and is to be redone or read from the logs named.

- **The Mac deep dive on tolken** is merged (092d47f3, b3ac0482) and recorded in STATUS.md ("A Mac's build speed").
  Its largest finding needs the Mac's setup to take effect: pueued's launchd agent had no `ProcessType`, so every
  wk build on a Mac ran at scheduler priority 20, half speed; the plist now says `Interactive`. After `wk machine
  setup tolken`, check a build's clang with `ps -o pri`: 31, not 20. For the person to decide: `-g` in a Mac's
  `jsc-release` costs 90 s cold (235 s against 144 s; `-gline-tables-only` 178 s but no variables in lldb), and
  building `jsc` alone instead of `jsc-all` would save 20 s cold but needs wk to call `cmake --build` itself or an
  upstream flag on build-jsc.
- **The Igalia ccache store on buildbox4** (B4): done and recorded (STATUS.md); B4a is the person's decision.
  buildbox4 has the v6 image; its workspace `cache-test` is removed.
- **Builds by hand on ante** (B7): DONE for release by upstream's line (STATUS.md, "JSC built by hand on ante":
  712 s cold, 518 s on a warm ccache because upstream's plain line caches only half the calls, 9.2 GB peak, no
  swap). Left there: the Igalia store read-only (B4), wk's ccache environment by hand to see the warm time it
  gives, `jsc -e`, removing the v5 image, and `rm -rf ~/perf-scratch` when done. The person's Claude settings on
  tolken are a dangling link since 2026-11-30 17:44 (`~/.claude/settings.json` to the previous tree's
  `claude/settings-host.json`, which is gone), so none of their deny rules, hooks or allow list applies: say so
  to them before relying on it. Earlier that day: the permission system refused the
  agent's build command three times, also after the person said "I allow the builds on ante" in the chat (a
  subagent's permissions do not follow from that: the person allows the command in the permission settings, or
  types it). ante has the v6 image (pulled by hand) and still the v5 one (`podman rmi
  ghcr.io/igalia/wkdev-sdk:2.55-v5-94a7493`); 130 GB free. The first line to type on ante: `cd ~/perf-scratch &&
  ./run.sh A-rel-cold-upstream ghcr.io/igalia/wkdev-sdk:2.55-v6-e170d4c -e
  CCACHE_DIR=$HOME/perf-scratch/ccache-A -- Tools/Scripts/build-webkit --jsc-only --release`. For the store,
  read-only: the SDK's script writes `remote_storage = http://wk-ccache-bazel.igalia.com:25689|layout=bazel|
  connect-timeout=500` and `reshare = true` and knocks first; drop `reshare` and add `|read-only=true`.
  Also: scripts and a WebKit clone in `ante:~/perf-scratch`,
  logs in its `logs/` and in `alce:~/wk-op-logs/perf-ante/`. Do not run `wk machine setup ante` until the person
  has typed `wk machine save ante` (W5): each setup writes the saved GNOME settings over what they changed.
- **Track R's Linux measurements on moose** were stopped before any experiment, at the person's word: "save the
  redesign tasks for later". Two readings were taken and are in R1 below; nothing else. Track R starts at R0 and R1.
- **moose was NOT given the v6 SDK image** (B5): `wk machine setup moose` never ran after the pin moved. It still
  has v5, and its tools checkout is older than alce's: run the setup before any build there.

Machines as they were left: alce, moose, ante and buildbox4 are set up from this tree (moose and buildbox4 were
buildbox4 was being given the v6 SDK image, B5: check `podman images`; moose was not); tolken is NOT (old commit; its reinstall is next:
Track M, whose note says what the setup must deliver). On moose a tmux session `rc-test` runs Claude with Remote
Control in a workspace `rc-test` for the person to see in claude.ai: `tmux kill-session -t rc-test`, then `wk rm
rc-test --yes`, once they have. The shell's startup files are links on alce, moose, ante and buildbox4, not yet on
tolken (H3). Next, in order: finish what the four agents left (above), the Mac's reinstall and Track M, Track R,
then what is unticked in Tracks L, S, F and E.

Later on 2026-11-30: the Mac's jsc presets build `jsc` alone by CMake's own preset (68584d44, STATUS.md's last
sections); the person typed `wk machine save ante` and its GNOME settings are committed (a25a227b), so a setup of
ante no longer undoes their desktop; the `rc-test` session on moose was seen to work and is removed; moose's setup
for the v6 image was started from alce (`~/wk-op-logs/pass14.out` there says how it ended: check it, and run it
again if it did not finish with `changed=0`). README.md says where each command works and how to build by hand.

Later still on 2026-11-30, at the person's word (STATUS.md, the last section): wk's commands typed on ante run on
the server that holds the workspace, and `--on <machine>` names one; ante is the way through, independent of wk
(JavaScriptCore built by hand outside the container, the GitHub and Bugzilla logins at rest there, `wk logins`
gone). Left open for the person: ante's `claude` still goes through the injector, so it needs alce; a copy of the
claude.ai login cannot be shared (a refresh by one holder ends the other's), so independence there is a sign-in of
their own on ante and a setup that no longer removes it. And `wk machine check moose --from ante` has not run with
its changed step.

Night of 2026-11-30 to 12-01 (STATUS.md's last sections): `wk new` fetches the mirror and makes a checkout with
origin, wpe, fork and forkwpe wired and fetched (12 s on moose, 17 s on buildbox4); a bare `wk status` works on
ante and alce, name first; ante's `~/src/WebKit` is its setup's, copied from moose's mirror (`seed=moose` in
alce's conf); C6, C13 and C14 are done. Found and for the person: ante's Ethernet link fell to 100 Mb/s at about
18:10 on 30 Nov (reseat or replace the cable), and alce's upload is 2.1 MB/s, which every agent session's
downloads cross (the injector is the session's proxy for every host): an item to design, not started.

## Rules for whoever works on this

The goal of this repository, in the owner's words: simple, matching upstream as much as possible, very stable; the
least maintained here; never a hack; as few branches as possible; everything well tested.

1. **Do one item at a time, in the order given.** Each item has an ID, says where it is done, what to do and when
   it is done. Do not start an item whose "Needs" is not done. Do not combine items.
2. **Do not add a feature, option, flag, conf key, environment variable or command that no item asks for.** If an
   item seems to need one, stop and ask the person. Every one added so far that nobody asked for was later deleted.
3. **Prefer deleting to adding.** A fix that removes code is better than one that adds a special case. If a
   problem can be solved by using the upstream tool as upstream documents it, do that.
4. **A way through is never a wk feature.** When something of wk's breaks, the person types the upstream tool by
   hand (`claude`, `git`, `Tools/Scripts/build-webkit`, `ansible-playbook`, `podman`, `pueue`). Do not build a
   fallback mode into wk. wk's job is to stay thin enough that the upstream tools still work in a workspace
   (DESIGN.md, A way through). Track F proves that.
5. **No migration code.** Servers are reinstalled; do not write a task that removes what an earlier wk wrote. If a
   machine needs a one-off cleanup, write the command in STATUS.md for the person to type.
6. **After every item:** `./wk selftest` passes; for a playbook change,
   `ansible-playbook -i ansible/inventory.py --syntax-check ansible/<book>.yml` passes; update the row or TODO in
   `STATUS.md` (what was run, where, what it printed); tick the item here (`[x]`); commit with a message that says
   what changed. One commit per item.
7. **A test must run code.** Do not add a test that only reads a `.yml` or `.md` file and asserts it contains a
   string. Test behaviour: type a command into the fake world (`tests/world.py`) and assert the exit code, the
   line a person reads, the effects and the final state; or run the real tool (Ansible, git) in a scratch
   directory as `tests/test_provision_setup.py` `TestTheInjectorsLoginDelivery` does.
8. **Never claim "verified live" for something only unit-tested.** If a machine is out of reach, say so in
   STATUS.md and stop that track; work on another.
9. **When something a machine does surprises you, write what you measured in STATUS.md before changing code.**
   Do not add a retry, a sleep or a timeout to make a failure go away without knowing its cause.
10. **Things only the person can do are in "Needs the person".** Do not work around them.

**Patches** (the person, 2026-12-06: "For changes needed upstream, maintain them as patches that wk applies for
now"). A change WebKit needs that wk cannot do without is an upstream-shaped patch in `patches/` (a `git format-patch`
file: its subject, a body saying why, the date and the symptom or the bug), never a workaround in wk's code. `wk build`
applies each to the workspace's checkout before every build that reads what it touches, and a plain build (jsc-release,
gtk-debug, mac-release) applies none and changes nothing in the checkout (a patch of Tools/yocto alone is an image's and
a cross build's, never a Mac's or a Linux build's: the person, 2026-12-08; a patch whose message says `For: pgo` on a
line of its own, CMake's PGO flags and run-benchmark's end of an instrumented browser, is a profile-guided preset's
builds' alone, each phase's and the collection between them: the person, 2026-12-28, "wk build should not require
changing the cwd", an agent in the person's own checkout, Zed's terminal in the container, builds there, and the
patches would be the person's uncommitted changes), in the task, fresh:
every path a patch touches (`git apply --numstat`) is first put back as HEAD has it (checked out from HEAD, or removed where HEAD lacks it, a file the patch
adds), so the working tree differs from HEAD only by the patches whatever an earlier build, an older revision of a
patch or `wk ab`'s forced checkout left (2026-12-06: tolken's aa chain, STATUS.md); one that does not apply ends the
build NOT BUILT naming it. `wk-built` records the patches by
name and sha256, and the products guard counts them as part of what was built. `tests/test_build.py` checks every
patch against WebKit at the commit it was made for. Each patch is sent upstream by the person (an N item names it) and
deleted here when it lands. N21's harness stays as it is for now (a later patch). A patch that changes what an upstream commit introduced
names it on a line of its own at the end of its message, `Since: <sha> (<that commit's subject, date>)` (the body, which
`git apply` ignores): in a checkout whose HEAD does not contain the commit (`git merge-base --is-ancestor`) the patch is
skipped and `wk-built` records it as `<name>:skipped`; where HEAD has it, it must apply or be applied as above. A patch
with no Since line applies everywhere. (2026-12-06: so a `webkitglib/2.46` workspace, before CMake PGO and the Pi 5
target, builds.)

Where things are: `lib/wk/` (Python, standard library only), `ansible/` (provisioning), `tests/` (unittest),
`machines/*.conf` (the fleet). `./wk selftest` runs the tests; `./wk selftest <pattern>` runs some.

## Where things stand

- The code is unit-tested (823 tests after C6 removed the 26 that only pinned text) and about 99% of `lib/wk` executes under the suite.
- **alce (the controller) has been down since 2026-11-29 23:26 UTC**, so nothing written since then has run on a
  real machine: `wk key login`, the tailnet's host keys, the unbounded controller, and the deletion round.
- `rewrite` is ahead of `origin/rewrite` and unpushed. A server fetches wk's commit from GitHub, so **no setup can
  run until it is pushed** (N1).
- moose (Linux) was installed from nothing and checked on 2026-11-28/29. tolken (Mac) is set up but not
  reinstalled: it still runs the GUI Tailscale app, so it has no Tailscale SSH and publishes no host keys.
- buildbox4 (shared) was set up and checked on 2026-11-29; its tunnel is down while alce is.

## Needs the person

These block the tracks named. Nothing in this file works around them.

- [x] **N1. Push `rewrite`.** The person said on 2026-11-30 that an agent may always push to wk-tools: push after
      every commit (never a force-push).
- [x] **N2. alce is back** (2026-11-30 10:17 UTC). It has 2 GB, not 1 GB, and memory was not the cause: the host's
      network card hung (STATUS.md, "The host's network card hung"). Track G fixes the host.
- [x] **N3. On alce, once:** `cd ~/wk/tools && git pull --ff-only`,
      `rm -f ~/.config/systemd/user/wk-controller.slice && systemctl --user daemon-reload`, then
      `wk machine setup alce`. Blocks L, M, S, E.
- [ ] **N4. (Not blocking until about 2026-12-16.)** The injector still holds a login whose refresh token ends on
      2026-12-19 (`wk doctor` on alce, 2026-11-30), so Claude works now. **`wk key login` on alce** (a browser sign-in with the account kept for the injector). Blocks every
      step that starts Claude.
- [x] **N5. tolken, by hand, once** (erased 2026-12-01; the list is Track M's M-P, and is all a person does on the
      Mac): Setup Assistant, automatic login, the join line, and the `.xip` on alce. Blocks track M.
- [x] **N6. (Gone 2026-12-01.)** Xcode's first launch is the setup's, as root: a Mac server's user has sudo with no
      password, as a Linux server's has (A1).
- [x] **N7. `wk key set bugzilla-password` on alce.** Done by the person 2026-12-01; Bugzilla accepts the login from alce, from a person's session on moose and from ante (STATUS.md). Agents are given no login. Left for the person: one real `git-webkit pr` (E4, E6).
- [ ] **N8. pi:** give the LiteLLM endpoint's URL (it becomes `litellm_url=` in `machines/alce.conf`) and
      `wk key set litellm-key` on alce. Blocks C9's live half and E5.
- [x] **N9. Decided** (2026-11-30): the Igalia hosts live in conf files in this repository, as machines of a
      `remote` kind. That is item C15.
- [x] **N10. Decided (the person, 2026-12-04: "decision 1 looks good"):** C12 goes ahead. The controller's record
      holds each workspace's server and its path (`<wk home>/ws/<name>`), and a workspace's name is defined as its
      path's last part, so the two cannot disagree; commands keep taking the short name, unique across the fleet.
- [x] **N11. Decided (K5): how run-benchmark's success screenshot is taken.** (2026-12-03, the person: (a), grant
      Screen Recording once at tolken's screen. tccd attributes a task's capture to pueued
      (`~/wk/cache/pueue-<version>/pueued`; over ssh to tailscaled), so the grant is pueued's, once for each pueue pin;
      `wk doctor`'s `screen capture` row reads it by a one-shot task, `wk bench` refuses a browser suite without it,
      and `wk machine install`'s step 7 and M-P's step 6 are the person's line. STATUS.md.) Since WebKit bug 292793 (2025-05) every
      successful run-benchmark run on a Mac takes a `screencapture` into its diagnose directory, and with
      `--diagnose-directory ''` (which wk passes so that no Screen Recording consent panel sits over the browser,
      Track Q) it crashes after the first iteration (`os.path.join(None, ...)`, `webserver_benchmark_runner.py`, still
      so at WebKit's tip of 2026-12-03). Either (a) at tolken's screen, give pueued Screen Recording (System Settings,
      Privacy & Security), and wk passes `--diagnose-directory <run>/diagnose`, upstream's own way, keeping each run's
      screenshot; or (b) fix it upstream: skip the success screenshot when no diagnose directory was given (`if
      self._diagnose_dir and not any(...)`, in both runners), a WebKit change that is the person's to send.

- [x] **N12. buildbox4's home is shared (STATUS.md, 2026-12-04).** (Done 2026-12-04: the stray files removed on
      buildbox4, buildbox3's units stopped with the person's go-ahead, and wk's units given `ConditionHost=`, S8.) Another machine mounting
      `/home/igalia/jmichaud` runs `wk-pueued` from it and holds wk's pueue socket; a task it ran wrote a BoltDB and
      vfs into the container storage, and podman on buildbox4 lists nothing since. (1) Undo it on buildbox4:
      `cd ~/.local/share/containers/storage && rm -r libpod/bolt_state.db vfs vfs-containers vfs-images vfs-layers`.
      (2) Decide whether wk's home on a shared machine moves off the shared home, or the other machine's user manager
      is stopped. Blocks S6's use, B4b and S7.
- [x] **N13. Authorise the controller's key on bbox-12-arm64** (devbox-arm64-2). Blocks S7. (2026-12-04: ante's key
      is authorised there, alce's `ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIB/K6IY7JuUtJutsMmSA0dGj9mMAnSSEf0Sb0vQWc6bK wk
      alce` is not: STATUS.md.)
- [x] **N14. Answer AB-STATUS.md's open questions** (Q1 to Q9 answered 2026-12-04 evening: "This looks good", the
      boards, exclusive use, PGO worked, Wi-Fi; Q10 to Q13 at 22:30: full LTO and otherwise upstream's defaults,
      images as `wk build <ws> <image preset>` with Yocto rpi5 first, the old boot drivers ported (they never needed
      a smart plug), run-benchmark on the builder with upstream's driver adapted as the internal iPhone setup is;
      all recorded there). Nothing open.
- [ ] **N15. (Optional, blocks nothing.) Send upstream the MiniBrowser driver's PGO hook**:
      `pgo_profile_output_directories` on `OSXMiniDriver`
      (`Tools/Scripts/webkitpy/benchmark_runner/browser_driver/osx_minibrowser_driver.py`), as `osx_safari_driver.py`
      has it, so `collect-pgo-profiles --browser minibrowser` works for everyone. wk's collection reads the profile
      directory itself (K20), so nothing of wk's waits on it.
- [ ] **N17. At tolken's screen: open the lid and type `wk machine setup tolken` once, answering its two panels**
      (the person, 2026-12-05 evening: "Setup should get these dialogs out of the way, benchmarking should be
      completely automated"). The setup is where macOS's two consents for pueued are asked (Screen & System Audio
      Recording for run-benchmark's screenshots, Accessibility for dismissing notifications: the bench role's
      screen.yml and accessibility.yml), and since 2026-12-05 it waits for each answer (wk_consent_wait, 600 s) and
      fails naming what to do where nobody answered, instead of leaving the panels up and ending ok (the setups of
      2026-12-05 did, and every benchmark after them stopped on the `panels` guard). The two panels from the 14:20
      setup are still up. No non-interactive grant exists on this Mac (SIP on, no MDM, the TCC databases unreadable
      over ssh even as root; tccutil only resets), so the one answer per machine is a person's; after it nothing on
      tolken asks again until the pueue pin changes (K22 for keeping it across pins). Then the Mac chain: K13's 5.2
      to 5.5, K5, K12's checks, K20's `wk build k20mac mac-release-pgo` (phase 1 built, incremental).
- [x] **K22. The Mac's consents survive a pueue pin, and the screen consent goes** (2026-12-05 evening, designed; in
      code, 2026-12-06; live: the next setup of tolken after the A/B. The pueue role signs a copy of the pin's pueued
      at one path, `~/wk/pueue/pueued`, with wk's own identity, and wk's harness skips run-benchmark's screenshot for
      the collection and every browser leg; the screen consent stays, since the panels guard's window images need it.
      STATUS.md, K22). TCC keys a grant on the binary's designated requirement, and the pinned pueued is ad-hoc, linker-signed
      (tolken: `cdhash H"..."`), so each new pin is a new consent. The setup can sign pueued with a code-signing
      identity of wk's own, made without anyone (tolken, 2026-12-05: an openssl self-signed certificate with the
      codeSigning EKU, imported into a keychain of its own, signs a copy of pueued at once, untrusted as it is;
      the requirement becomes `identifier pueued and certificate leaf = H"..."`, the same for every pin), trusted
      for code signing in the System keychain with the passwordless sudo tolken has, and reboot the agent; then one
      answer per machine, ever. Unverified until a person answers once for the signed binary: whether TCC honours the
      requirement (the trust step is there to make it sure). And the screen consent can go altogether: run-benchmark
      screenshots a run into its diagnose directory, which is the one thing that wants it, and wk's harness
      (pgo_run_benchmark.py, the person's "patch for minibrowser") can skip the screenshot as the previous tree's did,
      for `wk bench`'s legs too (one code path); wk's own capture is already taken only where allowed. Your call on
      both; the Accessibility consent stays either way (nothing dismisses a notification without it).
      (2026-12-06, in code: the panels of 11:18 and 13:49 were raised on a dark display and nobody saw them; the
      asking task itself lights the display to 0.7 before it asks and sets it back to wk_display_brightness after the
      answer or the wait, where the grant is missing only; tests/test_provision_setup.py.)
- [x] **N19. Full LTO on Linux kept; the crash found and handled** (the person, 2026-12-05: "Keep full pgo,
      investigate"). The measured jsc crashed in `Vector<Script>::reserveCapacity`'s `crashIfBorrowed` on garbage
      in `mainCommandLine.m_scripts`: the caller kept `newCapacity` in x10 across `fastMalloc@plt`, which it may
      under preserve_most (upstream defines HAVE_PRESERVE_MOST under any LTO_MODE, and FastMalloc.h's entry points
      take it on arm64), and the first call through a lazily bound PLT runs glibc's resolver, which keeps the
      argument registers only. ThinLTO with the profile crashed the same way; `LD_BIND_NOW=1` ran the same binary.
      The profile is not the cause, it only moved a live value into x10; any clang LTO build of WebKit on arm64
      Linux with lazy binding carries the hazard (LLVM issue 105588 describes it, with `-Wl,-z,now` as the way out).
      Why upstream's PGO builds are fine (the person, 2026-12-05 evening: "The bug you are describing doesn't sound
      complete, since upstream builds with pgo just fine"): PRESERVE_MOST is empty but on aarch64 (Compiler.h), so
      Lauro's x86-64 builds never had it; HAVE_PRESERVE_MOST needs clang and an LTO_MODE, and build-webkit passes no
      LTO_MODE by default, so a PGO build without LTO has none either; and on Ubuntu GCC links with `-z now` by
      default where clang does not (the SDK container, 2026-12-05: a hello world's dynamic section, BIND_NOW from
      gcc, nothing from clang), as Yocto's default LDFLAGS do. It takes clang, LTO and arm64 Linux together, which
      is wk's measured build and nobody's release. wk's Linux measured build links with `-fuse-ld=lld -Wl,-z,now`
      (lib/wk/bench/pgo.py, LINK) and `-DLTO_MODE=full` again (LINUX_LTO); STATUS.md has the gdb record.
- [ ] **N20. Upstream: HAVE_PRESERVE_MOST under LTO on Linux needs eager binding** (2026-12-05, from N19): on arm64
      Linux a preserve_most callee reached through a lazily bound PLT loses x9-x15 to glibc's resolver on its first
      call, so an LTO build of WebKit there (WebKitCompilerFlags.cmake defines HAVE_PRESERVE_MOST for every
      LTO_MODE) needs `-z now` (or `-fno-plt`) in its linker flags, or HAVE_PRESERVE_MOST off; Darwin binds eagerly
      and never sees it. Yours to report or not; wk carries the flag itself either way.
- [ ] **N21. Upstream: OSXMiniDriver should name its PGO profile directories** (2026-12-05, from K20): run-benchmark's
      `--generate-pgo-profiles` clears and copies `pgo_profile_output_directories`, which only OSXSafariDriver names
      (`/private/tmp/WebKitPGO`), so `collect-pgo-profiles --browser minibrowser` raises NotImplementedError at its
      first leg; wk runs it through lib/wk/bench/pgo_run_benchmark.py, which sets the property (the previous tree's
      build/pgo-run-benchmark.py, "TODO: upstream the property onto OSXMiniDriver"). The person, 2026-12-05 evening:
      "You can keep a patch for minibrowser for now to fix profiling": the harness stays, nothing is sent; it says so
      and stands aside once the tree has it.
- [x] **N18. The one-line CMake PGO fix stays here: no upstream fix** (the person, 2026-12-05: "No upstream fix,
      upstream reported no issues, confirm"). Confirmed in the tree (e21d46645393): upstream's CMake PGO (94556bd2d2ae,
      2026-04-10) gives `PGO_COMPILE_OPTIONS` to every language of a library target (`WebKitMacros.cmake`,
      `target_compile_options`, twice), and nothing broke then because no Linux target had Swift sources: the Swift
      feature option came 2026-05-07 (644b00dcfcd5) and WTF's own Swift sources 2026-11-24 (4071afa32da3), on by
      default where a Swift 6.3 toolchain is found, as the SDK container's is. So upstream reported none, and the
      combination is eleven days old. wk's CMake PGO builds keep passing `-DENABLE_BACK_FORWARD_LIST_SWIFT=OFF
      -DENABLE_IPC_TESTING_SWIFT=OFF` (lib/wk/bench/pgo.py, SWIFT_OFF) in both builds alike; nothing is sent.
      (Superseded 2026-12-06: the Mac has no such way around, so the fix is wk's patch, N24, and SWIFT_OFF is deleted.)
- [ ] **N26. Upstream: a full-LTO Release of the Mac port does not link** (2026-12-06, tolken, c192da3a): `--lto-mode=full`
      ends WebKit.framework's link with "LTO codegen error: Linking globals named 'WKIdentityDocumentPresentmentError':
      symbol multiply defined!" (WKIdentityDocumentPresentmentError.mm is in two targets' Sources of WebKit.xcodeproj);
      thin, upstream's default, links. wk's Mac measured build is thin until it links (lib/wk/bench/pgo.py, MAC_LTO),
      against Q10's full. Yours to report or fix; then MAC_LTO goes back to full.
- [ ] **N16. The boards** (K21b): the Pi 5, 4 and 3 on the tailnet (Wi-Fi) with bench media of their own (an SSD, not
      a stick; the Pi 5's NVMe install never written), the official supplies and cooling, a display or dummy plug on
      each that runs the browser suites. No smart plug: boot selection never needed one. Blocks K21b's live steps. Q22 (AB-STATUS.md, 2026-12-06) lists
      what the plan assumes: the Pi 5 Active Cooler and 27 W supply, heatsinks on the 3B+ and 4, a 1080p60 plug each,
      UASP SSDs for the Pi 4 and 5, a rescue SD each. Confirmed by the person 2026-12-06 ("yes").
- [x] **N29. Answer AB-STATUS.md's Q33 to Q36** (answered 2026-12-07 evening: the Pi 5's NVMe system is its rescue and its
      USB SSD the medium; password ssh on the LAN, no tailnet; only image A/Bs; the EEPROM writes are wk's. Q37, the
      rescues' addresses, read from moose 2026-12-07 night: the old rescues by their tailnet names, the Pi 5 at
      192.168.1.45 as the person through sudo, `rpi5-rescue.conf`. What a person still owes the Pi 5: its USB SSD back
      on the bus, which it does not show.)
- [x] **N27. Answer AB-STATUS.md's Q26 to Q32** (asked and answered 2026-12-07; the answers under Questions there;
      the one-shot `tryboot` form decided by the agent after the person's doubt about the Pi 3).
- [x] **N28. Withdrawn 2026-12-07 evening** (the person: "I'm not flashing the pi"): the first install is wk's, from the
      rescue each board runs (K21b-22). Was: the first flash of each board with the A/B layout, once (after K21b-14's first image): the whole
      `.wic.xz` onto the medium from a reader with bmaptool, the two files onto p1, power on; the Pi 4 with nothing in
      its SD slot, the Pi 5's NVMe wiped. After it no medium is carried (K21b-15). Blocks K21b-14's live steps.
- [x] **N23. Answer AB-STATUS.md's Q23 and Q24** (answered 2026-12-06 evening: the WPE project's Buildroot, branch
      `wpe`; the Pi 4's boot path the agent's to decide: the SSD alone, partitions, tryboot.) (the Pi 4's boot path: the bench kernel staged on the rescue SD as
      the old tree did, or the EEPROM set USB-first by you once; which Buildroot: the WPE fork's 2020.02 `wpe` branch
      or upstream buildroot.org's 2026.02 with Igalia's packages and an external tree of ours). Q14 to Q22 were
      answered 2026-12-06 (AB-STATUS.md, Questions). Blocks the Pi 4's and the Buildroot images; nothing else.
- [ ] **N22. (Optional, blocks nothing.) The `Tools/yocto` image-extras fragments upstream** (tailscale and the bench
      settings; the profile runtime needs none, 2026-12-07), once the first image proves them: upstream's own shape
      (`image_extras/*.conf`). Until then they are files in the workspace's tree.
- [ ] **N24. Upstream: CMake's PGO flags to the C-family languages only** (2026-12-06; wk's
      `patches/0001-cmake-pgo-flags-to-c-family-languages-only.patch`, against c192da3a). The first live
      jsc-release-pgo on tolken failed in "Building Swift Module 'wtf' with 5 sources": `swiftc-wrapper.py ... error:
      unknown argument: '-fprofile-generate'`. OptionsCocoa.cmake:223 sets SWIFT_REQUIRED ON whatever the options say,
      WTF then builds its Swift sources, and WebKitMacros.cmake gives PGO_COMPILE_OPTIONS to every language of a
      target (N18), so on the Cocoa CMake port upstream's PGO cannot build at all. The patch makes the two
      `target_compile_options` a generator expression, `$<$<COMPILE_LANGUAGE:C,CXX,OBJC,OBJCXX>:...>`; with it wk's
      SWIFT_OFF is gone on Linux too. Yours to send (a bug and the patch); delete the file here when it lands.
- [ ] **N25. Upstream (webkit-container-sdk): the SDK image lacks gpg-agent** (2026-12-06). The first image build on
      moose (`wk build img image-rpi5-64`) failed in cross-toolchain-helper's `repo init`: the repo launcher imports
      its signing keys with gpg, "gpg: error running '/usr/bin/gpg-agent': probably not installed", then
      "cross-toolchain-helper ERROR: Error initializing repo". The 2.55-v6-e170d4c image has gpg 2.4.8 and no
      gpg-agent (Ubuntu's 2.4.8-4ubuntu3.1 is a candidate). Until the image has it, every command wk runs in a
      container checks for it first and installs it when missing (lib/wk/workspace/drivers.py, PACKAGED): wkdev-create
      takes no package list. Yours to
      report (a bug, or a PR adding gpg-agent to the image's packages); delete PACKAGES' entry when a pin has it.

## Track C: code, no machine needed

Do these while the machines are out of reach. Each is small. Order matters only where "Needs" says so.

- [x] **C1. Crash safety is checked for every mutating command.**
      Where: `tests/killpoints.py`, a new `tests/test_crash_safety.py`.
      Do: write one test that lists every command module in `lib/wk/cmd/` whose `COMMAND.readonly` is false, and
      fails unless each is in one of two dicts in that test file: `COVERED` (command -> the test that calls
      `converges` for it) or `EXEMPT` (command -> one sentence why killing it mid-way cannot leave a half-state,
      e.g. `enter`, `run`, `logins`, `serve`, `selftest` change no state of wk's). Add `converges` and
      `dry_run_is_the_plan` cases for the ones that are neither: `key set`, `machine install` (Mac and Linux
      paths), `ai` (it writes `~/.claude.json`), `build --kill`. Make `converges` also assert the re-run's exit
      code is 0.
      Done when: adding a new non-readonly command without a case fails the suite.
- [x] **C2. The API's per-shared-machine socket is tested.**
      Where: `tests/test_api.py`, `lib/wk/api/server.py` `serve()`.
      Do: a test that calls `serve()` in a thread with a conf that has `gateway=`, connects to
      `<wk home>/run/api-<machine>.sock` in a temp dir, and asserts (a) `PUT /ws/x` reserves `x` for that machine
      without any `tailscale whois`, (b) the socket's mode is 0600 and its directory 0700. Split the loop out of
      `serve()` into a function that returns the servers if that is what makes it testable; change nothing else.
      Done when: the lines of `serve()` that make `UnixServer` run under the suite.
- [x] **C3. The relay closes what it opens, and its tunnel-down branch is tested.**
      Where: `lib/wk/creds/relay.py`, `tests/test_shared.py` `TestTheRelay`.
      Do: in `serve()`, close both sockets when `pump` returns (a `try/finally`). Add a test: relay pointed at a
      socket path that does not exist; a client connects and reads EOF; stderr names the tunnel. In the existing
      test, bind the relay's listener to port 0 and read the port back instead of bind-close-rebind (give
      `relay.main` the listener, or split `listen(port)` from `main`).
      Done when: `python3 -W error::ResourceWarning -m unittest tests.test_shared` passes.
- [x] **C4. No warnings in the suite.**
      Where: `tests/test_trust.py:32` (files opened and never closed), `tests/test_shared.py` (the API's request
      line on stderr; redirect it as `tests/test_api.py` does).
      Do: fix both; then make `wk selftest` (`lib/wk/cmd/selftest.py`) pass `-W error` to python.
      Needs: C3. Done when: `./wk selftest` prints no warning and passes.
- [x] **C5. The fake injector answer is the real one.**
      Where: `tests/test_creds_hooks.py:18`, `tests/test_end_to_end.py:29`, `tests/world.py` (three hand-written
      `(200, b"wk injector\n...")`).
      Do: the real injector answers a plain request `400` with `wk injector: a forward proxy, CONNECT only` and its
      state on the next line (`lib/wk/creds/injector.py`, `Connection.proxy`). Add one test in
      `tests/test_creds_injector.py` (class `Loopback`) that sends a plain GET to the running injector and feeds
      the status and body to `wk.creds.hooks.holds`, asserting `(True, "it holds the claude.ai login...")`. Put
      the answer in one helper in `tests/credsworld.py` built from `injector.BANNER`, and use it in the three
      places.
      Done when: grep finds no other literal `wk injector\n` in `tests/`.
- [x] **C6. Tests that only pin text are removed.**
      Where and what to delete (they assert a file contains a string and run nothing):
      `tests/test_provision_check.py` the tests from `test_the_steps_are_these_in_this_order` to the end of the
      class that only call `playbook()` and `assertIn`/`count`; `tests/test_provision_setup.py`
      `TestWksShare`, `TestAStepOnlyAPersonCanTake`, `TestAWorkstationNeverSleeps`,
      `test_the_controllers_units_are_in_no_slice`; `tests/test_trust.py` `TestTheDesignSaysIt`,
      `TestTheCheckProvesIt`, `TestNoClaudeLoginRestsOnAServer`; `tests/test_key_login.py`
      `TestTheLoginPlaybook`'s `assertIn` tests; `tests/test_agent_hooks.py` the CLAUDE.md phrase test.
      Keep (they are lints of a real rule, or run Ansible): `no_log` on tasks that carry a secret, "no handlers",
      registered names not shadowing inventory variables, `test_no_playbook_reads_a_github_or_bugzilla_login...`,
      `test_env_sh_...`, and every `test_live_*`.
      Done when: the suite passes and no deleted test's behaviour was the only proof of something `wk machine
      check` does not also prove. If unsure about one test, keep it.
- [x] **C7. `site.yml` is a play per group, not one play of `when:`s.**
      Where: `ansible/site.yml`.
      Do: one play for `hosts: linux:mac` (roles `wk`, `pueue`, `mirror`, `agents`, `credentials`), one for
      `hosts: linux` (`sdk`), one for `hosts: mac` (`xcode`), one for `hosts: controller`, one for
      `hosts: workstation`, one for hosts with a gateway. Keep each role's tag equal to its name (`--stage` uses
      it), keep the order the roles run in today for a single host, and keep the final `wk gc --yes`. Remove the
      `when: "'linux' in group_names ..."` lines this makes redundant. Change no role.
      Done when: syntax check passes; `ansible-playbook -i ansible/inventory.py --list-tasks --limit <each kind of
      host>` lists the same tasks in the same order as before the change (save the before-output first and diff).
- [x] **C8. The controller's units restart the ordinary way.**
      Where: `ansible/roles/controller/tasks/main.yml` (the block that compares `ActiveEnterTimestamp` with file
      mtimes), `ansible/roles/controller/templates/wk-api.service.j2` (the commit in `Description`).
      Do: register the template and copy tasks and restart a unit `when: <that task> is changed`, as the `pueue`
      and `gateway` roles already do. `wk-api` runs from the checkout, so also restart it when the `wk_commit`
      written to a small marker file changes. Remove the timestamp comparison and the commit from `Description`.
      Done when: syntax check passes; M/L items later confirm a second setup reports `changed=0`.
- [x] **C9. pi is set up by wk, on every server.** The person asked for this.
      Where: `ansible/roles/agents/tasks/main.yml`, `ansible/group_vars/all.json`, `lib/wk/agent/hooks.py`,
      `ansible/check.yml`.
      Do: a server gets no package from a package manager, so node is a pinned download like pueue: add
      `wk_node_version` and per-platform sha256 of nodejs.org's official tarball to `all.json` (Linux arm64, Linux
      x64, macOS arm64), unpack it under `<wk home>/cache/node-<version>/`, and install pi with that node's
      `npm` into `cache/agents/pi` as today. `wk ai pi` starts pi with that node first on `PATH`
      (`lib/wk/agent/session.py`, `pi()` returns the extra environment). Pin it in `lib/wk/agent/hooks.py`
      `pins()` so `wk gc` keeps it. Remove the "install node >= ... and npm" messages and the `node` doctor row's
      package-manager remedy: the remedy is `wk machine setup`. `models.json` is delivered when `litellm_url` is
      set (it already is); when it is not set, `wk doctor` must not call the server's `credentials` row MISSING
      for lacking `~/.pi/agent/models.json` (`lib/wk/creds/hooks.py` `delivered`: require that file only when
      the controller's conf has `litellm_url`). Add one step to `ansible/check.yml` after Claude's:
      `wk ai pi <ws> -- -p "Reply with exactly: OK"`, run only when `wk_litellm_url` is defined.
      Done when: unit tests cover the session's `PATH`, the pin and the doctor rows; live half is E5 (needs N8).
- [x] **C10. Small dead things in Ansible.** One commit.
      `ansible/roles/credentials/defaults/main.yml` `wk_delivered` and the "Name what the controller lacks" task
      (it names logins no server is given any more); `env.sh` written `0600` with `no_log` though it holds no
      secret (make it `0644`, drop `no_log` and `diff: false`, and update `lib/wk/creds/hooks.py` `delivered`,
      `ansible/check.yml` if it tests the mode, and the tests); `wk_install_user`'s environment fallback and the
      `wk_install_name` alias in `ansible/install.yml` (use `wk_user` and `inventory_hostname`); the stale
      comments in `ansible/roles/pueue/templates/wk.slice.j2:1` ("sdk role"), `ansible/site.yml:5` ("Nothing here
      needs root"), `machines/alce.conf:1` ("rotates"); `backup: true` in `ansible/roles/agents/tasks/main.yml`
      (it leaves timestamped copies in `~/.claude`, against "Nothing accumulates").
      Done when: syntax checks and the suite pass.
- [x] **C11. One of each small duplicate.** One commit.
      `lib/wk/workspace/__init__.py` `injector_port` and `lib/wk/creds/agent.py` `port` (keep `agent.port`,
      returning an int); the `key value` line parser in `lib/wk/workspace/drivers.py` `limits` and
      `lib/wk/tasks/sizing.py` `parse` (one function in `sizing`, used by both); `ansible/roles/credentials/tasks/
      names.yml` imported from five places to learn which secrets exist (replace each use with
      `(wk_store ~ '/<name>') is file`, evaluated on the controller, and delete `names.yml` and `wk key ls`'s use
      there); `secrets/` made by both the `wk` and `credentials` roles (keep the `wk` role's); `~/.ssh` made in
      three roles (keep one per play).
      Done when: the suite and syntax checks pass and `git grep` finds one of each.
- [ ] **C12. (N10 decided 2026-12-04: the record holds the server and the path; the name is the path's last part.) The controller's record holds a workspace's path, and nothing runs a wk
      command on another machine.** Today `wk zed` sshes to the server only to read `$HOME`, and that is the one
      use of the remote `Machine` (`lib/wk/core/machine.py` `Ssh`) outside provisioning's ssh options. If the
      person agrees: `PUT /ws/<name>` stores `"<server> <checkout path>"`, `GET /ws` returns both, `wk zed` and
      `wk ls` read it; then delete `Ssh`, `Fleet.connect`, `inv.machine(name)` for other machines, the `conf`
      parameter of every `hooks.py` function that only ever receives this machine, and `Unreachable`. This is
      the largest item here: do it last, in its own branch, and stop at the first surprise.
- [x] **C13. `wk new` in flight is found by a lock, not by `pgrep`.**
      Where: `lib/wk/workspace/lifecycle.py` `state()` (it greps the process table for `wk new <name>`).
      Do: `wk new` holds `flock` on `<ws>/.making` for as long as it runs (`flock -n <file> wk ...` re-exec, or
      Python's `fcntl.flock` on a file it keeps open in `cmd/new.py`); `state()` says `creating` when a
      non-blocking lock attempt on that file fails. Remove the `pgrep` call, its barrier and the tests' `pgrep`
      scripts. A lock held through the `Machine` seam must be testable against the fake: add the smallest method
      that does it and cover it in `tests/test_fakes.py` and `tests/test_machine.py`.
      Done when: two `wk new x` at once: one makes it, the other says one is making it; killed, the next
      `wk new x` remakes it (the lock died with the process).
- [x] **C14. DESIGN.md says only what is true.** One commit, after the items above.
      "Every mutating command is crash-only" (true after C1); "In unit tests every real machine tool is
      unreachable" (git, openssl, sh and ansible run for real: say which are real and why); the installed
      packages list under "Installing a Linux server" (make it equal `wk_install_packages` in
      `ansible/group_vars/all.json`, or remove from that list what nothing uses: check `unzip`, `xz-utils`,
      `dbus-user-session` each against the roles before removing); the roles list (pi's node); "Workstation holds
      no credential" (it holds an ssh key for the shared machine: say so in Vocabulary).

- [x] **C15. A `remote` machine: one wk only names.** The person decided this (N9).
      Where: `lib/wk/core/conf.py` (`KINDS`, `THE`), `lib/wk/provision/ansible.py` (`inventory`),
      `ansible/roles/workstation/templates/ssh_config.j2`, `machines/`, DESIGN.md (Vocabulary, Provisioning).
      Do: add the kind `remote`: a machine somebody else runs that the person reaches by ssh and wk never
      provisions, installs, checks or runs a command on. Its conf: `kind=remote`, `user=`, optional `host=` (ssh's
      `HostName`, when it is not the file's name) and optional `gateway=` (ssh's `ProxyJump`). It holds no
      workspace, is no Ansible host (it is in no inventory group; give the inventory one new variable listing
      the remote machines, as `wk_users` and `wk_gateways` are given), and `wk machine setup|install|check` of
      one is refused saying what it is. The workstation's ssh config gets a `Host` block per remote machine from
      that variable. Add `machines/devbox-arm64-2.conf` and `machines/devbox-armhf-2.conf` with exactly what the
      template hardcodes today, and delete the hardcoded blocks. No new command, option or role.
      Done when: the rendered ssh config for ante is byte-identical to today's for those two hosts (a live test
      that renders the template with a real Ansible, as `tests/test_known_hosts.py` does), and the template
      names no machine.

## Track G: the host under alce, and the tailnet's routes

The box alce runs on is a Proxmox host, tailnet node `fbi-surveillance-gateway` (a ThinkCentre M720q; alce is VM
104, nextcloud and immich are containers 100 and 103). On 2026-11-29 its onboard Intel NIC (`e1000e`, `eno1`) hung
for 11 hours (STATUS.md). It is not a wk machine: nothing here goes into wk's code or playbooks. Every change on
it is typed by hand over ssh, one at a time, and recorded in STATUS.md with the command and what it printed.
The host has no out-of-band access: **never restart its networking, never `ifdown`, never reboot it, never
`tailscale down`**; a mistake needs a person at the box.

- [x] **G1. The NIC's segmentation offloads are off, now and after a reboot.** On the host: record
      `ethtool -k eno1 | grep -E 'segmentation|scatter'` before; `ethtool -K eno1 tso off gso off`; confirm ssh
      still answers and `dmesg | tail` shows no new hang; then add `post-up /sbin/ethtool -K eno1 tso off gso off`
      under `iface eno1` in `/etc/network/interfaces` (keep a copy of the file beside it first), and check the
      file parses with `ifreload -a --syntax-check` (ifupdown2) without applying it.
      Done when: `ethtool -k eno1` shows both off, and the file holds the line.
- [x] **G2. nextcloud and immich run again.** `pct start 100`, `pct start 103`; each answers on the tailnet.
      Their `onboot: 0` is left as it is: report it to the person, who decides whether they start with the host.
- [x] **G3. The record.** STATUS.md's section on the hang gains what G1 and G2 printed.
- [x] **G4. Every machine reaches every other directly.** On each of alce, moose, tolken, ante and the host:
      `tailscale version`, `tailscale netcheck`, and `tailscale ping -c 3 <each other machine>`. A pair that
      answers "via DERP" after three pings is relayed: find why (UDP blocked, a NAT that maps ports per
      destination, `--netfilter-mode`, a firewall) from `netcheck` and `tailscale status --json`'s `CurAddr` and
      `Relay`. Make a table in STATUS.md: pair, direct or relayed, latency, why.
- [x] **G5. Each machine's Tailscale settings are what DESIGN.md says.** `tailscale debug prefs` (read-only) on
      each: alce has `RouteAll` (accept-routes) on, as the BMCs need; no machine uses an exit node; every server
      and alce have `RunSSH`; MagicDNS resolves each machine's name on each. Fix a wrong one with `tailscale set
      --<flag>` alone (it changes one setting and keeps the rest; never `tailscale up` with flags, which resets
      the others). Whatever needs the tailnet's admin console or a router (a port forward for UDP 41641, the
      policy file) goes to the person as a list, not done.
- [ ] **G7. For the person (from G1 to G5, 2026-11-30; STATUS.md has the detail):** a reboot of the host with
      somebody at the box, to prove the `post-up` line runs when `eno1` comes up as the bridge's port; whether
      containers 100 and 103 start with the host (`onboot: 0` today); the host's Tailscale auto-update, which
      restarts tailscaled on a box with no way in but the network; the host's `/etc/hosts`, which gives its own
      name 192.168.1.60 where its address is 192.168.4.60; nextcloud's `systemctl is-system-running` says
      `degraded`.
- [ ] **G6. For the person, not done by an agent:** the host has no watchdog for a hung NIC and no out-of-band
      access; alce, which holds every credential, shares one consumer NIC with everything else on the box.

**Notes on the ticked items above** (2026-11-30), for whoever reads them later:
- C1: `dry_run_is_the_plan` does not hold for a Linux `machine install`, by design: under `--dry-run` the playbook
  runs in Ansible's check mode, as a read. The exemptions are in `tests/test_crash_safety.py` `EXEMPT`.
- C7: `site.yml` is 11 plays, not 6, because the roles' order interleaves the kinds and was kept exactly
  (`--list-tasks` identical before and after, with and without each `--tags`). An `ansible-playbook` typed by
  hand with no `--limit` now stops when every host of one play fails; `wk machine setup` always limits to one.
- C8: the API restarts when `<wk home>/api-commit`, a marker holding wk's commit, changes. Proven in a scratch
  playbook, not against systemd: L1 and its second run (`changed=0`) are the proof.
- C11: `~/.ssh` is still made in three places, one per play that needs it; removing one would need a new
  condition. Left.

## Track W: the workstation (ante), live

Asked for by the person on 2026-11-30 and done that day; STATUS.md has each record.

- [x] **W1.** `wk machine setup ante` from the repo: Zed and its saved settings and keymap, the git settings, the ssh
      config with the `remote` machines, no sleep. Second run `changed=0`.
- [x] **W2.** ante with moose, typed on ante: `wk new` over ssh, `wk ls`, `wk zed` (dry run), `wk ai claude` and
      `wk ai pi` on moose, `wk logins`, `wk rm`; `wk machine save ante` unchanged.
- [x] **W3.** Nextcloud's client (`nextcloud-desktop`), samply (pinned, `~/wk/bin/samply`) and the saved GNOME
      settings (`dconf load`, as the person, over their session's bus; `wk machine save` fetches them back).
- [x] **W4.** `claude` on ante through the injector: the pinned Claude Code, the CA, the placeholder and a launcher
      at `~/wk/bin/claude`; `claude -p` answers; nothing at rest.
- [ ] **W5. (Settings saved and committed 2026-11-30, a25a227b; left: Nextcloud's sign-in, a real Zed window, an
      interactive `claude`.) For the person:** the saved GNOME settings came from an Ubuntu machine and name a wallpaper, a theme,
      extensions and favourites ante's Debian lacks (STATUS.md lists them). Set the desktop right on ante, then on
      alce `wk machine save ante`, commit and push: ante's become the saved settings. Sign in to Nextcloud in its
      client. Open `wk zed <ws>` once in the desktop session, and an interactive `claude` once.
- [x] **W6.** `wk machine check moose --from ante` passes with its new step, `claude on the workstation answers
      through the injector`.
- [x] **W8.** Remote Control is on in every Claude session (`remoteControlAtStartup`, in a server's settings and in
      the file the workstation's launcher gives Claude), and connects through the injector on moose, buildbox4 and
      ante (STATUS.md). Left to the person: see a session in claude.ai.
- [x] **W7. (Code done 2026-11-30, cdfdf5ad: `wk gc` runs on a workstation and keeps samply and Claude Code; the
      person decided "wk gc should cover everything".)** Live: after `wk machine setup ante`, `samply --version` and
      `claude --version` still answer on ante and `wk gc` there prints `nothing to reclaim`.

## Track H: the shell's startup files

Asked for by the person on 2026-11-30: "Update the bash profile everywhere (for zsh too) to be optimal and good and
automated (symlink for updates)". Code done (496428fc): `ansible/roles/wk/files/shell/profile` and `rc`, ported from
the previous tree's `shell/bashrc`, and `~/.profile`, `~/.bash_profile`, `~/.zprofile`, `~/.bashrc`, `~/.zshrc` on
every machine are links to them. Each machine's own files of before are in `~/dotfiles-before-2026-11-30` there.

- [x] **H1.** alce and buildbox4: set up, links in place, a login shell finds `wk`, `wk doctor` all ok, a plain
      `ssh host true` and `scp` silent, buildbox4's stale `tools/shell/bashrc` error gone.
- [x] **H2.** moose and ante: the same, plus `wk enter <ws> -- git status` and an interactive `wk enter <ws>` in the
      container on moose, and `wk machine check moose --from ante`.
- [ ] **H3.** tolken (after its build measurements): copy its five files aside first; its `.zshrc` and `.zprofile`
      hold the person's own lines (nvm among them), which go; the profile puts Homebrew's bin on `PATH` but runs no
      `brew shellenv`.
- [ ] **H4. For the person:** open Zed's remote terminal on moose and a new terminal on ante: the prompt, history
      and keys are the previous tree's; say what is missing from the files of before.

## Track B: build speed

Asked for by the person on 2026-11-30. The Mac findings are in STATUS.md ("A faster JSC build on a Mac"); the
injected CMake file is `lib/wk/webkit/webkit-fast-build.cmake`. Every number goes into STATUS.md with the machine,
the commit of WebKit, and whether the cache was cold or warm; a change that is not measured faster is not made.
Each change is a line in DESIGN.md's table of departures, with its measurement as the reason.

- [x] **B1. A Mac's jsc presets build with CMake and Ninja, with the injected file,** as measured (65-81 s to
      48-52 s cold, 14-16 s warm ccache): `wk build`, `wk run` and `wk test` of `jsc-debug` and `jsc-release` on a
      Mac, proven on tolken with a stress test.
- [ ] **B1a. (Superseded 2026-12-01 by A2: the setup installs them, pinned.) A Mac server has cmake, ninja and ccache.** B1's build needs them and no role installs or asserts them
      (on tolken they are CMake.app's link in `/usr/local/bin` and Homebrew's). In the `xcode` role or a task file
      beside it: assert each is on the login's `PATH` and name `brew install cmake ninja ccache` when one is not, as
      the wk role asserts python3 and git; add them to the Mac's join line (`lib/wk/provision/join.py`), which
      already installs Homebrew; a `wk doctor` row for each on a Mac. Needs N5 to prove from a fresh Mac.
- [x] **B1b. (Decided by the person 2026-12-04: "Add a new preset with debug info so we can easily do both": `jsc-release`
      stays upstream's `--release`, and B1d adds a second preset with `-g`.) For the person to decide:** a Mac's `jsc-release` is now upstream's `--release` with no `-g` (the old
      Xcode Release had debug info, and Linux's release keeps `-O3 -g`). Say whether it should carry `-g`; measure
      its cost before adding it.
- [ ] **B1d. A release preset with debug info** (the person, 2026-12-04, B1b): a second jsc release preset that is
      `jsc-release` plus `-g`, on every kind of server, so a profile with source lines and an upstream-identical
      release are both one `wk build` away. Its name, and whether a port's release gets the same twin, are part of the
      item; measure its build time and size against `jsc-release`.
- [x] **B1c.** Spotlight indexed a workspace's build directory on tolken during builds. Answered by the person:
      Spotlight goes off on a Mac server at its install (M0). Whatever the deep dive of 2026-11-30 measured for a
      marker file is recorded in STATUS.md and not put into wk.
- [x] **B2. Measure `wk build <ws> jsc-debug` and `jsc-release` on moose, cold and warm,** and where the time goes
      (configure, the LLInt chain, the longest compiles, the link, ccache's hit rate); then the same build typed
      directly on ante. Find out from the open tree and the SDK what sccache and remote caches EWS or the SDK offer.
- [x] **B3. Make the Linux jsc presets faster by what B2 measured** (STATUS.md, "JSC build times on moose").
      Done in code 2026-11-30: the injected file on Linux's jsc presets, and wk's inert `CCACHE_BASEDIR` removed.
      Left: confirm on moose through a plain `wk build` (expect cold `jsc-debug` about 188 s, `jsc-release` about
      392 s, a warm clean rebuild about 60 s) and tick.
- [x] **B3a. (Adopted 2026-12-01: `CCACHE_DEPEND` alone, 189 s to 175 s three times each; `CCACHE_PCH_EXTSUM` does nothing.)** `CCACHE_DEPEND=true CCACHE_PCH_EXTSUM=true` (what upstream's launcher sets on a Mac and not on Linux)
      measured 188 s to 179 s on one cold debug run. Repeat it three times each way on moose; add both to the Linux
      line only if the gain holds, as a row in the departures.
- [x] **B3b. (Measured 2026-12-01: 64, 76, 80 and 82 jobs are within the noise of each other; nothing changed.) Job count was not varied** (the measuring agent's commands were refused). moose is memory-bound at 76
      jobs by a hair while a JSC build peaked at 24 GB (debug) and 32 GB (release) of 125 GB: the JSC-only figure of
      1536 MB a job is generous. Measure cold `jsc-debug` at 76, 80 and 82 jobs by hand in `wk enter`; lower the
      figure only with the peak memory of each run beside it.
- [x] **B4. The Igalia bots' remote ccache**, measured on buildbox4 (STATUS.md): the store holds port builds (WPE)
      and nothing for JSCOnly, so the jsc presets cannot gain from it. On the bots' WPE line JavaScriptCore went
      from 690 s to 130 s, 561 of 561 hits.
- [x] **B8. (Done 2026-12-01 but the governor, which needs root, and samply; STATUS.md has the record and three decisions for the person: adaptive unified sources on Linux's jsc presets, `-g` against `-gline-tables-only` in release, the included file's new part on a Mac.) Deep dive: make moose's builds as fast as possible.** Asked for by the person on 2026-11-30. The
      baseline and the first fix are in STATUS.md ("JSC build times on moose": cold `jsc-debug` 267 s to 194 s with
      the injected file, `jsc-release` 461 s to 392 s; a warm clean rebuild 60 s; CPU busy only 38% and 34%). The
      Mac's deep dive (STATUS.md, "A Mac's build speed") is the model: profile from `.ninja_log`, change one thing
      at a time, alternate runs, adopt only what measures faster, each as a row in DESIGN.md's departures. Work
      through, on moose, through `wk build` (a setup at this tree first: moose needs the v6 image):
      1. The idle cores: after the injected file JavaScriptCore's compiles still wait 36 s on WTF's and bmalloc's
         object-library targets, and the LLInt chain itself (about 160 s under load, serial) is the debug build's
         critical path. Find what in the chain can run earlier or in parallel from the injected file, as the first
         fix did; what cannot is an upstream patch for the person (B6).
      2. The release tail: `runtime/LiteralParser.cpp` is 200 s at `-O3 -g` and runs alone for the last 105 s. Try
         from wk's side only what does not change the product: nothing, most likely; measure whether taking it out
         of its unified bundle (an upstream option, if there is one) helps; report for upstream.
      3. Build `jsc` only, as the Mac now does (the person approved it there): how much of the 8,060 CPU-seconds
         and of the wall time the test programs cost on 80 cores, and what `wk test` then needs.
      4. B3a (`CCACHE_DEPEND`, `CCACHE_PCH_EXTSUM`: 188 s to 179 s on one run) and B3b (the job count: 76, 80, 82
         and Ninja's default; the 1536 MB figure against the 24 to 32 GB peak).
      5. The warm rebuild's 60 s: 20 s of configure and 28 s of serial offlineasm. Can configure be skipped when
         nothing changed (what does `build-webkit` rerun, and why), and does Ruby's YJIT or a newer Ruby in the
         image shorten offlineasm on aarch64?
      6. The governor: moose runs `ondemand`. Measure a cold build under `performance` (root: ask the person).
      7. `-g`'s cost in release (22% on the worst bundle) against `-gline-tables-only`, with what lldb and samply
         lose, as the Mac measured: the person decides, debug info matters to them.
      8. The incremental case an engineer lives in: one edited file was 23 s (debug) and 45 s (release): where does
         it go (the link, the unified bundle recompiled, split DWARF), and can it be shorter?
      Report cold, warm, no-op and one-edit times before and after for both presets, then `gtk-debug` once.
- [x] **B4a. (Decided by the person 2026-12-04: "Always use the shared compilation cache when possible"; then,
      the same day, after B4b's findings: "Abandon the shared compilation cache then." Nothing of it is built.) For the person to decide:** use the store for `wpe-release` and `gtk-release` on x86_64? It costs four
      of wk's departures there, each of which loses every hit: the build directory under `<ws>/build` (upstream's
      `WebKitBuild/<Port>/<Config>` in the checkout instead), debug info in release, `CCACHE_NOHASHDIR=true`, and
      `--no-fatal-warnings`. Debug info matters to the person, so the likely answer is no for release, or a
      separate preset that is upstream's exact line. Not measured: a whole port build, GTK, and whether ARM64 bots
      fill the store (moose).
- [x] **B4b. (Abandoned 2026-12-04 by the person: "Abandon the shared compilation cache then." Stopped earlier that day: buildbox4's podman broken by another machine's pueued sharing its home; what was read is in STATUS.md.) Always the shared cache, where the store can be reached** (B4a's decision). On a machine that reaches
      the Igalia store, every preset the store holds builds with upstream's exact line, so it hits, and reads the
      store read-only as the bots' consumers do. Where a hit costs something the person relied on (debug info in
      release), the trade-off is written in STATUS.md and DESIGN.md's departures, with one way kept. Done when: a cold
      workspace's build on buildbox4 prints ccache's hit rate before and after, in STATUS.md.
- [ ] **B5. The SDK image.** The pin is now `2.55-v9-37794ad` (2026-12-29, upstream's tip; `2.55-v6-e170d4c` from
      2026-11-30 before it), what WebKit's `.wkdev-sdk-version` on main says. Live: `wk machine setup` of moose and buildbox4 pulls it (15 GB each; the v5 image goes once no
      workspace's container uses it), then `wk machine check`. Then make the pin upstream's own: the tree states its
      SDK version in `.wkdev-sdk-version` at its root, so read it from the mirror's main at setup instead of keeping
      a copy in `lib/wk/webkit/project.json` (one source, no more warnings when upstream bumps); design it small.
- [ ] **B6. For the person, upstream:** two things only a WebKit patch fixes, measured on moose. (1)
      `runtime/LiteralParser.cpp` takes 200 s alone at `-O3 -g` (its unified bundle 263 s, the last 105 s of a cold
      release build with one job running); its siblings take 27 s. (2) After the injected file, JavaScriptCore's
      compiles still wait 36 s: its derived-source commands are order-only on the WTF and bmalloc object-library
      targets. Also `-g` costs 22% on that bundle; split DWARF costs nothing.
- [x] **B7. (Superseded 2026-11-30.) ante builds by hand, outside the container.** The person decided, later
      the same day: ante is the way through, independent of wk: JavaScriptCore by hand with the system's own
      compiler, and no podman or SDK image. The workstation role installs what JSCOnly builds with from apt;
      README.md has the lines; STATUS.md, the last section, has what was measured. For the person, once, by hand:
      `podman rmi ghcr.io/igalia/wkdev-sdk:2.55-v6-e170d4c ghcr.io/igalia/wkdev-sdk:2.55-v5-94a7493` (34 GB and
      podman's copies), then `sudo apt remove podman uidmap` if nothing else of theirs uses them.

## Track R: redesign, builds by hand are as safe as builds by wk

Decided by the person on 2026-11-30, in their words: "Builds must always use cmake; ... remove the blocks around
manual building, and ... instead find another way to limit the number of cores; then we suggest agents use wk
because it is faster, but we still have protection that a regular invocation can't take down a machine via OOM."

Today the protection is wk itself: `wk build` computes a job count from memory and passes it, and an agent's
instructions say to build through wk because "a raw `ninja -j$(nproc)` has taken servers down". That makes wk a
gate. The redesign moves the protection under the build, where upstream's own commands typed by hand get it too
(DESIGN.md, A way through), and leaves wk as the faster way, not the only safe one. This is a design change: write
the design into DESIGN.md first (R1), get the person's yes, then build it. Do not start R3 onward before R2.

- [ ] **R0. Every build is CMake and Ninja.** A rule now, in DESIGN.md's Decisions. Left to do: a Mac's full-port
      presets `mac-debug` and `mac-release` still build with Xcode (`build-webkit`); move them to upstream's CMake
      build of the Cocoa port (`build-webkit --cmake`, as `build-jsc --cmake` was for the jsc presets in B1), prove
      `wk build`, `wk run` (MiniBrowser) and `wk test` (one layout test) on the Mac, measure cold and warm, and
      delete the Xcode branch from `lib/wk/webkit/__init__.py` (`XCODE`, its `mb_per_job`, `-jobs`). If upstream's
      CMake build of the Mac port cannot yet build or run MiniBrowser, stop and report what fails: that is an
      upstream gap for the person, not something to work around.
- [ ] **R1. Measure and choose the limit, then write the design.** The requirement: an ordinary invocation that
      asks for every core (`ninja`, `cmake --build`, `build-webkit`, `make -j$(nproc)`), typed by a person or an
      agent in a workspace or by hand on the workstation, cannot take the machine down by running out of memory,
      and needs no flag from wk to be safe. Find the mechanism per platform by measuring, not by guessing:
      - **Linux (servers, the shared machine, the workstation's by-hand container).** Every workspace's container
        already runs under `wk.slice` with `--memory` and no swap, so a build that overruns is killed and the
        machine is not: check that this still holds for the worst case (`ninja -j80` of `gtk-debug` on moose) and
        what the person sees when it happens. The missing half is the count: `nproc` and Ninja's default ignore a
        CPU quota (`--cpus`) but obey a CPU set, so try `podman run --cpuset-cpus` sized from memory when the
        container is made (cores = min(cores, share's memory / memory per job)), and measure a plain `ninja` in
        it against `wk build`: same jobs, no kill. Also weigh `NUMBER_OF_PROCESSORS` (WebKit's scripts read it) and
        `CMAKE_BUILD_PARALLEL_LEVEL` in the container's environment: they bound upstream's scripts with no CPU set,
        but not a bare `ninja`. A workstation's `podman run` by hand has no wk slice: decide what bounds it (a
        documented `--memory`/`--cpuset-cpus` in the by-hand line, or podman's `containers.conf` defaults written
        by the workstation role).
      - **Mac.** There are no cgroups. Find what macOS offers that bounds a build typed by hand: the environment
        upstream's scripts already read (`NUMBER_OF_PROCESSORS`, `CMAKE_BUILD_PARALLEL_LEVEL`) set in the login's
        profile from the machine's memory; a Ninja job pool or `-l` load limit; launchd or `taskpolicy` limits.
        macOS compresses and swaps instead of killing, so measure what an oversubscribed build really does to the
        Mac (`ninja -j32` of a debug build on tolken: does it stall, swap to death, or just run slowly?) before
        deciding how much protection is needed.
      Read on moose, 2026-11-30, before the work stopped: the `cpuset` controller is NOT delegated to the user
      manager there (`user@.service` has `Delegate=pids memory cpu`; `cgroup.controllers` reads `cpu memory pids`), so
      a rootless `podman run --cpuset-cpus` is expected to fail until root adds a drop-in delegating `cpuset`: a
      one-time root step on every Linux machine, and not wk's to take on the shared machine, which weighs against
      a CPU set. `wk.slice` is as written: `MemoryMax=119911M`, `MemorySwapMax=0`, `CPUQuota=8000%`; the host has
      8 GB of swap, unused. No build was run: the failure mode under the ceiling is still to be seen.
      Write the result as a section of DESIGN.md replacing "Job sizing" and "wk's share", with the measurements in
      STATUS.md, and list what it removes (R3).
- [ ] **R2. The person agrees to R1's design.**
- [ ] **R2a. The person's own blocks on builds go, in this redesign and not before it.** The person's Claude
      settings (`~/.claude/settings.json` on their machines) deny `Bash(build-webkit *)`, `Bash(*/build-webkit *)`,
      `Bash(run-webkit-tests *)`, `Bash(*/run-webkit-tests *)`, `Bash(run-benchmark *)` and
      `Bash(*/run-benchmark *)`: that is why agents' build commands on ante and moose were refused on 2026-11-30.
      The person said: "The follow-up task should remove all of these blocks, but we shouldn't now". So: once R1's
      limit is in place and proven (R4), remove all six rules, with the person, and check what their `PreToolUse`
      hook does for builds. Until then they stay, and builds typed by an agent outside wk are not run: an agent
      measures through `wk build`, or the person types the upstream line.
- [ ] **R3. Remove the gates.** With the limit under the build: `wk build`, `wk test` stop passing job counts
      where the platform's limit already gives the same number (`lib/wk/tasks/sizing.py`, `launch.py`, the
      `--makeargs=-j`, `NUMBER_OF_PROCESSORS` and `--child-processes` in `lib/wk/webkit/__init__.py`), keeping only
      what the measurements say wk must still say; "A reading that cannot be taken is fatal" goes if nothing reads.
      An agent's `CLAUDE.md` (`ansible/roles/agents/files/CLAUDE.md`) stops saying builds must go through wk and
      says why wk is the better way: it is faster (the injected CMake file, a warm ccache, a queue that runs one
      build at a time) and its tasks outlive the terminal; building by hand is allowed and safe. DESIGN.md's
      departures table loses the job-sizing row or keeps a smaller one. `wk machine check` gains a step that a
      build typed by hand with every core asked for (`ninja -j$(nproc)` in `wk enter`) completes or is killed
      without the server ceasing to answer.
- [ ] **R4. Prove it on each machine**: moose, buildbox4 (inside wk's share, `memory=64G` since the person's
      decision of 2026-12-04, "Limit should be 64gb of ram": the other users of the machine must not notice), tolken after its reinstall, and ante's by-hand container.

## Track L: the Linux server (moose), live

Needs N1 to N4. Typed on alce unless it says otherwise. Each item: run it, paste the last lines it printed into
STATUS.md, tick it. If a step fails, stop the track, record what it printed, and do not "fix" it by adding a retry.

- [x] **L1.** `wk doctor` on alce: every row `ok`. Then `wk machine setup moose`: exit 0. Again: `changed=0`.
- [x] **L1a. (Done 2026-11-30: node 22.23.5 on moose, and `wk ai pi <ws> -- --version` prints 1.7.0.) pi's node on Linux** (C9, not yet run on a server): after L1, `~/wk/cache/node-<version>/bin/node
      --version` on moose prints the pinned version, and in a workspace `wk ai pi <ws> -- --version` prints pi's
      (inside the container).
- [x] **L2. (Half done 2026-11-30: `wk doctor` on moose is all ok, 21 rows; the ssh from ante is proven by L3's
      `--from ante`.)** `wk doctor` on moose: every row `ok`, including `host keys` and `claude login`. From ante,
      `ssh moose true` works with no `known_hosts` edit.
- [x] **L3.** `wk machine check moose --from ante`: exit 0. This is the end-to-end proof; it must stay automated
      and must keep covering: an agent answering, a person's push (dry run), git-webkit's setup, `git pull`,
      `wk ls`, `wk zed`. Do not remove a step from `ansible/check.yml` to make it pass.
- [ ] **L4. The whole reinstall:** `wk machine install moose --yes && wk machine setup moose && wk machine check
      moose --from ante`: exit 0, and no host key was edited anywhere afterwards.
- [ ] **L5. Reboot:** `sudo reboot` on moose; when it is back, `wk status` there answers (pueued came back under
      its unit) and `wk enter <ws> -- true` starts the workspace's container.
- [x] **L6. (Done on buildbox4 2026-12-01, not moose; the one process left after the kill was not looked at.) A build that fails and a build that is killed:** in a workspace on moose, break a source file,
      `wk build <ws> jsc-debug` exits 1 and `wk status <ws> --log` shows the compiler's error; `wk build <ws>
      jsc-debug --detach` then `wk build <ws> --kill`: within 10 s `pgrep -f ninja` and `pgrep -f clang` on moose
      find nothing.
- [x] **L7. (Done on buildbox4 2026-12-01 and 11-30; `gtk-debug` on moose in B8's record: no figure needs raising.) The other presets build:** `gtk-debug`, `gtk-release`, `wpe-release`, one at a time
      (`wk build <ws> <preset>`). Record each one's time and peak memory (`systemctl --user status wk.slice`).
      A build killed by the slice's memory ceiling means the preset's MB-per-job figure in
      `lib/wk/webkit/__init__.py` is too low: record the measurement, then raise the figure.
- [x] **L8. (Done on buildbox4 2026-12-01.) `wk` typed inside the container:** in `wk enter <ws>` on moose: `wk status <ws>`, `wk build <ws>
      jsc-release --detach`, `wk status <ws> --wait`, `wk run <ws> -- -e 'print(1)'` each work.
- [x] **L9. (Answered 2026-11-30 by B3's measurement: inert, the SDK compiles the sources as `/sdk/webkit/...`; the line was removed at 9a41896e.) `CCACHE_BASEDIR`:** DESIGN.md's departures table says whether wk's own `CCACHE_BASEDIR` is needed "is
      measured on a server". Measure: build `jsc-release` twice in two workspaces; `ccache -s` (with wk's
      `CCACHE_DIR`) shows the second build's hit rate, with wk's `CCACHE_BASEDIR` and without it. Keep the line
      only if it raises the hit rate; otherwise delete it and its row in the table.
- [x] **L10. (Done on buildbox4 2026-12-01 on `wpe-release`, with tests that exist.) A layout test:** after L7's `gtk-release`, `wk test <ws> -- fast/dom/Window/window-properties.html`
      (or any one test that exists): exit 0.

## Track A: nothing is installed by a delicate script

The person's principle, 2026-12-01: "setup should be something stable like ansible, not a bunch of delicate install
scripts (that's a general principle, fix anything you find)". The audit of that day (STATUS.md) found these, on
every kind of machine. Each fix keeps the rules of DESIGN.md's Provisioning (idempotent, pinned in `all.json`, no
handler) and has a live test that runs the task file twice against shims and reads `changed=0` the second time.

- [ ] **A1. (In code 2026-12-01; proven by M2.) A Mac's root steps are plain tasks.** **Decided here:** the join
      line gives the conf's user sudo with no password (`/etc/sudoers.d/wk`), as a Linux server's install does: the
      Mac holds no personal data, and without it nothing of the system's can be declared. The line shrinks to that,
      Homebrew, `brew install tailscale` and the tailnet (no build tools). The `xcode` role's root steps become
      `become: true` tasks each with its own condition; the store's `sudo-password` is no longer read for a Mac; the
      rescue, `wk_person_steps` and `site.yml`'s last task are deleted. `xip --expand` is not run where its product
      already is. Spotlight is asked and switched per volume that exists.
- [ ] **A2. (In code 2026-12-01; proven by M3a.) A Mac's cmake, ninja and ccache are pinned downloads,** not
      Homebrew's version of the day. **Decided here**, because DESIGN.md already says a setup installs nothing with a
      package manager and pins what it fetches, and because a benchmark machine's compiler launcher and build tool
      should not change under it: Kitware's `cmake-<v>-macos-universal.tar.gz`, Ninja's `ninja-mac.zip`, ccache's
      `ccache-<v>-darwin.tar.gz`, each with its sha256 in `all.json`, under `~/wk/cache/<tool>-<version>/`, kept
      by `wk gc`'s pins, on a Mac build's `PATH` after the system's, where Homebrew's bin was (`lib/wk/webkit`), and
      linked into `~/wk/bin` for a person's shell. As built: cmake 4.1.6 (Kitware's own checksum file), ninja 1.13.2
      and ccache 4.12.3 (GitHub's asset digests; neither project publishes a checksum file). The
      assertion that named `brew install` and its doctor rows' remedy become the setup's.
- [ ] **A3. (In code 2026-12-01; proven by the next setup of any server: STATUS.md says what it must show.) pi is installed at a pinned version** (`wk_pi_version` in `all.json`): today
      `npm install <package>` takes whatever is current on the day a server is first set up, and `creates` keeps it.
- [ ] **A4. (In code 2026-12-01; proven by M2 and M5.) pueued's launchd agent on a Mac:** its `PATH` is declared
      from what the setup itself installs, not read from the login shell before the wk role has linked the profile (a
      fresh Mac's first setup wrote a `PATH` the second rewrote); the agent's reload waits for launchd to have let go
      of the old one before it bootstraps the new.
- [x] **A5. (Decided by the person 2026-12-01: "Do the best upstream documented thing for claude, no need to do anything special": Anthropic's documented installer stays, and Zed's and Homebrew's by the same rule.) Claude Code's installer.** `https://claude.ai/install.sh` is fetched with no checksum and run; the
      version is pinned, the script and what it fetches are not. Find the versioned binary's own URL and published
      checksums (the installer reads a manifest), and fetch the binary with `get_url` and its sha256 per platform, as
      pueue is. Scouted 2026-12-01 (STATUS.md): `https://downloads.claude.ai/claude-code-releases/<version>/<platform>/claude`
      with a `manifest.json` of checksums per version; wk uses that one file of the staged tree and nothing else, and
      ante's installed 2.1.308 has the manifest's linux-x64 digest. So: one `get_url` with `checksum:` per platform,
      and a live test of the task file, which no test runs today.
- [ ] **A6. (In code 2026-12-01, ca220433; proven by the next setup of each kind of machine: STATUS.md says what each must show.) Every setup's `PATH` is declared.** `site.yml` asks a login shell for its `PATH` and runs every role
      under it; that probe is how the command module's expansion went unseen on every machine until 2026-12-01.
      Declare the `PATH` per kind in `group_vars` from what the setup itself installs, and delete the probe. Needs
      A2 and A4 proven first; do it alone, and run every machine's setup after it.
- [x] **A7. (Looked at 2026-12-01 at the person's word "Finish the undone things": each is left, with its reason in STATUS.md; Homebrew's line is the one docs.brew.sh documents.) Each is delicate, and each has a reason written beside it:** the gateway's
      `authorized_keys` line appended by `ssh ... "grep || echo >>"` (`gateway/tasks/main.yml`; the module needs
      the gateway to be an inventory host); Zed's own `install.sh` on the workstation (Zed updates itself); the
      install's `websocat` loop for a BMC's virtual media; the workstation's `ssh | tar` copy of the seed. And the
      Mac's Homebrew, which the join line still installs by its own script for `tailscale` alone: Homebrew publishes
      a signed `.pkg`, which would pin it.

## Track M: the Mac server (tolken), live

Rewritten 2026-12-01 for the freshly erased tolken. The shape: a person does six things once (M-P), every one
needing a screen or an Apple Account; everything else is `wk machine setup tolken`, declared in Ansible, and a second
run changes nothing. What a build or a benchmark depends on is pinned in `ansible/group_vars/all.json` (Xcode,
cmake, ninja, ccache, pueue, node), so two installs of tolken a month apart are the same machine. macOS's own
version is pinned too (`wk_macos_version`, 27.2.1, which `Xcode_27.2.xip` needs), at the person's rule that nothing
of a machine's setup is done by hand: the fresh tolken came up on macOS 26.7.3, and the setup's first step on a Mac
updates it (in code 2026-12-01, the xcode role's `macos.yml`; unproven until the next `wk machine setup tolken`). It
is still read and recorded with every measurement.

**M-P. What the person does on the fresh Mac, in order.** Nothing else on it is typed by hand. Since f1228b92
`wk machine install tolken` on alce is the instruction itself, at the person's word ("wk should instruct me on these
things and handle generating the key, this should all be repeatable"): it refuses naming all the controller lacks
(the `.xip`, `mac/tolken/password`, `tailnet-api-key`), retires the tailnet's offline node of that name (a node
online is a barrier), makes the key and prints these steps with the line. The list below is its reasons.

1. Setup Assistant: the account is the conf's `user` (`jmichaud`), an administrator. No Apple Account, no
   iCloud, FileVault off, Siri, analytics, Screen Time and Location Services declined. (No Apple Account is what
   keeps `bird`, `cloudd`, the photo and media analysis and the App Store's agents idle: it replaces the previous
   tree's list of 21 agents. FileVault off is what automatic login needs.)
2. On alce: `wk key set mac/tolken/password`, the account's password (done 2026-12-01). The setup updates macOS
   with it (`softwareupdate --stdinpass`: on Apple silicon a volume owner's) and switches
   automatic login on with it (`/etc/kcpassword` and the login window's `autoLoginUser`, as Mozilla's macOS 27
   testers are set): the person said "automatic login should happen; nothing sensitive on the device". pueued is the
   login session's launchd agent, and `run-benchmark` needs a window server: both need somebody logged in after a
   reboot. On the Mac, System Settings, Lock Screen: never require a password, never start the screen saver.
3. Terminal: the one line `wk machine install tolken` prints on alce (A1 makes it: sudo with no password for the
   account, Homebrew for `tailscale` alone, `tailscaled` as the system's daemon, `tailscale up --ssh`).
4. On alce: `Xcode_27.2.xip` from https://developer.apple.com/download/all/ into `~/wk/cache/` (it is not there
   today; Apple's download needs an Apple Account).
5. Power and place: on its charger, lid open, on a hard surface, the same place every time (it has no fan). Wi-Fi or
   Ethernet is the person's choice; say which in STATUS.md, since it is part of every benchmark's conditions.
6. During the first `wk machine setup`, at the Mac's screen (N11, decided 2026-12-03): the setup's one-shot task of
   pueued's asks for Screen Recording, and macOS's panel appears: Open System Settings, and pueued switched on in Privacy
   & Security, Screen & System Audio Recording. With no panel (dismissed): +, shift-command-G
   `~/wk/cache/pueue-<version>/pueued`, Open, and pueued switched on. run-benchmark screenshots every successful run (WebKit bug 292793) and macOS asks the consent of the
   task's pueued; without it the panel sits over the browser. Again after a pueue pin moves (a new path).

**What the setup then makes true** (each proven by an item below, each a `wk doctor` row on a Mac):

- **macOS at the pin** (`wk_macos_version`): `softwareupdate` run by root with the account's password, the Mac
  restarting under the setup, which waits for it from the controller and goes on. A second setup asks `sw_vers` and
  no more.
- **Xcode** at the pin, selected, licence accepted, first launch run: plain root tasks (A1), no step left to a person.
- **cmake, ninja and ccache at pinned versions** under `~/wk/cache`, from each project's own release with its
  sha256, as pueue and node are (A2). Homebrew builds nothing: it holds `tailscale` and no more.
- **pueued** as the session's agent with `ProcessType=Interactive` (a build's clang at `ps -o pri` 31, not 20:
  half the build time), its `PATH` declared, not read from a login shell (A4).
- **It never sleeps** (`pmset`, one key a call, each only where the Mac lists the key), **Spotlight off** on the
  volumes that exist, **automatic software updates off** (Q1).
- **The shell's startup files** are links into the checkout (H3); a fresh Mac has none of its own to keep.
- **Python:** a fresh Mac has Xcode's python3 (3.9) alone; whether the jsc build's FindPython is content with it is
  M3a's to find out before any timing is trusted.

Not done, on purpose (the previous tree did each, and none was measured to help or each broke something): pausing
or disabling Apple's daemons, a hosts-file block of Apple's update servers, a second "bench" volume, SIP off,
writes to Do Not Disturb or Accessibility preferences, display modes through private frameworks. (The display's
brightness is now set, at the person's word of 2026-12-03, through DisplayServices: K9.)

Needs N1 to N5, and A1, A2 and Q1 in code.

- [x] **M0. (Proven 2026-12-02.) Spotlight is off.** Prove on the fresh
      tolken: `mdutil -s /` and `mdutil -s /System/Volumes/Data` say indexing is disabled, a second setup changes
      nothing, no `mds_stores` CPU during a `wk build`, and a cold `jsc-debug` timed beside the old tolken's 84 s
      (quiet) and 155 s (indexing).
- [x] **M1.** (2026-12-02; a bare `ssh tolken` from ante waits for ante's next setup: STATUS.md.) After the person's reinstall (N5): `tailscale status` on alce shows tolken with `tag:wk-server`;
      `ssh tolken true` from alce and from ante works with no key and no `known_hosts` edit. Remove from
      STATUS.md's "Needs a person" the lines the reinstall settled (the `authorized_keys` key, the
      `tag:workstation` exception, the old tree on `PATH`).
- [x] **M2.** (2026-12-02: exit 0 with `changed=38`, then `changed=0`. **Not proven:** the update of macOS by
      the setup, which a person's session had typed by hand before; it stays open as the rest of this item.)
      `wk machine setup tolken`: every role runs, exit 0, and nothing is left to a person. Again:
      `changed=0`. The first run is also the first real update of macOS (26.7.3 to the pinned 27.2.1, some 17 GB and
      a restart in the middle of the setup): record how long it took, that the setup went on by itself after the
      restart, and what `softwareupdate --list` called the update. A setting macOS itself writes back between two runs (the previous tree saw `softwareupdated` erase
      `AutomaticCheckEnabled`) is recorded in STATUS.md and taken out of the list, not papered over.
- [x] **M3.** (2026-12-02, 29 rows.) `wk doctor` on tolken: every row `ok`, the Mac's own among them (macos, Xcode, cmake, ninja, ccache, sudo,
      automatic login, sleep, Spotlight, updates).
- [x] **M3a. (2026-12-02: 73 s and 162 s cold, 26 s warm.) The first builds, and their record.** `wk build <ws> jsc-debug` and `jsc-release`, cold and warm, with
      a 60 s rest before each cold run, beside the old tolken's (66 s and 172 s cold, 27 s warm; STATUS.md, "A Mac's
      build speed"). With each: `sw_vers`, Xcode's build, the three tools' versions, which python3 CMake found,
      `ps -o pri` of a clang (31), and `pmset -g therm` before and after. A build slower than the old tolken's is
      looked into before anything else is measured on the Mac.
- [x] **M4.** (2026-12-02: `wk machine check tolken` on alce exits 0, twice. `--from ante`: ante's setup mended
      its ssh config, and the check then fails at its third step, a refusal read as 0: M9. After M9, dd67dc1d:
      `--from ante` exits 0 in 56 min, `ok=31 changed=11 failed=0`, alce's `~/tolken-check-6.log`.)
      `wk machine check tolken --from ante`: exit 0 (it builds `jsc-release` and `mac-release`).
- [x] **M9. (Found 2026-12-02. The person chose wk's line; 9d7bb791: from ante and alce wk's line says 5, 130 and
      a refusal's 1 on tolken and moose, live; dd67dc1d: the check from a workstation types each step through it,
      `wk --on <server> -- <line>`, and M4 passes.)
      A command typed on tolken through ssh always exits 0.**
      Tailscale's ssh server on macOS runs every command through `/usr/bin/login`, which exits 0 whatever the
      command did (STATUS.md has the measurements and the source read). Until it is settled, a wk command typed on
      ante or alce for a workspace of tolken's prints the right thing and exits 0. For the person to choose: report
      it to Tailscale and wait (`ssh tolken 'exit 5'; echo $?` is the whole reproduction); or have wk's own ssh
      line to a server carry the command's status itself (a wrapper on both ends of one line in
      `lib/wk/core/machine.py`, for every server, which the agent did not write unasked); or reach a Mac server by
      macOS's own sshd, which the design's "no ssh keys" rules out today. Done when `ssh tolken 'exit 5'` says 5
      from ante, or wk's line does, and M4 passes.
- [x] **M5. (2026-12-02: it logs in by itself, 37 s.) With nobody at tolken's console, and after a reboot:** reboot tolken, log nobody in at its screen;
      from ante `ssh tolken wk status` answers (pueued's launchd agent). If it does not, the agent needs a
      logged-in session: record that, and ask the person whether tolken logs in automatically; do not add a
      LaunchDaemon without asking.
- [x] **M6. (2026-12-02: none left after 2 s.) `wk build <ws> --kill` on a Mac leaves nothing running:** start `wk build <ws> mac-debug --detach`,
      kill it, and within 10 s `pgrep -f xcodebuild` and `pgrep -f clang` find nothing. The Linux guard
      (`lib/wk/workspace/drivers.py` `GUARD`) does not run on a Mac; if compiles survive, record it and ask
      before writing a Mac guard.
- [x] **M7.** (2026-12-02.) `mac-debug` builds; `wk test <ws> -- <one layout test>` on `mac-release` exits 0; `wk run <ws> --
      -e 'print(1)'` on `jsc-release` prints 1.
- [x] **M8. (2026-12-02; the fresh keychain holds no login to be asked for.) A person's push from tolken:** in `wk enter <ws>` there, `git push --dry-run fork HEAD:refs/heads/x`
      succeeds with the session's token and never asks the keychain (ec41b147).


## Track K: `wk bench`, wk runs benchmarks and guards their conditions

Asked for by the person on 2026-12-03, after Track Q's legs of 2026-12-02 ran with the lid closed and nothing said
so: "Agents don't do benchmarking, wk does benchmarking and agents only submit the job, look at the results, and
warn if there was an error. All wk commands should make logs easy to see in the event something goes wrong. wk needs
to guard against these benchmark conditions. I shouldn't have to enumerate each case, you should design it. [...]
Like always, you should be able to bypass the warnings." With the human todo above (js2, js3, sp2, sp3, motionmark,
JS microbenchmarks in the shell, a short A/B instruction for agents). Benchmarks were always wk's to run: an agent submits a job, reads its result and warns of an
error, and never measures anything itself.

**The person's decision of 2026-12-03, "always favour upstream":** wk's own driver (rounds, interleaving, order
flipped, first legs discarded, Welch's statistics, the build and test groups paused) is deleted. Upstream measures and
does the statistics; pueue keeps tasks apart; wk adds only what nothing upstream does: the guards, the task, the
results directory and the log. What follows is the design after that decision.

**The design.**
- **One command.** `wk bench <ws> <suite> [--against <ws>|--preset <p>] [--rounds N] [--detach] [--force]`.
  Suites: `micro [<name>...]` (`Tools/Scripts/run-jsc-benchmarks --outer N --microbenchmarks`, given one jsc or A's
  and B's, which it interleaves itself; its report, with "definitely" faster or slower, is the result), `js2`, `js3`
  (run-jsc-benchmarks runs no JetStream and run-benchmark runs them in a browser alone, so JetStream's own `cli.js` in
  jsc, N times an arm, and `Tools/Scripts/compare-results` over their run-benchmark JSON for an A/B), `sp2`, `sp3`,
  `motionmark` (`Tools/Scripts/run-benchmark --browser minibrowser --count N --diagnose-directory <run>/diagnose/<arm>`, a JSON per arm,
  compare-results for an A/B; a Mac only). `--rounds` is upstream's own count. The suites are a table (name, where it
  runs, the preset kind, the upstream commands of one run, which output is the result), so a new one is a row.
- **wk runs it, as a task.** It is a pueue task in the one group of builds and tests (`build`, one at a time), labelled
  `<ws>:bench:<suite>`, so pueue starts nothing beside it and it waits for what runs. The task is `wk bench` re-entered
  inside the task, which takes the readings, runs upstream's commands and keeps what they wrote. An agent types `wk
  bench`, waits with `wk status`, reads the summary, and says what went wrong; it never drives a browser, a suite or a
  measurement itself.
- **Guards, one table.** Each guard is a row: name, the machines it applies to, how it is read, ok / bad / unknown,
  and the person's remedy. The same table is `wk doctor`'s benchmark rows, so the two never disagree. The guards:
  the lid open; a session logged in, its screen unlocked and the display awake; on the charger, Low Power Mode off;
  thermal pressure Nominal; the rest since the last build or test task on that machine ended (8 min after a jsc
  build, 15 after a whole-port one, K7's numbers); the load at rest; uptime past the update scan
  after a restart; no other wk task running; no other process above a share of a core (a short list of the
  system's own, measured, excepted); Spotlight and the software-update preferences as `wk doctor` wants them; the
  build's products present and of the workspace's current commit. A guard that does not apply to a machine (no lid,
  Linux) is no row.
- **When they are read.** Before queuing (typed): a bad or unknown guard refuses, naming each with its remedy;
  `--force` crosses it, as everywhere in wk. At the task's start: those only time ends wait, the load and other tasks
  read again every poll, the rest and the uptime slept once to their computed end; one still bad runs nothing. At the
  task's end: one bad voids the run, which says so at the top of the summary and in the log and is run once more; a
  void run's numbers are never the result. Every reading is kept.
- **Forcing.** `--force` is the person's: an agent's `wk bench --force` is refused (WK_AGENT), and the agent reports
  the guard to the person instead. A forced run's summary says, at its top, what was forced past.
- **Results and logs.** Each run has a directory `<ws>/build/bench/<n>-<suite>/`: `log` (everything the task printed),
  `guards.json` (the readings at each run's start and end), `1/` (upstream's outputs; `2/` after a void run),
  `summary.txt` (wk's lines, then upstream's own result). `wk bench <ws> --last` prints the latest summary.
- **Logs in every command.** Whatever wk task fails (build, test, bench, setup), wk prints the end of its log (the
  last 30 lines) and the log's full path in the failure itself, never only "`wk status --log` has it".
- **Agents' instruction.** `wk bench --help` ends with a short A/B method for microbenchmarks: build both arms with
  the same preset, `wk bench <a> micro <name> --against <b>`, rely on upstream's "definitely", enough rounds (its
  --outer) that the interval is below the effect sought, report the guards' warnings and void runs rather than force.

- [x] **K1. The guard table and `wk doctor`'s benchmark rows** (the lid row of Q1b moves into it). (2026-12-03:
      `lib/wk/bench/guards.py`; live on tolken, lid closed, STATUS.md; the display's wake and the products' commit not
      read.) Tests with the
      fake world. Live: with tolken's lid closed, `wk doctor` on tolken shows the lid row bad.
- [x] **K2. `wk bench` refuses before queuing.** The command, the suite table (js3 first), the typed check. (2026-12-03:
      `lib/wk/cmd/bench.py`, `lib/wk/bench/suites.py`; live on tolken, STATUS.md; past the guards it queues nothing
      until K3; the lid is the person's to open.) Live:
      with the lid closed, `wk bench <ws> js3 --on tolken` refuses naming the lid and its remedy, exits 1, queues
      nothing; with `--force` it says it was forced past (`--dry-run`, so nothing runs); an agent's `--force` is
      refused. Then the person opens the lid.
- [x] **K3. The task, upstream-run: micro by run-jsc-benchmarks, js2 and js3 by JetStream's cli.js; guards at its
      start and end, a void run run once more, results directory, summary.** (2026-12-03 first as wk's own legs;
      reworked the same day at the person's "always favour upstream": `lib/wk/bench/run.py`, `suites.py`, STATUS.md.)
- [x] **K4. A/B (`--against`), upstream's:** both jsc to run-jsc-benchmarks, compare-results for JetStream.
      (2026-12-03, reworked as K3; STATUS.md.)
- [ ] **K5. The browser suites (sp2, sp3, motionmark) on a Mac through `run-benchmark`** (`--browser minibrowser
      --diagnose-directory <leg>/diagnose` at the plan's own count, a JSON per leg, compare-results for an A/B: K12), MiniBrowser in the logged-in
      session. (2026-12-03, in code: `lib/wk/bench/suites.py`. **Live, not passed:**
      MiniBrowser ran Speedometer 3's first iteration on tolken, and run-benchmark then crashed taking its
      "test-successful" screenshot with no diagnose directory, an upstream bug; N11 decided: a diagnose directory
      per arm, and pueued's Screen Recording, the `screen capture` guard. Live again once the person has granted it.)
- [x] **K6. Logs in every failure** (launch.start and setup print the log's end and path). (2026-12-03: launch.start
      and `wk bench`; then every playbook's run through ANSIBLE_LOG_PATH, STATUS.md; no failed setup seen live.)
- [x] **K7. The noise floor, heat, rest and drift, as `wk bench` runs**, lid open: the noise floor, heat and rest (the rest guard's
      numbers), drift over consecutive legs. (2026-12-03 evening, tolken, 7 runs, STATUS.md: no run void, Nominal
      throughout, the rests of 8 and 15 min enough, no threshold changed; the uptime's 15 min not measured; js3's
      arms run in sequence, so a drift of about 0.5% falls on B: the person's.)
- [x] **K8. A `panels` guard** (asked 2026-12-03, the person: "There are also notifications that need to be dismissed
      to prevent benchmarking noise", without enumerating them): a Mac's doctor row and browser-suite guard, read by a
      one-shot task, naming each notification, alert or system panel on screen by what draws it (an agent's window or
      one above normal windows whose image shows a pixel). Setup quiets what a supported, read-back way exists for:
      none found on macOS 27.2.1 (STATUS.md). (2026-12-03.)
- [x] **K9. A guard wk puts right itself has a `fix`** (asked 2026-12-03, the person: "We should lower the brightness
      before each bench run too"): the task runs it at its start (logged, kept in guards.json), then reads the guard;
      before queuing it is no refusal ("wk sets it at the start"); `wk doctor` reports it as it is. Only `display` has
      one: the setup's `brightness.py`. (2026-12-03.)

- [x] **K10. The cpu guard waits for a build, not refuses** (2026-12-03, live on tolken, STATUS.md.) (found in K7: `wk bench` typed during a build was refused,
      "xcodebuild takes 88% of a core", where the rest and other tasks say the task waits). Before queuing, a busy
      process while a task of wk's runs is WAITS: it ends with the task, and the benchmark's task, queued behind it,
      reads the cpu again at its start as before. Live: on tolken, `wk bench` typed during a throwaway workspace's
      build is queued, not refused.
- [x] **K11. `wk rm` keeps the rest guard's history** (2026-12-03, live on tolken, STATUS.md.) (found in K7: removing a workspace took its build out of pueue's
      list, and a benchmark one minute after read the build before). `wk rm` and `wk gc` leave in pueue's list a build or
      test that ended less than the longest rest ago, so the rest guard reads pueue's list alone, as before, whatever was
      removed. Live: on tolken, a bench submitted right after removing a throwaway workspace that just built still waits
      for the rest.
- [x] **K12. A and B alternate, by stitching upstream runs** (the person, 2026-12-04: "WebKit should alternate, but
      run-benchmark isn't the place to do it; multiple run-benchmark runs should be stitched together"; the same
      evening: alternate between outer run-benchmark runs, each of a few iterations): an A/B is `--rounds` rounds of
      one upstream run per arm at the plan's own count, the order flipped each round (A B, B A, ...), and
      compare-results over every leg's JSON (verified 2026-12-04: it pools the files' iterations itself,
      `benchmark_json_merge`); the guards are read after every leg, a bad one voids that leg alone and it is run once
      more. The design is final in AB-STATUS.md. **Live on moose 2026-12-05 08:10: the js3 A/A of one PGO build, 3
      rounds, ran as designed (1-A 1-B 2-B 2-A 3-A 3-B, every guard ok after each leg) and compare-results called
      it significant: means 137.56 and 138.38, p 0.048, 0.6% apart. The floor at 3 rounds; a 5-round A/A queued
      (task 18).** (2026-12-04 night, in code: a run is legs, `suites.Leg`, built by
      `suites.alternating`; `run.Run.main` reads the guards after each, moves a void leg's outputs to `void-<leg>/`,
      waits the waits out again, runs the fixes and the leg once more, and a second void leg ends the run NOT
      MEASURED; `--rounds` is outer rounds for every suite, run-benchmark at its plan's own count; Speedometer 3's
      payload pinned by the bench role (`wk_speedometer3`, `--local-copy`), one code path with JetStream 3's
      (`wk_bench_payloads`). Alone, a browser suite's result is upstream's reading of each leg's JSON: its JSON merger
      has no command line. **Live, not run:** tolken's lid reads closed and a Notification Center panel is on screen,
      both the person's; K12's three live checks (the js3 A/A, the deliberate slowdown, the cost of a round) wait on
      them and on K13.)
- [ ] **K13. Notifications dismissed automatically, a run stopped when one appears** (the person, 2026-12-04):
      the `panels` guard gets a `fix` (pueued's Accessibility, asked by the setup), and is read after every leg, never
      during one (watching would be noise): a leg after which a panel is found is voided and run again. AB-STATUS.md has the detail.
      (2026-12-04 night, in code: the `accessibility` guard, read by a task's `AXIsProcessTrusted`; the bench role's
      accessibility.yml asks once by a task's `AXIsProcessTrustedWithOptions`, as screen.yml does for the screen; the
      panels' `fix` is the bench role's dismiss.py as a task, the Accessibility API through pyobjc's
      ApplicationServices (two wheels pinned beside Cocoa and Quartz), performing every "Close" or "Clear All" action
      under Notification Center's windows and naming what it closed, nothing of another process; the panels are read
      for every suite; the stop is K12's rule. **Live, not run:** the setup on tolken (the wheels, the consent panel
      pueued raises, which the person answers at the screen), then steps 5.2 to 5.5 of AB-STATUS's K13; tolken's
      lid reads closed, which refuses every suite until the person opens it.)
- [ ] **K14. Loose ends of K7 and K10/K11** (micro's geometric ERROR upstream, the stray `-e`, the uptime guard
      unmeasured). AB-STATUS.md has the detail. (2026-12-08 early, the streaming done, in code: every step of a bench and
      of a PGO build runs through `tee` to its file and the task's log as it is written, its exit code kept in a
      `.rc` sidecar (run.STEP); the fake world streams what a step prints, as tee does; STATUS.md. The three loose ends
      above stay.)
      (2026-12-05: a bench's or a PGO build's step writes its output to its file and into the task's log only when
      it ends, so `wk status` calls a long phase silent after 300 s and stalled after 1800 s (moose's instrumented
      build, 11 min silent); the step should stream to both, `tee` with the exit code kept.)
- [x] **K15. No benchmark on a shared machine** (the person, 2026-12-04: "Ab tasks won't happen on shared boxes").
      `wk bench` is refused on a machine whose conf names a gateway, before any guard is read, naming why; `--force`
      does not cross it. `wk doctor` has no benchmark row there, and the setup gives it no bench role (no JetStream 3,
      no scipy), as samply's. (2026-12-04, STATUS.md.)
- [ ] **K16. Bluetooth off on a Mac** (the person, 2026-12-04: keep it): the setup turns Bluetooth off, reads it back,
      and `wk doctor` reports it; then a `wk bench` A/A before and after records what it changed.
- [ ] **K17. Desktop widgets hidden on a Mac** (the person, 2026-12-04: keep it): the setup sets System Settings' "Show
      widgets: On Desktop" off (`com.apple.WindowManager` `StandardHideWidgets`), reads it back; a `wk bench` A/A
      before and after records what it changed.
- [ ] **K18. Drive the benchmark noise down further** (the person, 2026-12-04: "keep a task to further drive down the
      benchmark noise"). A standing item: find what still moves an A/A (`wk bench`'s own runs and guards.json are the
      evidence), try one measure at a time, adopt it only where an A/A's spread falls, and record each as measured,
      adopted or left. Since 2026-12-04 evening the quiescing itself is K22's (the person: a task owns the machine);
      K18 is what still moves an A/A after it (AB-STATUS.md's list: the build-level A/A first, the first launch after
      a build, App Nap, THP, the boards' temperature and swap, the Wi-Fi's idle load: every device is on the tailnet
      over Wi-Fi, always). Candidates left from before: `kern.maxvnodes` raised, sshd's Developer Tools permission, a
      fixed rest or a cooling pad. (2026-12-07: the boards' list is revised, AB-STATUS.md "Noise and perturbation, revised": K21b-16 to K21b-18 carry it.)
- [ ] **K19. Randomise what biases a measurement** (the person, 2026-12-04: "look into randomizing things like the
      environment vars or code layout to get extra confidence"). A measurement can be biased by the environment's size
      and the code's layout (link order, alignment) in a way no number of rounds averages out. Researched 2026-12-04
      (AB-STATUS.md, K19 and the research record): ASLR stays on everywhere (the per-process layout sample the t-test
      needs; pyperf's rule), no padding or shuffling of wk's own up front; the build-level A/A of K20 (two separately
      built and profiled products of one commit) declares the floor, and only if it shows what the same-build A/A
      does not is lld's `--randomize-section-padding` added per round on Linux and the boards. Q4 answered (N14): ASLR on, nothing more until the A/A asks. (2026-12-07: the design fixed, AB-STATUS.md item 9: `--randomize-section-padding`, one seed per round shared by A and B, the LTO object kept for the relink, seeds counted from σ_L; on a 32-bit kernel the environment's length, Q28.)
- [ ] **K20. Every performance build is a PGO build** (2026-12-05 night, in code: `lib/wk/bench/pgo.py` and the
      presets `jsc-release-pgo` (Linux, the Mac) and `mac-release-pgo`, rows of PRESETS whose `pgo` names the plain
      preset; `wk build` of one queues a task that re-enters wk and runs the three phases: the instrumented build into
      `<products>-gen`, the collection (the guards read first as a benchmark's task reads them, the fixes run; for a
      port, upstream's own `Tools/Scripts/collect-pgo-profiles` of the three plans in MiniBrowser (the person,
      2026-12-05 evening: "PGO when using the upstream collection script is very significant, and works already. You
      shouldn't need to do anything special, it's already shipping"; until then wk ran the plans, moves, merges, combine
      and compress itself): run-benchmark `--generate-pgo-profiles` once per plan, `pgo-profile merge`, `combine`,
      `compress`, with the pinned payloads, `timeout` 7200 and the built-in http server as `--benchmark-custom-options`
      and run-benchmark through lib/wk/bench/pgo_run_benchmark.py (N21); a jsc build's one JetStream 3 run with
      `LLVM_PROFILE_FILE`, merged by llvm-profdata; `llvm-profdata show` of each profile read back as the gate: more
      than wk_pgo_functions functions counted, the top count above zero), the measured build with `--lto-mode=full
      WK_ENABLE_CLANG_PGO_USE=YES WK_COMPRESSED_OPTIMIZATION_PROFILE_FOLDER=<pgo>/profiles/compressed
      ENABLE_USER_SCRIPT_SANDBOXING=NO` (Xcode: the Copy Profiling Data phases' sandbox declares arm64e and x86_64
      inputs alone) or `-DLTO_MODE=full -DUSE_PGO_PROFILE=ON -DPGO_PROFILE_PATH=` with lld and `-z now` (CMake, N19);
      `wk bench` measures the PGO preset by default. (2026-12-06, K21b-7: the one task is now three `--after` tasks,
      `<ws>:build:<preset>:gen`, `:collect` and `:use`, each re-entering wk and reading its phase from its own label;
      the measured build's `wk-built` ends with the profile's sha256.)
      **Live on moose, 2026-12-05 04:55: jsc-release-pgo BUILT end to end** (task 14 at 8f088915, after six tries
      that each found one thing: the re-entry barrier, Swift's refusal of the PGO flag (N18), `%c` in the profile
      name, pgo-profile's three frameworks, summarize's empty output, ld.bfd under LTO; STATUS.md has each): the
      collection 177 s, the profile 23722 functions, the measured build 35 min of which the full-LTO link about 30
      on one core.
      Left: the `browser` guard (WebGL, GPU process, rAF rate) before a collection; done 2026-12-06 (K21b-7): the
      profile's sha in `wk-built`, `wpe-release-pgo` with K21b: WPE's own procedure (Lauro Moura, Web Engines Hackfest 2026; STATUS.md 2026-12-05
      evening) is the jsc path's commands with run-benchmark's `minibrowser-wpe` driver: `LLVM_PROFILE_FILE`, the
      browser ended by SIGTERM with bwrap sandboxing off, `llvm-profdata merge` per plan and weighted across them
      (MotionMark 0.6), `-DUSE_PGO_PROFILE=1 -DPGO_PROFILE_PATH=`. **Live, not run:** jsc-release-pgo on tolken waits on the lid; on moose it is the
      next live step.) (the person, 2026-12-04: "all perf builds should be pgo builds
      (the previous version of wk did this)"). The previous tree's `mac-release-pgo` (main's `build/mac-pgo.sh` and
      README.md: an instrumented build, `Tools/Scripts/collect-pgo-profiles` driving the benchmarks, the profile merged
      by `Tools/Scripts/pgo-profile`, then the measured build with it) is the model, rebuilt on upstream's scripts as a
      wk preset; `wk bench` measures PGO builds by default, and a profile's validity is checked and shown in the
      summary. On Linux, upstream's PGO options (`USE_PGO_PROFILE`, `ENABLE_LLVM_PROFILE_GENERATION`) likewise.
      Designed 2026-12-04 (AB-STATUS.md, K20): presets `mac-release-pgo` (Xcode) and `jsc-release-pgo` (CMake, Linux
      and the Mac), one task of three upstream phases, the collection guarded as a browser suite is, a profile per
      arm, `pgo-profile summarize` and the profile's sha in the products; a plain `build-webkit --release` carries no
      profile at all (the open-source tree checks in none), so without K20 mac-release measures code Apple never
      ships. N15 optional (wk reads the profile directory itself). Q2, Q3 and Q10 answered (N14): full LTO, otherwise upstream's defaults.
- [ ] **K21. A/B runs scheduled across several machines** (the person, 2026-12-04: "Make sure that the A/B track also
      includes scheduling AB runs across multiple machines"). One A/B request (two refs or workspaces, the suites)
      becomes builds and `wk bench` runs on each machine named, each queued in that machine's own pueue, with one
      summary that gathers every machine's upstream result and guard readings, and logs a failure on any one without
      losing the others. Design first, for the person: what one overnight run across the Mac, a Linux server and the
      Raspberry Pi 5, 4 and 3 looks like, with PGO builds (K20): where each arm is built (a Pi cannot build WebKit
      itself: cross builds, and where their PGO profiles are collected), what runs where and in what order, how long
      each part takes and whether it fits a night, what the morning's report shows, and what the boards need that
      the fleet does not have yet (DESIGN.md's Pass 2 is the earlier sketch). Shared machines never run benchmarks
      (K15). Designed 2026-12-04 (AB-STATUS.md, K21): each target's work is one chain in its own pueue, queued with
      pueue's `--after`; no CI tool; K21a `wk ab <name> <ref-a> <ref-b> --on <machines>` loops the machines through
      `--on` and `wk ab --wait` composes the morning's report from their run directories; K21b (rewritten the same
      night on the person's answer: the Pi 3, 4 and 5 exist, both Yocto and Buildroot images must work, 32- and
      64-bit on the Pi 4 and 5, the full browser and the jsc cli on every board, all on Wi-Fi) a board is a
      `kind=board` machine with `builder=` and `image=`, booting a Yocto image of upstream's `Tools/yocto` or a
      Buildroot image of WPE's fork, its WebKit cross-built on moose through `cross-toolchain-helper` as a slot
      (`wpe-release`, `wpe-release-pgo`), two slots on one image and no reboot in an A/B, run-benchmark on the
      builder driving the board through an adaptation of upstream's manual and WPE MiniBrowser drivers (sent
      upstream; nothing of wk's on the board), the old tree's boot drivers ported as `wk board boot`, an image a
      workspace's `wk build` of an image preset (Yocto rpi5 first). Q5 to Q13 answered (N14); pending N16. **K21b rewritten 2026-12-06** (AB-STATUS.md): the
      matrix read from upstream's `Tools/yocto`, the WPE fork, upstream Buildroot and the 2.46 to 2.54 branches (PGO
      exists on 2.52 and main only; 32-bit ToT is CLoop; Buildroot is GCC-only, so never PGO, and caps below ToT); the
      old tree's record corrected (PGO ran once, on the Pi 5; no board A/A ever); the image's additions as upstream's
      image-extras fragments and its identity upstream's version file; run-benchmark on the board as upstream's Pi 4
      perf bots run it (revising Q13); a board's PGO build as three tasks across moose's groups; the board's noise fixes
      and readings from the record and the literature. Q14 to Q22 answered the same day (N23): PGO on 64-bit only,
      32-bit at 2.46 and 2.52 and never ToT, the Pi 5 32-bit by a derived target, the Pi 3 every suite on zram,
      run-benchmark on the board, three tasks a PGO build everywhere, builds serialised with buildbox4 as a second
      builder, 2.46 from `webkitglib/2.46`; Buildroot for the Pi 3 and 4 (no Igalia Buildroot repository is alive:
      Q24). Q23 (the Pi 4's boot path) and Q24 (which Buildroot) open.
- [ ] **K21a (in code 2026-12-05 night): `wk ab <name> <ref-a> <ref-b> [--machines tolken,moose] [--suites js3,sp3]
      [--rounds N]`** (`lib/wk/cmd/ab.py`): on each server two workspaces `<name>-<machine>-a/-b` made and checked out at
      their refs (`wk new`, `wk enter -- git checkout --detach`), the suites' PGO presets built for both arms (`wk build
      --detach`), and a bench of A against B per suite the kind has (`wk bench --against --detach`), each typed on that
      machine, queued at once in its one-slot queue: the products guard waits on a build of the preset queued ahead
      (`guards.built`), so the chain queues before the builds end. `wk ab <name> --wait` waits for each machine's chain
      (`wk status <ws> --wait` there) and prints the report, per machine and suite, from `wk bench <ws> <suite> --last`
      (new: the latest run of that suite); `--last` prints it without waiting; exit 1 where a machine failed or a suite
      ended NOT MEASURED, NOT RUN or FAILED. `--machines`, not `--on`, which is wk's own forwarding flag. Left: the
      build-level A/A's summary beside each result (once one exists). **Live, not run:** the A/A `wk ab aa <sha> <sha>
      --machines tolken,moose` waits on N17 (the lid) for tolken; moose alone is possible once its setup passes.
      Bug (tolken, 2026-12-06 13:08): `wk build <ws> mac-release-pgo --detach` was refused as busy behind the same
      workspace's jsc-release-pgo, so `wk ab --suites js3,sp3` stopped with only the jsc builds queued; fixed the same
      day: `wk build` refuses only the same preset twice and queues another preset behind the workspace's running one.
      Typed again (the person, 2026-12-06: "You shouldn't do anything manually!"), `wk ab` is the same A/B: a
      workspace its machine's `wk ls` lists as ready is not made again, only checked out at its ref again (forced, for
      wk's patches), and the builds and benches are queued as before (in code 2026-12-06, tests/test_ab.py).
      Each ref is pinned at submission (the person, 2026-12-06: "we should make sure that wk takes a specific commit to
      test, so that pushing to a branch can't invalidate a result"): resolved once by `git rev-parse --verify
      <ref>^{commit}` in the first machine's A workspace after `wk new`, printed `a: <ref> = <sha>`, every machine
      checked out at the sha; a ref that resolves to nothing ends `wk ab`; the report names each workspace's HEAD
      (in code 2026-12-06, tests/test_ab.py).
      Bug (tolken, 2026-12-06): typed again while a workspace's mac-release-pgo ran, `wk build --detach` exited 2 (the
      same preset twice) and `wk ab` stopped with the benches unqueued; fixed the same day: exit 2 of a build `wk ab`
      wants is that build, kept ("<ws>: <preset> is already building: kept"), and the chain goes on. Likewise a bench:
      one of A's that `wk status <a> --json` there lists as queued or running is kept ("<ws>: bench <suite> is already
      queued: kept"), not queued twice (tolken's queue, 2026-12-06; in code the same day).
- [x] **K21c. `wk ab` keeps a build that is done and recorded** (2026-12-08 early, in code, the first half: `wk build` of a PGO
      preset whose measured products' `wk-built` is complete (the profile's line) and of HEAD with wk's patches, and for a
      board held by the slot to the byte, ends "built already ... nothing queued" with exit 0, so a re-typed `wk ab` queues
      its benches with no build ahead; tests in test_pgo.py and test_pgo_board.py; STATUS.md. The second half the same night: a
      chain typed again resumes at `collect` where the instrumented products stand of this commit, at `use` where the
      collection's profile is recorded of those products (`collected`, written at the collection's end); tests in
      test_pgo.py.) (2026-12-07 02:00, found live: each re-typed `wk ab aa ...`
      on tolken re-queued every PGO build of both arms, done ones included, since a PGO build "runs all three phases
      again" (adf34348's docstring) and `wk ab` keeps only what is queued or running; a night's chain re-typed after one
      failed phase costs the whole chain again, about four hours). Do: `wk build` of a PGO preset whose measured
      products' record (`wk-built`: the commit, the preset, the patches, the profile's sha) matches the workspace's
      HEAD and wk's patches ends at once, "built already", queuing nothing (the plain presets keep upstream's
      incremental build); `wk ab` then types it and prints "kept". A phase that failed leaves no complete record, so
      the chain re-runs from its first phase; resuming at the failed phase (gen's products and collect's profile
      recorded and matching) is the second half of this item. Tests against the fake world and the record.
- [ ] **K22. A benchmark task owns the machine** (the person, 2026-12-04 evening: all tasks may set the governor or
      do whatever they need for exclusive use of the hardware; the planner locks out other tasks; aggressive
      quiescing, confirmed repeatedly between runs so nothing falsifies the results). (2026-12-04 night, in code: the
      lockout, `Command.runs` and `dispatch.owned`: enter, run, samply, ai, new, sync and doctor refused while a
      bench task runs on the server, naming it, `--force` crossing; the confirmation between legs is K12's reading
      after every leg. The Mac's quiescing, read on tolken 2026-12-04 night through a task: the logged-in session
      holds no launch agent of the user's but wk.pueued and ssh-agent (448 of Apple's, which SIP keeps, K18's
      measurement if ever), and Time Machine has no destination, now a guard, `time machine`. Left: the Linux and
      board fixes, below, with K21's moose and K21b.) Lockout: while a bench or a
      collection runs, every wk command that would run a process on that machine is refused naming the task
      (`--force` crosses). Quiescing by the task at its start, each a guard with a `fix` read back and restored at
      the end: Linux's governor at `performance` with min = max, `irqbalance` and the system's timers stopped, every
      slice but `wk.slice` confined to housekeeping cores with `AllowedCPUs=`, swap off, THP fixed; the Mac's
      supported quieting (Time Machine off, no iCloud, the launch agents a `bootout` really stops), never `SIGSTOP`;
      a board's foreign processes killed, clock pinned, cache cleared. Confirmed at the start, after every leg (K12)
      and at the end, with `dmesg` since the leg's start on Linux and a board; a drifted reading voids the leg and
      re-applies, a second ends the run. AB-STATUS.md has the design. Needs K12. Before K20's collection on the Mac.


**K21b, the items (2026-12-06, from AB-STATUS.md's K21b; the person's answers folded in; one commit each, in order).**
Rules of this track: the board runs upstream's scripts and nothing of wk's; every step is an upstream command the
task runs; the fake world (`tests/world.py`) gets a board and the helper as stubs, as it has pueue and ssh; no live
claim without a board (N16).

- [x] **K21b-1. Boards in the fleet.** (2026-12-06: `kind=board` in conf.py, the three confs, setup, install and `--on` refused, `machine ls` rows; not run on a board.) Where: `lib/wk/core/conf.py`, `lib/wk/core/fleet.py`, `machines/rpi5.conf`,
      `rpi4.conf`, `rpi3.conf`, `lib/wk/cmd/machine_ls.py` and whatever lists kinds. Do: `kind=board` with `builder=`
      (a Linux server's name, required), `image=` (an image preset's name, required), `arch=` (`arm64` or `armhf`),
      `user` root by default; a board holds no workspace, has no driver, is set up by its image alone (`wk machine
      setup <board>` refused naming `wk build <ws> <image>` and the flash), is checked by `wk doctor --on <board>`
      (K21b-6's rows) and listed by `wk machine ls` with its builder and image. Done: the confs parse and a board
      without builder= or image= is refused naming the key; `machine ls` shows the rows; selftest.
- [x] **K21b-2. Image presets.** (2026-12-06: the four presets, one task of upstream's helper with wk's fragments and two recipes, wk-built; the SDK workdir stays the helper's, the Yocto caches in the wk home; no bitbake run, STATUS.) Where: `lib/wk/webkit/__init__.py` (a `YOCTO` system), `lib/wk/cmd/build.py`,
      `lib/wk/bench/yocto/*.conf` (the fragments), `tests/`. Do: `image-rpi5-64`, `image-rpi4-64`, `image-rpi4-32`,
      `image-rpi3-32` (targets `rpi5-64bits-mesa`, `rpi4-64bits-mesa`, `rpi4-32bits-mesa`, `rpi3-32bits-mesa`), built
      on a Linux server by one task in the build group that copies wk's fragments into the checkout's
      `Tools/yocto/image_extras/` (untracked files; `pgo.conf`: compiler-rt's `profile` PACKAGECONFIG for the SDK and
      the image; `tailscale.conf`: the package and a one-shot join unit that reads an auth key from a file on the boot
      partition and removes it; `bench.conf`: chrony, the watchdog unit (`/run/wk-keep-running`), the governor at
      performance, swap off, zram on the Pi 3's, `perf_event_paranoid` -1, Wi-Fi power save off, Bluetooth off, and
      the board's `config.txt` pins of AB-STATUS K21b) and runs `Tools/Scripts/cross-toolchain-helper
      --cross-target=<t> --image-extras tailscale+bench --build-toolchain` then `--build-image`, in the SDK
      container, the SDK's workdir under the wk home's cache keyed by target and upstream's hash (read the helper for
      how its workdir is placed; two workspaces at one Tools/yocto share it, and the board's running image's hash names
      the SDK a cross build uses), the `.wic.xz`, `.wic.bmap` and `.tar.xz` under the workspace's `build/`,
      `wk-built` recording the target, upstream's version line and the files. Wi-Fi credentials and the join key are
      never in the image: both are files the person puts on the boot partition at flash time (as the Mac's join line,
      N5), named in `wk build`'s last lines and `--help`. Done: the argv, the fragments' placement and `wk-built`
      against the fake world; the syntax of each fragment read back by a test that runs bitbake's parser is not
      available, so the fragments are proven by the first live image (STATUS). Live: `image-rpi5-64` on moose.
- [x] **K21b-3. The cross build.** (2026-12-06: `--on <board>` typed on the builder for a command that declares it, `wpe-release` built by build-webkit `--cross-target` into `build/WPE/Release_<target>/`, wk-built with the SDK's version line; not run, STATUS.) Where: `lib/wk/cmd/build.py`, `lib/wk/webkit/__init__.py`, `lib/wk/tasks/sizing.py`.
      Do: `wk build <ws> wpe-release --on <board>` runs on the board's builder as `build-webkit --wpe --release
      --cross-target=<the board's image's target>` through the helper in the SDK of the image the board runs
      (K21b-2's cache), jobs sized as `sizing` does, products under the helper's layout, `wk-built` naming the target;
      `gtk-*`, `jsc-*` and `mac-*` refused for a board. Done: the argv against the fake world; a board whose builder
      is not this server forwards as `--on` does. Live: on moose for the Pi 5, timed (STATUS, the K21a table).
- [x] **K21b-4. `wk board boot <board>` and the `image` guard.** (2026-12-07: its narrowing, one image per medium and no boot selection, is undone by K21b-14 and K21b-15, AB-STATUS.md "Media, remote flashing and recovery"; the command keeps its wait and hold. 2026-12-06: the command on the builder, every board waited for (the Pi 5 like the others since the evening: its SD card, no workstation, no mailbox); the `image` row of `wk doctor --on <board>`; not run on a board, STATUS.) Where: a new `lib/wk/cmd/board_boot.py`,
      `lib/wk/bench/guards.py`. **Narrowed** (the session's lead agent, 2026-12-06, within the person's "either is
      fine, you should decide"): each board's medium is its bench image whole, which hosts every WebKit version, so the
      boards need no boot selection (any reboot is the same image; an image change is a bmaptool reflash), and no
      tryboot, rescue or `os_prefix` is built. Do: every board waited for (the Pi 5's mailbox one-shot to its workstation
      deleted 2026-12-06, the person: it "should look like the other pi's"); waited for over the tailnet up to `wk_boot_wait`,
      then `/usr/share/cross-target-info-version` read back: the `image` guard, a `wk doctor --on <board>` row, read
      before a bench and at every leg (K21b-6). `/run/wk-keep-running` is written by `wk board boot` and held by a bench
      or a collection task; the watchdog reboots without it. Done: the commands per board and the wait against the
      fake world; the doctor row ok, bad and unknown. (A bench refused on the wrong image is K21b-6's, with `--on <board>`.)
- [x] **K21b-5. The slot.** (2026-12-06: the cross build's own task deploys it from the builder, `.part` checked by `sha256sum -c` then moved; `manifest` beside `wk-built`; slot.py's path and environment; the `binary` row of `wk doctor --on <board>`; not run on a board, STATUS.) Where: `lib/wk/bench/` (a `slot.py`), `guards.py`. Do: a cross build's `bin` and `lib`
      with a manifest (sha256 per file, the commit, the preset, the profile's sha) tarred over ssh to
      `/var/wk/slots/<ws>-<preset>/`, `sha256sum -c` on the board, two slots on one image; the `binary` guard reads the
      running WPEWebProcess's executable and mapped libWPEWebKit against the manifest at every leg. Done: the
      commands and the refusal of a mismatched manifest against the fake world.
- [x] **K21b-6. `wk bench <ws> <suite> --on <board>`.** (2026-12-06: the task on the builder in the board's group, upstream's run-benchmark, cli.js and run-jsc-benchmarks --remote typed from there, the board's guards with fixes and restores, the lockout the board's; not run on a board, STATUS.) Where: `lib/wk/bench/suites.py`, `run.py`, `guards.py`,
      `lib/wk/cmd/bench.py`, the bench role. Do: a task in the builder's group `<board>` (one slot, made by the setup);
      a leg of sp2, sp3 and motionmark is `run-benchmark --browser minibrowser-wpe --plan <p> --local-copy <payload>
      --output-file <json>` run over ssh on the board from the workspace's `Tools/Scripts` synced there (rsync of
      Tools, the payloads once, as the bench role pins them), MiniBrowser from the slot on the image's weston, the
      JSON pulled back; js2 and js3 `cli.js` in the slot's jsc over ssh; micro `run-jsc-benchmarks --remote`;
      compare-results on the builder; the alternation and the void rules of K12 unchanged. The guard rows for a board
      (AB-STATUS K21b, Noise): governor and the real clock, the throttle's sticky bits, temperature, the clock
      (chrony waited for, chronyd stopped and restored), swap, foreign processes, the cache cleared, display 1080p60,
      gpu, binary, image, MemAvailable, dmesg; K22's fixes and readings through the same reader over ssh; the Pi 3's
      JetStream wasm SIMD subtests excluded where either arm is 32-bit. Done: the steps of a 3-round A/B on a board,
      the guards' commands and readings, the group, against the fake world. Live: the Pi 5, each suite alone, then
      the same-build A/A at 5 rounds (the floor), each measured in STATUS.
- [x] **K21b-7. `wpe-release-pgo` for a 64-bit board, and every PGO build as three tasks.** (2026-12-06: three `--after` tasks on every machine, each reading its phase from its own label; the board's collection in its group, legs on the board, merged by the SDK's llvm-profdata through the helper; a 32-bit board refuses; the bench's default per arch; not run, STATUS.) Where: `lib/wk/bench/pgo.py`,
      `lib/wk/cmd/build.py`. Do: K20's one task becomes three `--after` tasks (instrumented in `build`, the collection
      in the board's group on a board and in `build` elsewhere, measured in `build`), each re-entering wk for its
      phase; a board's collection is the slot of `-gen` deployed, the board's suites' legs at count 1 with
      `LLVM_PROFILE_FILE=/var/wk/pgo/%m_pid%p.profraw`, the `.profraw` pulled back, merged by the SDK's llvm-profdata,
      the gate as K20's plus the file count against the processes; a 32-bit board refuses the preset. Done: the three
      tasks' argv and dependencies for the Mac, moose and a board against the fake world; the existing PGO tests
      pass. Live: the Pi 5, PGO against plain measured once, then the build-level A/A.
- [x] **K21b-8. `wk ab` with boards.** (2026-12-06: a board's chain typed on its builder with `--on <board>`, boards only when named; a bench queued `--after` the builds of its preset it finds ahead, on every machine; the report from the builder; not run, STATUS.) Where: `lib/wk/cmd/ab.py`. Do: `--machines` takes boards; the chain per board
      on its builder with `--after`; the report reads the board's run directories on the builder. Done: the chain's
      argv for a board; one night's A/A with the Pi 5, tolken and moose.
- [x] **K21b-9. The rest of the matrix.** (2026-12-06: the three parts below, one commit each; nothing built or run.) The Pi 5 32-bit: a target derived in the workspace's `Tools/yocto` as the old
      tree's (lib32 multilib, the 4K kernel, `bcm2712d0.dtbo`, `os_check=0`, the glibc header), `image-rpi5-32`;
      then the Buildroot images for the Pi 3 and the Pi 4 (WebPlatformForEmbedded/buildroot, branch `wpe`, the old
      external's defconfigs, in its own container, Q24); then buildbox4 as a second cross builder (Q17: `SDKMACHINE`
      x86_64 through Yocto's sstate mirror from moose, measured). Each its own commit when reached.
      - [x] 1. `image-rpi5-32` (2026-12-06: wk's patch 0002 adds the target `rpi5-32bits-mesa` to the checkout's
        Tools/yocto, applied by the image's task as by every build; the four fixes in its local.conf; no image built, STATUS.)
      - [x] 2. `image-rpi3-32-buildroot` and `image-rpi4-32-buildroot` (2026-12-06: the fork at d8ce43b0 in a container
        the task makes with the host's podman, wk's external tree, the checkout's WebKit by WPEWEBKIT_OVERRIDE_SRCDIR;
        no image built, the bench side not built, STATUS.)
      - [x] 3. buildbox4 as a second cross builder (2026-12-06: `builder=moose,buildbox4`, the one conf addition, flagged
        for the person; `wk build --on <board>` typed on a second builder builds there, its SDK from nothing; `wk ab`'s
        chain unchanged, AB-STATUS Q25: arm b on buildbox4 needs its products moved to moose and the board; STATUS.)
- [x] **K21b-10. No PGO before 2.52** (the person, 2026-12-06 evening: "Do not apply pgo to 2.46, only to 2.52 onward";
      in code the same evening, STATUS): a PGO preset on a checkout without upstream's CMake PGO (94556bd2) refused naming
      the plain preset; `wk ab` measures the plain presets on both arms where either lacks it.
- [x] **K21b-11. `wk status` shows what a task waits for** (the person, 2026-12-06 evening: "How can I see in wk status
      what depends on what?"; in code the same evening, STATUS): `after <label>, ...` from pueue's dependencies.
- [x] **K21b-12. `wk stop --tasks` removes queued tasks with their dependants** (found live on tolken, 2026-12-06 17:45;
      in code the same evening, STATUS): every queued id in one `pueue remove`, as pueue 4.0.5 allows.
- [x] **K21b-13. The thermal guard waits while a task of wk's runs** (found live on tolken, 2026-12-06 17:50; in code the
      same evening, STATUS): as the cpu guard, WAITS before queuing; the task's start rests, then reads it as before.


**K21b, continued (2026-12-07; the person: the dual medium is for remote flashing and recovery, completely automated,
one simple mechanism for every board, upstream's tools; AB-STATUS.md's "Media, remote flashing and recovery" and "Noise
and perturbation, revised" of that date are the design; Q26 to Q32 there are the person's; the research record names the
sources). Rules of the track stand: nothing of wk's on a board but upstream's scripts and the one `wk-ab` script, no
live claim without a board.**

- [x] **K21b-14. The `ab` image fragment: every board's image is two slots and the firmware's one-shot `tryboot`.** (2026-12-07
      evening, in code, the Yocto images: `lib/wk/bench/yocto/ab.conf`, `wk-ab.wks`, `wk-ab.bb`, `wk-ab.sh`; the extras
      `tailscale+bench+ab`; every companion `wk-<fragment>.*` placed and named by sha256; the script's verbs run by sh in
      tests/test_image.py; STATUS.md. Narrowed on the way, within the item: slot a is the boot partition's root and slot b
      its `b/` (upstream's boot-file list untouched, no `a/`), and the Buildroot images' part is K21b-14b, since it is a
      genimage layout, a package and a firmware bump of the fork's own. Live: the first image with the fragment, N28.)
      Needs N28. Where:
      `lib/wk/bench/yocto/ab.conf`, `wk-ab.wks`, `wk-ab.bb` (the script `wk-ab`, `cmdline-a/b.txt`, systemd's
      `RuntimeWatchdogSec=30s`, the `wkdata` mount and what moves there: tailscale's state, the Wi-Fi network, the
      hostname, journald persistent, `/var/wk`), `tailscale.conf` (the state on `wkdata`), `bench.conf` (its
      `CMDLINE_ROOT_PARTITION:raspberrypi4` line goes; `panic=10`; `kernel_watchdog_timeout`; `os_prefix=a/`), `lib/wk/cmd/build.py` (`image-*` presets name `tailscale+bench+ab`; `--help`'s first flash: the whole
      `.wic.xz` by bmaptool once, then never), `tests/test_image.py`. Do: the layout of AB-STATUS.md (MBR, four primary partitions: p1 `boot` with the
      firmware blobs, `config.txt`, `tryboot.txt`, `a/` and `b/`; p2/p3 `root-a/b` fixed size; p4 `wkdata`), the boot
      files under `a/` and `b/` by `IMAGE_BOOT_FILES`' `src;dst` form, `os_prefix=a/`, `wk-ab slot|try|commit` (the
      file-level form: `try` writes `tryboot.txt` from `config.txt` with the other prefix);
      the fragment names its companions' sha256 at its end as tailscale.conf does. The Buildroot images (K21b-9, kept: Q29) take
      the same layout and files through genimage and post-image, with the rpi-firmware bump in wk's external tree. Done: the fragment's placement,
      the preset's extras and `wk-built` against the fake world; the script's three verbs against a fake
      `/proc/device-tree` and a temporary `config.txt` (a test that runs it with sh). Live: AB-STATUS.md's steps 1 to
      4 on the Pi 5 (the fallback with no image change, the panic, the hang, a real update), then the Pi 4 and the Pi 3
      (its step 2 is the Pi 3's one-shot flag under bootcode.bin, which the documentation states and nobody in the
      record has measured; the Pi 4's step 2 answers the old tree's note that one board kept the flag).
- [ ] **K21b-14b. The Buildroot images' two slots** (the same layout and verbs on the WPE fork's images, K21b-9; Q29 kept
      them, last). Needs K21b-14 live on a Yocto board. Where: `lib/wk/bench/buildroot/` (a `genimage` configuration of
      wk's with the four partitions in place of the fork's `genimage-raspberrypi*.cfg`, `board/post-image.sh`, a package
      `wk-ab` installing the same script and units, the defconfigs; `package/rpi-firmware` overridden to a release that
      has the one-shot flag, since the fork's 2020 one lacks it and never booted the rev 1.4 Pi 4). Do: the same script,
      the same partition names, the same `wk board flash`. Done: the external's files against the fake world's build.
      Live: the Pi 3's Buildroot image through AB-STATUS.md's steps 1 to 4.
- [x] **K21b-15. `wk board flash <board> <ws>`: an image reaches a board over the tailnet, is tried, verified and
      committed, or the board stays on its image.** (2026-12-07 night, in code: `lib/wk/cmd/board_flash.py`, the task in
      the board's group re-entering the command, WRITE typed on the board, the two waits, the commit and the hold; `wk
      board boot` names the slot and refuses to hold a tried one; tests/test_board_flash.py, sixteen cases against the
      fake world; the `timeout` bound is K21b-19's; STATUS.md. Not run: WRITE on a board, which the first live steps
      prove.) Needs K21b-14. Where: a new `lib/wk/cmd/board_flash.py`,
      `lib/wk/cmd/board_boot.py` (the slot and the commit in its line; an uncommitted slot refused a hold),
      `lib/wk/bench/guards.py` (the `image` row reads the slot too), `tests/test_board_boot.py`, a `test_board_flash.py`.
      Do: a task on the builder in the board's group, under `timeout --kill-after=60 <wk_flash_wait>`: the booted
      slot asked (`wk-ab slot`, a tried boot refused), the workspace's built `.wic.xz` (the bytes a person flashes; its
      target the board's) rsynced to `wkdata`, then on the board, as the guards' scripts are typed: decompressed sparse
      there, its partition table read (`sfdisk -d`), its first root partition copied with `dd` into the other slot's
      root partition and both read back by sha256, its boot partition loop-mounted and the OS files (the kernel, the
      device trees, overlays with a README, cmdline.txt with the slot's `root=`) copied into the other slot's place on
      the boot partition, synced; `wk-ab try`, the wait of `wk board boot`, the booted slot
      (the tried one), the flag and upstream's version file read back, `wk-ab commit`, the hold. Any step failing ends
      the task with the log's last lines and the board on its old image (the watchdog's reboot returns an uncommitted
      slot by itself). Not queued by `wk ab`: an A/B runs on the image the board has and never reboots it. A changed firmware blob
      (the shared files) is refused naming it (N28's way). Done: the steps' argv and the four refusals (no answer, the
      old slot answered, another hash, a firmware change) against the fake world, whose board gets two slots. Live: AB-STATUS.md's step 3 on each board, the transfer and write times in STATUS.md
      (the K21a table gets a row).
- [x] **K21b-16. The board's noise fixes and readings, revised** (AB-STATUS.md, "Noise and perturbation, revised",
      items 1 to 3 and 7). (2026-12-07 night, in code: the Pi 3B+ at 1200 MHz in both images' config.txt; the temperature
      band between legs (`wk_leg_temp` 55, BAND 2, after a leg alone); the warm-up legs 0-B 0-A on a board, read and
      discarded; every board leg under `perf stat` with the clock it ran at read back and kept; the `activity` row; the
      Pi 4's boost left as it is (1500, read in K18); tests in test_bench_board.py; STATUS.md. Not run: perf's counters on
      each model's PMU, the band's target against a real Pi 5, BusyBox's awk on /proc/interrupts.) Needs K21b-15 (a live board). Where: `lib/wk/bench/guards.py`, `run.py`,
      `bench.conf`. Do: the Pi 3B+ at `arm_freq=1200` (Q30, decided); the Pi 4's boost read, not assumed; each leg wrapped in
      `perf stat -e cycles,task-clock` counting, the effective clock in `guards.json` and the summary; `measure_clock
      core` and `v3d` at each leg's end; the rest guard's board form a temperature band (±2 °C of a per-board target,
      waited for, bounded); one discarded warm-up leg per arm (B A) at a run's start and after any pause or reboot;
      the describing readings per leg (`/proc/interrupts` deltas, `pswpout`, `pgmajfault`, `allocstall`, PSI memory,
      the journal since the leg's start), kept and printed, never voiding; the voids as they are. Done: each reading
      and fix against the fake world; the warm-up leg in the run's plan. Live: the same-build A/A at R 6 on the Pi 5,
      before and after (STATUS.md).
- [x] **K21b-17. The image's noise lines** (items 8). (2026-12-07 night, in code: a board leg's TMPDIR on tmpfs (upstream's
      linux driver gives each launch a fresh HOME under it, so the browser's cache and data never touch the card), THP
      at madvise by a tmpfiles.d line, MotionMark's explicit 60 fps plan on every machine, the `firmware` row (the
      firmware, the bootloader, the kernel and its page size, the command line, THP) read by the doctor and kept with
      every run; the journal persistent on wkdata since K21b-14; MiniBrowser fullscreen is upstream's WPE driver's own
      flag on both arms, and a compositor mode line is not written: the display guard already requires the plug's
      1080p60; STATUS.md.) Needs K21b-14. Where: `bench.conf`, `wk-bench.bb`. Do: the
      browser's cache and data directories on tmpfs, THP `madvise`, `weston.ini` `mode=1920x1080@60`, MotionMark's
      `60fps` plan and MiniBrowser fullscreen in both arms (`suites.py`), journald persistent on `wkdata` (K21b-14), the
      firmware, bootloader, SDRAM config and page size read into the bench's record. Each a line, read back by `wk
      doctor --on <board>`'s rows where a row exists. Live: the A/A of K21b-16 before and after.
- [x] **K21b-18. The arms alike, the order drawn, the unit read** (items 4 to 6, 10; the Mac and moose too where it
      applies). (2026-12-08 early, in code: every slot's path 40 characters (padded; a longer name refused); each pair of
      rounds drawn AB BA or BA AB from the run's name, an odd last round drawn alone, on every machine, the legs' order
      in the log; `wk_bench_rounds` 6 (even); on a 32-bit board one environment variable of a random length per leg;
      the method for agents gains the reading rule and the even rounds; a count below 2 is never typed by wk (the
      plan's own count, upstream's); odd rounds are not refused (a smoke A/B at 1 round, and micro interleaves itself);
      STATUS.md.) Needs K21b-16. Where: `lib/wk/bench/slot.py` (a slot's path a fixed-length name),
      `suites.alternating` (each pair of rounds ABBA or BAAB at random, R even, `--rounds` odd refused naming it), `lib/wk/cmd/bench.py` (`--help`'s method for agents: the reading rule of noise item 10; the report stays upstream's
      compare-results output, Q32), `run.py` (a 32-bit board's leg gets one environment variable of random length,
      Q28; a browser suite's count below 2 refused, Q31), `tests/`. Done: against the fake world.
      Live: the Pi 5's A/A re-read; tolken's and moose's unchanged but for the order.
- [x] **K21b-19. The orchestration conventions** (the record of 2026-12-07: pueue kept, nothing added). (2026-12-08
      early, in code: every task in a board's group under coreutils' `timeout --kill-after=60` (a bench or a collection
      `wk_board_task_wait` 6 h, a flash `wk_flash_wait` 1 h), an image build queued with pueue's `--priority 10` (first
      among the ready, nothing preempted), the ssh keep-alives as they already were; the fake daemon parses add's
      options generally and orders the ready by priority; STATUS.md. Not run: a board unplugged during a bench.)
      Needs nothing. Where: `lib/wk/core/machine.py` (ssh `BatchMode`, `ConnectTimeout=10`, `ServerAliveInterval=15`,
      `ServerAliveCountMax=4` on every board command), `lib/wk/tasks/` (every task in a board's group under
      `timeout --kill-after=60`, the bound per kind: a flash `wk_flash_wait`, a collection and a bench their suite's
      cost at the rounds asked, times two), `lib/wk/cmd/build.py` (an image build `--priority 10` in the build group:
      it starts first among the ready, never preempts), `lib/wk/cmd/status.py` (`after <label>` as it is). Done: the argv against the fake world. Live: a board unplugged during a
      bench fails its task at the bound and its group alone, the other boards' chains unmoved (STATUS.md).

- [ ] **K21b-20. buildbox4 as a second cross builder, for real** (the person, 2026-12-07, Q25: "otherwise it will take 12
      hours to do all the builds right? It can come after you test one build with moose"). Needs the first cross build
      on moose timed (AB-STATUS.md's live step 5). Where: `lib/wk/cmd/ab.py`, `lib/wk/tasks/`, `machines/buildbox4.conf`.
      Do: a board's arm b built on buildbox4 by a proxy task in a `build-buildbox4` group on moose (one slot): `ssh
      buildbox4 wk build --detach` there, `wk status --wait` there (its exit the proxy's), the products rsynced to moose
      through the gateway, then the deploy as from moose; moose's queue holds the whole graph. Done: the chain's argv
      with two builders against the fake world. Live: a two-board night, the builds' wall time against the serial one
      (STATUS.md's table).


**K21b, corrected (2026-12-07 evening; the person: "I'm not flashing the pi, wtf? I told you, we need to be able to do this
in an automated way! Our A/B testing needs to be able to test whole images, not just WebKit versions"; AB-STATUS.md's
"Media, remote flashing and recovery" of that evening is the design; Q33 to Q36 are the person's). The morning's K21b-14
and K21b-15 stand as code and are reworked by these, not rewritten from nothing.**

- [x] **K21b-21. The partition-level layout and the one-shot script.** (2026-12-07 evening, in code: the wks of seven
      partitions, autoboot.txt and the three cmdlines deployed with the boot files by wk-ab.bb (WK_DISK per machine), the
      [boot_partition=N] filter in config.txt, `wk-ab slot|boot a|b`; `wk board flash` and `wk board boot` read the slot
      with no state; tests; STATUS.md. Live: the image on moose, next.) Needs nothing. Where:
      `lib/wk/bench/yocto/wk-ab.wks` (p1 `boot-r` active, p2 `boot-a`, p3 `boot-b`, each `--source bootimg-partition`;
      the roots r, a, b of fixed size, all the rootfs; `wkdata`), `wk-ab.bb` (`autoboot.txt` with `boot_partition=1`
      deployed to p1 alone and the three cmdlines, one root each, through `IMAGE_BOOT_FILES_label-boot-r/a/b`; the
      units as they are), `ab.conf` (`panic=10`, `kernel_watchdog_timeout`, nothing of `os_prefix`), `wk-ab.sh` (`slot`
      from `/proc/device-tree/chosen/bootloader/partition`: r, a or b; `boot a|b` is `systemctl reboot "<its boot
      partition>"`; no commit), `tests/test_image.py`. Done: the script's verbs by sh; the fragment's placement. Live:
      the image built on moose, its table read back (the three FATs primary, the roots logical, p1's autoboot.txt).
- [x] **K21b-22. `wk board flash` from the rescue: the first install, then each arm's slot.** (2026-12-08, in code,
      the first install: STATUS.md; live: the rescues' keys, Q34, and the credentials on the builder.) (2026-12-07 evening, in
      code, the second half: an arm's slot written from whatever runs, the image's slot a's two partitions copied by dd
      into the arm's and each read back, the running system's own slot refused, no shared files; tests. Left: the first
      install from the old rescue (the whole medium, the Pi 3's partitions behind its rescue), the rescue's key (Q34),
      the Wi-Fi block and the tailnet key as two entries of the controller's store delivered to the builder by the
      credentials role, the Pi 5 (Q33).) Needs K21b-21, Q33, Q34.
      Where: `lib/wk/cmd/board_flash.py`, `lib/wk/core/known_hosts.py` (a rescue's key, Q34), `machines/rpi*.conf`
      (`rescue=` the rescue's tailnet name while it is the old tree's; gone once the rescue slot is wk's own and joins as
      the board), `tests/test_board_flash.py`. Do: typed with no slot on the board (the `image` guard finds no wk layout),
      the task reaches the rescue and streams the `.wic.xz` (`xz -dc | dd of=<medium> conv=fsync`, read back by sha256
      over the written length), the Pi 3's variant writing p2 to p8 behind its rescue by offsets from `sfdisk -d` of the
      image, the Pi 5's EEPROM order (Q36) once, then `wk-ab boot a` and the wait, the version file read back from slot
      a, exit 0 with the board in slot a (held), or the board back in the rescue, said. With a wk layout on the board:
      one arm's two partitions written from whatever runs (the rescue or the other slot), as the morning's WRITE, read
      back, then `wk-ab boot <slot>`, the wait, the version file. `--rescue` writes the rescue's two partitions from a
      bench slot. Done: the three cases against the fake world (a rescue of the old tree's, a wk layout, the Pi 3).
      Live: AB-STATUS.md's steps 1 to 3.
- [x] **K21b-23. The A/B of whole images.** (2026-12-07 night, in code, the five steps; STATUS.md. Live: AB-STATUS.md's
      step 7, after the first install.) Needs K21b-22's slot write (done), Q35. The hash is known only once an arm's
      image is built (upstream's helper computes it at build time and prints it nowhere else; wk does not recompute
      upstream's md5), and a same-config build is minutes from the sstate, so the decision is the task's, not `wk ab`'s:
      every board step makes sure the board runs the arm's image, and that is a reboot only where the arms' images
      differ. Where and what, in order, one commit each:
      1. `wk-ab version a|b|r` (lib/wk/bench/yocto/wk-ab.sh): the version line of a slot's root (the running one read
         directly, another mounted read-only for the read), so the board says which image each slot holds.
      2. `wk board flash <board> <ws> --slot a|b` (lib/wk/cmd/board_flash.py): the slot named (the other arm's by
         default, as now); a slot that already holds the image's hash ends "holds it already", nothing written; the
         running system's own slot refused.
      3. `run.on_image(inv, board, hash)` (lib/wk/bench/run.py): the board runs the image whose hash is `hash`, or
         the slot holding it is booted once (`wk-ab boot`, the waits of `wk board flash`, the `image` guard read
         against the hash), or it is NOT RUN naming the slot to flash. A bench leg's arm is its workspace's image
         (`image-<board>`'s `wk-built` line two) when that workspace built one, else the board's running image as
         today; before a leg whose arm's image is not the running one, `on_image`, then the warm-up leg of that boot
         (every boot is a new state), then the leg: the arms' images equal, no reboot ever; different, a boot per leg.
         The collection (lib/wk/bench/pgo.py) begins with `on_image` of its workspace's image. The `image` guard
         names the running slot and its hash.
      4. `wk bench --on <board>` queues `--after` the arms' flash tasks too (lib/wk/cmd/bench.py, `guards.ahead`
         reading `<ws>:flash:<board>` labels), so a bench never starts before its images are in place.
      5. `wk ab` (lib/wk/cmd/ab.py): for a board, each arm's `wk build <ws> image-<board> --detach` first (the image
         preset of the board's conf; priority 10 as every image build; nothing queued where its record stands), then
         `wk board flash <board> <ws> --slot <a|b> --detach` for each arm, then the cross builds and the benches as
         now. The report names each arm's image hash beside its commit.
      Done: against the fake world, whose board reboots into the slot named and answers `wk-ab version` per slot: a
      two-image A/B's legs (boot, warm-up, leg, alternating), a one-image A/B's (no boot), a collection's boot, the
      chain's order. Live: AB-STATUS.md's step 7, the A/A of one image as both arms first.
- [ ] **K21b-25. The boards on the LAN, no tailnet** (the person, 2026-12-07 evening: "ssh with password auth and don't save
      their keys", "there is no reason for them to hold credentials", "the board doesn't need a separate tailnet, and it
      should use the same wifi credentials as moose and tolken"; rpi5's password 1, the rescues' Yocto defaults). Needs
      nothing. Where: `lib/wk/core/machine.py` (the LAN ssh: `<name>.local` as root by password through OpenSSH's askpass,
      `askpass.sh`, `SSH_ASKPASS_REQUIRE=force`, no host key checked or kept; `Ssh.of(conf)`), `dispatch.py`, `conf.py`
      (`lan=`, `host=`, `password=` on a remote; a board implicitly LAN), `slot.py`, `suites.py`, `run.py`, `pgo.py`,
      `board_flash.py` (every ssh to a board through it, the steps' environment), the rescue confs (rpi5-rescue: the NVMe
      system, host rpi5, password 1; the Pi 5's medium its USB SSD), the image (the tailscale fragment gone; avahi for
      `<name>.local`; the hostname and the Wi-Fi from wkdata, written by the first install from the fleet's one network,
      `wk key set wifi-ssid` and `wifi-psk` on alce, the block made by `wpa_passphrase` on the builder),
      `ansible/roles/credentials` (the two entries delivered), `ansible/roles/bench` (avahi's resolver on the builder,
      `libnss-mdns`). Done: the ssh argv of a board's and a rescue's commands, the first install's files, against the fake
      world. Live: `rpi4-rescue.local` answers moose as root.
- [x] **K21b-24. The EEPROM, once, read back** (Q36). (2026-12-07 night, in code: the update made at image build time
      by wk-ab.bb with upstream's `rpi-eeprom-config` and `rpi-eeprom-digest` from rpi-eeprom's firmware (ab.conf stages
      its /usr/bin), the firmware's default config less its order plus `BOOT_ORDER` (`0xf14` Pi 4, `0xf614` Pi 5) and
      `BOOT_WATCHDOG_TIMEOUT=60`, deployed as `wk-pieeprom.upd/.sig`, `wk-recovery.bin`, `wk-eeprom.txt` in every boot
      partition; the first install copies them onto the rescue's boot partition under the bootloader's names and reboots
      plainly, the EEPROM written by recovery.bin (SD) or self-update (NVMe), the board up in slot r, then slot a
      (`run.on_image`); the Pi 3's image carries none and boots slot a directly; tests. The reading: the `eeprom` row of
      `wk doctor --on <board>`. Why first and from a file: a one-shot `reboot "3"` from an SD rescue walks the card's own
      partitions (PARTITION_WALK), never another medium; the old rescues carry no rpi-eeprom. Live: the Pi 4's and 5's
      first install; `MAX_RESTARTS` left at the firmware's default (-1).) Where: `lib/wk/bench/yocto/wk-ab.bb`, `ab.conf`,
      `lib/wk/cmd/board_flash.py` (EEPROM, `first`), `lib/wk/bench/guards.py` (the `eeprom` row).


## Track Q: the Mac's declared state

The settings a Mac's setup declares once in Ansible and `wk doctor` reads back. What a benchmark needs of the
machine beyond them is Track K's.

- [ ] **Q1. (In code 2026-12-01; proven by M2 and M3.) The Mac's state, declared.** A task file of the Mac's
      role, root's steps by `become`, each read first: `pmset -a` `sleep 0`, `displaysleep 0`, `disksleep 0`,
      `powernap 0`, `lowpowermode 0` and `disablesleep 1`, one key a call and only where `pmset -g custom` lists the
      key (pmset applies nothing when one key is unknown to the model; tolken has no `highpowermode`); the system's
      software-update preferences off (`AutomaticDownload`,
      `AutomaticallyInstallMacOSUpdates`, `ConfigDataInstall`, `CriticalUpdateInstall`, and the App Store's
      `AutoUpdate`) with `community.general.osx_defaults`; automatic login, from the store's `mac/<machine>/password`
      (2558979c; skipped where the store holds none). `wk doctor` rows on a Mac: sleep, updates, automatic login.
- [ ] **Q1a. (Asked 2026-12-02, after a browser run found the screen locked; in code the same day; d6d2d240: tolken's setup
      sets all three, then `changed=0`, and the doctor row is ok; open: the screen is still locked from 14:04, so
      the 30 idle minutes wait for the person's unlock or a restart.) The session's screen,
      declared** (the xcode role's `screen.yml`): the screen saver's `idleTime` 0 for this Mac, the user's; no password
      to wake the screen (`sysadminctl -screenLock off` with the store's `mac/<machine>/password` on its standard
      input, read back); a still desktop (`wk_wallpaper`) through NSWorkspace, read back. `wk doctor`'s `screen lock`
      row. Done when `wk machine setup tolken` sets all three and a second run changes nothing, the doctor row is ok,
      and, once the person has unlocked the screen (or after a restart with automatic login), it is still unlocked
      after 30 idle minutes; then step 3's Lock Screen line goes from `wk machine install`'s steps.
- [ ] **Q1b. (Asked 2026-12-03, after the person said the lid had been closed through the first benchmark runs.) The
      lid, read.** `wk doctor`'s `lid` row on a Mac whose IOPMrootDomain holds `AppleClamshellState`: open is ok,
      closed is missing (opening it is a person's), no such key is no row. Done when tolken's `wk doctor` reports the
      lid as it is.

## Track S: the shared machine (buildbox4), live

Needs N1 to N4.

- [x] **S0. buildbox4 can unpack node** (C9 fetches nodejs.org's `.tar.xz`, and wk did not install this
      machine): `ssh buildbox4 'command -v xz'` prints a path. If it does not, record it and ask the person; do not
      install a package there.
- [x] **S1.** `systemctl --user status wk-tunnel-buildbox4` on alce is `active`; `wk machine setup buildbox4`:
      exit 0; again `changed=0`.
- [x] **S2.** `wk machine check buildbox4 --from ante`: exit 0.
- [x] **S3. The tunnel down and back:** `systemctl --user stop wk-tunnel-buildbox4` on alce; on buildbox4
      `wk ai claude <ws> -- -p hi` exits 4 naming the unit; start the unit; the same command answers, with no new
      container.
- [x] **S4. wk's share holds:** during a `gtk-release` build there, `systemctl --user show wk.slice -p
      MemoryCurrent -p MemoryMax` stays under the conf's `memory=96G`, and the machine's other users are
      unaffected (`uptime` load not above `cores=64` from wk).

Decided by the person on 2026-12-04, in their words: "You may setup buildbox4 and remove containers there; wk samply should work in containers, and we don't need to worry about wkdev doing system things as long as it won't break other users of wkdev on buildbox4. Limit should be 64gb of ram. Then, set up arm-devbox-2 just like buildbox4. Always use the shared compilation cache when possible."
So U2 goes live on buildbox4 (the setup, and `podman rm --force wk-on-buildbox4`, approved); wkdev-create's own
system steps are acceptable where they cannot break another user's wkdev; wk's share there is 64 GB of memory; the
arm box is set up as a shared machine on the same path (S7); and B4a is decided yes (B4b).

- [x] **S5. buildbox4's share is 64 GB:** `machines/buildbox4.conf` `memory=64G` (cores stay 64).
- [x] **S6. buildbox4 set up at U1/U2's tree.** (No reading before it: the person, 2026-12-04, "Trust in upstream
      wkdev"; a layer that fails is reported with its log.) `wk machine setup buildbox4` on alce twice (the second unchanged); `podman rm --force
      wk-on-buildbox4` (approved), the next `wk enter on-buildbox4` makes it with wkdev-create; in it `sudo -n true`
      and the cgroup's `memory.max` 64 GB; `rm ~/.config/systemd/user/wk.slice` there; `wk doctor --on buildbox4` ok.
- [ ] **S7. (Set up 2026-12-04, twice, the second unchanged; stopped at the check's bound step: podman 4.3.1 there
      applies `podman update` to the container's init cgroup alone, so `wk enter` and builds run under no ceiling of
      the container's own, only wk's user.slice share (STATUS.md). How a container's scope gets its ceiling on podman
      4.3 is the person's to decide: e.g. wk sets it on the scope with `systemctl --user set-property --runtime
      libpod-<id>.scope` on every machine, or a shared machine needs podman 4.9 or later. **Decided** 2026-12-04, the
      person: "Do 3.", podman 4.9 or later: the sdk role asserts it on every Linux server (`wk_podman_minimum`), and
      devbox-arm64-2's setup now stops there, naming its 4.3.1. **Waits on its admins' podman upgrade**; its setup is
      otherwise left as it is.) arm-devbox-2 set up just like buildbox4** (the person's name; `machines/devbox-arm64-2.conf`, confirmed
      by reaching it): a shared machine on the same path (`kind=linux`, the gateway, `memory=64G`, cores leaving
      room for its other users), a tunnel from alce, `wk machine setup` twice, `wk machine check <it> --from ante`,
      a throwaway workspace's `jsc-release` (the shared cache's hit rate), run, removed.

- [x] **S8. Every user unit wk installs starts on its own machine alone** (the person, 2026-12-04: "add this
      condition"): `ConditionHost=<the machine's hostname>` in `wk-pueued`, `wk-api`, `wk-injector`,
      `wk-tunnel-<machine>`, and a `podman.socket.d/wk.conf` drop-in; `wk machine setup` on alce for buildbox4, moose
      and alce twice each (the second unchanged), and `systemctl --user show -p ConditionResult` `yes` on each.

## Track F: the fallbacks work, with wk out of the way

The owner's rule: when wk breaks, work goes on with the upstream tools typed by hand, and that is a tested
configuration that adds nothing to wk. Each item is a step added to `ansible/check.yml` (so `wk machine check`
proves it on every fresh server) unless it says it is done once by hand. Needs L3.

- [ ] **F1. (Done on buildbox4 2026-11-30 and a check step, passed in `wk machine check buildbox4 --from ante` on 12-01; the Mac's variant has run nowhere: with WEBKIT_OUTPUTDIR set upstream takes it whole, and wk's mac-release products are under `build/Release/Release`, which the step uses) The upstream scripts run by hand against wk's build.** Add a check step: in `wk enter <ws> --`, with
      `WEBKIT_OUTPUTDIR=<ws>/build/JSCOnly/Release` (Linux) or `<ws>/build/Release` (Mac) set by hand, run
      `Tools/Scripts/run-javascriptcore-tests --jsc-only --release --no-build --filter=<the check's stress test>`
      (drop `--jsc-only` on a Mac): exit 0. Nothing of `wk test` is used.
- [ ] **F2. (Done on moose 2026-12-01 too; tolken is left. Done on buildbox4 2026-11-30, the line in STATUS.md; the line is in `pueue status` and the head of `pueue log <id>`, not in `wk status --log`, which prints the last lines; moose and tolken are left) An incremental upstream build by hand.** Once, by hand, on moose and tolken: in `wk enter <ws>`,
      type the build line `wk build` queued (it is in `wk status <ws> --log`'s first lines and in `pueue status`)
      directly, without pueue: it finishes as a no-op build. Record the line in STATUS.md. Not a check step: it
      would double the check's time.
- [ ] **F3. (A check step, typed on buildbox4 2026-11-30; a Mac is left) git by hand.** Already in the check (`git pull`, the dry-run push). Add `Tools/Scripts/git-webkit
      --help` in `wk enter <ws> --`: exit 0, proving git-webkit's own Python setup works in the workspace.
- [ ] **F4. Claude by hand, when the injector cannot serve.** Once, by hand, by the person, on moose and on
      tolken: `wk enter <ws>`, then `env -u HTTPS_PROXY -u https_proxy -u NODE_EXTRA_CA_CERTS
      ~/wk/cache/agents/claude/<version>/.local/share/claude/versions/<version>`, `/login`, ask it something.
      Then `wk doctor` names `~/.claude/.credentials.json` as a login at rest, and `wk machine setup <server>
      --stage credentials` removes it. Record what was typed in STATUS.md, and put those two lines in DESIGN.md,
      Agent sessions, as the documented way through. Add to the check only: the pinned `claude --version` runs
      by hand in `wk enter <ws> --`.
- [x] **F5. (Done 2026-12-01: `changed=0` in 327 s.) Ansible by hand.** Already unit-tested (`wk machine setup` prints and runs the line a person would
      type). Once, by hand, on alce: type that `ansible-playbook` line for moose yourself: `changed=0`.
- [ ] **F6. (Check steps, typed on buildbox4 2026-11-30; a Mac's pueue step is left) pueue and podman by hand.** Add a check step: `~/wk/cache/pueue-<version>/pueue --config
      ~/wk/pueue/pueue.yml status` exits 0 on the server; on Linux `podman exec wk-<ws> true` exits 0.

## Track E: the whole environment, as the person uses it

Needs L3, M4 and N7. Typed by the person's side: ante and Zed. This is the acceptance test of the rewrite; when
every item is ticked, pass 1 of DESIGN.md's Plan is done.

- [ ] **E1. (The work itself done without a terminal 2026-12-01, STATUS.md; left for the person: Zed's terminal and the session seen in claude.ai.) A day's work on Linux, from ante:** `wk new e2e --on moose`; `wk zed e2e` on ante opens the checkout
      in Zed; in Zed's terminal `wk ai claude e2e` starts Claude with Remote Control named `e2e`; ask it to
      change one line of JSC and build and test it (it uses `wk build e2e jsc-release --detach`, `wk status e2e
      --wait`, `wk test e2e -- <a stress test>`); it commits.
- [ ] **E2. The same on tolken** with `mac-release`.
- [x] **E3. (Done on moose 2026-12-01, and in every check.) The agent cannot push, the person can:** in the agent's session `git push fork` is refused at once
      with no prompt; in `wk enter e2e`, `git push fork HEAD:refs/heads/e2e-test` succeeds; delete the branch
      after (`git push fork :e2e-test`).
- [ ] **E4. A pull request, for real, once:** in `wk enter e2e`, `git-webkit pr --draft` against a throwaway
      Bugzilla bug the person names; it asks nothing; close the PR after. Record the PR's number in STATUS.md.
- [ ] **E5. pi:** (needs C9, N8) `wk ai pi e2e -- -p "Reply with exactly: OK"` prints `OK` on moose and tolken.
- [ ] **E6. `git-webkit pr`, for real, once, by hand on ante** in a checkout of the person's own, with the logins
      its `secrets/env.sh` holds and nothing of wk's typed (needs N7 for the Bugzilla half). Close the PR after.
- [ ] **E7. Logging in to Claude again:** STATUS.md, Not yet verified live, lists six steps for `wk key login`;
      do them with the person and tick them there.
- [ ] **E8. A reboot of alce:** afterwards `wk doctor` on alce is all `ok` (the injector, the API and each tunnel
      came back by themselves) and `wk ai claude e2e -- -p hi` on moose answers.
- [ ] **E9. Clean up:** `wk rm e2e --yes` on each server; `wk ls` on ante lists nothing; `wk gc --yes` on each
      machine reclaims nothing.
- [ ] **E10. Empty STATUS.md's "Not yet verified live"**: every TODO there is either done by an item above
      (tick it and move its record to a dated section) or no longer applies (delete it, saying why in the
      commit message).

## Track O: a workspace of another repository, live

In code since 2026-12-02 (STATUS.md, A workspace of any git repository); run live the same day but O11. Needs `rewrite`
pushed and `wk machine setup` of each server, typed on alce, which also gives agents their new instructions.

- [x] **O1. (2026-12-02) Ansible parses the check:** `./wk selftest` on alce (its Ansible runs the tests skipped on ante);
      `test_live_ansible_accepts_the_playbooks_syntax` passes with the new block and `wk_check_other`.
- [x] **O2. (2026-12-02; `jspi` is left on tolken) The person's repository on the Mac, from ante:** `wk new jspi
      git@github.com:justinmichaud/jspi-tests.git --on tolken` says the origin it clones and ends ready; `wk ls
      --on tolken` shows `https://github.com/justinmichaud/jspi-tests.git`; `wk enter jspi -- git remote -v` is
      origin alone; `wk doctor jspi` is the one row; `wk sync jspi` fetches and prints no mirror line.
- [x] **O3. (2026-12-02; Zed's own window is left to the person) Entered and pushed from:** `wk enter jspi -- git push --dry-run origin HEAD:refs/heads/wk-check`
      exits 0 with the session's token; `wk zed jspi`, and Zed's terminal there is the entered shell; `wk ai
      claude jspi -- -p "Reply with exactly: OK"` answers, and its `git push --dry-run origin` is refused.
- [x] **O4. (2026-12-02; exit 1 on tolken itself, 0 read on ante: M9) What is WebKit's refuses it:** `wk build jspi jsc-release`, `wk run jspi -- -e 1` and `wk test jspi`
      each exit 1 naming `wk enter jspi -- <command>`; `wk status jspi` lists nothing.
- [x] **O5. (2026-12-02) On Linux, in the SDK container:** `wk new jspi-linux <the same address> --on moose` (a name is one server's); `podman container
      inspect wk-jspi-linux` says `wk.slice` and the ceiling; in `wk enter jspi-linux`, a jsc another workspace built runs by
      its path (`~/wk/ws/<ws>/build/JSCOnly/Release/bin/jsc` with its `lib` on `LD_LIBRARY_PATH`).
- [x] **O6. (2026-12-02, in the later design's words; inside a Linux container `wk new` reaches no controller: STATUS.md) A repository that needs a login is refused at once:** `wk new nope
      git@github.com:justinmichaud/<a private or absent one> --on moose`, typed plainly and again inside `wk
      enter <ws>` (a shell that holds the token): each exits 1 within seconds with "wk clones a public repository
      alone", `wk ls` says `broken`, and `wk rm nope --yes` removes it. An `https://` address is refused before
      anything is reserved (`wk ls` on ante does not list the name).
- [x] **O7. (2026-12-02; 1.2 s and 1.9 s) `wk rm` says what it would lose:** in a WebKit workspace with one edited file and one commit on a
      new branch, `wk rm <ws>` at a terminal asks with "1 file not committed and 1 commit on no remote (<branch>)";
      answer n. Time `git -C <checkout> status --porcelain` on moose and tolken: if it is more than a few
      seconds, say so in the question's wake or read less.
- [x] **O8. (2026-12-02 on moose at 44a78046; tolken's passed at 92c98f6c and was not run again) The check, with its new step:** `wk machine check moose` and `wk machine check tolken` exit 0; the
      step "A workspace of another repository" is ok on each, and `wk gc` after has nothing to reclaim.
- [x] **O9. (Live 2026-12-02. Decided 2026-12-02: "Refuse non-github hosts for now, but make it easy to add a new kind of host
      credential in the future"; in code, 97ac48c0.) A host that is not GitHub is refused** by `wk new`, before the
      name is reserved. Live, once: `wk new nope git@codeberg.org:<owner>/<name>.git --on moose` exits 1 saying
      wk holds a login for GitHub alone, and `wk ls` on ante does not list `nope`. Adding a host is one entry in
      `lib/wk/creds/rules.py` (`HOSTS`), `wk key set` of its two names, and a setup of each machine (STATUS.md,
      GitHub alone, and a host is one entry); none is planned.
- [x] **O11. (2026-12-03 on moose, workspace `igalia-o11`, removed after; the probe ok, the user name `wk` accepted) The person's repository on Igalia's GitLab** (in code, cddf0d2d; STATUS.md, Igalia's GitLab, and a
      login for a clone). The person: on gitlab.igalia.com, avatar, Edit profile, Access, Personal access tokens,
      generate a (legacy) token with `read_repository` and `write_repository`; on alce `wk key set
      igalia-gitlab-token` (pasted at the prompt), `wk key check`. Then push `rewrite` and `wk machine setup` of
      alce (its `wk-api` serves the commit it was started at, and `POST /logins` answers from that code's hosts), of
      each server and of ante. Then, from ante: `wk new comcast
      ssh://git@gitlab.igalia.com:4429/jmichaud/comcast-2026-jsc.git --on moose` ends ready; `wk ls --on moose`
      shows `https://gitlab.igalia.com/jmichaud/comcast-2026-jsc.git`; `wk sync comcast`; `wk enter comcast -- git
      push --dry-run origin HEAD:refs/heads/wk-check` exits 0; `grep -r glpat ~/wk/ws/comcast/src/.git` on moose
      finds nothing; `wk ai claude comcast -- -p "run git fetch and say what it printed"` reports the refusal.
      Record whether the token's probe said ok or unverified, and whether the user name `wk` was accepted.
- [ ] **O10. Optional, code only:** `mirror.py` and `lifecycle.checkout` are WebKit's and still live in
      `lib/wk/workspace/`; a pure move into `lib/wk/webkit/` was left out.

## Track P: wk samply, live

In code since 2026-12-02 (STATUS.md, wk samply); run live the same day but P7 and buildbox4's part of P6.

- [x] **P1. (2026-12-02) Ansible plays the role's tests:** `./wk selftest` on alce: `TestWhatProfiles` (five tests, never run:
      ante has no Ansible) and `test_live_ansible_accepts_the_playbooks_syntax` pass.
- [x] **P2. (2026-12-02; buildbox4 was not set up) The role on each machine:** `wk machine setup moose`, `tolken` and `ante`, typed on alce: samply 0.13.1
      under `~/wk/cache/samply-0.13.1`, linked in `~/wk/bin`; on moose `sysctl kernel.perf_event_paranoid` says 1
      and `/etc/sysctl.d/60-wk-samply.conf` is there; a second setup reports no change; `wk gc` on each has nothing
      to reclaim. buildbox4's setup skips the role.
- [x] **P3. (2026-12-02, fetched from ante, no browser; 227 samples a second) jsc recorded on the Mac, from ante:** in a workspace on tolken that built `jsc-release`, `wk samply
      <ws> -- <a script that runs some seconds>` prints samply's URL with tolken's `100.` address; opened in
      Chromium on ante (allow the local network once) the call tree names JavaScriptCore's functions; ctrl-C on ante
      returns the prompt, and on tolken `pgrep samply` and `lsof -nP -iTCP -sTCP:LISTEN | grep samply` say nothing.
      Write the exit code beside the program's.
- [x] **P4. (2026-12-02, after `kernel.perf_event_mlock_kb`; 2 s after the program; names and no lines) jsc recorded on Linux, in the container:** the same on moose. Note how long samply takes after the
      program ends (`--unstable-presymbolicate` on a release jsc with split DWARF) and whether files and lines
      show; if it is minutes, or the symbols are missing, say so in STATUS.md before changing anything.
- [x] **P5. (2026-12-02, after a terminal's ssh got a connection of its own) ctrl-C while it runs, and a dropped ssh:** P3 with a script that loops: ctrl-C ends jsc and the profile
      is served; then close the terminal's window instead of typing ctrl-C, and the server is gone on the server.
- [ ] **P6. (2026-12-02: tolken and moose done; buildbox4 is left, it was not set up. 2026-12-04, the person:
      "wk samply should work in containers": the refusal inside `wk enter` goes, P9.) The refusals:** `wk samply <ws> --preset mac-release` on tolken, `wk samply <ws>` typed on a terminal
      inside `wk enter <ws>` on moose and on buildbox4 (no tailnet address, each naming `< /dev/null`).
- [x] **P9. (2026-12-04, moose; buildbox4's kernel lets no user profile, `perf_event_paranoid` 3: STATUS.md) `wk samply` works in a workspace's container** (the person, 2026-12-04, "wk samply should work in
      containers"). Typed inside `wk enter` on a Linux server (moose, buildbox4, the arm box), the profile recorded
      there can be opened by the person, as one recorded from outside is: the smallest change, upstream samply's own
      options first. Done when: live on moose and buildbox4 with a throwaway workspace, a short jsc run recorded in
      the container and its profile answering from the controller's side; opening it on a device is P7's.
- [x] **P10. (2026-12-04, live on moose, STATUS.md) A dropped connection ends `wk samply` in a container** (the person, 2026-12-04: "Stop samply when
      drops"; found in P9: podman's terminal inside the container is not hung up when the client goes, so `wk samply`
      and `samply load` went on listening). A command wk runs on a terminal in a container (`wk enter`, `wk run`, `wk
      samply`'s recording, an agent's session) carries `WK_SESSION=<wk's pid>`, and the server's side, finding its
      terminal gone when wkdev-enter returns, ends every process so marked in the container, as a task's GUARD does
      when its client dies. Done when: `./wk selftest` passes; live on moose, `wk samply` in a throwaway workspace
      over `ssh -t`, the ssh client killed, nothing left listening; the workspace removed.
- [ ] **P7. Another device:** the URL opened on a second device on the tailnet, and which browsers there show it
      (STATUS.md says which should and which cannot).

- [x] **P8. (2026-12-02) An agent profiles:** `wk ai claude <ws> -- -p "Profile <a script> with wk samply and say which three
      functions have the most self time"` on moose and on tolken: it records in its own session (in the
      container on Linux), the output ends with the two paths, nothing listens after, and its answer names
      JavaScriptCore functions. `wk samply <ws> -- <script> | cat` from ante does the same through ssh.

## Track U: upstream's container, `wkdev-create` and `wkdev-enter`

Decided by the person on 2026-12-03: use upstream's `wkdev-create`/`wkdev-enter` (Igalia/webkit-container-sdk)
outright instead of wk's own `podman run`, "we don't need extensive sandboxing since the machines have nothing on
them, we just need to protect credentials"; agents' sessions get upstream's passwordless sudo; and for buildbox4,
"trusted, although you should not do anything ever on that machine that can affect other people ... simple and
minimally invasive": one container path for every Linux server, no second driver.

- [x] **U1. The container driver is upstream's.** The sdk role clones webkit-container-sdk at the image's own tag
      (`wkdev-sdk-<tag of project.json's sdk_image>`, `wk_sdk_repo` in group_vars) into
      `<wk home>/cache/webkit-container-sdk-<tag>`, asserts its `print-sdk-version` is the image's tag, and enables
      the user's `podman.socket` (what `wkdev-create` would enable itself); lingering is already the playbook's.
      `wk new` makes a container with `wkdev-create --name wk-<ws> --home <login's home> --shared-dir <wk home>
      --shell /bin/bash --no-pull` (the home at `/home/<user>`, the wk home at its own path, the image the
      checkout's), then `podman update` gives it wk's share, and `wkdev-enter` waits for upstream's
      initialisation. Every command, shell and task is `wkdev-enter --quiet --exec --name wk-<ws>`, with
      `--no-tty` without a terminal and `--additional-flags` for the directory, `WK_WORKSPACE` and the logins by
      name. The share is the user manager's own `user.slice`, where rootless podman puts every container (a
      drop-in, `user.slice.d/wk.conf`; pueued there too), replacing `wk.slice`, which `wkdev-create` cannot
      name. A container `wkdev-create` did not make is broken: `wk enter` refuses it naming `podman rm --force
      wk-<ws>` (the person's to type; what runs in it ends, the checkout and builds stay), and makes the new one
      then. Deleted: wk's `podman run`, its seccomp and pids flags, the container's `HOME` and `--uts=host`.
      Inside a container the machine is the hostname without upstream's `wk-<ws>.` prefix. Done when: `./wk
      selftest` passes; on a throwaway workspace on moose, `sudo -n true` exits 0 in `wk enter` and in `wk ai`'s
      shell, `wk build <ws> jsc-debug`, a quick `wk test`, `wk run`, `wk build --kill` leaving nothing, gdb
      attaching, and an agent's push refused.
- [x] **U2. The relay goes.** With the host's network in every container, the tunnel forwards the injector to
      the shared machine's own `127.0.0.1:<injector port>` (`ssh -R 127.0.0.1:<port>:<controller>:<port>`) in
      place of `injector.sock`, which every container reaches: `lib/wk/creds/relay.py` and its socket are deleted.
      Every user of the machine can then use the claude.ai login through that port (the person: they are
      trusted); none can read it. Done when `./wk selftest` passes; live only with the person's yes (Track S).

- [x] **U3. (2026-12-04, live on buildbox4 and moose, STATUS.md) The first entry waits while upstream's initialisation progresses** (the person, 2026-12-04: "Replace
      waiting with a check for forward progress"), in place of `--max-retries 45`: wkdev-enter's own wait, its tries
      filling `wk_sdk_init_stall` (600 s, all.json), given again while the container's log (`podman logs`) grows, and
      the command ended with the log's last 30 lines once it has not grown through a whole wait. Done when: `./wk
      selftest` passes; live, `wk new` of a throwaway workspace on buildbox4 and on moose, then `wk rm` of both.

## Track T: a Mac is reached by OpenSSH on a tailnet port

Decided by the person on 2026-12-04, after M9's cause was found reported upstream (tailscale issue #18256, its fix
PR #22539 open and not merged; no supported workaround): keep Tailscale SSH; on Macs only, use it to install the
keys needed, then plain OpenSSH for everything, and remove wk's exit-code wrapper. Linux keeps Tailscale SSH, whose
exit codes are right. wk's own code keeps one path: a Mac's difference is a `Port` line in the ssh config wk writes.

- [x] **T1. (2026-12-04, 94ec40c0, STATUS.md) A Mac's setup lets OpenSSH in, over Tailscale SSH.** site.yml's first play, on port 22: the key of each
      machine on the tailnet (every one holds its own `~/.ssh/id_ed25519`, the wk role's) in the Mac's
      `authorized_keys`; a key-only configuration of wk's for Apple's sshd; a launchd daemon in `/Library/LaunchDaemons`
      running `sshd -i` for each connection on `wk_mac_ssh_port` (2222), as Apple's ssh.plist does on 22. Tailscale SSH
      on 22 stays. Done when: `./wk selftest` passes; `wk machine setup tolken` twice, the second unchanged.
- [x] **T2. (2026-12-04: already open, measured; nothing applied) The tailnet's policy lets the port through** for the principals Tailscale SSH has (the workstation, the
      controller, the servers). wk does not manage the policy (`wk_tailnet_api` makes keys and retires nodes only).
- [x] **T3. (2026-12-04, 3b77d76f) Every ssh config wk writes on the tailnet names a Mac's port** (the wk role's tailnet block); the
      tailnet's host keys still vouch for it (`KnownHostsCommand`, `[name]:port`). Done when: from ante, over the LAN
      and then the tailnet port, `exit 3` says 3, `false` 1, a missing command 127; `wk zed` of a workspace of
      tolken's connects; then the setups of alce, ante and moose, twice each.
- [x] **T4. (2026-12-04, 3721fd4a; jsc's `quit(3)` exits 0 by itself, so `throw 1`'s 3 stood in) wk's exit-code wrapper goes** (M9's line: the OSC mark, its stripping, its tests, DESIGN's paragraph,
      the "Last login" note). On a terminal, a program a signal ends ends ssh with 255 (OpenSSH's exit-signal).
      Done when: `./wk selftest` passes; on tolken through wk, a throwaway workspace's `wk run -- -e 'quit(3)'` exits 3.
- [x] **T5. (2026-12-04, f7c29033) macOS's permissions under sshd:** nothing of wk's read the screen with tailscaled's grants (reads are
      tasks, pueued's grants); the comments that named tailscaled say sshd. Any consent panel is the person's.
- [x] **T6. (2026-12-04) DESIGN.md says it,** and STATUS.md's "No report of it was found upstream" (M9) points to the issue.
- [ ] **T7. macOS's own Remote Login stays on unless it adds noise** (the person, 2026-12-04: "It's fine unless it adds
      noise. If it adds noise, turn it off"). It answers on the LAN's port 22 and wk does not use it. launchd starts its
      sshd only on a connection, so idle it should run nothing: confirm in a `wk bench` run's guards (the cpu guard and
      `top`'s sample) that nothing of it shows; if it does, the Mac's setup turns Remote Login off.
- [x] **T8. `wk status` lists tasks, `wk ls` workspaces** (the person, 2026-12-04: "leave status alone, ls is fine").
      Nothing to do.

## Track D: the defects of the two A/B sessions (2026-12-17; STATUS.md, the entry of that date)

Each item of TOOLING-ISSUES.md and extra-tooling-issues.md read against the code, then fixed in a commit of its own that
names it; the two files stay untracked until the person removes them. Done in code: every item STATUS.md lists under
"in code". Live so far: the push on ante. Left:

- [ ] **D1. The Pi 5's A/A again**, after the deploy to moose: patch 0003 (the driver terminates the browser before
      killing it) is what the collection waits on; the chain runs from gen once more (its records name no
      configuration). Typed on moose 2026-12-17 16:2x: `wk ab aa 96cc5027 96cc5027 --machines rpi5 --suites sp3`
      (tasks 130 to 140). Its result goes in STATUS.md.
- [ ] **D2. The Mac items live on tolken:** the panel's text (its script is faked in tests), the windows row (D3,
      below), DerivedData with `wk rm`, the whole jsc suite through CMake, the cpu over a leg, a void leg per round.
- [x] **D3. Decided (2026-12-17):**
      - TOOLING-ISSUES.md 15, done: `wk board run <board> -- <argv>`, `wk --on` for a board, typed on its builder, printed
        under --dry-run (a state change: anything can be typed).
      - extra-tooling-issues.md 18, done in part: a `windows` guard row on a Mac, bad when another application's
        ordinary window is on screen (a Safari window covered MiniBrowser, macOS reported it occluded, SP3 waited
        forever), its fix hiding those applications before a benchmark as panels' dismisses notifications. Not done:
        failing fast on "window occluded 1" in MiniBrowser's log (the row keeps the case from starting; a window
        opened during a leg voids it at the leg's end, as a panel does).
      - TOOLING-ISSUES.md 1 (JSC options per arm), not done: a feature, not a defect; a commit per variant is the way
        and it keeps the arms' builds what the report names. Open to the person.
      - extra-tooling-issues.md 16 (the port preset built before jsc on a Mac), not done: an order preference; the
        errors it hides surface when the gen step compiles them whichever comes first, and a failed task now notifies
        (extra-tooling-issues.md 10). A non-PGO compile before the chain doubles a Mac's build time.
      - extra-tooling-issues.md 21 (legs pooled across runs), not done: a statistics feature outside upstream's
        compare-results, and the void rule now keeps a run with a void leg per round. Open to the person.

## Not planned

Left out on purpose; do not start these without the person asking.

- Pass 2 of DESIGN.md (the bench lab).
- Any change to the injector's design. It is the largest thing kept here and depends on Claude Code's internals,
  which is why Claude Code is pinned (`wk_claude_version`). When a new pin breaks it, the way through is F4, and
  the fix is in `lib/wk/creds/injector.py` alone.
- `wk stop` taking no flag instead of requiring `--tasks`; a conf's `api_port=` and `injector_port=`. Small, and
  the tests lean on them; not worth a change now.

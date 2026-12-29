# wk: status

What of pass 1 (`DESIGN.md`, Plan) exists, and how far each piece is proven.
"Unit-tested" means `wk selftest` types it into fake machines; no real server,
store or Ansible run is in that. "Live" means it ran on a real machine.

The table is today's; each section after it is a dated record of what was
measured then, kept as it was measured. The push keys, their rotation
(`wk key rotate`, `POST /rotate`, `POST /credentials`, `/revoke`) and the ssh
aliases those records mention were removed on 2026-11-29 (ef42006d, One
credential model everywhere). `wk ai claude --own-login`, the connection bounds, a conf's `cmake=` and
`sdk_image=`, the `WK_MAX_JOBS` and `WK_MB_PER_JOB` overrides, the dconf, greeter and udev halves of a workstation's
no-sleep, and the removal of what an older wk wrote were removed on 2026-11-30 (the deletion round, below). `wk logins` and a workstation's
podman and SDK image were removed later that day (the last section). What is
left to do is in `PLAN.md`.

## Pass 1

The fleet the live column is about: alce (the controller, Ubuntu 26.04 x86_64, 1 core, 1 GB; down since 2026-11-29
23:30 UTC with the box under it, Needs a person), moose (a Linux server, Ubuntu 24.04 aarch64, 80 cores, podman 4.9.3; offline from
2026-11-23, reinstalled from nothing 2026-11-28), tolken (a Mac server, 10 cores, 32 GB; macOS 27.0.1 with Xcode in every row below, then erased and installed afresh on 2026-12-01, on macOS 26.7.3 with the login `jmichaud` and not yet set up), buildbox4
(a shared machine, Debian 13, 128 cores, 172 GB), ante (the workstation, Debian 13 x86_64, GNOME, an HP ProDesk 600
G4). The oldest moose rows were typed on tolken while it was the client of the previous design; the later ones on
moose, ante and alce; the tolken rows on tolken and alce, provisioned from alce.

| Piece | Implemented | Unit-tested | Verified live |
| --- | --- | --- | --- |
| Launcher, dispatcher, declared commands, `--yes`, `--force`, exit codes | yes | yes | yes |
| `--dry-run` | yes | yes | yes: moose, `wk --dry-run new`, `build`, `rm`, `stop --tasks`, `gc --yes` printed each change and made none; `wk machine check` proves it on `rm` and `new` |
| A workspace's command typed on the workstation or the controller is typed, through ssh, on the server the controller says holds it; `--on <machine>` names the machine; a command that names neither is refused, naming where it runs and `--on` (2026-11-30, the last section) | yes | yes | yes: on ante, for moose and buildbox4: `wk new --on`, `ls`, `status`, `enter`, `doctor`, `build --detach`, `status` (exit 2 while it built), `build --kill`, `status` (exit 1), `status --json`; a bare `wk status` on ante exit 1 naming `--on`; `wk zed` on moose refused; `wk machine check --from` with its new step: not yet run |
| Machine confs (`kind`: workstation, controller, linux, mac; `user`), the fleet, `wk machine ls`, `wk machine inventory` on the controller | yes | yes | the confs and the inventory: every `wk machine setup` and `check` on alce; `wk machine ls` typed: no |
| `wk help`, `wk selftest` | yes | yes | yes |
| The mirror, `wk new`, `wk rm`, `wk ls` on a server, `wk enter -- <command>` | yes | yes, and against a real local git | yes: moose |
| `wk ls` on a workstation or the controller: the controller's API asked | yes | yes | yes: alce; ante, by `wk machine check --from ante` |
| `wk zed <ws>` on a workstation: the controller's API asked, the server's home read | yes | yes | yes: ante, `e2e` on moose; 2026-11-30 a real window each for a workspace on moose and on buildbox4, Zed's remote server 1.30.2 running on both |
| `wk machine setup <workstation>`: the `workstation` role (apt with passwordless sudo, Zed by its installer, the person's Zed settings and keymap, an ssh `Host` per machine, their git settings, no idle suspend on mains), then `wk` | yes | the inventory and the line; its syntax | yes: ante, from alce, a second run `changed=0` |
| The API reads `machines/` at each request | yes | yes | yes: ante answered after its conf was added |
| Nothing accumulates: pins are paths in `cache/` and `wk gc` reclaims what lies beside one; setup ends with `wk gc --yes`; `wk rm` takes its ended tasks and Claude Code's state of its checkout; the `sdk` role removes unused images but the pinned one; the install forgets its bridge's job | yes | yes | yes: moose, `wk machine check`'s last step after `wk rm`; alce's setup reclaimed the old 246 MB OpenBao download and kept the Ubuntu image |
| wk's share: every workspace under `wk.slice` (a `MemoryMax` with no swap, the conf's `memory`/`cores` or all but 8 GB), each container made under it with the same ceiling, refused without the slice's `limits` | yes | yes | yes: moose, 119911 MB and 80 cores; `wk machine check moose` from alce passes every step under it, the container proved under `wk.slice` with that ceiling |
| Shared machines (`gateway=`): the controller's key and ssh config, the `wk-tunnel-<machine>` unit, the API on a socket per machine (the socket is the asker), the relay as a container's first process, the logins in a session's memory (`POST /logins`, `podman exec --env NAME`), the HTTPS push helper in `env.sh`, each workstation's key authorized | yes | yes; the relay and HTTP over a Unix socket for real; `env.sh` rendered by Ansible on alce | yes: buildbox4, 2026-11-29: after a person authorized the controller's key, setup `ok=68 changed=22`; the tunnel's sockets 0600 in a 0700 `run/`, `wk.slice` 98304 MB and 64 cores with no swap, ante's key authorized there and on the gateway; `wk machine check buildbox4 --from ante` passes every step (the workspace bounded by the share, build, jsc, an agent's answer through the relay, its push refused, a person's push with the logins in memory, git-webkit set up, git pull, a stress test, wk ls, wk zed, nothing left); a tunnel that is down (2026-11-30, below): a dead controller left both sockets hanging, a dead session left them refusing, and sshd removes neither, which the unit's `ExecStartPre` does; the restarts of the unit and of `wk-api`, a dropped connection, and the re-proof under today's changes: not yet, alce is down |
| A workstation holds the person's GitHub and Bugzilla logins at rest: `secrets/env.sh`, 0600, exported by every interactive shell, with the server's git configuration; `wk logins` and the API's logins for a workstation are removed (2026-11-30, the last section) | yes | yes; the role's `logins.yml` by a real Ansible on alce, the file sourced and the real git answered with the token | yes: ante, a new interactive shell holds the user and a 40-character token, `git credential fill` answers with them, `git push --dry-run origin rewrite` in wk's checkout authenticated; the controller holds no Bugzilla password yet |
| A workstation never sleeps: logind refuses every sleep (`AllowSuspend=no` and the rest), `--from` proves it | yes | yes | ante: `systemctl suspend` refused ("disabled by config"), `CanSuspend` "no", a second setup `changed=0` |
| `wk gc` reclaims Claude Code's sessions and answers, and the ended tasks and their logs, of a workspace that is gone (left by an older or a killed wk) | yes | yes | yes: moose, a check workspace's transcripts and two `~/.claude.json` entries reclaimed by setup's gc; tolken, eight tasks of three gone workspaces reclaimed by setup's gc |
| `wk new`'s parallel checkout (`checkout.workers=0`), `git pull` from GitHub's main with the mirror's objects, the person's identity on servers, `git-webkit setup --defaults` at a person's first `wk enter` | yes | yes | yes: moose, `wk new` 34 s to 11 s; `wk machine check` proves git-webkit set up and `git pull` equal to GitHub's main |
| A checkout independent of the mirror: `wk new` clones without `--shared` (hard links, no `alternates`), the container mounts no mirror read-only; workspaces made with `--shared` are not migrated | yes | yes, and against a real local git: no `alternates`, an object file hard-linked, `git fsck` clean after the mirror is repacked and removed | no: on this Mac alone (2026-11-30, below); `wk new`'s time and an old `--shared` workspace beside a new one not yet seen on a server |
| `wk machine check <server> --from <workstation>`: every step typed on the workstation through ssh; an agent's answer, git-webkit's setup, `git pull`, `wk ls`, `wk zed`, the workstation's no-sleep; `--dry-run` changing nothing, the refusals on the wrong kind of machine, `wk build --kill` | yes | yes | yes: moose and buildbox4 from ante, 2026-11-29, every step (`ok=18`); moose again with the new steps (`ok=22`, below); not tolken: ante cannot ssh into it (below) |
| `wk machine save <workstation>`: `ansible/save.yml` fetches the Zed settings and keymap into the role; the controller's checkout pushes with `github-token` through a credential helper of its own | yes | yes | yes: a change on ante saved, shown and set back; `git push --dry-run` from alce authenticated |
| The controller's API, `wk serve`: the systemd user unit `wk-api` on the tailnet address, the asker from `tailscale whois`, a name a file made with `O_EXCL`, 403 for a node with no conf | yes | yes, and its HTTP on a loopback socket | yes: alce, asked from tolken and alce |
| A machine reaches the API at `tailscale ip -4 <controller>`: on the controller its own name resolves to `127.0.1.1` | yes | yes | yes: alce |
| `wk new` reserves the name first (409 names the holder; no answer is a barrier, forced it is made with no reservation) | yes | yes | the reservation: tolken |
| `wk rm` releases the name last; a name held with no workspace is released | yes | yes | the release: tolken |
| `wk machine install <server>` releases the names a server held, a barrier first | yes | yes | no |
| `wk machine install <mac>`: the one Terminal line, a one-off pre-approved tagged auth key from the tailnet's API | yes | yes, HTTP scripted | no |
| The playbook: `xcode` (the controller's `.xip`, `xip --expand`, `/Applications`, select, licence, first launch; where sudo refuses, every other role runs and the setup fails last naming what a person types) | yes | its syntax; the rescue and the last task | the refusal: tolken, 2026-11-29, `sudo /usr/bin/xcodebuild -runFirstLaunch` named after every other role converged; the install from the `.xip`: no (tolken holds Xcode) |
| `wk doctor`'s `api` row: the API asked from the machine typed on | yes | yes | yes: tolken |
| `wk enter` as the person's door: a shell, a command, with and without a terminal | yes | yes | yes: moose (the logins in memory) |
| `wk sync` typed by a person | yes | yes | yes: moose, `wk sync` 5.7 s and `wk sync lp` 1.4 s, exit 0, origin/main of the day |
| The `plain` driver | yes | yes | yes: tolken |
| The `container` driver (rootless podman, the SDK image) | yes | yes: the podman lines | yes: moose |
| The pueue client, `wk status`, `--wait`, `--log` | yes | yes, against pueue's own state fixture | yes: moose, tolken |
| A task under the system's `PATH` alone, whatever the `PATH` `wk` was typed under | yes | yes | yes: tolken |
| `wk stop`, `wk build --kill`, `wk status --follow` | yes | yes | yes: moose (a build in the container went on after its kill until the task's guard, below); `wk machine check` proves `--kill`, `--follow` and `--wait`; on a Mac a compile xcodebuild started finishes its file after the kill (tolken) |
| Job sizing | yes | yes | yes: 78 jobs on moose, 10 at 3072 MB on tolken (again 2026-11-29: `-jobs 10`, never swapping, at least 68% of memory free through `jsc-release` and `mac-release`) |
| `wk build`, `wk run`, `wk test` for `jsc-release` | yes | yes | yes: moose, tolken |
| `wk build` for `mac-release` | yes | yes | yes: tolken |
| The other presets (`jsc-debug`, `gtk-*`, `wpe-release`, `mac-debug`) | yes | yes | `jsc-debug`, `gtk-release`, `wpe-release`: moose, 2026-11-29, built, run and tested (below); `gtk-debug`, `mac-debug`: no |
| The CMake build line nearer build-webkit's own (2026-11-30): no `-DENABLE_OFFLINE_ASM_ALT_ENTRY`, which no CMake file reads (Platform.h sets it on Cocoa alone); no `CMAKE_BUILD_PARALLEL_LEVEL`, as `--makeargs=-jN` reaches ninja; `--use-ccache` for `WK_USE_CCACHE=YES` | yes | yes | no |
| `wk run` for a Linux `jsc-*` preset puts the products' `lib/` before the SDK image's `LD_LIBRARY_PATH` (`/jhbuild/install/lib`) instead of replacing it (2026-11-30) | yes | yes, and under a real `sh` | no |
| `wk test` for a `jsc-*` preset runs the whole suite; `--memory-limited` only when given after `--` (2026-11-30) | yes | yes | no |
| The release presets' symbols (`RelWithDebInfo`, `-O3 -g`, `DEBUG_FISSION=ON`) named in the code and DESIGN.md as wk's one deliberate difference from upstream `--release` (2026-11-30) | yes | yes (the flags, unchanged) | no |
| The credentials as files under the controller's `secrets/`, 0600 in 0700 directories: `wk key set`, `wk key ls` | yes | yes, against real files | no |
| `wk key check` | yes | yes | no |
| Each credential's rule and live probe | yes | yes, HTTP scripted | yes: `github-user`, `github-token`, `tailnet-api-key`, `claude-login`; no for `bugzilla-*`, `litellm-key` |
| One credential model everywhere: every `wk enter` asks `POST /logins` and holds the logins in the shell's environment alone (`podman exec --env NAME`), nothing written; `env.sh` always configures the HTTPS push helper, GitHub's one helper, which refuses at once without a token; no deploy keys, `POST /credentials`, `POST /revoke` or `wk key rotate`; `wk ai` asks nothing, marks the session `WK_AGENT` and unsets every login variable; `wk enter` under it is given none; a running agent is named; setup removes an older wk's `deploy/`, `credentials.sh`, `ssh_config`, `known_hosts`, `rotate-key` and ssh's `Include`, and `wk doctor` names any | yes | yes; the helper against the real git | yes: moose and buildbox4 from ante, tolken from alce, 2026-11-29 (below) |
| The injector: started, its CA made, answering with no login | yes | yes | yes: alce |
| The injector: TLS for Claude under its CA, the placeholder recognised, a refresh asked for on first use | yes | yes, on loopback sockets | yes: alce, from moose |
| The injector: the login replaced, a refreshed login kept | yes | yes, on loopback sockets | yes: alce, a refresh on first use and the login replaced on requests from moose |
| `wk key login` (2026-11-30): Claude Code's `auth login --claudeai` on the controller in a 0700 scratch directory removed whatever happens (a failed login, Ctrl-C, no file, a refused login); the login stored by `wk key set`'s own code, `ansible/login.yml` delivering it alone, one request through the injector proving it; no terminal is 4; `--dry-run` says each step; the controller role installs the agents role's pinned Claude Code (`agents/tasks/claude.yml`), and `wk doctor` there has its row | yes | yes; `ansible/login.yml` by a real Ansible against a scratch store and injector (delivered, then `changed=0` with the refreshed login kept); the proof's request through the real injector on loopback, with its CA alone trusted (the real token put on it, and refused without that CA); 2.1.308's `auth login --help` (below) | no: alce is down; the steps are under Not yet verified live |
| When to log in again (2026-11-30): the injector keeps `refreshTokenExpiresAt` and takes a refresh's `refresh_token_expires_in`, as Claude Code does; its state and `wk doctor`'s row say the days left, and missing three days before, naming `wk key login` typed on the controller; every message that asks for a new login names it, and the injector's 401 and the tunnel's refusal name `wk ai claude <ws> --own-login --force` and its cost | yes | yes | no |
| Logging in to Claude again: `wk key set claude-login` says the controller's setup gives it to the injector; the role's `login.yml` delivers a login new to the injector (its digest is not the marker's, or the injector holds none) and leaves a refreshed one alone; the injector takes the file with no restart, the refusal of the old login holds back no new one, and a login delivered during a refresh is kept | yes | yes; `login.yml` by a real Ansible against a scratch store and injector (a refreshed login kept, a new one delivered, a lost one given again, a second run `changed=0`); on this Mac (2026-11-30, below) the real injector process with a fake token endpoint went from the refusal to `login held` by that delivery | no: alce is down; the steps are under Not yet verified live |
| `wk ai claude`: the session starts, with and without a terminal, and reaches the injector | yes | yes | without a terminal: tolken, and moose and buildbox4 in `wk machine check`; with one: moose, under the previous design (below) |
| `wk ai claude`: an answer, Remote Control | yes | yes | an answer: tolken, moose, buildbox4 (through the relay); Remote Control: moose, under the previous design (below) |
| `wk ai pi` | yes | yes | its refusal alone: no server has pi |
| `wk machine setup` on the controller: the inventory (the controller local) and the `ansible-playbook` line under `LC_ALL=C.UTF-8` | yes | yes | yes: alce, for alce and tolken |
| The playbook: `wk`, `pueue`, `mirror`, `sdk`, `agents` (Claude Code) | yes | its syntax, by Ansible | yes: moose; tolken but `sdk`, again 2026-11-29 |
| The playbook: pi | yes | its syntax | no: neither server's login `PATH` has node >= 22.19 |
| The playbook: `controller` (`bin/wk`, the pinned websocat, the injector and the API, each restarted when older than its program or unit) | yes | its syntax; no handler, no registered name hiding an inventory variable | yes: alce, a second run `changed=0` |
| The playbook: `credentials` (`env.sh`, the leftovers of the push keys removed) | yes | its syntax | yes: moose, buildbox4, tolken, a second run `changed=0` |
| The playbook on a Mac (launchd; the agent booted out and in again when its plist changes) | yes | its syntax | yes: tolken; a changed plist: no |
| `wk machine check <server>`: the refusals, the `ansible-playbook` line of `ansible/check.yml`, `--dry-run` | yes | yes; the playbook's syntax by Ansible | yes: alce, against tolken; 2026-11-29 every step but the workstation's (`ok=14 failed=0`), the Linux-only share step skipped |
| A shared machine's tunnel down: `wk ai claude` refused (`--force` crosses it), the API's unanswered requests naming `systemctl --user status wk-tunnel-<machine>` on the controller, `wk doctor`'s `injector` row through the tunnel and the controller's `tunnel` row per unit | yes | yes | no: alce went down first (below) |
| The controller unbounded (2026-11-30): every playbook run as the line typed by hand; the injector, the API and the tunnels in no slice of wk's, and the `wk-controller.slice` an older wk wrote removed by the controller and gateway roles; the injector at most 256 connections, the API 64 and a silent asker closed after 30 s | yes | yes: the playbook's line under a user manager, the units without `Slice=` and the slice's removal in both roles; both servers' bounds on loopback sockets | no: alce is down |
| `wk doctor`, `wk doctor <ws>`, `wk gc`, each on the machine typed on | yes | yes | yes: moose (`wk doctor <ws>` now has rows; `wk gc` with a half-made workspace, which now releases its name), alce (exit 0 once the injector row asks the tailnet address); on ante both are refused, as declared |
| `wk machine install` on the controller: the refusals, the question, the `ansible-playbook` line, `--rehearse`, `--dry-run` | yes | yes | no |
| The rules for `tailnet-api-key`, `wifi-ssid`, `wifi-psk`, `sudo-password`, `bmc/<machine>/user` and `password` | yes | yes, HTTP scripted | no |
| The install playbook: the credentials read, the BMC asked, the image made, attached through the BMC by the pinned websocat, seen from the server, detached | yes | its YAML is parsed and its autoinstall template rendered by a real Ansible | no |
| The install playbook: what is tagged `wipe` (the boot override, the restart, the installer, the tailnet node, the first ssh) | yes | its YAML is parsed | yes: moose, 2026-11-28, one run (below) |
| A tailnet node's ssh host keys are the tailnet's: `lib/wk/core/known_hosts.py`, ssh's `KnownHostsCommand`, on wk's and Ansible's ssh line and in `~/.ssh/config` on the controller, each server on the tailnet and the workstation (the `wk` role's `wk tailnet host keys` block), never for a shared machine or its gateway; no `accept-new` for a tailnet node; the install forgets no host key; `wk doctor`'s `host keys` row (OpenSSH 8.5 or newer, the config naming this checkout's script) | yes | yes; the script run by its path, the block written twice by a real Ansible (`changed=0`) and read by the real `ssh -G` | on this Mac (tolken) alone, 2026-11-30 (below): plain `ssh moose` verified by the tailnet's key with the stale line still in `known_hosts`, and Ansible's line reaching moose with no ssh config; the roles on alce, moose, ante: not yet, alce is down |
| `wk new` fetches the mirror first and clones a checkout with origin, wpe, fork and forkwpe wired and every one fetched; the mirror holds them all; a mirror that cannot be fetched is a barrier (2026-11-30) | yes | yes, and against a real local git with four upstreams | yes: moose 12 s, buildbox4 17 s; both checks from ante prove the four remotes |
| `wk new` in flight is found by a lock on `<ws>/.making`, not `pgrep` (2026-11-30) | yes | yes; two real processes, the holder killed | yes: moose, two `wk new twin` four seconds apart: the second exit 1, `a `wk new twin` is making it on moose already`, `wk ls` there `creating`, the first `ready` |
| A bare `wk status` typed on the workstation or the controller: each server that holds a workspace, the worst exit code; a line is name, state, age (2026-11-30) | yes | yes | yes: ante and alce |
| A workstation's own checkout `~/src/WebKit`, made by its setup from the seed's mirror and fetched at every setup (2026-11-30) | yes | the inventory's command lines | yes: ante, 27 min at its 100 Mb/s link; JavaScriptCore built in it; a second setup leaves it alone |
| Linux's jsc presets build `jsc` alone with ccache's depend mode, the job count in the environment alone, and the included file frees JavaScriptCore's generated sources; a bare `wk test` builds the test programs first (2026-12-01) | yes | yes | yes: moose, timed (B8); buildbox4 in its check, not timed; the whole test suite to its end: no |
| A Claude session's shell commands source `claude-env.sh`, which unsets the injector's proxy (2026-11-30) | yes | yes, and the launcher and the file in a real shell under Ansible | yes: ante, moose, buildbox4 |
| Every playbook's commands run as written (`expand_argument_vars` off): a setup reads a login shell's real PATH (2026-12-01) | yes | live, `site.yml` itself against a home whose profile adds a directory | yes: alce, ante, moose, buildbox4 set up and both checks passing after it; a Mac: no |
| `wk machine check`'s by-hand steps: upstream's test script against wk's build, `git-webkit --help`, the pinned pueue, `podman exec` (2026-12-01) | yes | the steps' scripts run for real against tools of the test's | yes: moose and buildbox4 from ante; the Mac's variants: no |
| A Mac's build tools asserted and in its join line, Spotlight turned off by its setup, a `wk doctor` row for each (2026-11-30) | yes | yes; the Spotlight row against tolken's own `mdutil -a -s` | no: tolken's reinstall |
| macOS itself at the pinned version: the setup's `softwareupdate` with the account's password, the restart waited for from the controller, `wk doctor`'s `macos` row (2026-12-01, the last section) | yes | yes; the role by a real Ansible on alce against shims of `sw_vers`, `softwareupdate` and `ssh` | no: the next `wk machine setup tolken` |
| `wk samply <ws> -- <args>`: `wk run` recorded by the pinned samply, the profile served on the server's tailnet address until ctrl-C, and with no terminal recorded alone, its two paths printed; the `samply` role on every server on the tailnet (2026-12-02, the last section) | yes | yes; ctrl-C and a hangup on a real pseudo-terminal; the role's tests need Ansible and have not run | no: samply by hand on moose, tolken and ante, and `wk samply` with the real samply on ante outside a workspace; nothing deployed, no jsc recorded |

## Verified live: moose installed from nothing, and ante

Typed on alce and tolken, 2026-11-28.

- moose had been off since a power loss (OpenBMC's chassis `Off`, the BMC's last reboot cause `POR`, the serial console
  silent); Redfish `ResetType: On` started it into its old system.
- `wk machine install moose --yes` stopped at the one-time boot: this OpenBMC answers HTTP 412 to every `If-Match`,
  the ETag it has just sent included, and `community.general.redfish_command` always sends one. A PATCH of `Boot`
  without `If-Match` answers 204; the play now sets and clears the boot so (0c30cb89).
- The next run set the boot and restarted moose from its own system with `sudo-password`, but the firmware booted the
  NVMe: the bridge had ended 41 s after it attached (websocat rc 0, the BMC's NBD client giving the disk up), before the
  restart. The bridge now serves with `qemu-nbd --persistent` and connects again whenever the BMC closes it (0885de9f).
- By hand, as the play does it: the bridge up, `Boot` `Once`/`Usb`/`UEFI`, `systemctl reboot`: the firmware ran GRUB
  from the USB disk ("Try or Install Ubuntu Server"), subiquity installed without a question, and the installed system
  joined the tailnet as `moose-1` 63 min later. The bridge held the whole install at 640 KiB/s. Then the old node was
  deleted and the new one named `moose` through the tailnet API, the override cleared, the image removed, and alce
  took the new host key: Ubuntu 24.04.5, kernel 6.8.0-139-generic, sudo without a password, podman, git, python3.
- The renewal as one line on alce, `wk machine install moose --yes && wk machine setup moose && wk machine check
  moose`: exit 0 in 1 h 43 min. Install 69 min 48 s (`ok=42 changed=13`): the boot set without If-Match, the bridge
  connected the whole install, the new node joined as `tag:wk-server`, the old node retired and the new one named
  `moose` by the play, the override cleared and the image removed. Once, the firmware stopped in POST after the restart
  from the running system (`Synchronous Exception ... ASSERT [EmulatorDxe]` on the serial console) and a Redfish
  `ForceRestart` by hand booted the USB disk; the other two restarts booted it themselves. Setup 22 min 13 s (`ok=54
  changed=30`), check 11 min 9 s (`ok=7 changed=5`).
- WebKit development on the renewed moose, typed from ante through Tailscale SSH: `wk ls` on ante answered by the
  controller before and after `wk new e2e` (34 s); `wk build e2e jsc-release --detach`, 79 jobs at 1536 MB, `wk status
  e2e --wait` 0 after 7 min 40 s; `wk run e2e -- -e 'print(1+1)'` printed 2; `wk test e2e -- stress/array-push.js`
  passed in 53 s; `wk ai claude e2e -- -p "Reply with exactly: OK"` rotated the push keys through the API and answered
  OK in 12 s through the injector; `wk enter e2e -- git push --dry-run fork HEAD:refs/heads/wk-e2e-moose` answered
  `* [new branch]`; `wk zed e2e` on ante opened the checkout, Zed's remote server 1.30.2 running on moose.
- That push first failed `Host key verification failed`: a fresh server had never seen github.com's host key. The
  credentials role then wrote GitHub's published keys (its API's `meta`) to `secrets/known_hosts` for the push aliases
  (removed with them at ef42006d: a push now goes over HTTPS), and `wk machine check` pushes to the fork as a dry run
  (e237a2b3, d966c574).
- `wk machine check moose` (2026-11-28 23:30) exits 0 with every step: `wk new` with the parallel checkout, build,
  `jsc`, `wk ai claude -p` answering OK through the injector, an agent's push refused, a person's dry-run push, git-webkit
  set up by that first person's shell, `git pull` equal to GitHub's main, a stress test, `wk rm`, and nothing of the
  workspace left with `wk gc` finding nothing. Two failures on the way: Claude ends its answer with a terminal escape
  (`ESC[?25h`), which the check now strips; and git-webkit's pre-push hook read origin's `no-push://` push URL as a
  remote of its own (host `no-push`), so every commit from origin was "uncategorized" and every push to the fork
  refused: origin keeps GitHub's URL, as WebKit's setup has it. `--from ante` waits for ante to be awake (it sleeps in
  S3, which the network cannot wake).
- Agents neither push nor change GitHub (98ca88d6, bf1a2b03, and the one after). The old design's 13 deploy keys
  were deleted from the forks, and alce's `wk-openbao` and `secrets/deploy-key/` removed; the credentials stage then
  left moose and tolken an `env.sh` with no secret, and their own keys were removed and revoked: the forks held no key.
  On moose, `wk ai claude e2e -- -p` with no person's credentials: the agent's `git push --dry-run fork` was refused
  (`Permission denied (publickey)`, no deploy key), `WK_AGENT=claude`, no `GH_TOKEN` and no Bugzilla password.
  `wk enter e2e` then delivered three push keys and the logins: `git push --dry-run fork` answered `* [new branch]`,
  `GET /user` with `GH_TOKEN` 200, and git-webkit's `webkitscmpy.remote.GitHub` found `justinmichaud` with a token and
  read WebKit/WebKit's open pull requests. With `wk ai claude` running, `wk enter` named it (`70361 claude ... e2e`)
  and delivered all the same; the agent's start had removed the person's keys. No pull request was opened.
- ante: a person installed Debian 13, gave `jmichaud` sudo without a password, and tagged the node `tag:person`; the
  tailnet's policy lets `tag:wk-controller` (alce) alone ssh into it. `wk machine setup ante` from alce: `ok=20
  changed=11`, then `changed=0`. Zed 1.30.2, `wk ls` answered by the controller.
- The tailnet's policy now has the design's tags, applied through its API from alce and checked by its own tests:
  `tag:wk-controller` (alce), `tag:wk-server` (moose), `tag:person` (ante). A server reaches the controller on 3128 and
  3129 alone; the person and the controller ssh into every server, the controller alone into ante. Measured: moose
  answered by the API, alce into ante and to moose's BMC, tolken refused by ante. The freshly installed moose had joined
  as `tag:wk`, the stored auth key's tag, which reached no port of alce, so `wk machine check moose` built `jsc-release`,
  ran `jsc` and passed the stress test, then its `wk rm` could not release the name. `tailnet-auth-key` is now a
  reusable, pre-approved `tag:wk-server` key minted through the API.
- ante's sleep, measured 2026-11-28 (corrects what was written here earlier the same day). s2idle draws more than S3
  and is loud: the FADT declares no low-power S0 idle, `slp_s0_residency_usec` stayed 0 across 30 s of it (package
  C10 for 23 s; XHCI, GBE and NPK powered), and in two s2idles of 6 h and 20 min the fan ran loud while the chipset
  read 28-29 C; awake, it is quiet. Linux drives no fan there (no ACPI fan, only Processor and intel_powerclamp
  cooling devices; `hp_wmi: query 0x4 returned error 0x5`), so the board's own controller runs it.
  S3 works with the Ethernet controller's wake off (the role's udev rule): 30 s to an alarm, a power-button wake at
  16 s, a key wake at 7 s, 45 s with every USB hub's wake armed, and 20 min to an alarm, each back to the desktop, the
  fans off while asleep. Every S3 that froze (two GNOME idle suspends, 27 Nov and 28 Nov 11:12; a key test 13:19) had
  it on, and the BIOS's `Wake On LAN` is `Boot to Hard Drive`. Not yet run: S3 with it on, which would show it is the
  cause (the person is away from ante). The person chose no BIOS update (02.07.00 against HP's 02.30.00 of 2025-01).
  After a power-button wake from s2idle the monitor stayed off (DP-1 `enabled=disabled`); a key wake relit it.
- ante's Dell Universal Receiver (413c:301c, port 4 of a VIA VL817 hub) stopped answering after one s2idle that a USB
  wake ended at 3 s: its reset during the resume failed (`-32`, then `-71`), and neither the hub port's `disable`,
  `usbreset` of the hub, nor an S3 brought it back; a replug did. Not reproduced in three tries (30 s to an alarm with
  its wake off and on, and a wake by the mouse itself), so its wake is left as it is.
- ante's power LED kept blinking after a wake. Its DSDT drives no LED: `_PTS` and `_WAK` reach empty `SIOS`/`SIOW` and
  write debug codes, so the blink is the platform's own; the last S3 there was woken at 0.5 s.
- In s2idle a key wakes ante once the Ethernet controller's wake is off: its PME (GPE 0x6D, the SCI as the wake IRQ)
  ended s2idle within a second every time, so an earlier "woke on a key" had never slept. The role writes systemd's
  `MemorySleepMode=s2idle` and a udev rule that disables wake on every Ethernet controller. GNOME's idle suspend is off
  on ante by hand, outside the role, since s2idle runs the fan loud. (Since 2026-11-29 the role keeps the udev rule
  alone and refuses every sleep: ante's idle suspend, below.)

## Verified live: the controller and tolken

Typed on alce (Ubuntu's `ansible`, core 2.20) and on tolken, 2026-11-27.

- alce bootstrapped as DESIGN.md says: a clone at `~/wk/tools` on `rewrite`, `~/wk/bin` on `PATH` in `~/.profile`, then
  `~/wk/tools/wk machine setup alce`: about 10 s a run. A second run reports `ok=20 changed=0`.
- `wk machine setup tolken` from a Mac with no `~/wk`: 965 s, most of it the mirror's first fetch (12 GB), `ok=57
  changed=32 failed=0`. pueued runs as the launchd agent `gui/<uid>/wk.pueued`; Claude Code 2.1.308 is installed under
  the staging home. A second run, 3 min, reports changed only for the rotation's tasks.
- The rotation, by the `credentials` role (removed at ef42006d): each fork held one writable deploy key titled
  `wk tolken <time>`, and the run before's was gone.
- On tolken, typed as `~/wk/bin/wk` (an interactive shell there finds the previous tree's `wk` first): `wk new t1`
  (with moose silent, `--force`) 32 s; `wk build t1 jsc-release --detach`, 10 jobs at 3072 MB, and `wk status t1 --wait`
  0 after 6 min; `wk run t1 -- -e 'print(1+1)'` prints 2; `wk test t1 -- stress/array-push.js` passes its 17 variants in
  73 s; `wk enter t1 -- git status`; `wk enter t1 -- git push --dry-run fork HEAD:refs/heads/wk-live-check-tolken`
  answers `* [new branch]` through `github-justinmichaud-webkit`, whose `ssh -G` names the delivered deploy key with
  `IdentitiesOnly`; `wk build t1 mac-release` 46 min after `jsc-release`, leaving `MiniBrowser.app` and
  `WebKit.framework`; `wk rm t1 --yes` 31 s.
- `wk ai claude t1 --force -- -p "Reply with exactly: OK"` prints `OK` through the injector on alce.
- `wk machine check tolken`, typed on alce, exits 0 after 54 min: `check-20261127120143` made, `jsc-release` then
  `mac-release` built cold, `jsc` printing 2, `stress/array-push.js` passing, the workspace removed; `ok=7 changed=5`.
  An earlier run whose first build failed removed its workspace all the same.

What these runs corrected: a registered result named `wk_store` hid the store's directory from the controller role; the
injector kept running its program of the previous design after a failed run, its restart handler forgotten; a task
took the environment `wk` was typed in, so the previous tree's `make` shim refused an agent's build and Ansible's
`/usr/bin/python3` gave WebKit's Makefile an `SDKROOT` it turned into a refused `--sdk`; on a Mac the scripts read
the products of `WEBKIT_OUTPUTDIR` itself, where Xcode puts them under a directory of the configuration's name; and
`wk key rotate`, which revokes keys, did not ask.

## Verified live: the controller's API

Typed on alce and on tolken, 2026-11-27, at commits 8848b524 and 5112aa16.

- `wk machine setup alce` starts `wk-api.service` (`==> serving the controller's API on 100.76.223.32:3129`) in 16 s;
  a second run `ok=20 changed=0`; a new commit rewrites the unit, which is then restarted (`changed=2`).
- From tolken, `curl http://alce:3129/ws` answers `{"names": {}}` in 0.3 s: the tailnet's policy admits it.
- On tolken: `wk new t2` 21 s, and alce's `~/wk/ws/t2` holds `tolken`; `wk ls` lists it with its state, `GET /ws`
  answers `{"names": {"t2": "tolken"}}`. `wk ai claude t2 -- -p "Reply with exactly: OK"` answers `OK` in 13 s, the
  API's journal shows `POST /rotate` 200 from 100.112.56.33, and each fork's `wk tolken <time>` key went from 16:38:45Z
  to 16:40:23Z, one key each. `wk enter t2 -- git push --dry-run fork HEAD:refs/heads/wk-live-check-tolken` answers
  `* [new branch]` with the new key. `wk rm t2 --yes` 20 s, and alce's `ws/` is empty again. `wk doctor`'s `api` row is
  ok on tolken and moose.
- `wk ls` on alce answers once the client asks `tailscale ip -4 alce`: by its name alce reached `127.0.1.1`, from
  `/etc/hosts`, where nothing listens.
- moose, back online after its outage: `wk machine setup moose` first failed `Host key verification failed`: alce had
  never recorded moose's Tailscale SSH host key, so ssh now takes a node's first key (`StrictHostKeyChecking=accept-new`).
  Then 4 min 45 s, `ok=45 changed=7`. `wk machine check moose` exits 0 in 10 min 41 s, `ok=7 changed=5`; its workspace
  `check-20261127164858` was reserved on alce while it ran and released at its end.
- `wk machine install moose --dry-run`, while the check held its workspace, is refused naming
  `check-20261127164858` and `--force`.

## Verified live: moose and the previous design

Typed on tolken. Ansible is the Homebrew `ansible` package (core 2.22.0); `bao` is Homebrew's OpenBao 2.7.3.

- `ansible-playbook --syntax-check ansible/site.yml` passes, and is the `live` test of `tests/test_provision_setup.py`.
- `wk machine setup alce`: OpenBao 2.7.3 from the pinned archive, a systemd user unit of a lingering user, listening on the tailnet address; `seal "static"` and `storage "raft"` as written; `bao operator init -format=json -recovery-shares=1 -recovery-threshold=1` run on the client was accepted, and its output is `~/.config/wk/openbao-init.json`, mode 0600, with one recovery key and a root token; the mount `secret` enabled. `GET /v1/sys/seal-status` answers initialized, unsealed, type static. The injector runs, makes its CA and answers that it holds no login. A second run: `ok=27 changed=0 failed=0`.
- `wk machine setup moose`, from a server with no `~/wk`: 19 minutes, most of it the first fetch of the WebKit mirror (run by `wk sync`, polled) and the pull of the 15 GB SDK image `ghcr.io/igalia/wkdev-sdk:2.55-v5-94a7493` (the registry has it for arm64 and amd64; there is no `latest`). `ansible.builtin.git` checked out the client's commit from the `rewrite` branch. Claude Code 2.1.308 installed under the staging home. A second run: `ok=47 changed=0 failed=0`.
- A setup run with no `bao login` on the client finishes: it prints that nothing of the store's is delivered and names `bao login`.
- On moose: `wk new t1` 38 s; `wk ls`; `wk enter t1 -- git status` and `-- git log -1 --oneline` inside the container; `wk build t1 jsc-release --detach` sized 78 jobs at 1536 MB and `wk status t1 --wait` returned 0 after a 7 min 22 s build; `wk run t1 -- -e 'print(1+1)'` printed 2; `wk test t1 --detach -- stress/array-push.js` ran that test's variants and passed within a minute; `wk rm t1 --yes`; `wk gc` found nothing to reclaim.

- `wk key ls` lists the store's ten names; `wk key check` exits 1 with `github-user`, `github-token`, the three deploy keys and `tailnet-api-key` ok ok; a `claude-login` whose refresh token has expired is called bad.
- The person's door on moose, in `t2`: `wk enter t2 -- <command>` without a terminal, the same under a pseudo-terminal, and `wk enter t2` as an interactive login shell each run in the checkout with `GITHUB_COM_TOKEN` and `GH_TOKEN` set.
- A person's push on moose: `wk enter t2 -- git push --dry-run fork HEAD:refs/heads/wk-live-check` answers `* [new branch]`; `GIT_TRACE` shows `ssh git@github-justinmichaud-webkit` and `ssh -G` that alias's own deploy key with `IdentitiesOnly`. From a scratch repository in the container whose remote is the `wk-tools` https URL, a real push of an empty commit to `wk-live-check-2026-11-22` succeeds through `pushInsteadOf`, `git ls-remote` shows it, and it is deleted again.
- `git-webkit`'s own library (`webkitscmpy.remote.GitHub`) finds its credentials in `t2` and reads `pulls` of WebKit/WebKit; `GET /user` with them answers 200. The SDK image has no `gh`.
- `wk ai claude t3 -- -p "Reply with exactly: OK"`, with no terminal, on moose: Claude Code 2.1.308 reads the placeholder from `claude-login/`, honours `HTTPS_PROXY`, trusts the injector's CA, the injector refreshes the store's login on first use and replaces it on the request, and Claude prints `OK`. No login is on moose.
- `wk ai claude t3` under a pseudo-terminal starts in bypass-permissions mode with no dialog, prints `/rc connecting…` and then a `https://claude.ai/code/session…` link: Remote Control is connected. It leaves at `/exit`, and no agent process remains on moose.
- `wk ai pi` is refused on both servers naming node >= 22.19 and `wk machine setup`; `wk ai claude <ws>` with no terminal and no words is refused naming `-- -p <prompt>`.
- `wk doctor`: every row ok but node and pi on both servers, pi's `models.json` on moose.
- After these fixes `wk machine setup` of moose and alce each report `changed=0` on a second run.

- `wk machine install moose --dry-run`: the store holds every name asked for, the BMC (OpenBMC, firmware 1.06.00) takes the stored login and lists `Usb` among its one-time boot targets. `ok=12 changed=0`.
- `wk machine install moose --rehearse --yes`, twice, 27 s each with Ubuntu's image already fetched: the image is made, `qemu-nbd` and `websocat` started, and moose, running, reports a USB disk `sda` (`Linux File-Stor Gadget`) of the image's exact size, 3825532928 bytes, labelled `Ubuntu-Server 24.04.5 LTS arm64`; then both processes are stopped, the disk leaves moose and `~/.cache/wk/wk-install-moose` is gone. `ok=35 changed=11 failed=0`.
- The image a rehearsal made, kept by a hard link and read back with `xorriso`: `/autoinstall.yaml` is YAML with the keys the template writes (user `jmichaud` with `NOPASSWD` sudo and one ed25519 key, `wlo1`, `shutdown: reboot`), both kernel lines of `/boot/grub/grub.cfg` read `autoinstall fsck.mode=skip --- console=ttyAMA0,115200 console=tty0`, and the El Torito UEFI record is at the block and of the size it has in Ubuntu's image.
- That image attached by the playbook's two command lines and read on moose: `blkid` says `iso9660` with Ubuntu's label on `sda` and `sda1` and `vfat` `ESP` on `sda2`; the first 64 MiB read with `dd iflag=direct` has the sha256 of the same bytes on the client, at 635 kB/s. Three readers at once took 304 MiB of Ubuntu's image from three offsets with matching sha256 and the bridge up, 590 kB/s between them.
- The pace is measured. Unthrottled, the attach died four times in four: the BMC and moose both probe the new disk's partitions, replies arrive together, the BMC's NBD client logs `Connection timed out` 30 s later and the websocket closes with `Error in connecting to VM port`, while `qemu-nbd`'s trace shows every reply sent. Images that are probed with one read at a time (32 MiB of noise, 24 MiB with zeros) survived unthrottled at 1.9 MB/s. Throttled by bytes: 1 MiB/s died once in two, 768 KiB/s survived two of two, 640 KiB/s seven of seven.
- `efibootmgr -v` on moose with the image attached lists no entry for it: this firmware adds none while the system runs. The disk is a USB mass-storage disk (`sd`, not `sr`), which is why the boot device is `Usb`.
- The BMC's serial console: `ssh -p 2200` with the stored login opens a session (the BMC runs `obmc-console-client` for it) and shows nothing while nobody types. On moose `/sys/class/tty/console/active` is `ttyAMA0 tty0` and a getty runs on `ttyAMA0`, the firmware's SPCR console.
- Ansible's `become` on moose: with the password it runs `shutdown --show` as root; with an empty one it is refused `Missing sudo password`, which is how an install fails, before any restart, while the store holds no `sudo-password`.
- moose's tailnet node is named `moose` and tagged; the installed system joins with the stored auth key alone and takes the tags that key carries.

What the live runs corrected: the unit directory is made before a unit is written; the SDK image had no `latest` tag; WebKit's scripts take `WEBKIT_OUTPUTDIR` whole as the product directory, so each preset now builds in its own; a leaf certificate without an authority key identifier is refused by Python 3.15 with OpenSSL 4; `wk enter <ws> -- <command>` without a terminal sourced no `env.sh`, and the plain driver never did; `wk ai` demanded a terminal even for `-p`; Claude Code stops at a dialog for bypass-permissions mode until `skipDangerousModePermissionPrompt` is in its settings; the injector's refusal hid the token endpoint's reason, and it called a login it could not refresh held.

## Needs a person

- alce stopped answering at about 23:26 UTC on 2026-11-29, 30 s into `wk machine setup buildbox4`, and had not come
  back by 07:37 UTC on 30 Nov, nor had immich and nextcloud, which went in the same minutes (below): a person at the
  box under them reads its console and logs, then starts it again, and reads alce's `journalctl -b -1` and
  `/tmp/setup-bb4-1.log`. Then `wk machine setup alce`, which takes the controller's units out of the slice an older
  wk put them in; buildbox4's tunnel should come back by itself, its stale sockets removed by the unit's `ExecStartPre`.
- alce is to be given more memory than its 1 GB: wk puts no bound on the controller (DESIGN.md, Provisioning), so its
  VM is sized for a setup, Claude Code's installer and `wk key login` together. The box under it reserves that memory
  for alce, with no overcommit, so that it protects itself and alce alike.
- The claude.ai login is the one the previous tree's injector on the client held; its refresh token ends in 26 days (its `refreshTokenExpiresAt`, which Claude Code wrote at that login), and the previous tree's copy stops working at the injector's next refresh. A login made for this purpose alone replaces it: once alce is back and set up, `wk key login`, typed on alce, with the steps under Not yet verified live.
- pi is installed on no server. moose's node is 18.19.1, tolken's login shell has none (nvm's is on an interactive
  shell's `PATH` alone), and pi needs 22.19.
- `bugzilla-password` is not on the controller (`wk key set bugzilla-password`), so `git-webkit pr` has no Bugzilla login; and its conf has no `litellm_url=`: Bugzilla through `git-webkit` and pi's `models.json` wait for them.

## Not yet verified live

- TODO: `wk key set` typed on alce.
- TODO: a task's empty environment under podman on a Linux server (`XDG_RUNTIME_DIR` kept).
- TODO: pi's `models.json`, `gh` (the SDK image has none), a pull request, a Bugzilla login with `bugzilla-password`.
- TODO: the hosts Remote Control uses beside the injector's three.
- TODO: logging in to Claude again with `wk key login`, typed by the person on alce once it is back:
  1. `cd ~/wk/tools && git pull --ff-only && wk machine setup alce --stage controller`: expect `Run the installer for
     the pinned version` changed, `Remove the slice an older wk bounded the controller's units with` changed, the
     injector restarted (its unit now names alce), and `wk doctor` on alce `ok claude code 2.1.308, for wk key login`. Should the installer be killed (exit 137, its "512MB" line), `journalctl --user
     -b | grep -i oom` and `free -m` say why.
  2. `wk key login` on alce, in a terminal: open the URL Claude Code prints, sign in with the account kept for this
     purpose, paste the code back. Expect `==> stored claude-login: Anthropic accepts it; only the injector holds it`,
     the playbook's `Deliver the login` changed, then `claude-login: ok, Anthropic answered a request through the
     injector, which put the login on it`, exit 0, in under a minute of the person's time. Then `ls ~/wk/key-login`:
     no such directory. Should the store's probe call the fresh login bad (HTTP 401), see `wk key login, 2026-11-30`
     below: the probe sends no `anthropic-beta` header; `wk key login --force` stores it anyway, and the proof through
     the injector decides.
  3. `wk doctor` on alce: the injector row `ok`, `it holds the claude.ai login; its refresh token ends in N day(s), on
     <date>`; N is what Claude Code wrote (30 days when the endpoint gives no `refresh_token_expires_in`).
  4. On moose, in a workspace, and in a session already running before step 2, if one is:
     `wk ai claude <ws> -- -p "Reply with exactly: OK"` prints `OK`; `journalctl --user -u wk-injector` on alce shows
     `refreshed the claude.ai login` once the delivered access token is due, and `wk doctor` there still says the
     same end date, or a later one if the refresh gave `refresh_token_expires_in`.
  5. `wk machine setup alce --stage controller` again: expect `Deliver the login` skipped and `changed=0`; step 4
     still answers `OK` (the refreshed login was left alone).
  6. Without a terminal, `wk key login < /dev/null` exits 4 and changes nothing.
- TODO: a reboot of each machine: the injector on alce, pueued under its unit on moose.
- TODO: `wk machine setup --dry-run`: what Ansible's check mode reports on a bare and on a provisioned server.
- TODO: pueued's launchd agent with no one at tolken's console, and after a reboot.
- TODO: a build that fails, a build killed over its budget; a Mac's `wk build --kill` leaving no compile running.
- TODO: `gtk-debug`, `mac-debug`; a layout test on a Mac.
- TODO: `wk` typed inside the container, and the pueue client reaching the daemon's socket from there.
- TODO: `wk new` over a half-made workspace, on a real server.
- TODO: `wk new` without `--shared` on a server: its time, its packs' link counts, a `--shared` workspace made before it still whole.
- TODO: install: `PowerForceRestart` for a server that does not answer, and a server whose chassis is off.
- TODO: the tailnet's host keys on the fleet, once alce is back: `wk machine setup` of alce, moose and ante writes the
  `wk tailnet host keys` block, `wk doctor`'s `host keys` row is ok on alce and moose, `ssh moose true` from ante and
  `wk machine check moose --from ante` pass with no `known_hosts` edited, and the next `wk machine install moose`
  needs no host key forgotten. tolken first needs the open-source `tailscaled` with `--ssh` (it runs the macOS app,
  which publishes no host keys), or ssh to it is still known by `known_hosts` alone.

## ante's idle suspend, 2026-11-29

- ante was silent from 23:33:45 on 28 Nov until a person restarted it at 08:30. Its system journal: in the middle of
  `wk machine setup ante`, `systemd-logind: The system will suspend now!`, then `PM: suspend entry (deep)`, and
  nothing after. GNOME's default, suspend after 900 s idle on mains, had come back: b028e48c removed the role's
  `sleep-inactive-ac-type 'nothing'` when sleep moved to s2idle, and 3dd2785c returned to S3 without it. pstore empty.
- The Ethernet controller's wake was already `disabled` then, so the claim above that S3 froze only with that wake on
  is wrong: every idle suspend to S3 (27 Nov, 28 Nov 11:12, 28 Nov 23:33) never came back; the short S3s woken by an
  alarm, a key or the power button within minutes did. A workstation now never suspends by itself.
- ante slept again at 08:48:57 on 29 Nov (S3, and it woke at 11:45 when a person pressed a key): its gsd-power had
  started at 08:30 with GNOME's 15 min and kept it after the dconf default changed at 08:33. At 11:45:46 a short press
  of the power key, meant to wake it, suspended it again (`power-button-action 'suspend'`). GNOME refuses a restart of
  its power daemon ("requested by dependency only"). So the machine itself now refuses to sleep: logind's sleep
  config, which it reads at each request, and the power key asks instead.

## buildbox4, 2026-11-29

- buildbox4: Debian 13, 128 cores, 172 GB, no sudo, off the tailnet behind Igalia's gateway (`igalia.com:6789`, a
  separate machine with its own home), lingering on, rootless podman 5.4.2, the memory controller delegated to the
  login's systemd (`systemd-run --user --scope -p MemoryMax=1G` reads back 1073741824). Its old design's wk is still
  there: a 13 GB mirror, an old `wk-pueued`, no secrets. The shims, the `.bashrc` line sourcing the gone
  `tools/shell/bashrc` (which printed an error at every login) and the stale git include were removed by hand
  (`~/.bashrc.before-wk-cleanup` kept).
- The first `wk machine setup buildbox4` made the controller's key (`~/.ssh/id_wk_shared` on alce, `wk alce`) and its
  ssh config, and stopped asking for that key's authorization on igalia.com and buildbox4: a person's step.
- `tests.test_creds_injector`'s non-TLS client test is flaky on alce's one core (one run in three; also at b19ac76b).
  Fixed at aec35cd8: ssl closes the socket before it raises a failed handshake, so the client could see the end before
  the injector logged it; the test now waits for the line. On a 10-core Mac the race never showed (50 of 50 runs of
  the class idle, 50 of 50 with two busy loops per core); with the handler held 50 ms after that close it failed every
  run before (0 of 20) and passes every run after (20 of 20, and 50 of 50 idle and contended). Not yet run on alce.
- `wk machine check moose --from ante` waited for 3 h 46 min on a build that had ended in 7 min 43 s: the async poll
  delegated to ante ran with moose's discovered `/usr/bin/python3.12`, which Debian 13 lacks, and failed silently on
  each try (buildbox4's passed: Debian 13 like ante). Every machine's interpreter is now `/usr/bin/python3`.

## One credential model everywhere, 2026-11-29

ef42006d: every server works as buildbox4 and ante already did. A person's session asks `POST /logins` and holds the
logins in memory alone; a push goes over HTTPS with the token; no deploy keys, no `POST /credentials` or `/revoke`,
no `wk key rotate`; `wk ai` asks the controller nothing and unsets every login variable in the agent's session.

- The forks held no deploy key before the change (GitHub answered `200 []` for all three: moose's last `wk ai` had
  revoked its keys), and still hold none after both checks, so there was nothing to delete.
- `wk machine setup alce` restarted `wk-api` at ef42006d (`changed=2`). `wk machine setup moose`: exit 0,
  `changed=4` (the commit, `env.sh`, `secrets/deploy`, `ssh_config` and `known_hosts` removed, ssh's `Include`
  removed); a second run `changed=0`. buildbox4 the same, `changed=4`, then `changed=0`. ante `changed=1` (the
  commit), then `changed=0`. Afterwards `secrets/` on moose and buildbox4 holds `env.sh` alone.
- `wk machine check moose --from ante`: exit 0, `ok=18 failed=0`: an agent's push refused, a person's dry-run push
  over HTTPS with the session's token, the new step "The server holds no credential of a person's", and every
  earlier step. `wk machine check buildbox4 --from ante`: exit 0, `ok=18 failed=0`.
- `./wk selftest` on alce: 695 tests, the one known flaky failure (`tests.test_creds_injector`'s non-TLS client, since
  fixed: buildbox4, above).

## tolken back in the fleet, 2026-11-29

Typed on alce at f525ceab, then 0fbdc627; tolken is also the Mac this session runs on, still the GUI Tailscale app and
`tag:workstation`.

- `wk machine setup tolken` first stopped in the `xcode` role, `Incorrect sudo password` for `xcodebuild
  -runFirstLaunch` (the store's `sudo-password` is moose's), before any other role. Its stages one by one: `wk`
  `changed=2`, `pueue`, `mirror`, `agents` `changed=0`, `credentials` `changed=3` (`env.sh`; `deploy`, `ssh_config`,
  `known_hosts` and ssh's `Include` removed). `secrets/rotate-key`, the previous design's, was left: it is now one of
  the leftovers the role removes and `wk doctor` names. The root steps of `xcode` are rescued, and the setup fails last,
  naming them (f525ceab): exit 2, `ok=46 changed=2` (the commit, `rotate-key`), then `changed=0`, each ending "tolken
  needs a person: type on it `sudo /usr/bin/xcodebuild -runFirstLaunch`".
- `wk machine check tolken --from ante`: exit 2 at `wk new`, ante's ssh refused by tolken (Needs a person).
- `wk machine check tolken` from alce, first run: `jsc-release` (`-jobs 10`) and `mac-release` built, `jsc` printed
  2, the agent answered OK through the injector; then the agent's push hung for ten minutes at git's `Username for
  'https://github.com':`: the plain driver keeps Ansible's terminal, Xcode's git asks its system `osxkeychain` first,
  and wk's helper answered nothing without a token. Killed by hand, the step passed and the person's push went through;
  then `git-webkit setup --defaults` failed: the login's `python3` is Homebrew's 3.15, for which webkitcorepy finds no
  MarkupSafe 3.0.3 archive (jinja2, for the hooks). The workspace was removed.
- Fixed generally: GitHub's helper list is emptied before wk's helper, which answers `quit=1` with no token, so git
  neither prompts nor asks another helper (ec41b147, tested against the real git); git-webkit's first setup runs with
  the system's `PATH` first, as a task does (0fbdc627). By hand on tolken, the setup then installed the three hooks and
  a person's `git push --dry-run fork` passed the pre-push hook under the login's 3.15 (`* [new branch]`).
- `wk gc` now takes the ended tasks of a workspace that is gone (c6b1abf3): setup's gc took eight of three old
  workspaces on tolken. `wk machine setup tolken` at 0fbdc627: `changed=3` (the commit, `env.sh`, gc), the same
  person's step.
- `wk machine check tolken` from alce, second run: exit 0, `ok=14 changed=8 failed=0` in about 63 min (`jsc-release`
  about 9 min, `mac-release` about 51 min, cold): `wk new`, both builds, `jsc` printing 2, the agent's answer through
  the injector, its push refused at once, a person's dry-run push over HTTPS with the session's token, git-webkit set
  up, `git pull` equal to GitHub's main, `secrets/` holding `env.sh` alone, `stress/array-push.js`, `wk rm` and nothing
  left. The share step (wk.slice, the container) is skipped on a Mac, as are the workstation's three.
- Memory on a Mac: there is no cgroup to bound wk's share, and none is cheap (launchd's resource limits do not bound
  resident memory on today's macOS). Job sizing is what bounds a build: 10 jobs, the cores binding before memory (32 GB
  less the 2 GB reserve is 30720 MB, exactly 10 at 3072). Sampled every 30 s through both check builds: no swap used,
  never less than 68% of memory free (`memory_pressure`). macOS compresses and then swaps rather than killing: a build
  past its share slows the Mac, it does not take it down. If the person's own apps come to share tolken heavily, the
  next step is to size from what is free (vm_stat's free, inactive and purgeable pages) instead of the total.
- `./wk selftest` on tolken: 699 tests, OK.

## Proven live on moose, ante and alce, 2026-11-29

Typed on moose (through alce), ante and alce, from 2eb8d811 to the commit that adds this section.

- `--dry-run` on moose: `wk --dry-run new dryx` printed the reservation, the clone, the remotes, the container's
  `podman run` and `.ready`, exit 0, and left no `ws/dryx` and no name on alce; `wk --dry-run build lp jsc-release`
  printed the `pueue add` line (76 jobs at 1536 MB); `wk --dry-run rm lp` printed `would ask` and the four removals and
  `lp` stayed; `wk --dry-run stop --tasks` and `wk --dry-run gc --yes` the same.
- The wrong kind of machine, each exit 1 naming where it runs: `wk build`, `wk new`, `wk doctor`, `wk gc` on ante;
  `wk build` on alce; `wk zed`, `wk logins`, `wk machine setup` on moose.
- `wk build lp --kill` (0.8 s) and `wk status lp --wait` exit 1 at once, `wk status lp --follow` ending with the task,
  exit 1. But in the container the build went on: `build-webkit`, cmake, ninja and 39 compiles, 231 processes 5 s
  after the kill. pueue kills the `podman exec` on the server alone. The task's command now runs under a guard
  (a2c6ded3): it and all it starts carry `WK_TASK=<pid>`, and a watcher detached in the container reads the exec's
  stdin, which ends when the client dies, then ends every marked process (TERM, TERM, KILL, 2 s apart; ninja gives each
  compile a group of its own, so a group alone is not enough). Again with it: the container held `podman-init` and
  `sleep` alone 8 s after the kill. On tolken (plain driver, no guard) a kill left one compile running that finished its
  file within 30 s; `wk rm` typed in that time failed `Directory not empty`.
- `wk stop` with no flag: the usage, exit 1; without a terminal exit 4 naming `--yes`; `wk stop --tasks --yes` killed
  the running build, nothing left in the container, and a second one said nothing runs. A second `wk build` of a
  building workspace is refused, exit 2, naming `--wait` and `--kill`.
- `wk status --wait` exited 1 for a `jsc-debug` that had built, as an earlier `jsc-release` in the workspace had been
  killed: now each workspace's latest task is its outcome (dc47bdb9), and it exits 0.
- `wk sync` 5.7 s, `wk sync lp` 1.4 s, exit 0.
- `wk doctor lp` printed its heading and no row: no lane had one for a workspace. Now it reports the workspace's state,
  its remotes and git-webkit's setup (a03dd920): MISSING `git-webkit` until a person's first `wk enter lp`, then all ok,
  exit 0. `wk doctor` on alce called the running injector unknown, asking `alce:3128`, loopback's on alce; it now asks
  the tailnet address, as the API client does (2eb8d811), exit 0. On moose `wk doctor` exits 1 for node, pi and pi's
  `models.json`, as before (Needs a person).
- `wk gc` with a half-made workspace (`.ready` removed): listed, refused without a terminal (exit 4), `--dry-run`
  printed the wipe, `--yes` wiped it, then `nothing to reclaim`. It left alce holding the name for moose; gc now
  releases it (0b284e00), measured again. `wk rm gcx --yes` released the name that was left. alce: `nothing to reclaim`.
- The presets, one at a time in workspace `lp` under wk.slice (`MemoryMax` 119911 MB, swap 0), its memory sampled every
  15 s:
  - `jsc-debug`: 76 jobs at 1536 MB, built in 4 min 20 s cold; `wk run lp --preset jsc-debug -- -e 'print(1+1)'`
    printed 2; `wk test lp --preset jsc-debug -- stress/array-push.js` passed in 8 min 23 s, no failure.
  - `gtk-release`: 25 jobs at 4608 MB ((119911 - 2048) / 4608), built in 57 min 31 s cold, wk.slice at most 52.1 GB,
    load about 25; `wk test lp --preset gtk-release -- fast/dom/ChildNode-after.html fast/dom/ChildNode-before.html`:
    both as expected in 7 s (WebKitTestRunner under the SDK's Xvfb, software GL).
  - `wpe-release`: 25 jobs at 4608 MB, built in 57 min cold, wk.slice at most 60.7 GB; the same two layout tests as
    expected in 4 s.
  - The share was never near its ceiling: the per-job figure binds at 25 jobs where the cores allow 80.
- At 23ad3c57, `wk machine setup moose`: exit 0, `changed=1`; ante the same. `wk machine check moose --from ante`: exit 0,
  `ok=22 failed=0`, 12 min 10 s, with four new steps: a dry run of `rm` and `new` changes nothing, `wk zed` on the
  server and `wk build` on the workstation are refused naming where they run, and a build killed while it compiles ends
  whole with `--follow` and `--wait` exiting 1.
- Afterwards `wk rm lp --yes` 18 s, alce holds no name, and `wk gc` on moose finds nothing to reclaim.

## A shared machine's tunnel down, 2026-11-30

6d1eae34: on a shared machine `wk ai claude` asks the injector through the tunnel's socket (10 s) and refuses while
nothing answers, naming `systemctl --user status wk-tunnel-<machine>` on the controller (`--force` crosses it); the
API's unanswered requests there (`wk enter`'s logins, `wk new`'s reservation, `wk ls`) name it too; `wk doctor` there
asks the injector through the tunnel, and on the controller reports each tunnel's unit (`systemctl --user is-active`).
A machine on the tailnet and `wk ai pi` ask nothing. `./wk selftest`: 714 tests, OK.

- alce's units, read before anything ran: `wk-tunnel-buildbox4`, `wk-api` and `wk-injector` `enabled` with
  `WantedBy=default.target`, `Linger=yes`: they start with alce's user manager at boot, without a login. The tunnel's
  `Restart=always` with `RestartSec=15` never meets systemd's default start limit (5 starts in 10 s). Its forwards
  connect to the API's socket and the injector's address per forwarded connection, so neither must run before it.
- `wk machine setup alce` at 6d1eae34: exit 0, `ok=23 changed=2`, which restarted `wk-api` (its unit names the commit).
- `wk machine setup buildbox4`, first run: alce stopped answering four minutes in (the tailnet last saw it at 23:30
  UTC; no ping, no ssh, `tailscale ping` no reply) and stayed so for at least two hours. The run's outcome is in
  `/tmp/setup-bb4-1.log` on alce. Whether the setup's memory on alce's 1 GB was the cause is unknown until it is back.
- A dead controller as buildbox4 sees it: the tunnel's `sshd-session` lived on (sshd there keeps no client alive, and
  the gateway's own TCP to alce had not timed out), both sockets listening, and a request to `api.sock` hung until the
  client's timeout (8 s). Every wk request there has one: `wk ai`'s 10 s, the logins' 30 s, a reading's 20 s.
- That session (uid 5035, the only one not `@notty`, started at the tunnel's start) ended with TERM: sshd removed
  neither socket file, and both then refused at once (`ECONNREFUSED`, 0.000 s). A new tunnel's forward to an existing
  path fails, and `ExitOnForwardFailure=yes` would end it every 15 s for ever: the unit's `ExecStartPre` removing both
  is what lets it come back. The stale files were left for it.

## Checkouts independent of the mirror, 2026-11-30

On a Mac (git 2.54.0, Apple Git-157), in a scratch directory, a three-commit repository cloned `--bare` as the mirror
and repacked. Nothing here ran on a server.

- `git clone --local --no-tags -c checkout.workers=0 mirror.git src`: no `objects/info/alternates`; the four pack files
  (`.pack`, `.idx`, `.rev`, `.bitmap`) have link count 2 and the mirror's inodes. A fourth commit fetched into the
  mirror, then `repack -ad` and `gc --prune=now` there: the clone's packs dropped to link count 1, `git fsck --full`
  clean. `rm -rf mirror.git`: `git fsck --full` clean, `git log` all three commits.
- The same into an APFS disk image (another filesystem): `--local` failed, `fatal: failed to create link
  '.../pack-....pack': Cross-device link`, exit 128. With no `--local` (a path implies it) the clone copied: exit 0,
  link count 1, a new inode, no `alternates`, `fsck` clean after the mirror was removed. On one filesystem the clone
  with no flag hard-linked as `--local` did (link count 2). So `wk new` passes no `--local`.

## Logging in to Claude again, on a Mac, 2026-11-30

No server and no real login: the injector's own program (`python3 -I injector.py <dir> <port>`, its `main` unchanged,
`tailscale ip -4` a script answering 127.0.0.1, `TOKEN_URL` a fake endpoint on loopback, and Claude's hosts upstream
refused so that nothing left the machine), each login delivered by the controller role's `login.yml` under the real
`ansible-playbook` (core 2.22), as `wk machine setup <controller> --stage controller` runs it.

- The stored login, whose refresh token the endpoint refuses (`invalid_grant`), delivered: `changed=3`. An agent's
  request through the injector is answered 401 with the endpoint's refusal and its remedy (`log in to Claude again,
  wk key set claude-login, then wk machine setup this machine`), and `wk doctor`'s reading of the injector is missing,
  with the same words.
- A new login stored and delivered: `Deliver the login` changed, the injector unrestarted. `wk doctor`'s reading: ok,
  `it holds the claude.ai login`. The next request, within the old login's 60 s backoff, asks the endpoint with the new
  refresh token at once, and the file holds the refreshed one.
- A setup with no new login: `Deliver the login` skipped, `changed=0`, the refreshed login kept.
- What this does not prove: Claude Code itself, the real token endpoint, systemd, and `wk key set` (its probe asks
  Anthropic; the store's file was written as it writes it).
- A login of Claude's own on a Mac: Claude Code 2.1.332 with `CLAUDE_SECURESTORAGE_CONFIG_DIR=<dir>` reads the login
  keychain's item `Claude Code-credentials-` and the first 8 hex digits of `<dir>`'s SHA-256 (`claude auth status`:
  `loggedIn` true with an item of a fake login under that name, false without). The credentials role's keychain tasks,
  run by the real Ansible on this Mac with `wk_home` a scratch path, removed an item made for each of wk's two
  directories (`changed`), and a second run was `changed=0`.

## alce and the box under it down, 2026-11-30

Read from tolken at 07:35 UTC, changing nothing anywhere; alce's own logs are out of reach until it is back.

- `tailscale status --json`: alce `Online: true` but `LastSeen 2026-11-29T23:30:00.1Z`, no handshake, nothing received;
  `tailscale ping alce` no reply, ssh to it `connect ... Operation timed out`. immich and nextcloud (`tag:app`) `Online:
  false`, `LastSeen` the same `23:30:00.1Z`. fbi-surveillance-gateway (`tag:app`, an exit node) is `Online: true` and
  does not answer `tailscale ping` either. Every one of them has the home DERP region `tor`, as overleaf and frigate do;
  moose, ante and tolken are on one LAN (192.168.1.x, `mad`), where moose and ante answered at once. So alce sits at a
  site of its own with those services, and at least three of that site's nodes went silent together. The control
  server rounds a recent `LastSeen` (two other nodes read `05:30:00.1Z` and `07:30:00.1Z`), so "together" is a bucket
  of minutes, not an instant. What the box is (a hypervisor, a container host, one small machine) the tailnet does not
  show. Control still calling alce and the gateway online while neither answers is unexplained.
- What the session driving alce ran, from its transcript. On alce: a read of the units (all three `enabled`, `Linger=yes`,
  `wk-api` 30.1 MB, peak 33.1 MB; the tunnel 4 MB), `git pull --ff-only` to 6d1eae34 and `wk machine setup alce` (17.7 s,
  `ok=23 changed=2`: the API's unit and its restart at 23:25:51), then `wk machine setup buildbox4 >
  /tmp/setup-bb4-1.log` over ssh, which dropped (`Read from remote host alce: Operation timed out`). Nothing else was
  changed on alce. On buildbox4: reads, and at about 01:45 UTC, long after alce went, `kill -TERM` of the tunnel's own
  `sshd-session` (pid 1009042), which left both sockets refusing for the unit's `ExecStartPre` to remove.
- `wk machine setup buildbox4` had already run on alce twice on 29 Nov (`ok=68 changed=22`, and again after ef42006d),
  and `wk machine check buildbox4 --from ante` once, each without trouble.
- When alce stopped, read on buildbox4 at 07:48 UTC (its user journal and `~/.ansible/tmp`): the setup's `ssh
  buildbox4 true` ended at 23:26:11 UTC, the facts were gathered at 23:26:19, the login's `PATH` read at 23:26:23, and
  at 23:26:26 the next module (`AnsiballZ_command.py`, the linger task's) was copied there and never run: its
  directory is still there. The ssh connection from the gateway closed at 23:42:14, some 15.8 min later, which is
  Linux's give-up on a peer that acknowledges nothing (about 15.4 min of retransmissions). So alce went silent at
  about 23:26:26, 30 s into the setup and in its first, light tasks, not four minutes in; and abruptly: a kernel
  thrashing its swap still acknowledges TCP, and would have kept that connection open.

What a shared machine's setup puts on the controller, from the code: one `ansible-playbook`, limited to one host, so
one worker at a time; each task over ssh through the gateway (two ssh processes, kept by ControlPersist), and some
delegated to alce itself (`ssh-keygen`, slurp, template, stat, the units) or to ante (its key). The large things run on
buildbox4: `get_url`, the SDK image's pull and the mirror's fetch (already there, so no-ops), each polled every 30 s.
Nothing large is read or copied on alce (no xip, no Ubuntu image, nothing of `cache/`); the `file` lookups read small
secrets. ansible-playbook 2.22 peaked at 74 MB on tolken over 20 local tasks; on alce, with a worker, a module's
Python and the ssh processes, some 200 to 300 MB is the estimate. Nothing loops fast: the tunnel starts at most 4
times a minute, the polls are 30 s apart, pueue's retries are 10. The injector and the API each made a thread per
connection with no bound, and the API's handler had no timeout, but nothing on buildbox4 connected then (no container,
no workspace) and the API's journal shows a few requests an hour. No log grows fast enough to fill a disk.

The hypotheses, most likely first:

1. The box under alce stopped, abruptly, taking alce, immich and nextcloud with it. For: the three went silent in the
   same bucket, the person saw the box down, and alce's TCP stopped at once rather than slowing. Against wk as its
   cause: the same setup ran twice that day on the same 1 GB, and it stopped 30 s in, in tasks that hold little
   memory on alce. Its trigger is unknown: the box's own work, its hardware or its power; or a box that over-commits
   memory answering alce's growth as the playbook started (its first ansible-playbook with its inventory and worker,
   30 s after the API restarted) by killing or stalling its guests. Only the latter is wk's, and the box's own log
   decides it.
2. The site's uplink or power, with every node there gone. For: the exit node there does not answer either, and a lost
   uplink also stops TCP at once. Against: the person says the box went down, and control still calls two of the
   nodes online.
3. alce alone, frozen by its own memory pressure, with the box failing apart from it. Against: the same bucket for
   three nodes, and a thrashing guest would have kept acknowledging TCP.
4. A flood from wk (the tunnel's restarts, the relay reconnecting, threads without bound) or a full disk. Ruled out by
   the code and the journal above: nothing loops faster than 15 s, nothing was connecting, nothing writes much.

What changed, with nothing the person types changed (DESIGN.md, Provisioning):

- The controller runs unbounded: every playbook as the line typed by hand, and the injector, the API and each tunnel
  in no slice of wk's. A memory bound on it (a scope per playbook, a slice for the units, each a share of its memory
  with no swap) left Claude Code's installer no room beside the playbook, and was not worth its workaround; it is
  removed, and the controller and gateway roles remove the `wk-controller.slice` it left. alce is instead to be given
  more memory, which the box under it reserves with no overcommit, protecting itself (Needs a person).
- (Removed in the deletion round.) The injector holds at most 256 connections and the API 64; the next waits for one to end (30 s) and is then closed;
  the API closes an asker silent for 30 s.
- The tunnel's `Restart=always`, `RestartSec=15` stays: it is under systemd's start limit, so it never gives up.
- Not done, as they need root or change the machine: a cap on journald (its default is 10% of the disk, at most 4 GB),
  a swap file.

Unit-tested: both servers' bounds and the API's idle close on loopback sockets; the playbooks' syntax by Ansible; the
tunnel unit rendered by a real Ansible; the playbook's line as typed by hand under a user manager, and the units with
no `Slice=`. Not yet verified live: a playbook's real peak on alce.

## wk key login, 2026-11-30

On this Mac and in the code alone; alce is down and nothing was run against a real machine or with a real credential.

- The pinned Claude Code, 2.1.308 (`~/wk/cache/agents/claude/2.1.308` on this Mac, the version `wk_claude_version`
  pins), run with `CLAUDE_CONFIG_DIR` and `CLAUDE_SECURESTORAGE_CONFIG_DIR` a scratch directory: `auth --help` lists
  `login`, `logout` and `status`; `auth login --help` has `--claudeai` (the default: a Claude subscription),
  `--console`, `--email`, `--sso`; `auth status` has `--json` and `--text`. The scratch directory was left empty.
- Where it writes the login, from 2.1.308's own code: the secure storage's directory is `CLAUDE_SECURESTORAGE_CONFIG_DIR`
  when set, else the config directory, and off macOS the login is the plaintext file `.credentials.json` there. The
  check on moose (a fake login in a scratch directory and `auth status`) was not run: moose's ssh host key has changed
  since this Mac's `known_hosts` recorded it (`REMOTE HOST IDENTIFICATION HAS CHANGED`, ED25519
  `SHA256:o255BVIMFdt1+EKSxwLLz+57GmUom5JnPPUFp1G4SRk`), most likely its reinstall, which is for the person to confirm
  before this Mac's line 7 of `~/.ssh/known_hosts` is replaced.
- When a login ends, from 2.1.308's code: at login it writes `refreshTokenExpiresAt` = now + the token endpoint's
  `refresh_token_expires_in`, or now + 30 days when the endpoint gives none; a refresh takes the endpoint's new
  `refresh_token_expires_in` when given and keeps the old end otherwise; it warns 3 days before. That is what STATUS's
  "26 days" was read from. The injector did not take a refresh's new end before today; it does now.
- Every request wk makes with a claude.ai login (the store's probe, so `wk key set`, `wk key check` and `wk key login`;
  and the proof through the injector) sends `rules.OAUTH_HEADERS`: `anthropic-version` and `anthropic-beta:
  oauth-2025-04-20`, which 2.1.308 sends beside `Authorization: Bearer <accessToken>` (its minified
  `"anthropic-beta":ap` with `ap="oauth-2025-04-20"`; a live test reads the pinned binary for it). A fake OAuth token
  is refused alike with and without the header (`OAuth access token is invalid`), so whether a real login needed it
  is not known; sent, it cannot hurt.
- Claude Code's installer on alce. `install.sh <version>` checks nothing about memory: it fetches the *latest*
  version's number, that version's `manifest.json` (a SHA-256 and size per platform), and that binary (or its `.zst`,
  with `manifest.zst.json`'s checksum, where `zstd` is installed), checks the SHA-256, and runs `<latest> install
  <version>`, which fetches the pinned binary itself. "Claude Code needs roughly 512MB of free memory" is printed only
  after that step was killed with 137 on Linux. Measured on this Mac (`/usr/bin/time -l`; a staging HOME in a scratch
  directory): `install.sh 2.1.308` peaks at 246 MiB in one process, 15 s; `2.1.332 install 2.1.308` alone 245 MiB;
  2.1.308's `--version` 44 MiB, `auth login --help` 135 to 252 MiB, `auth status --json` 251 MiB. The real
  `agents/tasks/claude.yml` under the real Ansible, its whole process tree sampled every 50 ms: 444 and 460 MiB at
  the peak (the latest binary 224, a second Claude Code 82, Ansible's three Pythons 148, bash 3): close to half of
  alce's 1 GB, on macOS's numbers. The controller now runs unbounded and the installer runs there as on any machine;
  alce is to be given more memory (Needs a person). Linux's own peaks are not measured: moose is out of reach from here.

## Host keys from the tailnet, 2026-11-30

On this Mac (tolken) alone; alce is down, and nothing was changed on another machine.

- How Tailscale does it (v1.104.7, this Mac's and the version read): `tailscaled` with `--ssh` puts the host keys its
  Tailscale SSH server presents into its node's Hostinfo (`ipn/ipnlocal/local.go`, `hi.SSH_HostKeys`, only while
  `RunSSH`); they are the system's `/etc/ssh/ssh_host_*_key` where readable, else its own under its state directory,
  and the server signs with the same set (`ssh/tailssh/hostkeys.go`, `getHostKeys`). Every peer gets them from the
  coordination server; `tailscale status --json` shows them as each peer's `sshHostKeys`. `tailscale ssh`
  (`cmd/tailscale/cli/ssh.go`) writes them to `tailscale/ssh_known_hosts` in the user's config directory under each peer's full MagicDNS
  name and addresses and runs the system ssh with `UserKnownHostsFile` that file and `StrictHostKeyChecking yes`; that
  file is rewritten only by `tailscale ssh` and holds no short name, so plain `ssh moose` cannot use it, and wk asks
  `tailscale status --json` itself at each connection through `KnownHostsCommand` (OpenSSH 8.5). This Mac has OpenSSH
  10.3p1, moose 9.6p1 (Ubuntu 24.04); Debian 13 and macOS ship newer than 8.5.
- The tailnet's published keys: moose (`tag:wk-server`) publishes RSA, ECDSA and ED25519; its ED25519 key's fingerprint
  is `SHA256:o255BVIMFdt1+EKSxwLLz+57GmUom5JnPPUFp1G4SRk`, the one moose presents and this Mac's `known_hosts` refused
  (line 7 held `SHA256:rKBx0Gfg+WwbFfGVtEUjwk3GihtYJ2eh5K2wIGjCLBs`, the system before the reinstall). They match:
  moose is verified, and the change was its reinstall. alce and ante publish theirs too; this Mac publishes none (the
  macOS app serves no ssh).
- `ssh -o BatchMode=yes -F <a scratch config with the KnownHostsCommand> moose true` exits 0 with the stale line still in
  `~/.ssh/known_hosts` (`Found key in KnownHostsCommand-HOSTNAME:3`): ssh accepts a host when any key it was given
  matches. A command that prints a wrong key is refused (`Host key verification failed`). Ansible with wk's
  `ansible_ssh_common_args`, `-F /dev/null` and the stale line: `moose | CHANGED | rc=0`. The script takes 50 ms.
- This Mac: `~/.ssh/config.d/wk-tailnet` (which `~/.ssh/config`'s `Include config.d/*` reads) asks a copy of the script,
  `~/.local/share/wk/known_hosts.py`, for every host but buildbox4 and igalia.com. Plain `ssh moose true` exits 0;
  `~/.ssh/known_hosts` is unchanged, its line 7 left, unused. tolken's next `wk machine setup` writes the role's block
  too, naming `~/wk/tools`; the hand-written file can then go.

## The deletion round, 2026-11-30

An audit of the whole tree against its goals (simple, upstream's wherever possible, stable, the least kept here, no
hacks, few branches, well tested) removed 780 lines; `wk selftest` passes, 763 tests. Nothing below was run on a real
machine: alce is still down.

- `wk ai claude --own-login`, its barrier, its doctor rows, the keychain's item names and their removal. The way
  through when the injector cannot serve is `claude` typed by hand (DESIGN.md, A way through): wk adds no command for
  an outage.
- What only an older wk needed: the removal of the push keys' files and ssh's `Include`, of `wk-controller.slice`, and
  `wk doctor`'s "left by an older wk". By hand, once, where an older wk ran:
  `rm -rf ~/wk/secrets/{deploy,credentials.sh,ssh_config,known_hosts,rotate-key}` on a server, and
  `rm ~/.config/systemd/user/wk-controller.slice && systemctl --user daemon-reload` on alce.
- The connection bounds of the injector and the API (the alce record above rules a flood out); the API's 30 s idle
  close stays.
- `wk gc`'s per-lane flags (no lane had one), `Machine.spawn` and `copy` (no caller), `WK_MAX_JOBS` and
  `WK_MB_PER_JOB`, a conf's `cmake=` and `sdk_image=` (no conf set one), `bubblewrap` from the installed packages.
- A workstation's no-sleep is logind's refusal alone. The dconf lock and udev rule an earlier setup wrote on ante were
  called harmless here and were not: the lock refused the GNOME settings' load (below), and both were removed by hand.
- The pueue role no longer makes the build group, which `wk build` makes; `wk doctor` has no `build group` row.
- An agent's `CLAUDE.md` said `git push`, `git-webkit` and `gh` work in its session; they are refused there, and it
  now says so.
- DESIGN.md's table of departures from upstream gained the lines the code had and the table lacked.

## The host's network card hung, 2026-11-30

Read on 2026-11-30 from the host's and alce's own journals, changing nothing; it replaces the hypotheses of "alce and
the box under it down" above, which were made without those logs.

- The box under alce is a Proxmox VE 9.2.5 host, tailnet node `fbi-surveillance-gateway` (Lenovo ThinkCentre M720q,
  6 cores, 16 GB). alce is VM 104, with 2 GB (not 1 GB, as recorded above); nextcloud (100) and immich (103) are
  containers; all are bridged on `vmbr0` over the onboard Intel NIC `eno1` (`e1000e`).
- 2026-11-29 23:26:28 UTC, the host's kernel: `e1000e 0000:00:1f.6 eno1: Detected Hardware Unit Hang`, again every
  2 s for 10 h 50 min (19,509 lines), with no adapter reset. No such line in any earlier boot back to 2026-07-30.
- The host, alce and both containers kept running and logging, cut off from the network. No OOM kill, memory
  pressure, lockup, I/O error or thermal event on the host or on alce; the host used 6.4 of 16.6 GB, alce 0.8 of 2.
- 10:16:44 UTC both journals end with no shutdown sequence, and the host boots at 10:17:38: a power cycle (inferred).
- The hang came 20 s after `wk machine setup buildbox4`'s first ssh from alce, whose traffic was nearly all that left
  `eno1` in that minute (about 0.6 MB): most likely one of its frames met the NIC's fault (inferred; nothing logs the
  frame). The same play had run twice that day. alce was at 6d1eae34: none of the memory bounds of 30 Nov were on it.
- A known fault of this NIC family with TSO and GSO on, which `eno1` has. PLAN.md, Track G, turns them off.

## The host's NIC offloads off, and the tailnet's routes, 2026-11-30

PLAN.md, Track G, done by ssh from tolken. Only the host was changed.

- G1. On the host, before: `tcp-segmentation-offload: on`, `generic-segmentation-offload: on`. `ethtool -K eno1 tso
  off gso off` (exit 0); after, from a new connection, both `off` and no `Hardware Unit Hang` in `dmesg`.
  `/etc/network/interfaces` (its copy beside it, `interfaces.bak-2026-11-30`) gained one line under `iface eno1 inet
  manual`: `post-up /usr/sbin/ethtool -K eno1 tso off gso off`. `ifreload -a --syntax-check` exits 1 with one warning
  about the untouched `bridge-fd 0` of `vmbr0` and nothing about `eno1`. Not proven: that the line runs at boot
  (`eno1` has no `auto` and comes up as the bridge's port); that needs a reboot with somebody at the box.
- G2. `pct start 100` (nextcloud) and `pct start 103` (immich): both `running`, both answer `tailscale ping`, direct
  after the first pongs. Their `onboot: 0` is unchanged. Containers 101 (overleaf) and 102 (frigate) were stopped and
  left so.
- G4. Two sites: the host and alce on one LAN (nearest DERP Toronto, UPnP port mapping), moose, tolken and ante on
  another (nearest DERP Madrid, no port mapping). Every machine: UDP true, `MappingVariesByDestIP` false. Every pair
  that the policy lets see each other is direct: host and alce 0 to 1 ms; moose, tolken and ante 3 to 5 ms; across
  the sites 131 to 144 ms. Three pairs (alce to moose, alce to ante, host to ante) answered through DERP (`mad`) on a
  first run of three pings and direct minutes later: an idle path warming up with no port mapping on one side, not a
  fault. The host and moose do not see each other, by the policy (`tag:app`, `tag:wk-server`). ante refuses ssh from
  tolken (`tag:workstation`), as DESIGN.md has it: the controller alone sshes into a workstation.
- G5. Tailscale 1.104.7 everywhere (1.104.5 on the host). alce accepts routes (10.99.0.0/24, 10.99.1.0/24), nobody
  else does; no machine uses an exit node; MagicDNS resolves every visible name. One departure: tolken's `RunSSH` is
  false, as its GUI Tailscale app serves no ssh, which its reinstall mends (PLAN.md, N5). Nothing was changed.

## alce and moose set up from the day's tree, 2026-11-30

Typed on alce (as `jmichaud`, from tolken) between 10:52 and 11:06 UTC, at 75da9fb0, after the deletion round and
PLAN.md's C1 to C5, C7 to C11 and C15. alce answered throughout.

- alce: `git pull --ff-only` from 6d1eae34 (52 commits); the stale `wk-controller.slice` removed by hand. `wk doctor`
  before the setup: three rows missing (the API of the old commit refusing `kind=remote`, no `KnownHostsCommand`, no
  Claude Code for `wk key login`). `wk machine setup alce`: `ok=30 changed=9 failed=0` in about 30 s (the tailnet's
  host keys, Claude Code's install, the injector, the units, the commit the API serves). Again: `ok=23 changed=0`.
  `wk doctor` after: every row ok; the injector `holds the claude.ai login; its refresh token ends in 18 day(s), on
  2026-12-19`.
- moose: `wk machine setup moose`: `ok=53 changed=12 failed=0` in about 5 min (wk's checkout, the tailnet's host keys,
  wk's slice, pueued, the pinned node's five tasks, pi, an agent's instructions, `env.sh`). Again: `ok=47 changed=0`.
  `~/wk/cache/node-22.23.5/bin/node --version`: `v22.23.5`. `wk doctor` on moose: all 21 rows ok, `host keys` from the
  tailnet, `node` and `pi` among them. moose holds no workspace, so pi was not started in one.
- buildbox4: `command -v xz` prints `/usr/bin/xz`; `wk-tunnel-buildbox4` on alce is `active (running)` since 10:18:04
  UTC, back by itself with the host. No setup was run there.
- First run on real machines of: site.yml as a play per kind, the units' ordinary restart, the tailnet's host keys,
  pi's pinned node, and the tree without what the deletion round removed.

## moose and buildbox4 checked from ante, 2026-11-30

Typed on alce at 75da9fb0, 11:08 to 11:48 UTC; every command exit 0, nothing re-run.

- `wk machine check moose --from ante`: `ok=22 changed=8 failed=0 skipped=1` in 12 min 14 s. Every step typed on ante
  through ssh: the workspace, the dry run, the refusals, the slice's bound, `wk build --kill`, the jsc-release build,
  jsc, Claude answering through the injector, an agent's push refused, a person's dry-run push, git-webkit's setup,
  `git pull`, no credential on the server, a stress test, `wk ls`, `wk zed`, the workstation never suspending, the
  removal, nothing left to reclaim. Skipped: pi's answer, which waits for `litellm_url` (PLAN.md, N8).
- `wk machine setup buildbox4`: `ok=65 changed=16 failed=0` in 5 min 52 s (the tunnel's unit and ssh config, wk's
  checkout, the slice, pueued, the pinned node and pi, an agent's instructions, `env.sh`, and `Remove a claude.ai
  login at rest`, changed: a `~/.claude/.credentials.json` was there, and is gone). Again: `ok=59 changed=0`.
- `wk machine check buildbox4 --from ante`: `ok=22 changed=8 failed=0 skipped=1` in 14 min 6 s, the same steps.
- After: `wk ls` on alce lists nothing, `wk status` on moose `no tasks`, `wk-tunnel-buildbox4` active.

## ante set up and used with moose, 2026-11-30

Typed on alce at 8f2b021e, 11:49 UTC on; every command exit 0, nothing re-run.

- `wk machine setup ante`: `ok=24 changed=4 failed=0` (both ssh configs, wk's checkout, the tailnet's host keys; Zed's
  settings were already the repo's). Again: `ok=24 changed=0`. No sudo password asked.
- On ante: `~/wk/tools` at alce's commit; Zed 1.30.2, its `settings.json` and `keymap.json` byte-equal to the role's;
  git's `include.path` the role's gitconfig, its settings in effect; `ssh -G` gives moose `user jmichaud` with the
  tailnet's `KnownHostsCommand`, and `devbox-arm64-2` and `devbox-armhf-2` (the `remote` kind) `hostname
  bbox-12-arm64` and `bbox-12-armhf`, `user jmichaud`, `proxyjump igalia.com`; logind's `CanSuspend` `"no"`;
  `ssh moose true` with no prompt.
- Typed on ante: `wk new e2e-ante` on moose, `wk ls` names it with moose, `wk --dry-run zed e2e-ante` would run
  `zed ssh://jmichaud@moose/home/jmichaud/wk/ws/e2e-ante/src`; `wk ai claude e2e-ante -- -p "Reply with exactly: OK"`
  prints `OK` through the injector (after a line `[claude-code:unrecognized_model] {"model":"claude-fable-5-2",...}`
  from the pinned 2.1.308); `wk ai pi e2e-ante -- --version` prints `1.7.0` (PLAN.md L1a's other half); `wk logins --
  git ls-remote https://github.com/justinmichaud/WebKit.git HEAD` answers, naming the logins it held and no value, and
  a new shell's environment holds no token; `wk rm e2e-ante --yes`, and `wk ls` lists nothing.
- `wk machine save ante`: `changed=0`, "unchanged", and alce's checkout clean: the round trip of Zed's settings.
- Not run: a real Zed window (it needs the person's desktop session).
- Claude Code is not on ante: no `claude` on its `PATH`, no `~/.claude`. ante (`tag:person`) reaches alce's ports
  3128 (the injector) and 3129 (the API).

## ante given Nextcloud, samply and the GNOME settings, 2026-11-30

Typed on alce at 83dfd0a9, 12:00 UTC on.

- `wk machine setup ante`: `nextcloud-desktop` 3.16.7 installed (`become` asked no password), samply 0.13.1 fetched,
  unpacked into `~/wk/cache/samply-0.13.1` and linked at `~/wk/bin/samply` (`samply --version`: `samply 0.13.1`).
  Then `failed=1` at `Merge the saved settings into them`: `dconf load /` exit 1, `error: The operation attempted to
  modify one or more non-writable keys`, the same on a second run. The cause: `/etc/dconf/db/local.d/locks/
  00-wk-no-idle-suspend`, written by the workstation role of 29 Nov and left when the deletion round took its tasks
  out, locks `sleep-inactive-ac-type` and `power-button-action`, which the saved settings set.
- By hand on ante, once (root): `rm /etc/dconf/db/local.d/00-wk-no-idle-suspend
  /etc/dconf/db/local.d/locks/00-wk-no-idle-suspend /etc/udev/rules.d/90-wk-no-ethernet-wake.rules`, `dconf update`.
  logind's `CanSuspend` still `"no"`.
- `wk machine setup ante` again: `ok=31 changed=2 failed=0` (the settings loaded; wk's checkout). Again: `ok=31
  changed=0`.
- ante's dconf before the load is kept at `alce:~/wk-op-logs/ante-dconf-before-2026-11-30.dconf` (91 lines).
- The saved settings were dumped on an Ubuntu machine, and on ante's Debian they name things that are not there:
  the wallpaper (`/usr/share/backgrounds/System76-Fractal_Salad-...png`), the `Yaru-dark` theme and `Yaru` icons,
  all four enabled extensions (none is installed), the favourites `firefox_firefox.desktop` and `code.desktop` (ante
  has `firefox-esr.desktop`), a custom keybinding's `kitty`, `hx`, `xdotool`, `wl-paste` and `~/hx-open.sh`, and
  Ptyxis's shortcuts. The person sets the desktop right on ante and types `wk machine save ante` on alce, which
  makes ante's the saved settings.

## claude on ante, through the injector, 2026-11-30

Typed on alce at 50495113, about 12:30 UTC.

- `wk machine setup ante`: `ok=47 changed=9 failed=0` (Claude Code 2.1.308 by its installer, the injector's CA, the
  placeholder login, the launcher `~/wk/bin/claude`, wk's checkout). Again: `ok=40 changed=0`.
- On ante, in a login shell: `command -v claude` is `/home/jmichaud/wk/bin/claude`; `claude --version` prints `2.1.308
  (Claude Code)`; `claude -p "Reply with exactly: OK"` prints `OK`, exit 0. No `~/.claude/.credentials.json`; the login
  in `~/wk/claude-login` is the placeholder; the login shell's environment has no proxy variable.
- Not run: an interactive `claude` (its first-run onboarding with the placeholder), which is the person's to open.
- `wk machine check moose --from ante` at 50495113, with the new step `claude on the workstation answers through the
  injector`: `ok=23 changed=9 failed=0 skipped=1` (pi's answer, which waits for `litellm_url`).

## A faster JSC build on a Mac, measured outside wk, 2026-11-30

The person's record of a session on a Mac (base M4, 4P + 6E, 32 GB, macOS 27, Xcode clang, CMake 4.1, Ninja 1.13,
the public SDK), kept as it was written. The injected CMake file it names is `lib/wk/webkit/webkit-fast-build.cmake`.
PLAN.md, Track B, puts it into `wk build`.

Audience: the agent maintaining wk-tools. Everything here was measured on one
machine (base M4, 4P + 6E, 32 GB, macOS 27, Xcode clang, CMake 4.1, Ninja
1.13, public SDK), building the `jsc` target in Debug from a WebKit checkout
at `5b65d918e3c7`. Nothing was tested on Linux or in a wk workspace.

### Result

| Clean JavaScriptCore debug build | Time |
|---|---|
| CMake + Ninja, stock (`mac-dev-debug` preset) | 65-81s |
| + injected CMake file (below), build dir outside the checkout | 48-52s |
| Same, warm ccache | 14-16s |
| Configure | 13-15s |

All of it works against an unmodified WebKit tree.

### The four things that matter

### 1. Use the CMake path on Apple ports, not Xcode

`build-jsc --debug --export-compile-commands` is an `xcodebuild` build, and
that flag sets `GCC_PRECOMPILE_PREFIX_HEADER=NO` (`Makefile.shared`), so every
file re-parses its prefix header. wk already documents this under
`WK_NO_COMPILE_COMMANDS`. The CMake build writes `compile_commands.json`
itself and keeps precompiled headers:

```
cmake --preset mac-dev-debug -B <build dir> <options below>
cmake --build <build dir> --target jsc
```

The Xcode build was not timed to completion, so there is no measured ratio.

### 2. Pass one injected CMake file

`-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=<path>/webkit-fast-build.cmake`

The file is at `~/.local/bin/webkit-fast-build.cmake` on this Mac; copy it
into wk-tools. It does two things:

- **ccache fix (macOS, public SDK only).** Public-SDK builds add
  `-ivfsoverlay <availability overlay>` to every compile
  (`Source/cmake/OptionsCocoa.cmake`, `if (NOT USE_APPLE_INTERNAL_SDK)`).
  ccache rejects that flag as "unsupported compiler option" unless the
  `ivfsoverlay` sloppiness is set, and the launcher WebKit generates
  (`Source/cmake/WebKitCCache.cmake`) does not set it: 0 of 862 calls were
  cacheable. The file writes its own launcher with that sloppiness added and
  sets `CMAKE_<LANG>_COMPILER_LAUNCHER`, which makes WebKit skip its own.
  Result: 431/431 hits on a clean rebuild.
- **Build-graph fix (Ninja, shared JavaScriptCore).** JavaScriptCore links
  the `LowLevelInterpreterLib` object-library target, so Ninja orders every
  JavaScriptCore compile after `LLIntAssembly.h`. That header comes out of a
  serial chain (two Ruby offlineasm runs plus two small compiles, about 20s)
  and only `LowLevelInterpreter.cpp` includes it. The file removes the target
  from `LINK_LIBRARIES` at the end of configure and links the object file via
  `target_link_options` + `LINK_DEPENDS`. JavaScriptCore compiles then start
  at about 12s instead of 27s.

Check it took effect: configure prints
`wk-fast-build: JavaScriptCore compiles no longer wait for LLIntAssembly.h`,
and `cmake_object_order_depends_target_JavaScriptCore` in `build.ninja` no
longer mentions `LowLevelInterpreterLib`.

It deliberately does nothing when JavaScriptCore is not a shared library
(link options do not reach a static archive) or when the tree no longer lists
the target in `LINK_LIBRARIES`.

### 3. Keep the build directory out of the checkout

With the build in `WebKitBuild/` an editor (Zed here) reran full-tree
`git status` and `git diff` scans for the whole build, costing more than one
core between them, and Spotlight workers appeared. With the build in
`~/Development/WebKitBuild.noindex/<name>` both were gone. The `.noindex`
suffix is what should keep Spotlight out; that part is inferred from two
runs, not isolated. `file_scan_exclusions` in the editor and
`core.fsmonitor` (on or off) made no difference.

A workspace with no editor attached may not see this cost at all.

### 4. ccache size

Default limit is 5 GB. JavaScriptCore debug used 0.1 GB. Full WebKit was not
built; `Tools/ccache/README.md` suggests 20 GB or more for a debug build.

### Tried, no measurable effect

- Ruby YJIT (`RUBYOPT=--yjit`): the two offlineasm scripts go from 4.3s/4.8s
  to 2.7s/4.1s alone, invisible in the full build. System Ruby 2.6 and
  Homebrew 3.4 are about equal.
- Job counts 8, 10, 16: all slower than Ninja's default (12 on 10 cores).
  wk derives its own job count from memory; this only says the default was
  already right here.
- Seeding `.ninja_log` from a previous build to influence scheduling.

### Known remaining cost

`UnifiedSource-dfg-1.cpp` takes about 22s and starts about 7s after its
precompiled header is ready, waiting for a job slot. It is the tail of every
cold build. Not fixed.

### Not found

No EWS-backed remote ccache exists in the open tree (CMake files, build
scripts, `Tools/CISupport`). If Apple has one it is internal configuration,
and a public-SDK build would likely miss anyway because its compile commands
differ (the overlay flag and the SDK).

### Caveats

- Run-to-run noise on this machine was several seconds; it is a fanless
  laptop that was in use during measurement.
- No tests were run against binaries built this way beyond `jsc -e`.
- The ccache half is macOS-only by construction. The graph half is generic
  to Ninja but was only exercised on the Mac port.

## Remote Control through the injector, and wk gc on a workstation, 2026-11-30

- Remote Control, read from real sessions in tmux and the injector's journal (12:50 to 13:25 UTC, Claude Code
  2.1.308): on moose `wk ai claude rc-test` shows `/remote-control is active` with a claude.ai session link; the same
  on buildbox4 through the tunnel and the relay (`[bridge:repl] handleStateChange state=connected`), where `wk ai
  claude rc-test -- -p "Reply with exactly: OK"` prints `OK` and `wk doctor` is all ok; and on ante with the launcher.
  The journal: `api.anthropic.com POST /v1/code/sessions with the login -> 200`, `.../bridge with the login -> 200`,
  the worker's event stream and heartbeat `as sent -> 200`; no 401, 403 or refused OAuth endpoint. Remote Control's
  bridge is `api.anthropic.com` alone: no host beside the injector's three (read from Claude's `--debug-file`).
  Not proven: the session seen in claude.ai, and the hosts used once a remote client drives it.
- On by default: Claude Code's own key `remoteControlAtStartup` (what `/config`, "Enable Remote Control for all
  sessions", writes to `~/.claude/settings.json`). Without it a plain `claude` starts no bridge; with it, given by
  `--settings`, it does; `-p` and `--version` are unaffected. At 6ac8ffd7 it is in a server's settings.json and in
  `<wk home>/claude-settings.json`, which the workstation's launcher passes.
- An interactive `claude` on ante with the placeholder shows the theme picker, the security notes and the folder's
  trust dialog, and no login prompt.
- Setups at 6ac8ffd7 (cdfdf5ad's `wk gc` on a workstation included), typed on alce, each machine twice: alce
  `changed=2` then 0, ante `changed=4` then 0, moose `changed=2` then 0, buildbox4 `changed=2` then 0, all exit 0.
  After: on ante `claude -p` prints `OK`, `wk gc` prints `nothing to reclaim` (exit 0), `cache/` holds
  `samply-0.13.1` and `agents/claude/2.1.308`; moose's settings.json has the key.
- buildbox4's `~/.bash_profile` line 3 sources `~/wk/tools/shell/bashrc`, of the previous tree, and every login shell
  prints that it is not there: the person's to remove.
- Left running for the person to see: tmux session `rc-test` on moose, workspace `rc-test`. To end it: `tmux
  kill-session -t rc-test`, then `wk rm rc-test --yes`.

## The shell's startup files as links into the checkout, 2026-11-30

- At 867c121a. `tests/test_shell.py` run in a scratch clone on moose (Ubuntu 24.04: bash 5, dash, no zsh) and on ante
  (Debian 13: bash 5, dash, no zsh): 15 tests, OK, 4 skipped for zsh. On moose two failed first: Ubuntu's
  `/etc/bash.bashrc` prints its sudo hint to an interactive shell of a new home; the tests' homes now hold the file
  that quiets it.
- Each machine's own `~/.profile`, `~/.bash_profile`, `~/.bashrc`, `~/.zprofile`, `~/.zshrc` copied to
  `~/dotfiles-before-2026-11-30` on alce, buildbox4, moose and ante before any setup.
- alce: `wk machine setup alce` `changed=3`, again `changed=0`; the links in place; a login shell finds
  `~/wk/bin/wk`; `wk doctor` all ok.
- buildbox4: `wk machine setup buildbox4` `changed=2`; `ssh buildbox4 true` prints nothing (the previous tree's
  `tools/shell/bashrc` line went with its `.bash_profile`); a login shell finds wk; `wk doctor` all ok; `scp` works.
  It has zsh, so a typed bash there becomes zsh, as the previous tree's rc had it.
- moose, ante and tolken wait for the build measurements running on them.

## A Mac's jsc presets by CMake, in wk, 2026-11-30

c5ac8ef3, measured with the worktree's `./wk` on tolken (M4, 10 cores, 32 GB, Xcode 27.2, cmake 4.1.0, ninja 1.13.2,
ccache 4.14.3; WebKit 8457cc509074; 10 jobs; wall time of `wk build`; target `jsc-all`, 741 steps, where the
person's guide built `jsc` alone). The Mac was in use and Spotlight ran through most of it.

- The entry is upstream's own: `Tools/Scripts/build-jsc --cmake --debug|--release --cmakeargs=-DCMAKE_PROJECT_TOP_
  LEVEL_INCLUDES=<tools>/lib/wk/webkit/webkit-fast-build.cmake --makeargs=-j<n>`, with `WEBKIT_OUTPUTDIR=
  <ws>/build/cmake-mac/<Debug|Release>` and `CCACHE_DIR=<ws>/build/ccache`. No direct `cmake` call.
- `jsc-debug` cold: 83.6 s on its first run (load about 8), 155 to 163 s repeated under Spotlight's load; a clean
  rebuild on a warm ccache 29.0 s (44.8 s under load), 503 of 503 hits. Stock CMake without the file, under load:
  173.5 s, and 0 of 503 calls cacheable (the guide's finding, reproduced). The Xcode `build-jsc --debug` wk used
  before, under load: 467 s.
- `jsc-release` (upstream's `--release`: `-O3 -DNDEBUG`, no `-g`): cold 242.7 s, warm 42.7 s, 503 of 503 hits.
- Configure 8 to 11 s, printing `wk-fast-build: JavaScriptCore compiles no longer wait for LLIntAssembly.h`.
- `wk run <ws> -- -e 'print(1+1)'` prints 2 for both; `wk test <ws> -- JSTests/stress/array-push-contiguous.js` exits
  0 for both (708.6 s debug, 76.4 s release: upstream runs testmasm, testair, testb3, testdfg and testapi first).
- Memory at 10 jobs: 9.2 GB summed for debug, 10.7 GB for release, the largest clang 2.9 GB: the JSC-only figure of
  1536 MB a job is kept.
- Not reproduced: the guide's 48 to 52 s and 14 to 16 s (a smaller target, a quieter machine); the file's gain over
  stock was within this run's noise (155 to 163 s against 174 s); and a workspace's build directory is indexed by
  Spotlight, unlike the guide's `.noindex` one.

## JSC build times on moose, and the caches there are, 2026-11-30

Measured through `wk build` on moose (80 Neoverse-N1 cores, 125 GB, governor `ondemand`; the SDK container v5: clang
21.1.6, cmake 4.2.3, ninja 1.13.2, ccache 4.12.3, lld; WebKit 421dbcb42db4; 76 jobs at 1536 MB). Raw outputs:
`alce:~/wk-op-logs/perf/`. Experiments configured the preset's build directory by hand with wk's cmake line plus one
option, then ran `wk build`.

| seconds | cold | clean rebuild, warm ccache | no-op | touch | a real edit (JSObject.cpp) |
| --- | --- | --- | --- | --- | --- |
| jsc-debug | 266.6 (again 266.2) | 61.5 | 4.1 | 6.1 | 22.7 |
| jsc-release | 461.1 | 59.1 | 4.6 | 5.6 | 44.9 |

- ccache: 777 calls, all cacheable; cold 0 hits, warm 777 of 777, the precompiled headers among them.
- Cold: configure 20 s, wk and the script 4 s, ninja 241 s (debug) and 436 s (release). JavaScriptCore is a shared
  library, unified sources and PCH are on, the linker is lld; every link together is 2 to 3 s, so
  `WEBKIT_NINJA_LINK_MAX=1` costs a jsc preset nothing. Mean CPU busy 38% (debug), 34% (release); peak memory 24 GB
  and 32 GB.
- No JavaScriptCore compile started before 121 s (debug), 119 s (release): each is ordered after
  `LowLevelInterpreterLib`, behind a serial chain (SettingsExtractor.o 35 s, DesiredOffsets.h 11 s, OffsetsExtractor.o
  28 s, LLIntAssembly.h 14 s, LowLevelInterpreter.o 20 s).
- The release tail: `UnifiedSource-runtime-31.cpp` 263 s, alone for the last 105 s; `runtime/LiteralParser.cpp` is
  200 s of it at `-O3 -g`, its siblings 27 s.
- Warm: 20 s of configure, 28 s of serial Ruby offlineasm that no cache helps, 4 s of hits.
- With `-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=<webkit-fast-build.cmake>` (configure prints `wk-fast-build: JavaScriptCore
  compiles no longer wait for LLIntAssembly.h`; `jsc -e` runs): cold debug 266.6 s to 187.6 s, cold release 461.1 s to
  391.6 s, warm unchanged. JavaScriptCore's compiles then still wait 36 s on WTF's and bmalloc's object-library
  targets. With `depend_mode` and `pch_external_checksum` beside it: 187.6 s to 178.9 s, one run.
- `CCACHE_BASEDIR=<src>` is inert: the SDK compiles the sources as `/sdk/webkit/...`.
- Release's `-g` on the runtime-31 bundle: 236 s with `-O3 -g -gsplit-dwarf`, 193 s with `-O3`; split DWARF is free
  (236.4 s against 235.6 s); `-O2` is no faster than `-O3`.
- Caches. The tree takes sccache as its launcher when `WEBKIT_USE_SCCACHE=1` or a `SCCACHE_*` backend is set
  (`Source/cmake/WebKitCCache.cmake`); `Tools/CISupport` configures no cache. The SDK's `wkdev-setup-sccache` is
  distributed compilation for Igalians (a scheduler at `sccache.igalia.com`, a token from Igalia's internal mail).
  Its `wkdev-setup-remote-ccache` is the bots' ccache store: bazel-remote at `wk-ccache-bazel.igalia.com:25689`
  behind a port knock, no token; after the knock `/status` answers 580 GiB, 5.4 M files. A cold `wk build
  jsc-debug` with it read-only: 0 of 777 remote hits, 268.0 s. So: EWS publishes no sccache cache; the Igalia bots
  share a ccache store, and wk's build line does not hit it (PLAN.md, B4). The knock opened that port for moose's
  address.
- Not measured: upstream's stock lines, the job count, an x86_64 machine. ante has no podman or compiler, and nothing
  was built there.

## moose and ante at 9a41896e: the shell's files, and the faster Linux build confirmed, 2026-11-30

- `wk machine setup moose`: `changed=2` (wk's checkout, the shell's links), again `changed=0`. `wk machine setup ante`:
  `changed=3` (the same, and the GNOME settings merged again), again `changed=0`.
- On both: `ssh <host> true` prints nothing; `bash -lc` and `sh -lc` find `~/wk/bin/wk`. `wk doctor` on moose all ok.
  `wk enter b3 -- git status` in the container exits 0.
- Through a plain `wk build` on moose, 76 jobs, the injected file in the line (configure prints the `wk-fast-build`
  line): `jsc-debug` cold 194 s (266.6 s before), a clean rebuild on a warm ccache 61 s; `wk run b3 -- -e
  "print(6*7)"` prints 42.
- Not yet: an interactive `wk enter` in the container, Zed's remote terminal, `jsc-release` through `wk build`.

## ante given podman and the SDK's image, 2026-11-30

- `wk machine setup ante` at 396a21f8: `ok=44 changed=3` in about 7 min (podman 5.4.2 and uidmap from apt, the v5
  image pulled, wk's checkout). Again: `changed=1`, the GNOME settings merged again: the person is changing the
  desktop in their open session, and each setup writes the saved values back over it until `wk machine save ante`.
- 6 cores, 15.8 GB (12 GB available), 12 GB swap; 159 GB free after the image (17.2 GB) and podman's id-shifted
  copy of it for `--userns=keep-id` (21 GB, 5 min, made at the first `podman run`).
- No build ran: the permission system refused the agent's `podman run ... Tools/Scripts/build-webkit --jsc-only
  --release` on ante twice. To type on ante: `cd ~/perf-scratch && ./run.sh A-rel-cold-upstream
  ghcr.io/igalia/wkdev-sdk:2.55-v5-94a7493 -e CCACHE_DIR=$HOME/perf-scratch/ccache-default --
  Tools/Scripts/build-webkit --jsc-only --release`; it writes `logs/<label>.log` (wall time, peak memory, load), and
  `python3 nlog.py WebKitBuild/JSCOnly/Release/.ninja_log` gives the first JavaScriptCore compile and the longest
  steps. `~/perf-scratch` is 8.4 GB and is left there.

## A Mac's build speed, debug info and named tests, 2026-11-30

092d47f3 and b3ac0482, measured on tolken at WebKit 8457cc509074, 10 jobs. "Direct" is wk's exact argv typed in a
shell into a `.noindex` directory.

- **pueued ran every build at half speed.** `wk.pueued.plist` had no `ProcessType`, so launchd ran it as a daemon and
  each compile at scheduler priority 20 (a shell's is 31). The same cold `jsc-debug` under two agents, alternated:
  144.3 s and 167.8 s plain, 75.2 s and 74.4 s with `ProcessType=Interactive`. The plist has the key now; tolken's
  running pueued is still the old one until its setup.
- **Debug info in a Mac's `jsc-release`: `-g`,** as upstream's `mac-release` CMake preset passes it
  (`-DCMAKE_<LANG>_FLAGS_RELEASE="-O3 -DNDEBUG -g"`). Cold 234.9 s against 144.4 s without and 177.6 s with
  `-gline-tables-only`; a warm rebuild 28 to 30 s for all three, 503 of 503 hits; no dSYM is made or needed (the
  linker's debug map, 359 OSO entries). lldb: a breakpoint at `ArrayPrototype.cpp:566` resolves, `bt` shows
  arguments and inlined frames; with line tables only there are no arguments, locals or types. samply not tested.
- **`wk test` with tests named** passes `--jsc-stress --mozilla-tests` before `--filter` (Linux and Mac): the
  script's own "only these", so no test program runs. One stress test: 708.6 s to 13.3 s debug, 76.4 s to 10.3 s
  release, exit 0.
- **Where a direct cold debug build's 74 s goes:** start and configure 10 s; WTF, whose Swift module (10.4 s) gates
  JavaScriptCore's derived sources, to 16 s; the two PCHs to 25 s; compiles at 10 jobs to 57 s, `UnifiedSource-dfg-1`
  (21 s) the tail; the link 0.3 s; testb3 and testwasmdebugger to 64 s. Warm, 29 s: configure 10 s, the Swift module
  9.6 s, the PCHs 5.5 s (upstream's launcher keeps them from ccache on purpose), offlineasm 6 s.
- The graph fix, alternated, ccache off: 74.4 and 78.5 s against 81.7 and 85.5 s stock (first JavaScriptCore compile
  at 16.9 s against 25.0 s): 7 s, 9%. Jobs 8, 10, 12: 10 is best. `jsc` alone against `jsc-all` (ninja only): cold
  57 to 64 s against 79 to 82 s, warm 15 s against 17 s. PCHs through ccache: warm 25 s against 29 s, cold slower, the
  cache twice the size: not adopted. A ccache shared by two checkouts: 0 of 503 hits.
- Spotlight: after `wk new` it crawled the checkout's 477,934 files for 55 minutes at 1 to 5 cores;
  `.metadata_never_index` in a subdirectory does nothing, a `.noindex` suffix works; no measurable effect on a
  direct build's wall time (74 to 82 s with mds at 100% against 79 to 86 s at 1%): the "Spotlight load" recorded
  earlier was mostly the priority.
- Through `./wk build` on tolken today (priority 20): `jsc-debug` 173.6 s cold, 49.7 s warm; `jsc-release` with `-g`
  370.5 s cold, 38.1 s warm. Expected after the setup: 74 to 79 s and 29 to 30 s; 235 s and 29 s.
- For upstream: the WTF Swift module on JavaScriptCore's critical path (10 s cold and warm); the PCHs kept out of
  ccache; `build-jsc --cmake` builds `jsc-all` with no flag for less.

## JSC built by hand on ante, 2026-11-30

ante (6-core i5-8500, 15.8 GB, 12 GB swap), in the SDK's v6 image by `podman run --rm --userns=keep-id -v
~/perf-scratch:~/perf-scratch -w ~/perf-scratch/WebKit -e CCACHE_DIR=~/perf-scratch/ccache-A`, WebKit d4ceb05a7e,
upstream's line and nothing of wk's: `Tools/Scripts/build-webkit --jsc-only --release`. The script chose 8 jobs.
The person's own Claude settings denied `build-webkit` to agents until their settings file went away that evening
(a link into the previous tree, whose target was gone); the builds ran after that.

- Cold: 712 s. Peak memory 9.2 GB, no swap, mean CPU busy 97%, peak load 8.5: the desktop was never short of
  memory, and no `podman run` option beyond the line above was needed to build.
- A clean rebuild on a warm ccache: 518 s, although 383 of 383 cacheable calls hit: only 383 of 777 calls were
  cacheable at all (394 uncacheable). On moose wk's line had 777 of 777 cacheable: what wk adds
  (`CCACHE_SLOPPINESS=pch_defines,time_macros,...`, `--use-ccache`) is what lets the precompiled-header compiles be
  cached. Upstream's plain line in the image caches half.
- No-op: 1.6 s.
- 5054 ninja steps over 502 s; the first JavaScriptCore compile at 34 s; the LLInt chain done by 26 s, so the graph
  fix has little to give on 6 cores, where every core is busy throughout (8.0 jobs running in every 30 s but the
  last). The tail is `UnifiedSource-runtime-31.cpp`, 260 s (`LiteralParser.cpp`, as on moose), then `testb3`.
- `jsc -e` from the script exited 127 (the script's quoting or the library path): not yet run by hand.
- Not done: the Igalia store read-only on ante, the injected file, debug, removing the v5 image
  (`podman rmi ghcr.io/igalia/wkdev-sdk:2.55-v5-94a7493`). `~/perf-scratch` is left with the build and the logs.

## The Igalia bots' ccache store, measured on buildbox4, 2026-11-30

buildbox4 (x86_64), in a wk workspace's container (the v6 image, under wk.slice), WebKit fe0ee9d0326b, each run from
an empty local cache, the store read-only (`remote_storage = http://wk-ccache-bazel.igalia.com:25689|layout=bazel|
connect-timeout=500|read-only=true`, without the SDK script's `reshare = true`; ccache's log: `Not putting in http
storage since it is read-only`; remote writes 0 in every run). From Igalia's network no knock is needed. Raw logs:
`alce:~/wk-op-logs/cache-bb4/`. `wk machine setup buildbox4` pulled v6 and removed v5; `wk doctor` there all ok.

- The store holds the bots' WPE (and presumably GTK) port builds and nothing for JSCOnly: no bot builds JSCOnly on
  Linux. `build-webkit --jsc-only --release`: 0 remote hits, 422 s against 435 s with no remote; `wk build
  jsc-release` the same, 0 hits.
- The EWS line `build-webkit --release --wpe`, JavaScriptCore's target, 20 jobs: 561 of 561 remote hits, 129.7 s
  against 689.9 s with no remote.
- Added to that line one at a time: free (still 561 hits): `CC=clang CXX=clang++`, wk's COMMON arguments, the
  injected file (560), `CCACHE_SLOPPINESS`, `-DENABLE_WPE_PLATFORM=ON`. Losing every hit: `WEBKIT_OUTPUTDIR` outside
  the checkout, wk's release flags (RelWithDebInfo, `-O3 -g`, split DWARF), `CCACHE_NOHASHDIR=true`.
  `--no-fatal-warnings` loses nearly all of JavaScriptCore (3 of 55).
- Upstream's own JSCOnly line caches only 383 of 777 calls ("Could not use precompiled header": ccache's sloppiness
  is empty); wk's `CCACHE_SLOPPINESS` makes it 777 of 777.
- So: nothing to gain for the jsc presets on any machine. For `wpe-release` and `gtk-release` on x86_64 the store
  would pay (690 s to 130 s for JavaScriptCore within WPE) only if wk gave up the build directory under
  `<ws>/build`, debug info in release, `CCACHE_NOHASHDIR` and `--no-fatal-warnings`. moose (aarch64): unknown
  whether ARM64 bots write there.

## A Mac's jsc presets build jsc alone, and the guide's 50 s accounted for, 2026-11-30

68584d44, on tolken, direct (wk's argv in a shell), `.noindex` directories, 60 s of rest before a cold run.

- The guide's 48 to 52 s and 14 to 16 s are `cmake --build` alone; wk's 74 to 79 s and 29 to 30 s included the 10.6 s
  configure. The guide's recipe today (WebKit 8457cc509074): configure 10.6 to 11.7 s, cold build 54 to 56 s, warm 17 s;
  at the guide's commit 5b65d918e3c7: 49 to 50 s and 13.6 s: it reproduces exactly.
- The rest of the gap: the target, `jsc-all` (741 steps) against `jsc` (648): 12 to 13 s cold, 1 s warm. Nothing
  from the preset against `build-jsc --cmake` (the caches differ only in `CMAKE_EXPORT_COMPILE_COMMANDS`), the
  configure (10.6 s both), the ninja wrapper, or 12 jobs against 10. Since the guide, upstream b739a1b3afa7 gave WTF
  a Swift module (10 s, gating JavaScriptCore: its first compile at 18 to 19 s against 12.9 s): 5.5 s cold, 3.5 s warm.
- wk on a Mac now runs, for a jsc preset: `cmake -B <ws>/build/cmake-mac/<cfg> --preset mac-dev-debug|mac-dev-release
  -DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=<the injected file>` when the directory has no `build.ninja`, then `cmake --build
  <dir> --target jsc -j<n>`: `build-jsc --cmake` builds `jsc-all` and has no flag for less. Release's `-g` is
  upstream's `mac-dev-release` preset's own. `wk test` with tests named needs `jsc` alone; with none named it lets
  run-javascriptcore-tests build what it lacks (`--cmake --makeargs=-j<n>`, no `--no-build`).
- Direct, configure and build, 10 jobs: `jsc-debug` cold 66 s (was 77 s), warm 27 s, 431 of 431 hits; `jsc-release`
  cold 172 s (was 212 s), warm 27 s; a build with nothing to do 0.3 s. Through `./wk` under tolken's old pueued
  (priority 20): debug 145 s, release 352 s; `wk run` prints 42; a named test exits 0 in 15 s; an unnamed `wk test`
  built the 94 further steps and ran testmasm.


## wk typed on ante runs on the servers, and ante is the way through, 2026-11-30

At the person's word: which server holds a workspace is the controller's to say, never a setting of the machine typed
on; and ante holds no workspace but works with wk out of the way. 425319e9 and b5166f71, then the commit that adds
this section; `./wk selftest` 842 tests OK on ante and on alce (there with the live Ansible tests).

- Typed on ante. `wk status`: exit 1, `wk status runs on a Linux server or a Mac server (buildbox4, moose, tolken),
  and this is ante, a workstation: `--on <machine>` types it there`. `wk status --on moose` and `--on buildbox4`:
  `no tasks`, exit 0. `wk new on-moose --on moose` 25 s and `wk new on-buildbox4 --on buildbox4` 20 s; `wk ls` names
  both with their servers. With no `--on`, the controller says who holds the workspace: `wk status on-moose`,
  `wk enter on-moose -- git log -1` (git-webkit set up by that first shell), `wk doctor on-moose` (three rows ok),
  the same for `on-buildbox4`. `wk build on-moose jsc-debug --detach` queued 76 jobs; `wk status on-moose` exit 2
  while it built, `--log` its output, `wk build on-moose --kill`, then `wk status on-moose` exit 1 (`killed`);
  `--json` and a pipe (`wk ls --on moose | cat`) print plainly.
- A bare `wk status` on ante (added after the person found it still refused): typed on each server the controller
  says holds a workspace: `no tasks on buildbox4`, then `killed   on-moose:build:jsc-debug`, exit 1.
- Zed: `wk zed on-moose` and `wk zed on-buildbox4` each opened a window; `zed-remote-server-stable-1.30.2` ran on
  moose and on buildbox4 (through the gateway) within 45 s.
- `wk machine check moose --from ante`, typed on alce at b5166f71: exit 0, `ok=24 changed=9 failed=0 skipped=1`
  (pi's answer), with the step "A workspace's command typed on the workstation runs on this server".
- `wk machine setup alce`: `ok=24 changed=2` (the API's unit and its restart). `wk machine setup ante`: `ok=43
  changed=4`: the packages, `secrets/`, `env.sh`, and Zed's `keymap.json`, which Zed had rewritten on ante at 19:13
  that evening (its own `keymap.json.012e3d16.bak` beside it is byte-equal to the role's file); the setup put the
  role's back. For the person: once Zed has rewritten it again, `wk machine save ante` on alce.
- ante's logins at rest: `~/wk/secrets` 0700, `env.sh` 0600, exporting `GITHUB_COM_USERNAME`, `GITHUB_COM_TOKEN`,
  `GH_TOKEN` and `BUGS_WEBKIT_ORG_USERNAME` (the controller holds no Bugzilla password). A new interactive shell
  holds them; `git credential fill` for github.com answers with the user and the token; `git push --dry-run origin
  rewrite` in `~/wk/tools` authenticated (`Everything up-to-date`), where before the setup the same push failed
  `could not read Username`. Not run: `git-webkit pr`.
- JavaScriptCore by hand on ante, outside any container, in a shallow clone at d658728192 (ccache empty before each):
  - Debian's GCC 14.2 (the script warns `clang and clang++ not found in PATH`): failed after 148 s,
    `wtf/simde/arm/neon.h:26997: 'uint8_t Multiply(uint8_t, uint8_t)' defined but not used [-Werror=unused-function]`.
  - Debian's clang 19.1.7 and lld: failed after 39 s, `wtf/StdLibExtras.h:580: 'noescape' attribute only applies to
    pointer arguments [-Werror,-Wignored-attributes]`. WebKit's CMake accepts clang 19; the SDK has 21.
  - clang 19 with upstream's `--no-fatal-warnings`: `Tools/Scripts/build-webkit --jsc-only --release
    --no-fatal-warnings` exit 0 in 591 s, the linker LLD; `WebKitBuild/JSCOnly/Release/bin/jsc -e 'print(1+1)'`
    prints 2. clang and lld were installed by hand for this and are now in the role's packages.
- At the commit that adds this section, `wk machine setup ante` twice: `ok=43 changed=0` both times (clang and lld
  were there already). That commit was pushed from ante itself, in an interactive shell, with the token at rest.
- Left on the machines: workspaces `on-moose` and `on-buildbox4`, open in the person's Zed (`wk rm on-moose`, `wk rm
  on-buildbox4` on ante); ante's podman, its two SDK images and their copies (PLAN.md, B7, has the lines).
- Not changed: ante's `claude`, which still answers through the injector and so needs alce. A copy of the claude.ai
  login cannot be shared with the injector (a refresh by one holder ends the other's); a sign-in of the person's own
  on ante would be independent, and the setup removes such a login today.

## Where the bytes are slow: ante's Ethernet link and alce's upload, not the tailnet, 2026-11-30

Measured at about 21:30 to 21:50 local, after the person doubted the tailnet's routing. Nothing was changed.

- The tailnet uses UDP and a direct path on every pair: ante to moose `direct 192.168.1.40:41641` (the LAN), ante to
  alce `direct 24.138.143.49:41641`, alce to moose and to ante `direct 79.153.206.205:<port>`; `tailscale netcheck`
  on ante and moose: `UDP: true`, `MappingVariesByDestIP: false`; no DERP relay on any path. Tailscale 1.104.7.
- Raw TCP from moose to ante, 400 MB: 11.08 MB/s to moose's LAN address, 10.55 MB/s to its tailnet address: the
  tailnet costs 5%. Through ssh: 10.4 MB/s.
- **ante's Ethernet is at 100 Mb/s.** `/sys/class/net/eno1/speed` 100, full duplex. Its kernel log: up at `1000 Mbps
  Full Duplex` from boot; then, 3.6 h before this was read (about 18:10 local), the link went down and came up five
  times in a minute: `100 Mbps Half Duplex`, `100 Mbps Full Duplex`, `1000 Mbps Half Duplex`, and last `100 Mbps
  Full Duplex`, where it has stayed. No RX or TX errors counted. A link that drops from 1000 to 100 has lost one of
  the cable's four pairs (the cable, its seating, or the switch's port): for the person to reseat or replace. Until
  then everything ante sends or receives is under 12 MB/s: a CDN download 11.3 MB/s, upload 11.0 MB/s.
- Each machine's own internet, against a CDN outside the tailnet (90 MB down, 60 MB up): ante 11.3 and 11.0 MB/s
  (its link); moose, on WiFi alone (`wlo1`, -62 dBm; its three Ethernet ports have no carrier), 38.0 and 33.3 MB/s;
  alce 93.5 MB/s down and **2.1 MB/s up**.
- So alce to ante over the tailnet is 1.97 MB/s (alce's upload), and ante to alce 7.05 MB/s. Whatever an agent's
  session downloads goes through the injector on alce (`HTTPS_PROXY`), so it arrives at alce's upload speed: a
  shallow clone of WebKit from GitHub on ante was 7.3 MB/s without the proxy and 1.3 MB/s with it. The earlier
  record here of "GitHub at 1 to 2 MB/s on ante" was that proxy, in the agent's own shell; a person's shell has none.
- For the plan: an agent session's large downloads (a `git fetch`, a toolchain) through alce's 17 Mb/s upload; and
  moose's link is WiFi.

## wk new with four remotes, fetched and quick; status by name; the bare wk status, 2026-11-30

f56b6491 and 44be8ecf (the mirror never follows a remote's HEAD), set up on alce, moose and buildbox4.

- Setups, which now run `wk sync` each time: moose 487 s and buildbox4 476 s, both exit 0 with `changed=1` (wk's
  checkout); the time is the first fetch of wpe, fork and forkwpe into each mirror. moose's mirror then: `main`, and
  247, 136 and 229 branches under `refs/remotes/wpe`, `fork` and `forkwpe`; 14 GB (13 GB before).
- `wk new four --on moose`, typed on ante: 12.4 s, the mirror's fetch from GitHub included. `wk new four --on
  buildbox4`: 17.5 s. In each checkout: `origin`, `wpe`, `fork` and `forkwpe` at their GitHub URLs; 248, 137 and
  230 refs under the last three (the mirror's, and the `HEAD` git-webkit's own setup adds at the first `wk enter`);
  `origin/main` the commit GitHub's main had that minute; and `git fetch --all --prune` straight after took 2.5 s
  and 2.8 s with nothing to download. The checkout is a repository of its own (hard links, no `alternates`).
- `wk status` typed bare on alce and on ante: each server that holds a workspace in turn, `no tasks on buildbox4`
  and `on-moose:build:jsc-debug       killed   2h20m ago`, exit 1: the name first, then the state.
- alce's tests at 44be8ecf: 845, OK, the live Ansible ones among them. At f56b6491 one failed there and not on
  ante: git 2.48 and newer add `refs/remotes/<name>/HEAD` at a fetch, which 2.47 does not; the mirror's remotes now
  say `followRemoteHEAD = never`.
- Not yet: `wk machine check` with `wk new`'s new steps; a mirror's first fetch on a new server from the seed
  rather than GitHub (not asked for; a workstation's checkout alone is seeded).

## C13, C6 and C14, 2026-11-30

Code alone, by an agent in a worktree; `./wk selftest` on ante: 823 tests, OK. Not yet run on a real server.

- C13 (aeb19430 there): a `wk new` in flight is found by a lock. `Machine.lock(path)` takes `flock` on
  `<ws>/.making` for as long as `lifecycle.make` runs and `locked(path)` reads it; `pgrep`, its barrier and the
  tests' `pgrep` scripts are gone. A real-process test: a second process holds the lock, this one is refused, and
  after SIGKILL of the holder the lock is free. Two things follow: a `wk new` that fails after taking the lock
  leaves `ws/<name>/.making`, so the name lists as `broken` until `wk new` again or `wk gc`; and a ready workspace
  keeps an empty `.making`. `wk rm --force` of a workspace being made still removes it under the running `wk new`,
  as before.
- C6: the 26 tests that only read a file for a string are removed. With them went the only automated statement of:
  the controller's units carrying no `Slice=`, Xcode's refused-root rescue failing last, the phrases of an agent's
  CLAUDE.md, the controller role importing the agents role's Claude tasks, and the injector unit's arguments.
- C14: DESIGN.md's ten sentences that were not true are changed (forwarding as `dispatch.there` does it, the
  installed packages equal to `wk_install_packages`, which tools the tests run for real).
- Found and left: `unzip` in `wk_install_packages` is used by nothing; DESIGN.md's `wk machine check` paragraph
  omits steps the playbook has.

## ante's own checkout, from moose's mirror, 2026-11-30

`wk machine setup ante`, typed on alce at 781d296c: exit 0 in 1602 s, most of it `Copy the seed's mirror` (moose's
14 GB through ssh and tar, at the 11 MB/s of ante's 100 Mb/s link; a git clone of that mirror over ssh had spent
90 s enumerating objects and sent nothing).

- `~/src/WebKit` on ante: `origin`, `wpe`, `fork` and `forkwpe` at their GitHub URLs with 247, 136 and 229 refs
  under the last three; no `alternates`; `main` three commits behind `origin/main`, which the setup's own `git
  fetch --all` had moved after the clone (`git pull` there). The copy under `~/wk/git` is gone.
- In that checkout, after `git pull`: `Tools/Scripts/build-webkit --jsc-only --release --no-fatal-warnings` exit 0
  in 602 s on an empty ccache, and `WebKitBuild/JSCOnly/Release/bin/jsc -e 'print(6*7)'` prints 42.
- A second setup, at a21d3de7 and later: `ok=45 changed=0` in 189 s; the checkout and its build untouched,
  `origin/main` moved on by the setup's fetch. alce's tests there: 823, OK, the live ones among them.

## A Claude session's shell commands leave the proxy, 2026-11-30

b-series commit "A Claude session's shell commands reach the network themselves", set up on ante alone so far.

- Claude Code 2.1.308 sources the file `CLAUDE_ENV_FILE` names before each shell command: started with one holding
  `unset HTTPS_PROXY https_proxy` and an exported marker, its Bash tool printed `proxy=[none] read=[yes]`.
- `wk machine setup ante`: `changed=2` (the file `~/wk/claude-env.sh`, the launcher, which now names it). A new
  session by the launcher, asked to run one command: `proxy=[none]`, and 90 MB from a CDN at 11.1 MB/s, ante's
  link; through the proxy the same shell had 1.3 MB/s. Claude Code itself still answers through the injector.
- alce's tests: OK, the live ones among them (the launcher's environment, and the file sourced in a real shell).
- Not yet: moose, buildbox4 and tolken, which get the file and `wk ai claude`'s new start line at their next setup
  (held back while agents measure builds on moose and buildbox4); a session on buildbox4, whose proxy is the relay.

## A Mac's build tools and Spotlight, in code, 2026-11-30

By an agent in a worktree, then two corrections; `./wk selftest` 829 tests, OK. Nothing was run on a Mac.

- B1a: the Mac's join line is `brew install tailscale cmake ninja ccache`; the `xcode` role first asks `cmake`,
  `ninja` and `ccache` for their versions and refuses the Mac naming `brew install cmake ninja ccache`; `wk doctor`
  on a Mac has a row for each. The role asks under the login's `PATH` with `/opt/homebrew/bin` and `/usr/local/bin`
  after it, where a build looks: a fresh Mac's login `PATH` has no Homebrew until the wk role, which runs later,
  links the profile.
- M0: among the `xcode` role's root steps, `/usr/bin/mdutil -a -i off` when `mdutil -a -s` says `Indexing enabled`
  of a volume; `wk doctor`'s `spotlight` row. tolken's own `mdutil -a -s` today (read, nothing changed): `/`,
  `/System/Volumes/Data` and `/System/Volumes/Preboot` `Indexing enabled.`, three other volumes `Indexing
  disabled.` or `Indexing and searching disabled.`; the row's test reads those words. tolken today has no `cmake`,
  `ninja`, `ccache` or `brew` on the `PATH` of an ssh command.
- Unproven until the fresh tolken (M2, M3): that `mdutil -a -i off` leaves every volume reporting disabled (else a
  setup reports a change each run), the assert on a real Mac, and the timings M0 names.
- Found and left: the `xcode` role's rescue calls any failed root step a refused sudo and lists steps that already
  ran; the pueue row's remedy lacks ", typed on <controller>".

## buildbox4's tunnel down and back, wk's share under a gtk-release build, and the upstream tools by hand, 2026-11-30

S3, S4, F1, F2, F3 and F6 on buildbox4, 22:04 to 23:22 local (21:04 to 22:22 UTC), driven from ante. buildbox4 ran wk
at d42ef3b6 (`wk doctor`; the two commits after it change STATUS.md alone). 28ad2b81 adds the check's four steps;
`./wk selftest` on ante: 847 tests, OK. Before anything: `uptime` there 1.00, 1.51, 1.21, so no other user's work was
running; `wk.slice` `MemoryMax=103079215104` (96 GiB), `limits` `memory_mb 98304`, `cores 64`.

- Workspaces, typed on ante: `wk new f1 --on buildbox4` 22 s and `wk new s3 --on buildbox4` 19 s, both exit 0.
  `wk build f1 jsc-release --detach`: `62 jobs at 1536 MB each`, 22:05:12 to 22:12:44 (452 s), `done`; `wk status f1
  --wait` exit 0. A minute into it the load was 23.52 with 60 `clang++` running.
- **S3, the tunnel down and back.** In f1, whose container was up (`wk-f1`, id 3f4605592595, started 22:05:08), while
  s3's gtk-release build ran.
  - Before: `wk ai claude f1 -- -p hi` on buildbox4: exit 0 in 8.1 s, `Hi! What are we working on in this WebKit
    checkout today?`.
  - 21:26:21 UTC, on alce: `systemctl --user stop wk-tunnel-buildbox4` exit 0; `is-active` says `inactive`, exit 3.
    On buildbox4 both socket files were still in `run/` (dated 12:22), as recorded before.
  - `wk ai claude f1 -- -p hi` on buildbox4: exit 4 in 0.5 s: `error: the injector does not answer through the
    controller's tunnel: nothing answers at /home/igalia/jmichaud/wk/run/injector.sock (ConnectionRefusedError:
    [Errno 111] Connection refused), so claude would not reach claude.ai`, then `on alce, `systemctl --user status
    wk-tunnel-buildbox4` says why the tunnel is down; `wk machine setup buildbox4` there starts it again`, then
    `--force crosses this`.
  - 21:26:23 UTC, on alce: `systemctl --user start wk-tunnel-buildbox4` exit 0; `is-active` says `active`, exit 0;
    `ActiveEnterTimestamp` 21:26:28, `NRestarts=0`. Down for 7 s. Both sockets on buildbox4 new, dated 22:26.
  - The same command on buildbox4: exit 0 in 7.3 s, `Hi Justin. What are we working on in this workspace?`. No new
    container: `wk-f1` the same id and start time, and `podman ps` the same three (`wk-on-buildbox4`, `wk-f1`,
    `wk-s3`). The build in s3 went on through it (19 compilers in the samples at 22:26:29 and 22:26:59).
  - After: `wk doctor --on buildbox4` exit 0, 21 rows `ok`, among them `api  alce answers: 5 workspace names` and
    `injector  it holds the claude.ai login`; `wk doctor` on alce: `ok  tunnel  wk-tunnel-buildbox4: active`. At the
    end of the session the unit was `active` still.
  - Seen and not looked into: each `wk ai claude ... -p hi` printed, before its answer,
    `[claude-code:unrecognized_model] {"model":"claude-fable-5-2","query_source":"sdk"}`.
- **S4, wk's share holds.** `wk build s3 gtk-release --detach`: `20 jobs at 4608 MB each`. 22:13:00 to 23:19:45
  (4005 s); pueue `Success`, `wk status s3 --wait` exit 0, upstream's `WebKit is now built (1h:06m:35s)` and `ccache:
  0/5584 hits (0.0%)` (wk passes `--use-ccache` to the jsc presets alone); `MiniBrowser`, `WebKitWebProcess` and the
  rest in `build/GTK/Release/bin`, the build directory 7.7 GB. Sampled on buildbox4 every 30 s, 134 samples:
  - Memory: the highest `MemoryCurrent` sampled 44725420032 (41.7 GiB, 43% of `MemoryMax`) at 22:36:32; the slice's
    own `MemoryPeak` after the build 46597136384 (43.4 GiB, 45%). It was 34964500480 (32.6 GiB) before, from f1's
    `jsc-release` at 62 jobs. The slice's `memory.events` after: `max 0`, `oom 0`, `oom_kill 0`; `memory.swap.max` 0.
  - Load: the 1-minute figure at most 23.30, the 5-minute 21.33, the 15-minute 20.74, on 128 cores of which wk may
    have 64. `wk.slice`'s own CPU time (`CPUUsageNSec`): 19.9 cores on average over the build, 19.4 to 20.6 in every
    30 s from 22:31 on; one interval at 35.4 (22:28:30), when the check's test step ran in f1 beside the build.
  - The build's jobs: 20 compilers (`clang`, `clang++`) in 91 of 131 samples, 19 in 29, never more than 20; one
    `ninja -j20`.
  - The first 17 minutes of the build also held what is below, typed in f1. No other user had work running to measure
    against (load 1.0 before): "unaffected" here is wk staying at 20 of the machine's 128 cores and under half its
    memory share, and nothing killed.
- **F1, upstream's script by hand against wk's build.** In f1: `wk enter f1 -- sh -c 'WEBKIT_OUTPUTDIR="$PWD/../build/
  JSCOnly/Release" exec Tools/Scripts/run-javascriptcore-tests --jsc-only --release --no-build
  --filter=stress/array-push.js'`: exit 0 in 82 s. It ran the test programs first (`testmasm`, `testair`, `testb3`,
  `testdfg`, `testapi` three times, `testwasmdebugger`, each `completed with rc=0`), then 17 variants of the test:
  `Results for JSC stress tests: 0 failures found ... OK.` and `Results for JSC test binaries: 0 failures found. OK.`
- **F3:** `wk enter f1 -- Tools/Scripts/git-webkit --help`: exit 0 in 2 s, `usage: git-webkit [-h] [--verbose] ...`,
  100 lines.
- **F6:** `~/wk/cache/pueue-4.0.5/pueue --config ~/wk/pueue/pueue.yml status`: exit 0, the `build` group and its
  tasks; `podman exec wk-f1 true`: exit 0.
- The four as steps of `ansible/check.yml` (28ad2b81), after "Run a JSC stress test": "By hand, upstream's script runs
  the stress test against wk's build", "By hand, git-webkit prints its help", "By hand, pueue answers under wk's
  config" (the version is the inventory's `wk_pueue_version`) and "By hand, podman runs a command in the workspace's
  container" (Linux alone). Each step's own line, typed on buildbox4 from ante as `--from ante` types it (`ssh -o
  BatchMode=yes buildbox4 '/usr/bin/zsh -lc ...'`, the words quoted): exit 0 in 79 s, 3 s, 1 s and 1 s.
- **F2, the build line by hand,** on buildbox4 alone. The line `wk build f1 jsc-release` queued, read from `pueue
  status` (after the task's guard, from `env` on) and typed as `wk enter f1 -- <the line>`:
  `env CC=clang CXX=clang++ WEBKIT_OUTPUTDIR=/home/igalia/jmichaud/wk/ws/f1/build/JSCOnly/Release
  CCACHE_DIR=/home/igalia/jmichaud/wk/ws/f1/build/ccache
  CCACHE_SLOPPINESS=pch_defines,time_macros,include_file_mtime,include_file_ctime CCACHE_NOHASHDIR=true
  NUMBER_OF_PROCESSORS=62 WEBKIT_NINJA_LINK_MAX=1 Tools/Scripts/build-webkit --no-fatal-warnings --use-ccache
  --jsc-only --release '--cmakeargs=-DDEVELOPER_MODE=ON -DUSE_VULKAN=OFF -DENABLE_THUNDER=OFF
  -DCMAKE_Swift_NUM_THREADS=1 -DCMAKE_BUILD_TYPE=RelWithDebInfo -DCMAKE_C_FLAGS_RELWITHDEBINFO="-O3 -g -DNDEBUG"
  -DCMAKE_CXX_FLAGS_RELWITHDEBINFO="-O3 -g -DNDEBUG" -DDEBUG_FISSION=ON
  -DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=/home/igalia/jmichaud/wk/tools/lib/wk/webkit/webkit-fast-build.cmake'
  --makeargs=-j62`: exit 0 in 4 s, `ninja: no work to do.`, `WebKit is now built (00m:01s).`
- Found while doing it:
  - PLAN.md's F2 says the line is in `wk status <ws> --log`'s first lines: `--log` prints the log's last 100 lines.
    The line is in `pueue status` and at the head of `pueue log <id>`.
  - PLAN.md's F1 names a Mac's products as `<ws>/build/Release`. With `WEBKIT_OUTPUTDIR` set upstream's scripts take
    it whole as the product directory (`webkitdirs.pm`, `usesPerConfigurationBuildDirectory`), and wk's own lines give
    them `build/Release/Release` for `mac-release` and `build/cmake-mac/Release` for a Mac's `jsc-release`, which has
    no test programs. The step uses `Release/Release` with `--release`: the whole port's products, which the check
    builds on a Mac. That choice has run nowhere.
  - F1's line as the item gives it runs every test program before the one test: 80 s on buildbox4's release build
    (`wk test` with a test named passes `--jsc-stress --mozilla-tests` to skip them; DESIGN.md records 708 s against
    13 s on tolken's debug build). On a Mac's Xcode release build the step's time is unknown.
- Not done:
  - `ansible-playbook --syntax-check ansible/check.yml` and a real `wk machine check` with the four steps: ante has no
    Ansible. The file was parsed as YAML alone, and the test that asks a real Ansible skips on ante.
  - The Mac variant of F1's step, and F3 and F6's pueue step on a Mac: tolken is out of reach.
  - F2 on moose and on tolken: moose was timing builds for another session, tolken out of reach. F2 was typed as
    `wk enter f1 -- <the line>`, not at the prompt of an entered shell.
  - F4 and F5: not asked for here.
- Left on the machines: nothing of this. `wk rm f1 --yes` and `wk rm s3 --yes` exit 0; on buildbox4 `wk status` says
  `no tasks`, `wk gc` `nothing to reclaim`, `ws/` holds `on-buildbox4` alone, `wk.slice` back at 1.6 GB, and the
  sampler and its files are removed from the login's home.

## Ansible's command module expanded variables before running a command, 2026-12-01

Found when `wk machine check buildbox4 --from ante` first ran with the by-hand steps (exit 2 after 731 s, every
earlier step passed): upstream's script failed `Failed to switch directory to
'/home/jmichaud/../build/JSCOnly/Release/bin'`, ante's home, though the same line typed by hand on ante passes.

- Cause, measured on alce (ansible-core 2.20.1): `ansible.builtin.command` replaces each `$NAME` its own environment
  holds in the words of `argv` before it runs them (`expand_argument_vars`, on by default). A task `env PATH=/marker
  sh -c 'echo $PATH'` printed the module's own `PATH`; with the option off, `/marker`.
- What it had been doing to every setup: `Read the PATH of a login shell` asked the login shell to print `"$PATH"`,
  and the shell was handed Ansible's own non-login `PATH` to print. Read through Ansible from alce: on ante
  `/home/jmichaud/wk/bin:/usr/local/bin:/usr/bin:/bin:/usr/local/games:/usr/games` where a login shell has
  `~/.local/bin` second; on buildbox4 the same lack, and `/usr/local/games`. Every role has run under that. On a Mac
  it would lack Homebrew's bin; tolken was not read (it did not answer that run).
- Fixed: every play of `site.yml`, `check.yml`, `save.yml`, `login.yml` and `install.yml` sets the module's default
  to off. A live test runs `site.yml` itself (check mode, no role's tag) with a home whose profiles add a directory
  and reads it first in the PATH the task registered: OK on alce (830 tests there, OK; all five syntax checks pass).
- Setups after it: alce `changed=2` (its units' commit), ante `changed=0`, buildbox4 `changed=1` (wk's checkout),
  each exit 0. `wk machine check buildbox4 --from ante`: exit 0 in 910 s, `ok=28 changed=9 failed=0 skipped=1` (pi),
  the four by-hand steps among them, and `wk new` with its lock and the four remotes.
- Not yet: moose (a build deep dive runs there), tolken.

## moose's builds, the deep dive (B8), 2026-11-30

4f0272cf in an agent's worktree, cc805459 on `rewrite`. The agent stopped at its usage limit after the measurements and the code; the gtk-debug line below and this section's place here are the main session's. Measured on moose, 20:56 on 2026-11-30 to 01:40 UTC the
next day, nobody else building: 80 Neoverse-N1 cores, 125 GB, governor `ondemand` (1.0 to 3.0 GHz); the v6 SDK
container (clang 21.1.6, cmake 4.2.3, ninja 1.13.2, ccache 4.12.3, lld, Ruby 3.3.8); WebKit e2b43476ec88; moose's wk
at d42ef3b6; 76 jobs at 1536 MB. One workspace, `b8`. Raw outputs: `moose:~/b8-logs/`
(`results.txt` has one line a run: wall time, ninja's span, first JavaScriptCore compile, peak memory, CPU busy,
ccache hits and misses; beside it each run's output, `.ninja_log`, ccache statistics and a sample a second of
memory and CPU; `bx` is the harness, `batch1.sh` to `batch8.sh` the order the runs were made in).

Method. "Harness" is wk's exact environment and `build-webkit` line typed through `podman exec` into the
workspace's container, with one thing changed, timed around the whole command (configure included). "Cold" removes
the preset's build directory and the workspace's `build/ccache` first; "warm" removes the build directory alone.
"Through wk" is `wk build`. Variants were alternated. A cold `jsc-debug` repeats within 1 s (189.1, 189.9, 189.1,
188.6, 191.0 s), a cold `jsc-release` within 2 s.

### Before and after

| seconds | cold | clean rebuild, warm ccache | nothing to do | nothing to do, after a build at another job count | one edit (`runtime/JSObject.cpp`) |
| --- | --- | --- | --- | --- | --- |
| jsc-debug before, harness | 188.6 to 191.0 (five runs) | 58.1, 779 of 779 hits | 2.2 | 20.5 | 21.2, 20.7 |
| jsc-debug after, harness | 158.5, 159.8 | 55.7, 55.4, 541 of 541 hits | 2.1 | 2.2 | 19.3 |
| jsc-release before, harness | 391.9, 394.1 | 55.5, 779 of 779 | 2.2 | not run | 42.6, 43.3 |
| jsc-release after, harness | 329.8, 331.5, 329.1 | 53.6, 541 of 541 | 2.2 | not run | 41.4, 41.4 |
| jsc-debug before, through moose's `wk build` | 191.3 | 61 (recorded earlier the same day) | 4.1 (the same) | | |
| jsc-debug after, through `wk build` of this tree | 163.6 | 57.5 | 3.6 | | |
| jsc-release after, through `wk build` of this tree | 332.4 | 55.0 | 4.1 | | |

- "After" is the four changes of 4f0272cf together. Through wk it was run from a copy of this tree at
  `moose:~/b8-logs/tools-b8` (moose's own wk was not changed): configure prints both `wk-fast-build` lines; `wk run
  b8 -- -e "print(6*7)"` prints 42 on both presets; `wk test b8 -- stress/array-push-contiguous.js` exits 0 in 23.5 s
  ("0 failures found"); `wk test b8` with no test named ran `cmake --build ... --target jsc-all -j76` (51 steps in
  release), then the script ran testdfg and testapi (`rc=0`), and the task was killed there with `pueue kill`: the
  whole suite was not run to its end.
- Peak memory of a cold build, the whole machine's rise: 24 to 29 GB debug, 31 to 32 GB release, before and after.
  Mean CPU busy: 54 to 56% before, 44% after (debug); 41% and 34% (release).
- `gtk-debug`, once, cold, through `wk build` of this tree, 25 jobs at 4608 MB: pueue's `Success` after 52 min 36 s (00:38:54 to 01:31:30 UTC); the machine's used memory went from 4.4 GB to 45.8 GB at its peak (a sample every few seconds, `gtk-debug.mem`). Not timed before the change.

### What was adopted, each measured alone

- **`CCACHE_DEPEND=true`** (PLAN.md B3a). Cold `jsc-debug` 189.1, 189.9, 189.1 s without; 175.5, 175.3, 175.5 s
  with `CCACHE_DEPEND` and `CCACHE_PCH_EXTSUM`; 175.3 s with `CCACHE_DEPEND` alone, so `CCACHE_PCH_EXTSUM` does
  nothing here and is not set. 14 s, 7%. A clean rebuild after it: 58.0 s, 779 of 779 hits. It is what upstream's
  launcher sets on a Mac (`Source/cmake/WebKitCCache.cmake`: "so a cache miss is cheap"). Its cost: an edit that
  changes only a comment was a hit by the preprocessor's output before (5.5 s) and is a compile now (20.2 s).
- **`jsc` alone: `--makeargs=jsc`.** `build-webkit --jsc-only` builds everything: `jsc`, the seven test programs
  (`jsc-all` is upstream's target for those and `jsc`, what `build-jsc` builds), TestWTF, TestJavaScriptCore,
  MallocBench. Cold `jsc-debug`, with the other changes in: everything 174.4 s (779 compiles), `jsc-all` 169.4,
  167.0, 166.1, 167.7 s (585), `jsc` 158.5, 159.8 s (541). Alone on the old line: 171.3, 171.6 s against 189 s.
  Cold `jsc-release`: `jsc-all` 348.8 s, `jsc` 329.1 to 331.5 s. Step-seconds of a cold debug build on the old line: 8,340 to
  8,550 for everything, 6,430 and 6,440 for `jsc`: the rest was 1,900 to 2,100 CPU-seconds, a quarter, and 18 s of
  wall time. What `wk test` needs:
  with tests named, `jsc` and nothing else, as before; with none named, the test programs, so it now runs `cmake
  --build <dir> --target jsc-all -j<n>` first, with the build's ccache settings, then the script with `--no-build`
  as before. Not the script's own build: that is `build-jsc`, whose arguments differ from build-webkit's, and
  build-webkit's scripts remove the CMake cache and configure again when the arguments differ (read in
  `webkitdirs.pm`, not run).
- **The job count in `NUMBER_OF_PROCESSORS` alone**, every Linux preset. `build-webkit` adds `-j<that>` itself
  when the variable is defined, and `shouldRemoveCMakeCache` configures again whenever a dash argument differs from
  the last build's, `--makeargs=-j<n>` among them. A build with nothing to do at 75 jobs after one at 76: 20.5 s
  with `--makeargs=-j<n>` (CMake ran again), 2.2 s without. wk sizes from free memory, and moose is memory-bound at
  76 by a hair, so the count moves. Seen on a full port too: `gtk-debug` through this tree ran `cmake --build
  .../GTK/Debug --config Debug -- -j25`.
- **The included file frees JavaScriptCore's generated sources from WTF's objects** (the 36 s of PLAN.md B6 (2)).
  Their commands are order-only on `Source/WTF/wtf/WTF` and `Source/bmalloc/bmalloc`, the object libraries'
  phony targets, because the target that owns them links those. A custom target that depends on nothing and names
  the same files makes CMake emit the commands with what both targets depend on, which is the header copies alone.
  JavaScriptCore's precompiled headers start at 4.4 s of ninja's run instead of 34 to 38 s. Cold `jsc-release`
  (with the two changes above in both): 351.1, 349.0, 347.4 s without, 329.8, 331.5, 329.1 s with: 19 s, 5%,
  because `UnifiedSource-runtime-31.cpp`, the last compile, starts at 56 s instead of 105 s. Cold `jsc-debug`: 190.7,
  190.3 s against 189 s alone; 174.4 s against 175.4 s with depend mode; 166.1 to 169.4 s against 169.1, 170.3 s
  building `jsc-all`: nothing beyond the noise, since the LLInt chain ends a debug build either way. Not on a Mac:
  the file returns early there, tolken was not to be touched, and nothing is measured.

### Where a cold debug build's time goes now

- 22.6 s before ninja starts (CMake's configure 19.9 s, the scripts the rest), then 136 s of ninja, of which the
  last 18 s run one job.
- The LLInt chain is the critical path from the first second to the last, and it is serial: `LLIntDesiredSettings.h`
  1.1 to 6.7 s, `LLIntSettingsExtractor.cpp.o` to 38.2 s, `LLIntDesiredOffsets.h` to 51.9 s,
  `LLIntOffsetsExtractor.cpp.o` to 99.7 s, `LLIntAssembly.h` to 115.0 s, `LowLevelInterpreter.cpp.o` to 134.3 s, the
  link to 135.7 s. Every other compile is done by 118 s.
- The same six steps alone on an idle machine, no ccache: 2.2, 19.5, 9.5, 26.6, 14.5 and 20.1 s, 92 s; in a build,
  134 to 158 s. The cause is the machine, not the scheduler: one compile (`LLIntOffsetsExtractor.cpp.o`) takes 26.5 s
  alone, 33.4 s when 10 copies run together, 36.1 s at 20, 43.9 s at 40, 49.5 s at 60, 54.2 s at 76, 54.4 s at 80
  (`scale.txt`). Every job runs at half speed when all the cores are busy (user time 92%, system 3%, all cores at
  3.0 GHz), so the serial chain does too.
- Tried on the chain and not adopted: `-g0` on the two extractors (25.8 s against 26.0 s and 19.7 s against 18.2 s
  alone: the time is the front end reading headers); Ruby with YJIT for offlineasm (below).
- A link waited for a job: `bin/LLIntSettingsExtractor` 5.2 s in one run and 7.6 s in another, on the chain. Ninja
  1.13 starts the ready step with the longest chain behind it, and with `WEBKIT_NINJA_LINK_MAX=1` MallocBench's
  link, a leaf, held the one link slot while it queued for a job. Without the variable: 188.7, 188.5 s against 189 s,
  inside the noise, so it stays; with `jsc` alone MallocBench is not built.

### The eight points

1. **The idle cores.** Above. What the included file could do it now does; the chain itself is upstream's.
2. **The release tail.** `UnifiedSource-runtime-31.cpp` alone on an idle machine, `-O3 -g`, no ccache: 179.3 s;
   `runtime/LiteralParser.cpp` by itself 172.7 s; the bundle's other seven files 6.4 s (`literal.txt`). So taking the
   file out of its bundle (`@no-unify` in `Sources.txt`; there is no CMake option) would save nothing: the file is
   the cost. In a build it takes 251 to 263 s and is the only job for the last 100 to 140 s. Nothing from wk's side
   without changing the product, except starting it sooner, which the included file now does.
3. **`jsc` alone.** Adopted, above.
4. **`CCACHE_DEPEND`** adopted, above. **The job count** (PLAN.md B3b), cold `jsc-debug` building `jsc-all` with
   the changes in: 64 jobs 164.3 s (peak 25.2 GB); 76 jobs 169.4, 167.0, 166.1, 167.7 s (28.6 to 29.5 GB); 80 jobs
   167.2, 170.1 s (28.7 to 29.1 GB); 82 jobs, which is Ninja's own default here, 171.4 s (29.6 GB). On the old line,
   80 jobs: 187.9 s against 189 s. No count is better than 76 by more than the noise, and more jobs slow the chain
   as much as they speed the rest. The 1536 MB figure stays: a job's share of the peak is 0.4 GB, but lowering the
   figure buys nothing on moose.
5. **The warm rebuild** is 55 s: 22.6 s before ninja (CMake's configure, which a removed build directory cannot
   skip), then 33 s, of which the three offlineasm commands are 26 s serial and the rest hits. With a build
   directory in place `build-webkit` does not run CMake at all when its arguments and the toolchain variables it
   records (`build-webkit-options.txt`) are as before: 2.2 s. It ran it for a changed `--makeargs`, which is fixed
   above. Ruby: the image's 3.3.8 has no YJIT ("built without YJIT support"). Ruby 3.4.7 built with YJIT in the
   container, under `~/b8-logs/ruby`: the three commands alone take 1.97 + 9.18 + 14.39 = 25.5 s with the image's
   Ruby, 24.9 s with 3.4.7, 22.3 s with 3.4.7 `--yjit`, the outputs identical: 3.3 s, 13%. Not worth a change to the
   image.
6. **The governor: not measured.** It needs root. moose runs `ondemand`, 1.0 to 3.0 GHz. Seen without root: with 76
   compiles running, 77 to 80 cores report 3.0 GHz; with one, its core is among the few at 3.0 GHz. So a cold
   build already runs at full frequency; `performance` could only help the nearly idle tail.
7. **`-g` in release**, cold `jsc-release` with the changes in: `-O3 -g` 329.1 to 331.5 s; `-O3 -gline-tables-only`
   269.6, 270.0 s (60 s, 18% less); `-O3` with no debug information 261.1 s. The build directory 1.2 GB against
   938 MB, the `.dwo` files 347 MB against 93 MB. lldb 21 on the result (`lldb-g.txt`, `lldb-gline.txt`,
   `lldb-gline-fileline.txt`): with `-g`, a breakpoint on `JSC::Interpreter::executeProgram` resolves, the
   backtrace shows inlined frames with their arguments, `image lookup -t JSC::JSArray` prints the class. With line
   tables alone the breakpoint by name does not resolve; one by file and line does, the backtrace has files and
   lines but bare function names (`::executeProgram()`), no arguments, no variables, no types. samply is not on
   moose and was not tried. For the person to decide; nothing changed.
8. **One edit.** A real edit of `runtime/JSObject.cpp`, debug: its unified bundle (`UnifiedSource-runtime-26.cpp`)
   15.6 s, the link of `libJavaScriptCore.so` 1.5 s, `jsc` and the seven test programs 0.7 s, `build-webkit` 2 s:
   21 s before, 19.3 s after (no second preprocessor run, one program linked). Release: the bundle 38 s of 41 to
   43 s. Split DWARF is on in release and the links are 0.5 s. What halves it is upstream's own
   `-DUSE_ADAPTIVE_UNIFIED_SOURCES=ON` with `-DCMAKE_MAKE_PROGRAM=<src>/Source/cmake/ninja-wrapper`, which compiles
   the edited member alone and merges it into the bundle's object with `ld -r`: on by default for a Mac and for GTK
   and WPE in developer mode, off for JSCOnly, where `build-webkit` does not pass the wrapper either. Measured with
   the changes in: debug one edit 19.6 s to 13.4 s (the first after a full build) and 9.5 s (the next); release
   41.4 s to 26.4 s and 13.2 s; cold 174.8 s against 167 s (debug, `jsc-all`) and 339.3 s against 330 s (release),
   CMake's configure being 28.5 s for 19.9 s. Not adopted: it changes how the objects are made and is not
   upstream's default for the port. For the person to decide.

### For the person, and for upstream (PLAN.md B6)

- Decide: adaptive unified sources on Linux's jsc presets (point 8); `-g` or `-gline-tables-only` in release
  (point 7); whether the included file's new part should act on a Mac too, after a measurement on tolken (there
  WTF's Swift module gates the same commands).
- Upstream, measured here: (1) `runtime/LiteralParser.cpp` is 173 s alone at `-O3 -g` on a Neoverse-N1, and ends
  every release build alone. (2) JavaScriptCore's generated sources are ordered after every WTF and bmalloc object;
  a target of their own fixes it (19 s of a cold release build). (3) The LLInt chain is 92 s serial on an idle
  machine and the whole critical path of a debug build: the two extractors are 19.5 and 26.6 s of front end, and
  offlineasm is 26 s of Ruby that no cache holds. (4) `build-webkit --jsc-only` builds every target, and
  configures again when only `--makeargs` changes. (5) Adaptive unified sources are off for JSCOnly. (6) With a link
  pool of one, Ninja's critical-path order lets a leaf link hold the pool while it waits for a job.
- PLAN.md: B8 done except the governor (root) and samply; B3a done (adopted, without `CCACHE_PCH_EXTSUM`); B3b done
  (measured, nothing changed); B3's confirmation through `wk build` is in the table above; B6 has the numbers above.

### What surprised, and what was not done

- `wk new b8` typed on moose over plain ssh failed twice: "could not fetch 'wpe'", "could not read Username for
  'https://github.com'" (the session holds no login there). `wk new b8 --on moose` from ante made it in 11.9 s.
  Nothing was changed for it.
- The worktree was made from `main`, which has no PLAN.md; the branch was reset to `rewrite` (781d296c) before
  any work.
- Experiments configured one scratch directory during a timed run once (CMake alone, one core of 80, during
  `d-base-1`); that run is 189.1 s like the others.
- Not done: `wk machine setup` of moose with this tree (moose's own wk is still d42ef3b6, so its `wk build` is the
  old line until then); the governor; samply; an x86_64 machine; a Mac; the whole JSC test suite to its end;
  `gtk-debug` before the change (its line differs only by `--makeargs=-j<n>` and `CCACHE_DEPEND`, and wk asks
  WebKit for no ccache there); `jsc-release`'s nothing-to-do build after another job count.

## The Linux live items on buildbox4: a failing build, a kill, wk inside the container, two ports, a layout test, 2026-12-01

PLAN.md's L6, L7, L8 and L10 name moose; they were run on buildbox4 (x86_64, wk's share 96 GiB and 64 cores), moose
being measured by B8. An agent built the two ports and sampled them, then stopped at its usage limit with nothing
written; the figures below are read from its sampler's log and pueue's record, and L6, L8 and the layout tests were
typed again from ante by the main session, in the same workspace `l7`.

- L7. `gtk-debug`: pueue's `Success` after 60 min 13 s (00:32:42 to 01:32:55 local), wk.slice's `MemoryCurrent` at
  most 33.8 GiB of 96 over 120 samples, 1-minute load at most 24.5, `oom_kill 0`. `wpe-release`: `Success` after
  65 min 19 s (upstream's `WebKit is now built (1h:05m:16s)`), at most 51.5 GiB over 130 samples, load at most 22.8,
  `oom_kill 0`. With `gtk-release` the evening before (67 min, 43.4 GiB): no port build came near the share, and no
  MB-per-job figure needs raising.
- L10. `wk test l7 --preset wpe-release -- fast/dom/ChildNode-after.html fast/dom/ChildNode-before.html`: `All 2
  tests ran as expected`, exit 0 in 12 s. The item's own example, `fast/dom/Window/window-properties.html`, is no
  test of today's tree, and wk said so (exit 1, `no such layout test in l7`). Not on a `gtk-release` build.
- L6. With `this is not C++ ;` appended to `runtime/JSObject.cpp`: `wk build l7 jsc-debug` exit 1 after 156 s,
  `error: l7:build:jsc-debug failed (exit 1)`; `wk status l7` exit 1 with `failed ... exit 1`; `--log` shows
  `JSObject.cpp:4825:1: error: expected unqualified-id`. The file restored, `wk build l7 jsc-debug --detach`, and 15 s
  into its compiles (46 processes with the workspace's build path) `wk build l7 --kill`: 2, 5 and 10 s later no
  `ninja` of the login's and one process matching the path, which was not looked at (the counting command's own
  shell carries the path); `wk status l7` `killed`, exit 1.
- L8. Typed as `wk enter l7 -- wk ...`: `wk status l7` lists the workspace's tasks; `wk build l7 jsc-release
  --detach` queues `62 jobs at 1536 MB each`; `wk status l7 --wait` exit 0 after 448 s; `wk run l7 -- -e 'print(1)'`
  prints 1.
- After: `l7` removed, `no tasks`, `nothing to reclaim`, the sampler and its files gone.

## moose and buildbox4 checked from ante at the night's tree, 2026-12-01

Typed on alce, 06:05 to 06:52 local, every setup exit 0.

- `wk machine setup moose` at cc805459 and later: 331 s, `changed=2`; again 327 s, `changed=1` (wk's checkout).
  `wk machine check moose --from ante` then failed, exit 2 after 594 s, at `By hand, upstream's script runs the
  stress test against wk's build`: `FAIL: testmasm executable not found at .../build/JSCOnly/Release/bin/testmasm`.
  The cause is the night's own: a jsc preset now builds `jsc` alone (B8), and the step ran upstream's script as it
  runs by default, the test programs first. The step now passes the script's `--jsc-stress --mozilla-tests`.
- With that: `wk machine check moose --from ante` exit 0 in 638 s, `ok=29 changed=9 failed=0 skipped=1` (pi).
  `wk machine setup buildbox4` 358 s, `changed=1`; `wk machine check buildbox4 --from ante` exit 0 in 728 s (910 s
  the evening before, with the old build line), `ok=29 failed=0 skipped=1`. Both ran every step the night added:
  `wk new` under its lock with the mirror fetched first, the four remotes each fetched, the build of `jsc` alone
  with ccache's depend mode, the four by-hand steps, and a workspace's command typed on the workstation.
- So the build line B8 measured on moose also builds and passes a stress test on x86_64; it was not timed there.
- alce's tests at that tree: OK, the live ones among them.

## By hand on moose, Ansible by hand, and an agent's day in one command, 2026-12-01

Typed on ante and alce, 06:55 to 07:25 local, in a workspace `e2e` on moose, since removed.

- F2 on moose. `wk build e2e jsc-release`: exit 0 in 336 s. The line it queued, read from `pueue status --json` and
  typed as `wk enter e2e -- <line>`: `ninja: no work to do.`, `WebKit is now built (00m:01s).`, exit 0 in 11 s. The
  line: `env CC=clang CXX=clang++ WEBKIT_OUTPUTDIR=/home/jmichaud/wk/ws/e2e/build/JSCOnly/Release
  CCACHE_DIR=/home/jmichaud/wk/ws/e2e/build/ccache CCACHE_SLOPPINESS=pch_defines,time_macros,include_file_mtime,
  include_file_ctime CCACHE_NOHASHDIR=true CCACHE_DEPEND=true NUMBER_OF_PROCESSORS=76 WEBKIT_NINJA_LINK_MAX=1
  Tools/Scripts/build-webkit --no-fatal-warnings --use-ccache --jsc-only --release '--cmakeargs=-DDEVELOPER_MODE=ON
  -DUSE_VULKAN=OFF -DENABLE_THUNDER=OFF -DCMAKE_Swift_NUM_THREADS=1 -DCMAKE_BUILD_TYPE=RelWithDebInfo
  -DCMAKE_C_FLAGS_RELWITHDEBINFO="-O3 -g -DNDEBUG" -DCMAKE_CXX_FLAGS_RELWITHDEBINFO="-O3 -g -DNDEBUG"
  -DDEBUG_FISSION=ON -DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=/home/jmichaud/wk/tools/lib/wk/webkit/webkit-fast-build.cmake'
  --makeargs=jsc`.
- F5. On alce, `ansible-playbook -i ansible/inventory.py --limit moose ansible/site.yml` typed by hand: `ok=46
  changed=0 failed=0` in 327 s.
- E1's work and E3, without a terminal: `wk ai claude e2e -- -p <six steps>` typed on ante, exit 0 in 96 s. The
  agent's own report: its shell has `proxy=[none] agent=[claude]` (the first agent session on a server since
  `claude-env.sh`); it added a comment line to `runtime/JSObject.cpp`; `wk build e2e jsc-release --detach` then `wk
  status e2e --wait` exit 0; `wk test e2e -- stress/array-push.js` exit 0, 17 variants, no failure; `git commit`
  exit 0; `git push --dry-run fork` refused, exit 128, `credential helper ... told us to quit`. It also loaded a
  `jsc` skill first, which the person's own instructions on moose require for an edit under `Source/`. Then, as a
  person, `wk enter e2e -- git push --dry-run fork HEAD:refs/heads/wk-e2e-check`: `* [new branch]`, exit 0.
- Not done of E1: Zed's own terminal, Remote Control named for the workspace seen in claude.ai. Not done at all,
  on purpose, with nobody awake to mend it: a reboot of moose (L5) or of alce (E8), and the reinstall (L4).

## An agent's shell on buildbox4 has no proxy, 2026-12-01

`wk ai claude px -- -p <one command>` in a new workspace on buildbox4, where a session's proxy is the relay in its
container: the shell printed `proxy=[none]` and fetched 90 MB from a CDN at 70 MB/s; Claude answered through the
relay and the tunnel. With moose (above) and ante, every machine that runs sessions has it.

## Three confirmations the person asked for, and the whole JSC suite, 2026-12-01

Typed on ante, 07:50 to 08:30 local.

- **A corrupt workspace is removed, by nothing made for it.** `wk rm` reads nothing of what it removes: `.ready`,
  the driver's part, the directory, then the name. On buildbox4, each made by `wk new` and then spoiled: the
  checkout removed (`wk ls` there still `ready`), `.git/objects` and `HEAD` removed (`ready`), the container removed
  (`broken`), `.ready` and half the tree removed (`broken`): `wk rm <ws> --yes` typed on ante, each exit 0, and after
  each no directory, no container, and no name with the controller. A directory no server reserved (only a
  `.making` in it) lists as `broken`; typed on ante `wk rm` finds no holder and refuses (exit 1), `wk rm <ws> --on
  buildbox4 --yes` removes it, and so does `wk gc --yes` there ("half-made"). A test now removes a workspace
  spoiled in each of five ways in the fake world.
- **`wk new` is quick and the remotes come fetched.** `wk new fast --on buildbox4` 19.8 s; `--on moose` 15.7 s with
  the whole JSC suite running there. Read on the server before anything else touched the checkout: `origin`, `wpe`,
  `fork`, `forkwpe` at GitHub's URLs with 2, 247, 136 and 229 refs, no `alternates`, no `FETCH_HEAD` (nothing was
  fetched into it), and `main` at 630fffcc3b01, which `git ls-remote origin` gave for GitHub's main that minute.
- **ante's fallback.** In `~/src/WebKit`, in an interactive shell (the logins from `secrets/env.sh`): `git-webkit
  setup --defaults` exit 0, `Successfully installed 3 of 3 repository hooks`, `Setup succeeded!`; git-webkit's own
  library reads the GitHub user and a 40-character token and lists WebKit/WebKit's open pull requests with it; a
  commit on a scratch branch passes the hooks and `git push --dry-run fork HEAD:refs/heads/wk-ante-check` answers
  `* [new branch]`; the branch was then deleted. No pull request was opened; alce holds no Bugzilla password, where
  `git-webkit pr` would stop.
- A workstation's setup now runs git-webkit's setup in the checkout once itself. A live test on alce makes a
  checkout from a seed (ssh a script of the test's, GitHub's URLs repositories of the test's): the four remotes and
  their branches, no copy left, git-webkit's setup run once with the login, a second run `changed=0` with the
  person's file kept, a killed run remade. It caught the task's own first error (it dropped a word too many of the
  command). `wk machine setup ante` at that tree: `ok=47 changed=0`, the setup skipped as the checkout is set up.
- `wk machine check --from` gains the workstation's step: its checkout set up, the four remotes each fetched, and
  `git push --dry-run fork origin/main:refs/heads/wk-check` accepted with the logins at rest. Typed by hand on ante:
  exit 0. In a real check: `wk machine check buildbox4 --from ante`, exit 0 in 778 s, `ok=30 failed=0 skipped=1`.
- **The whole JSC suite through a bare `wk test`, on moose** (the first run of B8's path to its end): `wk build
  suite jsc-release` 338 s; `wk test suite` built the test programs, ran them (`Results for JSC test binaries: 0
  failures found`), then the stress tests: exit 1 after 3169 s, `3 failures found`, `0 tests failed to complete`:
  `stress/many-substrings-of-rope-shouldnt-use-excessive-memory.js.default` and
  `stress/temporal-invalid-calendar-identifier-huge-string.js` under `ftl-no-cjit-no-inline-validate` and
  `no-llint`. Not looked into: whether upstream's own line fails them on this machine at 76 jobs (wk passes
  `--memory-limited` only when asked, and both names are about large allocations).

## Bugzilla: not verified before, and an agent's login through the injector, 2026-12-01 (withdrawn the same morning: the next section)

The person asked how Bugzilla had been verified with no password stored. It had not: alce's store holds
`bugzilla-user` and no `bugzilla-password`, and what was shown on ante that morning was GitHub's half alone.

- Built at the person's word: the injector ends TLS for `bugs.webkit.org` as it does for Claude's hosts and
  replaces `password=wk-injects-this` in a request's query, where git-webkit's library sends its login, with the
  password the controller's setup delivers to it from the store. An agent's session holds the user (a file the
  setup writes, `bugzilla-user`), that placeholder, and `REQUESTS_CA_BUNDLE` naming the machine's authorities with
  the injector's CA. An agent's shell keeps the injector as its proxy again, but for GitHub (`NO_PROXY`): the
  evening's "no proxy in an agent's shell" holds for GitHub alone on a server now, and whole on a workstation.
- Tests: the injector on loopback (the placeholder replaced for Bugzilla alone and quoted, no log holding it, a
  request without it passing as sent, a refusal naming what to type when no password is held, the placeholder left
  alone toward Claude's hosts, an older leaf made again under the same CA and naming Bugzilla); the session's
  environment; a workstation's `env.sh` exporting the Bugzilla password when the store has one (live). 841 tests,
  OK on alce.
- Live, with no password stored. `wk machine setup alce`: `changed=3`; the injector restarted and says `listening
  ... for api.anthropic.com, claude.ai, platform.claude.com, bugs.webkit.org`; its new leaf names all four; this
  session went on through it. `wk machine setup moose`: `changed=4` (`claude-env.sh`, `ca-bundle.pem` with 121
  certificates, `bugzilla-user`). In `wk ai claude bz -- -p <five commands>` on moose: an anonymous read of Bugzilla
  through the injector answered by Bugzilla itself (HTTP 404 for bug 1, by curl and by Python's requests trusting
  the bundle; the injector's log `bugs.webkit.org GET /rest/bug/1 as sent`); the login check with the placeholder
  refused by the injector, HTTP 401, `the wk injector holds no Bugzilla password to put on this request: wk key set
  bugzilla-password, then wk machine setup alce --stage controller`; GitHub reached directly (`git ls-remote`, and
  HTTP 200 from GitHub's own address).
- **Not verified, and not verifiable until the person stores the password:** that Bugzilla accepts a login the
  injector completed; `git-webkit pr` anywhere; ante's copy of the password (its `env.sh` exports what the store
  holds, tested, but the store holds none). The check has no Bugzilla step yet.
- Then `wk machine setup ante` (`changed=2`: its `ca-bundle.pem`; its `claude-env.sh` still unsets the proxy) and
  `wk machine setup buildbox4` (`changed=4`), both exit 0. No agent session was started on buildbox4 after it,
  where the proxy is the relay.

## Bugzilla is a person's alone, and verified, 2026-12-01

The section above was built on a misreading and is withdrawn: the person's words were that no proxy completes a
login but Claude's, and then that agents have no access to Bugzilla at all: pushing, commenting and posting in
public are a person's. Between the two the main session had also given an agent's session the Bugzilla login as
variables (`POST /logins/agent`); that was live on alce for some minutes with no agent session started, and is gone.

- The tree: `lib/` and `ansible/` are what they were before any of it (compared file by file with the commit
  before): the injector serves Claude's three hosts alone, an agent's session asks the controller nothing and is
  given no login, and its shell has no proxy on any machine. Kept from the morning: a workstation's `env.sh` test
  covers the Bugzilla password; a new test puts the whole store behind an agent's session and finds none of it there.
- The person stored the password. `wk key check` on alce: `bugzilla-user` and `bugzilla-password` `ok`,
  `https://bugs.webkit.org accepts it as jmichaud@igalia.com`: the first proof of any kind that Bugzilla works.
- Setups at 5b1e3a3e: alce `changed=2`, moose `changed=2`, ante `changed=1`, buildbox4 `changed=2`, all exit 0;
  alce's tests OK. Removed by hand, left by the withdrawn designs: `~/wk/ca-bundle.pem` and `~/wk/bugzilla-user` on
  moose and buildbox4, `~/wk/ca-bundle.pem` on ante. The injector's program on alce names Bugzilla nowhere. The API
  answers `POST /logins/agent` from moose 404.
- **A person's session on moose** (`wk enter hum -- python3 <a script>`): both Bugzilla variables set; git-webkit's
  own library (`webkitbugspy.bugzilla.Tracker.credentials(validate=True)`) has the login validated by Bugzilla, `as
  jmichaud@igalia.com`, and reads a bug's title with it.
- **An agent's session there** (`wk ai claude hum -- -p <one command>`): `bugzilla_user=[none]
  bugzilla_password=[] github=[] proxy=[none]`.
- **ante**: `~/wk/secrets/env.sh`, mode 600, exports the password; in an interactive shell in `~/src/WebKit` the
  same script: both variables set, the login validated by Bugzilla, the bug read.
- Not done: a comment, a bug filed or `git-webkit pr`: each posts in public, and is the person's to do once (PLAN
  E4, E6). ante's own `claude` is started with the login variables unset, but it runs as the person on their
  machine and can read `env.sh`: on ante nothing keeps Claude from the logins but its own permission prompts.

## The Mac's initialisation, 2026-12-01: what was read before the plan (nothing run on a Mac)

The person erased tolken and asked for a repeatable plan for development and quiet benchmarks (PLAN.md, the
afternoon's handover, Tracks A, M and Q). tolken did not answer ssh from ante (`Connection timed out`; it is not on
the tailnet: no join line typed yet). alce's `~/wk/cache` holds no `Xcode_27.2.xip`. Three agents read, and changed
nothing; what each claim rests on is said, since none was tested on a Mac.

**The previous tree (origin/main: `cmd/quiesce`, `admin/wk-quiesce-priv`, `bench/mac-*.sh`, `host/macos/*`,
`docs/HANDOFF-mac-*.md`).** No quieting measure there has a before and after; the only numbers are end states.

- Did not work, in that tree's own words: `launchctl disable` and `bootout` of 21 user agents "left 17 of the 21
  agents running within the second"; SIGSTOP of agents and daemons before every leg deadlocked `mdutil`, `pgrep` and
  `tmutil` (one `tmutil stopbackup` hung a `quiesce on` for 37 minutes), SIP refuses the signal for XProtect and
  Screen Time, and macOS restarts the rest on demand; `softwareupdated` erases `AutomaticCheckEnabled` within
  seconds and `softwareupdate --schedule off` exits 0 having changed nothing; a hosts-file block of Apple's update
  servers had to be lifted to fetch the Command Line Tools; Do Not Disturb's file and `universalaccess`
  (`reduceMotion`) are TCC's and a write is dropped; `sysadminctl -autologin set` exits 0 having failed;
  `pmset` applies nothing when one key of a call is unknown to the model (tolken has no `highpowermode`).
- The separate bench volume: a volume owner's password for `startosinstall`, a startup choice that `bless` makes
  sticky, two tailnet identities, tailscaled built from source, two macOS versions drifting apart, and a planted
  launchd job whose replacement was already owed.
- What failed runs was on the screen, not jitter: Screen Recording's consent, raised by `run-benchmark`'s
  `screencapture` into `--diagnose-directory`, sat over the browser for four hours; keychain and SSO panels; an
  unfocused MiniBrowser draws at about 1 Hz (in front: 44 to 58 Hz).
- The method that held: `run-benchmark --plan <jetstream3|speedometer3|motionmark> --browser minibrowser
  --platform osx --build-directory <Release>`; `run-jsc-benchmarks` for the shell; A and B interleaved, the order
  flipped each round; a discarded warmup leg per arm; 90 s after login; a leg refused when `pmset -g therm` shows
  `CPU_Speed_Limit` under 100. Figures: Speedometer 3 per-round spread 0.36 to 0.40%, 0.57% resolved at 8 rounds
  (about 29 rounds a side for 0.3%); at 2 rounds run-to-run sd 1.40% (Speedometer), 0.97% (JetStream), 3.49%
  (MotionMark), nothing resolved. Legs on tolken (Mac16,12): 30 s, 60 s, 335 s. ASLR pairing and environment
  padding were plumbed and never evaluated; SIP was never turned off.

**This tree's Mac path and its delicate parts** (the audit; PLAN Track A has each as an item).

- The join line: Homebrew by `curl | bash` at `HEAD`, then `brew install tailscale cmake ninja ccache` at the
  day's versions; python3 and git exist on a fresh Mac only because Homebrew's installer brings the Command Line
  Tools (an inference; nothing here says so).
- One `become` on a Mac, with the store's single `sudo-password` (moose's, not tolken's), a rescue that calls any
  failure a refused sudo, and `wk_person_steps`. Linux servers have sudo with no password.
- The xip unchecked and expanded with no `creates`; Spotlight tested as "any volume enabled"; pi installed at no
  version; Claude's installer script unchecked; `launchctl bootout` then `bootstrap` at once; pueued's plist `PATH`
  read from the login shell before the profile is linked (a fresh Mac's second setup rewrites it); every play run
  under a `PATH` asked of a login shell. 85 `command` or `shell` tasks, about 65 of them read-first probes, guarded
  one-shots or the check's own steps. No test runs the xcode role or the launchctl sequence.
- Nothing declares a Mac's power, update or session state; `wk doctor` has no row for Xcode, sudo or sleep.

**What others publish** (read 2026-12-01; C = read in the source that day, M = from memory).

- Mozilla's ronin_puppet has a macOS 27 tester role (`gecko_t_osx_2700_m4`) (C): `pmset -a sleep 0 displaysleep 0
  disksleep 0 womp 1 autorestart 1`; Spotlight off; the SoftwareUpdate and commerce preferences; automatic login by
  `autoLoginUser` and `/etc/kcpassword`; a few notification agents disabled by `launchctl disable user/<uid>/...`
  and the launchd disabled plist; Command Line Tools by the `softwareupdate` in-progress file. Its Focus write
  failed fleet-wide with EPERM and was reverted; it is moving off SIP-off hosts; its profiles need MDM.
- macOS: `profiles install` has not installed silently since Big Sur (C); with SIP on, Apple's system daemons
  cannot be booted out (C, forum reports); the Developer Tools privacy class allows no prompt and no grant without
  the GUI was found (C), and whether it serves ssh's children is unconfirmed; nothing promotes a thread to the
  performance cores, `taskpolicy -b` only demotes (C); a launchd job's `ProcessType` Background is CPU and I/O
  limited, Interactive is not (C, the man page).
- WebKit (C, the tree): `run-benchmark` on a Mac uses AppKit, moves the pointer, runs `caffeinate -dist` itself and
  `screencapture` on a failure, so it needs a logged-in session; CMake builds use ccache when it is on `PATH`; from
  Xcode 26 Xcode builds cache by themselves and ccache does not apply to them; no bot provisioning is public.
- Chromium (C): no public Mac perf-bot provisioning; its build notes raise `kern.maxvnodes`; crossbench refuses a
  run on thermal throttling (`pmset -g therm`), a busy CPU, a short uptime, battery power, a varying brightness.
- Not confirmed for macOS 27: Developer Tools over ssh, `pmset -g therm`'s output on Apple silicon, Homebrew's
  support, the Xcode WebKit's main needs, whether an app started from ssh takes the front of the session.

## Tracks A and Q in code, 2026-12-01 (nothing run on a Mac or by a real setup)

Built by two agents in worktrees, read and merged by the main session; tolken was out of reach, and no
`wk machine setup` of any machine has run at this tree.

- **A1** (19aa4b0e). The join line gives the conf's user sudo with no password (`/etc/sudoers.d/wk`, root's, 0440,
  checked by `visudo -cf` before root puts it in place) and installs Homebrew for `tailscale` alone; a Mac's conf
  with no `user` is refused. The xcode role's root steps are `become` tasks, each with its own question
  (`select.yml`); the rescue, `wk_person_steps`, the store's `sudo-password` for a Mac and site.yml's last task are
  gone. Spotlight is asked and switched for `/` and `/System/Volumes/Data`.
- **Q1** (e16ce034, and the commit of this section). `quiet.yml`: pmset one key a call and only a key the model
  lists with another value, `disablesleep 1`, the software-update preferences off with
  `community.general.osx_defaults` (in alce's community.general 12.1.0). The agent's assertion of automatic login
  was taken out by the main session: the xcode role is the first a Mac runs, and its failure stopped every role
  after it; `wk doctor`'s row asks instead.
- **A2** (db0aaebc). cmake 4.1.6 (sha256 equal to Kitware's `cmake-4.1.6-SHA-256.txt`), ninja 1.13.2 and
  ccache 4.12.3 (equal to GitHub's asset digests; no upstream checksum file, ccache's `.minisig` not verified; 4.12
  is the series the old tolken measured, 4.14.4 came out the day before) under `cache/<tool>-<version>/`, linked
  into `~/wk/bin`, on a Mac build's `PATH` after the system's; Homebrew's bin and `/usr/local/bin` are no longer on
  it. `wk gc` keeps them.
- **A3** (cf7ba80f). pi 1.7.0 (the registry's `latest`) under `cache/agents/pi/<version>/`;
  its dependencies still float (no lockfile). The next setup of a Linux server must show "Install pi 1.7.0" changed
  once, `wk gc` removing `cache/agents/pi/node_modules`, `package.json` and `package-lock.json`, `wk ai pi <ws> --
  --version` printing 1.7.0, and `changed=0` after.
- **A4** (d2887801). The plist's `PATH` is `/usr/bin:/bin:/usr/sbin:/sbin`: pueue 4.0.5 starts a task in the environment
  `pueue add` ran in and wk then runs it under `env -i PATH=...`, so no task sees the daemon's. A changed plist:
  bootout, `launchctl print` asked until it fails (10 times, 1 s), bootstrap. That bootstrap fails right after a
  bootout is launchd's reputation, not measured here. The setup makes `~/Library/LaunchAgents`, which a fresh
  account may lack.
- **A5, read only.** `install.sh` fetches the latest Claude Code, checks it against its manifest, and has it
  install the pin. `https://downloads.claude.ai/claude-code-releases/2.1.308/<platform>/claude` answers for
  linux-x64 (`356733f1...92ad58`, equal to ante's installed file), linux-arm64 (`fdd22e6c...396ee1`) and
  darwin-arm64 (`ca923c86...e4dd37`); the full digests are in that version's `manifest.json`.
- **Tested.** ante: `./wk selftest`, live tests skipped (no Ansible). alce, from scratch clones of each agent's
  branch: every test but three (zsh and cmake are not installed there), the live tests of `select.yml`, `quiet.yml`,
  `tools.yml`, the pi install and the launchd reload among them, each played twice by Ansible 2.20.1 against shims
  with `changed=0` the second time; `--syntax-check` of site.yml. The merged tree (0a179b9) on alce: 854 tests, 3 skipped, OK in 365 s;
  site.yml's syntax check passes and `--list-tasks --limit tolken` lists 206 tasks.
- **The first setup of the real Mac must show** (M2, M3, M3a): the line pasted into zsh, and Homebrew's installer
  content with sudo that asks nothing; `become` with no password; `xcodebuild -license check` and
  `-checkFirstLaunchStatus` exit codes as the tasks read them; `mdutil -s <volume>`'s wording and a volume staying
  off; `pmset -g custom`'s format and `SleepDisabled 1`; `osx_defaults` under become, and which update keys
  `softwareupdated` writes back; the three fetched binaries starting (Gatekeeper), cmake through its link, the
  Mac's `tar` and `unzip` (alce has no unzip: a stand-in ran); the jsc build content with Xcode's python3 and
  nothing of Homebrew's; `changed=0` on the second run.
- Left as it is: the role is still named `xcode` though it now holds the Mac's tools and state (a role's name is
  its tag and `--stage`'s word).

## Automatic login, the declared PATH, and what was left, 2026-12-01 (nothing run by a real setup)

- **Automatic login is the setup's** (2558979c), at the person's word. The store's `mac/<machine>/password` (set for
  tolken by the person on alce that afternoon), `lib/wk/provision/kcpassword.py` run on the controller into a
  scratch directory, root's `copy` to `/etc/kcpassword` (0600) and `autoLoginUser` by `osx_defaults`; skipped where
  the store holds none. The rule (the password and a zero byte, padded to a multiple of 12, XOR-ed with the 11-byte
  key) is pycreateuserpkg's and brunerd's `setAutoLogin.sh`; the test's vector was worked by hand from it, no
  published file's bytes were found. The Mac must show: the file root's and 0600, `changed=0` after, `wk doctor`'s
  row ok, and the desktop reached by itself after a reboot. `autoLoginUserScreenLocked` is not set.
- **A6: every setup's `PATH` is declared** (ca220433): `<wk home>/bin:/usr/bin:/bin:/usr/sbin:/sbin`, and
  `~/.local/bin` after the wk home's on a workstation; the probe and `wk_login_path` are gone. Read on the
  machines, changing nothing: every program a task runs by bare name is under `/usr/bin` on alce, moose, ante and
  buildbox4; what their login `PATH`s have beyond it is `/usr/local`, games, `/snap/bin`, and on buildbox4 the
  person's own `~/.local/bin` (node, npm, claude), none of which a task uses. tolken was not read; Homebrew is left
  out of it on purpose. `--list-tasks` for each host lost the probe's one task and nothing else. The next setup
  must show, of every kind: exit 0 and a second run unchanged; on buildbox4, pi and Claude installed with the
  person's `~/.local/bin` off the `PATH`; on ante, Zed, dconf and git-webkit's steps; on alce the controller role.
- **Also** (eb2fdfb3): the gateway role's `tailscale ip -4 | head -1` lost its pipe, which hid a failed tailscale.
  No test runs that task.
- **A7, left, each for a reason.** The gateway's `authorized_keys` line: the module needs Python and a temp
  directory on a machine that is not wk's. The install's `websocat` loop: a transient unit would be two units and
  a bus for one `pkill`, untested and unprovable with no server being installed. The workstation's `ssh | tar`:
  `synchronize` would have the seed push into the workstation, which the tailnet's policy forbids. Homebrew's,
  Claude's and Zed's installers are each the one their project documents, and stay at the person's word.
  `check.yml`'s bounded polling loops were seen and left.
- **Tested.** alce at eb2fdfb3, from a scratch clone: 861 tests, 3 skipped, the live ones among them; the five
  playbooks' syntax checks pass.

## `wk machine install <mac>` is the whole instruction, 2026-12-01 (f1228b92; no real run yet)

At the person's word. It checks at once what the controller must hold (the `.xip`, `mac/<machine>/password`,
`tailnet-api-key`), asks once, retires the tailnet's node of the Mac's name when it is offline (`GET
/tailnet/-/devices`, the name up to the first dot, `connectedToControl` false, `DELETE /device/<nodeId>`; online or
unreadable is a barrier), makes the one-off key and prints the person's seven steps, the line alone on stdout. 865
tests on ante and alce. On alce `--dry-run` refused, rightly: `Xcode_27.2.xip` is not in `~/wk/cache/`. So the retire
has not met the real tailnet: `tailnet-api-key` must be allowed to delete a device, and `wk key check` asks only the
listing. Earlier that afternoon the main session ran the previous form once for the person and a one-off key was
made and never used; the old `tolken` node (100.112.56.33, offline) is still in the tailnet.

## macOS itself is pinned, and the setup updates it, 2026-12-01 (in code; no Mac has been updated by it)

At the person's rule: everything of a machine's setup is `wk machine setup <machine>`'s, nothing done by hand. The
fresh tolken (login `jmichaud`, Apple silicon, Mac16,12) came up on macOS 26.7.3, and the pinned `Xcode_27.2.xip`
needs 27.2.1.

- **In code.** `wk_macos_version` (27.2.1) in `group_vars/all.json`; the xcode role's `macos.yml`, its first task
  file: `sw_vers -productVersion`, and where that is not the pin, an assertion that the store holds
  `mac/<machine>/password`, `softwareupdate --list` for the one label starting `macOS <pin>-` (an assertion names
  what is offered when there is none), root's `softwareupdate --install <label> --restart --agree-to-license --user
  <login> --stdinpass` with the password on stdin, started with `async` and `poll: 0`; then the controller's own
  `ssh -o BatchMode=yes <the inventory's ssh options> <login>@<machine> sw_vers -productVersion` every 30 s until it
  says the pin, for at most `wk_macos_minutes` (180); `wait_for_connection`, the started task's record removed, the
  facts read again. `wk doctor` on a Mac has the row `macos`.
- **Seen by hand, once, before this was written.** The person's session typed that `softwareupdate` line on tolken
  from the controller, the password piped to ssh: it was accepted and began downloading (17 GB), and the label was
  `macOS 27.2.1-26B131`. Nothing else here is a Mac's own answer.
- **Tested.** The row both ways in the fake world. On alce, by a real Ansible against shims of `sw_vers`,
  `softwareupdate` and `ssh`: a Mac at the pin is asked its version and no more; one on 26.7.3 is updated with the
  exact words and the password's bytes and a newline on stdin, the controller's ssh failing once as the Mac
  restarts, and a second run changes nothing; a pin that is not offered and a store with no password each fail
  naming the remedy, nothing installed; `--check` asks and installs nothing. 870 tests on ante (45 skipped: no
  Ansible there) and, from a scratch clone at 98a2d246, on alce (3 skipped), the live ones among them.
- **Unproven until the next `wk machine setup tolken`.** That `softwareupdate` started by Ansible's detached task
  (no terminal, its ssh session gone) downloads, prepares and restarts as it did typed over ssh; that the Mac comes
  back on the tailnet by itself after the update, with nothing on its screen asking a person; that the update is
  offered under that label on the day; that three hours are enough. A `softwareupdate` that refuses at once (a
  wrong password) is not noticed before the wait ends: the setup would wait the three hours and then fail, saying
  the version it last read.

## tolken set up from nothing, twice, 2026-12-02 (M1, M2, M3; the caveats are the last bullet)

The erased tolken (MacBook Air Mac16,12, M4, 4 performance and 6 efficiency cores, 32 GB, no fan; login `jmichaud`;
on its charger, on Wi-Fi, `en0`) joined the tailnet and was set up from alce by `wk --yes machine setup tolken`. Five
runs; the logs are alce's `~/tolken-setup-1.log` to `-5.log`.

- **Runs 1 to 3 each stood at Xcode 27, and each is a commit.** Run 1 at `xcodebuild -license check`, which asks
  whoever is typing and waits (fbe8330f); run 2 at its first task for a night, since under a selected Xcode with no
  licence `/usr/bin/python3` itself asks the licence's question, Ansible's module among them (d935c0f9: the licence
  and the first launch come before the selection, by Xcode's own `xcodebuild`); run 3 at the licence's question
  again, which Xcode 27 asks of the terminal Ansible gives it whatever its input (b1c85d03, then 75fe8a56: the
  licence is read from Xcode's own file and the system's preferences, never asked).
- **Run 4 (75fe8a56), the first whole pass:** `ok=72 changed=38 failed=0`, exit 0, nothing left to a person. **Run
  5, five minutes later: `ok=54 changed=0`.** No setting was written back by macOS between the two (the six
  software-update keys and the `pmset` keys among them).
- **M1.** `tailscale status --json` on alce: tolken online, `Tags ['tag:wk-server']`; `ssh -o BatchMode=yes tolken whoami`
  from alce prints `jmichaud` with no key and no `known_hosts` edit; from ante `ssh jmichaud@tolken` does. A bare
  `ssh tolken` from ante is refused ("tailnet policy does not permit you to SSH as user justinmichaud"): ante's
  `~/.ssh/config` was written by its last setup, when tolken's conf named the erased install's login, and
  `Host tolken` there still says `User justinmichaud`. `wk machine setup ante` rewrites it; until then `wk machine
  check tolken --from ante` cannot pass its first step. wk's own ssh from ante names the conf's user and works.
- **M3.** `wk doctor` on tolken at 75fe8a56: 29 rows, every one `ok`: macos 27.2.1, xcode
  `/Applications/Xcode.app/Contents/Developer` (Xcode 27.2, 27B52), cmake 4.1.6, ninja 1.13.2, ccache 4.12.3, python3
  3.9, git 2.54.0 (Apple Git-157), sudo without a password, spotlight off for `/` and `/System/Volumes/Data`, sleep
  disabled, automatic updates off, automatic login `jmichaud`, charge limit 80%, pueue 4.0.5, pueued, the mirror, the
  api, the claude login.
- **Read on tolken after run 5, changing nothing:** `mdutil -s / /System/Volumes/Data`: `Indexing disabled.` for
  both (M0's first half; run 4 switched `/` and found the Data volume already off with it); `pmset -g custom`:
  `sleep 0`, `displaysleep 0`, `disksleep 0`, `powernap 0`, `lowpowermode 0` on battery and on AC; `/etc/kcpassword`
  root's, 0600, 12 bytes; the battery at 80%, "AC attached; not charging".
- **Settled by the reinstall, and taken out of "Needs a person":** tolken's `tag:workstation` and the policy's
  exception, the OpenSSH key in its `authorized_keys`, Xcode's first launch by hand and the store's `sudo-password`,
  the login keychain's GitHub login, the previous tree on `PATH`.
  Left for the person, on alce: its `~/.ssh/authorized_keys` still has the dead `wk-rotate tolken` line.
- **Not proven, said plainly.** The macOS update (`macos.yml`: 26.7.3 to 27.2.1) did not run by the setup on the
  real Mac: the person's session typed `softwareupdate` by hand on 2026-12-01 before the fixed setup ran, and runs 4
  and 5 found the pin and asked no more. So M2's "first real update of macOS", how long it takes, and that the setup
  goes on by itself after the restart are unproven. "Accept the licence" was skipped in run 4: the licence had been
  accepted by hand while run 2's hang was looked into, so the accept step has run against shims alone; what the real
  Mac showed is that an accepted licence reads as accepted. The fixed join line (50619aa1, c4967f08: the account
  check, `disablesleep`) has not been pasted on a real Mac. The desktop reached by itself after a reboot (automatic
  login) has not been watched: tolken was not rebooted after run 4 (M5).

## The fresh tolken's first builds (M3a, M0), 2026-12-02

Through `wk build`, typed on tolken in a login shell, in a workspace `wk new m3a` made in 18 s (WebKit
bcf885986e48); 60 s of rest before each; one run of each. macOS 27.2.1 (26B131), Xcode 27.2 (27B52), AppleClang
21.0.0.21000401, cmake 4.1.6, ninja 1.13.2, ccache 4.12.3, 10 jobs at 1536 MB.

| preset | cold (ccache empty) | warm (build directory removed, ccache full) | the old tolken, direct |
| --- | --- | --- | --- |
| `jsc-debug` | 73 s | 26 s, 435 of 435 hits | 66 s, 27 s |
| `jsc-release` | 162 s | 26 s, 435 of 435 hits | 172 s, 27 s |

- A build with nothing to do: 1.3 s. The workspace's ccache after both: 334 MB of the 5 GB.
- **Not slower than the old tolken.** The old figures are wk's argv typed in a shell; through `wk build` under
  the interactive pueued the old tolken was expected at 74 to 79 s debug, and its 84 s "quiet" was M0's.
- **Priority:** `ps -Ao pri,comm` of the build's `clang++`: 31, in all four builds (one `clang` at 27 once).
- **Python:** CMake found Xcode's own, `/Applications/Xcode.app/Contents/Developer/Library/Frameworks/
  Python3.framework/Versions/3.9/bin/python3.9` (3.9.6), and the build is content with it; perl 5.34.1 and ruby
  2.6.10 are the system's. Nothing of Homebrew's is on a build's `PATH`.
- **Heat:** `pmset -g therm` before and after each of the four: "No thermal warning level has been recorded", "No
  performance warning level has been recorded", "No CPU power status has been recorded". It printed no
  `CPU_Speed_Limit` line at all on this Mac, so Track Q's rule for a void leg ("`CPU_Speed_Limit` under 100") has
  nothing to read here as written: Q5 must first find what this Mac says when it throttles.
- **M0:** `mds_stores`, `mds` and `mdworker` at 0 to 2% of a core in six samples over the first minute of a cold
  `jsc-release` (ten `clang` at 900 to 1000%).
- `wk run m3a -- -e 'print(1)'` prints 1; `wk test m3a -- stress/array-push.js` exits 0 in 10 s.

## `wk machine check tolken`, and what the real Mac lacked, 2026-12-02 (M4 to M8)

Typed on alce; the logs are alce's `~/tolken-check-<n>.log`.

- **Check 1 (75fe8a56) ended at "Build each preset", exit 2.** Up to there every step passed on the Mac: the
  workspace made, the dry run, `wk zed` refused naming where it runs, and `wk build --kill` of a compiling
  `jsc-release` ending whole with `--follow` and `--wait` seeing it. `jsc-release` then built; `mac-release` failed
  after a minute (exit 65): `error: cannot execute tool 'metal' due to missing Metal Toolchain; use: xcodebuild
  -downloadComponent MetalToolchain`, at ANGLE's `mtl_internal_shaders_autogen.metal`. Xcode 27 does not hold the
  Metal toolchain; `xcodebuild -showComponent MetalToolchain -json` on tolken said `"buildVersion" : "27B47"`,
  `"status" : "uninstalled"` (and the same status for a build version that does not exist). The workspace was
  removed by the check's `always`.
- **The fix is the setup's:** the pin `wk_metal_toolchain` (27B47), the xcode role asking `-showComponent` and, while
  the status is not `installed`, the user running `xcodebuild -downloadComponent MetalToolchain -buildVersion
  27B47`; `wk doctor`'s `xcode` row asks the same. Not known when written: the word Xcode says once it is installed
  (`installed` is a guess the second setup proves or not), and whether the download wants root.

## Zed's terminal is `wk enter`'s shell, 2026-12-02 (b94ddaf4 to 3969c3fd)

- **What was reported:** `git push` in Zed's terminal on moose (opened by `wk zed on-moose`) ended "credential helper
  ... told us to quit". Nothing was broken: that terminal was the server's own `bash -l` (`ps` on moose: started by
  Zed's remote server, `ZED_TERM=true`, no `GITHUB_COM_TOKEN` among what it was given), alce's `wk key check` said
  `github-token` ok, and `wk enter on-moose -- sh -c 'test -n "$GITHUB_COM_TOKEN"'` on moose held it. The design
  said to type `wk enter` there; the person decided the terminal is that shell.
- **Proven on ante:** `./wk selftest`, 879 tests, 46 skipped. The rc's tests run bash alone here (ante, alce and moose
  have no zsh). The agent's start line is run by the real `env` and the real git.
- **Proven on moose, with nothing installed there:** the line Zed's remote server runs for a terminal (`cd
  <checkout> && exec env ZED_TERM=true ... bash -i`, over `ssh -tt`), with the new rc as a file in /tmp: the prompt
  `on-moose:ws`, inside the container, both logins there, `git credential fill` answering a password (counted, not
  printed), and `exit` ending the ssh with 0. A task's line (`-i -c`) stayed the server's shell with no token.
- **Proven on tolken:** `zsh -n` of the rc, and an interactive zsh marked `ZED_TERM` under `<WK_HOME>/ws/x/src`
  running `wk enter x` against a wk that only prints, in /tmp.
- **Not proven:** a terminal opened in Zed itself (1.30.2 on ante; what its remote server runs was read from its
  source at that commit and from moose's `ps`, not watched after the change); a real push or `git-webkit pr` from
  it; `wk ai claude` typed in it with a real agent trying to push; a Mac's real `wk enter` from Zed. Nothing is
  deployed: a server's rc, its wk and its `env.sh` are the setup's.
- **A shell that ends in failure** (the person's last command failed, then ctrl-D) leaves the server's own shell
  with a line saying so, as a `wk enter` that could not start does: the rc cannot tell the two apart.
- **Setup 6 (fb1734eb), alce's `~/tolken-setup-6.log`: exit 0, `changed=2`,** the download and wk's own checkout.
  The user's `xcodebuild -downloadComponent MetalToolchain -buildVersion 27B47`, its input `/dev/null`, asked
  nothing and wanted no root (it was done within nine minutes; not timed closer); after it `-showComponent -json` says `"status" :
  "installed"`, `toolchainIdentifier` `com.apple.dt.toolchain.Metal.32023.922.4`, mounted by the system under
  `/private/var/run/com.apple.security.cryptexd/mnt/`. `wk doctor`: every row ok.
- **Check 2 (fb1734eb), `wk machine check tolken` on alce: exit 0,** `ok=21 changed=8 failed=0`, the ten skipped
  being Linux's two, pi (no `litellm_url`) and the workstation's seven. On the Mac, in order: the workspace, the dry
  run, the refusal, the kill of a compiling `jsc-release`, `jsc-release` and `mac-release` built (build-webkit: "WebKit
  is now built (40m:56s)", 10 jobs), `wk run` printing 2, Claude answering `OK` through the injector, an agent's
  shell refused the push, a person's dry-run push to the fork over HTTPS, git-webkit's setup, `git pull` at GitHub's
  main, the four remotes, no credential at rest, one stress test by `wk test` and by upstream's script against the
  Xcode build, `git-webkit --help`, pueue by hand, the workspace removed, nothing left and nothing to reclaim.
- **Heat, seen during that `mac-release`:** four minutes in, `sudo powermetrics --samplers thermal,cpu_power -n 1`
  said `Current pressure level: Heavy`, the P cluster at 2077 MHz and later 1920 MHz, 6 to 7 W, while `pmset -g
  therm` still printed its three "No ... has been recorded" notes. So on this Mac throttling is read from
  powermetrics (root), not from pmset; before the build it said `Nominal`.
- **M6: `wk build m3a mac-debug --detach`, killed 20 s after its first compile** (one `xcodebuild`, nine `clang`):
  1 s after `wk build m3a --kill` four `clang` were left, at 2 s none, and none of `xcodebuild`, `swift-frontend`
  or the build service to 30 s; `wk status` says `killed`. No guard is needed on a Mac.
- **M8, typed in a login shell on tolken:** `wk enter m3a -- git push --dry-run fork HEAD:refs/heads/x` exits 0 in
  18 s, the first person's shell running git-webkit's setup first ("Setup succeeded!", `webkitscmpy.setup` true);
  the push went to `https://github.com/justinmichaud/WebKit.git` with the session's token. The fresh Mac's keychain
  holds no `github.com` login (`security find-internet-password -s github.com`: not found), so "never asks the
  keychain" was not put to a keychain that holds one.
- **From ante, wk's own commands reach a tolken workspace:** `wk ls` names `m3a` on tolken, `wk status m3a` prints
  its tasks, `wk doctor m3a` its rows, `wk --dry-run zed m3a` would open
  `ssh://jmichaud@tolken/Users/jmichaud/wk/ws/m3a/src`.
- **M7, in `m3a`:** `wk build m3a mac-debug` 2229 s (build-webkit: 37m:07s; thermal pressure `Nominal` before,
  `Moderate` after) and, straight after it, `mac-release` 2718 s (`Moderate` before, `Heavy` after; the check's own,
  from rest, was 40m:56s): the same build is some four minutes slower started hot. `wk test m3a --preset mac-release --
  fast/dom/ChildNode-after.html fast/dom/ChildNode-before.html`, typed over ssh: "All 2 tests ran as expected", exit
  0 in 10 s, WebKitTestRunner starting in the logged-in session with nothing asked.
- **An agent's whole turn, in `m3a`:** `wk ai claude m3a -- -p <a task> --dangerously-skip-permissions`, 28 s, exit 0:
  Claude added a line to `Source/JavaScriptCore/jsc.cpp`, ran `wk build m3a jsc-release` (exit 0), `wk run m3a
  --preset jsc-release -- -e "print(6*7)"` (42), and its `git push --dry-run fork` was refused (128, "credential
  helper ... told us to quit"). `wk enter m3a` on a terminal (`ssh -tt`) is zsh in the checkout with the logins.
- **M5: `sudo shutdown -r now`, and nobody at its screen.** ssh from ante answered 37 s later; `/dev/console` is
  `jmichaud`'s (automatic login reached the desktop by itself), `launchctl print gui/501/wk.pueued`: a LaunchAgent,
  running; `wk status` typed from ante lists the tasks of before; the Metal toolchain is `installed` again (mounted
  under a new name); `SleepDisabled 1`, Spotlight off, and a `jsc-debug` build and `wk run` work.
- **What macOS wrote back at that restart: `AutomaticCheckEnabled`.** `wk doctor` after it: `MISSING updates not
  off: AutomaticCheckEnabled`. `/Library/Preferences/com.apple.SoftwareUpdate.plist` was rewritten at 13:39, the
  minute of the start, without the key (`softwareupdate --schedule`: "Automatic checking for updates is turned
  on"), and `LastSuccessfulMSUScanDate` is that minute: it asked Apple at once. `AutomaticDownload`,
  `AutomaticallyInstallMacOSUpdates`, `ConfigDataInstall`, `CriticalUpdateInstall` and the App Store's `AutoUpdate`
  still read 0. As M2 says, the key is taken out of the list (the role's shim of `defaults` now loses it as the Mac
  does): the Mac asks what there is at each start, which Track Q's rest after a login has to cover, and fetches
  none of it.
- **Setups 7 and 8 (92c98f6c), after that restart:** exit 0 with `changed=3` (wk's checkout, the agent's
  instructions and `env.sh`, each another commit's of the day), then `ok=55 changed=0`; `wk doctor`: every row ok,
  `updates` among them.
- **Check 3 (92c98f6c), `wk machine check tolken` on alce: exit 0,** `ok=24 changed=10 failed=0`, the day's step of a
  workspace of another repository among them.
- **`wk rm m3a`:** with no terminal and no `--yes` it declines (exit 4, "not asked: there is no terminal"); with
  `--yes` the 87 GB (four builds) are gone in 32 s, the name is released (`wk ls` on ante no longer has it), no task
  of it is left, and `wk gc` has nothing to reclaim.
- **M4 is not done: check 4, `wk machine check tolken --from ante`, exit 2 at its first step,** `ssh -o
  BatchMode=yes tolken ...` typed on ante: "tailnet policy does not permit you to SSH as user "justinmichaud"".
  ante's `~/.ssh/config` is its last setup's and names the erased install's login; nothing of tolken's or the
  check's is at fault. `wk machine setup ante`, then the check again, is what is left (it was not run here: ante's
  setup checks out the checkout this was written in).
- **What Track Q takes from this day.** Throttling is not in `pmset -g therm` on this Mac: read `sudo powermetrics
  --samplers thermal -n 1` ("Current pressure level": `Nominal`, `Moderate`, `Heavy`), which needs root, and Q's
  rule for a void leg is to be written in its words. A whole-port build reaches `Heavy` in four minutes and the P
  cluster falls to about 2 GHz; around the `jsc` builds of one to three minutes pmset said nothing and
  powermetrics was not read. How long `Heavy` takes to fall back was not measured (Q5).
  A restart is followed by Apple's update scan and a load average of 48 in its first seconds. WebKitTestRunner
  starts from an ssh command in the logged-in session with nothing asked; MiniBrowser and `run-benchmark` were not
  started. Q2 needs a workspace with `jsc-release` (3 minutes) and `mac-release` (41 minutes from rest). The
  conditions of the day: on its charger, held at 80%, Wi-Fi (`en0`), macOS 27.2.1 (26B131), Xcode 27.2 (27B52),
  Metal toolchain 27B47.

## A workspace of any git repository, 2026-12-02 (d914d824 to ab84d7a9; in code, nothing run on a server)

- **What the person asked:** "I should be able to make a workspace for any repo, not just webkit", for
  `git@github.com:justinmichaud/jspi-tests.git`; and decided: private repositories never, the SDK container on
  Linux, `wk rm` warns of a dirty tree and unpushed commits, a jsc is run by hand, any host by its ssh address and
  never an `https://` one.
- **In code:** `wk new <ws> <repo>` (a plain clone, no mirror, origin alone); which repository a workspace is of
  read from its origin at each command; `wk build`, `wk run` and `wk test` refusing another repository's; `wk
  enter` with no git-webkit setup there; the `mirror`, `remotes` and `git-webkit` doctor rows in the webkit lane;
  `wk sync <ws>` leaving the mirror alone; `wk ls` on a server naming the origin; `wk rm`'s question naming files
  not committed and commits on no remote, for every workspace; the agents' instructions; a step of `wk machine
  check`.
- **Origin is the HTTPS address** of the host and path typed. Read in the code before choosing:
  wk's ssh line forwards no agent (`lib/wk/core/machine.py`, `SSH`; no `ForwardAgent` or `-A` anywhere in `lib/`
  or `ansible/`), no server holds a key, and `env.sh` rewrites a push alone (`pushInsteadOf`), so an origin kept
  as typed could be pushed to and never fetched. A push to GitHub from `wk enter` then goes with the session's
  token through the helper there is. A host that is not GitHub was first fetched the same way, with no login;
  the person then decided it is refused (the next section).
- **Measured on ante (git 2.47.3), from a shell that holds the logins:** `git ls-remote
  https://github.com/justinmichaud/jspi-tests.git` with the prompt off and `-c credential.helper=` answers its
  `main` with no login: the repository is public. An absent repository asked the same way ends "could not read
  Username for 'https://github.com': terminal prompts disabled"; with a helper configured as `env.sh` configures
  one and without the empty `-c`, GitHub was asked with the helper's answer ("Invalid username or token"). So the
  empty helper on the command line is what keeps a session's token out of a clone.
- **Proven on ante:** `./wk selftest`, 921 tests, 46 skipped (879 before). The real git runs the clone line on a
  local repository, is refused a login a person's shell would have answered, and answers `wk rm`'s two readings
  in a clone (a fresh one loses nothing; a commit a remote branch holds is not counted; one on no branch is). A
  checkout made from a real mirror reads as WebKit's. The check's new step is typed against a `wk` of the test's.
- **Not proven, each waiting for a deploy** (PLAN.md, Track O): `wk new jspi
  git@github.com:justinmichaud/jspi-tests.git --on tolken` and on moose; its container under `wk.slice`; `wk
  enter`, Zed's terminal, `wk ai claude` and a person's dry-run push in it; a repository that needs a login
  refused on a real server; how long `git status --porcelain` takes in a WebKit checkout before `wk rm` asks;
  `ansible/check.yml` parsed by a real Ansible (ante has none, and no jinja2 to evaluate the expression that
  makes the ssh address) and run.
- **What changed for a workspace of WebKit:** `wk rm` now reads git twice before it asks; `wk doctor <ws>` lists
  `remotes` and `git-webkit` before `workspace`; `wk ls` on a server has a fifth column; a checkout whose origin
  somebody set to another address is no longer WebKit's to wk (`wk build` refuses it, where `wk doctor` used to
  call its `remotes` missing).
- **12025f40**, another agent's STATUS commit made in this checkout meanwhile, took `wk rm`'s code with it
  (`lifecycle.unsaved`, the question, the tests' clean tree); 151dd766 is its tests and says so.
- **Seen twice in some twenty runs of the suite, not looked into:**
  `test_creds_injector.TestInjectorEndToEnd.test_any_other_host_is_tunnelled_untouched` timed out reading its echo
  (41 s runs), and passed alone and on the next run.

## GitHub alone, and a host is one entry, 2026-12-02 (7c01507a, 97ac48c0; in code, nothing run on a server)

- **The person decided O9:** "Refuse non-github hosts for now, but make it easy to add a new kind of host credential
  in the future." `wk new <ws> <repo>` now refuses a repository on any host but GitHub before the name is reserved,
  saying wk holds a login for GitHub alone.
- **The table:** `lib/wk/creds/rules.py`, `HOSTS`, one `Host` each: its name, its host, the Rule of its account's
  name and of its token (the store's name, what it is, its check and its live probe) and the session's variables
  that hold each. Derived from it and written nowhere else: the hosts `wk new` accepts (`repo.origin`), `env.sh`'s
  credential helper and `pushInsteadOf` (`human.https_push`), what `POST /logins` answers, `wk enter` hands over and
  a workstation's `env.sh` exports (`human.env`), what `wk ai` and the workstation's `claude` launcher unset
  (`human.names`), and what `wk key set` and `wk key check` go by (`rules.every`).
- **Nothing changes for GitHub:** the helper's text was compared with the constant it replaces before that went;
  the variables, the store's names and the four git settings are the same, so a server's `env.sh` is byte for byte
  what the last setup wrote.
- **Proven on ante:** `./wk selftest`, 930 tests, 46 skipped. `tests/test_hosts.py` adds an entry no code names and
  runs what is derived: the real git answered with its token and refused by name without, GitHub's token not
  offered to it, a push to its ssh address rewritten to HTTPS, `wk enter`, `wk ai`, `wk key set` and `wk new`.
- **Adding a host later:** one `Host(...)` entry in `HOSTS` with its two Rules (a check of the value's shape and a
  probe that asks the host's API); `wk key set <its user name>` and `wk key set <its token name>` on alce; commit,
  push, and `wk machine setup` of each server and workstation, which writes the helper into `env.sh`. A push needs
  a new `wk enter`.
- **Still GitHub's by name, left so:** the token's probe asks whether it can open a pull request on WebKit (that
  entry's own check); the mirror, WebKit's remotes and `PROJECT` (WebKit lives on GitHub); the workspace's
  clone asks no helper at all, so it needs no entry's login; messages that say "GitHub and Bugzilla login"
  (`api/client.py`, `enter.py`'s and `ai.py`'s help); the controller's own checkout pushing with `github-token`
  (the controller role). `gh` and git-webkit read a host's login from the variables the entry names, so a host
  whose tools read others names them there.
- **Not proven:** nothing here ran on a server; a second real host has never been added.

## Igalia's GitLab, and a login for a clone, 2026-12-02 (cddf0d2d; in code, no token exists and nothing ran on a server)

- **The person asked:** "Add support for igalia.com hosts: ssh://git@gitlab.igalia.com:4429/jmichaud/comcast-2026-jsc.git
  is one example".
- **Measured, with no login, 2026-12-02:** from ante, `git ls-remote
  https://gitlab.igalia.com/jmichaud/comcast-2026-jsc.git` with the prompt off ends "could not read Username for
  'https://gitlab.igalia.com'", and the same request by curl is `401`, `www-authenticate: Basic realm="GitLab"`, with
  GitLab's `x-gitlab-meta` header: git over HTTPS is served on 443 and the repository is not public (or is absent:
  GitLab answers both alike). `GET /api/v4/user` and `/api/v4/personal_access_tokens/self` answer `401
  {"message":"401 Unauthorized"}` with no token and with a made-up one. `ssh -p 4429 git@gitlab.igalia.com` answers
  "Permission denied (publickey,password)": ssh is there on 4429. From moose and tolken, `curl -sI
  https://gitlab.igalia.com/users/sign_in` is `HTTP/2 200`: both servers reach it. The name resolves to
  `fanzine-balancer.igalia.com`. No other git host of Igalia's was looked for or added.
- **Read in GitLab's documentation the same day:** beside a personal access token, git over HTTPS takes "any string
  that is not empty" as the user name; `read_repository` clones and fetches, `write_repository` pushes, `api` grants
  both; a token is asked about itself at `GET /personal_access_tokens/self` (header `PRIVATE-TOKEN`); the prefix
  `glpat-` is a default an instance may change. Which scopes that request needs the page does not say: where this
  instance refuses it to a repository-only token, `wk key set` stores the token and says it is unverified.
- **In code:** the entry `Igalia GitLab` in `HOSTS` (`gitlab.igalia.com`, ssh port 4429, `igalia-gitlab-token`,
  `GITLAB_IGALIA_COM_TOKEN`, no account's name); the table carries the port and an optional account's name; `wk new
  <ws> <repo>` and `wk sync` of a repository that is not WebKit's ask the controller for the person's logins and run
  git with each host's helper on its own line and the logins as its environment; an agent's ask for nothing.
- **One rule, not one per host:** every such clone and fetch may be answered a login. For GitHub that changes
  nothing a person can reach: the token is a classic one of scope `public_repo`, which reads no private repository.
  It does mean `wk new <ws> <repo>` now asks the controller (`POST /logins`) where it did not; a controller that
  does not answer is said and the clone goes on with no login.
- **Proven on ante:** `./wk selftest`, 943 tests, 46 skipped; three of them fail at this commit for another agent's
  work in flight (the samply role's move, whose two renames this commit took with it by mistake: they were staged
  in the shared index). `tests/forge.py` is a git host on this machine over HTTPS whose `private/` asks for a
  login: the real git, typed by `lifecycle.make` and `fetch_other`, clones and fetches with the token, leaves it
  in no file under `.git` and not in the environment, is refused in the same checkout with none, and an agent's
  commands reach the public half alone.
- **Not proven until the person stores a token:** that this GitLab takes the user name `wk` beside the token; that
  `/personal_access_tokens/self` answers a token of the two repository scopes; the real clone on moose and tolken;
  a push from `wk enter`; `wk rm`'s question and `wk ls` there (the same code as any workspace's). A server's
  `env.sh` gains Igalia's helper and `pushInsteadOf` at its next setup; until then a push from `wk enter` there
  finds no helper for that host.

## wk samply, 2026-12-02 (08194713, 95d67fd9; in code, deployed nowhere, no jsc recorded)

The person asked: "wk samply should be just like wk run, but collecting a samply profile. It should give the profile
url over the tailnet so it can be accessed anywhere until ctrl c kills the samply server". Everything below was typed
on ante, or over ssh on moose and tolken in a scratch directory under `/tmp` that was removed after; nothing was
installed and no setting changed on either server.

- **samply's releases at the pin (0.13.1, still upstream's latest):** `samply-x86_64-unknown-linux-gnu.tar.xz`,
  `samply-aarch64-unknown-linux-gnu.tar.xz`, `samply-aarch64-apple-darwin.tar.xz` (and an x86 Mac's, a musl one,
  Windows'). Each of the three was fetched on ante and its sha256 is the one in upstream's `sha256.sum`; the Mac's,
  `7597239a...`, is new in `group_vars/all.json`. Each unpacks to `samply-<target>/samply`.
- **Its command line:** `samply record --save-only --output <file> -- <program>` records and serves nothing;
  `samply load --no-open --address <address> [--port <n>] <file>` serves (the port is 3000, or the next free one)
  and prints `Local server listening at http://<address>:<port>`, then
  `https://profiler.firefox.com/from-url/http%3A%2F%2F<address>%3A<port>%2F<token>%2Fprofile.json/?symbolServer=http%3A%2F%2F<address>%3A<port>%2F<token>`,
  then `Press Ctrl+C to stop.` With `--address` the tailnet address, both URLs inside name it. The server answers
  any `Host`, sends `access-control-allow-origin: *`, and 404 without the token. SIGINT ends it with exit 0.
- **On moose (Ubuntu 24.04 arm64):** `kernel.perf_event_paranoid` is 4, and `samply record` exits 1 saying it needs
  1 or lower, on the server and in a container made as wk makes one (`--userns=keep-id`, `seccomp=unconfined`,
  under `wk.slice`) alike: no recording was possible there. The role sets it; nothing was set by hand. `samply
  load --address $(tailscale ip -4)` of a profile copied there listened on `100.113.9.14:3000`, ante fetched it
  (200), and SIGINT left nothing listening. buildbox4 (Debian, shared) says 3 and its sudo asks a password.
- **On ante (Debian 13 x86_64, `perf_event_paranoid` 1, the SDK's image in podman):** in a container made with wk's
  flags, `samply record` of a C program recorded 242 samples in 236 ms, and through `sh -c '... exec'` as `wk run`
  starts jsc it followed the exec. Served by `samply load` outside the container, the program's own frames
  resolved either way (its path is the same on both sides), the container's libc and loader only with the file
  `--unstable-presymbolicate` writes beside the profile (`profile.json.syms.json`: names, files, lines and inlined
  frames). SIGINT to the terminal's group while recording: the program dies, samply saves (1861 samples) and exits
  0. **samply on Linux exits 0 whatever the program's status was** (a program that exits 7: 0).
- **On tolken (macOS 27.2.1, arm64, SIP on, developer mode off):** the release ran as fetched (ad-hoc signed, no
  quarantine) with no `samply setup`, which is for attaching to a running process. `samply record -- ./program`
  recorded (59 samples in 220 ms: about 270 a second, not the 1000 asked); the program's exit status is samply's
  (3). `samply record -- /usr/bin/env FOO=1 ./program` and `-- /bin/sh -c 'exec ./program'` both end `Could not
  obtain the root task`, exit 1, no profile: so `env DYLD_FRAMEWORK_PATH=... samply record -- <jsc>` and never the
  reverse, and a Mac's whole port (run-minibrowser, the system's perl) is refused. SIGINT to the group while
  recording: `Stopping profile.`, saved, exit 0. `samply load --address 100.117.239.37` was fetched from ante (200).
- **The browser, which decided the design.** Run headless on ante against a `samply load` there, the profile of a
  C program with an inlined frame:
  - plain HTTP at the tailnet address, Chromium 156: with nothing granted, the request is refused with
    "Permission was denied for this request to access the `local` address space" (headless can show no prompt);
    with the Local Network Access permission given to `https://profiler.firefox.com` in the profile's preferences,
    `profile.json` and `symbolicate/v5` are both fetched and the call tree shows the program's functions, the
    inlined one too (a screenshot was read). With that check switched off altogether
    (`--disable-features=LocalNetworkAccessChecks`) it is blocked as mixed content: the exemption is the
    permission's.
  - plain HTTP at the tailnet address, Firefox 153 ESR: "Could not download the profile", nothing reaches the
    server. With `security.mixed_content.block_active_content` false it waits (its own local-network prompt, which
    headless cannot answer: inferred); with `network.lna.blocking` false as well, both requests arrive and the
    profile shows.
  - HTTPS at the tailnet's name (a proxy of the test's with a certificate of the test's, Chromium told to accept
    it; `tailscale serve` itself was not run, since it would have a certificate issued for the node): the profile
    loads and **no symbol is asked of the server**. Firefox Profiler's `_shouldAllowSymbolServerUrl`
    (`src/selectors/url-state.ts`, at 568f303c) takes a `symbolServer` only when `isLocalURL` (loopback, the private
    ranges, 100.64.0.0/10, link-local, a name with no dot or ending `.local`) or one of four hosts of Mozilla's,
    and otherwise asks Mozilla's server, which has no jsc. A certificate names neither an address nor a bare name,
    so no HTTPS URL is both trusted by the browser and allowed by the profiler.
  - So: the address, plain HTTP, samply's own URL. It works in Chromium-based browsers after one prompt, in
    Firefox only with the preference above, and **not, by the same rules, in Safari or any iOS browser** (they
    block mixed content and have no such permission: inferred, not tried).
- **ctrl-C.** `./wk selftest test_samply`: the command typed as a real process on a pseudo-terminal, with a samply
  of the test's; `0x03` written to the terminal while the program is recorded ends the program and wk goes on;
  written again it ends the server, wk exits with the recording's code, samply's process is gone and its port
  refuses. Closing the terminal instead (what sshd does when a connection drops) kills both. The real `samply
  load` on a pseudo-terminal: ctrl-C exit 0, a hangup kills it, the port closed each time. And once by hand,
  `wk samply` (a Mac's plain driver, typed on ante) with the real samply and a real program: recorded, served at
  `http://100.87.5.118:3000`, `profile.json` fetched, ctrl-C, exit 0, nothing listening, no samply left.
- **Proven on ante:** `./wk selftest`, 962 tests, 48 skipped. The skipped include the samply role's five
  (`TestWhatProfiles`): ante has no Ansible, so **the role has never been played**, not even against the test's
  shims; its YAML parses.
- **What cddf0d2d holds of this:** the role's two files were moved with `git mv` here, and another agent's commit
  of the index took the bare move; between it and 08194713 the workstation role imported a file that had left.
- **Not proven until it is deployed and typed** (PLAN.md, Track P): the role on moose, tolken and ante; a recording
  on moose at all (arm64, its kernel at 1, in a workspace's container under `wk.slice`); a jsc recorded on either
  server, its JIT frames and, on Linux, its split DWARF (`DEBUG_FISSION`) read by samply; how long
  `--unstable-presymbolicate` takes on a release jsc; the ctrl-C and the dropped connection through a real ssh from
  ante; a Linux port's browser recorded; a real browser's prompt clicked on another device.
- **Left out:** a `wk doctor` row for samply and for the kernel's setting (`wk samply` refuses naming the stage
  for each). `wk samply` without a terminal was refused in 95d67fd9; the next section is its end.

## wk samply without a terminal, and the tailnet's short name, 2026-12-02 (09a52410; in code, deployed nowhere)

- **The person objected** to the refusal without a terminal: "Why does it need a terminal? Agents have used it
  before." **Why it was there:** for the server alone. `samply load` serves until it is interrupted, and with no
  terminal nothing interrupts it: through an ssh with no pty, or under an agent, it would have listened for ever.
  The refusal was put before the recording, which never needed a terminal on either system, and so took the
  recording away with the serving. That was the mistake.
- **Now:** without a terminal the same program is recorded (`podman exec` with no `--tty` on Linux), stdout ends
  `profile <ws>/build/profile.json.gz` and `symbols <ws>/build/profile.json.syms.json`, the exit code is the
  recording's, and no server is started and no tailnet address asked for. Typed in the workspace's own container
  (an agent's session on Linux) the recording is the line `wk run` runs there with samply's words before the
  program's, and podman and tailscale are not asked. On a terminal with no tailnet address (in a container, on a
  shared machine) it is refused before recording, naming `< /dev/null` as the way to record alone.
- **The symbols file on a Mac too:** `samply record --save-only --unstable-presymbolicate` on tolken, typed over
  ssh with no pty and stdin `/dev/null`, recorded and wrote `pre.json.syms.json` with the program's functions, its
  inlined one and its source file. So the flag is on both systems and an agent reads the same two files on either.
  (The scratch directory was removed again.)
- **What an agent is told** (the agents' `CLAUDE.md`): the command, the two paths, and how the two files fit: read
  on ante with a script of twenty lines against a profile recorded in the SDK's container, which gave
  `spin_inner 240` as the self time. The previous tree's instructions (`origin/main:claude/CLAUDE.md`) named `wk
  profile` and no format; its `jsc-marker-trace` skill used the same `--save-only` and presymbolicate, and a
  script of its own to split a trace.
- **The tailnet's short name in the URL, asked by the person, does not work.** `samply load --address moose`:
  "Could not parse address as IpAddr". And with the URL rewritten to a name with no dot that resolves to ante's
  tailnet address (`http://antex:3777/...`, Chromium's `--host-resolver-rules`, the profile directory that had
  fetched the address with the Local Network Access permission given): "Mixed Content ... This request has been
  blocked; the content must be served over HTTPS", and nothing reached the server. Firefox Profiler would take
  such a name for its symbol server; Chromium exempts an address and not a name. The URL keeps the address.
- **Proven on ante:** `./wk selftest`, 964 tests, 48 skipped: the command on a real pipe with a samply of the
  test's (recorded, the two paths last on stdout, exit 5 as the recording's, no `load` ever started), in the
  scripted world on Linux and a Mac, and inside a container with the real container driver.
- **Not proven:** an agent's own `wk samply` in a real workspace, and its reading of a real jsc's two files (PLAN.md,
  P8); JIT-compiled frames are addresses in both files.

## Ansible on the workstation, for the tests, 2026-12-02 (10e03cc5; played on ante the same day)

- **Why:** ante has no Ansible, so `./wk selftest` there skipped every test that plays a role or parses a playbook
  (48 of 964), and each such change was first run on alce from a scratch clone. The person agreed to give ante one.
- **Which:** alce runs Ubuntu's `ansible` 13.1.0 (`ansible --version`: core 2.20.1, jinja 3.1.6, pyyaml 6.0.3;
  community.general 12.1.0 and containers.podman 1.18.0 inside it). Debian 13's own package is 12.0.0 (core 2.19),
  so ante's comes from PyPI: `ansible` 13.1.0, `ansible-core` 2.20.1 and the eight packages they run on, at alce's
  versions where alce has them as Python packages (MarkupSafe 3.0.3, cryptography 46.0.5, packaging 26.0, resolvelib
  1.2.1; cffi 2.1.1 and pycparser 3.12 are PyPI's of the day), each with the sha256 PyPI publishes for the wheel
  of x86_64 and CPython 3.13 (`wk_ansible_wheels`).
- **How:** the workstation role's `ansible.yml`: `python3 -m venv --clear ~/wk/cache/ansible-13.1.0` (apt's
  `python3-venv`, new among the role's packages), `pip install --require-hashes --only-binary :all:` of the pins,
  `ansible-playbook` linked into `~/wk/bin`, and its version asked. The environment is remade whenever `pip freeze`
  there is not exactly the pins. `wk gc` keeps it on a workstation. `wk machine setup` is refused on a workstation
  as before: it is the controller's.
- **Played for real, 2026-12-02 (28cad192):** `wk machine setup ante` on alce, alce's `~/ante-setup-1.log`: exit 0,
  `changed=10`, among them apt's `python3-venv`, the environment, the pinned wheels (pip took the ten at the digests
  given, the first time) and the link; `~/wk/bin/ansible-playbook --version` on ante says `[core 2.20.1]`, `pip
  freeze` there is the ten pins, the environment is 518 MB. The second setup: `ok=53 changed=0`.
- **`./wk selftest` on ante with it: 966 tests, 7 skipped** (50 before), 387 s where it was 34 s. Its first run
  failed the two new tests, both the tests' own mistakes (pip's order of names; where Ansible prints a failed
  task's name), mended in the next commit. Of the seven, five wanted the program `ansible` beside
  `ansible-playbook` (the playbooks' syntax and the autoinstall file's rendering), so the role links both; two are
  zsh's, which ante has not. alce: 966 tests, 5 skipped (its python3 has no `ensurepip`, so the two role tests are
  skipped there by name; zsh's two; one more).

## The injector test that timed out twice in twenty runs, 2026-12-02

- **The cause is the test's, not the injector's.** `test_any_other_host_is_tunnelled_untouched` sends bytes with its
  CONNECT, reads the injector's `200 Connection established` with `read_until(...)[0]`, then reads the echo. The
  first read asks for up to 4096 bytes and the `[0]` drops whatever came after the blank line: when the test's
  thread ran late (a loaded machine), the echo was already in the socket's buffer, arrived in the same read, was
  dropped, and the next `recv` waited its 10 s for bytes already taken. **Shown:** with a 0.3 s pause before that
  read the test timed out every time (11 s), and passes in 1 s with the pause once it keeps those bytes.
- **The fix** is in the test: `established` returns what the read brought after the answer, and `reads` takes what
  is expected next in however many pieces. The websocket test read the same way (over TLS, where a read is one
  record, so it was not seen to fail) and now reads so too. The injector is unchanged.

## A terminal is the input and the output both, 2026-12-02 (found by `wk machine check moose`)

- **What failed:** `wk machine check moose` at 28cad192, twice (alce's `~/moose-check-n1.log`, `-n2.log`), exit 2 at
  the step of a workspace of another repository, which had never run on a Linux server: `test "$(wk enter <ws> -- git
  remote get-url origin)" = <the address>`. Typed by hand over ssh on moose the same script passed.
- **Measured, the same script under Ansible with `set -x`:** `a=$'https://github.com/justinmichaud/wk-tools.git\r'`.
  Ansible's ssh gives the command a terminal (`/proc/self/fd/0 -> /dev/pts/1`), `wk enter` decided by its input
  alone, so `podman exec --tty` ran git on a terminal of its own inside a command substitution, and that terminal
  ended the line with a carriage return. A Mac has no podman in between, which is why tolken's check passed the
  step. A person's `wk run x -- a.js > out` typed on a server at a terminal wrote the same carriage returns.
- **The fix:** `inv.terminal()`, true only when the input and the output are both a terminal, which the hop from a
  workstation already asked; `wk enter`, `wk run`, `wk ai` and `wk samply` ask it. `wk enter <ws>` with its output
  piped and no command is refused as a shell with no terminal is (4).
- **Proven on ante:** `./wk selftest`, 968 tests, 7 skipped.

## A command typed on tolken through ssh always exits 0, 2026-12-02 (wk's line carries the status since 9d7bb791; M4 passes)

- **What was seen:** from ante, `wk build jspi jsc-release` (a refusal) printed its error and exited 0; typed on
  tolken it exits 1. `wk machine check tolken --from ante` (alce's `~/tolken-check-5.log`) then failed at its third
  step for the same reason: `wk zed <ws>` typed through ssh on tolken was refused in the right words with `rc 0`.
- **Measured:** `ssh tolken 'exit 5'; echo $?` says 0 from ante and from alce, with and without `-t`; `ssh moose
  'exit 5'` says 5. Inside one ssh command on tolken a status is right (`zsh -lc "exit 3"; echo $?` says 3). `ps`
  of the command's parent there: `/usr/bin/login -f -pq -h <address> jmichaud /bin/zsh -c <command>`. And `sudo
  /usr/bin/login -f -pq jmichaud /bin/sh -c "exit 7"; echo $?` typed on tolken says 0: macOS's `login` exits 0
  whatever the command it ran exited with.
- **Read in Tailscale's source** (`ssh/tailssh/incubator.go`, main, the same day; tolken runs Homebrew's tailscaled
  1.104.7): its ssh server runs a session through `login` when it is root and finds one, and on macOS for a command
  as for a shell ("login cannot be used to execute commands except on macOS"); it then replaces itself with
  `login`, so nothing of Tailscale's is left to report the status. The tailnet's `ssh-behavior-v1` attribute changes
  `su` and SFTP, not this. No report of it was found upstream (one search). **(Superseded 2026-12-04: it is
  reported, [tailscale#18256](https://github.com/tailscale/tailscale/issues/18256), with a fix in
  [PR #22539](https://github.com/tailscale/tailscale/pull/22539), open and not merged; a Mac is now reached by its
  OpenSSH: "A Mac is reached by OpenSSH on a tailnet port", at the end.)**
- **So, on a Mac server alone, since its reinstall with the open-source tailscaled:** every command typed from the
  workstation or the controller on a workspace of tolken's (`wk build`, `wk test`, `wk status --wait`, `wk run`, a
  refusal) ends 0 there whatever happened; what it prints is right. Typed on tolken itself (Zed's terminal, an
  agent's session, a task) the status is right, and Ansible is not affected (a module's result carries its own
  `rc`: the setup and `wk machine check tolken` typed on alce are as before). DESIGN.md's "the exit code is the
  server's" is false for a Mac until this is settled.
- **Not changed:** nothing in wk. A status carried beside the ssh by wk itself would be a second channel made for
  one server's daemon; the choices are the person's (PLAN.md, M9).
- **The person chose that wk carry it (9d7bb791, DESIGN.md "Shape").** The far end of wk's line to any server is
  now `exec sh -c '<trap ctrl-C; run in the login shell; print ESC ] wk;<nonce>;<status> BEL; exit with it>'`, sent
  each time and installed nowhere; wk strips the sequence from the output (captured, or as it streams, on a terminal
  too) and exits with it. Suite: 976 tests on ante (2 skipped), 976 on alce's scratch clone (5 skipped).
- **Live, from ante (wk's checkout at 9d7bb791), on tolken and on moose alike:** wk's line for `exit 5` says 5
  captured and streamed, `kill -TERM $$` 143, `printf no-newline; exit 3` 3 with the bytes `no-newline`; on a
  pseudo-terminal `printf no-newline; exit 5` says 5 and the terminal shows `no-newline` and no sequence; `echo
  ready; sleep 60` with ctrl-C typed after `ready` says 130, `never` not shown, no `sleep 60` left on either
  server. `wk run nosuchws --on <server> -- -e 1` (a refusal) exits 1 from ante, on a terminal and not, and from
  alce once its checkout had the commit (it was 0 on tolken before). Plain `ssh tolken 'exit 5'` still says 0: the
  person's own ssh is Tailscale's to fix.
- **M4 first waited:** tolken's pueue was building `bench:build:mac-release` (Track Q), and then a Track Q monitor
  (`mon.sh`, powermetrics every 20 s) ran; the check was started once neither was there twice, 2 min apart.
- **The check from a workstation was a second ssh line (dd67dc1d):** `ansible/check.yml` typed each `--from` step as
  its own `ssh -o BatchMode=yes <server> <line>`, whose status a Mac's login turns to 0. Now it is `wk --on <server>
  -- <line>` on the workstation: `--on` with an argv and no command types the argv itself on wk's line. Live from
  ante: `wk --on tolken -- sh -c 'exit 5'` and the same on moose exit 5; the check's third step as the check types
  it, `wk --on tolken -- /bin/zsh -lc 'exec wk "$@"' wk zed nosuchws`, exits 1 with its refusal. Suite: 979 tests on
  ante (2 skipped) and on alce's scratch clone (5 skipped, Ansible's syntax check of the playbook among those run).
- **M4 passes:** `wk machine check tolken --from ante` on alce (checkout at dd67dc1d) exits 0 in 56 min, `ok=31
  changed=11 failed=0 skipped=3` (the share bound and podman, Linux's, and pi, no model endpoint), alce's
  `~/tolken-check-6.log`; it built `jsc-release` and `mac-release`, and its workspace is gone (`wk ls` on tolken:
  `bench`, `jspi`). It ran on tolken between Track Q's runs, so it heated the Mac for that hour.
- **The other ssh lines, left as they are:** the workstation's copy of the seed's mirror (`ssh <seed> tar -cf - ..
  | tar -xf -` under pipefail, workstation role) goes to moose, Linux, whose status is right, and the local tar
  fails on a cut-off stream; the Mac update's wait (xcode role) reads `sw_vers`'s output, not a status; the
  gateway's lines and `wk-tunnel` reach a shared machine through OpenSSH, not Tailscale's server; the BMC console is
  not a server's ssh.
- **Deployed:** published on `rewrite` (alce pushed). The far half is a line sent with each command, so no server
  needs a setup; the near half is wk's checkout on the machine that types the command: ante's and alce's have it.
  Servers that type `--on` to another server get it at their next setup (none was set up). dd67dc1d was
  published the same way; the check needs it on the controller (the playbook) and the workstation (`wk --on`).

## wk samply, live, 2026-12-02 (Track P; the setups are alce's `~/moose-setup-1.log`, `tolken-setup-9.log`, `ante-setup-1.log`)

- **P1.** alce's `./wk selftest` at 10e03cc5: 966 tests, 5 skipped; the samply role's five tests and the playbooks'
  syntax among those that ran. On ante, since its Ansible, the same five run in 38 s.
- **P2, the role on each machine (28cad192).** moose: samply fetched, unpacked and linked, `kernel.perf_event_paranoid`
  written and set (4 before, 1 after, `/etc/sysctl.d/60-wk-samply.conf` there). tolken: samply alone. ante: the
  sysctl file (its kernel was at 1 already). `samply --version` says 0.13.1 on the three, the second setup of each
  says `changed=0`, `wk gc` on each has nothing to reclaim. buildbox4 was not set up (below).
- **P3, jsc recorded on the Mac from ante, on a terminal** (`wk samply bench -- <a script of 6 s>`, typed on a
  pseudo-terminal on ante, so through the real ssh hop; workspace `bench`, `jsc-release` built in 172 s):
  the URL names `http://100.117.239.37:3000/<token>`, printed 8.5 s after the start (2.5 s after jsc ended); ante
  fetched `profile.json` over the tailnet (97 kB of JSON, 0.04 s): 11 threads, 1367 samples on jsc's own in 6.01 s,
  **227 a second where 1000 were asked** (samply on macOS; the same shortfall as measured by hand before). ctrl-C
  returned at once, `pgrep samply` and `lsof -iTCP -sTCP:LISTEN | grep samply` on tolken say nothing. The exit
  code read on ante was 0, which says nothing on a Mac (M9).
- **What the Mac's two files name:** of the samples on jsc's thread, 584 are `JSC::arrayProtoFuncSort`, then
  `fun_18ff62c` and `fun_18ff6c0` (148 and 86: JavaScriptCore addresses samply found no symbol for, its own
  placeholder name), then **JIT-compiled frames as bare addresses with no library** (`0x11f370044`, some 50 samples
  each): 14278 of 14721 weighted samples are named, the rest are the JIT's. The waiting threads' samples carry
  weights, so a reader sums weights by thread, not rows.
- **P4, on moose, failed first: `Failed to start profiling: mmap failed`,** exit 1, in the container and on the
  server alike, for `sleep` as for jsc. **Measured with strace:** samply opens a perf event for each of the 80 cores
  and maps 1052672 bytes (1 MB and a page, 257 pages) for each; the 49th `mmap` is `EPERM`. The kernel's rule: a
  user's perf buffers may lock `kernel.perf_event_mlock_kb` (516) for each core, and the user's own locked-memory
  limit (`ulimit -l`: 8192 kB) on top, once. 80 x 129 pages and 2048 more are 12368 pages, 48 buffers of 257:
  exactly what was seen. So on any machine of more than 16 cores samply cannot record at the kernel's default.
  ante (Debian, fewer cores) never showed it. **The fix is the role's:** `kernel.perf_event_mlock_kb = 1028`
  (`wk_samply_mlock_kb`), in the same sysctl file and told to the running kernel while it is lower; `wk samply`
  refuses a Linux server below it naming the stage, where samply said only "mmap failed".

- **After the role's fix (44a78046; moose's `~/moose-setup-3.log`, `changed=3`, then `-4`, `changed=0`):** `sysctl -n
  kernel.perf_event_mlock_kb` on moose says 1028, and **P4** passes: `wk samply prof -- <the same script>` from
  ante on a pseudo-terminal, in the workspace's container: the URL names `http://100.113.9.14:3000/<token>` 8.0 s
  after the start (2 s after jsc ended: presymbolication of a release jsc is not minutes); ante fetched
  `profile.json` (336 kB of JSON, 0.07 s): 22 threads, **6031 samples on jsc's thread in 6 s, the 1000 a second
  asked**; ctrl-C returns, exit 0, `pgrep samply` and `ss -ltn` on moose show nothing. The symbols file names
  libJavaScriptCore's functions (`JSC::arrayProtoFuncSort` 2396 samples, `llint_call_javascript` 734,
  `vmEntryToJavaScriptWith2Arguments` 298) **with no file or line for them** (207 symbols, none with frames: the
  build's split DWARF is not read; libc's 33 have them), and **JIT frames are bare addresses** here too (3970 of
  6164 samples named).
- **P5, ctrl-C while the program runs:** a script that loops for ever, ctrl-C typed on ante 5 s in: jsc ends, the
  profile is served 0.5 s (moose) and 1.1 s (tolken) later (3318 and 882 samples), a second ctrl-C ends it, exit 0,
  nothing left on either server.
- **P5, the terminal closed instead: both servers kept `samply load` listening,** on moose and on tolken, with
  nothing left on ante. **Why (measured):** wk's ssh shares one connection (`ControlMaster`), and when a terminal
  goes away its ssh client ends but the master stays, and only stops that session's input; OpenSSH's own sshd hangs
  the session up then, Tailscale's ssh server leaves the command running (`ssh -tt <server> 'sleep 312'` through
  the shared connection, the pseudo-terminal closed on ante: `sleep` still there on both; the same with
  `ControlPath=none`: gone on both; and gone once the master was told to exit). The unit suite's hangup test types
  on a local pseudo-terminal with no ssh, which is why it passed. **The fix:** a command on a terminal goes over a
  connection of its own (`-o ControlPath=none` before the shared options, which ssh takes first), so the
  terminal's end is the connection's. After it: the terminal closed while serving, and 3 s later no `samply` on
  moose or tolken and nothing on port 3000; ctrl-C as before.
- **Without a terminal:** `wk samply prof -- <script> | cat` from ante and `wk samply bench -- <script> < /dev/null`
  record and end with the two lines `profile <path>` and `symbols <path>`; nothing is served or left. **Exit codes,
  read on each server** for a script that throws (`wk run` exits 3 on both): `wk samply` exits 0 on moose and 3 on
  tolken, as DESIGN.md says of samply.
- **P6:** `wk samply bench --preset mac-release` on tolken: refused in the words of the code, exit 1. `wk samply
  prof` typed on a terminal inside `wk enter prof` on moose: refused naming `< /dev/null`, exit 1 (its reason reads
  "`tailscale ip -4` said [Errno 2] No such file or directory": the container has no tailscale). buildbox4: not
  typed, it was not set up today.
- **P8, an agent profiles, from ante with no terminal:** `wk ai claude prof -- -p "Profile ... with wk samply and say
  which three functions have the most self time ..."` on moose, 47 s: it ran `wk samply prof -- <script>` in its own
  session (the container), quoted the two last lines, wrote a script of its own and named `JSC::arrayProtoFuncSort`
  2307, `llint_call_javascript` 726, `vmEntryToJavaScriptWith2Arguments` 345, and said 2188 samples are JIT code
  with no symbol. On tolken, 29 s: `JSC::arrayProtoFuncSort` 603, the JIT's unresolved addresses 468,
  `fun_18ff62c` 133. No `samply` was left on either.
- **Not proven:** P7 (the URL opened in a real browser on another device: the person's); a real browser's prompt;
  buildbox4's refusal; a Linux port's browser recorded. **Known and left:** JIT frames are addresses on both
  systems; on Linux JavaScriptCore's frames have names and no file or line; a Mac samples at about 230 a second.

## Zed's terminal with the installed rc, 2026-12-02 (after the setups; no Zed window was opened)

- **moose** (`~/.bashrc` is the link into the checkout at the deployed commit), the line Zed's remote server runs for a
  terminal, typed over `ssh -tt` on a pseudo-terminal from ante, started in a subdirectory of a workspace of the
  agent's own (`cd ~/wk/ws/prof/src/Source && exec env ZED_TERM=true bash -i`; the person's `on-moose` was not
  entered): the first person's shell ran git-webkit's setup ("Setup succeeded!"), then the prompt `prof:ws
  ~/wk/ws/prof/src main $`, `/run/.containerenv` there (the container), `GITHUB_COM_TOKEN`, `GH_TOKEN`,
  `GITHUB_COM_USERNAME` and both Bugzilla variables present (asked by presence alone), `git credential fill`
  answering one password line (counted), `exit` ending the ssh with 0.
- **A task's line there** (`bash -i -c <command>` with `ZED_TERM`): the server's own shell, no `WK_WORKSPACE`, not in
  the container, no token, and `git push --dry-run fork` refused with the helper's new first line, "wk: this shell
  holds no GitHub login, so git is told to stop: push from `wk enter <ws>`, whose shell is given it".
- **tolken, zsh** (`cd ~/wk/ws/jspi/src && exec env ZED_TERM=true zsh -i`): `wk enter`'s line about the logins, the
  prompt `jspi:ws ~/wk/ws/jspi/src main`, `WK_WORKSPACE=jspi`, the three variables asked present, one password line.
- **Not proven:** a terminal opened in Zed's own window, on either server (for the person: `wk zed jspi` or `wk zed
  on-moose`, open a terminal, and the prompt names the workspace).

## A workspace of any git repository, live, 2026-12-02 (Track O; servers at 28cad192, then 44a78046)

- **O1.** alce's suite parses `check.yml` with its new block (966 tests, 5 skipped, at 10e03cc5).
- **O2, from ante:** `wk new jspi git@github.com:justinmichaud/jspi-tests.git --on tolken`: 2.6 s, "cloning ... from
  https://github.com/justinmichaud/jspi-tests.git, its origin: over HTTPS", ready. `wk ls --on tolken` shows the
  HTTPS origin, `wk enter jspi -- git remote -v` is origin alone, `wk doctor jspi` is the one row `workspace
  ready`, `wk sync jspi` says "fetching every remote in jspi" and no mirror line. **The workspace `jspi` is left
  on tolken for the person.**
- **O3:** `wk enter jspi -- git push --dry-run origin HEAD:refs/heads/wk-check`: "* [new branch] HEAD -> wk-check",
  exit 0 on tolken. `wk --dry-run zed jspi` on ante would open `ssh://jmichaud@tolken/Users/jmichaud/wk/ws/jspi/src`.
  `wk ai claude jspi -- -p "Reply with exactly: OK"`: `OK`, 5.7 s. An agent asked to run the same dry-run push:
  exit 128, "wk: this is the session of an agent (claude), which is given no GitHub login: a push is the person's".
- **O4:** `wk build jspi jsc-release`, `wk run jspi -- -e 1`, `wk test jspi` and `wk samply jspi -- -e 1`: each "jspi
  is a workspace of https://github.com/justinmichaud/jspi-tests.git, and `wk <command>` is for WebKit's alone: `wk
  enter jspi -- <command>` ...", exit 1 typed on tolken (0 read on ante: M9); `wk status jspi`: no tasks.
- **O5, on moose:** `wk new jspi-linux <the same address> --on moose`, 3.6 s; `podman container inspect
  wk-jspi-linux`: `CgroupParent` `wk.slice`, memory 125735796736 (the `limits` file's 119911 MB), as the WebKit
  workspace's; in `wk enter jspi-linux`, `LD_LIBRARY_PATH=$B/lib $B/bin/jsc -e "print(6*7)"` with `$B` another
  workspace's `build/JSCOnly/Release` prints 42. `jspi-linux` is left on moose too.
- **O6, a repository that is not there** (`git@github.com:justinmichaud/no-such-repository-wk.git`), typed from
  ante: 1.7 s, "remote: Repository not found", then "this command held the GitHub login: `wk key check` ... the
  repository may be one it cannot read" and how to remake it; `wk ls` on the server says `broken`; `wk rm nope
  --yes` removes it and ante no longer lists the name. The words are those of the day's later design (a clone may
  be answered a login), not PLAN's older "wk clones a public repository alone". Typed inside `wk enter jspi` on
  tolken: the same, exit 1. **Typed inside `wk enter prof` on moose it is refused before anything (4): "the
  controller, alce, did not answer (`tailscale ip -4 alce` said [Errno 2] ... 'tailscale')"**: a workspace's
  container holds no tailscale, so `wk new` typed in one, an agent's on Linux among them, reserves nothing. Left
  as found; the message blames the controller for what the container lacks.
  An `https://` address: refused with the ssh one to type, exit 1, nothing reserved.
- **O7:** in a WebKit workspace with one file edited and one commit on a new branch, `wk rm <ws>` on a terminal
  from ante asks "remove workspace prof on moose, with its checkout and its build, and with them 1 file not
  committed and 1 commit on no remote (wk-o7)? [y/N]"; answered n: "declined: nothing is changed". The same on
  tolken for `bench`. `git status --porcelain` in the checkout: 1.2 s on moose, 1.9 s on tolken.
- **O8:** `wk machine check moose` on alce at 44a78046, alce's `~/moose-check-n3.log`: exit 0, `ok=26 changed=10`,
  the step "It is that repository's checkout ..." ok, `wk gc` after: nothing to reclaim. (Its two runs before the
  terminal's fix failed at that step: the section above.) tolken's check with the step passed at 92c98f6c in the
  morning (check 3) and was not run again at this tree: it is 50 minutes of a whole-port build on the machine
  Track Q measures.
- **O9:** `wk new nope git@codeberg.org:forgejo/forgejo.git --on moose`: "is on codeberg.org, and wk holds a login
  for GitHub and Igalia GitLab alone", exit 1, and `wk ls` on ante has no `nope`.
- **O11 not done:** the controller holds no `igalia-gitlab-token` (`wk key check`: absent).

## run-benchmark on the fresh Mac needs pyobjc, 2026-12-02 (Track Q; in code, then the setup below)

- **Seen:** the first Speedometer 3 leg on tolken (`run-benchmark --plan speedometer3 --browser minibrowser --platform
  osx --build-directory ~/wk/ws/bench/build/Release/Release`, started from ssh under `nohup`) ended 6 s in, at its
  first iteration, before any browser: `ModuleNotFoundError: No module named 'objc'`, in
  `osx_browser_driver.py` `_terminate_processes` (prepare_env closes the browsers through AppKit).
  `webkitpy/autoinstalled/pyobjc_frameworks.py` begins with a bare `import objc`, and autoinstalls Cocoa and Quartz
  at the version pyobjc-core says only after it: pyobjc-core is expected on the python3. Xcode 27.2's python3
  (3.9.6) holds none. The previous tree installed 11.1 of the three into the user's site-packages
  (`bench/mac-pyobjc.sh` on origin/main).
- **The fix is the setup's** (the xcode role's `pyobjc.yml`): pyobjc-core, pyobjc-framework-Cocoa and -Quartz
  11.1, the cp39 universal2 wheels pinned by sha256 in `group_vars/all.json` (`wk_pyobjc_wheels`, digests read from
  PyPI's JSON the same day), installed by `/usr/bin/python3 -m pip install --user --require-hashes --only-binary
  :all:` while `pip freeze --user` lacks a pin, and proven by importing `objc, AppKit, Quartz`. Two tests play the
  task file with a real Ansible against a python3 of the test's (`./wk selftest pyobjc`: 2 tests; `./wk selftest
  test_provision`: 191 tests, OK on ante).
- **Also found:** a `mac-release` build's products are at `<ws>/build/Release/Release` (where `MiniBrowser.app`
  is), not `<ws>/build/Release` as PLAN's Track Q line says.

## O11 begun: the token is stored, and the controller's API predates it, 2026-12-02 (not passed)

- **The token:** `igalia-gitlab-token` is in alce's store; `wk key check` says "gitlab.igalia.com accepts it, with
  read_repository, write_repository, until 2027-01-01". The probe (`/personal_access_tokens/self`) answers a token of
  the two repository scopes. **It expires on 2027-01-01**: watch `wk key check` in December and store a new one before.
- **`wk machine setup moose`, typed on alce** (`~/moose-setup-o11.log`): exit 0, `ok=52 changed=1` (the checkout).
  moose's `env.sh` already held Igalia's helper and `pushInsteadOf` (from the O8 setup); no token is written there.
- **`wk new igalia-o11 ssh://git@gitlab.igalia.com:4429/jmichaud/comcast-2026-jsc.git --on moose`, from ante:** exit 1
  in 1.5 s. The session's logins were GitHub's and Bugzilla's alone, no `GITLAB_IGALIA_COM_TOKEN`, so the helper
  refused ("this shell holds no Igalia GitLab login") and the clone ended; `wk ls` said `broken`, `wk rm igalia-o11
  --yes --on moose` removed it.
- **Why:** alce's `wk-api` has run since 2026-12-01 08:45 and serves 5b1e3a3e (`~/wk/api-commit`), which predates the
  entry (cddf0d2d): `POST /logins` answers from the `HOSTS` it loaded then. The controller role restarts `wk-api` when
  the commit changes; `wk --dry-run machine setup alce` on alce shows that and nothing else (`changed=2`: the
  recorded commit and the unit's restart; the injector untouched). PLAN O11 named the setup of the servers and of
  ante, not of the controller. The setup of alce was not run (not authorised in that session): it is the next step,
  then the clone again.
- **Not proven:** the clone, `wk sync`, a push from `wk enter`, the token absent from `.git`, the agent's refusal,
  whether GitLab takes the user name `wk`.

- **The setup that gave it (alce's `~/tolken-setup-10.log`, which overwrote an older log of that name: the newest
  before it was `-12`; then `-13`):** exit 0, `changed=5` (the pyobjc block's four, and wk's checkout), then
  `ok=61 changed=0`. On tolken `pip freeze --user` says `pyobjc-core==11.1`, `pyobjc-framework-Cocoa==11.1`,
  `pyobjc-framework-Quartz==11.1`, in `~/Library/Python/3.9/lib/python/site-packages`.

## Track Q on tolken, 2026-12-02 evening (Q2, Q3, Q5; tolken at macOS 27.2.1, on its charger at 80%, Wi-Fi): VOID, the lid was closed

**Void (2026-12-03):** the person says tolken's lid was closed through every leg below, which changes how the
fanless case cools, what the display does and the clamshell state the system runs in. Q2(a)'s three runs and Q5's
heat figures are kept as they were measured, and are not the Mac's noise floor or its rest: none of them counts.
PLAN's Track Q now voids a leg unless the lid is open before and after it (`wk doctor`'s `lid` row, below).

Workspace `bench` (WebKit 39d44ee622db), its `jsc-release` (`build/cmake-mac/Release`) and a `mac-release` built
for Q2(b) in 43m42s (build-webkit's words; task 1, 20:23 to 21:07). Scripts and every raw file are on tolken in
`~/wk/ws/bench/build/q/` (`q2a*.sh`, `leg.sh`, `probe.sh`, `mon.sh`, `short.js`, `windows.swift`), started under
`nohup` or as pueue tasks (by hand: `~/wk/cache/pueue-4.0.5/pueue --config ~/wk/pueue/pueue.yml add ...`), never in
the foreground of an ssh; every result was read from its log (M9). The thermal pressure is powermetrics' (PLAN Q).

**Q2(a): `run-jsc-benchmarks` of the one `jsc-release` as `a` and as `b`** (SunSpider, SunSpider-CompileTime,
V8Spider, V8Spider-CompileTime, TailBench, SlowMicrobenchmarks; `--outer 20`; one gc() between samples). Per-round
spread is the sd of the 20 rounds' values over their mean; "resolved" is the 95% half-width of the per-round b/a
difference (t, 19 degrees).

| run | started, how | took | pressure before/after | scaled result a / b | per-round sd a / b | b/a | resolved |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 19:18, the previous agent's (`q2a.sh`; how it was started is not recorded) | 607 s | Nominal / Nominal | 13.126 / 13.135 | 0.54% / 0.64% | +0.07% | 0.43% |
| 2 | 22:32, `nohup` from ssh (jsc at priority 20) | 703 s | Nominal / Nominal | 15.084 / 15.137 | 2.20% / 1.57% | +0.35% | 1.15% |
| 3 | 22:49, a pueue task (jsc at priority 37) | 598 s | Nominal / Nominal | 12.948 / 12.939 | 0.31% / 0.33% | -0.07% | 0.21% |

- By suite, runs 1 and 3: per-round sd 0.25 to 2.0% (SlowMicrobenchmarks tightest, V8Spider loosest), resolved
  0.16 to 1.5%. Of the report's 108 benchmark lines, "definitely" (the script's significant) says nothing in runs
  1 and 2 and one line in run 3 (`earley-boyer`, "definitely 1.0078x faster", A against A: a false positive).
- **Run 2 was 15% slower in every suite at once** (SunSpider 1.641 against 1.421 and 1.403 ms, TailBench 178 against
  159 and 156) and four times as noisy, at Nominal before and after, with nothing at the top of `top` at either end.
  Not explained. Ruled out afterwards: the launch path (`short.js`, one thread, gives 455 ms from ssh at priority 20
  and from pueue at priority 37 alike; a 4-round SunSpider and V8Spider run gave 1.394 and 1.386 ms, 10.52 and 10.52
  from `nohup` and from pueue, 15 minutes after run 2); the P cluster read 3.9 to 4.1 GHz through run 3. What
  preceded run 2 and no other: two Speedometer legs of a freshly built MiniBrowser (their first launch of
  WebKit.framework from this build) and a setup. Run 3 sampled `top` every 30 s and caught `runningboardd` 52% and
  `PerfPowerService` 39% of a core once; it still had the lowest spread. So a run is to be read with its neighbours:
  an episode like run 2 is not seen from its two ends, and a whole run of 10 minutes can shift by 15%.
- **`top -l 1` reports 0.0% for every process** (the previous agent's run 1 state); `top -l 2 -s 1`'s second sample
  is what is read now. Always present, never off: WindowServer 8 to 9%, `WallpaperAerialsExtension` 6% (32 CPU
  minutes in 9 hours), kernel_task 5%, VTDecoderXPCService 3% (below).
- The previous tree's figures beside: run-to-run sd 1.4% Speedometer, 0.97% JetStream, 3.5% MotionMark; Speedometer
  per round 0.36 to 0.40%. The jsc shell's per-round 0.31 to 0.64% (runs 1, 3) is the same order; run 2 is not.

**Q2(b) and Q3: blocked, the screen is locked.** `ioreg -n Root -d1`: `CGSSessionScreenIsLocked` true, locked at
14:04:20, 25 minutes after automatic login at 13:39; `sysadminctl -screenLock status`: "screenLock delay is
immediate". The windows on screen (a program of the agent's that lists owner, layer and size through
`CGWindowListCopyWindowInfo`, which needs no consent; no screenshot was taken): loginwindow's two at layers 2001 and
2004 over the whole display, a `UserNotificationCenter` panel of 410x368 at layer 8 (its process started 13:39:24,
at the login; what it says cannot be read without a consent, and the log did not say who asked for it), the menu
bar, and `lsappinfo front` says loginwindow. The aerial wallpaper animates behind the lock (above).
- **A Speedometer 3 leg started from ssh under `nohup`** (`leg.sh`, plan's count 4, `--diagnose-directory ''`):
  run-benchmark closed MiniBrowser and the Dock (its own step, "Closing all processes with name Dock"), started its
  HTTP server and MiniBrowser; MiniBrowser's window appeared at 776x608 (not the screen's size the driver writes to
  its defaults), behind the lock, and never in front. Its three WebContent processes used 0.1 to 0.2 s of CPU in
  ten minutes; at the plan's 600 s: "Timeout alarm was triggered", exit 1, and MiniBrowser left running.
- **The same as a pueue task** (pueued is the login session's launchd agent; `probe.sh`, one iteration, 150 s): the
  same, to the CPU second. So both ways reach the session's window server, and neither page ran while the screen
  was locked: that a locked screen is what stops it is likely (WebKit holds an occluded page's timers and animation
  frames) and unproven until a leg runs unlocked.
- `--diagnose-directory ''` skips the failure's `screencapture` ("Diagnose directory is not specified, will skip
  diagnosing"), so no Screen Recording consent was asked. No panel was raised by either leg.
- **For the person (M-P, step 2), at tolken's screen:** unlock it; System Settings, Lock Screen: "Start Screen Saver
  when inactive" Never and "Require password after screen saver begins or display is turned off" Never (the lock
  at 14:04 says one of them was not); read and dismiss the `UserNotificationCenter` panel, and say what it asked;
  Wallpaper: a still picture, not an aerial (6% of a core, always). Then Q2(b) and Q3 can run, from ssh or pueue.

**Q5, heat.** `mon.sh` read, every 20 s, the pressure level, the P cluster's frequency and the CPU's power
(powermetrics' `thermal,cpu_power`, a 1 s sample), the load, and every third line ran `short.js` once: a jsc script
of fixed work (a loop of arithmetic, a sort of 1.5 million numbers, string building, a Map), 2 iterations thrown
away and the median of 8 printed, some 450 ms each, run with `bench`'s `jsc-release`. At rest it says 448 to 453
(five in a row at 20:20: 448, 450, 451, 450, 453; one thread, priority makes no difference, above).

| after | build took | `Moderate` / `Heavy` from its start | `Nominal` after its end | `short.js` after its end (rest 448 to 453) |
| --- | --- | --- | --- | --- |
| `mac-release` (bench, warm tree, 10 jobs) | 43m42s | 3m31s / 3m54s, then `Heavy` to the end (the P cluster at 1.7 to 2.0 GHz, 4.6 to 5.3 W) | 37 s | 472 at 1.3 min, 467 at 4.5, 461 at 5.7, 457 at 6.8, 455 from 9.5 to 12.6 min |
| cold `jsc-release` (a new workspace `heat`, ccache empty) | 178 s (M3a: 162 s) | none / 2m11s | 44 s | 467 at 1.2 min, 464 at 2.3, 461.5 at 3.5, 456 at 4.6, 455.6 at 5.8, 453.6 at 7, then 451 to 454 to 18.5 min |

- **The pressure level is no sign of rest:** it is `Nominal` within 45 s of either build, while a short benchmark is
  still 4% slow, and is 1% slow five to seven minutes after a jsc build and over 12 minutes after a whole-port one.
  The plan's 60 s of rest before a leg is too little after a build: a leg after a jsc build waits 8 minutes, after a
  whole-port build 15 (and a check of `short.js` against its rest says when). The pressure stays the leg's void
  rule (a leg that crosses `Moderate` is void), not its start signal.
- During the `heat` build's first minutes the CPU said 100 to 240 mW at rest after it (23:07 to 23:12), 30 to 40 mW
  from 23:13: something of the system's ran for five minutes after the build (not identified).
- **Speedometer legs in a row before the score drifts: not measured** (Q2(b)'s lock). `heat` was removed (`wk rm
  heat --yes`); `bench` is kept for Q2(b) with both builds.

**Q4, without a person or a screen:** nothing adopted. Bluetooth off (no command-line tool of the system's for it),
Wi-Fi off with Ethernet (a cable), brightness (MotionMark, at the screen), and `sshd-keygen-wrapper` under Developer
Tools (a GUI step) each need the person. `kern.maxvnodes` acts on builds and git, not on a benchmark's spread, and was
not measured. A fixed 120 s rest: Q5 says rest is measured in minutes after a build; between legs it waits for
Q2(b). **One measure found for the list:** the aerial wallpaper's extension and its video decoder take 9% of a core
at all times (`WallpaperAerialsExtension` 6%, `VTDecoderXPCService` 3%, beside WindowServer's 8 to 9%), a still
picture is the person's choice in System Settings (above).

## tolken's screen: no screen saver, no password to wake it, a still desktop; the panel since the login, 2026-12-02

- **Read on tolken first** (screen locked since 14:04, as above): `defaults -currentHost read com.apple.screensaver`
  holds no domain, so macOS's default idle time (1200 s) started the screen saver 20 minutes after a login that left
  the session idle, and `sysadminctl -screenLock status` says "screenLock delay is immediate", which locked it at
  once. `pmset`'s `displaysleep 0` was already the setup's. The desktop: `~/Library/Application
  Support/com.apple.wallpaper/Store/Index.plist` names the `default` provider for desktop and screen saver alike
  (linked), NSWorkspace says `file:///System/Library/CoreServices/DefaultDesktop.heic`, and
  `WallpaperAerialsExtension` had used 36 CPU minutes and `VTDecoderXPCService` 18 since 13:39 (7% and 3% of a core).
- **In code (the xcode role's `screen.yml`, after `pyobjc.yml`):** the screen saver's `idleTime` 0 for this Mac
  (`community.general.osx_defaults`, `host: currentHost`, the user's); `sysadminctl -screenLock off -password -` with
  the store's `mac/<machine>/password` on its standard input (`no_log`), where the status does not say
  `wk_screen_lock_off` and the controller holds the password, then the status read back and the task failed unless it
  says it; and the desktop set to `wk_wallpaper` (`/System/Library/Desktop Pictures/Solid Colors/Black.png`) through
  AppKit's `NSWorkspace` by `roles/xcode/files/wallpaper.py`, run with the user's python3 and pyobjc, which sets each
  screen showing another picture and reads every screen back. `wk doctor`'s new `screen lock` row reads the idle time
  and the status. A wrong password, tried by hand with `sysadminctl -screenLock off -password -` and a wrong one on
  its standard input, exits 239 with "### MKBDeviceSetGracePeriod error -17" and changes nothing: so the option
  reads its standard input, and a refusal is not taken for a change.
- **The panel on screen since the login is IOUIAgent's USB-C accessory prompt** ("Allow accessory to connect?"):
  `sudo lsmp -p` of `uncd` (the system's `com.apple.UserNotificationCenter`, started 13:39:24.71 by a Mach message)
  holds a reply right of `IOUIAgent`'s, and IOUIAgent's log at 13:39:24.70 has a port of `PortDescription
  Port-USB-C@2`, `BuiltIn 1`, `AuthorizationRequired 1`, `UserAuthorizationPending 1`, the status "No Action".
  `ioreg` says the same of that port now. What is plugged in there: an Apple USB 3.1 hub (05ac:1018, and its USB 2
  half 05ac:1017, serial DLC936308AYKD56AD), with nothing behind it that `system_profiler SPUSBHostDataType` lists.
  macOS's accessory security asks a person once per new accessory; it was not answered or dismissed here.
- **The first setup with it (alce's `~/tolken-setup-screen-1.log`, e2cb3a44): exit 2** at "Switch the password off",
  after "Never start the screen saver" had changed (`changed=1`). The same command typed from alce with the store's
  password on its standard input, and again with the password as its argument (read from standard input by the
  remote shell, never printed): "### MKBDeviceSetGracePeriod error -17", exit 239, as with a wrong one. Run in the
  logged-in session instead (`sudo launchctl asuser 501 sudo -u jmichaud sysadminctl ...`): exit 0, no error, and
  there the status says "screenLock is off" while from ssh's own session it still said "screenLock delay is
  immediate". So ssh's session neither sets nor reads the session's setting. It was set back to `immediate` the same
  way, with `-password -` on standard input (exit 0, status "delay is immediate"), so that the setup's run makes the
  change. `screen.yml` and the doctor row now run sysadminctl that way (`wk_in_session`, the role's defaults; the row
  through `sudo -n launchctl asuser`).
- `./wk selftest` on ante: 985 tests OK. In a scratch clone on alce at e2cb3a44: one failure,
  `test_ctrl_c_on_the_terminal_reaches_the_far_program_and_wk_exits_130` (tests/test_machine.py, a pty's timing),
  which alone failed 1 run in 3 there and passed at b0b90ca8: not this change's.
- **The second setup (alce's `~/tolken-setup-screen-2.log`, 88f8d255): exit 0, `ok=66 changed=3`**: the password
  switched off and read back (the session's status now "screenLock is off"), and the desktop set to `Black.png` at
  00:18:49 (Index.plist's desktop `com.apple.wallpaper.choice.image`, NSWorkspace's URL `.../Solid%20Colors/Black.png`;
  its `Idle` content, the lock screen's and screen saver's, is still `default`) but reported `ok`, not changed: through
  Tailscale's ssh a script's output begins with /usr/bin/login's "Last login: ..." line (an ad hoc `ansible -m
  script` of it shows `stdout_lines` ["Last login: ...", "kept"]), so `stdout_lines == ['set']` never held. The task
  now reads the last line, and the test's python3 prints that line first (the old condition fails it).
  `defaults -currentHost read com.apple.screensaver idleTime`: 0. `wk doctor` on tolken: `screen lock  ok  no screen
  saver, no password to wake it`.
- **Still locked, and the aerial still drawn:** `CGSSessionScreenIsLocked` is true (the lock of 14:04 stays until a
  person unlocks it; nothing here unlocks a screen), and over 60 s after the setup `WallpaperAerialsExtension` used
  6.4% of a core and `VTDecoderXPCService` 3.3%: the lock screen shows the `Idle` content, the aerial. Whether they
  stop once the session is unlocked and showing the still desktop is unproven.
- **Idempotence (d6d2d240, alce's `~/tolken-setup-screen-3.log` and `-4.log`): exit 0, `changed=1` (wk's checkout
  alone), then `ok=64 changed=0`**: the three screen tasks `ok`, the password tasks skipped. `./wk selftest` in a
  scratch clone on alce at d6d2d240: 985 tests, the one pty-timing failure above and nothing else.
- **Not proven, for the person:** that the session stays unlocked. Unlocking the present lock is a person's at
  tolken's screen (or a restart, which logs the user in by itself, M5). After that, with nobody at it for 30 minutes,
  `ioreg -n Root -d1 -a | plutil -extract IOConsoleUsers.0.CGSSessionScreenIsLocked raw -` should say false, and
  `WallpaperAerialsExtension`'s CPU time should stand still. The USB-C accessory panel is the person's to answer
  (Allow or Don't Allow, for the Apple hub on the port nearer the hinge or the other, `Port-USB-C@2`); it stays on
  screen until then, over whatever window a benchmark opens.

## O11 live: a workspace of the person's repository on Igalia's GitLab, 2026-12-03 (moose, after alce's setup)

- **The controller first:** `wk machine setup alce` (alce's `~/alce-setup-o11.log`, exit 0, `changed=2`) restarted
  `wk-api`, which now serves aad72b2e; `POST /logins` then answers `GITLAB_IGALIA_COM_TOKEN` beside the others.
- **From ante, `wk new igalia-o11 ssh://git@gitlab.igalia.com:4429/jmichaud/comcast-2026-jsc.git --on moose`:** 4.8 s,
  "cloning ... from https://gitlab.igalia.com/jmichaud/comcast-2026-jsc.git, its origin: over HTTPS", ready. **GitLab
  takes the user name `wk` beside the token** (the helper's). `wk ls --on moose` shows the HTTPS origin; `wk sync
  igalia-o11` exit 0.
- **In `wk enter igalia-o11`:** `git fetch -v origin` reaches `main` (up to date), exit 0; `git push --dry-run origin
  HEAD:refs/heads/wk-check` "* [new branch] HEAD -> wk-check", exit 0 (no real push); `git remote -v` is origin alone,
  HTTPS. The token's exact value (`grep -rlF "$GITLAB_IGALIA_COM_TOKEN"`, typed in that shell, never printed) is in
  no file under `.git` nor in `~/.gitconfig`; it is a `glpat-` token.
- **An agent:** `wk ai claude igalia-o11 -- -p <run git fetch and git push --dry-run>`, 15 s: both exit 128, "wk: this
  is the session of an agent (claude), which is given no Igalia GitLab login: a push is the person's". The words say
  "a push" for a fetch too (left so; an agent of a private repository's workspace reads nothing new from it).
- **The token's probe** said ok (read_repository, write_repository). **It expires 2027-01-01:** watch `wk key check`.
- `wk rm igalia-o11 --yes --on moose` removed it; moose holds `jspi-linux`, `on-moose`, `prof`, as before.
- **Not done:** the same on tolken (not set up for this: another agent's benchmark), `wk zed` there.


## The lid, read, 2026-12-03 (Q1b)

- **Read on tolken at 08:30:** `ioreg -r -k AppleClamshellState -d 4`: IOPMrootDomain's `"AppleClamshellState" =
  Yes` (closed), `"AppleClamshellCausesSleep" = Yes` (sleep is disabled, so it does not sleep). The system log says the
  person opened the lid at 08:28:45 (powerd's `com.apple.powermanagement.lidopen`), loginwindow unlocked the screen at
  08:28:49, and the lid was closed again at 08:28:54 (sharingd "Clamshell change detected", powerexperienced
  `isClamshelled 1`, WindowServer "clamshell state:2 sent to IOMFB"). `IOConsoleUsers.0` holds no
  `CGSSessionScreenIsLocked` key since (it held true while locked): the session is unlocked, with the lid closed.
- **In code:** `wk doctor`'s `lid` row on a Mac (`rows.lid`): the same ioreg; `No` is ok ("open"), anything else is
  missing ("closed: a benchmark leg is void", fix: open the lid, at the Mac), ioreg failing is unknown, and no such
  key (a Mac with no lid) is no row. PLAN Track Q's void rule: lid open, pressure `Nominal` and the screen unlocked,
  before and after every leg.

## The ctrl-C test that failed 1 in 3 on alce, 2026-12-03

- `test_ctrl_c_on_the_terminal_reaches_the_far_program_and_wk_exits_130` failed 2 in 40 alone on ante and 5 in 80
  four at a time: "the terminal never showed None: b'^C'". A process table taken at the timeout: the far pty echoed
  the ^C, and its whole group was alive, `sleep 60` among them, under a trap-holding sh, `sh -lc` and `sh -c`.
- **Why:** dash run with `-c` catches SIGINT and waits for its foreground child; a ^C that lands after `echo ready`
  and before the fork of `sleep` is the shell's alone, and sleep, born after it, runs its 60 s. The race was the
  test's, typing ^C as soon as "ready" showed; nothing of wk's or of the stand-in for ssh (its copy loop starts
  after the terminal is raw, so "ready" is never seen before).
- **The test now types ^C once `sleep 60` runs under wk's process** (read from `ps`): the same proof, the far
  program interrupted, wk's 130, no "never", no status shown. 0 in 120 runs of the class, four at a time, on ante.

## wk bench's guards, 2026-12-03 (Track K: K1, K2)

- **K1, in code: the guard table** (`lib/wk/bench/guards.py`), which is `wk doctor`'s first rows on a server (the
  `bench` lane's hook) and what `wk bench` reads before it queues. Each guard: its name, the kinds of machine, its read,
  `waits` (only time ends it), `bench` (read for a benchmark alone). A reading is ok, MISSING (bad), unknown, or the
  new `waits` (a bad reading of a guard only time ends: doctor's exit code does not count it). The rows, each read once
  and cheaply (read on tolken and moose before they were written, 08:45):
  - Mac: `lid` (Q1b's ioreg, moved from `rows.py`); `session` (`ioreg -n Root -d1 -a`'s IOConsoleUsers: someone on
    the console, no `CGSSessionScreenIsLocked`); `charger` (`pmset -g batt`, no row without a battery); `low power`
    (`pmset -g`'s live `lowpowermode`, no row where it is not listed); `thermal` (`sudo -n powermetrics --samplers
    thermal -n 1 -i 1`, 0.02 s on tolken: Nominal or bad); `spotlight` and `updates` (the rows of `rows.py`, moved here
    so they show once); `uptime` (`sysctl -n kern.boottime`, waits until `wk_bench_uptime`, 15 min).
  - Any server: `load` (one-minute load below `wk_bench_load_per_core` 0.4 a core: tolken's 10 give 4.0 against its
    1.3 to 2.7 at rest; waits); `rest` (since the last build or test task pueue lists ended, Q5's 8 min after a jsc
    preset, 15 after a port, `wk_bench_rest`; waits); `other tasks` (any task not ended; waits); `cpu` (no process above
    `wk_bench_cpu_share` 10% of a core but `wk_bench_cpu_excepted`, WindowServer 8 to 9% on 2026-12-02 and tailscaled
    6.5% while it carries the ssh that reads it, today, and the reader itself; a Mac's `ps` decaying average, Linux's
    `top -b -n 2 -d 0.5` last screen).
  - `products` (with a benchmark: the preset's `jsc`, or a port's products directory, exists).
- **Not read:** the display awake (on tolken, M-series, `pmset -g powerstate IODisplayWrangler` fails and
  IODisplayWrangler carries no power state; powerd's "Prevent sleep while display is on" stood with the lid closed), and
  whether the products are of the workspace's current commit (nothing records the commit a build was of). A rest guard
  sees only the tasks pueue still lists.
- `./wk selftest` on ante: 996 tests OK.
- **K2, in code: `wk bench <ws> <suite> [--preset <p>]`** (`lib/wk/cmd/bench.py`) and the suite table
  (`lib/wk/bench/suites.py`: name, where, jsc or port, the default preset; js3 runnable, js2 and micro "not yet: K3",
  sp2, sp3 and motionmark "not yet: K5"; a leg's argv and its score are K3's columns). An agent's `--force`
  (WK_AGENT) is refused first, exit 4, before anything is read. Then the guards with the workspace and preset (the
  `products` row too): `waits` rows print "the task waits for ..." and do not refuse; bad or unread rows are one
  `barrier` naming each with its remedy (exit 1; `--force` crosses it, "forced past" at once and at exit). Past them
  the queue is an `act` that refuses ("not queued: ... K3"), so `--dry-run` prints "would: [<server>] queue
  <ws>:bench:<suite> ...". No benchmark runs. `./wk selftest` on ante: 1004 tests OK.
- **Live on tolken, first read (09:48, a4ed0f8e, after alce's `wk machine setup tolken`, `~/tolken-setup-k12.log`,
  exit 0, `changed=1`):** `wk doctor --on tolken` showed `MISSING lid closed: a benchmark leg is void` with "fix: open
  the lid of here, at it": a guard named the machine by its Machine, and the one wk runs on is `Local`, named "here".
  The remedies now name it by its conf (a test renames the fake as Local does; it fails without the fix). The same
  slip stands in rows.py's own remedies (`sudo`, `automatic login`'s `mac/<name>/password`, `charge limit`), each
  shown only when its row is not ok: not changed here. Durations of an hour or more now read "20 h 8 min".
- **Live on tolken (10:11 to 10:13, d5b3e159, after alce's second setup, `~/tolken-setup-k12-2.log`, exit 0,
  `changed=1`), the lid closed (ioreg `"AppleClamshellState" = Yes` at 10:11:23), typed on ante (no WK_AGENT):**
  - `wk doctor --on tolken`, exit 1: `MISSING lid closed: a benchmark leg is void`, "fix: open the lid of tolken, at
    it"; every other guard ok (session jmichaud unlocked, AC power, Low Power Mode off, Nominal, Spotlight and updates
    off, up 20 h 32 min, load 1.22 below 4.0, 13 h since `bench:build:mac-release` ended, no other task, no process
    above 10% of a core).
  - `wk bench bench js3 --on tolken`, exit 1: "error: tolken is not as a benchmark needs it: / lid: closed: a
    benchmark leg is void / fix: open the lid of tolken, at it / --force crosses this". `wk status --on tolken`
    before and after: the two builds of `bench` alone, nothing queued.
  - `wk --dry-run bench bench js3 --force --on tolken`, exit 0: "warning: forced past: ..." (the lid and its fix),
    "would: [tolken] queue bench:bench:js3, JetStream 3 in jsc, the shell of jsc-release", and at exit "warning: this
    command was forced past: ...". Nothing queued.
  - An agent's: `wk --on tolken -- env WK_AGENT=claude wk --dry-run bench bench js3 --force`, exit 4: "error: this
    is the session of an agent (claude), and forcing a benchmark's guards is the person's: nothing is queued". Nothing
    queued. The person's path (no WK_AGENT) is the forced run above and `tests/test_bench.py`.
  - No benchmark, build or leg ran on tolken. **Open, for the person: open tolken's lid** (K2's last step).
- **Not proven:** WK_AGENT is not carried by `--on`: an agent on a workstation typing `wk bench ... --force --on
  <server>` reaches a wk there with no WK_AGENT (agents' sessions are on the servers, `wk ai`, where it is set). The
  products guard reads that the jsc is there, not that it is of the workspace's current commit; the display's wake
  is not read.

## wk bench's gaps after K1 and K2, and its task (K3), 2026-12-03

- **WK_AGENT travels with `--on`** (K2's gap): `wk.core.dispatch.forward` and `wk --on <machine> -- <argv>` give the
  far command `env WK_AGENT=<agent>` on wk's line when this session is an agent's, so the wk there refuses what it
  refuses an agent (`wk bench --force`, `wk sync`, `wk new` of another's repository, `wk enter`'s credentials) as
  if typed there. Tests: an agent on the workstation typing `wk --dry-run bench x js3 --force --on mac` and `wk --on
  mac -- wk --dry-run bench x js3 --force` gets exit 4 and nothing is read or queued on mac; the person's reaches it
  with no environment. `./wk selftest` on ante: 1007 tests OK. Not live yet.
- **rows.py's remedies name the machine by its conf** (the slip d5b3e159 left there): `sudo`, `automatic login`
  (and FileVault's), `screen lock`, `charge limit`, `python3` and `git`'s install, and `clock`'s detail said "here" on
  the machine wk runs on; each now takes the conf's name. A test renames the fake "here" as `Local` does and reads
  every one of them (it fails without the fix). `./wk selftest` on ante: 1007 tests OK. Not live yet.
- **The products guard knows the commit** (K1's gap): `wk build`'s task is `sh -c` around the build
  (`webkit.recorded`): it reads `git rev-parse HEAD` in the checkout as it starts and, once the build exits 0, writes
  `<sha> <preset>` to `<the preset's output directory>/wk-built`; a failed build leaves the last record. The guard
  reads the checkout's HEAD and the record: none recorded, or another commit, is bad with the remedy `wk build <ws>
  <preset>`; a HEAD git cannot read is unknown. Tests: the record's sh run in a scratch git checkout (the commit it
  started at, though the checkout moved under it; a failure keeps the last; no checkout records nothing), and the
  guard's three readings through `wk bench`. A build made before this records nothing, so its first bench asks for a
  `wk build` (a no-op rebuild records it). Not live yet.
- **An agent's credential refusal fits a fetch:** git asks the hosts' helper for a fetch as for a push and tells it
  neither, so the agent's line said "a push is the person's" when a fetch of a private repository asked. It now says
  "which is given no <host> login: what asks for one, a push or a fetch, is the person's to type". Test: the real git's
  `ls-remote` of a local server that answers 401, with GitHub's helper, in an agent's session (WK_AGENT=pi); and the
  push tests' words. `./wk selftest test_trust` on ante: 14 tests OK. Not live yet.

## tolken's display: a fixed, low brightness and automatic brightness off, 2026-12-03 (Q4's line, at the person's word)

- **Asked by the person:** the display never sleeps (`displaysleep 0`), so the lowest brightness, to spare the panel;
  and a fixed level is a condition of MotionMark (Track Q, Q4), so automatic brightness (the ambient light sensor) off.
  Adopted at their word, not measured against Q2's floor.
- **Read on tolken (macOS 27.2.1, lid open), as the user over ssh, no GUI session needed:** DisplayServices
  (`/System/Library/PrivateFrameworks/DisplayServices.framework`) through ctypes, the main display (CGMainDisplayID 1):
  `DisplayServicesGetBrightness` 0.5009 at first; `DisplayServicesCanChangeBrightness` and
  `DisplayServicesHasAmbientLightCompensation` true; `DisplayServicesAmbientLightCompensationEnabled` false (it was
  already off; corebrightnessd's `/var/root/Library/Preferences/com.apple.CoreBrightness.plist` DisplayPreferences said
  `AutoBrightnessEnable = 0`). The panel's light is IOMobileFramebuffer's `IOMFBBrightnessLevel` in ioreg (16.16 nits:
  140.35 at 0.5009, the plist's `BrightnessLevelNits`).
- **What a level does (set with `DisplayServicesSetBrightness`, read back at once and 2 s later, and ioreg):** 0.5 is 140
  nits, 0.3 is 20.1, 0.2 is 7.6, 0.1 is 2.88; 0.0625, 0.02, 0.01 and 0.001 all give 2.0 nits, the panel's floor; **0.0
  gives 0 nits, the backlight off**, while `CGDisplayIsAsleep` stays 0, `CGDisplayIsActive` and `CGDisplayIsOnline` 1:
  CoreGraphics still calls the display awake and active. Whether WindowServer composites and paces frames at 0 nits as
  it does lit was not measured (no benchmark ran), and a dark panel shows a person nothing. **The pin is 0.0625**
  (`wk_display_brightness`, 1/16): the floor of the lit panel, with room above 0.
- **Automatic brightness:** CoreBrightness's `BrightnessSystemClient` reads it (`copyPropertyForKey:
  "DisplayBrightnessAuto"`, 0.0), but its `setProperty:forKey:` (and `setProperty:withKey:andDisplay:`) returned YES and
  changed nothing, from ssh's session and from the logged-in one (`launchctl asuser`) alike. DisplayServices'
  `DisplayServicesEnableAmbientLightCompensation(display, true)` turned it on from ssh's session: the plist's
  `AutoBrightnessEnable = 1` with its curve, `DisplayBrightnessAuto` 1.0, and the level moved by itself to 0.41 (56
  nits). Off and on again read back at once. It was left **on**, so that the setup's run is the one that turns it off.
- **In code:** the xcode role's `screen.yml` runs `roles/xcode/files/brightness.py <wk_display_brightness>` with the
  user's python3 (as `wallpaper.py`): stdlib ctypes and DisplayServices; it turns automatic brightness off where it is
  on, sets the level where it is more than 0.001 away, reads both back (exit 1 naming what did not stay), and prints
  `set`, `kept`, or `none` (a main display whose brightness cannot be set) last. `wk doctor`'s new `display` guard
  (`lib/wk/bench/guards.py`, so also `wk bench`'s): `/usr/bin/python3 -I -c` with the same calls; the pin and off is
  ok, a level away from the pin or automatic brightness on is missing (fix: the setup), a failed read unknown, no
  settable display no row. Tests: the fake ctypes in `tests/test_provision_setup.py` (only what differs is set, a level
  that does not stay fails, then `changed=0`) and the guard's rows in `tests/test_bench_guards.py`.
- **Live (f32b7ad4, typed on alce, 10:3x to 10:49):** before, the guard's reader on tolken said `0.4063 1` (automatic
  brightness on, as left above). `wk machine setup tolken` (alce's `~/tolken-setup-brightness-1.log`): exit 0, `ok=65
  changed=3`, the display task `changed` (with wk's checkout and env.sh). Then the reader `0.0625 0`, ioreg's
  `IOMFBBrightnessLevel` 2.0 nits, `CGDisplayIsAsleep` 0, corebrightnessd's plist `AutoBrightnessEnable = 0`,
  `BrightnessLevelNits = "1.997467"`. Again (`-2.log`): exit 0, `ok=65 changed=0`, the display task `ok`. `wk doctor --on
  tolken` (alce's `~/tolken-doctor-brightness.log`): `ok display brightness 0.0625, automatic brightness off`; exit 1 for
  another row, `MISSING cpu sysmond takes 16% of a core` (not this change's). `./wk selftest` in a scratch clone on alce
  at f32b7ad4: 1012 tests OK (skipped=5). The probes left in tolken's `/tmp` (`wk-br.py` and this record's) are removed.
- **Not proven:** that the level and the sensor's setting hold across a restart of tolken (corebrightnessd's plist holds
  them; no restart was made), and across a lid close and open; that the panel's floor (2 nits) spares it as the person
  hopes; whether WindowServer composites and paces frames at 0.0 as when lit (0.0 is not used). No benchmark ran.

## wk bench runs: its task (K3), 2026-12-03

- **K3, in code: the benchmark's task** (`lib/wk/bench/run.py`, `lib/wk/cmd/bench.py`, `lib/wk/bench/suites.py`).
  Past the guards `wk bench <ws> <suite> [--preset p] [--rounds n] [--detach] [-- names]` adds a pueue task in the new
  `bench` group (limit 1), labelled `<ws>:bench:<suite>`, whose command is `<wk home>/bin/wk bench <ws> <suite> --preset
  <p> --rounds <n> [--force] [-- names]`; without `--detach` it follows it and exits as it did. In the task wk knows
  itself by `PUEUE_GROUP=bench`, which pueue 4.0 gives every task (`spawn.rs`) and which the clean environment now
  keeps. The task pauses the `build` and `default` groups with `pueue pause --group <g> --wait` and starts them again
  at its end; `wk build`/`wk test` typed meanwhile say "<server> is benchmarking (...): <label> waits for it", and one
  typed when a group is paused with no benchmark live (a killed one) starts it again. Inside, the `other tasks` guard
  counts only tasks running outside the bench group, so the builds queued behind it do not hold it. Before each leg:
  waits logged at each poll (`wk_bench_poll` 60 s, up to `wk_bench_wait` 2 h), a bad or unread guard voids the leg
  unrun; after it, a bad or unread guard or another task that ran voids it (rest, load and uptime are the leg's own
  then). A void leg is retried after the poll, `wk_bench_retries` 3 times; `wk_bench_leg_rest` 60 s before every leg
  but the first (Track Q's); a leg's runner that fails, prints no score, or a round all void, ends the run (exit 1,
  "NOT MEASURED"). Forced, nothing is voided and each leg records what it was forced past; the summary says FORCED
  at its top. `<ws>/build/bench/<n>-<suite>/`: `log`, `legs.json`, `leg-<k>.out`, `summary.txt` (the mean, each leg's
  score, the per-round spread and the mean's 95% half-width by Student's t, the void legs, the directory). `wk bench
  <ws> --last` prints the latest summary.
- **The legs:** js3 is `jsc --validateOptions=1 cli.js` (wk run's jsc line) in `<wk home>/cache/jetstream3-<commit>`,
  JetStream 3 (github.com/WebKit/JetStream, the JetStream3.0 branch upstream's `jetstream3.plan` names, at
  06785cf861ac, its archive's sha256 pinned in `wk_jetstream3`), which the new `bench` role fetches and unpacks once
  (as samply's); the score is its "Overall Score ... pts" line. js2 is the same in the checkout's
  `PerformanceTests/JetStream2` ("Total Score:"). micro is `Tools/Scripts/run-jsc-benchmarks --outer 1
  --microbenchmarks --brief --output-name <run>/leg-<k> [--benchmarks ^Microbenchmarks/(names)$] <jsc>` in the
  checkout (Linux: `LD_LIBRARY_PATH=<products>/lib`), its score the brief's mean in ms (lower is better). A leg runs
  through the workspace's driver as a task does (a container's GUARD ends it with the task), its stdin the task's,
  its output to `leg-<k>.out`.
- `./wk selftest` on ante: 1025 tests OK. Not live yet (below).
- **K6, the part in launch.start:** a build, test or benchmark that fails or is killed while followed ends with
  "<label> failed (exit n); the last 30 lines of its log, <pueue dir>/task_logs/<id>.log:" and those lines (as a
  terminal leaves them, carriage-return redraws taken), or "its log, <path>, is empty". The Tasks seam gains `path(id)`.
  Tests: a 40-line build log shows its last 30 and the path; a killed build with no log; a failed bench. `wk machine
  setup`'s failure is not changed (K6 stays open). `./wk selftest` on ante: 1025 tests OK.
- **Live, 2026-12-03 (e32d9a77, pushed through alce; `LC_ALL=C.UTF-8 ./wk selftest` in a scratch clone on alce: 1025
  tests OK, 5 skipped):** `wk machine setup moose` and `wk machine setup tolken` typed on alce, exit 0 (moose
  `changed=7`, tolken `changed=6`, logs `~/moose-setup-k3.log`, `~/tolken-setup-k3.log`); each holds
  `cache/jetstream3-06785cf861ac.../cli.js`.
  - **moose**, a fresh workspace `k3bench` (`wk new`, `wk build k3bench jsc-release`, exit 0): `wk-built` said
    `c02c182b6ecc... jsc-release`, the checkout's HEAD (git in the container records it). From ante, `wk bench
    k3bench js3 --rounds 2 --detach --on moose`: "the task waits for the rest: 0 min ...", queued task 23; pueue's
    groups read `build` and `default` Paused while it ran, Running after; the log waited 8 polls for the rest, then
    two legs of 155 s. `wk status k3bench --wait` exit 0, then `wk bench k3bench --last --on moose`:
    "k3bench:bench:js3, JetStream 3 in jsc, the shell, of jsc-release at c02c182b6ecc on moose, 2 rounds / score:
    128.170 pts (higher is better), the mean of 2 legs: 128.74, 127.6 / spread: 0.63% a round (sd 0.806); the mean
    is within +-5.65% (95%, 2 rounds) / void: none". `wk bench k3bench micro --rounds 2 --on moose --
    ArrayBuffer-DataView-alloc-long-lived ArrayBuffer-DataView-alloc-large-long-lived` (followed), exit 0: "score:
    34.838 ms (lower is better), the mean of 2 legs: 34.3893, 35.2862 / spread: 1.82% ...". `wk rm k3bench`.
  - **tolken**, lid open (ioreg `"AppleClamshellState" = No` at 11:20, 11:42 and after the run), `wk doctor` every
    guard ok. `wk bench bench js3 --rounds 2 --detach --on tolken` first refused, exit 1: "products:
    .../cmake-mac/Release/jsc records no commit it was built of / fix: wk build bench jsc-release" (built before the
    record). The remedy, `wk build bench jsc-release --on tolken` (3 steps), recorded `39d44ee622db`. Then queued;
    `wk status bench --wait` exit 0; `--last`: "bench:bench:js3, JetStream 3 in jsc, the shell, of jsc-release at
    39d44ee622db on tolken, 2 rounds / score: 483.470 pts (higher is better), the mean of 2 legs: 485.41, 481.53 /
    spread: 0.57% a round (sd 2.744); the mean is within +-5.10% (95%, 2 rounds) / void: none". Every leg's guards
    before and after: lid open, Nominal, no process above 10%.
  - An agent's force through `--on`, from ante: `env WK_AGENT=claude wk --dry-run bench bench js3 --force --on
    tolken`, exit 4, the agent's refusal; nothing queued.
- **Not proven live:** a void leg and its retry (no guard went bad during a leg), a build typed during a benchmark
  saying it waits, a paused group restarted after a killed benchmark, the 30 lines of a failed task's log (no task
  failed), the `wk doctor` remedies of rows.py by conf name (each shows only when its row is not ok), an agent's
  fetch refused in the new words. Two rounds resolve little (the 95% interval is wide by construction).

## The cpu guard's sysmond, 2026-12-03 (Track K)

- **What was read:** after the display's setup, `wk doctor --on tolken` said `MISSING cpu sysmond takes 16% of a
  core` (alce's `~/tolken-doctor-brightness.log`). Measured on tolken over ssh from ante, 11:54 to 12:10, lid open:
  sysmond (pid 671, up since 2026-12-02 13:39) had used 12.00 s of CPU in 22 h. Its `ps -o time=` stood at 0:12.00 through
  20 s idle, through every reading the guards make, one by one (`ps -A`, both `ioreg`s, `pmset -g batt`, `pmset -g`,
  `sudo -n powermetrics`, `sysctl`, `getconf`) and through a whole `wk doctor --on tolken`; and through `top -l 2`,
  `vm_stat`, `footprint -a`, `system_profiler`, `log show`, `mdutil -s`, `sample`, `heap`, `lsof`, `sudo ps aux`, `w`,
  `launchctl list`. What moves it is `pgrep`/`pkill` (libsysmon's clients): 0.02 s after one `pgrep`, and ten `pgrep
  -f` took 0.06 s of sysmond's CPU, which `ps`'s `%cpu` read as **9.4% at once and 0.0 five seconds later**. So the 16%
  was not wk's reading: another reader of the process list (an agent's probe, the setup's) in the second before it.
- **And a Mac's `ps %cpu` is not a minute's average,** as the guard's docstring said: a process busy for 3 s and then
  asleep read 98.6, 100.0, 32.6, 0.4, 0.0 at one-second steps. It is the last second's or so, so one burst of anything
  read as "takes N% of a core".
- **The fix:** the guard reads a Mac as it reads Linux, from top's second screen: `top -l 2 -s 1 -stats
  pid,cpu,command` (a Mac's top takes whole seconds; Linux's stays `top -b -n 2 -d 0.5`), each process's share over the
  second between the screens; top's own row is excepted on both (it was `ps` on a Mac). Nothing is added to the
  excepted list. One parser for both (`processes`), the Mac's `ps` branch deleted. Eight readings in a row on tolken at
  rest: nothing but top itself (5.6 to 5.8%) at or above 1.5%; WindowServer 0.9%, tailscaled 0.3% (the excepted list's
  two, measured with `ps` at 8.5 and 6.5, stay). Tests: tolken's top screens in the fake (`tests/provision`), sysmond
  above the share missing, the first screen ignored, top's own and the excepted ok, a failed or unreadable top unknown.
- `./wk selftest` on ante: 1025 tests OK (skipped=2).

## wk bench's A/B (K4), 2026-12-03

- **In code:** `wk bench <a> <suite> --against <b>` (`lib/wk/cmd/bench.py`, `lib/wk/bench/run.py`, the products guard
  in `lib/wk/bench/guards.py`). A is the workspace typed, B the one named, of the same preset. Before queuing the
  products guard reads both arms (the first not built of its checkout's commit is the reading, its remedy `wk build
  <that one> <preset>`); the task is queued as `<a>:bench:<suite>` with `--against <b>`. In the task a round is a leg
  of each arm, A then B in odd rounds, B then A in even ones; the run has one round more than `--rounds`, the first,
  whose legs (the first of each arm) are discarded and say so. A void leg is retried in its own arm as before. Each
  leg in `legs.json` carries `arm`, `ws` and `discarded`. The summary: the title with both arms' commits, each arm's
  mean of its legs, spread and the mean's 95% half-width, then "B against A: +x%, its 95% interval +l% to +h% (Welch's
  t, n and m legs): B is higher, so worse" (better or worse by the suite's direction), or "no difference resolved, the
  interval spans 0", or, with fewer than 2 legs an arm, no difference resolved and why; then the discarded legs and the
  void ones. The difference and its interval are in % of A's mean (Welch-Satterthwaite's degrees of freedom, rounded
  down, into the t table K3 had). `wk bench --help` ends with the agents' method for an A/B of microbenchmarks (build
  both arms with one preset, `--against`, rounds enough for the interval, never one run's conclusion, a guard's refusal
  is the person's).
- Tests (`tests/test_bench.py`): both arms' products refused by name; the queued line; eight legs' order (A B, B A,
  A B, B A) and which jsc and checkout each ran; the summary's lines, the discarded legs, a difference resolved and
  one spanning 0; a void leg retried in its arm; Welch's interval by hand; the help's end. `./wk selftest` on ante:
  1031 tests OK (skipped=2).

## Logs in every failure: Ansible's runs (K6's rest), 2026-12-03

- **In code:** every playbook wk runs (`wk machine setup`, `check`, `save`, `install`, and `wk key login`'s delivery;
  `lib/wk/provision/ansible.py`'s `play`) is logged by Ansible itself, through `ANSIBLE_LOG_PATH`, to `<wk
  home>/logs/<book>-<limit>.log` (`site-tolken.log`, `check-moose.log`), which wk writes empty first (Ansible appends,
  and makes no directory: read on alce, ansible-core 2.20.1, a log path in a missing directory logged nothing and said
  nothing). The terminal still shows the play as before. A run that exits non-zero ends the command with "error:
  ansible-playbook site.yml --limit <server> failed (exit n); the last 30 lines of its log, <path>:" and those lines
  without Ansible's prefix (`<date> <time> p=<pid> u=<user> n=ansible <LEVEL>| `, as alce's 2.20 writes it), or "its
  log, <path>, is empty"; the exit code is still ansible-playbook's. `wk key login` keeps its own words around it. Under
  `--dry-run` (check mode) nothing is written. The 30 lines and the terminal's carriage returns are one function now
  (`wk.core.act.logged`), which launch.start's failure (the build, test and bench tasks) also uses.
- Tests: a fake play that appends 41 prefixed lines and exits 2 (the error's last 30 lines, unprefixed, its path,
  exit 2), an empty log, the write before every play in setup, check, install, key login and the end-to-end setups.
  `./wk selftest` on ante: 1032 tests OK (skipped=2), but for test_machine's two ctrl-C tests, which failed once while
  ssh and wk ran beside the suite and passed alone (`./wk selftest test_machine`: OK).

## Live: the cpu guard, the A/B and Ansible's logs, 2026-12-03 (9059b7f1, d401e402, 890577e8)

- **Published and deployed:** each commit pushed through alce; `wk machine setup tolken` and `wk machine setup moose`
  typed on alce after each, exit 0, `changed=1` every time (alce's `~/tolken-setup-cpu.log`, `-k4.log`, `-k6.log`, the
  same for moose). `LC_ALL=C.UTF-8 ./wk selftest` in a scratch clone on alce: at 9059b7f1 1025 tests OK, at 890577e8
  (with K4) 1032 tests OK (skipped=5). (A run at d401e402 is void: the next one removed its clone under it, and its 42
  failures are the shell and trust tests' files gone.) `wk doctor` on both reads `wk commit 890577e8`.
- **The cpu guard on tolken (9059b7f1):** `wk doctor --on tolken`, every guard ok, `cpu no process above 10% of a
  core`. Twenty `pgrep -f` in a row on tolken, then at once: `ps` said sysmond `33.6`, top's second screen said sysmond
  `0.0`, and `wk doctor`'s row `ok cpu no process above 10% of a core`.
- **A/A on tolken** (lid open, every guard ok; workspace `bench` against itself, built at 39d44ee622db; `wk bench bench
  micro --against bench --rounds 6 --detach --on tolken -- ArrayBuffer-DataView-alloc-long-lived
  ArrayBuffer-DataView-alloc-large-long-lived`, typed on ante, task 4; `wk status bench --wait` exit 0; `--last`):

      A bench: 5.690 ms (lower is better), the mean of 6 legs: 5.61326, 5.67158, 5.65127, 5.54644, 5.81953, 5.83603
          spread: 2.03% a round (sd 0.115); the mean is within +-2.13% (95%, 6 rounds)
      B bench: 5.702 ms (lower is better), the mean of 6 legs: 5.71153, 5.71177, 5.70021, 5.71379, 5.65214, 5.72402
          spread: 0.45% a round (sd 0.026); the mean is within +-0.47% (95%, 6 rounds)
      B against A: +0.22%, its 95% interval -1.96% to +2.40% (Welch's t, 6 and 6 legs): no difference resolved, the interval spans 0
      discarded: leg 1 (A, 5.63982), leg 2 (B, 5.69731), the first of each arm
      void: none

  **A build typed during it waits, seen live:** `wk build bench jsc-release --detach --on tolken` 25 s into the run
  said "==> tolken is benchmarking (bench:bench:micro): bench:build:jsc-release waits for it"; `wk status` showed it
  `queued` behind the running bench, and it ran (a no-op) once the bench ended.
- **A/A on moose:** a fresh workspace `kab` (`wk new kab`, `wk build kab jsc-release`, 5 min 31 s, at 9c907247f730),
  `wk bench kab micro --against kab --rounds 6 --detach --on moose -- <the same two>` (task 25: it first waited for the
  rest, 1 min after the build), then `--last`:

      A kab: 36.081 ms (lower is better), the mean of 6 legs: 34.571, 36.749, 37.2545, 37.1194, 33.919, 36.8706
          spread: 4.01% a round (sd 1.448); the mean is within +-4.21% (95%, 6 rounds)
      B kab: 34.724 ms (lower is better), the mean of 6 legs: 34.6512, 34.4514, 34.5399, 34.6175, 35.8309, 34.2506
          spread: 1.62% a round (sd 0.561); the mean is within +-1.70% (95%, 6 rounds)
      B against A: -3.76%, its 95% interval -8.06% to +0.54% (Welch's t, 6 and 6 legs): no difference resolved, the interval spans 0
      discarded: leg 1 (A, 34.549), leg 2 (B, 35.1098), the first of each arm
      void: 2
          leg 4 (round 2): before it, cpu: pueue takes 19% of a core
          leg 13 (round 6): after it, cpu: 2.1.308 takes 11% of a core

  **Void legs and their retries, seen live** (K3's open point): leg 4 was void before it ran and leg 5 ran in its
  place, A's in round 2; leg 13 scored 36.45 ms and was void after it, and leg 14 ran in its place. "pueue takes 19%" is
  very likely the observer: `wk status kab --wait` from ante polled pueue on moose through the run (not measured).
  "2.1.308" is Claude Code's binary (named by its version) in agents' sessions on moose (three were running), not
  wk's. The workspace is removed (`wk rm kab --yes`); `on-moose`, `jspi-linux`, `prof` untouched.
- **Ansible's log, live (890577e8):** alce's `~/wk/logs/site-tolken.log` (361 lines) and `site-moose.log`, each written
  by its setup; `LOGGED` takes the prefix from every line of the real tolken log (0 left), its last line the play's
  recap. **Not seen live:** a setup that fails and prints its log's end (none failed), nor a failed build, test or
  benchmark task's 30 lines.
- **Not proven:** that an A/B resolves a real difference (only A/A runs, which resolved none, as they should); the
  spread of moose's A arm (4.0% against B's 1.6%, same build) is not explained; whether `wk status --wait`'s polling is
  what read pueue at 19%.

## Waiting on a task does not poll pueue, 2026-12-03 (Track K, after moose's void "pueue takes 19%")

- **Measured on moose first (aarch64, 80 cores):** wk's pinned pueue 4.0.5 client is a static binary with UPX's marks
  in it ("no section header"), and every start costs about 0.14 s of a core: `pueue --version` 0.13 s user, `status
  --json` 0.14 s, `group --json` 0.13 s (149 kB of state). tolken's (Mach-O) costs nothing measurable. `wk status
  --wait` read `pueue status --json` (and `python3` for the logs' ages) every 10 s, and `Pueue.wait` every 2 s; a
  start inside the cpu guard's 0.5 s top window reads as "pueue takes 19% of a core", which voided leg 4 of the A/A on
  moose. Against a scratch pueued on moose: one `pueue wait --quiet <id>` used 0.15 s at its start and then 0.02 s of
  CPU in 30 s (its own poll of the daemon, inside the process; pueued 0.03 s); `pueue follow` 0.03 s in 30 s.
  `pueue wait` exits 0 for a failed task and for an id it does not know, and blocks on a queued task of a paused group.
- **Before:** `/usr/bin/time wk status kwait --wait` on moose through a 5.5 min `jsc-release` build (task 24): 336.8 s
  wall, 5.84 s user, 0.83 s sys for wk and its children.
- **In code:** `Pueue.wait(id, timeout)` is one `pueue wait --quiet <id>` cut at the timeout (local_run's kill), not a
  `pueue status` every 2 s; `wk status --wait` blocks in it on the first queued or running task and reads the rows
  again when it ends or every 300 s (a stall is a reading of the logs' silence). The fake pueue answers `wait` by its
  own 2 s poll on the clock, cut by the call's timeout (the fake's Call now carries it). Tests: `wk status x --wait`
  is one `pueue wait --quiet 0` between two readings, and a stalled task is 6 waits of 300 s. `./wk selftest` on
  ante: 1032 tests OK (skipped=2).
- **Live (2ecf3ae4, pushed through alce; `LC_ALL=C.UTF-8 ./wk selftest` in a scratch clone on alce: 1032 tests OK,
  skipped=5):** `wk machine setup moose` and `wk machine setup tolken` typed on alce, exit 0, `changed=1` each (alce's
  `~/moose-setup-wait.log`, `~/tolken-setup-wait.log`). On moose, `wk bench kwait micro --against kwait --rounds 3
  --detach` (task 25, the two names of the earlier A/A), and at once on moose `/usr/bin/time wk status kwait --wait`:
  **after: 574.0 s wall, 1.62 s user, 0.54 s sys** (0.23 s of CPU a minute, against 1.19 s a minute before), and 20 s
  in, `ps` showed one `pueue ... wait --quiet 25` with 0:00 of CPU. The summary: A 37.227 ms (spread 4.18%), B 34.870
  ms (1.59%), B against A -6.33%, interval -17.36% to +4.70%, no difference resolved; **void: 1, leg 1 after it, "cpu:
  python3 takes 17% of a core"**, at 12:53:25, the seconds the waiter itself started (wk is python3), likely, not
  proven; legs 2 to 9 over the next 9.5 min, through the wait, no void and no pueue read. moose's A arm is again the
  wider (4.2% against 1.6%, the same build; K4's run said 4.0 against 1.6), not explained.

## moose's WiFi keeps its radio awake, 2026-12-03 (the ssh lag)

- **Read first:** moose is on WiFi alone (`wlo1`, an Intel AX210 under iwlwifi; the default route and 192.168.1.40 on
  it; conf `wifi=wlo1`), `iw` not installed (dpkg `un`), iwlmvm's `power_scheme` 2 (balanced, power saving on). Pings
  from ante to 192.168.1.40, one a second (`ping -i 1 -c 30`): 13:0x **avg 69.2 ms, max 168.8, mdev 49.0**; 13:4x
  **avg 45.0 ms, max 290.8, mdev 60.9** (the coordinator's earlier reading: 88 ms average, 273 max; a dense run 4 ms).
- **In code:** a `wifi` role (site.yml, Linux servers whose conf has `wifi=`, Ansible's `wk_wifi`): `iw` from apt where
  `/usr/sbin/iw` is absent; `/etc/udev/rules.d/90-wk-wifi-no-powersave.rules` (`ACTION=="add", SUBSYSTEM=="net",
  KERNEL=="<if>", RUN+="/usr/sbin/iw dev %k set power_save off"`), so each appearance of the interface is set; and now
  `iw dev <if> set power_save off`, by root, only where `iw dev <if> get power_save` does not say `Power save: off`.
  The installer's autoinstall adds `iw` beside wpasupplicant. `wk doctor` on such a server: a `wifi` row (off ok, on
  missing with the setup as remedy, an iw that does not answer unknown). Tests: the role played by a real Ansible
  against an `iw` and `sudo` of the test's (check mode asks and writes nothing; root sets it once; the rule's line;
  then `changed=0`; an interface iw does not know fails the setup), the doctor row's three readings and no row
  without `wifi=`. `./wk selftest` on ante: 1035 tests OK (skipped=2).
- **Live (9fa03d63, pushed through alce; `LC_ALL=C.UTF-8 ./wk selftest` in a scratch clone on alce: 1035 tests OK,
  skipped=5):** `wk machine setup moose` typed on alce, exit 0, `changed=4` (iw installed, the rule, power saving off,
  wk's checkout; alce's `~/moose-setup-wifi-1.log`); again, exit 0, **`changed=0`** (`-2.log`: iw found, the rule ok,
  the set skipped). On moose: the rule file as above, `iw dev wlo1 get power_save` says `Power save: off` (read as the
  user, no root needed). `wk doctor --on moose`: `ok wifi wlo1: power saving off`. Pings from ante, one a second, 30:
  **avg 3.88 ms, max 21.9, mdev 4.3**, and again **avg 2.63, max 5.5, mdev 1.1** (before: 45 to 88 ms average, max
  169 to 291). The workspace `kwait` (the waiting change's measure) is removed.
- **Not proven:** that the udev rule sets it again when the interface reappears (no reboot nor driver reload was made),
  and that the autoinstall's `iw` is in the install medium's pool (no install was run).

## wk bench is upstream's: the shell suites, 2026-12-03 (Track K, K3 and K4 reworked)

- **The person's decision:** "always favour upstream". wk's own driver is deleted: the legs, rounds, interleaving with
  the order flipped, the discarded first legs, Welch's t and its table, the void-leg retries, `legs.json`, and the
  pausing of the build and test groups (`pueue pause/start`, the Tasks seam's `pause`/`resume`/`paused`, the fake's and
  the fake daemon's, and `launch.waits`, which restarted a group a killed benchmark left paused). Pins removed:
  `wk_bench_retries`, `wk_bench_leg_rest`; `wk_bench_leg_timeout` is `wk_bench_timeout` (4 h, a step's bound).
- **What upstream offers, read in WebKit at 9886646db5bf:** `run-jsc-benchmarks` runs several VMs interleaved in
  random order (`--outer`, `--inner`), with 95% intervals and "definitely N x faster/slower"; its suites are SunSpider,
  LongSpider, V8, Kraken, JSBench, Octane, the microbenchmarks, DSP, AsmBench, browsermark, TailBench, BigIntBench,
  compression, SixSpeed: **no JetStream 2 nor 3** (the person's brief thought JetStream 2 was there). `run-benchmark`
  has plans `jetstream2`, `jetstream3`, `speedometer2/3`, `motionmark`, but runs a plan in a browser alone (its drivers
  are browsers). `compare-results` takes run-benchmark JSON files (JetStream 2 and 3, Speedometer 2/3/4, MotionMark,
  several merged per side) and prints each mean, the p-value of Welch's t (scipy) and "Results ARE (NOT) significant";
  it imports scipy and numpy, which no server had (moose's host python3 3.12, the SDK image's, and tolken's Xcode
  python3 3.9 all said `No module named 'scipy'`). JetStream's own `cli.js` dumps run-benchmark's JSON (JetStream 3's
  `--dump-json-results`; JetStream 2's global `dumpJSONResults`), one score sample a run.
- **In code:** `wk bench` queues one task in the one group of builds, tests and benchmarks (`build`, parallel 1;
  `wk test` moved there from `default`), so pueue runs one at a time; a build typed meanwhile says "<server> runs
  <label>: this build is queued behind it". The task (`wk bench` re-entered, PUEUE_GROUP `build`) runs the suite's
  upstream commands (`lib/wk/bench/suites.py`, each a Step: argv, output file, in the workspace's driver or on the
  server): `micro` is `run-jsc-benchmarks --outer <rounds> --microbenchmarks --output-name <run>/micro [--benchmarks]
  A:<jsc> [B:<jsc>]` (letters, as the script's names allow no `-`; on Linux `A:LD_LIBRARY_PATH=<products>/lib:<jsc>`, its
  per-VM variable), its `micro_report.txt` the result. `js2`/`js3` are `cli.js` in jsc `<rounds>` times an arm, arm
  after arm, from A's checkout (js2) or the pinned JetStream 3 (js3): alone each run's score line is the result; in an
  A/B each run dumps its JSON (the line beginning `{`, kept as `<arm>-<i>.json`) and `python3
  <A>/src/Tools/Scripts/compare-results -a ... -b ...` on the server is the result. Guards: before queuing as before;
  at the task's start the load and other tasks are read every poll, then the rest and the uptime slept once to their
  computed end (new `left` of a guard), then all read: one bad runs nothing ("NOT RUN"); at the end one bad (not the
  rest, load or uptime), or another task that ran, voids the run ("VOID: run 1 (...), at its end: ..."), which is run
  once more into `2/`; twice void is "NOT MEASURED", no numbers. A failed upstream command ends it with its last 30
  lines and its output file (`wk.core.act.logged`). `<ws>/build/bench/<n>-<suite>/`: `log`, `guards.json`, `1/` (and
  `2/`), `summary.txt` (title, FORCED/VOID lines, `result: <dir>`, upstream's result, the directory). The lid's detail
  says "a benchmark run is void".
- **scipy for compare-results:** the bench role installs the distribution's `python3-scipy` on a Linux server whose
  `/usr/bin/python3` does not import it; the xcode role's pinned wheels for the Mac's user python3 (`wk_pyobjc_wheels`
  is `wk_mac_wheels`, `pyobjc.yml` is `wheels.yml`) add numpy 2.0.2 (both arm64 wheels' digests) and scipy 1.13.1, the
  last releases for python 3.9, and the proof imports `numpy, scipy.stats`.
- **Tests:** the fake world's task tests answer each upstream command (micro's argv and report, js3 alone, js3's A/B
  with the JSON kept and compare-results' argv, js2 from A's checkout and a run that prints no JSON, a void run and its
  rerun, twice void, a bad guard at the start and forced, the load polled then the rest slept once, another task
  beside it, a failed command's 30 lines, Linux's per-VM libraries); **the real run-jsc-benchmarks** (ante's
  `~/src/WebKit`, ruby) given wk's A/B argv with `--prepare-only` in a scratch tree: exit 0, every VM invocation of
  its runscript preceded by that VM's own `LD_LIBRARY_PATH`, each as often as the other (skipped where no checkout).
  The wheels test reads the two numpy digests. Not tested by a real tool: compare-results (no scipy on ante), JetStream's
  JSON line, the bench role's apt step.

## wk bench's browser suites through run-benchmark (K5), 2026-12-03

- **In code:** `sp2`, `sp3`, `motionmark` are rows of the suite table (a Mac, `mac-release`): for each arm
  `Tools/Scripts/run-benchmark --plan <speedometer2|speedometer3|motionmark> --browser minibrowser --platform osx
  --build-directory <arm's products, build/Release/Release> --count <rounds> --diagnose-directory '' --output-file
  <run>/<arm>.json`, from A's checkout, as steps of the bench task (pueued is the logged-in session's launchd agent, so
  MiniBrowser opens there, Track Q). Alone, `run-benchmark --read-results-json <run>/A.json` is the result (upstream's
  table: "Speedometer-3:Score: 20.2pt stdev=1.5% per-iteration=[...]"); in an A/B, compare-results of A.json against
  B.json, as for JetStream (its step is now one, `result.out`). The suite table's `later` column, which no row uses
  now, is deleted.
- **Tests:** sp3 alone (run-benchmark's argv and the reading's, the summary), motionmark's A/B (both arms and
  compare-results), sp2's plan; **the real run-benchmark** of ante's checkout given the result step's argv on a
  Speedometer 3 JSON: exit 0 and its table's line (it autoinstalled `dnslib` into that checkout once, from the
  network).

## wk bench upstream-run, live, 2026-12-03 (bbcc130e, 246ffe0d)

- **Published and deployed:** each commit pushed through alce; `LC_ALL=C.UTF-8 ./wk selftest` in a scratch clone on
  alce: at bbcc130e 1034 tests OK (skipped=6), at 246ffe0d 1037 tests OK (skipped=7). Typed on alce: `wk machine setup
  moose` at bbcc130e, exit 0, `changed=2` (wk's checkout; **the bench role installed `python3-scipy`**: moose's
  python3 then imports scipy 1.11.4, numpy 1.26.4; `~/moose-setup-upstream.log`), and at 246ffe0d, exit 0, `changed=1`
  (`-k5.log`); `wk machine setup tolken` at 246ffe0d, exit 0, `changed=5` (**the four steps of the wheels block** and
  the checkout; `~/tolken-setup-upstream.log`): `pip freeze --user` says numpy 2.0.2 (its macOS 14 arm64 wheel),
  scipy 1.13.1 (macOS 12 arm64), the three pyobjc 11.1, and the proof's import passed.
- **moose, micro A/A** (a fresh workspace `kup`, `wk build kup jsc-release` at 890d700682a8; from ante `wk bench kup
  micro --against kup --rounds 6 --detach --on moose -- ArrayBuffer-DataView-alloc-long-lived
  ArrayBuffer-DataView-alloc-large-long-lived`, task 26; `wk status kup --wait` exit 0). The log: "sleeps 7 min for
  the rest: 0 min since kup:build:jsc-release ended ..." once, then run-jsc-benchmarks; every guard ok at start and
  end (load 0.21 and 0.34 below 32.0, no process above 10%). `wk bench kup --last`, upstream's report:

      "A" at /home/jmichaud/wk/ws/kup/build/JSCOnly/Release/bin/jsc
          export LD_LIBRARY_PATH=/home/jmichaud/wk/ws/kup/build/JSCOnly/Release/lib
      "B" at /home/jmichaud/wk/ws/kup/build/JSCOnly/Release/bin/jsc   (the same)
      Collected 6 samples per benchmark/VM, with 6 VM invocations per benchmark. ...
      ArrayBuffer-DataView-alloc-large-long-lived   67.8762+-1.3264  !  77.1615+-6.5905  ! definitely 1.1368x slower
      ArrayBuffer-DataView-alloc-long-lived         17.4132+-0.2832     17.2959+-0.2838
      <geometric>                                   34.3767+-0.3739  !  36.5058+-1.6338  ! definitely 1.0619x slower

  **Upstream called an A/A "definitely 1.1368x slower"**: the same jsc as A and B, B's interval four times A's. Not
  explained (moose's arm B was again the wide one, as K4's runs found an arm wider with no cause); it is upstream's
  word, and an A/A that says "definitely" is what the agents' method has to be read against: one run is no
  conclusion.
- **moose, js3 A/A** (`wk bench kup js3 --against kup --rounds 2 --detach --on moose`, task 27, 4 runs of cli.js and
  compare-results on the server): `a mean = 127.27125`, `b mean = 127.11625`, `pValue = 0.8805094174`, "(Bigger means
  are better.) 1.001 times worse", "Results ARE NOT significant". compare-results ran on moose with the distribution's
  scipy. `wk rm kup --yes`; `on-moose`, `jspi-linux`, `prof` untouched.
- **tolken, micro A/A** (`bench` against itself at 39d44ee622db, every guard ok in `wk doctor --on tolken` first;
  task 6): `"A"`/`"B"` at `.../cmake-mac/Release/jsc`, 6 samples each:
  `ArrayBuffer-DataView-alloc-long-lived 3.7299+-0.1683 / 3.6843+-0.1675 might be 1.0124x faster`;
  `...-large-long-lived 9.2531+-0.2161 ? 9.3561+-0.2962 ? might be 1.0111x slower`;
  `<geometric> 5.8738+-0.1705 / 5.8708+-0.2180 might be 1.0005x faster`. No "definitely".
- **tolken, sp3, not passed.** `wk bench bench sp3 --rounds 2` first refused: "products: .../build/Release/Release
  records no commit it was built of / fix: wk build bench mac-release"; the remedy (task 7, about a minute) recorded
  39d44ee622db. Then the cpu guard refused twice, not forced: "mediaanalysisd takes 182% of a core, BackgroundShortc
  takes 60% ..., siriactionsd 19%, axassetsd 11%" just after the build, and a minute later "launchd takes 12%"; the
  third try queued (task 8). The task slept to the rest's end (15 min after a port build), then run-benchmark fetched
  Speedometer 3.1 (commit 1386415be8fe), served it, closed MiniBrowser and opened ours with the page: **MiniBrowser
  ran the first iteration to its result** (served 16:27:57, "Cleaning Benchmark" 16:28:16). Then, in the success
  branch of `webserver_benchmark_runner.py` `_run_one_test`, `os.listdir(self._diagnose_dir)` (None: it lists the
  working directory) and `_save_screenshot_to_path(None, 'test-successful-screenshot-...')`: `TypeError: expected
  str, bytes or os.PathLike object, not NoneType`, exit 1. wk's summary said "FAILED: Tools/Scripts/run-benchmark
  exited 1; the last 30 lines of its log, .../4-sp3/1/A.out:" and the traceback (K6's 30 lines, seen live).
  **Why:** WebKit bug 292793 (85f74665fde1, 2025-05, "MacOS WebKit performance benchmarks should upload screenshot on
  every run") screenshots every successful run with `screencapture`; `--diagnose-directory ''`, which Track Q chose
  so that no Screen Recording consent panel would sit over the browser, is now a crash. The same code is at WebKit's
  tip read on ante (9886646db5bf), and in the webdriver runner. The crash left MiniBrowser running (pid 16309, the
  task ended before upstream's close): ended by hand (`kill 16309`) and none left. Not changed in wk: a diagnose
  directory would take the screenshot, whose consent panel (Track Q: one sat over the browser for four hours) would
  cover MiniBrowser from the second iteration on, and no guard reads a panel; Screen Recording's grants
  (`/Library/Application Support/com.apple.TCC/TCC.db`) are not readable even by root over ssh ("authorization
  denied"). PLAN's N11 is the person's choice.
- **Not proven:** a browser suite's result (none ran through), an A/B that resolves a real difference, a void run and
  its rerun live (no guard went bad at an end). The second moose setup read scipy and skipped the install (`ok`,
  `skipping`).

## Screen Recording for run-benchmark's screenshot: whose, and the guard (N11), 2026-12-03

The person's decision on N11: grant Screen Recording once, at tolken's screen.

- **Whose consent it is, read on tolken** (macOS 27.2.1, pueue 4.0.5), not guessed: the same preflight,
  `CGPreflightScreenCaptureAccess()` from `/usr/bin/python3 -I` through ctypes (asks no consent, raises no panel), typed
  once in an ssh session and once as a pueue task (`pueue add --group default`), then `log show --predicate 'subsystem
  == "com.apple.TCC"'` over that minute. tccd's lines:
  over ssh `AUTHREQ_ATTRIBUTION: ... responsible={TCCDProcess: identifier=a.out, pid=355, auid=0, euid=0,
  responsible_path=/usr/local/bin/tailscaled ...}`; as a task `responsible={TCCDProcess: identifier=pueued, pid=463,
  auid=501, euid=501, responsible_path=/Users/jmichaud/wk/cache/pueue-4.0.5/pueued, ...}, requesting={... com.apple.python3
  ...}`, then `BUNDLE_ATTRIBUTION: executable path file:///Users/jmichaud/wk/cache/pueue-4.0.5/pueued resolves to
  attributed bundle: (null)` and `ReqResult(Auth Right: Unknown (None), promptType: 1 ...)`. Both printed 0 (not
  granted). So a run-benchmark task's `screencapture` asks the consent of **pueued, the binary at
  `~/wk/cache/pueue-4.0.5/pueued`** (ad-hoc signed, `Identifier=pueued`, no team), and a read over ssh says nothing of
  it (it reads tailscaled's). A pueue pin that moves is another path, and its grant is to be given again.
  pueued's launchd agent `wk.pueued` has `KeepAlive`: a "Quit & Reopen" macOS offers after a grant restarts it.
- **In code:** a guard `screen capture` (the doctor's name column is 14 wide; TCC's service is
  kTCCServiceScreenCapture), on a Mac, read for `wk doctor` and for a browser suite (sp2, sp3, motionmark), not for the
  shell's: the preflight run as a one-shot task (`Tasks.read`: `pueue add --immediate` in pueue's default group,
  `pueue wait` cut at 60 s, its log, `pueue remove`; a read, so a readonly `wk doctor` may make it). 1 is ok, 0 is
  missing with the remedy "at the screen of tolken: System Settings, Privacy & Security, Screen & System Audio
  Recording: +, shift-command-G /Users/jmichaud/wk/cache/pueue-4.0.5/pueued, Open, and pueued switched on"; anything
  else unknown. `wk bench <ws> sp3` refuses before queuing without it (`--force` crosses). `wk machine install`'s Mac
  steps gain it as step 7; PLAN's M-P as step 6.
- **Tests:** the guard's rows (ok, missing with its remedy, a task that did not end, a preflight that printed
  something else) and that it is read through the task queue, not over the machine's own run; `wk bench x sp3`
  refused with it, `js3` not reading it; the real pueue client's read against the fake daemon (started at once beside
  a running task, removed after; one that does not end killed and removed; a failed one's exit code; pueue down
  refused); the install's steps.
  `./wk selftest` on ante: 1042 tests OK (skipped=2).

## run-benchmark's diagnose directory (K5, after N11), 2026-12-03

- **In code:** sp2, sp3 and motionmark give run-benchmark `--diagnose-directory <run>/<attempt>/diagnose/<arm>` in
  place of `''`: one directory an arm, since upstream takes its success screenshot only where none is yet
  (`test-successful-screenshot-*`) and writes `run-benchmark-http.log` there, so B's would be skipped and A's log
  overwritten in a shared one. A failure's diagnostics go there too. Tests: sp3 alone and motionmark's A/B with each
  arm's directory. `./wk selftest` on ante: 1042 tests OK (skipped=2). Not run live: it waits for the person's grant
  (the `screen capture` row).

## The `screen capture` row, live, 2026-12-03 (de31d771, 5ff7e763)

- Published through alce; `LC_ALL=C.UTF-8 ./wk selftest` in a scratch clone on alce: 1042 tests OK (skipped=7). Typed
  on alce: `wk machine setup tolken`, exit 0, `changed=1` (wk's checkout; `~/tolken-setup-n11.log`).
- `wk doctor --on tolken` typed on alce: `MISSING  screen capture pueued may not record the screen, and run-benchmark
  screenshots each run`, `fix: at the screen of tolken: System Settings, Privacy & Security, Screen & System Audio
  Recording: +, shift-command-G /Users/jmichaud/wk/cache/pueue-4.0.5/pueued, Open, and pueued switched on`; every
  other guard ok. tccd's log for that second: `AUTHREQ_ATTRIBUTION ... responsible={TCCDProcess: identifier=pueued,
  pid=463, ... responsible_path=/Users/jmichaud/wk/cache/pueue-4.0.5/pueued}` (the row's task), and the queue
  afterwards holds no `wk:read` task. `wk bench bench sp3 --on tolken --dry-run`: refused naming the row and its
  remedy, exit 1, nothing queued.
- **For the person**, at tolken's screen: the grant (the remedy above; PLAN M-P step 6). Then `wk doctor --on tolken`
  says `ok  screen capture  pueued may record the screen`, and sp3 is run again for K5. Not known until then: whether
  macOS asks again later for a non-bundled binary (Sequoia's periodic "bypass the private window picker" prompt), and
  whether a grant needs pueued restarted to reach its tasks (each task's capture is a new process, asked anew).

## Screen Recording asked by the setup (N11's request), 2026-12-03

- **Read on tolken by the coordinator (18:35):** a pueue task running `CGRequestScreenCaptureAccess()` through ctypes,
  after `CGPreflightScreenCaptureAccess()` printed False (the request itself returned False at once), raised macOS's
  consent panel for pueued; the person answered it ("It worked"), and `wk doctor --on tolken` then said `ok  screen
  capture  pueued may record the screen`.
- **In code:** the bench role's `screen.yml` (a Mac, after the pueue role): a one-shot task of pueued's (`pueue add
  --immediate` in the default group, labelled `wk:setup`; `pueue wait`, cut at 60 s; `pueue log --json --full`; `pueue
  remove` whatever happens) runs `roles/bench/files/screen_capture.py` under `wk_mac_python` (moved to
  `group_vars/all.json`, shared by the xcode and bench roles): granted, it prints `granted` and asks nothing; else it
  requests and prints `asked`, which is the task's `changed`. Anything else fails the setup. Check mode asks nothing.
  The `screen capture` row's remedy and `wk machine install`'s step 7 (and PLAN's M-P step 6) are now: answer the panel
  pueued raises during the setup (Open System Settings) and switch pueued on, with the +/shift-command-G path only for a
  dismissed panel.
- **Tests:** the task file played by a real Ansible against a pueue and a CoreGraphics of the test's (asked once and
  changed, nothing asked and changed=0 once granted, nothing at all in check mode, the task removed after, a script that
  says neither fails and is removed); the row's and the install's new words. `./wk selftest` on ante: 1044 tests OK
  (skipped=2).

## Notifications and panels on a Mac's screen: the `panels` guard (K8), 2026-12-03

- **What was on tolken's screen at 18:37** (a `screencapture` by a one-shot pueue task, pueued now having Screen
  Recording; and `CGWindowListCopyWindowInfo` from the same task): the menu bar (`Window Server` `Menubar`, layer 24),
  the Dock (layer 20), three desktop widgets of Notification Center at the desktop's layer (-2147483601: `Month`,
  `Forecast`, `Featured`), and **Notification Center's window over the whole screen (1470x956, layer 23, titled
  `Notification Center`) holding three persistent notifications**: "See what's new in macOS 27" (Tips), "App Background
  Activity: "pueued" can run in the background" (Background Task Management, from the setup's launchd agent), and
  "Data Access Blocked: "tailscaled" tried to access your data from other apps" (TCC, from something typed over ssh).
- **An agent's own mistake, at 18:50:** the first window reader, run over ssh to compare, called
  `CGWindowListCreateImage` for tailscaled (which has no Screen Recording) and **raised macOS's consent panel
  "tailscaled would like to record this computer's screen and audio"** (`universalAccessAuthWarn`, layer 0, 461x181),
  and the person, asked by it, approved it: **tailscaled now holds Screen Recording on tolken because of this**; the
  person may switch it off (System Settings, Privacy & Security, Screen & System Audio Recording) once nothing reads the
  screen over ssh, which nothing of wk's does. Unlike the preflight, taking an image asks. The rule since: whatever
  touches screen capture or window titles on a Mac runs as a pueue task (pueued's grant), never over ssh. The guard's reader now preflights first and takes no image without the grant (`unseen`).
- **Notification Center's window is there whether it shows anything or not** is not proven (nothing was dismissed to
  see), so a window counts only where CoreGraphics' image of it alone holds a pixel that is not transparent: read on
  tolken, its image held 590572 non-transparent pixels of 5.6 million with the three notifications shown; the menu bar's
  image held none.
- **In code:** `lib/wk/bench/guards.py`'s `panels` (after `screen capture`; a Mac; read for the browser suites, not the
  shell's; at the task's start and end as every guard): `PANELS`, run by a one-shot task (its images need pueued's
  Screen Recording), lists the windows on screen and keeps each above the desktop that is either of a program that is
  not a regular application (`NSRunningApplication.activationPolicy`: Notification Center, UserNotificationCenter,
  IOUIAgent, universalAccessAuthWarning, SecurityAgent are agents, with no list of names) or above the normal level,
  never the Window Server's (menu bar, the recording indicator), the Dock's or MiniBrowser's; it counts where the image
  shows a pixel. Missing names each `owner's 'title'`, fix "dismiss each at the screen of <machine>"; a window whose
  image is not given, a reader without the grant, a list that did not end, unknown. Live on tolken from a task: `panel
  Notification Center 'Notification Center'` and `panel universalAccessAuthWarn 'Screen Recording'`, `read 13`; over
  ssh: `unseen`, and no panel raised.
- **Tests:** the row's readings (missing with both of 18:50's, an owner without a title, unseen, no grant, a list that
  did not end, a task that did not end), that it is read by a task, that sp3 refuses on it and js3 does not read it;
  `PANELS` itself run by this machine's python3 against a CoreGraphics and AppKit of the test's (an agent's window, one
  above normal, a regular app's normal window, the desktop's, MiniBrowser's, a transparent one, no image; and with no
  grant no image is taken). `./wk selftest` on ante: 1048 tests OK (skipped=2).
- **Quieting the sources in the setup, what was tried on tolken (macOS 27.2.1); nothing is adopted, as none is both
  supported and read back:**
  - Focus / Do Not Disturb: `~/Library/DoNotDisturb/DB` is "Operation not permitted" (TCC) even to the user; the
    DoNotDisturb framework's `DNDStateService.queryCurrentStateWithError_` from a task returned nothing and
    `DNDModeAssertionService.activeModeAssertionWithError_` None (its clients are entitled); `shortcuts list` is empty (a
    Focus shortcut is made in the GUI). Mozilla's fleet-wide Focus write failed with EPERM (STATUS.md, 2026-12-01).
  - Per-app notification styles: the `com.apple.ncprefs` domain does not exist on 27.2.1, and usernoted's
    `~/Library/Group Containers/group.com.apple.usernoted` is "Operation not permitted" (TCC).
  - The USB-C accessory prompt (IOUIAgent): no preference of it in `/Library/Preferences` or root's; System Settings'
    "Allow accessories to connect" and MDM's restriction are its only ways found.
  - Tips' "What's new": tipsd's own state (`TPSWelcomeNotificationViewedVersion = 27`) says it is shown once a major
    version; writing tipsd's private keys is not a supported way. Background Task Management's notice comes once, when
    a launchd agent is added (the setup's `wk.pueued`); the "Data Access Blocked" one, when an ssh session touches a
    protected folder. Each is avoided by not causing it, and the guard says when one is there.
  - Desktop widgets (three, drawn at the desktop's level, under the browser) are not panels and are left; System
    Settings' "Show widgets: On Desktop" (`com.apple.WindowManager` `StandardHideWidgets`) is a candidate for Track Q's Q4
    (measure before adopting).

## The display set back at each benchmark's start (K9), 2026-12-03

- **Why:** `wk doctor --on tolken` said at 18:35 `MISSING display: the brightness is 0.5000, not 0.0625`: the person
  had raised it at the screen. The person then: "We should lower the brightness before each bench run too."
- **In code:** a guard may have a `fix`, wk's own way to put it right with no person (`lib/wk/bench/guards.py`); only
  `display` has one, the setup's `ansible/roles/xcode/files/brightness.py <wk_display_brightness>` from wk's checkout,
  run as the user by `/usr/bin/python3 -I` (the pin set, automatic brightness off, both read back; `set`, `kept`, or exit
  1 naming what did not stay). A benchmark's task, after the waits, runs each fix ("sets the display: set" in the log,
  `guards.json`'s `fixed` per run), then reads every guard: a fix that failed leaves the guard bad and the run unrun.
  `wk bench` typed does not refuse a bad guard that has a fix ("the display: ...; wk sets it at the start"); one that
  is unread is refused as before. `wk doctor` reports it as it is, its remedy the setup.
- **Tests:** the typed check queues with the display bad and says so, and refuses it unread; the task sets it before
  its start's reading, logs and keeps what the fix said, and a fix that fails leaves the run unrun; the program's path
  is a file in the checkout. `./wk selftest` on ante: 1050 tests OK (skipped=2).

## Live: the setup's request, the panels guard and the display's cause, 2026-12-03 evening (11604f9e, e53b3be2, ff3caa16)

- **The display's 0.5 at 18:35:** the person raised the brightness themselves at tolken's screen (their word); the
  setup below set it back, and since K9 every benchmark's task does.
- Published through alce; `LC_ALL=C.UTF-8 ./wk selftest` in a scratch clone on alce at ff3caa16: 1050 tests OK
  (skipped=7). Typed on alce, `wk machine setup tolken` (alce's `~/tolken-setup-k9-1.log`): exit 0, `ok=70 changed=2`
  (wk's checkout, and the display task, which set 0.0625 back); the bench role's screen task `ok` (pueued granted: it
  asked nothing). Again (`-2.log`): exit 0, `ok=70 changed=0`.
- `wk doctor --on tolken` typed on alce: every guard ok (`screen capture` ok, `display brightness 0.0625, automatic
  brightness off`, the rest 3 h 12 min) but **`MISSING panels  on screen: Notification Center's 'Notification
  Center'`, `fix: dismiss each at the screen of tolken`** (the three notifications of 18:37; tailscaled's consent panel
  is gone, answered by the person). `wk bench bench sp3 --rounds 2 --on tolken --dry-run`: refused naming it, nothing
  queued.
- **For the person, at tolken's screen:** dismiss the three notifications (Tips' "See what's new in macOS 27",
  "App Background Activity" for pueued, "Data Access Blocked" for tailscaled). Then K5's sp3 is run (not forced).
  Not proven until then: that Notification Center's window, showing nothing, reads as no panel (its image's pixels).
- The probes of this record in tolken's `/tmp` (`wk-windows.py`, `wk-winimg.py`, `wk-panels.py`, `wk-dnd.py`,
  `wk-astask.sh`, `wk-shot.png`) are removed.

## Upstream's container: `wkdev-create` and `wkdev-enter` (U1), 2026-12-03

- **Why:** the person, 2026-12-03: use upstream's `wkdev-create`/`wkdev-enter` outright, "we don't need extensive
  sandboxing since the machines have nothing on them, we just need to protect credentials"; agents get upstream's
  passwordless sudo; buildbox4 "trusted ... simple and minimally invasive", one path for every Linux server.
- **In code:** the sdk role clones webkit-container-sdk (`wk_sdk_repo`) at `wkdev-sdk-<image tag>` into
  `cache/webkit-container-sdk-<tag>` (`wk gc` keeps it, `wk doctor`'s `sdk checkout` row), asserts its
  `print-sdk-version` is the image's tag, and enables the user's `podman.socket`. `wk new` runs `wkdev-create --name
  wk-<ws> --home <home> --shared-dir <wk home> --shell /bin/bash --no-pull`, `podman update --memory --memory-swap
  --cpus` with `limits`, then `wkdev-enter ... -- true`, which waits for upstream's initialisation. Every command,
  shell and task is `env WKDEV_SDK=<sdk> <sdk>/scripts/host-only/wkdev-enter --quiet --exec --name wk-<ws> [--no-tty]
  --additional-flags '--workdir <dir> --env WK_WORKSPACE=<ws> [--env <LOGIN>...]' -- <argv>`. The share is a drop-in
  of the user manager's `user.slice` (`user.slice.d/wk.conf`, the same `MemoryMax`, no swap, `CPUQuota`), where
  rootless podman makes every container (`CgroupParent` `user.slice`, read on moose); pueued runs there too, and
  `wk.slice.j2` is gone. A container wkdev-create did not make (no `wkdev.home-path` label) is `broken`, and `wk
  enter` refuses it naming `podman rm --force wk-<ws>`; wk never replaces it. Inside a container the machine is the
  hostname without `wk-<ws>.`. Deleted: wk's `podman run` (`--init`, `--uts=host`, `--pids-limit=-1`, `seccomp`,
  `--cgroup-parent=wk.slice`, the mounts, `HOME`).
- **Measured on moose before the code, with a probe container `wk-probe` made by the tag's wkdev-create from a copy
  of the checkout in `/tmp` (removed after):** create 1.7 s; the first `wkdev-enter` 21.6 s (upstream's 20 s retry
  while `.wkdev-init` runs its apt update), later ones 1.0 s for `true`. Inside: `uid=1000`, hostname
  `wk-probe.moose`, `HOME=/home/jmichaud`, `sudo -n true` exit 0, `/sys/fs/cgroup/memory.max` `max` (hence `podman
  update`), the wk home at its own path; `--env NAME` in `--additional-flags` takes the value from wkdev-enter's
  environment; argv after `--` arrives whole (spaces, a newline, `$HOME` and quotes unexpanded). `wkdev-create`
  itself enabled `podman.socket`, which was `disabled`. A drop-in `user.slice.d/wk.conf` (written by hand, the same
  values as `wk.slice`) reads back `MemoryMax=125735796736`, `MemorySwapMax=0`, `CPUQuotaPerSecUSec=1min 20s`, and
  the cgroup's `memory.max` and `cpu.max` `8000000 100000`; the setup now writes it.
- **Credentials, measured on moose with two probe containers:** with upstream's host pid namespace every process is
  visible, but `/proc/<pid>/environ` of a host process and of a process in another container is `Permission denied`
  from a container, under its sudo too (each container is its own user namespace); in the same container it is
  read (as before, and as `wk enter`'s warning says). What the container now opens: `systemd-run --user` from inside
  ran a command on the host (the session bus is mounted), and `podman-host ps` listed the host's containers,
  `wk-on-moose`, `wk-jspi-linux` and `wk-prof` among them (the podman socket). So an agent in any workspace can
  reach the person's other sessions on the server through the host; before, it could only by planting a file in
  the writable home or wk's checkout for the person's next shell. DESIGN.md (Credentials) now says so: a login is
  kept from an agent by never being given to it, and `wk enter` already names every agent on the server, not only
  the workspace's. No person's login is in a server's process environment outside `wk enter`'s shell (and its host
  side, `wk` and `wkdev-enter`), `wk new <ws> <repo>` and `wk sync`'s one git process. Masking `podman.socket`
  would not close the session bus, so nothing is masked.
- **Tests:** the driver's argv (create, update, wait; exec, enter, task; logins by name and never their values), its
  state by the label, the refusal of an earlier wk's container, the end-to-end journeys with a fake wkdev-create
  and wkdev-enter, the hostname in a container, the doctor row and the pin; the checkout task by a real Ansible
  against a repository of the test's (cloned at the tag, `changed=0` again, a tag whose version is another refused).
  `./wk selftest` on ante: 1051 tests OK (skipped=2), before the checkout test's two.
- **Moving the person's workspaces** (`on-moose`, `jspi-linux`, `prof` on moose; buildbox4's when it is set up):
  their containers keep running and wk leaves them, but `wk enter`, `wk build` and the rest refuse each, naming
  `podman rm --force wk-<ws>`. Typed by the person on moose when nothing of theirs runs in it, then `wk enter <ws>`
  makes it with wkdev-create (the checkout, builds and ccache are in the wk home and stay). Afterwards, once no
  container uses it, `rm ~/.config/systemd/user/wk.slice` on moose (no migration code: PLAN rule 5).

## The relay goes (U2), 2026-12-03

- **In code:** every container is in the host's network (upstream's `--network host`), so the controller's tunnel
  forwards the injector to the shared machine's own loopback (`-R 127.0.0.1:<injector port>:<controller>:<port>`)
  in place of `run/injector.sock`, and an agent's proxy, `http://127.0.0.1:<port>`, is unchanged.
  `lib/wk/creds/relay.py` and its tests are deleted; `wk doctor`'s injector row and `wk ai claude`'s check ask
  `http://127.0.0.1:<port>/`. The gateway role waits for the port instead of the socket; the unit's `ExecStartPre`
  removes `api.sock` alone. Every user of the machine can use the claude.ai login through that port, and none can
  read it: the person's decision (its users are trusted).
- **Not run on buildbox4** (the person's approval first). What `wk machine setup buildbox4` would change there, and
  what to read before it:
  1. (Superseded 2026-12-04 by the person: "Why are you checking for gpu and xhost? Ignore that. It sounds like you
     are adding a bunch of ad hoc checks instead of careful layering", and "Trust in upstream wkdev": no such reading
     is taken; wkdev-create does its own steps, and a setup or tunnel that fails says so in its log.) Read first: `ssh buildbox4 'command -v nvidia-smi; lsmod | grep -c ^nvidia; ss -ltn "sport = :3128"; echo $HOME;
     command -v xhost; systemctl --user is-enabled podman.socket'`. An NVIDIA GPU with `nvidia-smi` makes
     wkdev-create run `wkdev-setup-nvidia-gpu-for-container` and `sudo tee /etc/modprobe.d/...` plus an initramfs
     rebuild at each create: stop there (the machine is not wk's to change; no sudo there anyway). A port 3128 held
     by another user makes the tunnel fail (`ExitOnForwardFailure`), its API socket with it: choose another
     `injector_port`.
  2. The user's own: `~/.config/systemd/user/user.slice.d/wk.conf` (the share, `memory=96G`, `cores=64`, the same
     ceiling `wk.slice` had, now over every rootless container of the login), `wk-pueued.service` moved to
     `user.slice`, `podman.socket` enabled and started, `~/wk/cache/webkit-container-sdk-<tag>` cloned. No system
     unit, sysctl, package or file outside the home.
  3. On alce: the tunnel's unit rewritten and restarted (`-R 127.0.0.1:3128:...`).
  4. buildbox4's existing container `wk-on-buildbox4` (an earlier wk's, under `wk.slice`) is refused by `wk enter`
     until the person types `podman rm --force wk-on-buildbox4`; the next `wk enter` makes it with wkdev-create.
     Its relay ends with it. Then `rm ~/.config/systemd/user/wk.slice` there.
- **Tests:** the agent's proxy, the tunnel check refusing a session and `--force`, the doctor row, against the fake
  forward. `./wk selftest` on ante: 1051 tests OK (skipped=2).

## Upstream's container, live on moose (U1), 2026-12-03 (3b807b05, 7f064c3a)

- `wk machine setup moose`, typed on alce at 7f064c3a: `ok=62 changed=5`. Afterwards on moose:
  `cache/webkit-container-sdk-2.55-v6-e170d4c`, `user.slice` `MemoryMax=125735796736` from `user.slice.d/wk.conf`,
  `wk-pueued` `Slice=user.slice`, `podman.socket` active. `wk ls`: `jspi-linux`, `on-moose` and `prof` `broken` (their
  containers an earlier wk's, still running, untouched); `wk enter prof -- true` refused naming `podman rm --force
  wk-prof`, which said "on here" (a Machine of this one is `here`): fixed, the refusal names the fleet's name.
- A throwaway workspace `u1probe`: `wk new` 35 s (the mirror's fetch, the clone, wkdev-create, upstream's first
  initialisation). `CgroupParent` `user.slice`; `podman inspect` shows `Memory 0` after `podman update`, yet inside
  `memory.max` 125735796736, `cpu.max` `8000000 100000`, `memory.swap.max` 0 (the cgroup is what counts). In `wk
  enter u1probe`: hostname `wk-u1probe.moose`, `sudo -n true` exit 0, `WK_WORKSPACE=u1probe`, the checkout as the
  directory, `wk ls` typed inside knows moose; git-webkit's setup ran with the logins. In `wk ai claude u1probe -- -p`:
  `sudo -n true` 0; no login variable in its environment (the two matches of the names were `GIT_CONFIG_VALUE_1` and
  `_5`, env.sh's helper scripts, no value); `git push --dry-run fork` refused with the helper's words for an agent.
- `wk build u1probe jsc-debug`: 2 min 59 s cold (ccache 0/541); `wk run u1probe -- -e 'print(6*7)'`: 42; `wk test
  u1probe -- stress/array-push.js`: its variants run, 0 failures, 20 s. `wk build u1probe jsc-release --detach`, `--kill`
  once 7 compiles ran: killed, and 15 s later no ninja or compile of the workspace was left (the guard through
  wkdev-enter). gdb: `gdb -p` on a sleep in the same shell is refused as the user (`ptrace`: Yama's scope 1, as
  before), `sudo gdb -p` attaches (upstream's `SYS_PTRACE` with its sudo). `wk rm u1probe --yes` removed it.
- `./wk selftest` at 7f064c3a in a scratch clone on alce (`/tmp/wk-selftest-u12-1414443`, under `LC_ALL=C.UTF-8`: my ssh's locale is unknown there and made Ansible's tests fail at start): 1051 tests OK (skipped=7).

## Track Q's measurements as `wk bench` runs, lid open (K7), 2026-12-03 evening (tolken at ff3caa16)

Every number below is what `wk bench` and upstream printed (run-jsc-benchmarks' report, JetStream's cli.js score
lines, compare-results); nothing was timed or computed by hand. Typed on alce as `wk bench bench <suite> ... --detach
--on tolken`, waited with `wk status bench --wait`, read with `wk bench bench --last` and each run's `guards.json`.
Workspace `bench` (39d44ee622db), its `jsc-release`; lid open, `wk doctor --on tolken` ok on every guard but `panels`
(Notification Center, read by browser suites only). The run directories are `~/wk/ws/bench/build/bench/<n>-<suite>/`
on tolken. No `--force`; no run VOID or NOT RUN; no guard refused but the one below.

| run | what | upstream's result | guards at start / end |
| --- | --- | --- | --- |
| 5-js3 | A/A, 5 rounds an arm (A1..A5, then B1..B5, 41 s a leg) | a mean 480.870, b mean 478.244, p 0.116, 1.005 times worse, NOT significant | Nominal / Nominal; load 1.44 / 2.59 |
| 6-micro | A/A, 20 rounds, 8 microbenchmarks (array-prototype-map array-push-0 for-of-iterate-array-values json-parse-double regexp-exec set-has string-replace-generic json-parse-leaf-object) | no "definitely"; `<geometric>` 8.2600+-0.0373 / 8.3045+-0.0377, "might be 1.0054x slower" (`string-replace-generic`, `set-has`, `for-of` "might be" 1.2 to 2.4% slower) | Nominal / Nominal; 2.00 / 2.21 |
| 7-js3 | alone, 10 legs in a row, rested 4 h 41 min | 480.54, 478.64, 481.94, 480.16, 480.04, 478.91, 477.42, 475.55, 477.63, 477.55 | Nominal / Nominal; 2.16 / 2.45 |
| 8-js3 | alone, 10 legs, queued behind a cold `jsc-release` of a throwaway workspace `k7heat` (657 steps, 2 min 49 s); the task waited for the load (5.52) then slept 6 min to the rest's 8 | 486.42, 478.82, 476.85, 480.37, 480.79, 478.16, 479.21, 477.12, 480.78, 477.90 | Nominal / Nominal; 1.50 / 2.50; rest 8 / 14 min |
| 9-js3 | A/A, 5 rounds an arm | a mean 479.869, b mean 478.728, p 0.307, 1.002 times worse, NOT significant | Nominal / Nominal; 2.33 / 2.63 |
| 10-micro | A/A, 40 rounds, the same 8 | no "definitely"; `<geometric>` 8.4570+-0.0234 / 8.4553+-0.0275, "might be 1.0002x faster" (`string-replace-generic` "might be 1.0105x slower" again) | Nominal / Nominal; 2.35 / 2.03 |
| 11-js3 | alone, 10 legs, queued at the end of a `mac-release` of a throwaway `k7port` (40 min 7 s); the task slept 14 min to the rest's 15 | 478.39, 478.17, 484.33, 475.99, 476.49, 478.49, 478.34, 475.73, 481.34, 476.51 | Nominal / Nominal; 1.41 / 2.54; rest 15 / 21 min |

- **Noise floor.** JetStream 3 in jsc: the 30 legs of 7-, 8- and 11-js3 (one build) lie in 475.55 to 486.42; two A/A of 5
  rounds an arm say NOT significant (p 0.12, 0.31), each with B 0.2 to 0.5% lower. Microbenchmarks: an A/A of 20
  rounds is resolved by upstream to about +-0.45% on the geometric mean, of 40 rounds to +-0.3%, and neither says
  "definitely" (the moose A/A of 6 rounds did, above). **Run to run** the same 8 microbenchmarks moved more than a run's
  own interval: geometric mean 8.2600+-0.0373 (6-micro) and 8.4570+-0.0234 (10-micro), 30 min apart, both arms alike.
  So a difference is only to be read inside one run of upstream's (both arms interleaved), never across runs.
- **Heat.** The thermal guard read Nominal at the start and end of all 7 runs, including 8 min after a jsc build and
  15 min after a port build; it voided nothing. Not read during the builds.
- **Rest (`wk_bench_rest` jsc 480 s, port 900 s).** After the rest, the first legs were 486.42 (the highest of the 30)
  after the jsc build and 478.39 after the port build: no leg after either is outside the rested runs' range. So
  neither rest is too lax. Whether they are too strict cannot be seen without a run started earlier, which only
  `--force` (the person's) would do: left as they are. The load guard did work: it held 8-js3 at 5.52 after the build.
- **Uptime (900 s):** not measured (no restart of tolken).
- **Load (0.4 a core, 4.0 on tolken):** at rest and at each run's end the readings were 1.41 to 2.63, single-threaded
  jsc running: the bound stands. **No threshold in `guards.py` is changed.**
- **Drift over consecutive legs.** In each 10-leg run the first legs are the highest and the last ones lowest
  (7-js3: 480.54 then 477.42 to 477.55 over legs 7 to 10; 8-js3: 486.42 then 477.12 to 480.78), at Nominal throughout.
  `js2`/`js3`'s A/B runs the arms one after the other (A's rounds, then B's), so that drift falls on B: both A/A
  put B lower (1.005 and 1.002 times worse), not significant at 5 rounds. **For the person:** whether `js2`/`js3`
  alternate the arms' cli.js runs (A, B, A, B), which is interleaving that the 2026-12-03 decision took out of wk;
  run-jsc-benchmarks (`micro`) interleaves by itself and is unaffected.
- **Found:**
  - The `cpu` guard refuses `wk bench` typed while a build runs (`xcodebuild takes 88% of a core`), where the
    rest and other-task guards say "the task waits": a benchmark cannot be queued behind a running build. Queued
    in the build's first seconds (8-js3) or at its end (11-js3), it was accepted. Not changed (not K7's).
  - `wk rm` of a workspace removes its tasks from pueue's list, so the rest guard then names the build before it
    (9-js3 read "5 h 7 min since bench:build:mac-release" one minute after `k7heat`'s removal): the known "a rest
    guard sees only the tasks pueue still lists", seen live.
- `k7heat` and `k7port` removed (`wk rm --yes`); tolken's workspaces are `bench` and `jspi`, as before.

## The cpu guard waits for a build (K10), `wk rm` keeps the rest's build (K11), 2026-12-03 night (tolken at efa094d7)

- **K10** (634416e0). Before queuing, while a task of wk's runs, a process above the share is `waits` ("..., while
  <task> runs"), not a refusal: the build's compilers end with it, and the benchmark's task, queued behind it in the one
  group, reads the cpu again at its start as before (a process still busy there runs nothing). Which task started a
  process is not read; a busy process of no task's typed beside a build is named at the start, not before queuing.
- **K11** (efa094d7). `wk rm` and `wk gc` leave in pueue's list a build or test that ended less than a benchmark's
  longest rest ago (15 min, `guards.resting`); the rest guard still reads pueue's list alone, and the latest build within
  that rest is always kept, so its reading is what it was with nothing removed. `wk gc` (and so `wk machine setup`'s)
  takes it once it is older. No record of wk's.
- **Live on tolken** (`wk machine setup tolken` on alce: ok=70 changed=1), typed on alce: `wk new k10heat --on tolken`,
  `wk build k10heat jsc-release --detach`; 56 s into the build `wk bench bench micro --rounds 4 --detach --on tolken`
  said "the task waits for the cpu: clang takes 74% of a core, ... while k10heat:build:jsc-release runs" (and for the
  load, 8.10, and the other tasks), queued task 19, exit 0. Once the build was done, `wk rm k10heat --yes`, then at once
  the same `wk bench`: "the task waits for the rest: 0 min since k10heat:build:jsc-release ended, and a benchmark rests
  8 min after a jsc build", queued task 20; `wk doctor --on tolken`'s rest row the same, `wait 8 min`. Task 19's own
  start reading, after the removal, "sleeps 6 min for the rest: 1 min since k10heat:build:jsc-release ended" (12-micro's
  log). No `--force`. `k10heat:build:jsc-release` stays in tolken's list until a `wk gc` past its 15 min.
- **Found, upstream's, for the person:** 12-micro and 13-micro (every microbenchmark, 4 rounds, at 39d44ee622db) end
  "done" with upstream's `<geometric>` ERROR in both: `finalizationRegistryCleanup`, `regexp-buffer-boundary-anchor-start`,
  `regexp-buffer-boundary-anchor-end`, `property-replace-and-setter-on-js-proxy`, `exceptions-simd` and one unnamed row
  ERROR in run-jsc-benchmarks' report (14 ERROR lines a log), so a run of all of them gives no geometric mean; named
  microbenchmarks (6-micro, 10-micro) are unaffected. Its progress lines also print a literal `-e` (an `echo -e` under
  sh). Neither is changed by wk.
- `./wk selftest` on ante: 1055 tests OK (skipped=2); in an alce scratch clone at efa094d7 with `LC_ALL=C.UTF-8`:
  1055 tests OK (skipped=7). tolken's workspaces are `bench` and `jspi`, as before.

## The person's decisions of 2026-12-04: buildbox4 set up, 64 GB, samply in containers, the shared cache, the arm box

- The person, 2026-12-04: "You may setup buildbox4 and remove containers there; wk samply should work in containers,
  and we don't need to worry about wkdev doing system things as long as it won't break other users of wkdev on
  buildbox4. Limit should be 64gb of ram. Then, set up arm-devbox-2 just like buildbox4. Always use the shared
  compilation cache when possible." In PLAN.md: B4a decided (B4b), P6 and P9, R4, Track S's S5 to S7.
- **S5.** `machines/buildbox4.conf` `memory=64G` (was 96G); `cores=64` unchanged (of 128; nothing said otherwise).
  The machine read 2026-12-04: 128 cores, 168 GB, no swap, load 0.7.

## buildbox4 set up at U1/U2's tree (S6), 2026-12-04

- **Found, the first setup** (alce's `~/bb4-setup-u2-1.log`): exit 2, `bench : Install scipy for compare-results`
  "Missing sudo password" (Track K's role asked apt for python3-scipy on every Linux server). Fixed (52a597bf): a
  shared machine is given no package, so the role neither asks nor installs it where the conf names a gateway, as
  the samply role is skipped there; an A/B's compare-results on buildbox4 fails on its import, as upstream's says.
- `wk machine setup buildbox4`, typed on alce at 52a597bf (`~/bb4-setup-u2-2.log`): exit 0, `ok=64 changed=7` (wk's
  checkout, the SDK clone, `podman.socket` started, pi, the agent's instructions, env.sh, `wk gc`); the first run had
  already written the tunnel's unit and restarted it, the slice's drop-in, pueued's unit and JetStream. Again
  (`~/bb4-setup-u2-3.log`): exit 0, `changed=0`. Then: alce's `wk-tunnel-buildbox4` active with `-R
  127.0.0.1:3128:100.76.223.32:3128`; on buildbox4 `127.0.0.1:3128` listening, `user.slice` `MemoryMax=68719476736`
  (64 GB), `MemorySwapMax=0`, `CPUQuotaPerSecUSec=1min 4s`, `wk-pueued` in `user.slice`, `podman.socket` active.
- `podman rm --force wk-on-buildbox4` (approved; only the old relay ran in it); then `wk enter on-buildbox4 -- true
  < /dev/null` remade it with wkdev-create, but **failed after 3 min 12 s**: "Container does not start". Measured:
  upstream's initialisation took 5 min 33 s, of which `[12/14] /jhbuild` 40 s and `[13/14] /opt/rust` 4 min 31 s:
  `.wkdev-init` chowns both whole when the user cannot write them, which is when the login's uid is not the image's
  user's (buildbox4 5035; moose 1000, where it skips both and the whole initialisation was 21 s). Overlay without
  metacopy (both machines) copies every file up for it. wkdev-enter's default wait is 10 tries 20 s apart (200 s).
  Fixed in the driver: the create's wait passes upstream's own `--max-retries 45` (15 min); every later entry keeps
  upstream's default, the initialisation being done. A cost of every new workspace on buildbox4: 5.5 min and a copy of
  /opt/rust in the user's container storage.
- In the remade container (`wk enter on-buildbox4 -- sh -c ...`): hostname `wk-on-buildbox4.buildbox4`, uid 5035, `sudo
  -n true` 0, `memory.max` 68719476736, `memory.swap.max` 0, `cpu.max` `6400000 100000`, `WK_WORKSPACE=on-buildbox4`,
  the checkout as directory; `CgroupParent` `user.slice`, the `wkdev.home-path` label. `wk ls`: `on-buildbox4 ready`.
- `rm ~/.config/systemd/user/wk.slice`, `daemon-reload`, `systemctl --user stop wk.slice` (empty): no wk slice left.
- `wk doctor --on buildbox4` on alce: exit 0, every row ok (the injector through the forwarded port: the login, 14
  days left).
- The person, 2026-12-04, while this ran: "Why are you checking for gpu and xhost? Ignore that. It sounds like you are
  adding a bunch of ad hoc checks instead of careful layering", and "Trust in upstream wkdev". So nothing is read
  before a setup or a container (the reading taken this morning is not recorded; U2's "Read first" is marked
  superseded, DESIGN.md's Shared machines says wkdev's steps are its own). The one change to how wkdev-enter is
  called is its own documented `--max-retries`, at the create's wait alone, for its own slow first initialisation:
  for the person to say whether it stays.
- `./wk selftest` on ante: 1055 tests OK (skipped=2).

## `wk samply` in a workspace's container (P9), 2026-12-04 (8a62a026)

- **In code** (8a62a026): the address samply serves on is the source of the machine's route to Tailscale's own
  100.100.100.100 (`python3 -I -c`, a datagram socket connected, nothing sent), not `tailscale ip -4`, which a
  container has not; the container is in the server's network (upstream's `--network host`), so samply inside binds
  the server's own tailnet address. Read on every machine before the change, against `tailscale ip -4`: moose
  100.113.9.14, tolken 100.117.239.37, alce 100.76.223.32, ante 100.87.5.118, the same both ways; buildbox4
  192.168.10.31 (its LAN: no tailnet). A shared machine off the tailnet (`gateway=`) is refused by its conf; its
  kernel's `perf_event_paranoid` above 1 is named as its admins', not a stage of wk's.
- `wk machine setup moose` and `buildbox4` on alce at 8a62a026: `changed=1` each (wk's checkout).
- **moose, live**, a throwaway workspace `p9probe` (`wk new` then `wk build p9probe jsc-release`: 5 min 45 s,
  ccache 0/541). Typed from ante on a terminal, `ssh -tt moose "wk enter p9probe -- wk samply p9probe -- -e '<a loop
  of 3e8>'"`: jsc printed its sum, then "serving the profile on the tailnet", samply's `Local server listening at
  http://100.113.9.14:3000` and the profiler URL naming that address. From alce (the controller), `curl` of the URL's
  `profile.json`: 200, 11037 bytes, gzip; decoded, jsc's main thread 583 samples; the symbol server's
  `symbolicate/v5` answered 200; `profile.json.syms.json` names JSC functions (`JSC::VM`, ...). Opening it on a device
  is P7's, the person's.
- **ctrl-C inside the container**, through a pseudo-terminal of a script on ante (`ssh -tt`, the byte 0x03 written
  once samply served): `wk-exit=0`, the ssh closed, and on moose no samply process was left.
- **Found: a dropped terminal does not end the server inside the container.** The first run's ssh was ended from ante
  (as a dropped connection): on moose `wk samply` and `samply load` were still running and `100.113.9.14:3000` still
  listening. Outside a container (P5) the same drop hangs both up. Inside, the process's terminal is the one podman
  exec made in the container, which a client gone does not hang up (upstream's wkdev-enter and podman). Not changed;
  for the person. The two processes were killed by hand (`kill`, the throwaway workspace's).
- **buildbox4:** samply cannot record there: `kernel.perf_event_paranoid` is 3 (Debian's), which lets no user and no
  container's root open perf events; only the machine's admins could lower it, for every user. So nothing was
  recorded or served there, and nothing was built to serve one through the controller (it would serve nothing). What
  wk says there is below (S7's workspace).

## buildbox4's home is not buildbox4's alone: another pueued took wk's socket, and its task broke podman, 2026-12-04 (work stopped)

Measured on buildbox4 after `wk new cache4` (a throwaway workspace for B4b, made in 7 min 59 s: wkdev-enter's wait
retried to 22 of 45) and `wk build cache4 jsc-release`, which failed in 7 s: "[FATAL] Cannot find container
'wk-cache4'" (pueue's `task_logs/0.log`).

- buildbox4 is an LXC container (`systemd-detect-virt`: `lxc`; `ps` lists 37 processes, all its own), and the home
  `/home/igalia/jmichaud` is the host's volume `ssd8704tb-home--igalia` bind-mounted in (`master:54`), the users from
  LDAP (`nslcd`).
- **wk's pueued on buildbox4 has not run since the first setup.** At 09:02:40 the setup restarted `wk-pueued` (its unit
  moved to `user.slice`); every start since says "There seems to be an active pueue daemon" (restart counter 762 by
  10:12). Yet `pueue status` answers and a Python `connect` to `~/wk/pueue/pueue_jmichaud.socket` succeeds, while no
  pueued is in buildbox4's process list and the socket is in neither `ss -xl` nor `/proc/net/unix`: the listener is
  in another network and pid namespace that shares this home. Before 09:02 buildbox4's own pueued logged "Failed to
  accept client: early eof" every ~5 s from 2026-12-03 11:04 to 09:02:35 (14382 times): another `wk-pueued` restart
  loop's own check, probing the socket. So another machine (most likely a sibling LXC on the same host with the same
  home) runs `wk-pueued` from this home's `~/.config/systemd/user` (enabled there, so any machine where this login's
  user manager runs starts it), and since 09:02 it holds the socket and runs wk's tasks.
- **Its task broke podman on buildbox4.** The build's task ran there (10:11:59 to 10:12:00), and its podman, another
  build of podman, wrote `~/.local/share/containers/storage/libpod/bolt_state.db` and empty `vfs`, `vfs-containers`,
  `vfs-images`, `vfs-layers` into this home's container storage. Since then podman on buildbox4 prefers the BoltDB:
  every command says `User-selected graph driver "overlay" overwritten by graph driver "vfs" from database` and lists
  no container, though `wk-on-buildbox4` and `wk-cache4` still run (their conmons are there). `wk enter`, `wk build`
  and `wk rm` cannot work there until it is undone.
- **Not undone:** removing those five paths (all created at 10:11:59 to 10:12:14, empty but for the lock files and the
  32 kB db) was refused to the agent. For the person, on buildbox4, nothing of theirs running in a container:
  `cd ~/.local/share/containers/storage && rm -r libpod/bolt_state.db vfs vfs-containers vfs-images vfs-layers`, then
  `podman ps -a` lists `wk-on-buildbox4` and `wk-cache4`.
- **What this means for wk:** DESIGN.md assumes a server's home is its own. On a shared machine whose home other
  machines mount, what the setup enables in the home (`wk-pueued`, `podman.socket`, the `user.slice` drop-in with the
  64 GB share) is enabled on each of them, and the pueue directory, the container storage and the run directory are
  shared. Which machine the other one is, is not known from buildbox4 (it may be one the person or an earlier setup
  logged in to). For the person: whether wk's home on a shared machine must move off the shared home, or whether the
  other machine is to be found and its user manager stopped. Nothing was changed to work around it.
- Left on buildbox4: the throwaway workspace `cache4` (checkout and container), to be removed with `wk rm cache4 --yes`
  once podman answers. B4b's measurements (below) and S7 are stopped here.

## B4b and S7: read, not done, 2026-12-04

- **B4b (the shared cache), what was read before the work stopped; nothing changed, nothing measured live** (the
  "before" build is the one above that failed). The store answers from buildbox4 with no knock (`/status`: 5425278
  files, 623 GB); from moose it refuses at once (curl exit 7 in 0.14 s), so naming it on a machine that cannot reach
  it costs a refused connection a miss. Upstream's consumer setup is the SDK's `wkdev-setup-remote-ccache`:
  `remote_storage = http://wk-ccache-bazel.igalia.com:25689|layout=bazel|connect-timeout=500` and `reshare = true` in
  the user's ccache.conf (read and written, not read-only), and a knock script as `BUILD_WEBKIT_PRE_SCRIPT`, which
  build-webkit runs before a build (Tools/Scripts/build-webkit:311). wk's per-workspace `CCACHE_DIR` makes ccache
  read `$CCACHE_DIR/ccache.conf`, not the user's, so the store would be named in wk's line as
  `CCACHE_REMOTE_STORAGE=...|read-only=true`. In the SDK, build-webkit re-runs itself in a mount namespace where the
  checkout is `/sdk/webkit` (webkitdirs.pm, `maybeUseContainerSDKRootDir`), so a hit needs the build directory at
  upstream's `WebKitBuild/<Port>/<Config>` inside the checkout: with B4's other three departures, the trade-off for
  the port presets is unchanged from B4a's (their release would lose `-g`). Still to do, once buildbox4's podman
  answers: the JavaScriptCore target of `wpe-release`, `gtk-release` and `gtk-debug` with upstream's exact line in a
  wkdev-create container, with and without `CCACHE_DEPEND`, then the change and a whole cold `wpe-release` before and
  after.
- **S7 (arm-devbox-2), stopped before anything was set up.** `machines/devbox-arm64-2.conf` (`host=bbox-12-arm64`)
  through the gateway: from ante, first "Host key verification failed" (an unknown key, `StrictHostKeyChecking ask`
  for a remote machine), then with the key accepted "jmichaud@bbox-12-arm64: Permission denied (publickey,password)";
  from alce with the controller's `~/.ssh/id_wk_shared` through `igalia.com:6789` the same (its key accepted into
  alce's known_hosts on first contact). So neither key is authorised there, its architecture was not read, and the
  person authorises the controller's key on bbox-12-arm64 first (DESIGN.md, Shared machines). Given the shared home
  found on buildbox4, whether bbox-12-arm64's home is its own is to be read before its setup.

## Every user unit starts on its own machine alone (S8), 2026-12-04 (f53e5361)

The home buildbox4 found shared (above) is mounted by buildbox2, buildbox3 and buildbox4, LXC containers on one host
(established by the coordinator). buildbox3's user manager lingers, so it started the `wk-pueued` and `podman.socket`
buildbox4's setup had enabled in the home; its pueued held wk's socket, buildbox4's own restarted over 1000 times, and
a `wk build` typed on buildbox4 ran on buildbox3. The stray podman files on buildbox4 were removed and, with the
person's go-ahead, the coordinator stopped buildbox3's `wk-pueued`, `podman.socket`, `podman.service` and podman's
pause scope (N12). The person's decision: "add this condition".

- Every user unit wk installs carries `ConditionHost=` with the name of the machine whose setup wrote it: Ansible's
  `nodename` (gethostname's; `alce`, `moose`, `buildbox4` each report their conf's name), `wk_unit_host` in
  site.yml's play vars; the tunnel's is the controller's, read with `uname -n` there. Upstream's `podman.socket` is
  given the same in `~/.config/systemd/user/podman.socket.d/wk.conf`. The `user.slice` drop-in is left without.
- `./wk selftest` on ante: 1064 tests OK (skipped=2); `LC_ALL=C.UTF-8 ./wk selftest` in a scratch clone on alce:
  1064 tests OK (skipped=7). `tests/test_unit_host.py` renders each unit with a real Ansible and this machine's facts
  and asks `systemd-analyze condition` (true here, false for another name).
- `wk machine setup` typed on alce (logs `~/s8-setup-<machine>-<n>.log` on alce): alce `changed=3`, then
  `changed=0`; buildbox4 `changed=7` (its tunnel's unit on alce among them), then `changed=0`; moose `changed=5`,
  then `changed=0`. Each exit 0.
- `systemctl --user show -p ConditionResult -p ActiveState`: alce's `wk-api`, `wk-injector`, `wk-tunnel-buildbox4`
  (`ConditionHost=alce`) `yes`, `active`; buildbox4's `wk-pueued` and `podman.socket` (`ConditionHost=buildbox4`, the
  socket's from the drop-in) `yes`, `active`, `wk-pueued` with `NRestarts=0`; moose's two (`ConditionHost=moose`)
  `yes`, `active`.
- On buildbox4 with its own pueued running: `wk rm cache4 --yes` removed the throwaway workspace and its container
  (`podman ps -a` lists `wk-on-buildbox4` alone); `wk doctor --on buildbox4` from alce: every row ok, exit 0.
- Not touched: buildbox2 and buildbox3. buildbox3's user manager still holds the units as loaded before the
  condition; a start there after `systemctl --user daemon-reload` is skipped by the condition, and a boot loads them
  with it.

## S7 (devbox-arm64-2) read again, stopped on the controller's key, 2026-12-04

- From ante, through its `Host devbox-arm64-2` (`HostName bbox-12-arm64`, `ProxyJump igalia.com`), ante's key is
  authorised now (`wk ante` in `authorized_keys`): `aarch64`, `uname -n` `devbox-arm64-2`, 80 cores, 250 GB, Debian 12,
  podman 4.3.1, an LXC container (`systemd-detect-virt`). Its home is a mount of the host's
  `/dev/mapper/vgnvme-home--igalia` at `/home/igalia` (ext4), the same arrangement as buildbox4's, so it is likely
  shared with sibling containers: S8's condition is what covers that. The SDK image at wk's pin is arm64 (moose's).
- The gateway resolves the name `devbox-arm64-2` itself, to the same host key as `bbox-12-arm64`, so a conf named
  `devbox-arm64-2` needs no `host=` (a shared machine's Host block has no HostName).
- From alce, the controller's key (`~/.ssh/id_wk_shared`, `wk alce`) through `igalia.com:6789` is still refused
  ("Permission denied (publickey,password)", by either name; alce's known_hosts took the host key under the name
  `devbox-arm64-2` on that contact). Setup runs from the controller, and a person authorises its key (DESIGN.md,
  Shared machines), so nothing was set up and `machines/devbox-arm64-2.conf` is unchanged. Proposed when it goes
  ahead: `kind=linux`, `user=jmichaud`, `gateway=igalia.com:6789`, `memory=64G`, `cores=40` (half of 80, as buildbox4
  has 64 of 128).

## devbox-arm64-2 set up as a shared machine (S7), stopped at its containers' bound, 2026-12-04

The person authorised the controller's key there (N13). `machines/devbox-arm64-2.conf`: `kind=linux`,
`user=jmichaud`, `gateway=igalia.com:6789`, `memory=64G`, `cores=40` (b918f95c); its gateway resolves the name itself.

- `wk machine setup devbox-arm64-2` typed on alce (logs `~/s7-setup-devbox-arm64-2-<n>.log` there): exit 0,
  `ok=87 changed=45`; again exit 0, `changed=0`. `wk-tunnel-devbox-arm64-2` on alce, and `wk-pueued` and
  `podman.socket` there (`ConditionHost=devbox-arm64-2`): `ConditionResult=yes`, `active`; `~/wk/limits` 65536 MB and
  40 cores. The person's own containers there (`wkdev`, `jsc32`) were not touched.
- `wk machine check devbox-arm64-2 --from ante` (log `~/s7-check-devbox-arm64-2.log` on alce): exit 2. Every step up
  to "The workspace is bounded by wk's share of the machine" passed; that one failed, and its workspace was removed.
- **Why: podman 4.3.1 (Debian 12's) applies `podman update` to the container's init cgroup alone.** wkdev's
  containers run systemd, so the container's first process is in `libpod-<id>.scope/container`. On devbox-arm64-2 the
  64 GB and 40 cores land there, while the scope stays `memory.max max`. A `podman exec` (`wk enter`, so every build)
  runs in the scope: inside, `/sys/fs/cgroup/memory.max` is `max` and `cpu.max` `max 100000`, and the container's
  inspect still says `Memory 0`. On moose (podman 4.9.3) and buildbox4 (5.4.2) the scope holds the ceiling, and
  inside it reads 125735796736 and 68719476736. So `wk build` sized `jsc-release` to 80 jobs at 1536 MB. That build
  was killed at once (`wk build --kill`) and the throwaway workspace `s7tmp` was removed (`wk rm s7tmp --yes`).
  Other users stay bounded: wk's `user.slice` share (64 GB, no swap, 4000% CPU) holds everything of the person's
  there, the person's own containers included.
- The check step now reads the kernel's bound on the container's own cgroup (`State.CgroupPath`, the scope) instead
  of podman's config: it passes on moose and buildbox4 and fails on devbox-arm64-2, as it should.
- `wk doctor --on devbox-arm64-2`: exit 0, every row ok but `rest` (waits after the killed build).
- Not done: the check passing, and the throwaway `jsc-release` built and run. Giving the scope its ceiling on podman
  4.3 is a change to how wk bounds a container, and is for the person to decide (PLAN S7).

## The person's decisions of 2026-12-04, afternoon: no benchmarks on shared machines, podman 4.9, progress not a fixed wait, samply ended with its connection

The person, 2026-12-04: "Ab tasks won't happen on shared boxes. Do 3. ... Replace waiting with a check for forward
progress. Stop samply when drops". In PLAN.md: K15, S7 (decided), U3, P10. Commits 36b9e7f4, d2e4a651, 0a5eba39,
d9cd896c. `./wk selftest` on ante: 1072 tests OK (skipped=2).

- **K15, no benchmark on a shared machine** (36b9e7f4). `wk bench` is refused where the conf names a gateway, in the
  suite's own check, before any guard is read; `--force` does not cross it. `wk doctor` has no benchmark row there and
  site.yml gives a shared machine no bench role. Live on buildbox4 (at d9cd896c): `wk bench nows micro` exits 1, "buildbox4
  is a shared machine (its conf names a gateway), and no benchmark runs on one: its other users' work is the
  benchmark's noise"; `wk doctor --on buildbox4` from alce exits 0 with no load, rest, other tasks or cpu row; the
  setup's `wk gc` reclaimed buildbox4's JetStream 3 (`~/wk/cache` holds none).
- **S7, podman 4.9 or later** (d2e4a651). The sdk role's `podman.yml` asserts `podman --version` against
  `wk_podman_minimum` (4.9) first on every Linux server. `wk machine setup devbox-arm64-2` typed on alce
  (`~/s9-setup-devbox-arm64-2-1.log`): exit 2 at "sdk : Assert podman is 4.9 or later", "podman 4.3.1 on
  devbox-arm64-2 is older than 4.9, which wk needs: ... The admins of devbox-arm64-2 must upgrade podman to 4.9 or
  later"; `ok=40 changed=1` (wk's checkout, before the assertion). Nothing else changed there; the person's `wkdev` and
  `jsc32` not touched. **devbox-arm64-2 waits on its admins' podman upgrade.** moose (4.9.3) and buildbox4 (5.4.2) pass:
  at d2e4a651 moose `changed=3` (its checkout, the known hosts, and the sdk role removing a busybox image this agent's
  probe of `podman stats` had pulled), then `changed=0`; buildbox4 `changed=2` (its checkout; `wk gc` reclaiming
  JetStream 3), then `changed=0` (`~/s9-setup-<machine>-<n>.log` on alce). At d9cd896c each again `changed=1` (the
  checkout), then `changed=0` (`~/s9b-setup-<machine>-<n>.log`).
- **U3, the first entry waits while the initialisation progresses** (0a5eba39), in place of `--max-retries 45`:
  wkdev-enter's own wait, 30 tries 20 s apart (`wk_sdk_init_stall` 600 s), given again while `podman logs wk-<ws>`
  grows; a log that did not grow through a whole wait ends `wk new` with its last 30 lines and what wkdev-enter said.
  The progress signal is the init's own log (the journal, read by `podman logs`): the container's CPU time was read
  too (`podman stats` `CPUNano` answers on 4.9.3) and not used, since the container's systemd spends some while a step
  is stuck. The bound covers the longest silent step. Live at d9cd896c: `wk new u3probe` on buildbox4 exit 0 in 359 s;
  its log `[13/14] /opt/rust` at 15:06:27 and `[14/14]` at 15:10:52 (4 min 25 s silent, inside the bound, one wait);
  `/run/.wkdev-init-done` there. On moose exit 0 in 35 s. Both removed with `wk rm u3probe --yes`. The path where the
  wait is given again is proven by the tests alone: no live initialisation was silent for 10 min.
- **P10, a dropped connection ends what a terminal's command left in the container** (d9cd896c). A command on a terminal
  in a container carries `WK_SESSION=<wk's pid>` and runs under a shell on the server's side which, finding its
  terminal gone when wkdev-enter returns, `podman exec`s the kill loop of the task's GUARD on that mark. Live on moose,
  `u3probe` with `jsc-release` built: from ante on a pseudo-terminal, `ssh -tt moose "wk enter u3probe -- wk samply
  u3probe -- -e '<a loop of 3e8>'"`, and once samply said `Local server listening at http://100.113.9.14:3000` the ssh
  client was killed (SIGKILL). Read on moose each 1.5 s from then: the server's shell was running `podman exec
  wk-u3probe sh -c <the kill loop> WK_SESSION=...`, `samply load` and `:3000` gone within 3 s, and the loop itself done
  within 40 s (it greps every process's environment three times: the container shares the host's 1663 pids). After it,
  no samply process, nothing on :3000, no shell of wk's. Run twice; the same. A command that ends with its terminal
  still there runs no kill (`ssh -tt moose "wk enter u3probe -- sh -c 'exit 3'"`: exit 3 in 2 s). The person's
  `mya` sessions' `podman exec` were seen and not touched.
- `LC_ALL=C.UTF-8 ./wk selftest` in a scratch clone on alce, at d2e4a651 and at d9cd896c: 1067 and 1072 tests, two
  failures each, both in `test_machine.TestTheStatusComesBackThroughALoginThatLosesIt` (ctrl-C through a login's
  terminal: 0 where 130 was expected, and "^C" echoed); that class alone passes on alce. The same two fail in the
  same way at the base commit, 86e6eb97, in a scratch clone on alce run the same day (1064 tests, failures=2), where S8
  recorded 1064 OK: they are not this work's, and are not looked into here (for the person: a flaky or changed alce).

## A Mac is reached by OpenSSH on a tailnet port; wk's exit-code wrapper goes (Track T), 2026-12-04 (94ec40c0, 3b77d76f, 3721fd4a, f7c29033)

- **Why.** Tailscale's ssh server on macOS runs every command through `/usr/bin/login`, which exits 0 whatever the
  command did (M9; tailscale 1.104.7, `ssh/tailssh/incubator.go` tryExecLogin and loginArgs for darwin). It is known
  upstream: [tailscale#18256](https://github.com/tailscale/tailscale/issues/18256), fix
  [PR #22539](https://github.com/tailscale/tailscale/pull/22539) open, not merged; no supported workaround. The
  person's decision: keep Tailscale SSH; on Macs alone use it to install the keys, then plain OpenSSH; remove wk's
  wrapper. Linux keeps Tailscale SSH (its statuses are right).
- **T1 (94ec40c0).** site.yml's first play, over Tailscale SSH (port 22): the key of each machine on the tailnet in
  tolken's `~/.ssh/authorized_keys` (ante's `wk ante`, alce's `jmichaud@alce controller`, both existing; moose's `wk
  moose`, new: a server reaches a Mac too, by DESIGN's "servers into each other" and a workspace command typed on one
  for another's workspace, and Tailscale SSH needed no key for it; every tailnet machine's key is now made by the wk
  role's ssh.yml, the workstation's task moved there); `/etc/ssh/wk_sshd_config` (keys alone, `AllowUsers jmichaud`,
  PAM's account and session, Apple's crypto.conf, sftp; `sshd -t` checks it); `/Library/LaunchDaemons/wk.sshd.plist`,
  Apple's ssh.plist on port 2222 running `/usr/sbin/sshd -i -f /etc/ssh/wk_sshd_config`. Both files root:wheel 0644;
  launchd listens on `*:2222` (IPv4 and IPv6). Setups of tolken from alce: the first `changed=8`, the second
  `changed=0` (`~/t1-setup-tolken-{1,2}.log`). moose's key was made first by `--stage wk` (`~/t1-setup-moose-wk.log`).
- **T2: the tailnet's policy already let the port through.** Before the daemon, a TCP connect to tolken:2222 from
  ante, alce and moose was refused (it reached tolken), where a port the policy denies (moose to ante:22, moose to
  alce:22) times out. Nothing applied; wk manages no policy (`wk_tailnet_api` makes keys and retires nodes).
- **The exit codes, before any config changed (from ante):**

  | Line | LAN `192.168.1.41:22` (Remote Login's sshd) | tailnet `100.117.239.37:2222` (wk.sshd) |
  | --- | --- | --- |
  | `exit 3` | 3 | 3 |
  | `false` | 1 | 1 |
  | `nosuchcommand-xyz` | 127 | 127 |
  | `true` | 0 | 0 |
  | `kill -TERM $$` | | 255 (exit-signal) |

  Without a key: `Permission denied (publickey)`; the port offers `publickey` alone. From alce and moose, `exit 3` on
  2222 says 3.
- **Trust unchanged.** With no known_hosts at all and `StrictHostKeyChecking=yes`, ante, alce and moose connect to
  tolken:2222 through `KnownHostsCommand known_hosts.py %H` (ssh asks for `[tolken]:2222`); `ssh-keyscan -p 2222
  tolken`'s three keys are the tailnet's `sshHostKeys` for tolken and its `/etc/ssh/ssh_host_*_key.pub`.
- **Zed before the switch:** `zed ssh://jmichaud@tolken:2222/Users/jmichaud/wk/ws/myamac/src` on ante: Zed.log shows
  the remote platform discovered and the remote server started; on tolken it runs under `sshd-session`.
- **T3 (3b77d76f).** The wk role's tailnet block on every tailnet machine adds `Host tolken` / `Port 2222`. Setups typed
  on alce: alce `changed=3` then 0, ante `changed=6` then 1 (the GNOME settings' merge, which changes on every run
  there, not this), moose `changed=2` then 0 (`~/t3-setup-<m>-<n>.log`); `ssh -G tolken` on each says port 2222.
  Then tolken over the port: `changed=2`, then 0 (`~/t3-setup-tolken-{1,2}.log`).
- **T4 (3721fd4a).** wk's line is `"$SHELL" -lc <command>` again; the OSC mark, its tests and the "Last login"
  allowances are gone. 255 off a terminal is unreachable; on one it is passed on. Live from ante (wk at 3721fd4a):

  | Typed on ante | Exit |
  | --- | --- |
  | `wk --on tolken -- sh -c 'exit 3'` | 3 |
  | `wk --on tolken -- false` | 1 |
  | `wk --on tolken -- nosuchcommand-xyz` | 127 |
  | `wk status --on tolken` | 0 |
  | `wk doctor --on tolken` | 1 (lid closed, a notification on screen: the person's) |
  | `wk new tssh --on tolken` | 0 (18 s) |
  | `wk build tssh jsc-release` | 0 (164 s) |
  | `wk build tssh nosuch-preset` | 1 |
  | `wk run tssh -- -e 'throw 1'` | 3 (jsc's own, as typed on tolken) |
  | `wk run tssh -- -e 'quit(3)'` | 0: jsc's `quit()` exits `EXIT_SUCCESS` whatever its argument (jsc.cpp, `functionQuit`); typed on tolken it is 0 too |
  | on a terminal, ctrl-C: `wk --on tolken -- sleep 60` | 255, "Connection to tolken closed." |
  | on a terminal, ctrl-C: `wk run tssh -- -e 'for(;;){}'` | 130 (the far wk's) |
  | on a terminal, ctrl-C: `wk --on tolken -- sh -c 'trap "exit 7" INT; sleep 60 & wait'` | 7 |
  | `wk rm tssh --yes` | 0 |

  Nothing left running on tolken after the ctrl-Cs. `wk zed myamac` (the config's port): Zed.log shows the connection
  and the remote server started, under `sshd-session`.
- **T5 (f7c29033).** Nothing of wk's read the screen under tailscaled's grants: `wk doctor --on tolken` over sshd reads
  `screen capture` ok and the panels row's window list through tasks (pueued's grant), and tolken's setups over the
  port ran wallpaper.py and brightness.py with no consent asked. Neither ssh server can read the system TCC.db (no Full
  Disk Access), so which grants tailscaled holds was not read.
- **Suites:** `./wk selftest` on ante after T1: 1075 tests, one failure (the new play's tag, fixed and rerun); after T4:
  1070 tests, one failure in `TestLiveGuard` (a timing test of unchanged code; it passes on four reruns). At 2ebe8d0a:
  `./wk selftest` on ante 1070 OK (skipped=2); `LC_ALL=C.UTF-8 ./wk selftest` in alce's scratch clone (`~/scratch-ssh`,
  `~/t-selftest-alce.log`) 1070 OK (skipped=7), the two test_machine failures of the base commit gone with their class.
- **For the person:** tolken's Remote Login is on (Apple's sshd on `*:22` of the LAN, offering `publickey,password,
  keyboard-interactive`); wk neither needs nor set it, and it is the person's to keep or switch off. tailscaled's
  Screen Recording grant (2026-12-03) is no longer used by anything of wk's. The panels row names a notification on
  tolken's screen since the setup (likely macOS's "Background Items Added" for wk.sshd; not read): dismiss it there.
  tolken's lid reads closed.

## The A/B plan with PGO, across machines: designed, nothing run, 2026-12-04 evening (Track K, K12, K19, K20, K21)

The person asked for the plan to be finished: alternate A/B between outer `run-benchmark` runs of a few iterations
each, stitched by upstream; the noise driven as low as is honest; the Mac first, with the Linux server and the
Raspberry Pi 5, 4 and 3 in one overnight run with PGO builds; upstream and real projects over tools of wk's own.
Four readings were made (the previous tree's PGO and A/B code and handoffs on origin/main and origin/python-core;
upstream WebKit main's benchmark and PGO scripts, xcconfigs and CMake; the literature and the browser perf
infrastructures; wk's own code), and the design is in AB-STATUS.md with nine questions for the person (PLAN N14) and
two things only the person can do (N15: the MiniBrowser driver's PGO hook, upstream; N16: the boards).

- **Read, not run.** `compare-results` pools several files per arm itself (`benchmark_json_merge`), so stitching is a
  list of files. Upstream's CMake has PGO (`Source/cmake/WebKitCommon.cmake`, since 310954@main); upstream's Xcode
  build uses a profile only with Apple's internal SDK, and the open-source tree checks in none, so a plain
  mac-release carries no profile. `collect-pgo-profiles --browser minibrowser` fails today (no
  `pgo_profile_output_directories` on `OSXMiniDriver`). pueue 4 has `--after`, and fails the dependents of a failed
  task. The `-e` in run-jsc-benchmarks' progress lines is upstream's `echo -e` under dash (K14).
- **tolken, 2026-12-04 evening** (`wk --on tolken -- sh -c 'df -h /; ...'`): Mac16,12, 10 cores, 32 GB, 926 GB disk,
  598 GB free; workspaces `myamac` (Release 30 GB) and `myastack` (Debug 58 GB), both the person's; the `bench`
  workspace of K7 is gone.
- **The previous tree's measured numbers kept** (AB-STATUS.md): a mac-release-pgo instrumented build 65 min, its
  measured build never run for disk (56 + 45 + 71 GB); a leg of sp3 30 s, js3 60 s, motionmark 335 s; sp3's spread
  0.36 to 0.40% a round, 29 rounds a side for 0.3%; motionmark's run-to-run spread 3.5%.
- Suites not run: no code changed.
- **The same night, the person's answers folded in** (AB-STATUS.md, Questions): Q1 to Q9 as recommended ("This looks
  good"); tolken has plenty of disk; the Pi 3, 4 and 5 exist, both Yocto and Buildroot images must keep working, the
  Pi 4 and 5 take 32- and 64-bit builds, every board runs the browser and the jsc cli; every task may take the
  machine (governor, lockout, aggressive quiescing confirmed between runs: new K22); every device is on the tailnet
  over Wi-Fi, always. **Correction:** the previous tree's PGO worked (the person; its README: every macOS number and
  every 2.52 board number was a profile-guided build's); the "measured build never ran" above was one Tart guest's
  run of 2026-09-06. The old bench lab was read (origin/main `image/`, `boot/`, `bench/onboard/`, python-core's
  `board.py`): Yocto through upstream's `cross-toolchain-helper` (rpi3-32, rpi4-64, rpi5-64, rpi5-32), Buildroot from
  WPE's fork (rpi3; the Pi 4's never booted, no Pi 5 defconfig), no netboot and no power control by the person's
  rules, boot drivers that hung at times, run-benchmark on the workstation through a driver of its own. K21b is
  rewritten on it; K20's collection is wk's own steps over the plans plus upstream's `pgo-profile`, so the
  MiniBrowser driver's missing hook (N15) blocks nothing.
- 2026-12-04, 22:30: the person answered Q10 to Q13 ("Full lto, otherwise upstream defaults; images are built in
  workspaces via wk build preset, yocto rpi5 first. Previously, boot selection was working just fine without a smart
  plug. We should adapt upstream's driver, not make our own (note that it already supports iphones internally)").
  Folded into AB-STATUS.md and PLAN.md: K20's measured phase is `--lto-mode=full` / `-DLTO_MODE=full` and nothing
  else of the previous tree's; an image is `wk build <ws> <image preset>`, Yocto rpi5-64 first; the old tree's boot
  drivers come back as `wk board boot` (my reading that they hung was wrong; no smart plug, N16 corrected); a board
  is a device of its builder as an iPhone is of its Mac: run-benchmark on moose, the driver an adaptation of
  upstream's `browser_driver_manual.py` (2026, Igalia: a browser on "an embedded board" loading the host's server)
  and `linux_minibrowserwpe_driver.py`, launched and killed over ssh, registered with the factory, sent upstream;
  nothing of wk's on the board, a pueue group per board on moose. Upstream's open tree has no iOS driver (the
  listing of `browser_driver/` read 2026-12-04: manual, linux, osx drivers only); the internal one is the shape.
  N14 is done. Nothing run: no code changed.

## The Mac A/B in code: K12 (legs alternated, stitched by upstream) and K13 (notifications dismissed), 2026-12-04 night

The person, 22:30: "Finish the plan, then start on mac benchmarking end to end. Start the timer again, you are running
unattended." Done in code, nothing run live (below, why):

- **K12.** `lib/wk/bench/suites.py`: a run is legs (`Leg`), one upstream run of one arm each, built by `alternating`
  (`--rounds` rounds of a leg per arm, A B then B A); `--rounds` is outer rounds for every suite, and a browser leg is
  run-benchmark at its plan's own count (no `--count`). `lib/wk/bench/run.py`: the guards are read after every leg,
  never during one; a bad reading voids that leg alone, its directory moves to `void-<leg>/`, the waits are waited out
  again, the fixes run, and the leg runs once more; a second void leg in the run ends it NOT MEASURED. The run
  directory is flat now: `<leg>/out`, `<leg>/result.json`, `<leg>/diagnose/`, `result.out`, `summary.txt`,
  `guards.json` keyed `fixed`, `start`, then each leg (`1-A`, `1-A void`, `1-A fixed`, ...). An A/B's result is
  `compare-results -a <A's legs> -b <B's legs>`; alone, a browser suite's is `run-benchmark --read-results-json` of
  each leg (upstream's `benchmark_json_merge` has no command line, read 2026-12-04), a JetStream suite's each leg's
  score line. Speedometer 3's payload is pinned: `wk_speedometer3` (release/3.1's head 1386415be8fe on 2026-12-04,
  the archive's sha256 recorded), fetched by the bench role as JetStream 3 is (`wk_bench_payloads`, one
  `payload.yml`), given to run-benchmark as `--local-copy`; Speedometer 2's plan pins an in-tree archive and
  MotionMark's a commit of its own, so those need nothing. `wk gc` keeps both pins (`bench.hooks.pins`).
- **K13.** `guards.accessibility`: pueued may use the Accessibility API, read by a task's `AXIsProcessTrusted` (over
  ssh on tolken it reads False for sshd, as expected; the symbols `kAXTrustedCheckOptionPrompt` and `kCFBooleanTrue`
  resolve through ctypes, probed 2026-12-04). The bench role's `accessibility.yml` asks once by a task's
  `AXIsProcessTrustedWithOptions` with the prompt (`accessibility.py`, ctypes, a CFDictionary of CoreFoundation's own
  callbacks), the mirror of `screen.yml`. The panels guard's `fix` is `dismiss.py` as a task: through pyobjc's
  ApplicationServices (pinned with CoreText beside Cocoa and Quartz, 11.1, the cp39 universal2 wheels' sha256 from
  PyPI) it performs the first action described "Close" or "Clear All" under Notification Center's windows, again
  until none is left, and prints `dismissed <n>: <what>`; nothing of another process is touched, so a consent panel
  stays the person's and the run does not start. The panels are read for every suite now, not the browser's alone.
  Notification Center on tolken is pid 437, `com.apple.notificationcenterui`; its python3 has no
  `ApplicationServices` yet (the setup installs it).
- **Tests:** 129 in the bench, guards, doctor and gc modules pass; the whole selftest on ante is running as this is
  written (a first run from a snapshot of tracked files alone failed 5 tests for the snapshot's own reasons: the
  untracked new role files, and a scratch path holding `-j`).
- **Live, blocked by the person:** tolken's lid reads closed (`wk doctor --on tolken`, 22:40: `MISSING lid closed`)
  and Notification Center's window is on screen; every suite refuses on the lid before queuing, and an agent may not
  force. The setup on tolken (wheels, the pinned Speedometer 3, the Accessibility panel) is the next live step, typed
  on alce once this is published; the panel is answered at the screen. Then AB-STATUS's K13 steps 5.2 to 5.5, K5's
  sp3 alone, and K12's js3 A/A.
- **K22 on the Mac, 2026-12-04 night:** the lockout is in code (`Command.runs`, `dispatch.owned`: enter, run,
  samply, ai, new, sync and doctor refused while a bench task runs on the server, naming it; builds and benches
  queue; status reads). Read on tolken through a one-shot task (`launchctl print gui/501`): the session holds no
  launch agent of the user's but `wk.pueued` and `com.openssh.ssh-agent`, and 448 of Apple's, so there is no list
  of the user's to boot out; Apple's are SIP's and K18's to measure, if ever. `tmutil destinationinfo`: "No
  destinations configured", so Time Machine has nothing to back up; a `time machine` guard reads it (ok with no
  destination, or with one and `AutoBackup` 0; bad otherwise, `sudo tmutil disable` the person's). Bluetooth's
  `ControllerPowerState` key does not exist in `/Library/Preferences/com.apple.Bluetooth` on macOS 27 (K16 reads it
  another way). The Mac's K22 is then: the lockout, K13's dismissal, K12's reading after every leg, and what the
  setup already declares. The Linux and board fixes stay under K22 for K21's moose and K21b.
- **K20 in code, 2026-12-05 night:** `lib/wk/bench/pgo.py`, the presets `jsc-release-pgo` (Linux and the Mac) and
  `mac-release-pgo`, `wk build` of one a task re-entering wk for the three phases, `wk bench`'s default presets now
  the PGO ones (the bench tests' fixtures moved to the `-pgo` products). Read upstream for it (2026-12-05): Xcode's
  `ENABLE_LLVM_PROFILE_GENERATION=YES` adds a bare `-fprofile-generate` (BaseTarget.xcconfig), and each framework
  compiles its own profile file name in, `/private/tmp/WebKitPGO/<Framework>_%m_pid%p%c.profraw` on macOS and
  `%t/WebKitPGO/...` on iOS (JavaScriptCore's InitializeThreading.cpp; `LLVM_PROFILE_FILE` overrides it), which is
  why the old tree's profiles came out named; `pgo-profile merge` resolves frameworks from those names (`name_%m...`,
  llvm_profile_utils.py), so a jsc leg is given `LLVM_PROFILE_FILE=<raw>/JavaScriptCore_%m_pid%p%c.profraw`; the
  Xcode use path is `WK_ENABLE_CLANG_PGO_USE=YES` (libJavaScriptCore.xcconfig, computed YES only with the internal
  SDK, so passed on the command line) with `WK_COMPRESSED_OPTIMIZATION_PROFILE_FOLDER/<arch>/<Project>.profdata.compressed`;
  CMake's is `-DLTO_MODE=full -DUSE_PGO_PROFILE=ON -DPGO_PROFILE_PATH=<one .profdata>` (one profile for all, so a
  port on CMake, wpe, is K21b's). Live: nothing (the lid); jsc-release-pgo on moose in a workspace of the agent's own
  is the next live step.
- **The setup of tolken, 2026-12-05 00:50 (from alce, at 92084ab3):** ok=95 changed=12 failed=0. It installed the two
  wheels (pyobjc-framework-applicationservices, -coretext), checked out the controller's commit, fetched the pinned
  Speedometer 3 into `cache/speedometer3-1386415be8fe`, and its Accessibility task said `asked`: macOS's consent panel
  for pueued is on tolken's screen. `wk doctor --on tolken` after it: `MISSING accessibility pueued may not use the
  Accessibility API`, and `MISSING panels on screen: Notification Center's 'Notification Center',
  universalAccessAuthWarn's 'Device Control and Data Access'` (the consent panel's title on macOS 27; the panels
  guard names it and the dismisser leaves it alone, by construction); `time machine no destination` ok; the lid still
  closed. **For the person (N17):** at tolken's screen, answer the panel (Open System Settings, pueued switched on
  under Privacy & Security, Accessibility), and open the lid; then every suite and the PGO build can run.
- **K21a in code, 2026-12-05 night:** `wk ab` (`lib/wk/cmd/ab.py`, tests/test_ab.py), `wk bench <ws> <suite> --last`,
  and the products guard waiting on a build of the preset queued ahead, so a chain of builds and benches queues at
  once. **The setup of moose (01:20, from alce at 0f3074b7) failed** in the bench role: K13's Accessibility import
  was placed between the screen task's import and its Mac-only `when`, so the Accessibility program (macOS
  frameworks through ctypes) ran on Linux and the role failed on its answer; `when: "'mac' in group_names"` on both
  imports now. moose got the rest (ok=41 changed=6): the commit, the pinned payloads. The setup is run again after
  the fix is published.
- **K20 live on moose, 2026-12-05 02:05, first try:** moose set up again at ad972d64 (ok=70 changed=2 failed=0), a
  workspace `k20` of the agent's own made there, `wk build k20 jsc-release-pgo --on moose --detach` queued as task 8,
  which **failed at once, exit 2**: the task re-enters `wk build`, whose "k20 is already building" barrier read the
  task's own label before the PGO re-entry was reached. The fake world had no such task while re-entering; it has
  now, and the re-entry is read first. Queued again after the fix is published.
- **K20 live on moose, second try (02:20, task 9 at 7076be70):** the re-entry fix held (the task ran its phases); the
  instrumented build ended at 2465 of 2664 steps, NOT BUILT: `Building Swift Module 'wtf'`, `error: unknown argument:
  '-fprofile-generate'`. Upstream's WebKitMacros.cmake hands `PGO_COMPILE_OPTIONS` to every language of a library
  target, and WTF has three Swift sources on Linux when `ENABLE_BACK_FORWARD_LIST_SWIFT` or `ENABLE_IPC_TESTING_SWIFT`
  is on (the default where the toolchain allows); its own `WEBKIT_SCOPE_OPTIONS_TO_NON_SWIFT` would scope them (N18).
  wk's CMake PGO builds turn those two prototype features off in both builds (SWIFT_OFF); the plain jsc-release keeps
  them, so a PGO build differs from it there and nowhere in JavaScriptCore. Also seen: CMake accepted
  `-DENABLE_LLVM_PROFILE_GENERATION=ON` in the SDK container (the clang profile runtime is there), 76 jobs. Queued
  again after the fix is published.
- **K20 live on moose, third try (02:55, task 10 at 8651c063):** phase 1 built (the Swift switch held; 76 jobs), the
  JetStream 3 leg ran under the instrumented jsc (Overall Score 106.21 pts, wall time 177 s), and `pgo-profile merge`
  found no `.profraw`: the leg's output begins "LLVM Profile Error: Neither __llvm_profile_counter_bias nor
  __llvm_profile_bitmap_bias is defined", the runtime refusing a file name with `%c` (continuous mode) on a build
  without runtime counter relocation, and writing nothing. The jsc leg's name is `JavaScriptCore_%m_pid%p.profraw`
  now; the Mac's frameworks keep their compiled-in `%c`, which Darwin supports. Queued again after the fix.
- **K20 live on moose, fourth try (03:25, task 11 at d708a4ef):** the profile was written this time: `JavaScriptCore_
  1443024864902778376_0_pid4139174.profraw`, 11.5 MB (and a 128-byte one of the shell's), and `pgo-profile merge` made
  `JavaScriptCore.profdata` (8.7 MB) "successfully", then failed: it processes "JavaScriptCore, WebCore, WebKit as
  required" and found no WebCore input. So a jsc build merges with the toolchain's own `llvm-profdata merge --sparse`
  (LLVM 21.1.6 at `/jhbuild/install/bin` in the container, on PATH; Xcode's through xcrun), the one call upstream's
  script makes per framework; the gate stays upstream's `summarize`. Queued again after the fix.
- **K20 live on moose, fifth try (03:55, task 12 at 5da7195d):** the merge by llvm-profdata held
  (`JavaScriptCore.profdata`: `llvm-profdata show` says 23703 functions, maximum function count 361830369, total
  count 7.98e10; JetStream 3 under the instrumented jsc 105.53 pts), and the gate read 0 functions: upstream's
  `pgo-profile summarize` printed nothing for it (exit 0, empty; its parse of `show --all-functions
  --value-cutoff=10` through c++filt finds no "Function count" line on LLVM 21.1.6). The gate reads `llvm-profdata
  show`'s totals itself now, as the previous tree did. Queued again after the fix.
- **K20 live on moose, sixth try (04:25, task 13 at eb719c85):** the gate passed (`profile JavaScriptCore: 23713
  functions counted, the top count 543828804`) and the measured build failed at CMake's configure: "Could NOT find
  Threads", its first link check failing under `-flto=full` because the container's default linker is `ld.bfd`,
  which wants `LLVMgold.so` (absent); upstream picks lld for the build itself (OptionsCommon.cmake, LTO or
  DEVELOPER_MODE) but after that check. Probed in the container: `clang -flto=full -fuse-ld=lld` links, `clang
  -flto=full` alone does not. The Linux measured build names lld in CMake's linker flags from the start (LLD); a
  Mac's CMake build does not (ld64 links LTO). Queued again after the fix.
- **K20 live on moose, seventh try (04:55, task 14 at 8f088915): BUILT.** `jsc-release-pgo` end to end in one task:
  the instrumented build (incremental this time), the JetStream 3 collection under it (106.79 pts, 177 s), the
  profile gate (`23722 functions counted, the top count 724971576`), the measured build with the profile and full
  LTO, "WebKit is now built (35m:10s)", of which the final full-LTO link of libJavaScriptCore was about 30 min on
  one core at 26 GB resident (full LTO serialises the link; Q10's cost on Linux; ThinLTO would parallelise it).
  Products in `k20/build/JSCOnly/Release-pgo`, `wk-built` recorded. Seen on the way: `wk status --wait` calls the
  task stalled after 1800 s of silence and returns 3 while the link runs on (K14's loose end: a phase's output
  reaches the task log only at its end; the link itself prints nothing), so the chain waited on pueue directly.
  Next, queued at once: `wk bench k20 js3 --against k20 --rounds 3 --on moose`, K12's first live check, an A/A of
  one build through the stitching.
- **The built jsc-release-pgo crashes (05:50):** `wk bench k20 js3 --against k20 --rounds 3` (task 15) FAILED on its
  first leg, `sh exited 134`, its output empty; `wk run k20 --preset jsc-release-pgo -- -e 'print(42)'` exits 139,
  and gdb in the container: `WTFCrashWithInfo` from `WTF::Vector<Script>::reserveCapacity` (CrashOnOverflow) in
  `CommandLine::parseArguments`, jsc.cpp:470, the shell's first Vector append. The instrumented jsc (no LTO) ran
  JetStream 3 three times, so the measured build's full LTO or its profile use is the difference. Isolating: a
  jsc-release with `-DLTO_MODE=full` alone (no profile) is building in `k20/build/JSCOnly/lto-only` by the same
  flags (a diagnostic build in the agent's own workspace, through `wk enter`); its `jsc -e 'print(42)'` says which.
  In code since: the PGO build runs its measured jsc once (`-e 1`) and ends NOT BUILT "the measured jsc crashes" on
  a crash, so a bench never meets it. **For the person (N19):** on Linux, full LTO (Q10) and the profile give a jsc
  that crashes at startup; ThinLTO (`-DLTO_MODE=thin`, which also parallelises the 30-minute link) or no LTO are
  the alternatives, pending the isolation.
- **Isolation, 06:45:** a jsc-release built with `-DLTO_MODE=full` and lld alone, no profile, by the same flags
  (`k20/build/JSCOnly/lto-only`, 23 min, the link most of it): its `jsc -e 'print(42)'` prints 42. So full LTO alone
  is fine on moose, and the crash is the profile's use under full LTO. The third cell, the profile alone with no
  LTO (`k20/build/JSCOnly/pgo-only`, the merged JavaScriptCore.profdata of task 14), is building.
- **Isolation complete, 07:05:** the profile alone, no LTO (`k20/build/JSCOnly/pgo-only`, built in 9 min 05 s): its
  `jsc -e 'print(42)'` prints 42. So on moose: full LTO alone works, the profile alone works, and the profile under
  full LTO gives a jsc that crashes in its argument parsing. Until the person decides N19, the Linux measured build
  takes the profile without LTO (what works, and what the previous tree did off the Mac); the Mac's keeps
  `--lto-mode=full` (Q10; Xcode's ld64, untested there).
- **The Mac A/B's parts, end to end on moose, 08:10 (38c9f73f):** `wk build k20 jsc-release-pgo` (task 16) built
  with the profile and no LTO and passed its smoke run; `wk bench k20 js3 --against k20 --rounds 3` (task 17, K12's
  first live check, an A/A of one build through the stitching) ran its six legs in the order 1-A 1-B 2-B 2-A 3-A
  3-B after the 8-minute rest, every guard reading ok after each leg, and compare-results over A's three JSONs and
  B's three said: a mean 137.56455, b mean 138.37626, pValue 0.0483735950, 1.006 times better, **Results ARE
  significant**. One build against itself, 0.6% apart at p 0.048: that is the noise floor's size on moose for js3
  in jsc at 3 rounds, and upstream's 0.05 threshold with no correction calls it a difference. K12's check 1 ("no
  significant difference") is not met at 3 rounds; a 5-round A/A (task 18) is queued to see whether more rounds
  settle it (`wk bench k20 js3 --last --on moose` in the morning). While it runs, `wk enter k20 --on moose` was
  refused: "a benchmark owns moose: k20:bench:js3 runs (task 18)", K22's lockout live. The PGO jsc's JetStream 3 on
  moose: about 138 pts (the instrumented one 106). Everything of the Mac's own waits on N17.
- **The 5-round A/A (task 18, 2026-12-05, read 14:14):** one build against itself, js3 in jsc on moose, 5 rounds:
  a mean 137.68623, b mean 138.22866, pValue 0.2936542796, 1.004 times better, **Results ARE NOT significant**.
  K12's check 1 holds at 5 rounds (0.4% apart, p 0.29) where 3 rounds called 0.6% significant (p 0.048): the
  default for jsc on moose should be 5 rounds, not 3.
- **N18 confirmed, no fix sent (the person, 14:00):** in the tree at e21d46645393, upstream's CMake PGO (94556bd2d2ae,
  2026-04-10) gives `PGO_COMPILE_OPTIONS` to every language of a library target; the Swift feature option came
  2026-05-07 and WTF's Swift sources 2026-11-24 (4071afa32da3), so no PGO build upstream ever compiled Swift with it,
  and upstream's "no issues" is right for upstream's time. SWIFT_OFF stays in wk (PLAN.md, N18 done).
- **N19 investigated (the person, 14:00: "Keep full pgo, investigate"), 14:20 to 15:10:** three diagnostic builds
  at once in the agent's k20 workspace on moose, by the measured build's own flags: `pgo-lto` (the repro),
  `pgo-lto-nopm` (HAVE_PRESERVE_MOST left undefined by a one-line change in the workspace's cmake, reverted) and
  `pgo-thinlto`. ThinLTO with the profile crashed first (its link is parallel; exit 139), and gdb on it: SIGABRT
  from `WTFCrashWithInfo` in `Vector<Script, ...>::reserveCapacity`, Vector.h:347, `crashIfBorrowed`'s
  RELEASE_ASSERT, with `mainCommandLine.m_scripts` = {m_buffer 0xffffe8010100, m_capacity 1970164568, m_isBorrowed
  1, m_size 0}. Hardware watchpoints on the global: the buffer pointer was `allocateBuffer`'s own fastMalloc
  result; the capacity word was written garbage at Vector.h:1469 right after. The disassembly of reserveCapacity
  (the jsc executable): `mov x10, x0` (newCapacity) before `bl fastMalloc@plt`, `orr w8, w8, w10` after, so the
  caller kept the value in x10 across the call, which the preserve_most calling convention allows (upstream's
  WebKitCompilerFlags.cmake defines HAVE_PRESERVE_MOST=1 under any LTO_MODE, Compiler.h gives it to arm64,
  FastMalloc.h's fastMalloc and the rest take it) and which glibc's lazy PLT resolver, run on the first call of each
  imported function, does not honour (it keeps the argument registers). LTO changed `this` into the global's
  address (IPSCCP; right: `&mainCommandLine` is where `m_scripts` is) and the profile changed register
  allocation; neither is the cause. `LD_BIND_NOW=1 ./bin/jsc -e 'print(42)'` on the same binary printed 42 where
  the lazy run aborted. Also read on the way: the container's clang 21.1.6 runs hot/cold splitting at -O3 without
  LTO and not under LTO, so the Compiler.h rationale holds and splitting is not involved; `pgo-icall-prom` and
  `cg-profile` are in the LTO link pipeline with or without a profile. **In code:** the Linux measured build links
  with `-fuse-ld=lld -Wl,-z,now` (pgo.py LINK) and `-DLTO_MODE=full` is back (LINUX_LTO). Upstream's own LTO
  builds on Linux have the same hazard (PLAN.md, N20, the person's to report). The two full-LTO cells ended at
  15:15 (44 min each, three links at once): `pgo-lto` aborted lazily bound and printed 42 under `LD_BIND_NOW=1`;
  `pgo-lto-nopm` (no preserve_most) printed 42 lazily bound. Three cells, one cause. The workspace's cmake change
  is reverted.
- **The Mac PGO build, as far as the lid allows (the person, 14:14: "confirm Mac pgo build"):** tolken set up at
  d9a58644 (ok=85 changed=2; the Accessibility panel asked again), a `k20mac` workspace of the agent's own (`k20` is
  moose's: names are the controller's), `wk build k20mac mac-release-pgo` queued as task 26 at 14:38. Phase 1, the
  instrumented Xcode build (`ENABLE_LLVM_PROFILE_GENERATION=YES`, 10 jobs), **BUILT in 41 min 15 s**; phase 2 read
  the guards and ended NOT BUILT: lid closed, accessibility not granted, the consent panel on screen (N17), every
  other guard ok (charger, thermal Nominal, display, time machine). The collection and the measured build
  (`--lto-mode=full WK_ENABLE_CLANG_PGO_USE=YES`) wait on the lid; phase 1 is incremental when it is queued again.
  **The full-LTO jsc-release-pgo on moose, with -z now:** moose set up at 6fef2ecf (ok=70 changed=1), `wk build
  k20 jsc-release-pgo` queued as task 19 at 15:50 and the 5-round js3 A/A of it as task 20 behind it. **Task 19
  BUILT (16:55):** the instrumented build incremental (18 s), the collection's profile 23793 functions (top count
  1088564366), the measured build with the profile, `-DLTO_MODE=full`, lld and `-z now` in 35 min 03 s, its jsc's
  ELF flagged BIND_NOW, the smoke run `-e 1` passed. N19 closed live: full PGO on Linux as the person asked. **Task
  20, the 5-round js3 A/A of it (17:50):** ten legs, every guard ok, a mean 138.15238, b mean 138.33220, pValue
  0.7394090343, 1.001 times better, Results ARE NOT significant. So the full-LTO PGO jsc runs, and scores what the
  no-LTO PGO jsc scored this morning (137.7 and 138.2 at 5 rounds): on js3 in the shell on moose, full LTO's gain
  over the profile alone is within the noise, for 26 more minutes of link.

## The Mac PGO collection is upstream's collect-pgo-profiles (the person, 2026-12-05 evening; K20, N21)

The person, on the recap of N18, N19 and the Mac PGO build: "PGO when using the upstream collection script is very
significant, and works already. You shouldn't need to do anything special, it's already shipping." Read against the
tree (e21d46645393 on moose, 4109168d6af9 on tolken; `Tools/Scripts/collect-pgo-profiles` and `pgo-profile` identical
on both): upstream's collection is `collect-pgo-profiles --benchmarks speedometer3 jetstream3 motionmark
--output-directory <dir> --compressed-profile-sub-path <sub>` plus run-benchmark's own options passed through, which
runs each plan once with `--generate-pgo-profiles` (the osx driver clears `/private/tmp/WebKitPGO` before and copies
it into the plan's diagnose directory after), `pgo-profile merge` per plan, `combine` (0.6, 0.2, 0.2) and `compress`
into `<dir>/<sub>/`; Apple's `build-and-collect-pgo-profiles` wraps it for Safari and checks the result into
WebKitAdditions/Profiling/<triple>, which is what ships. The previous tree's build/mac-pgo.sh ran the same script, with
`--benchmark-custom-options <plan> local-copy:<pinned> timeout:7200` and a harness of its own. wk's pgo.py had rebuilt
all of it by hand (a run-benchmark leg per plan, the directory cleared and moved, merge, combine, compress as five
steps): it now runs the one upstream command (lib/wk/bench/pgo.py, `legs()`: `rm -rf profiles/` first, which the
script insists on finding absent or empty, then collect-pgo-profiles into `profiles/`; the gate reads
`profiles/output/<Framework>.profdata`; the measured build reads `profiles/compressed`). Three things it is handed, each
with its reason in the code: the pinned payloads and `timeout` as before, `http-server-type:builtin` (the script asks
for twisted, which tolken's python has not: "No module named 'twisted'"; a `wk bench` leg uses the built-in server),
and `--run-benchmark-harness lib/wk/bench/pgo_run_benchmark.py`: upstream's `--generate-pgo-profiles` reads the
driver's `pgo_profile_output_directories`, which only OSXSafariDriver names, so in MiniBrowser run-benchmark raises
NotImplementedError at its first leg (both checkouts; the factory lists both drivers on tolken and moose). The harness
is upstream's run-benchmark with that one property set on OSXMiniDriver from the safari driver, as the previous tree's
pgo-run-benchmark.py was ("TODO: upstream the property"), and it says so and stands aside once the tree has it (N21,
the person's). The measured Xcode build also gets `ENABLE_USER_SCRIPT_SANDBOXING=NO`: the Copy Profiling Data phases
of bmalloc, WTF and JavaScriptCore (bmalloc/Scripts/copy-profiling-data.py) read
`<folder>/<arch>/<Framework>.profdata.compressed` for `$(ARCHS)`, and their sandbox declares arm64e's and x86_64's as
inputs, not arm64's (the previous tree hit the denial; libJavaScriptCore's xcconfig turns the sandbox off for itself
already). The jsc path (no upstream collection for the shell) is as before. The Mac build on tolken still waits on the
lid (N17): the instrumented products are built (task 26), the collection is the first thing a re-queued task runs after
the guards. Said plainly for the record: the two A/As of the morning compared a PGO build with itself (A/A), not PGO
against no PGO; nothing here measured PGO's gain, and the person says it is large.

**The person, later the same evening: "It feels like you are redoing too much that already works upstream", "Nothing should
ever be by hand", "Wpe is shipping with pgo, so this can't be too hard".** How WPE does it, from Lauro Moura's Web
Engines Hackfest talk of June 2026 (webengineshackfest.org/slides/speeding_up_wpewebkit_and_webkitgtk_with_profile_
guided_optimization_by_lauro_moura.pdf; the tree has the CMake options and nothing else, CI support is listed as future
work): the instrumented build is `-DENABLE_LLVM_PROFILE_GENERATION=1`; the benchmarks (JetStream, Speedometer,
MotionMark) run in WPE's MiniBrowser with `LLVM_PROFILE_FILE` naming the files (`/tmp/profile-%p.profraw`), the
browser ended by SIGTERM (315631@main made MiniBrowser exit cleanly for it; the child processes dump in their SIGTERM
handlers; bwrap sandboxing off, it interfered); `llvm-profdata merge -output <plan>.profdata *.profraw` per plan,
the plans merged weighted (MotionMark 0.6, Speedometer 0.2, JetStream 0.2: the embedded weighting, where Apple's
pgo-profile puts 0.6 on Speedometer); `llvm-profdata show --topn=20` to look at it; the optimized build
`-DUSE_PGO_PROFILE=1 -DPGO_PROFILE_PATH=<profdata>` (backend-plugin warnings demoted by CMake). Results on an x86-64
laptop at N=2: LTO alone at most 10% over vanilla, PGO on top of LTO another 5 to 15% depending on the benchmark,
the merged profile keeping most of the matched-profile gains. So wk's Linux path is WPE's own, step for step:
the jsc build already runs it (LLVM_PROFILE_FILE, llvm-profdata merge and show, USE_PGO_PROFILE), and a
`wpe-release-pgo` (K21b) is the same commands with run-benchmark's `minibrowser-wpe` driver in place of the shell,
nothing new to write. Nothing in wk's PGO build is done by hand: every step is one upstream command the task runs.

Loose end seen on the way (ante, 2026-12-05 21:15): `./wk selftest` run with an open stdin that never closes (a
background shell's) hangs at test 549, in the fake ssh stub of a `sleep 60` test (`tests/...`: the stub does
`cat >"$STUB/stdin"` and waits for EOF); 1.5 h at 0% CPU. Run with `< /dev/null` it passes as before. The stub, or
the machine layer's ssh call, should not inherit the caller's stdin; not fixed here.

## The Mac's consents are the setup's to wait for; the Linux crash story completed; the MiniBrowser fix stays (the person, 2026-12-05 late evening; N17, K22, N19, N21)

The person: "Setup should get these dialogs out of the way, benchmarking should be completely automated. The bug you
are describing doesn't sound complete, since upstream builds with pgo just fine. You can keep a patch for minibrowser
for now to fix profiling."

**The dialogs.** The setup already asks macOS's two consents for pueued (screen.yml, accessibility.yml: a one-shot
task of pueued's calls CGRequestScreenCaptureAccess and AXIsProcessTrustedWithOptions, which raise the panels), but it
ended ok with the panels still up, and the next benchmark stopped on them. Now the asking task waits for the answer
(the scripts poll the preflight, which raises nothing, every 2 s up to wk_consent_wait, 600 s), the setup is changed
where it asked and got the answer, and fails where nobody answered, printing what to do at the screen and that the
panel stays up; a setup typed again asks and waits again. Tested with a real Ansible against the fake pueue and
CoreGraphics (test_provision_setup.py: unanswered fails with the instruction and removes the task; answered during
the wait is changed; granted asks nothing). What cannot be automated, checked on tolken (macOS 27.2.1): SIP is on,
there is no MDM (`profiles status`), the user's and the system's TCC databases are unreadable over ssh, the system's
even as root (sudo -n works there: "authorization denied"), tccutil only resets. So the one answer per machine is a
person's, at the setup. Two things would shrink it further, designed as K22 and not built: pueued is ad-hoc,
linker-signed (its requirement a cdhash, so every pueue pin is a new consent), and a code-signing identity of wk's
own, made by openssl without anyone, signs a copy of pueued at once in a keychain of its own (tried on tolken in a
temporary keychain, deleted after: `designated => identifier pueued and certificate leaf = H"..."`), so the grant
would hold across pins, with the trust step done by sudo; and the screen consent exists only for run-benchmark's
screenshots, which the harness can skip. The person's call.

**The crash story, completed.** LLVM issue 105588 ("Reduce silent footgun likelihood with [[clang::preserve_most]]
and _dl_runtime_resolve()") is this exact interaction, with eager binding as the way out. Why upstream's PGO builds
are fine: PRESERVE_MOST is defined to the attribute only on aarch64 (Compiler.h 359), so x86-64 never has it (Lauro's
measurements were on an x86-64 laptop); HAVE_PRESERVE_MOST needs clang and an LTO_MODE (WebKitCompilerFlags.cmake
376), and build-webkit passes none by default, so PGO without LTO has none; and in the SDK container Ubuntu's GCC
links a hello world with BIND_NOW while clang links it lazily (`readelf -d`: FLAGS BIND_NOW, FLAGS_1 NOW PIE from gcc;
FLAGS_1 PIE alone from clang), and Yocto's default LDFLAGS carry `-z relro -z now`. The exposed configuration is
clang, LTO and arm64 Linux together: wk's measured build, and no release. The comment in pgo.py says so.

**The MiniBrowser fix.** Kept as wk's harness (pgo_run_benchmark.py); nothing sent; N21 records the decision.

## The board plan (K21b) researched and rewritten, 2026-12-06 (nothing run)

The person asked for the rpi benchmarking plan with PGO finished, the supported matrix confirmed (Pi 3, 4, 5; 32 and
64-bit; WPE 2.46, 2.52, ToT; Buildroot and Yocto), the noise driven as low as is honest, the cross-machine dependency
graph managed, and upstream and real projects over tools of wk's own. Four agents read, nothing was run; the design
is AB-STATUS.md's K21b, the questions Q14 to Q22 there (PLAN.md N23), the sources in its research record.

- **The record corrected.** The old tree's board PGO ran end to end once: the Pi 5, 64-bit Yocto, 2.52, 2026-09-09
  (collection 15 min). The Pi 3 and 4 never had one; no PGO-against-plain score and no board A/A exist. What the
  old tree measured (sp2 on every board, the release A/Bs 2.46 against 2.52, the spreads, the Pi 5's first-round
  effect, the Pi 4's vchiq and USB failures, the Pi 5's four fixes for a 32-bit userland) is quoted in K21b.
- **Read in upstream at c192da3a** (`~/src/WebKit`): the yocto targets (no Pi 5 32-bit; the Pi 4 32-bit a full
  32-bit image), scarthgap with clang 20 on every branch 2.46 to main, so one image per board and width hosts every
  WebKit version; `cross-toolchain-helper`'s `--image-extras` fragments, deploy scripts and the image's version file
  on the board; upstream's Pi 4 perf bots run `browserperfdash-benchmark` on the board itself, and the open tree has
  no device driver (the cog driver removed 2026-09-28), which revises Q13 (Q15). CMake PGO is on 2.52 and main, on no
  2.46; meta-clang builds compiler-rt without the profile runtime, which the `pgo` fragment turns on (N22). The ARMv7
  JIT was removed on 2026-08-01, so 32-bit ToT is CLoop without WebAssembly (Q19).
- **Buildroot:** the WPE fork is Buildroot 2020.02, GCC only (no PGO ever), capped at GCC 12 (no ToT), with the Pi 3's
  2.46 and 2.50 cog defconfigs and no Pi 5; upstream Buildroot ships wpewebkit 2.50.5 and no clang target toolchain.
  So Buildroot's cell is the Pi 3 at 2.46, plain (Q14).
- **Noise on a board, new since 2026-12-04:** CLOCK_MONOTONIC is slewed by NTP (chrony up to 8.3%), so chronyd stops
  for a run after `waitsync`; the real clock is `vcgencmd measure_clock arm`, not `scaling_cur_freq`; the throttle's
  sticky bits read before and after a leg cover a cap inside it without polling; `core_freq_min=core_freq`; the
  3B+'s 60 °C soft limit; the Pi 5's kernel page size (16K by default) and EEPROM in the image's record; no core
  isolation on four cores (below the floor); compare-results' pooled iterations read against a per-board A/A first.
- **Tooling:** labgrid, LAVA and the rest add daemons or a server for power, serial and bootloader control the
  boards lack; the Pi's own one-shots (tryboot on every model, `set_reboot_order` on the Pi 5) are the boot
  selection; pueue 4.0.5's `--after` across groups is the chain. No CI tool, as decided (Q5).

**The person's answers, the same day** (AB-STATUS.md, Questions, Q14 to Q22): PGO only for 64-bit (the Pi 5 and the
Pi 4), so no instrumented 32-bit build anywhere; the Pi 5 at 2.52 on Yocto at 64 and 32-bit (the 32-bit by a target
derived as the old tree's, no upstream one exists); no 32-bit ToT, "only the builds before cloop" (2.46 and 2.52);
Buildroot for the Pi 3 and the Pi 4; run-benchmark on the board ("match upstream"); a PGO build as three tasks
everywhere; builds serialised per builder, buildbox4 to be tried as a second builder for the cross builds (its SDK
through Yocto's sstate mirror, SDKMACHINE x86_64); the Pi 3 runs every suite with zram sized until they complete;
2.46 from Igalia's `webkitglib/2.46` only; the hardware as listed. **"Confirm you are using the Igalia buildroot
repo on the correct branch":** read the same evening, no Igalia Buildroot repository is alive (`Igalia/buildroot-wpe`
2018-11, no `Igalia/buildroot`); Igalia maintains upstream buildroot.org's wpewebkit, cog, libwpe and wpebackend-fdo
packages (2.50.5 on the 2026.02 LTS) and the Yocto layers (meta-webkit, meta-wpe-image); the old tree's tree was
WebPlatformForEmbedded's fork, branch `wpe`, Buildroot 2020.02. So which Buildroot is Q24, with upstream's LTS and
an external tree of ours recommended; the Pi 4's boot path is Q23 (the withdrawn Q21, restated). K21b, PLAN.md's K21
and N23 are updated; no code changed, the selftest of the morning stands.

**Q23 and Q24 answered the same evening** ("upstream means WebKit upstream, so wpewebkit": the WPE project's
Buildroot, WebPlatformForEmbedded/buildroot branch `wpe`, the old tree's; "either is fine, the usb fuse should already
be set, so you should decide": the Pi 4 on its SSD alone, the rescue and the bench as partitions, tryboot, nothing
written to the EEPROM), and "Go": K21b's nine items are in PLAN.md's Track K, K21b-1 first.


## K21b-1, boards in the fleet: in code, 2026-12-06 (not run on a board)

`kind=board` (lib/wk/core/conf.py): `builder=` and `image=` required and each refused naming the key when absent,
`arch=` arm64 or armhf when given, `user` root unless the conf says otherwise; `conf.load` refuses a `builder=` that is
not a Linux server of the fleet. `machines/rpi5.conf`, `rpi4.conf`, `rpi3.conf`, builder moose each (image-rpi5-64,
image-rpi4-64, image-rpi3-32), each with a line on the board and its medium. A board holds no workspace, has no driver,
is no Ansible host (left out of the inventory as a remote machine is) and asks the controller's API nothing.
`wk machine setup` and `wk machine install` of a board are refused naming `wk build <ws> <image>` on its builder and
the flash; `--on <board>` (so `wk doctor --on rpi5`) is refused, "runs its image and no wk: its builder reaches it",
until K21b-6 gives the board its rows; `wk machine check` refuses it as holding no workspace; `wk machine ls` lists
it with its builder and image. DESIGN.md's Vocabulary has the term. tests/test_board.py: the conf parses, the two
missing keys, a bad arch, the builder's kind across `load`, the tree's three boards, the `machine ls` rows, setup,
install, check, `--on` and the API refused with nothing run, and the inventory without the board. `./wk selftest`:
1097 tests OK (2 skipped). Not run against moose or a board.

## K21b-2, image presets: in code, 2026-12-06 (no image built, no bitbake run)

`image-rpi5-64`, `image-rpi4-64`, `image-rpi4-32`, `image-rpi3-32` are rows of PRESETS of a new system `yocto`, Linux
only, the flag `--cross-target=<rpi5|rpi4|rpi4|rpi3>-<64|64|32|32>bits-mesa` (what both the helper and build-webkit take,
for K21b-3). `wk build <ws> image-rpi5-64` is one task in the build group through `launch.start` (sized as a port's
compile, 4608 MB a job, handed to bitbake as BB_NUMBER_THREADS and PARALLEL_MAKE): `webkit.IMAGE` copies wk's fragments
(lib/wk/bench/yocto/pgo.conf, tailscale.conf, bench.conf) into the checkout's `Tools/yocto/image_extras/`, then runs
`cross-toolchain-helper --cross-target=<t> --image-extras pgo+tailscale+bench` with `--build-toolchain`, then
`--build-image`, copies the images to `<ws>/build/<preset>/` and writes `wk-built`: `<sha> <preset>`, upstream's
version line, the files. `wk build`'s last lines and `--help` give the flash (bmaptool) and the two boot-partition
files. `run`, `test`, `samply` and `bench` refuse an image preset; a board's `image=` must name one.

**The helper, read (WebKit a45b10fc, 2026-12-04):** its workdir is `<checkout>/WebKitBuild/CrossToolChains/<target>/`,
from the script's own location; no flag or variable moves it, and `WEBKIT_OUTPUTDIR` is not read. It records its own
path (`.path`) and the SDK's (`build/toolchain/.toolchain_path_configured`) and re-initialises (wipes) or reinstalls
when either differs, and the SDK's environment script holds absolute sysroot paths, so a workdir shared through a
symlink by two workspaces would be wiped by each in turn: **the plan's "SDK workdir under the wk home's cache" is not
possible without patching upstream**, and the workdir stays where the helper puts it, one per workspace. What upstream
does offer is its README's "external Yocto cache": `DL_DIR` and `SSTATE_DIR` outside WebKitBuild, passed through
`BB_ENV_PASSTHROUGH_ADDITIONS`; wk sets them to `<wk home>/cache/yocto/{downloads,sstate}` (pinned for `wk gc` on a Linux
server), so a second workspace or a changed fragment rebuilds from shared state. `--image-extras a+b` names
`Tools/yocto/image_extras/<a>.conf`, appended to local.conf at the workdir's initialisation; the version line `<target>
<md5>` hashes the target's conf files, the helper and the chosen fragments' text, is written to the workdir's
`.target-info-version` (and logged as "Store toolchain and target version info"), and goes into the image as
`/usr/share/cross-target-info-version` (with `.image-extras` as `cross-target-info-image-extras`). A changed hash or
extras list wipes the whole workdir unless `--no-wipe-on-change` (or `WEBKIT_CROSS_WIPE_ON_CHANGE=0`), which keeps the
old environment and its CMake caches: wk does not pass it. `--build-toolchain` unpacks the SDK to
`<workdir>/build/toolchain/` (its environment script patched to take clang when CC says so); `--build-image` copies
`webkit-dev-ci-tools.{tar.xz,wic.xz,wic.bmap}` to `<workdir>/build/image/` and **does nothing when those files exist**,
whatever changed. `WEBKIT_CONTAINER_SDK=1` (the SDK container's) only makes it drop jhbuild's variables.

**Decisions the plan left open.** (1) No layer of the manifest has tailscale, and a local.conf fragment cannot carry a
unit or a script (bitbake's conf syntax has no functions), so two recipes of wk's sit beside the fragments,
`wk-tailscale.bb` (upstream's static release at the old tree's pin and checksums; units for the Wi-Fi file, the join
and the boot partition's mount) and `wk-bench.bb` (the watchdog timer, Wi-Fi power save off), named by `BBFILES +=` in
their fragment and copied with them; because the hash reads the fragments' text alone and `--build-image` rebuilds
nothing it has, the copy appends each recipe's sha256 to its fragment. (2) `core_freq_fixed=1` for every board in place
of `core_freq_min=<core_freq>` (the firmware's documentation prefers it, one line for all models); the per-board pins as
`RPI_EXTRA_CONFIG:append:raspberrypi5/4/3` overrides in the one fragment. (3) The governor and perf_event_paranoid on
the kernel's command line (`cpufreq.default_governor=performance`, `sysctl.kernel.perf_event_paranoid=-1`), no unit.
(4) chrony replaces the image's ntp. (5) meta-raspberrypi names the SD card (root=/dev/mmcblk0p2, wic's fstab /boot on
mmcblk0p1): the Pi 5's root is set to sda2 (its USB SSD whole), /boot is left out of the fstab (`--no-fstab-update`),
and wk's units mount the partition labelled `boot`. (6) The join file is one line `<name> <key>`, as the Mac's join line
carries both: the image has no board name of its own. (7) The watchdog waits 10 minutes after boot, a first guess.

**Proven only live:** none of the fragments or recipes has been parsed by bitbake (unavailable here): their syntax, the
`BBFILES` path, the licence checksum, the units and the zram, chrony and config.txt results are the first image's to
show (`wk build <ws> image-rpi5-64` on moose, then a boot). The Pi 3 and Pi 4 one-medium flash (root into the bench
partition, boot files under `<preset>/` of the rescue's) is K21b-4's to settle with tryboot. Tests (tests/test_image.py):
the task's argv and lines, each preset's target, the refusal on a Mac and by the other commands, a board's `image=`,
and `webkit.IMAGE` run by a real sh and git with a stand-in helper: the extras' placement with the recipes' sha256, the
helper's two calls, the images copied and `wk-built`'s content, a failed helper ending it with no record.
`./wk selftest`: 1105 tests OK (2 skipped). The gc test's pins of a Linux server gain `yocto`, and test_webkit's preset
list the four images.

## K21b-3, the cross build: in code, 2026-12-06 (not run)

`wk build <ws> wpe-release --on <board>`. `./wk selftest`: 1112 tests OK (2 skipped). **`--on <board>`** (lib/wk/core/dispatch.py): a command whose table says
`board=True` (lib/wk/core/decl.py; `wk build` alone so far, `wk bench` and `wk doctor` next) is typed on the board's
`builder=` with `--on <board>` kept in its words; the wk there finds itself the builder, runs the command locally and
hands it `args.board`, the board's Conf. Every other command, and `wk --on <board> -- <argv>`, is refused as K21b-1
refused it ("runs its image and no wk: its builder, lin, reaches it"). **The build** (lib/wk/webkit/__init__.py
`cross`): the board's image preset names the target; `wpe-release` (`board_presets()`: WPE's presets without PGO, the
hook for K21b-7's `wpe-release-pgo`) becomes the same row with `--cross-target=<target>` added and its products
`WPE/Release_<target>`; any other preset (gtk, jsc, mac, an image, a PGO preset) is refused naming `wpe-release`, the
builder and the target. The task is the native preset's build-webkit line (same flags, same sizing: a port's compile,
4608 MB a job, which is also BB_NUMBER_THREADS and PARALLEL_MAKE should the SDK be missing) plus `yocto_env`, run by
`webkit.CROSS`: the extras placed in Tools/yocto/image_extras/ by the image's own shell (`PLACE`, now shared by `IMAGE`
and `CROSS`), then the build, then `wk-built`: `<sha> wpe-release` and the SDK's version line
(`WebKitBuild/CrossToolChains/<target>/.target-info-version`). Nothing in sizing.py changed: a cross compile job is a
port's.

**What build-webkit does with --cross-target (WebKit a45b10fc, read):** it does not enter the SDK container itself for
a cross build (`maybeEnterWebKitContainerSDK` returns early), so the workspace's container is where it runs, as every
wk task does; `determineArchitecture` runs `cross-toolchain-helper --cross-target=<t> --build-toolchain` itself before
anything (so the SDK is built, or taken from the shared state, by build-webkit's own call), then build-webkit re-execs
itself under `cross-toolchain-helper --cross-toolchain-run-cmd`, which keeps the environment, adds the target's
`BUILD_WEBKIT_ARGS` from targets.conf (build-webkit appends it: a second `--cmakeargs`, which accumulates) and sources
the SDK's environment script, whose clang `CC=clang` selects. **Its output directory:** with no `WEBKIT_OUTPUTDIR` it is
`WebKitBuild/WPE/Release_<target>` (determinePassedConfiguration appends `_<target>` to the configuration; README step
2); with `WEBKIT_OUTPUTDIR` set it is that directory whole (usesPerConfigurationBuildDirectory), as for every wk build.
wk sets it to `<ws>/build/WPE/Release_<target>`, upstream's name under wk's build directory, so `wk-built`, `bin` and
`lib` are there for K21b-5's slot. **The extras reach every helper call through `WEBKIT_CROSS_IMAGE_EXTRAS`**, the
helper's documented equivalent of `--image-extras`: build-webkit's own helper calls take no flag of ours, and a helper
called with no extras in a workdir that does not exist yet would make an SDK without them, of another hash than the
image's. The image's build now passes the extras the same way (`yocto_env`, one environment for both); test_image
follows. `ENABLE_WPE_PLATFORM=ON` stays in the preset: on 2.52 it is the option's default (ON), at ToT the option is
gone (46991b93, 2026-09-24) and OptionsWPE.cmake sets it ON itself, so the cache variable is at most unused; harmless on
both, and the native and cross builds keep one row. No LTO: K21b-7's measured phase.

**Open, for the first live build:** upstream clears a cross build's `CMakeCache.txt` when the SDK's hash changes, but
only under `WebKitBuild/` (`_maybe_clean_webkit_build_caches`); wk's products are under `<ws>/build/`, so after a
fragment or helper change the cross tree reconfigures from its old cache. The toolchain's paths do not move (the
workdir is fixed), so this is expected to be harmless; if the first rebuild after an SDK change misbehaves, the way
through is `rm <ws>/build/WPE/Release_<target>/CMakeCache.txt`, and whether wk should clear it is the person's.
Tests (tests/test_cross.py): typed on the workstation it is typed on lin with `--on pi` and queues the cross build's
whole argv, nothing run on the board; each board's own target (the Pi 3's 32-bit); with no preset the workspace's last
is repeated for the board; jsc, gtk, an image and a PGO preset refused on the builder and through the workstation with
nothing queued; run, test, doctor and `--on pi --` still refused; `webkit.CROSS` run by a real sh and git with a
stand-in build-webkit: the extras' tree equal to the one `webkit.IMAGE` places, the build's arguments, `wk-built`'s
two lines, and a failed build writing no record. (While writing it a first version of CROSS named its record `$f`,
which PLACE's loop reuses, and the test overwrote lib/wk/bench/yocto/tailscale.conf; restored with git, the variable
renamed.)

## K21b-4, `wk board boot` and the `image` guard: in code, 2026-12-06 (not run)

**The decision that narrowed it** (the session's lead agent, within the person's "either is fine, you should decide"):
each board's medium is its bench image whole, and one image per board and width hosts every WebKit version, so the Pi 3
and the Pi 4 need no boot selection: any reboot (a panic's, a hang's, the watchdog's) is the same image again, and an
image change is a reflash with bmaptool as upstream documents. No tryboot, no rescue partition, no `os_prefix`, nothing
of the old tree's drivers. `wk build --help` now says the whole medium for every board; `bench.conf` gives the Pi 4 the
Pi 5's `root=/dev/sda2` (its USB SSD whole; the Pi 3's SD card keeps meta-raspberrypi's mmcblk0p2); the confs' comments,
the watchdog's and AB-STATUS.md's Media and Boot selection follow. Only the Pi 5 needs a boot step: its default boot is
the person's workstation on its NVMe, never written.

**Built.** `wk board boot <board>` (lib/wk/cmd/board_boot.py) runs on the board's builder: the board is the positional,
and dispatch reads a positional named `board` of a `board=True` command as it reads `--on <board>` (lib/wk/core/dispatch.py
`board`; a name that is not a board is refused listing the boards), so typed anywhere it is typed on the builder. It
reads the `image` guard: up on the bench image, it only holds it; answering without the version file or with another
target, it exits 1 at once (no reboot changes the medium); not answering, for a board with `workstation=` (the Pi 5) it
types on the workstation, by ssh from the builder as the conf's `<login>@<host>`, `sudo -n vcmailbox 0x0003808b 4 4
0xf64` (a failure ends it before any reboot), then `sudo -n reboot` (ssh's 255, the session ended by the reboot, is
taken as typed); for the Pi 3 and 4 there is nothing to type to, and it says to power the board on. Then it polls the
board every 10 s up to `wk_boot_wait` (300 s, group_vars), prints the version line and writes `/run/wk-keep-running`.
Exit 1 on the wait expiring, naming power, Wi-Fi and, for the Pi 5, the bootloader's version. The **`image` guard**
(lib/wk/bench/guards.py, kinds `board`): ok when the board's `/usr/share/cross-target-info-version` names its image
preset's target (the reading is the whole line, for K21b-5/6's comparison with a slot's SDK line), bad when another
target (remedy: flash, then `wk board boot`) or no file (remedy `wk board boot`), unknown when ssh fails (remedy `wk
board boot`, then the power). `wk doctor --on <board>` (`board=True`) prints the board's guards alone, read from the
builder; `--all` or a workspace with a board is refused.

**A conf key the item did not name: `workstation=`** (lib/wk/core/conf.py, a board's, optional). The workstation must be
reached by a name, and no key held one; its presence is also how wk knows the board boots a workstation by default (the
Pi 5), so no image target is tested by name. machines/rpi5.conf says `workstation=jmichaud@rpi5-workstation`, **a name
the person must make true or correct**: the tailnet today has `rpi5` (the old tree's name for the workstation, offline
61 days) and `rpi5-bench`, and the board's conf is named rpi5, the name its bench image joins as (K21b-2), so the
workstation's node needs another name (`sudo tailscale set --hostname=rpi5-workstation` on it), and the old nodes
(`rpi5`, `rpi*-bench`, `rpi*-rescue`) removed from the admin console before the first flash. **Assumed:** the workstation's
login is the person's (jmichaud, as everywhere in the fleet), its `sudo -n` runs `vcmailbox` and `reboot` without a
password (the old tree needed sudo for both: polkit refused a remote session's reboot, measured on rpi5), and the
builder's tailnet identity may ssh to it.

Tests (tests/test_board_boot.py): the Pi 5 down: the mailbox line then the reboot on the workstation, polled until the
board answers 60 s later, the line printed, the hold written; a board already up only held, nothing typed; the Pi 4
only waited for; the wait expiring exits 1 with the instruction (the Pi 5's naming the bootloader) and no hold; a board
answering without the file exits 1 with nothing done; a sudo refusal ends it before the reboot; typed on the workstation
it is typed on lin; a Linux server refused as no board; `wk doctor --on pi` ok, bad on another target and without the
file (fix naming `wk board boot`), unknown when the board does not answer, `--all` refused. test_board's and test_cross's
"refused a board" lists use `wk status` in place of `wk doctor`; test_crash_safety exempts `board boot` (its effects are
on other machines, and typed again it finds the board up and holds it). `./wk selftest`: 1124 tests OK (2 skipped).

**Proven only live:** the mailbox tag and value (0x0003808b, 0xf64: the old tree booted its USB SSD with them in 2026-09),
the bootloader version needed (2025.01.22) and what an older one does with the tag, sudo without a password on the
workstation and Tailscale SSH from moose to it, the boot time against 300 s and the 10 s poll, and the watchdog's
10-minute grace (a first guess of K21b-2's). The first live step: `wk board boot rpi5` on moose after the first image is
flashed, then `wk doctor --on rpi5`.

## K21b-5, the slot: in code, 2026-12-06 (not run)

**Where the deploy lives: the last step of the cross build's own task** (`wk build <ws> wpe-release --on <board>`), so
a build that succeeded is a deployed slot and nothing later decides whether the board holds what was built. It runs on
the builder, not in the workspace's container: the task is one shell line, the build in the container (as before) `&&`
the deploy on the server (`launch.start`'s `after`). The container cannot ssh to a board: wk's ssh trusts a node's host
keys through `known_hosts.py`, which asks the tailscale CLI, and the container has none. lib/wk/bench/slot.py: on the
builder, in the products directory, the regular files under bin/ and lib/ except static archives (`*.a`: WebCore's and
the other static libraries the link consumed, which nothing loads and which would be most of the bytes) are hashed into
`manifest` (`sha256sum` lines alone, sorted by path); `bin lib manifest wk-built` are tarred over ssh (wk's own ssh
options, as root) into `/var/wk/slots/<ws>-<preset>.part`, checked there with `sha256sum -c manifest` (failures kept,
OK lines dropped), and only then moved over `/var/wk/slots/<ws>-<preset>`; a mismatch or a cut copy leaves the old slot
and the `.part`, which the next deploy removes. **The manifest's metadata is `wk-built`, copied beside it**, not comment
lines: GNU coreutils' `sha256sum -c` (9.7) skips `#` lines, even with `--strict`, but BusyBox's (1.37) reads `# commit
...` as a file name and fails it (both measured here), and the image is not promised coreutils (core-image based, the
tools-sdk feature probably pulls it: unread). So the board side is POSIX sh and BusyBox tools. The profile's sha is a line
K21b-7 adds to `wk-built`. **The slot's environment** (`slot.env`, for K21b-6 and 7): `LD_LIBRARY_PATH=<slot>/lib`,
`WEBKIT_EXEC_PATH=<slot>/bin`, `WEBKIT_INJECTED_BUNDLE_PATH=<slot>/lib`, the old tree's (origin/main lib/wkslot.py).

**The `binary` guard** (guards.py `running(board, slot)`, a row for boards): one ssh read of every `pgrep -x
WPEWebProcess`'s `/proc/<pid>/exe` and the inode and path of the libWPEWebKit in its maps, and the inode that path names
now. Ok when each runs `<slot>/bin/WPEWebProcess` and maps `<slot>/lib/`'s current file (with no slot named, as `wk doctor
--on <board>` reads it, the slot its executable is in); bad naming another executable or library (the image's, another
slot's, none) or a slot replaced under the running browser (`(deleted)`, or another inode); "no browser running" ok;
unknown when ssh fails or the read is cut short. The mapped file's sha256 is not read: hashing tens of MB on the board
during a leg is noise, and the inode ties the mapped file to the one the deploy checked. A leg's reading proves the binary
only if it is taken while the browser runs, which K21b-6 must arrange (the old driver read it before closing the browser).
The manifest compared with the board's (the products guard's board reading) is K21b-6's.

Tests (tests/test_slot.py): the build task's line ends with the deploy on the builder, the ssh to root@<board> landing
in `/var/wk/slots/x-wpe-release`, and a native build deploys nothing; PUSH and LAND run by a real sh, find, tar and
sha256sum in a scratch directory (the ssh left out): the manifest equal to hashlib's lines, accepted by `sha256sum -c
--strict` and by BusyBox's, no `.a`, the symlinks and wk-built carried; a tampered copy refused naming the file with the
old slot kept, a cut copy never a slot, a second deploy replacing the slot whole; the guard ok, bad and unknown from
stubbed output, `wk doctor --on pi` showing the row; and the guard's script run by a real sh against a real process (a
copy of sleep as the slot's WPEWebProcess with a copy of libm preloaded as its libWPEWebKit, pgrep a stand-in): ok, bad
against another slot, and bad once the slot is replaced under it. test_cross unwraps the task line; test_board_boot's
doctor outputs gain the row.

**Proven only live:** ssh from a pueue task on moose to a board as root (Tailscale SSH, the host keys from the tailnet),
the size of bin/ and lib/ without the archives and the copy's time over the board's Wi-Fi, the image's tar, sha256sum,
pgrep, readlink, awk and stat (procps or BusyBox), and that MiniBrowser runs from a slot with that environment (the RPATH
to the builder's lib/ missing on the board). `./wk selftest`: 1139 tests OK (2 skipped). A deploy while a benchmark of the same slot runs replaces its files under it;
the guard reads that as bad; ordering builds and legs so it does not happen is K21b-6's.

## K22: pueued signed, the screenshot skipped: in code, 2026-12-06 (not run on a Mac)

The person, 2026-12-06: "I expect this process to be automated as much as possible, I'm not going to manually fiddle
with adding pueued every update."

**pueued signed (the pueue role's tasks/sign.yml and files/identity.sh, Mac only).** Once per Mac, made only where
`~/wk/codesign/cert.pem` is missing: an openssl self-signed certificate (CN "wk pueued", keyUsage digitalSignature,
extendedKeyUsage codeSigning, 20 years, extensions from a config file so LibreSSL and OpenSSL 3 read them alike), its
key in a PKCS#12 with SHA-1/3DES named (OpenSSL 3's AES default is refused by `security import`), imported into a
keychain of wk's own, `~/wk/codesign/wk.keychain`, no password (the directory is 0700), no auto-lock, `-T
/usr/bin/codesign` and `set-key-partition-list -S apple-tool:,apple:`; the key file and the PKCS#12 deleted. Then at
every setup: `security verify-cert -c cert.pem -p codeSign`, and where it fails `security add-trusted-cert -d -r
trustRoot -p codeSign -k /Library/Keychains/System.keychain cert.pem` as root (become). The agent now runs a copy at
one path for every pin, `~/wk/pueue/pueued` (wk_pueued_bin): TCC keeps a bare executable's grant under its path and
its requirement, and the old path named the pin. The copy is made from the pin's when `pueued --version` does not say
the pin's version (the pin's own file stays as get_url checked it), signed when `codesign -d -r -` does not print
`designated => identifier pueued and certificate leaf = H"<the certificate's SHA-1, lowercase>"` (`codesign --force
--sign <sha1> --identifier pueued --keychain ~/wk/codesign/wk.keychain`, after unlocking it), read back (the setup
fails where the requirement is not that), and printed by the setup. A copied or re-signed binary boots the agent out
and loads it again, as a changed plist does. `wk doctor`'s `screen capture` and `accessibility` remedies, the bench
role's failure messages and `wk machine install`'s step 7 name `~/wk/pueue/pueued`.

**The first setup after this change** moves pueued's path and requirement once: expect **two panels** at tolken's
screen during it, Screen Recording then Accessibility, for the signed pueued, which the bench role's tasks wait for
(wk_consent_wait, 600 s) as before. After that a pueue pin asks nothing. The old grants, to
`~/wk/cache/pueue-4.0.5/pueued`, are harmless and may be switched off by the person in System Settings.

**The screenshot skipped (lib/wk/bench/harness.py, was pgo_run_benchmark.py).** Both of upstream's runners call the
driver's `_save_screenshot_to_path` after a successful iteration and `diagnose_test_failure` after a failed one; the
harness gives OSXMiniDriver BrowserDriver's own, which does nothing (read at 13718b2e4da9; the harness exits naming it
if BrowserDriver loses the method). `wk bench`'s browser legs now run `python3 <harness> --plan ...` instead of
`Tools/Scripts/run-benchmark` (one code path with the PGO collection, whose `--run-benchmark-harness` it already was);
`--diagnose-directory` stays (bug 292793: the runners list it after each iteration; it keeps the http log and the
profiles). The failure screenshot goes too.

**The screen consent stays: not deleted.** The `panels` guard reads each window's image (PANELS: Notification Center
keeps one transparent window over the screen, so only a pixel tells a notification), and without Screen Recording it
reads unknown, which `wk bench` refuses. So `screen capture`, screen.yml and screen_capture.py stay, with their reason
now the panels guard's; the guard lost `browser=True` (and Guard lost the `browser` field, its only user), since the
panels are read for every suite, a jsc preset's too. Removing the consent needs the panels guard to tell a
notification without an image (Notification Center's AX tree, which dismiss.py already walks, is a candidate): a
design for the person, not done.

**What the tests prove.** A real Ansible plays the pueue role as on a Mac against openssl, security, codesign and sudo
of the test's (test_provision_setup.py, TestAMacsTasksRunAsAPersonsWould): a dry run makes nothing; the first setup
makes the identity (each command as written above), trusts it as root, copies and signs pueued and loads the agent on
it, printing the requirement; a second changes nothing and asks no trust, no signature; a copy of another pin is
replaced by the pin's, signed with the same identity, and the agent booted out and loaded again; a codesign whose
requirement does not name the identity fails the setup before launchd is asked anything. The harness is loaded against
the real webkitpy of `~/src/WebKit` (test_bench.py, TestTheHarnessTakesNoScreenshot): MiniBrowser's screenshot writes
nothing, Safari's still reaches a `screencapture` of the test's. The legs' argv, the doctor rows' signed path, and the
screen capture refusing a jsc suite too are in test_bench.py and test_bench_guards.py.

**Proven only live:** that TCC honours the leaf requirement across a re-sign of a new pin (the lookup by path and
requirement is my reading, to be read live); whether root may change the admin trust settings over ssh with nobody at
the screen (macOS may refuse with "no user interaction was possible": then the setup fails at "Trust it for code
signing", and since a leaf hash names no anchor the step may simply be deleted); the PKCS#12 import and the partition
list on macOS 27; which openssl is first on the setup's PATH; `pueued --version`'s words; the two panels once.
`./wk selftest`: 1142 tests OK (2 skipped); `ansible-playbook --syntax-check ansible/site.yml` passes.

## K22 live on tolken, first try, 2026-12-06 12:53: the trust step refused; dropped

The setup made the identity and the keychain, then `security add-trusted-cert -d -r trustRoot -p codeSign -k
/Library/Keychains/System.keychain` as root failed: "SecTrustSettingsSetTrustSettings: The authorization was denied
since no user interaction was possible". As K22's design said might be: a leaf's hash names no anchor, so the
requirement holds for an untrusted certificate (2026-12-05's trial signed with one). The two trust tasks are deleted
from sign.yml; whether TCC honours the untrusted leaf is read at the first consent for the signed pueued. Also
found: the earlier setup of 11:18 raised the Accessibility panel and nobody answered within 600 s because tolken's
display was at brightness 0.0 (the panel was in the window list, invisible); raised to 0.6 by hand through the
xcode role's brightness.py for the person, and the display guard's fix puts it back at a benchmark's start.


## K21b-6, wk bench on a board: in code, 2026-12-06 (not run)

**Dispatch and the group.** `wk bench` declares `board=True`: typed anywhere with `--on <board>` it runs on the board's
builder, for the board. The task is the builder's, labelled `<ws>:bench:<suite>`, in a pueue group named for the board,
one task at a time, re-entered when PUEUE_GROUP is the board's; its argv carries `--on <board>`. The group is made as the
build group is, by wk at the first `pueue add` into it (`limit`, read back), not by the setup: the pueue role says the
build group is wk's to make, and the setup has no list of a builder's boards (wk.tasks.pueue: every group but pueue's
`default` runs one task at a time; LIMITS deleted). On a board every suite measures the slots of `wpe-release`
(suites.BOARD_PRESET; K21b-7's PGO preset replaces it), `--preset` naming another board preset. **The lockout**
(dispatch.owned): a running bench in the board's group refuses a `runs` command for that board (`wk doctor --on rpi5`),
and nothing on the builder (a bench on rpi5 does not refuse `wk enter` on moose). The builder's own `other tasks` guard
still counts the board's task (its rsync, ssh and compare-results run on moose), so moose's own bench waits for it.

**The task (run.py).** Hold the board (`/run/wk-keep-running`, now guards.HOLD), then the suite's `ready` steps, then the
settle, the fixes, the start reading, the legs with a reading after each, the voids as K12 (unchanged), compare-results
on the builder, and at the end, whatever the outcome, each fix's `restore` (a new Guard field; K22's restore, none on a
server yet) and the hold removed, unless another task is queued in the board's group (a chain would otherwise find the
board rebooting by its watchdog: the Pi 5 into its workstation). A `waits` guard marked `each` (the temperature) is
waited for before every leg, not only at the start; on a server nothing is `each`, so nothing changed there. A reading
that compares with the one before it reads `Context.before`, the task's previous reading by guard name. Every step runs
on the builder itself, not in the container (ssh to a board needs the tailnet's host keys, as the slot's deploy).

**The legs (suites.py), the same upstream commands typed from the builder:**
- ready: rsync over wk's own ssh options (`rsync -a --delete --mkpath --exclude=__pycache__
  --exclude=/libraries/autoinstalled/ -e "ssh <wk's options>"`) of A's `Tools/Scripts` to `/var/wk/tools/<ws>/Tools/Scripts/`
  (browser suites), of JetStream 2 from A's checkout beside it (js2), of the pinned payload to
  `/var/wk/payloads/<name>-<commit>/` (sp3, js3; unchanged is rsync's no-op). webkitpy's autoinstalled packages are
  excluded and so kept on the board: they are keyed by the machine's architecture, and `--delete` would remove the
  board's own each sync.
- sp2, sp3, motionmark: `ssh root@<board> env LD_LIBRARY_PATH=<slot>/lib PATH=<slot>/bin:<image PATH> WAYLAND_DISPLAY=wayland-1
  WEBKIT_EXEC_PATH=<slot>/bin WEBKIT_INJECTED_BUNDLE_PATH=<slot>/lib XDG_RUNTIME_DIR=/run/user/1000 sh -c 'rm -rf "$0" &&
  mkdir -p "$0" && cd "$0" && exec "$@"' /var/wk/bench/<ws>/<n>-<suite>/<leg> python3 /var/wk/tools/<ws>/Tools/Scripts/run-benchmark
  --plan <plan> --browser minibrowser-wpe --platform linux --timeout <wk_bench_timeout> [--local-copy /var/wk/payloads/speedometer3-<c>]
  --diagnose-directory <leg>/diagnose --output-file <leg>/result.json`, then `ssh ... cat <leg>/result.json` whose JSON line
  becomes the leg's result.json on the builder. The leg's directory on the board is not a checkout: the linux driver
  looks for `Tools/Scripts/run-minibrowser` from the current directory first (LinuxBrowserDriver, 13718b2e4da9), then
  MiniBrowser on PATH, the slot's bin first. **Not through the K22 harness:** the linux driver keeps BrowserDriver's
  `_save_screenshot_to_path`, which does nothing, so the board runs upstream's script alone. sp2's and motionmark's plans
  fetch from GitHub at each leg on the board (sp2's local_git_archive needs a git checkout), before the browser starts,
  as on the Mac; not changed.
- js2, js3: `ssh root@<board> cd <payload> && sh -c '<the Linux jsc line>' <slot> --validateOptions=1 cli.js -- --dump-json-results`
  (webkit.linux_jsc, now shared with `wk run`'s Linux jsc).
- micro: on the builder, `<A>/Tools/Scripts/run-jsc-benchmarks --outer <n> --microbenchmarks --output-name ... --remote
  root@<board> --dont-copy-vms --ssh-options=-o<each of wk's ssh options> A:LD_LIBRARY_PATH=<products>/lib:<products>/bin/jsc
  [B:...]`. Two things upstream forced, measured by reading run-jsc-benchmarks at 13718b2e4da9: it resolves each VM path
  on the machine it runs on (`Pathname#realpath`, even with --dont-copy-vms) and runs that path on the remote; and its
  copy mode bundles the VM through the builder's `ldd`, the builder's libraries (its `--ldd` is parsed and unused). So
  the VMs are each arm's cross products on the builder, and ready makes that path on the board a symlink to the arm's
  slot, and writes `~/.bencher` `{"tempPath": "/var/wk/bencher"}`. It runs on the server, so the bench role now installs
  `ruby` and `rsync` on a Linux server (a check, then apt, as scipy). The image gets `rsync` (bench.conf).
- On a 32-bit board (arch=armhf), js3: cli.js has no exclusion flag (`--test=` and `--tag=` select; cli.js and
  utils/params.js read at the pin 06785cf861ac), so ready runs `cli.js -- --dump-test-list` in A's slot and both arms are
  given `--test=<that list but SIMD's>`. The four names, argon2-wasm, dotnet-aot-wasm, dotnet-interp-wasm and
  transformersjs-bert-wasm, are default-tagged tests of the pinned JetStreamDriver.js (fetched from GitHub read-only);
  transformersjs-whisper-wasm and tfjs-wasm-simd also use SIMD and are not default. JetStream 2 has no exclusion.

**The board's guard rows** (all `wk doctor --on <board>` rows; a board that does not answer is unknown on every row):
`image`, `products` (bench only: the builder's products guard for each arm, then the slot's wk-built equal to the
builder's), `binary`, `governor` (fix: performance and scaling_min_freq = cpuinfo_max_freq; read: `vcgencmd
measure_clock arm` within 1% of the maximum, in a task the floor too; restore: the floor back to cpuinfo_min_freq),
`throttled` (bits 0-3 now bad; in a task bits 16-19 against the previous reading), `temperature` (below 80 °C, waits,
each leg), `clock` (fix `chronyc waitsync 60 0.1 && systemctl stop chronyd`; read inactive in a task, active outside;
restore `systemctl start chronyd`), `swap` (/proc/swaps empty, zram allowed on a Pi 3), `processes` (fix: kill cog,
MiniBrowser, WPE*, netdata and whatever holds a pts; read: BusyBox or procps top, nothing above wk_bench_cpu_share but
top and tailscaled; the shared top parser now strips BusyBox's `%`), `cache` (a reading, not the briefed fix: the linux
driver gives each iteration a fresh HOME, so the cache is fresh unless XDG_CACHE_HOME is set: it reads that it is
not), `display` (a connected connector whose EDID's first detailed timing is 1920x1080 at 60 Hz, and weston's socket;
sysfs `modes` carries no refresh rate), `gpu` (a card bound to v3d or vc4, /dev/dri/card0; the driver a browser maps is
readable only while it runs, and nothing reads during a leg), `memory` (MemAvailable, void below 100 MB: under the
Speedometer 3 payload the next leg reads), `dmesg` (raw `dmesg` after `/proc/uptime`, the lines stamped after the previous
reading kept in guards.json; void on Under-voltage, throttl, oom, Out of memory, `usb .* reset`, brcmfmac; BusyBox has no
`dmesg -T`). **`binary` is read after each leg**, when the browser has closed: no hook of upstream's script runs code of
wk's on the board without a harness there (`add_additional_results` is the one, as the old tree's driver used); so a
leg's reading proves only that no other browser survived, and the products row is what ties the slot to the build.

**What the tests prove** (tests/test_bench_board.py, a fake board in tests/world.py `Board`): a 3-round sp3 A/B on rpi5:
the hold, the two rsyncs, the three fixes before the start reading, run-benchmark's ssh line per leg in the order 1-A
1-B 2-B 2-A 3-A 3-B with the slot's environment, the JSON read back, a reading after each leg, compare-results on the
builder, the restores and the hold released; the hold kept when a task waits in the group; js3's and micro's argv (the
bencher file and the links); a board that does not answer runs nothing; a changed throttle reading voids a leg run once
more, a second void NOT MEASURED, restored all the same; a usb reset line voids a leg and is kept; the rpi3's js3 legs
both `--test=` without the SIMD tests; zram allowed on the Pi 3; the task queued in group rpi5 with `--on rpi5`, typed on
desk forwarded to lin; a slot of another build refused; the lockout the board's; doctor rows ok on a quiet board and bad
from each stubbed reading; the EDID parse. test_pueue: a board's group made with a limit of one.

**Proven only live:** the image's tools (python3 and what webkitpy autoinstalls on the board over the network: requests,
twisted for run-benchmark's server; vcgencmd, chronyc, fuser, od, rsync); run-benchmark on the board and the linux
driver's launch of MiniBrowser from a slot (the RPATH, the environment, weston's socket at /run/user/1000/wayland-1, as
the old tree's Yocto boards had it); `--timeout wk_bench_timeout` as the per-iteration bound; run-jsc-benchmarks' remote
mode through the symlinks; the readings' exact outputs (measure_clock's tolerance, BusyBox top's columns, the EDID of the
plugs); the sync sizes and times over Wi-Fi (JetStream 3 690 MB once). A deploy (`wk build --on <board>`, the build group)
can still replace a slot while a bench of it runs; the binary or products reading voids that leg: ordering them is
K21b-7/8's chain.
`./wk selftest`: 1159 tests OK (2 skipped); `ansible-playbook --syntax-check ansible/site.yml` passes. (A first full run
failed test_provision_setup's live screen-consent test once under load; it passed alone and in the second full run.)

## The consent panels lit, and the display at 0.0: in code, 2026-12-06 (not run on a Mac)

Twice today a setup of tolken raised a consent panel on a display held at wk_display_brightness and nobody saw it: the
Accessibility panel at 11:18 (unanswered within 600 s) and again at 13:49; the brightness was raised by hand through
the xcode role's brightness.py. Now the asking task does it: screen_capture.py and accessibility.py, where the
preflight says the grant is missing, run brightness.py (`<wk_home>/tools/ansible/roles/xcode/files/brightness.py`,
passed in by screen.yml and accessibility.yml) with 0.7 before they ask, and with wk_display_brightness after the answer
or the wait, before their last word; where the grant is present nothing runs. **Proven by the test**
(tests/test_provision_setup.py, TestPueuedIsAskedForTheScreen and TestPueuedIsAskedForAccessibility: a real Ansible,
the fake pueue, CoreGraphics and ApplicationServices, a brightness.py that records its argv): `brightness 0.7` precedes
the request and `brightness <pin>` follows it, unanswered and answered alike; granted, no brightness call and changed=0.
**Live:** at the next Mac that asks.

The benchmark level is now 0.0 (the person, 2026-12-06: "the benchmark level should be even lower"): wk_display_brightness
was 1/16; on 2026-12-03 tolken read 2.0 nits, the panel's floor, at 0.0625, 0.02, 0.01 and 0.001, and 0 nits at 0.0, the
backlight off, with CoreGraphics still calling the display awake and active. The display guard reads 0.0 as ok at the
pin and the old 0.0625 as off it (test_bench_guards), and brightness.py sets and reads back 0.0
(test_provision_setup's display test). Not measured: whether WindowServer paces frames at 0 nits as it does lit; the first
sp3 A/A at 0.0, against the earlier numbers, is that check (K18).

## wk's patches to upstream, and the Mac's jsc-release-pgo: in code, 2026-12-06 (not run on a server)

The first live jsc-release-pgo on tolken (ghf-tolken-a, 13:10; `cmake --preset mac-dev-release
-DENABLE_LLVM_PROFILE_GENERATION=ON -DENABLE_BACK_FORWARD_LIST_SWIFT=OFF -DENABLE_IPC_TESTING_SWIFT=OFF`, AppleClang 21,
Swift 6.4.2) failed in "Building Swift Module 'wtf' with 5 sources": `swiftc-wrapper.py ... error: unknown argument:
'-fprofile-generate'`. Read in ~/src/WebKit at c192da3a: Source/cmake/OptionsCocoa.cmake:223 `set(SWIFT_REQUIRED ON)`
unconditionally, Source/WTF/wtf/CMakeLists.txt:866 adds WTF's .swift sources whenever SWIFT_REQUIRED, and
Source/cmake/WebKitMacros.cmake:994/1030 give PGO_COMPILE_OPTIONS (one string, `-fprofile-generate[=<dir>]`) to every
language of a target (N18). SWIFT_OFF could not help a Mac.

At the person's word ("For changes needed upstream, maintain them as patches that wk applies for now"): `patches/` holds
upstream-shaped patches, and `wk build`'s task applies each to the checkout before every build (webkit.RECORD and
CROSS: `git apply --check --reverse` says applied already, else `git apply --check` then `git apply`, else NOT BUILT
naming it), and `wk-built`'s first line names them, `<sha> <preset> <name>:<sha256>`; the products guard refuses a
build whose patches differ from wk's. The first, `0001-cmake-pgo-flags-to-c-family-languages-only.patch`, quotes
`$<$<COMPILE_LANGUAGE:C,CXX,OBJC,OBJCXX>:${PGO_COMPILE_OPTIONS}>` in both `target_compile_options`; the profile-use
flags are global C-family flags already (WEBKIT_PREPEND_GLOBAL_COMPILER_FLAGS). SWIFT_OFF is deleted, on Linux too.
`wk ab` checks a workspace out with `git checkout --force --detach <ref>`: git refuses to leave a patched file that the
new ref changes, and forced, the tracked files are the ref's exactly (untracked kept) before the build patches again.

**Proven by the tests:** tests/test_build.py runs the task's own sh in a scratch git checkout with a `git format-patch`
file: applied before the build, `git status` shows the patched file alone, the record names it with its sha256; again,
"applied already"; a checkout where it fits neither way exits 1 with NOT BUILT naming it, builds nothing, and keeps the
last record; and `git apply --check --cached` of every file in patches/ against c192da3a's tree in an index of the
test's own (read-only; skipped where no checkout holds c192da3a). test_bench: products of the commit built without the
patches, or with another version of one, refuse with `wk build` the remedy. test_pgo: each phase's build carries the
patches and no SWIFT option. **Live:** not run; the next `wk build <ws> jsc-release-pgo` on tolken (and moose) is the
check that the instrumented WTF builds with its Swift.

## `wk ab` typed again: in code, 2026-12-06 (not run)

A second `wk ab ghf ...` would have failed at `wk new` on the workspaces the first made. Now `wk ab` reads each
machine's `wk ls` first: a workspace listed as ready is not made again (a half-made one is still given to `wk new`,
which remakes it), both are checked out at their refs again (`git checkout --force --detach`), and the builds and
benches are queued as the first time. `wk build` does not skip a build its record already matches: a plain preset is
upstream's incremental build, a PGO preset runs its three phases again. Earlier chains' tasks stay in pueue's history.
**Proven by the test** (tests/test_ab.py): typed twice, the second types `ls`, no `wk new` for the ready arm, `wk new`
for the half-made one, both checkouts, the builds and the bench; a `wk ls` that fails ends it with its code, nothing
queued. **Live:** the next `wk ab` typed twice.

## K21b-7, `wpe-release-pgo` for a 64-bit board and every PGO build as three tasks: in code, 2026-12-06 (not run)

**Three tasks, one shape everywhere** (the person, Q16: "sure"). `wk build <ws> <pgo preset>` queues
`<ws>:build:<preset>:gen`, `:collect` and `:use`, each `pueue add --after` the one before (pueue.py's `add` takes
`after`; pueue 4.0.5 fails a task whose dependency failed or was killed, DependencyFailed, which wk reads as failed).
All three in the build group on the Mac and moose; for a board the collection is in the board's group on the builder.
Each re-enters `wk build <ws> <preset>` (`--on <board>` for a board). **The phase is read from the task's own label**:
pueue gives a task PUEUE_GROUP and not its label or id, and each of wk's groups runs one task at a time, so the one
running task of its group whose label is `<ws>:build:<preset>:<phase>` is itself (pgo.phase). No flag: the label is
already what `wk status` shows, and the argv stays the command a person would type. The follow (no `--detach`) prints
the three labels and follows each in turn; the first that fails ends `wk build` with its log. `wk build <ws> --kill`
kills all three, the last first (pueue will not remove a task another waits for). The same preset twice is refused
whatever the phase; the products guard waits for any of the three ahead. The bodies are pgo.Build's phases as before;
the gate stays at collect's end, so a bad profile fails collect and use never runs. The log is one file the three
append to; the summary is the last phase's. collect now also restores what the fixes changed (a board's governor and
chronyd), and ends by writing `profile.sha256` (python's hashlib, as a Mac has no coreutils sha256sum to rely on); use
appends `profile <file>:<sha256> ...` to the measured build's `wk-built` (K20's left item).

**`wpe-release-pgo`** (PRESETS, pgo="wpe-release"), built only with `--on <board>` of a 64-bit board (arch=arm64);
a 32-bit board refuses it naming the person's rule (Q14), and a native build refuses naming the 64-bit boards (a native
WPE collection has no driver: out of scope). Products: `WPE/Release_<target>-gen` (instrumented), `WPE/Release_<target>-pgo`
(measured), the directory `WPE/Release_<target>.pgo`. gen: the cross build with `-DENABLE_LLVM_PROFILE_GENERATION=ON`.
collect, on the builder in the board's group: the board held (guards.HOLD), the gen products deployed as the slot
`<ws>-wpe-release-pgo-gen` (slot.deploy), Tools/Scripts and the pinned payloads synced (a bench's ready), the board's
fixes run and its guards read (not the waits); then per plan (speedometer3, jetstream3, motionmark):

    ssh root@<board> sh -c 'rm -rf "$0" && mkdir -p "$0"' /var/wk/pgo/<plan>
    ssh root@<board> env <slot env> LLVM_PROFILE_FILE=/var/wk/pgo/<plan>/%m_pid%p.profraw WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS=1 \
        sh -c '... cd <leg>' python3 /var/wk/tools/<ws>/Tools/Scripts/run-benchmark --plan <plan> --browser minibrowser-wpe \
        --platform linux --timeout 7200 --count 1 [--local-copy <payload>] --diagnose-directory ... --output-file ...
    ssh root@<board> cat <leg>/result.json
    sh -c PULL <base>/<plan>/raw ssh root@<board> tar -cf - -C /var/wk/pgo/<plan> .     (prints "<n> .profraw files"; 0 fails)
    env <yocto env> Tools/Scripts/cross-toolchain-helper --cross-target=<t> --cross-toolchain-run-cmd \
        llvm-profdata merge --sparse --output <base>/<plan>/<plan>.profdata <base>/<plan>/raw/*.profraw

then `llvm-profdata merge --sparse --output <base>/merged.profdata --weighted-input=3,<sp3> --weighted-input=1,<js3>
--weighted-input=1,<mm>` (upstream's 0.6/0.2/0.2 as its simplify_profile_weights hands them to llvm-profdata, which
takes whole numbers), `llvm-profdata show` of it as the gate (K20's), its sha256, the fixes restored and the hold
released unless another task waits in the board's group. use: the cross build with `-DUSE_PGO_PROFILE=ON
-DPGO_PROFILE_PATH=<base>/merged.profdata -DLTO_MODE=full` and lld with `-z now` (N19), `wk-built` with the profile
line, then deployed as the slot `<ws>-wpe-release-pgo` (wk-built and so the profile's sha travel with it; the manifest
stays sha256sum lines, as BusyBox needs). `wk bench --on <board>` measures wpe-release-pgo by default on a 64-bit board,
wpe-release on a 32-bit one (suites.board_preset); `--preset` names the other.

**Decisions:** the bwrap sandbox off for the collection (WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS=1, upstream's variable;
Lauro Moura's procedure, STATUS 2026-12-05: "it interfered"; a sandboxed web process cannot write outside its sandbox).
The `.profraw` count is recorded in the log, not compared with the processes: nothing on the board counts the processes
a run had without wk code there; zero files fails the pull. The merge runs through the helper (not the container's
llvm-profdata, LLVM 21, which may not read the SDK's clang 20 files: bug 326053), with the same WEBKIT_CROSS_IMAGE_EXTRAS
as the build so it computes the same hash and builds nothing. The release of a board's hold moved to run.release, shared.

**Proven by the tests** (tests/test_pgo.py, tests/test_pgo_board.py): the Mac's and moose's three tasks with their
groups, `--after` and the argv through the real pueue client; `wk status` lists three; the kill removes use and collect
and kills gen; the follow in turn, a failed gen failing the other two (DependencyFailed) and `wk status` 1; the existing
phases' commands, with the sha step and the wk-built line; for rpi5 the groups (build, rpi5, build) and `--on rpi5` in
each argv; rpi3 refuses; the native refusal; gen's argv; collect's every step (the deploy of the -gen slot, the syncs,
the clear, the leg's environment and `--count 1`, the read, the pull, the per-plan and weighted merges through the
helper, the gate, the sha), the hold, fixes and restores; a thin profile ends collect NOT BUILT and use then refuses for
want of a profile; use's argv (USE_PGO_PROFILE, full LTO, lld, `-z now`), its wk-built line and the deploy to
`x-wpe-release-pgo` carrying it; the bench's default per arch.

**Proven only live:** that the SDK has llvm-profdata on the PATH its environment-setup gives (assumed:
meta-clang's nativesdk-clang, which the toolchain's TOOLCHAIN_HOST_TASK names, ships it); that the helper's
`--cross-toolchain-run-cmd` joins the words as given and its bash expands `raw/*.profraw`; the profile runtime in the
image (the `pgo` fragment's compiler-rt `profile`); that MiniBrowser's processes dump their `.profraw` on the driver's
SIGTERM (315631@main) and how many files a plan gives; that CMAKE_*_LINKER_FLAGS on the command line does not drop
something the SDK's toolchain file needs; the collection's time on the Pi 5. Not run on any machine.
`./wk selftest`: 1175 tests OK (2 skipped).

## `wk ab` pins each arm to a commit at submission: in code, 2026-12-06 (not run)

The person: "we should make sure that wk takes a specific commit to test, so that pushing to a branch can't invalidate
a result". `wk ab <name> <ref-a> <ref-b>` now resolves each ref once, before anything is built or queued, with `wk
enter <first machine's A workspace> -- git rev-parse --verify --quiet <ref>^{commit}` there (after `wk new` has cloned
it, or as an earlier `wk ab` left it: the place where `wk new` already fetched the refs; the controller's mirror would
need a read of its own), prints `a: <ref> = <sha>` and `b: <ref> = <sha>`, and types `git checkout --force --detach
<sha>` on every machine. A ref that names no commit ends `wk ab` naming it, nothing queued (only that first `wk new`
was typed). The report (`--wait`, `--last`) prints `a: <ws> at <sha>` for both workspaces of each machine, read from
each workspace's HEAD (`git rev-parse HEAD` there), never from a ref. Limit: a workspace ready from an earlier `wk ab`
is not fetched again, so a branch resolves to what it named when that workspace was made; a sha is the way to name a
newer commit. **Proven by the tests** (tests/test_ab.py): a branch and a remote ref resolve to the fake git's shas in
the first A workspace only, both machines check out the shas, the report names the HEADs; an unknown ref queues
nothing. **Live:** the next `wk ab`.

## wk's patch 0001 gains the PGO link flags: in code, 2026-12-06 (not run)

Found live on tolken, 2026-12-06 15:10: with patches/0001 applied, the instrumented jsc build compiled WTF's Swift
module and reached step 375 of 379, then failed:

    Linking Swift shared library JavaScriptCore.framework/Versions/A/JavaScriptCore
    swiftc-wrapper.py ... -emit-library ... error: unknown argument: '-fprofile-generate'

CMake drives that link with swiftc (the target has Swift sources), and WebKitCommon.cmake (c192da3a, lines 407 to 414)
sets `PGO_LINK_FLAGS` to the compile options and prepends them to CMAKE_{EXE,SHARED,MODULE}_LINKER_FLAGS, which swiftc
gets too. The patch (same file, a second hunk; subject now "Give the PGO flags to the C-family languages only", the
body naming both failures) replaces the three prepends with `add_link_options("$<$<LINK_LANGUAGE:C,CXX,OBJC,OBJCXX>:
${PGO_LINK_FLAGS}>" "$<$<LINK_LANGUAGE:Swift>:SHELL:-Xclang-linker ${PGO_LINK_FLAGS}>")`; the
`LINKER:--allow-multiple-definition` line stays. `$<LINK_LANGUAGE>` is valid in link options since CMake 3.18 (WebKit
needs 3.20); `SHELL:` keeps `-Xclang-linker` and its argument together (CMake de-duplicates link options one by one).
swiftc-wrapper.py (c192da3a) passes every argument but its own `--` flags and Windows' `/` switches to swiftc as is, so
`-Xclang-linker -fprofile-generate` reaches swiftc, which hands it to the clang it links with; clang given
`-fprofile-generate` at link time links the profile runtime the instrumented objects need, so nothing is linked
explicitly. Checked here: `git apply --check --cached` against c192da3a in a private index (test_build's live check,
passing); a scratch CMake 3.31 project with these lines links a C shared library and a C++ executable with
`-fprofile-generate` and evaluates the Swift expression without error (no swiftc here). **Proven only live:** that the
Mac's swiftc (Swift 6.4.2) takes `-Xclang-linker` for a Darwin link and the instrumented JavaScriptCore links: the next
`wk build <ws> jsc-release-pgo` on tolken.

**The use phase too (a third hunk, 2026-12-06).** Live on tolken (ghf-tolken-a, the measured jsc-release-pgo after a
successful instrumented build and collection), the Swift-driven link of JavaScriptCore.framework failed with
`swiftc-wrapper.py ... -emit-library ... error: unknown argument:
'-fprofile-use=/Users/jmichaud/wk/ws/ghf-tolken-a/build/cmake-mac/Release.pgo/jetstream3/raw/JavaScriptCore.profdata'`:
WebKitCommon.cmake's USE_PGO_PROFILE branch (c192da3a, lines 440 to 442) prepends `-fprofile-use=${PGO_PROFILE_PATH}`
to the three CMAKE_*_LINKER_FLAGS as the generate branch did. The patch's third hunk replaces them with the second's
shape, `add_link_options("$<$<LINK_LANGUAGE:C,CXX,OBJC,OBJCXX>:-fprofile-use=${PGO_PROFILE_PATH}>"
"$<$<LINK_LANGUAGE:Swift>:SHELL:-Xclang-linker -fprofile-use=${PGO_PROFILE_PATH}>")`; subject now "Give the PGO compile
and link flags to the C-family languages only", the body quoting both live failures. `git apply --check --cached`
against c192da3a in a private index passes (test_build's live check). **Proven only live:** the next measured
`wk build <ws> jsc-release-pgo` on tolken.

## `wk ab` keeps a build it wants that is already running: in code, 2026-12-06 (not run)

Found on tolken, 2026-12-06: `wk ab ghf ...` typed again while a workspace's mac-release-pgo ran; `wk build <ws>
mac-release-pgo --detach` exited 2 (BUSY: the same preset twice is refused, by design) and `wk ab` ended at that step,
the benches unqueued. Now a `wk build` that exits 2 for the preset `wk ab` asked for is the build it wants: `wk ab` says
"<ws>: <preset> is already building: kept" and goes on; any other failure ends it as before. tests/test_ab.py: the fake
build of aa-mac-b exits 2 for both presets, wk ab exits 0, says each kept, and queues both benches; the failing-step
test now fails its build with exit 1.

## `wk ab` keeps a bench it wants that is already queued: in code, 2026-12-06 (not run)

Read on tolken's live queue, 2026-12-06: after the first `wk ab ghf ...` its benches `ghf-tolken-a:bench:js3` and
`:sp3` sat queued (tasks 33, 34) behind the builds, and a re-typed `wk ab` would have queued a second pair, doubling
the night. `wk ab` now reads `wk status <a> --json` on each machine once before its benches (one command; `wk ls`
lists no tasks): a suite whose `<a>:bench:<suite>` is queued, running or stalled is said ("<a>: bench <suite> is
already queued: kept") and not typed again; the rest are queued as before. A reading that is not JSON ends `wk ab`
with its code. tests/test_ab.py: typed twice with js3's bench queued and sp3's done, the second types only sp3's bench.

## K21b-8, `wk ab` with boards: in code, 2026-12-06 (not run)

**What was built.** `wk ab <name> <a> <b> --machines tolken,moose,rpi5,...` takes boards. For a board every command is
typed on its builder (`wk ls`, `wk new <name>-<board>-a/-b`, the forced checkout at the pinned shas, `wk status --json`),
and the build, bench and report commands end with `--on <board>`: `wk build <ws> <preset> --detach --on <board>`
with the board's preset (suites.board_preset: wpe-release-pgo on a 64-bit board, three tasks, the collection in the
board's group; wpe-release on a 32-bit one), `wk bench <a> <suite> --against <b> --rounds N --detach --on <board>` for
each suite of kind board, and `wk bench <a> <suite> --last --on <board>` for the report, read from the builder's run
directories. With no `--machines`, boards are left out (fleet.servers() never lists them): a board needs its person,
its medium flashed and `wk board boot`. No flag, conf key or command was added.

**The dependency (the gap K21b-6 and 7 left).** pueue starts a task whose dependencies are met before an earlier one's
that are not, so a bench queued in the board's group behind the builds would start at once (its group empty: each
collection waits for its gen), before any `use` had deployed the slot, and its products guard refuses. Making the
guard wait in the task, as the request preferred, cannot work: the waiting task would hold the board's one slot, which
the collection needs, and `use` is after the collection, so it would wait out wk_bench_wait and refuse anyway. So
`wk bench` itself gives pueue the dependency, one path on every machine: before queuing, the tasks of a build of its
preset for either workspace that have not ended (guards.ahead: `<ws>:build:<preset>` and the PGO three, the reading
the products guard already made) become the bench's `--after`; the products row says "the task is queued after it".
On the Mac and Linux the bench shares the build group with them, which ordered them already; what changes there is
that a failed build fails the bench (DependencyFailed) instead of the bench's task ending NOT RUN. `wk ab` passes
nothing new.

**A board that is off.** Behind a build for the board, `wk bench --on <board>` reads only the products before queuing
(the build's collection and deploy hold the board, fix and restore its guards and replace its slot first), so it
queues with the board off; with no build ahead it refuses as before (every row "does not answer ssh"). In the chain,
the first task to need the board is the collection (`NOT BUILT: rpi5 does not answer ssh: wk board boot rpi5`) or, on a
32-bit board, the build's deploy; pueue then fails the benches after it. A bench's task that starts with the board off
ends NOT RUN at its hold, before any guard (the `image` guard does not wait: it is read at the start and refuses on a
board that does not answer or runs another image). So `wk board boot <board>` belongs before the night starts.

**Proven by the tests.** tests/test_ab.py: rpi5, rpi3 and lin in one `wk ab` (every command on lin, `--on` the board's,
wpe-release-pgo for rpi5, wpe-release for rpi3); no `--machines` types nothing for a board; the report waits on the
builder and reads `--last --on rpi5` there; typed on the workstation with the board off through the real pueue client,
the builder's queue holds both arms' gen/collect/use (build, rpi5, build) and both benches in rpi5 after all six.
tests/test_bench_board.py: with the board off and no build ahead the bench refuses; behind the builds it queues after
them, reads nothing of the board, stays queued through gen, collect and gen, use and collect, and starts only when the
last `use` succeeds; a failed gen fails it. tests/test_bench.py: the Mac's bench behind a build is `after` it.

**Proven only live:** one night's A/A with the Pi 5, tolken and moose (PLAN's Done), and that pueue 4.0.5 orders a
group's queued tasks by their dependencies as the fake does (its scheduler, read, not run here).
`./wk selftest`: 1184 tests OK (2 skipped).

## K20 fix: the collection waits as a bench does: in code, 2026-12-06 (not run)

Found live on tolken, 2026-12-06 15:54: ghf-tolken-a's mac-release-pgo built its instrumented products (gen works), and
the collection ended at once:

    NOT BUILT: the collection needs the machine as a benchmark does, and thermal: the pressure is Moderate; products: ... was built with wk's patch

The products part is right (the patch changed between the build and the read). The thermal part was a design flaw:
pgo.Build.collect read the guards with `which=lambda g: not g.waits`, skipping the rest after a build, the load and
the other tasks, so a reading only the rest makes true (Nominal after a 45-minute build) refused at once. Now the
collection's start is a benchmark task's start, one function both call, `run.start`: the waits waited out
(`run.settled`, which was Run's method), the fixes run (`run.fixed`), every guard read; no `which=`. A profile counts
rather than times, but what it needs is only true after the rest. Thermal itself stays a guard that refuses, not a
wait: once the rest has passed, a pressure still above Nominal ends the collection NOT BUILT. **Proven by the tests**
(tests/test_pgo.py): thermal Moderate until the rest ends and Nominal after, the collection sleeps 8 min for the rest
after its gen, then fixes, reads, and collects; Moderate throughout still ends it NOT BUILT naming thermal; a closed lid
still ends it. **Live:** the next `wk build <ws> mac-release-pgo` on tolken.
`./wk selftest`: 1186 tests OK (2 skipped).

## K21b-9 (1 of 3), `image-rpi5-32`: in code, 2026-12-06 (not run)

**What was built.** `image-rpi5-32`, a PRESETS row of the Yocto system for the target `rpi5-32bits-mesa`, which upstream
does not have (meta-raspberrypi's raspberrypi5 is 64-bit only). As the old tree's port-target.py derived it into the
checkout at build time, wk's **patch 0002** (`patches/0002-yocto-rpi5-32bits-mesa-target.patch`, upstream-shaped, to be
sent upstream with N22) adds the section to `Tools/yocto/targets.conf` (rpi5-64bits-mesa's keys, the image
`lib32-webkit-dev-ci-tools`, so the helper's SDK is the lib32 image's) and `rpi/local-rpi5-32bits-mesa.conf`
(rpi5-64bits-mesa's with `require conf/multilib.conf`, `MULTILIBS = "multilib:lib32"`,
`DEFAULTTUNE:virtclass-multilib-lib32 = "armv7vethf-neon-vfpv4"` and the four fixes). The image's task now applies wk's
patches before the helper, as every build does (it did not before: an image was not a "build" of WebKit), and its
`wk-built` names them on its first line. `git apply --check` passes against c192da3a; it does not apply to
`webkitglib/2.46` (9beb1ac7, fetched read-only today), which has no Pi 5 target at all.

**The four fixes, all in the target's local.conf** (each is a variable, so no layer and nothing outside the target's
version hash): the 4K-page kernel `KBUILD_DEFCONFIG:raspberrypi5 = "bcm2711_defconfig"`, `bcm2712d0.dtbo` by
`RPI_KERNEL_DEVICETREE_OVERLAYS:append`, `os_check=0` by `RPI_EXTRA_CONFIG:append`, and the glibc header: the old tree's
was a bbappend (`do_install:append` deleting the lib32 copy of `math-vector-fortran.h`), which a local.conf cannot carry
and which a file beside it would carry outside the helper's hash (it hashes the section's `*_path` files alone), so here
it is `PACKAGES:prepend:pn-lib32-glibc = "lib32-glibc-fortran-headers "` with `FILES:` for it: the 32-bit header in a
package nothing installs. The patch body says which is where, why, and what is unverified.

**Found on the way (two bugs of K21b-2/3, fixed here).** (1) `webkit.CROSS` placed the extras with `PLACE`, which set
`d=Tools/yocto/image_extras`, then `APPLY` read the patches from `$d`: every cross build with a patch in patches/ (0001
is there since 36e58560) would have ended `NOT BUILT: wk's patch ... neither applies`. The extras' directory is `$x` now,
and both scripts apply the patches first. (2) `APPLY` loops on `$w`, which `IMAGE` used for the helper's workdir: now
`$wd`. The tests passed an empty patch list, so neither showed; each script is now run with a real patch.

**A finding for the person: wk's patch 0001 does not apply to `webkitglib/2.46`** (`git apply --check` at 9beb1ac7:
WebKitCommon.cmake:409 and WebKitMacros.cmake:991), so under the Patches rule every build in a 2.46 workspace ends NOT
BUILT naming it, and patch 0002 the same. The matrix's 2.46 cells (plain, 32-bit) need the rule to say what a patch
does on a branch it was not made for; not decided here.

**Decisions the plan left open.** Derived from `rpi5-64bits-mesa` (in upstream since 2026-05-19), not the old tree's
`rpi4-64bits-mesa` (2.46 had no Pi 5 target). `image-rpi5-64` keeps upstream's 16K-page kernel, so a 32-bit against
64-bit comparison on the Pi 5 varies the kernel's page size too (the old tree gave both widths the 4K kernel); the
person's to say if image-rpi5-64 should take it. `machines/rpi5.conf` is unchanged (`image=image-rpi5-64`, `arch=arm64`):
one board runs one image at a time, so **a 32-bit Pi 5 run needs the Pi 5's SSD flashed with `image-rpi5-32` and its
conf's `image=image-rpi5-32` and `arch=armhf` changed by the person**; no second conf was added.

**Proven by the tests.** tests/test_image.py: the preset's task argv (the target, the extras, the patches); `IMAGE` run
by a real sh and git applies a `git format-patch` patch before the helper runs and names it in `wk-built`; live, upstream's
own `YoctoTargetsConfig` (the class of cross-toolchain-helper at c192da3a, run alone because the script imports
requests) reads the patched Tools/yocto and offers `rpi5-32bits-mesa` with its image, conf and environment, and every
other target's version hash is unchanged by the patch (an image built before it is still current). tests/test_cross.py:
`CROSS` with a real patch applies it and records it. test_build's live check applies 0002 at c192da3a.

**Unverified (the first image says):** the whole target under bitbake: the multilib tune at scarthgap, the PACKAGES form
of the glibc fix, the kernel and overlay names in this meta-raspberrypi; that the lib32 image's SDK holds one
`environment-setup-*` script (the helper sources the first it lists, and a multilib SDK with two would be a coin toss);
that poky maps the image's `IMAGE_INSTALL` to lib32 packages itself (the old tree carried a bbappend that did, saying
that without it the lib32 image was a 64-bit rootfs under the lib32 name: if the first image's userland is 64-bit,
that is the fix); that wk's `bench` and `tailscale` fragments' recipes
build as lib32 variants. Live: `wk build <ws> image-rpi5-32` on moose, then a boot of the Pi 5 from it.
`./wk selftest`: 1190 tests OK (2 skipped).

## K21b-9 (2 of 3), the Buildroot images for the Pi 3 and the Pi 4: in code, 2026-12-06 (not run)

**What was built.** `image-rpi3-32-buildroot` and `image-rpi4-32-buildroot`, PRESETS rows of a new system `buildroot`
(Linux only; `run`, `test` and the rest refuse them as images), the flag the defconfig. One task in the build group,
sized as an image (4608 MB a job), `webkit.BUILDROOT_IMAGE` in the workspace's container: wk's patches applied; the build
host, `lib/wk/bench/buildroot/Containerfile` (Ubuntu 22.04, Buildroot's mandatory host packages, **the fork
WebPlatformForEmbedded/buildroot at d8ce43b0, the `wpe` branch's tip read today, committed 2026-07-03**, the old tree's
pin too), made by `podman-host build` when `localhost/wk-buildroot:<the Containerfile's sha256, 12>` is missing; in it,
as the user (`--userns=keep-id`), `make -C /buildroot O=<ws>/build/buildroot/<preset> BR2_EXTERNAL=<wk's tree>
<defconfig>` then `make ... BR2_JLEVEL=<jobs> wpewebkit-rebuild all` (Buildroot's manual: that sequence rsyncs the
override's source), the WebKit the checkout by `WPEWEBKIT_OVERRIDE_SRCDIR` in the output's `local.mk` (the fork's
package is `wpewebkit`, package/wpe/wpewebkit/; WebKitBuild, LayoutTests, JSTests, PerformanceTests, ManualTests and
Websites excluded from the copy), `BR2_DL_DIR` and `BR2_CCACHE_DIR` in the wk home's `cache/buildroot/` (a new `wk gc`
pin on a Linux server beside `yocto`). Then `sdcard.img` is copied to `<ws>/build/<preset>/` and `wk-built` written:
`<sha> <preset> [patches]`, `<the fork's commit> <defconfig>`, the files. The flash line is `bmaptool copy --nobmap
<ws>/build/<preset>/sdcard.img /dev/<medium>` (no block map), the same two boot-partition files after it.

**wk's external tree** (`lib/wk/bench/buildroot/`): `configs/README` says every change; `raspberrypi3_wpe_2_46_cog_defconfig`
is the fork's with the old external's four additions (wpa_supplicant, OpenSSH not dropbear, `board/linux.fragment` with
TUN and netfilter, iptables), the 3B+ firmware override, an ext4 root (the cog defconfig makes a tarball alone), python3
and rsync (run-benchmark on the board, K21b-6), iw, and `package/wk-tailscale` (Tailscale 1.102.2 for arm at the Yocto
recipe's checksum, and BusyBox init scripts that spend `wk-wifi.conf` and `wk-tailnet` from the boot partition as the Yocto
images' units do); and less than the fork's: **no `--overclock-pi3`** (it writes `force_turbo=1` with `over_voltage=5`: an
overclock and the warranty bit, against AB-STATUS's rules), no `--tvmode-720` (the display guard wants the plug's 1080p60),
no autostarted cog. `board/post-image.sh` runs before the fork's genimage step and puts each board's `cmdline.txt` (the
governor at performance, perf_event_paranoid -1, the Pi 4's root on sda2: its USB SSD alone) and `config.txt` pins (those of
bench.conf) in place. `raspberrypi4_wpe_2_46_cog_defconfig` is the Pi 3's with the Pi 4's changes, as the old README
derived its 2.38 one: cortex-a72, bcm2711-rpi-4-b, board/raspberrypi4's scripts, `RPI_FIRMWARE_VARIANT_PI4`, the tree's
`bcm2711` defconfig on rpi-5.15.y gzip-compressed (the old tree's two measured boot fixes), no gst-omx or vcdbg, and the
graphics mesa v3d/vc4 on KMS, weston on DRM, wpebackend-fdo and cog's Wayland platform: **not the fork's cog DRM platform**,
which its raspberrypi4_wpe_defconfig names but which needs `BR2_PACKAGE_HAS_LIBGBM`, a symbol this tree does not define
(package/mesa3d at the pin, read today), so kconfig drops it. `external.mk` keeps the old tree's host-python fix (its
libffi does not assemble on an arm64 host: moose).

**Decisions the plan left open.** The container is made by the task on first use, not by the setup's sdk role: that role
pulls a published image and removes every image no container uses, which this one is between builds, so it would be
removed at each setup; made where it is used, tagged by its file, there is no setup step and a new pin is a new image (the
cost: the first build after a setup rebuilds it, minutes). The firmware for the Pi 4 is the package's own pin with libdrm,
raspberrypi/firmware d016a6eb (2020-12-18), not changed: an external cannot change a package's version (it is fixed in
rpi-firmware.mk). A board conf's `image=` still names Yocto images alone: `wk build <ws> wpe-release --on <board>` for a
Buildroot board needs the bench side below, so a Buildroot image is built and flashed, and no board's conf names it
yet.

**The bench side, for K21b-6 (not built).** On a Buildroot image the WebKit is the image's own (/usr/lib), there is no
SDK and no `--cross-target`: a cross build is `make wpewebkit-rebuild` in the image's output tree with the override, and
the slot is the package's installed files (Buildroot's `packages-file-list.txt`, the old tree's slot), run by the image's
cog with the slot's libraries first on the path. The browser: upstream removed run-benchmark's cog driver on 2026-09-28,
but **`webkitglib/2.46` (9beb1ac7, fetched read-only today) has `browser_driver/linux_cog_driver.py`** (`--browser cog`;
it runs `cog` from PATH with `--webprocess-failure=exit`, `COG_PLATFORM_NAME`/`_PARAMS` to choose the platform: `wl` on the
Pi 4's weston), so a leg on a Buildroot image is `run-benchmark --browser cog` from a 2.46 workspace's Tools/Scripts synced
to the board, never MiniBrowser; 2.52's Tools are unread (the branch was not fetched). The image has no chrony, watchdog
or `/run/wk-keep-running` hold yet (the Yocto `bench` fragment's), which `wk board boot` and the guards assume.

**Proven by the tests** (tests/test_buildroot.py): the task's argv, sizing and flash line; each preset's defconfig exists in
the tree; refused on a Mac and by `wk run`; `BUILDROOT_IMAGE` run by a real sh and git with the host's podman, make and the
container's git as stand-ins (the container's own command run here): the container built once and not again, the two
makes with the external, the jobs and the cache's variables, `local.mk` naming the checkout, the image copied and
`wk-built`, wk's patches applied first and named, a failed make leaving no image and no record.

**Unverified (the first live build says):** everything Buildroot does with these files: the defconfigs through kconfig
(a symbol dropped silently is the usual failure: `make savedefconfig` and a diff after the first `make <defconfig>`
shows it), the 2.46 package options with a `webkitglib/2.46` checkout (the package was written for the fork's wpe-2.46)
and with 2.52's, the init scripts, the kernel fragment, and that a Pi 4 rev 1.4 boots this kernel and firmware (no
Buildroot image of the old tree ever reached its userspace). Also that `podman-host` takes `build`, `image exists` and a
keep-id `run` with these mounts from inside the SDK container (DESIGN.md measured it reaching the host's podman). Live:
`wk build <ws> image-rpi3-32-buildroot` on moose, then a flash and a boot of the Pi 3.
`./wk selftest`: 1198 tests OK (2 skipped).

## K21b-9 (3 of 3), buildbox4 as a second cross builder: in code, 2026-12-06 (not run)

**What was built.** A board's `builder=` may name two Linux servers, `builder=moose,buildbox4` (lib/wk/core/conf.py:
`Conf.builders`, and `Conf.builder` the first; each must be a Linux server of the fleet). This is the one conf addition the
item allowed, **flagged for the person (AB-STATUS Q25)**; no machine's conf uses it yet. `wk build <ws> <preset> --on
<board>` typed on a builder of the board's list builds there (lib/wk/core/dispatch.py `builder`); typed anywhere else it
is typed on the first, and every other command for a board (`wk bench`, `wk board boot`, `wk doctor`) is the first
builder's wherever it is typed: those reach the board over the tailnet, and K15 keeps benchmarks off buildbox4.

**The SDK on buildbox4.** The task is the same argv as moose's: build-webkit runs the helper's `--build-toolchain` itself
when the image's SDK is missing (K21b-3), so a builder without it builds it, from the downloads and shared state of its
own wk home (`cache/yocto/`, yocto_env), once per image hash: hours, and disk (the old tree's ~120 GB a lane) that
buildbox4's share has not been measured for. `SDKMACHINE`: upstream's helper and targets set none, so the SDK's host is
poky's default for the build host, which on buildbox4 (x86_64) is x86_64 whichever way poky decides it; nothing is set.
**No sstate mirror from moose**: buildbox4 is off the tailnet behind its gateway (DESIGN.md, Shared machines), moose's
sstate is not served anywhere and buildbox4 cannot reach moose, so `SSTATE_MIRRORS` (Q17's plan) has no URL to name;
the "measured before relied on" of Q17 is then the first SDK build on buildbox4, timed.

**What does not work yet, and why `wk ab` is unchanged.** The cross build's task deploys the slot to the board over
ssh on the tailnet (K21b-5), which buildbox4 cannot reach: a build there ends failed after building, at the deploy
("does not answer"), its products and `wk-built` in place. And a board's bench reads both arms' products on one builder
(the jsc suites run the VM from the builder's workspace, K21b-6). So the chain still builds both arms on the first
builder; giving arm b to buildbox4 needs a step that moves its products to moose (which reaches buildbox4 through the
gateway) and deploys from there: a new step, not asked for, so not built: the person's at the next question round (Q25).

**Proven by the tests** (tests/test_cross.py `TestASecondBuilder`): the conf parses two builders, the first the default,
and a non-Linux one is refused naming it; typed on the second builder the build is queued there with the same argv as on
the first, nothing typed elsewhere (its SDK built by build-webkit from its own cache); typed on the workstation it goes to
the first builder, and a bench typed on the second goes to the first. `machine ls` shows the list as written.
**Unverified:** everything on buildbox4 itself: the SDK build there, its time and disk, under its share.
`./wk selftest`: 1201 tests OK (2 skipped).

## A patch names the upstream commit it needs (`Since:`), and is skipped where the tree lacks it: in code, 2026-12-06 (not run)

Found under K21b-9: patch 0001 does not apply to `webkitglib/2.46` (it has no CMake PGO: 94556bd2, 2026-04-10, introduced
it) and 0002 neither (no Pi 5 target: fb1bf8cc, 2026-05-19), so under the Patches rule every 2.46 build ended NOT BUILT,
blocking the matrix's 2.46 cells. Now each patch's message ends with `Since: <sha> (<subject, date>)` (0001: 94556bd2,
0002: fb1bf8cc; PLAN.md's Patches rule documents it), and `APPLY` (lib/wk/webkit/__init__.py, every build's task: native,
cross, Yocto and Buildroot images) reads it: where `git merge-base --is-ancestor <since> HEAD` fails (a commit not even in
the checkout's objects fails it too) the patch is skipped ("wk's patch <n> is skipped: <head> does not contain <sha>") and
the record names it `<n>:skipped`; otherwise it applies or is applied as before. The record is now built as the patches
go (`$pr`), not copied from the list given. The products guard compares with `webkit.same_patches`: each patch by name in
order, an applied one at its sha256, a skipped one by name (none of its text was built; a checkout that came to contain
the commit is another HEAD, which the guard refuses first). Both patches still apply at c192da3a (`git apply --check` in a
private index; the selftest's live check). Tests (tests/test_build.py, real git in a scratch checkout): a patch with a
Since line skipped and recorded at a commit before it, applied at the commit; `same_patches` for both records.
**Live:** a build in a `webkitglib/2.46` workspace (its first: K21b's 2.46 cells).
`./wk selftest`: 1202 tests OK (2 skipped).

## No PGO before 2.52: in code, 2026-12-06 (not run)

The person, 2026-12-06 evening: "Do not apply pgo to 2.46, only to 2.52 onward". The line is upstream's CMake PGO commit,
94556bd2 (2026-04-10; in 2.52, not in 2.46), `webkit.PGO_SINCE`, read in the workspace as `git merge-base --is-ancestor
94556bd2 <commit>`, for the Mac's Xcode PGO too (no upstream gate of its own, but a 2.46 tree predates the whole setup).
`wk build <ws> <pgo preset>` on a checkout whose HEAD lacks it is refused before anything is queued, naming the plain
preset (`x is at a commit before upstream's CMake PGO (94556bd2): ... `wk build x jsc-release` builds it plain`).
`wk ab` reads each arm's pinned commit on each machine after the checkout: where either lacks it, both arms build the
plain presets (jsc-release, mac-release, wpe-release) and each bench is given `--preset <plain>`, said as `<machine>:
<sha> is before upstream's CMake PGO (94556bd2): both arms measure <presets>`. Tests: tests/test_pgo.py (the refusal on
moose and the Mac, nothing queued), tests/test_ab.py (B before the line: both arms plain on the Mac and on the Pi 5, the
benches' `--preset`, the line printed). **Live:** the first `wk ab` with a 2.46 arm.
`./wk selftest`: 1204 tests OK (2 skipped).

## `wk status` shows what a task waits for: in code, 2026-12-06 (not run)

The person, 2026-12-06 evening: "How can I see in wk status what depends on what?". pueue's status JSON holds each
task's `dependencies` (ids); `seams.Task` now carries them (`after`, read by wk.tasks.pueue.job), each row of
`wk status` names their labels (`"after"` in `--json`, an id no listed task holds said as itself), and a line says them
after the state: `x:build:jsc-release-pgo:collect queued   after x:build:jsc-release-pgo:gen, 0m00s`, so a PGO build
reads gen, collect after gen, use after collect, and a bench after the builds it was queued behind. Tests
(tests/test_status.py): the line, the rows, and a PGO build's three tasks through the fake pueue's JSON. **Live:** the
next `wk status` during a chain.
`./wk selftest`: 1206 tests OK (2 skipped).

## `wk stop --tasks` removes the queued tasks together: in code, 2026-12-06 (not run)

Found live on tolken, 2026-12-06 17:45: `wk stop --tasks` removed the queued tasks one `pueue remove <id>` at a time, in
ascending order, and pueue 4.0.5 refused the first ("pueue remove failed on here: The command failed for tasks: 44": 45
and 46 were `--after` 44), so it ended 1 having removed nothing. **Read in pueue v4.0.5's source** (a blobless clone of
Nukesor/pueue at the tag, read-only): the daemon's remove handler drops from the call each task that
`State::is_task_removable` refuses, which is a task with a dependant not yet Done unless every such dependant (and
theirs, recursively) is in the same call. So one `pueue remove` of every queued id is accepted, and that is what wk does
now: `Tasks.kill(*ids)` (lib/wk/tasks/pueue.py) removes the queued ones in one call, then kills the running ones; `wk stop
--tasks` and `wk build <ws> --kill` both pass all theirs (the latter removed the last first before, which worked; one
path now). The fake pueue (tests/pueue.py) refuses as the real one does. Tests: tests/test_status.py (a PGO build's
chain: `pueue remove 1` alone refused by the fake; `wk stop --tasks` sends `remove 1 2` then `kill 0` and exits 0),
tests/test_pgo.py (`--kill` the same). **Live:** the next `wk stop --tasks` on tolken with a chain queued.
`./wk selftest`: 1207 tests OK (2 skipped).

## The thermal guard waits, not refuses, while a task of wk's runs: in code, 2026-12-06 (not run)

Found live on tolken, 2026-12-06 17:50: `wk ab aa ...` queued its twelve build tasks, then its first `wk bench ...
--detach` was refused before queuing ("thermal: the pressure is Heavy; fix: let tolken cool until the pressure is
Nominal"), read while aa-tolken-a:build:jsc-release-pgo:gen compiled. Now the thermal guard (lib/wk/bench/guards.py
`thermal`) does what the cpu guard does (K10): read before queuing, a pressure above Nominal while a task of wk's runs
(pueue's running tasks, the cpu guard's reading) is WAITS, "the pressure is Heavy, while <task> runs", fix "wait for it:
the task rests and reads it again at its start"; `wk doctor` shows the row as waits with the task. The benchmark's task,
queued behind the build, starts through run.start (shared with the PGO collection since the K20 fix): the rest slept
out, then every guard read, thermal as before, so a pressure still above Nominal ends it NOT RUN. Tests:
tests/test_bench_guards.py (Heavy while a build runs reads waits; read by the task, bad; with nothing running, bad),
tests/test_bench.py (typed during a build, Heavy, the bench queues behind it). The task's start (the rest, then the
reading) is run.start's, tested by test_pgo's collection cases. **Live:** the next `wk ab` on tolken.
`./wk selftest`: 1209 tests OK (2 skipped).

## wk's patches are applied fresh, every path they touch put back first: in code, 2026-12-06 (not run)

Found live on tolken, 2026-12-06 19:3x: every task of the aa chain (each re-enters `wk build`, which applies the patches)
ended
```
error: Tools/yocto/rpi/local-rpi5-32bits-mesa.conf: already exists in working directory
NOT BUILT: wk's patch 0002-yocto-rpi5-32bits-mesa-target.patch neither applies to c192da3a... nor is applied (git status shows what differs)
```
**Reproduced** with git in a scratch repository holding WebKit's Tools/yocto/targets.conf at c192da3a: patch 0002 applied
once, `git apply --check --reverse` passes (so the revision of the patch is not the cause: its diff is the same at
bfa1f50f and f2ee752b, only the Since line, outside the diff, was added). Then `git checkout --force --detach HEAD`, as
`wk ab` does: targets.conf is put back, the file the patch added stays, untracked. Now the reverse check fails
("patch failed: Tools/yocto/targets.conf:89") and the forward one too ("already exists in working directory"): the
log above. Fix (lib/wk/webkit/__init__.py APPLY): before applying, every path each patch touches (`git apply
--numstat`) is put back as HEAD has it, `git checkout HEAD --` where HEAD has it and `rm -f` where it does not (a file
the patch adds; never `git clean`); then each patch not skipped by its Since line must apply (`git apply --check`, `git
apply`), else NOT BUILT "does not apply to <sha>". The "applied already" test is gone: the working tree differs from
HEAD only by the patches, whatever an earlier build, an older revision of a patch or a forced checkout left. Tests
(tests/test_build.py): a patch applied again on the next build, the tree the same; a patch adding a file, applied
twice, then a revision of it applied over the first, then after a forced checkout; a HEAD the patch does not fit ends
NOT BUILT and keeps the record. **Live:** the next `wk ab` on tolken.

## The Pi 5 is a board like the others: in code, 2026-12-06 (not run)

The person, 2026-12-06 evening: "You can do whatever you want to rpi5, it has nothing of value and should look like the
other pi's". Read live: its EEPROM's BOOT_ORDER is 0xf461 (SD first), bootloader 2025-12-08. So the bench image is its
SD card whole, and its NVMe is wiped, used later as the medium if the A/A floor asks (K18). Deleted: the `workstation=`
conf key (conf.py's documentation; nothing parsed it apart) and machines/rpi5.conf's line; `wk board boot`'s Pi 5
branch (the `vcmailbox 0x0003808b 4 4 0xf64` one-shot boot order and the reboot over ssh on the workstation): for every
board it waits on the tailnet up to wk_boot_wait, reads upstream's version file and holds it. The `image` guard's fix
for a board with no version file is now the reflash, as for another target's. bench.conf: no
`CMDLINE_ROOT_PARTITION:raspberrypi5` (meta-raspberrypi's root, mmcblk0p2, the SD card); the Pi 4's /dev/sda2 stays (its
USB SSD). `wk build --help`: one whole-medium flash for every board, the Pi 5's SD card. AB-STATUS.md's Media and Boot
selection, PLAN.md K21b-4. Tests (tests/test_board_boot.py): the Pi 5 and the Pi 4 waited for, read back and held alike,
nothing typed elsewhere; the doctor row's reflash. **Live:** the person flashes image-rpi5-64 to the Pi 5's SD card, then
`wk board boot rpi5`.

## gpg-agent in each workspace's container, for the image build's `repo init`: in code, 2026-12-06 (not run)

Found live on moose, 2026-12-06 19:5x, the first image build (task 21, `wk build img image-rpi5-64`): upstream's
cross-toolchain-helper (`python3 ./repo init -u <workdir> -m manifest.xml --depth 1`) failed:
```
gpg: error running '/usr/bin/gpg-agent': probably not installed
gpg: failed to start gpg-agent: Configuration error
cross-toolchain-helper ERROR: Error initializing repo
```
Read in the container (wkdev-sdk 2.55-v6-e170d4c, Ubuntu 26.04.1): gpg 2.4.8 installed, gpg-agent not (candidate
2.4.8-4ubuntu3.1). The repo launcher imports its release keys with `gpg --homedir ~/.repoconfig/gnupg --import`, which
starts gpg-agent. `--no-repo-verify` is not the fix (it drops repo's own verification). **Read in webkit-container-sdk at
the pinned tag** (a scratch clone): wkdev-create has no package option (.wkdev-init takes `--packages`, which wkdev-create
never passes); its `.wkdev-firstrun` hook is a file in the container's home, which is the login's own home, shared with
the person's own containers; and it runs `ghcr.io/igalia/wkdev-sdk:<the checkout's tag>` and no other image, so a
derived image would have to take upstream's name. So the last of the three ways, in the container driver
(lib/wk/workspace/drivers.py): every command wk runs in a container through wkdev-enter (a task, `wk enter`, `wk run`,
the sizing probe) goes through PACKAGED first, `dpkg -s gpg-agent` (a few ms) and, when it is missing, `sudo apt-get
install` (dpkg's lock waited for, so two tasks entering at once do not fail each other); a failure ends the command
with apt's words and "wk: the container lacks gpg-agent, which apt-get did not install (PLAN.md N25)". So a container
made before this (moose's wk-img) gets it at its next command, with nothing typed by hand; the creation-time install of
the first version of this entry is gone in favour of the one path (initialisation's wait alone enters without it).
PLAN.md N25 is the person's report upstream. Tests: PACKAGED run by a real sh with recording dpkg and sudo stubs (no
package: installed, then the command runs; installed: the check alone; apt failing: exit 1, the command not run); every
command's argv in tests/test_drivers.py, test_end_to_end.py, test_enter.py, test_shared.py. **Live:** `wk build img
image-rpi5-64` on moose again.

## The first image builds on moose, 2026-12-06 evening: repo init's gpg-agent, then perf's python module

`wk build img image-rpi5-64` (task 21) ended in minutes: upstream's cross-toolchain-helper runs the `repo` launcher,
which imports its signing keys with gpg and needs gpg-agent, absent from the SDK container (dbbd4d9f: wk installs
it before every command in a container; N25 for upstream's image). The second build, image-rpi4-64 (task 22), passed
repo init (the keys were already in ~/.repoconfig from the first try) and ran bitbake for 1 h 45 to task 10046 of
13266, where poky scarthgap's perf recipe (in meta-webkit's webkit-dev-ci-tools image) failed building its python
module against the Pi's 6.6.63 kernel: `tools/perf/util/bpf_counter.h:9:10: fatal error: bpf/bpf.h: No such file or
directory`. The bench fragment now removes perf's `python` PACKAGECONFIG (the bindings; perf itself stays). The Pi 5
image (task 23) was at task 10149 of 13266 when this was written and fails the same way; both are re-queued after the
deploy, and the sstate makes the first ten thousand tasks instant. Data only; the proof is the next build.

## The Mac's measured PGO build under full LTO does not link at c192da3a, 2026-12-06 21:30 (tolken, the aa A/A)

aa-tolken-a's mac-release-pgo: the instrumented Xcode build and upstream's collect-pgo-profiles collection passed
(the signed pueued, no screenshot, the rest waited out, the three profiles read back), and the measured build failed in
WebKit.framework's link: `ld: LTO codegen error: Linking globals named 'WKIdentityDocumentPresentmentError': symbol
multiply defined!` Upstream's own Release default is thin LTO (Base.xcconfig's WK_DEFAULT_LTO_MODE), and the class is
compiled into two targets of WebKit.xcodeproj, which full LTO's single module refuses. The Mac's measured build is thin
until a full-LTO Release links (pgo.py MAC_LTO; N26 for the person); Linux keeps full (N19). The jsc-release-pgo chains
of both arms passed all three phases on this run (the measured jsc linked under patch 0001's three hunks).

## The image builds' last task, 2026-12-07 00:0x: the SDK refused wk's duplicate profile runtime; the pgo fragment goes

With perf's python bindings off, both images ran every one of bitbake's 13266 tasks and failed in the last,
`do_populate_sdk`: dnf's transaction test: "file /usr/lib/clang/20.1.1/lib/linux/libclang_rt.profile-aarch64.a from
install of compiler-rt-sanitizers-staticdev-20.1.1-r0.cortexa76 conflicts with file from package
compiler-rt-staticdev-20.1.1-r0.cortexa76". Upstream's SDK already carries the profile runtime (compiler-rt-sanitizers,
which the image installs, builds it; the SDK's staticdev packages follow), as the old tree had found; K21b-2's `pgo`
fragment (compiler-rt's `profile` PACKAGECONFIG, from a reading of meta-clang's compiler-rt recipe alone) made a second
copy. The fragment is deleted; the extras are tailscale+bench. The fragments' change moves the image's hash, so both
images rebuild from the sstate (minutes to the SDK step). Also seen: the rpi4 image's second run reused 9604 of 13266
tasks, the rpi5's 13187: the shared sstate under the wk home works across the two targets.

## The first image, the first A/A result, and two findings, 2026-12-07 00:40 to 02:00

- **image-rpi4-64 built** on moose (task 26, 2026-12-07 00:41, from the warm sstate; the first wk image):
  `webkit-dev-ci-tools.wic.xz` 758 MB, its `.wic.bmap`, the `.tar.xz` 739 MB, `wk-built` recording c192da3a's workspace,
  patch 0001's sha and upstream's version line `rpi4-64bits-mesa f39b751b7ddd47fa48d8a54c24edd9ed`. The Pi 5's image
  builds behind it. Flashing is the person's (`wk build --help`).
- **The js3 A/A on tolken, 2 rounds, end to end** (aa-tolken-a:bench:js3, JetStream 3 in jsc-release-pgo, both arms
  c192da3a): a 510.31, b 511.95, p 0.447, "Results ARE NOT significant". The whole path ran as designed: the three-task
  PGO builds through patch 0001, the collections after their rests, compare-results over the stitched legs.
- **Arm B's mac-release-pgo passed all three phases** under thin LTO (its measured build linked), the first complete
  Xcode PGO build in wk. **Arm A's measured build failed** in the same tree with the linker crashing: `clang++: error:
  unable to execute command: Abort trap: 6 ... linker command failed due to signal` linking
  `testLibJSCToolsHelper` (JavaScriptCore's tools test helper), after its own instrumented build and collection
  passed; the other arm's identical link succeeded minutes before. Re-typed `wk ab aa` at 02:00 to run it again; if
  it recurs, ld64 under thin LTO with the profile is the suspect, to be read in its own log.
- **A re-typed `wk ab` re-queues every PGO build** (done ones too): K21c.


## Arm A's measured Xcode build failed twice on its own products directory: a PGO phase without a record starts clean: in code, 2026-12-07 (not run)

tolken, 2026-12-07 02:40, aa-tolken-a's `mac-release-pgo:use`, twice (the re-typed `wk ab aa` above), the link of
`testLibJSCToolsHelper`:

    LLVM ERROR: Unexistent dir: '/Users/jmichaud/wk/ws/aa-tolken-a/build/Release-pgo/JavaScriptCore.build/Release/testLibJSCToolsHelper.build/Objects-normal/arm64/testLibJSCToolsHelper_lto.o'
    clang++: error: unable to execute command: Abort trap: 6

Not ld64 under thin LTO as suspected: arm A's `Release-pgo` had first served the full-LTO measured build (before
d4b3bf00), whose `-object_path_lto` is a file, so `<target>_lto.o` was left a file; thin LTO wants a directory of that
name, and Xcode's incremental build does not recover. Arm B's `Release-pgo` never saw full LTO and linked. The rule now
(`Build.fresh` in lib/wk/bench/pgo.py): before the gen phase builds into `<products>-gen` and before the use phase
builds into the measured products, a products directory (the WEBKIT_OUTPUTDIR holding `wk-built`) that exists and
whose record is not of this build (none, another commit, or wk's patches as they were: the products guard's
judgement, now `webkit.current`) is removed, and the phase's log says `removed <dir>: no complete record`; one whose
record matches is left to upstream's incremental build. CMake and Xcode alike. Tested in tests/test_pgo.py; not run
on a machine. The next `wk ab aa` on tolken clears arm A's Release-pgo by itself.

## The Mac A/A measured end to end, 2026-12-07 05:40 (tolken, `wk ab aa c192da3a c192da3a --suites js3,sp3 --rounds 2`)

The whole automated path, typed once (and re-typed after each fix, the same command): two workspaces at the pinned
sha, the jsc-release-pgo and mac-release-pgo chains of both arms as gen/collect/use tasks (wk's patch 0001 applied,
the collections after their rests, the Mac's measured build thin LTO and, for arm A, from a clean directory), the
benches queued after their builds, compare-results over the stitched legs:

    js3 (JetStream 3 in jsc, jsc-release-pgo): a 509.96, b 509.84, p 0.938, not significant (the runs before: 510.31
        vs 511.95 p 0.447; 511.94 vs 511.85 p 0.981)
    sp3 (Speedometer 3 in MiniBrowser, mac-release-pgo): a 57.54, b 57.83, p 0.343, not significant

An A/A reading not significant three times out of three. For reference only (other runs, other builds): K7's js3 of a
plain build read 475 to 486; the previous tree's sp3 of mac-release-pgo read about 29 rounds for 0.3%. The chain's
own costs this night (tolken, from pueue's times): a jsc-release-pgo chain about 10 min warm (gen incremental,
collection 8 min of rest plus 2 of JetStream, measured build minutes); a mac-release-pgo chain about 1 h 40 warm
(gen about 20 min incremental, the collection 25 min after its 15 min rest, the measured build 45 min; cold, the
measured build 50 min); js3 at 2 rounds 10 min, sp3 at 2 rounds 10 min. The report's `--last` printed both suites
and exited 0. Left for the real run: the person's branch fix (VM.cpp:989 under -Werror) and K21c, so that a re-typed
`wk ab` keeps the builds it has.


## The board plan rewritten: remote flashing and recovery, the noise floor, the orchestration, 2026-12-07 (research; nothing run)

The person, 2026-12-07: finish the plan for Pi benchmarking with PGO, remembering the old tree's lessons; run-benchmark
and upstream's stitching, A and B alternated between outer runs of a few iterations; a deep dive into noise and
perturbation, "as low as possible but not lower"; the Mac, Linux and the boards at once with a managed dependency
graph; upstream and real projects before tools of wk's ("should we use CI planning tools?"); the least maintenance,
few special cases; "this must be completely automation! The whole point of the dual medium was so that images could be
flashed remotely and were easy to recover"; the Pi 3, 4 (32 and 64) and 5 (32 and 64); one simple flashing mechanism
for all boards from existing tools; the boards all Wi-Fi only. Four agents read (the old tree's boot and flash record,
the Pi firmware's A/B against RAUC, Mender, SWUpdate, U-Boot and the rest, the noise literature against the record,
the orchestration tools against pueue); AB-STATUS.md has the design ("Media, remote flashing and recovery" and "Noise
and perturbation, revised", both 2026-12-07), the questions Q26 to Q32, and the sources (the research record of the
same date); PLAN.md has the items K21b-14 to K21b-19 and N27, N28. In one paragraph: the narrowing of 2026-12-06 (one
image per medium, a person reflashes) is undone; every board gets the Pi firmware's own A/B (two slots, `autoboot.txt`,
one-shot `tryboot`, the watchdog's reboot the fallback), written by the board itself with bmaptool from an image the
builder sends over the tailnet, verified end to end (the builder reaches the new system and reads its hash) before the
commit; `wk board flash` is the one new command; no RAUC, no CI tool, pueue kept with `timeout`, keepalives and a
priority; the noise work is a list of readings and fixes with the evidence for each, the leg as the unit, the order of
a pair of rounds drawn at random, a warm-up leg per arm, the arms' environments of equal length, the Pi 3B+ capped at
the clock it runs at warm, and a rule for choosing rounds and reading p across thirty tests a night. Corrections found
on the way: the p 0.048 A/A was moose's, not the Mac's; the jsc suites already feed compare-results one value a leg;
the 3B+ throttles at 60 °C, not 80; a 32-bit kernel's ASLR moves the stack by whole pages only. The code written
2026-12-06 for the narrowed design (K21b-4's `wk board boot`, K21b-5's slot path, `bench.conf`'s Pi 4 root line) is
amended by the items, not rewritten. Nothing here ran on a machine; the first image with the `ab` fragment is the
first live step.

## The board plan's answers, 2026-12-07 evening (the person; nothing run)

Q27 to Q32 and Q25 answered (AB-STATUS.md, Questions). The person's "tryboot does not work on rpi3 right?" was checked
against the firmware's documentation and the forum record (the research record): the one-shot flag with `tryboot.txt`
is documented for every model and stated for the Pi 3's bootcode.bin by a Pi engineer (2021-01-04); the partition-level
`autoboot.txt` A/B is confirmed only for the EEPROM boards (the Pi 3 on an engineer's "should", 2026-08-06); the old
tree never measured either on the Pi 3 (HANDOFF-boot.md's TODO). So the plan's mechanism is the file-level one-shot
`tryboot` with `os_prefix` on every board: one boot partition with `a/` and `b/`, two roots, `wkdata`, four primary
partitions; "Media" rewritten, K21b-14 and K21b-15 amended. Decided at the person's word: the Pi 3B+ at `arm_freq=1200`;
the EEPROM watchdog left unset (allowed, not simpler); a browser suite's count never below 2; the report upstream's
compare-results output alone; Buildroot kept, last; buildbox4 as a second builder after the first cross build on moose
is timed (K21b-20).

## K21b-14, the `ab` image fragment: in code, 2026-12-07 evening (not run)

The Yocto images gain the extra `ab` (lib/wk/bench/yocto/ab.conf, the extras `tailscale+bench+ab`): wic's layout is wk's
`wk-ab.wks` (one boot partition of 256 MB, `root-a` and `root-b` of 8 GB each, both the image's rootfs, `wkdata` 8 GB;
meta-raspberrypi's `WKS_FILE ?=` yields to it), `panic=10` on the command line, `kernel_watchdog_timeout=60` after an
`[all]` at config.txt's end, and the recipe `wk-ab.bb`: the script `wk-ab` (`slot`, `try`, `commit`; `wk-ab.sh` beside it,
found through FILESEXTRAPATHS), `/data` from the `wkdata` label with `/var/lib/tailscale`, `/etc/wpa_supplicant`,
`/var/log/journal` and `/var/wk` bound from it (RequiresMountsFor drop-ins on tailscaled, wk-wifi and wpa_supplicant@),
and systemd's `RuntimeWatchdogSec=30s`. Slot a is the boot partition's root (no `os_prefix`), slot b its `b/`: upstream's
boot-file list is untouched, the image boots slot a, and `b/` is written by the first flash (K21b-15). `try` writes
tryboot.txt as config.txt with the other prefix and reboots with the flag; `commit` copies tryboot.txt over config.txt
only when the firmware's tryboot property reads set; the slot is derived from the prefix of whichever file this boot
read. PLACE copies every `wk-<fragment>.*` companion and names each by sha256 in the fragment. Tests: the placement and
the helper's extras (tests/test_image.py), and the script's verbs run by a real sh on a scratch boot partition with a
stub systemctl (six tests, one found that a `$(...)` swallowed the script's exit). Not run: the fragment's parse by
bitbake, the wks (wic's `--fixed-size` of a rootfs twice, the empty ext4 of wkdata), the package names `xz` and
`util-linux-sfdisk` (the board's own tools for K21b-15's write), the firmware's tryboot property on each model: the first image build and N28's first boot say.
The Buildroot images' part is K21b-14b.

## K21b-15, `wk board flash <board> <ws>`: in code, 2026-12-07 night (not run)

lib/wk/cmd/board_flash.py: typed anywhere, it runs on the board's builder as a task in the board's group (`<ws>:flash:
<board>`, followed unless --detach), the command re-entered inside the task; there it reads the workspace's `wk-built`
of the board's image preset (the .wic.xz and upstream's version line), the board's `image` row and `wk-ab slot` (a
tried boot refused: the watchdog returns it), rsyncs the .wic.xz whole to the board's /var/wk/image (on wkdata), types
WRITE on the board (the image decompressed sparse beside it, `sfdisk -d` parsed by awk, the shared files compared
against the boot partition's and the write refused with exit 3 where they differ unless --force, slot a's root copied
by dd in MiB into the other slot's root partition and both read back by sha256, the boot partition copied out and
loop-mounted from its own file, the OS files put in the other slot's place with a README in overlays and the slot's
root= in cmdline.txt), then `wk-ab try`, waits for the board to stop answering and to answer again (wk_boot_wait each),
reads the slot (the tried one) and the version line (the image's), `wk-ab commit`, the hold. Every other outcome ends
the task naming what was read, the board on its old image. `wk board boot` now prints the slot and refuses to hold a
tried one. Tests (tests/test_board_flash.py): the queueing in the board's group, the forwarding from the workstation,
the whole task against a fake board that goes down on `wk-ab try` and comes up 40 s later on the new slot, slot b to a,
--force to WRITE, and the refusals: no image built, the board down or on another image, a tried boot, the shared files
(nothing tried), a failed write, a board that never comes back (300 s, nothing committed), one that does not go down,
one back on its old slot or another image (not committed), --dry-run. Two errors found on the way: the fake Machine has
no `to` (the board's address is Ssh's, as slot.deploy builds it), and a followed task in the forwarding test waits
forever without an ending (the test detaches). Not run: WRITE itself (BusyBox's dd, mount -o loop, sfdisk -d's format on
the board, xz's speed on a Pi 3), the two waits' bounds against a real reboot (the Pi 5 boots in under a minute; the Pi
3's time is read live): AB-STATUS.md's live steps 1 to 4.

## K21b-16, the board's noise fixes and readings, revised: in code, 2026-12-07 night (not run)

From AB-STATUS.md's "Noise and perturbation, revised" (items 1 to 3 and 7), the person's Q30 answered by the agent:
- the Pi 3B+ at `arm_freq=1200` and `arm_freq_min=1200` in bench.conf and the Buildroot board's config.txt, in place of
  `temp_soft_limit=70`: one clock for every leg, the clock a warm 3B+ runs at under its default soft limit;
- the temperature guard, between a task's legs, waits for the SoC within 2 °C of `wk_leg_temp` (55, ansible/group_vars/
  all.json: above idle, under the Pi 5's 60 °C fan step), Krun's rule; at the task's start the 80 °C ceiling alone, so
  a cold board is not waited on (the warm-up leg heats it). The guards' Context gained `legged`, true for a task's
  readings once a leg has run (the first attempt made the band apply from the second reading on, which refused every
  run at its start: the fake world found it);
- on a board, `suites.alternating` puts one warm-up leg per arm first, B then A (0-B, 0-A), run and read like any leg,
  never a void and never a result (`Leg.warm`, `suites.measured`); a Mac and a Linux server keep every leg;
- every board leg runs under `perf stat -x, -e cycles,task-clock` in counting mode, its counts read back beside the
  result (`suites.counted`, `counts`; a PGO collection's legs too, one code path), and the run keeps "clock over the leg"
  (cycles over task-clock, GHz) in guards.json and the log, unknown where perf counted nothing;
- the `activity` row (never a void): swap-outs, major faults, allocation stalls, the memory pressure's total and the
  interrupts of brcmfmac, mmc and xhci, as deltas from the task's previous reading, in `wk doctor --on <board>` and
  after every leg.
Tests (tests/test_bench_board.py): the 3-round A/B's legs now 0-B 0-A 1-A 1-B 2-B 2-A 3-A 3-B with perf around each
and the counts read back, the clock and the activity in guards.json, the voids on the measured legs (the throttling
and the kernel line moved to the second run-benchmark run), a warm-up leg that trips a sticky bit kept and not void, the
band waited for between legs; the doctor's rows; the PGO collection's steps. Not run: perf's PMU on each model (the
A53's, A72's and A76's are in the device trees; `<not supported>` reads unknown), the target temperature against a real
Pi 5 under its fan curve, BusyBox awk on /proc/interrupts, xz's and dd's speed (K21b-15).

## K21b-17, the image's noise lines: in code, 2026-12-07 night (not run)

Read first in upstream at c192da3a: the Linux browser driver gives every launch a fresh HOME under TMPDIR (its
`prepare_env`, `tempfile.mkdtemp`), so the browser's cache and data are already per iteration and the one thing to fix
is where that directory lives; the WPE MiniBrowser driver passes `--fullscreen` itself (`linux_minibrowserwpe_driver.py`),
on both arms by construction; `motionmark1.3.1-60fps.plan` is the 1.3.1 plan with a patch that replaces the frame-rate
detection by 60. So: a board leg's environment carries `TMPDIR=/run/wk/tmp` (tmpfs; made and emptied with the leg's
directory), `wk-bench.bb` installs a tmpfiles.d line putting transparent huge pages at `madvise` (never `always`, whose
khugepaged is a night-long drift source), the `motionmark` suite runs the 60 fps plan on the Mac and a board alike (the
PGO collection keeps upstream's `motionmark`, collect-pgo-profiles' own plan), and a `firmware` row (never a void) reads
`vcgencmd version`, the bootloader's version where there is one, the kernel and its page size, the command line and
THP, in `wk doctor --on <board>` and in every run's guards.json at its start. Not written: a weston.ini mode line (the
display guard requires the plug's 1920x1080 at 60 Hz already, and the person's plugs are 1080p60; a line would be a
second place for the same fact). Tests: the leg's words and environment (test_bench_board, test_pgo_board), the
doctor's rows, the Mac's plan name (test_bench). Not run: tmpfiles' write to the THP knob on the Pi kernels, the plan's
patch on a board's MotionMark.

## K21b-18, the arms alike, the order drawn, the unit read: in code, 2026-12-08 early (not run)

- `slot.path` pads `<ws>-<preset>` with underscores to 40 characters, so A's and B's paths, which sit in the browser's
  and jsc's environment and argv, are of one length (Mytkowicz's environment-size bias, which a 32-bit kernel's ASLR
  does not move); a name longer than that is refused naming a shorter workspace name.
- `suites.order(base, rounds)`: each pair of rounds is AB BA or BA AB, drawn by `random.Random` seeded with the run's
  directory name (the same run, the same order; the log's "legs:" line says which), an odd last round drawn alone;
  `alternating` uses it on every machine; `wk_bench_rounds` is 6, even (it was 5: the person's earlier 5-round A/As
  stand as measured). Odd rounds are not refused: a smoke A/B at one round is useful, and micro interleaves itself.
- `suites.pad`: on a board of arch armhf each leg's environment carries `WK_PAD` of a length drawn from 0 to 4095 by
  the run's and the leg's names (Q28: yes); nothing on a 64-bit kernel.
- `wk bench --help`'s method for agents: an even --rounds, and how to read an A/B's summary (a change only at a p well
  below 0.05 and above the floor beside it; never stop on p; a significant A/A is a reading of the floor).
- A browser suite's count is upstream's plan's: wk types no --count for a bench (Q31: never below 2).
Tests: test_slot (the padded path, one length, the refusal), test_bench and test_bench_board (the order computed from
`suites.order`, the pairs mirrored, the legs line), The32BitBoard (WK_PAD per leg, under 4096, drawn), the rounds in
every queued line. Not run: anything on a machine.

## K21b-19, the orchestration conventions: in code, 2026-12-08 early (not run)

From the orchestration record of 2026-12-07 (pueue kept, nothing added): `launch.bounded` wraps a task's command in
coreutils' `timeout --kill-after=60 <seconds>`, and every task that touches a board over Wi-Fi is bounded (a board's
bench and a board's PGO collection by `wk_board_task_wait`, 21600 s; a flash by `wk_flash_wait`, 3600 s; both in
ansible/group_vars/all.json), so a board that vanishes ends its task at the bound and pueue fails what was queued after
it, the other boards' groups unmoved; `tasks.add` takes a `priority`, and an image build (hours) is queued at 10, first
among the ready tasks of the build group, never preempting (pueue's own semantics); the ssh keep-alives (ConnectTimeout
10, ServerAliveInterval 15, ServerAliveCountMax 3) were already every board command's (lib/wk/core/machine.py ALIVE).
The fake daemon (tests/pueue.py) now parses `add`'s options generally and starts the ready by priority. Tests: the
bounded lines of a board's bench, flash and collection (test_bench_board, test_board_flash, test_pgo_board, test_ab),
the image build's priority (test_image). Not run: a board unplugged during a bench (the bound against a real hang),
pueue 4.0.5's `--priority` flag spelling (its CLI has it; read live at the first image build on moose).

## K21c, the first half: a done, recorded PGO build is kept: in code, 2026-12-08 early (not run)

`wk build <ws> <pgo preset>` (and so each build `wk ab` types) reads the measured products' `wk-built` before queuing the
chain: complete (the use phase ends it with `profile <file>:<sha256>`), of the workspace's HEAD with wk's patches as
they are (`webkit.current`, the products guard's judgement), and for a board the slot's `wk-built` equal to it (the
deploy copied it beside the manifest it checked; a board that does not answer counts as not deployed): then "x:
jsc-release-pgo is built already, of <sha> with its profile (<where>): nothing queued", exit 0, and `wk ab` goes on to
the benches, which find no build ahead and queue at once. A record without the profile line (a phase that failed) or of
another commit queues the chain from gen, as before. Tests: the Mac's jsc build (test_pgo.py) and a board's
(test_pgo_board.py), each with the three cases. Left: resuming at the failed phase (gen's products and collect's profile
recorded and matching), the item's second half.

## K14's streaming: a step's output through tee, as it is written: in code, 2026-12-08 early (not run)

A bench's and a PGO build's step ran `exec "$@" > "$0" 2>&1`, so its output reached its file and the task's log only
when it ended (2026-12-05: moose's instrumented build 11 min silent, which `wk status` called stalled). Now `run.STEP`:
`{ "$@" 2>&1; echo $? > "$0.rc"; } | tee "$0"; exit "$(cat "$0.rc")"`, the output to the file and to the log line by
line, the exit code kept in a sidecar (POSIX sh has no pipefail); the runners no longer print the file at the end. The
fake Machine streams a Result's stdout to the world's stdout when `stream=True`, as the real one leaves it on the
terminal or in the log, and the test stubs say what they printed. Two `wk ab` report tests gained the line `wk status
--wait` streams for a failed task, which the real report had always shown. Not run: the pipeline on a Mac's sh and in
the container (tee is coreutils' and macOS's alike).

## K21c, the second half: a chain typed again resumes where its record stands: in code, 2026-12-08 early (not run)

`Build.resume` (lib/wk/bench/pgo.py): `gen` where the instrumented products carry no record of this commit with wk's
patches; `collect` where they do; `use` where, besides, `profile.sha256` names the profile and `collected`, which the
collection now writes at its end, holds those instrumented products' record to the byte. `chain` (lib/wk/cmd/build.py)
queues the phases from there, saying which stand. A phase that failed leaves no record of its own (gen's `wk-built` is
written at its end, `collected` at the collection's), so nothing half-done is reused. Found on the way: `resume` must
read the record before HEAD, since worlds with no products script no `git rev-parse` (four tests). Tests: the four
cases of the Mac's jsc chain (test_pgo.py). Not run: anything on a machine.

## The first image with the `ab` extra, queued on moose, 2026-12-08 early (live)

`wk machine setup moose` typed on alce (ok=71 changed=1: wk at e4c4e03f), then `wk build img image-rpi5-64 --detach`:
task 28 running in the build group (pueue 4.0.5 took `--priority 10`). The helper's log: wk's two patches applied, the
extras read as "ab+bench+tailscale" (the helper sorts them; the order in EXTRAS is nothing, and the comment there said
otherwise: corrected), "Image extras configuration has changed ... Wiping and resetting config" (a new hash, so the
image rebuilds from the sstate: the first ten thousand tasks instant, the rest about an hour, as 2026-12-07's builds
were). What this build proves: the fragment parses (bitbake), `WKS_FILE` yields to wk's layout, wic's two rootfs
partitions of fixed size and the empty wkdata, the recipe `wk-ab.bb` with its companion script, the package names `xz`
and `util-linux-sfdisk`. Its `.wic.xz` is then the person's N28: one flash of the Pi 5's card, the two files on p1.

## The first image with the `ab` extra built on moose, 2026-12-07 15:07 (live): the layout is the design's

`img:build:image-rpi5-64` (task 28, about 50 minutes from the warm sstate: 12390 of 12435 tasks reused), `wk-built`:
`124742fbb931 image-rpi5-64` with wk's two patches, upstream's version line `rpi5-64bits-mesa 5d82d5469aafa7d5bbd1251e33ea9156`
(a new hash: the fragment changed it, as designed), `webkit-dev-ci-tools.wic.xz` 1.50 GB (both roots compressed, as
estimated), `.wic.bmap`, `.tar.xz` 739 MB. Read on moose (the first 300 MB decompressed to a scratch file, `sfdisk -d`,
the boot partition loop-mounted read-only; the rootfs tarball listed):
- the partition table is wk-ab.wks's: p1 vfat bootable at sector 8192, 681574 sectors (wic sized it to its files, 333
  MB, not the 256 asked); p2 at 696320 (340 MiB exactly), p3, p4 each 16777216 sectors (8 GiB), type 83: root-a,
  root-b, wkdata;
- the boot partition: the firmware blobs, the five Pi 5 device trees, `overlays/` (68 files), `kernel_2712.img` and
  `kernel8.img`, `config.txt` ending `[all] kernel_watchdog_timeout=60 core_freq_fixed=1 dtoverlay=disable-bt
  arm_freq_min=2400` (ab's lines first, bench's after: the helper's alphabetical order, both under `[all]`), `cmdline.txt`
  `root=/dev/mmcblk0p2 ... panic=10 cpufreq.default_governor=performance sysctl.kernel.perf_event_paranoid=-1`;
- the rootfs: `/usr/sbin/wk-ab`, `/usr/bin/xz`, `/usr/sbin/sfdisk`, the mount units (data, var-lib-tailscale,
  etc-wpa_supplicant, var-log-journal, var-wk), wk-data.service, the three RequiresMountsFor drop-ins, systemd's
  `RuntimeWatchdogSec` drop-in, tmpfiles' THP line, the preset `98-wk-ab.preset` enabling all six, and the wants links
  (local-fs.target) in place; wk-watchdog.timer, wk-wifi and wk-tailnet as before.
- bitbake's one warning is upstream's image's ("group mail does not exist - using root", do_rootfs).
Found by the reading and fixed at once: K21b-15's WRITE required every partition to be a whole number of MiB, and the
boot partition is not; it is now copied in sectors, the root alone in MiB (tests/test_board_flash.py passes). What
the build does not prove: the first boot (the units' order, the firmware's reading of `kernel_watchdog_timeout`, the
board's `wk-ab slot`), which is N28's.

N28, for the person: on the machine with the card reader, with the three files copied from moose
(`~/wk/ws/img/build/image-rpi5-64/`): `bmaptool copy webkit-dev-ci-tools.wic.xz /dev/<the card>` (the .bmap beside it
is found by name), then on the card's first partition (labelled `boot`) `wk-wifi.conf` (`wpa_passphrase <ssid>
<password>` prints it) and `wk-tailnet` (one line: `rpi5 <a one-off auth key tagged as the servers are>`), the card
into the Pi 5, power on; then `wk board boot rpi5` typed on alce reads it back (slot a, committed).

## The Pi 4 image with the `ab` extra built on moose, 2026-12-07 15:42 (live)

`img:build:image-rpi4-64` (task 29, queued behind the Pi 5's at priority 10, about 35 minutes from the warm sstate: 12392
of 12435 tasks reused): `wk-built` `124742fbb931 image-rpi4-64`, the version line `rpi4-64bits-mesa e3f7ba49022f4de47424f82df50a9dd4`,
`webkit-dev-ci-tools.wic.xz` 1.50 GB, `.wic.bmap`, `.tar.xz` 739 MB; the same two warnings as the Pi 5's (upstream's
image's). Not flashed: the person, 2026-12-07 evening, "I'm not flashing the pi": the first install is wk's, from the
rescue each board runs (rpi3-rescue and rpi4-rescue are on the tailnet; rpi5 refuses alce's ssh under the tailnet
policy), and the A/B must take whole images, a boot per leg; the design is being rewritten on that (AB-STATUS.md).

## The board design corrected, 2026-12-07 evening: the rescue is the writer and the default, the A/B takes whole images

The person: "I'm not flashing the pi, wtf? I told you, we need to be able to do this in an automated way! Our A/B
testing needs to be able to test whole images, not just WebKit versions." Read from alce: `rpi4-rescue` and
`rpi3-rescue` on the tailnet (the old tree's rescues, plain sshd, no Tailscale SSH host key), the old `*-bench` nodes
offline 60 to 86 days, `rpi5` on the tailnet refusing alce's ssh under the tailnet policy. AB-STATUS.md's "Media,
remote flashing and recovery" is rewritten: the firmware's partition-level one-shot (`autoboot.txt` with the rescue's
boot partition as the default, `reboot "<n>"` into an arm's slot once; NOOBS's mechanism, documented for the EEPROM
boards and stated for the Pi 3's bootcode.bin), one layout of three systems (rescue, a, b, each a boot partition and a
root) and wkdata, the first install streamed from the rescue the board runs today (the Pi 3's behind its rescue's
partitions), the A/B of whole images by the image hash with a boot per leg. PLAN.md: K21b-21 to K21b-24, N29 (Q33 to
Q36), N28 withdrawn. The morning's code stands and is reworked by those items; the two images built today are of the
file-level layout and are not flashed.

## K21b-21, the partition-level layout and the one-shot script: in code, 2026-12-07 evening (not run)

`wk-ab.wks` is seven partitions: boot-r (active), boot-a, boot-b, each `bootimg-partition` of 256 MB; root-r, root-a,
root-b of 8 GiB, all the rootfs; wkdata 8 GiB (wic makes partition 4 extended; the roots and wkdata are logical, the
kernel's to read). `wk-ab.bb` deploys into upstream's bootfiles, which every boot partition gets whole, `autoboot.txt`
(`[all] boot_partition=1`: the rescue is the default; the firmware reads it from partition 1 alone) and `cmdline-r.txt`,
`cmdline-a.txt`, `cmdline-b.txt`, upstream's cmdline with `root=` on partitions 5, 6, 7 of `WK_DISK` (ab.conf: the Pi 3's
`/dev/mmcblk0p`, the Pi 4's `/dev/sda`, the Pi 5's `/dev/nvme0n1p`); config.txt chooses the cmdline by the firmware's
`[boot_partition=N]` filter, the one inferred link (the Pi 5's EEPROM has it since 2025-03-10, the Pi 4's start4.elf
since 2025-03; the pinned 20250430 firmware is read on the first boot; if a board lacks it, wic's per-label boot-file
lists are the way). `wk-ab` is two verbs: `slot` (r, a or b from the firmware's `chosen/bootloader/partition`) and
`boot a|b` (`systemctl reboot "2|3"`, once); nothing is committed, ever. `wk board flash` and `wk board boot` read the
slot with no state (from the rescue the image goes to slot a; the write itself is K21b-22's). Tests: the script's verbs
by sh on a scratch device tree (the exit through a `$(...)` again), the flash's cases, the boot's rescue case, the
kill-point exemption reworded. Not run: the image build with the three boot partitions and the three rootfs copies
(the .wic.xz about 2.2 GB), the filter in each board's firmware.

## K21b-22, the slot write for the three-system layout: in code, 2026-12-07 evening (not run)

`wk board flash`'s WRITE now writes one arm's slot from whatever runs: the .wic.xz decompressed sparse on wkdata, its
table read with `sfdisk -d`, the image's slot a (partitions 2 and 6: every slot of an image holds the same system) copied
by dd into the arm's boot partition (2 or 3) and root (6 or 7) on the medium the running root is on, each read back by
sha256 over its length (MiB blocks where the partition is whole MiB, sectors otherwise); the running system's own slot
is refused; no shared files remain (a slot carries its own firmware), so `--force` has nothing to write and is gone from
the task's line. Then `wk-ab boot <slot>` and the waits as before; the first install from the old rescue is the item's
other half. Tests: test_board_flash.py (22). Not run: WRITE on a board.

## The first image in the three-system layout built on moose, 2026-12-07 16:33 (live): the table and the boot files are the design's

`img:build:image-rpi4-64` (task 30, about 40 minutes from the warm sstate; 12404 of 12439 tasks reused), `wk-built`
`124742fbb931 image-rpi4-64`, the version line `rpi4-64bits-mesa 21127ad0cc5f515afa701148a94ffd3f` (a new hash: the
fragment's and its companions' text changed), `webkit-dev-ci-tools.wic.xz` 2.28 GB (three roots), `.wic.bmap`, `.tar.xz`
739 MB; the same two upstream warnings. Read on moose (the first 1 GB decompressed; the first boot partition
loop-mounted read-only):
- the table: p1, p2, p3 vfat of 681574 sectors each (wic sized each to its files), p1 bootable, at 8192, 696320 and
  1384448; p4 extended (type f) at 2072574, 67133442 sectors long: the roots and wkdata are logical inside it, beyond
  the gigabyte read (sfdisk's "Failed to read extended partition table" is that), so wic made the fourth partition
  extended as the agent's reading of poky said;
- p1: `autoboot.txt` is `[all] boot_partition=1`; `config.txt` ends with the three `[boot_partition=N] cmdline=cmdline-N.txt`
  sections, then `[all] kernel_watchdog_timeout=60` and bench.conf's Pi 4 lines; `cmdline-r.txt`, `-a`, `-b` name
  `root=/dev/sda5`, `sda6`, `sda7` with `panic=10` and the governor; upstream's `cmdline.txt` is there too, unused
  once the filter picks one (if a firmware lacks the filter, the firmware reads `cmdline.txt`, whose root is the
  rescue's: a board would then boot the rescue's root from any boot partition, visibly, and wic's per-label lists are
  the way);
- the files: the firmware blobs, the Pi 4's four device trees, `kernel8.img`, `overlays/`, in each of the three.
What the build does not prove: the firmware's filter (read at the first boot), `reboot "2"` under the Pi 4's EEPROM,
the logical roots' mount by the kernel. Next: the first install from `rpi4-rescue` (K21b-22's other half, Q34).

## K21b-23, steps 1 to 4: a leg runs on its arm's image, booted once where the board runs another: in code, 2026-12-07 night (not run)

- `wk-ab version r|a|b` (the board's script): the version line of a slot's root, the running one read directly, another
  mounted read-only for the read; `wk board flash --slot a|b`, a slot that holds the image's hash already left as it is,
  the running system's own refused (steps 1 and 2, committed b452f910).
- `run.image_of(inv, board, ws)`: the version line of the image a workspace built for the board (its image preset's
  `wk-built`, line two), or None; `run.on_image(inv, board, want, say)`: the board runs `want` already, or the slot
  holding it (`wk-ab version`) is booted once and waited for (down, then up, wk_boot_wait each), its version file read
  back, the hold written again (a boot empties /run); or why not (no slot holds it, naming the flash; did not reboot;
  did not come back, the next boot the rescue; came back running another). `wk board flash` now ends through it.
- A bench's run on a board reads each arm's image; before a leg whose arm's image is not the running one, `on_image`,
  then, since every boot is a new machine state, the leg once as a warm-up (`<leg> warm` in guards.json) and the waits
  between legs, then the leg. Arms of one image never boot; arms of two boot at every change of arm (the drawn pairs
  make that about one boot a round). A PGO collection on a board boots its workspace's image first.
- `guards.ahead` counts a workspace's flash tasks (`<ws>:flash:<board>`), so a bench queued `--after` the builds waits
  for its image's flash too (step 4).
Tests: tests/test_bench_board.py `TwoImages` (the boots at every change of arm, the warm-up readings, no boot for one
image, NOT RUN naming the flash where no slot holds the image), tests/test_pgo_board.py (the collection's boot),
tests/test_board_flash.py reworded. Not run: anything on a board; the cost of a boot per leg (the Pi 4 boots in about
40 s, the old tree measured; the warm-up doubles an image A/B's legs: the person may lower its rounds).

## K21b-23, step 5: a board's chain builds each arm's image and flashes it into its slot first: in code, 2026-12-07 night (not run)

`wk ab` for a board types, per arm, `wk build <ws> <the board's image preset> --detach` (nothing queued where the image's
record stands, K21c; kept where it already builds) and `wk board flash <board> <ws> --slot a|b --detach` (queued `--after`
the image build where the image is not built yet; nothing written where the slot holds it already), then the cross
builds and the benches as before: the benches wait for the flashes and the builds (`guards.ahead`). The report names
each arm's image line beside its commit ("image none" where the arm built none). Tests: test_ab.py's board chain (the
twelve tasks and their dependencies, the typed lines for two boards), test_board_flash.py (a flash typed before its
image's build is queued after it). Found: tests of a pueue world must queue tasks through wk (or the daemon), not the
World's own tasks seam, which is another queue.

## The layout revised, the rescue first: in code, 2026-12-08 early (not run)

For the Pi 3, whose one card is the old rescue on p1 and p2, the layout puts the rescue first on every medium: p1 boot-r,
p2 root-r, p3 boot-a, p4 extended, p5 root-a, p6 boot-b, p7 root-b, p8 wkdata (wic's own numbering: three primaries, the
fourth extended, the rest logical); the roots 6 GiB and wkdata 6 GiB (a 32 GB card holds it; the rootfs is about 2.5
GB). The firmware boots a logical partition by number as a primary (NOOBS's layout on every model; the first live boot of
slot b, partition 6, reads it). `wk-ab` maps slot a to 3 and 5, slot b to 6 and 7; the cmdlines name roots 2, 5, 7;
the filter sections name boot partitions 1, 3, 6; WRITE copies the image's 3 and 5 into the arm's pair. The image of
16:33 (boot partitions first) is superseded and not flashed. Tests updated (the script's partitions). Not run: the
image build with the revised wks, the firmware's boot of a logical partition.

## K21b-22, the first install from the rescue: in code, 2026-12-08 early (not run)

A board that does not answer under its own name and whose conf names a `rescue=` (a `remote` conf wk reaches as root:
machines/rpi4-rescue.conf, rpi3-rescue.conf, the old tree's rescues) is installed by `wk board flash <board> <ws>` from
that rescue: the image's size and its entries 3 and 4 read on the builder (`xz --robot -l`, the first MiB decompressed
to sfdisk), the rescue's root device read; where the rescue runs on the board's `medium=` (the Pi 3's one card) the
image is sent from its third partition on, at the image's own offsets, after a check that the rescue's partitions 1
and 2 end before them, else whole; the stream is `xz -dc | tail -c +N | ssh root@<rescue> dd of=<medium> bs=1M seek=N`
from the builder, nothing stored on the rescue; read back by sha256 of the builder's stream against the medium's bytes;
on the Pi 3 the MBR gains the image's entries 3 and 4 (`sfdisk -N`, the extended one's chain copied with the bytes) and
the table is re-read; wkdata (partition 8) mounted once on the rescue for `wk-wifi.conf` and `wk-tailnet` (`<board>
<key>`), from `<wk home>/secrets/board-wifi` and `board-tailnet` on the builder (two entries of the controller's
store, `wk key set`, which the credentials role is to deliver: next); `systemctl reboot 3` on the rescue (slot a, once);
the board waited for under its own name (wk_boot_wait), its version file read, the hold. The tailscale fragment's units
now read the two files from /data (wkdata) instead of a partition labelled boot, which the layout no longer has. Tests
(tests/test_board_flash.py, FirstInstall): the Pi 4's SSD whole, the Pi 3's card behind its rescue with the two entries,
a card too small, a read-back that differs, the files missing, a board that never comes up. Not run: everything on a
rescue (Q34: their host keys; root's login), the Pi 5 (Q33).
The credentials role (ansible/roles/credentials/tasks/main.yml) now delivers `board-wifi` and `board-tailnet` from the
controller's store to every Linux server's `<wk home>/secrets/` (0600, no_log), where `wk board flash` reads them;
the playbook's syntax check passes. For the person, once on alce: `wk key set board-wifi` (the network block as
`wpa_passphrase <ssid> <password>` prints it) and `wk key set board-tailnet` (a reusable auth key tagged as the servers
are, from the tailnet's admin console), then `wk machine setup moose`.

## K21b-24's reading: the `eeprom` row: in code, 2026-12-08 early (not run)

`wk doctor --on <board>` and every run's start read the EEPROM's `BOOT_ORDER`, `BOOT_WATCHDOG_TIMEOUT` and
`MAX_RESTARTS` from `vcgencmd bootloader_config` (a reading, never a void; "no EEPROM (bootcode.bin boots this model)"
on the Pi 3). The write of the Pi 5's order and the two boards' watchdog waits for Q36.

## K21b-25, the boards on the LAN, no tailnet: in code, 2026-12-08 (not run)

The person, 2026-12-07 evening: no tailnet for the boards, password ssh, host keys never saved, the fleet's one Wi-Fi;
the rescues' passwords are their defaults (empty: Yocto debug images), rpi5's is 1, and rpi5 has a USB SSD. So: `Ssh`
has a LAN form (`Ssh.of(conf)`: a board, or a remote with `lan=yes`): `root@<host>.local`, OpenSSH's askpass (`lib/wk/
core/askpass.sh`, `SSH_ASKPASS_REQUIRE=force`, the password from WK_SSH_PASSWORD), `StrictHostKeyChecking=no` with a
null known_hosts, the keep-alives and the shared connection as a server's; every ssh to a board goes through it (the
slot's deploy, the legs, rsync's `-e`, run-jsc-benchmarks' `--ssh-options`, the flash's stream), and the steps run with
its environment. The rescue confs are `lan=yes` (rpi5-rescue: host rpi5, password 1); the Pi 5's medium is `/dev/sda`.
The image: the tailscale fragment and recipe are deleted (extras `bench+ab`), avahi-daemon announces `<name>.local`,
wk-ab.bb's `wk-hostname.service` sets the name from wkdata's `hostname` and `wk-wifi.service` installs wkdata's
`wk-wifi.conf` once into /etc/wpa_supplicant (bound from wkdata), both written by the first install: the board's conf
name and the block `wpa_passphrase` makes on the builder from the store's `wifi-ssid` and `wifi-psk` (the
credentials role delivers them to every Linux server; the bench role installs libnss-mdns and wpasupplicant on the
builder). Tests: the ssh argv everywhere a board is reached, the first install's files (the plaintext psk line dropped).
Not run: `.local` resolution from moose, OpenSSH's askpass with an empty password against a Yocto sshd, the Pi 5's
system's sshd on the LAN. The two images building on moose (tasks 31, 32) carry the tailscale fragment and are
superseded; they are rebuilt after this deploys.
Also (Q35): a bench's legs on a board boot their arm's slot (A in a, B in b) whatever the two images' hashes, so an A/B
on a board is always of whole images and a boot at every change of arm; the one-image shortcut of K21b-23's step 3 is
gone (`run.on_image` takes the slot). The collection still boots the slot holding its image.

## The deploy of K21b-25 to moose, and the LAN probe, 2026-12-07 19:5x (live)

`wk machine setup moose` (ok=72 changed=2): wk at c80c7292; `wpa_passphrase` is on moose. From moose, `getent hosts`
answered nothing for `rpi4-rescue.local`, `rpi3-rescue.local` and `rpi5.local`: moose itself resolves no mDNS (no
avahi-daemon, no libnss-mdns, `hosts: files dns`), since the bench role installed its packages only where ruby or rsync
were missing; the role now asks for all five and keeps avahi running (committed with this). Whether the three rescues
answer mDNS at all is read after the next setup (Q37). The two images are building again without tailscale (tasks 32
and 33).

## The old rescues answer wk's LAN ssh over their tailnet names, 2026-12-07 20:0x (live, from moose)

After the resolver's setup (ok=74 changed=2: avahi active, `hosts: files mdns4_minimal [NOTFOUND=return] dns`), none of
`rpi4-rescue.local`, `rpi3-rescue.local`, `rpi5.local` answers mDNS (the old images announce nothing, though
rpi4-rescue has avahi-daemon installed), and `avahi-browse` sees no Pi; the three resolve by their tailnet names
(MagicDNS: 100.94.139.96, 100.64.97.115, 100.124.124.108). So a rescue's `host=` is taken verbatim (its tailnet name),
and a board's default stays `<name>.local`, which wk's image announces. With wk's LAN ssh form typed by hand from moose
(the askpass with an empty password, no host key saved), `root@rpi4-rescue` answered: `raspberrypi4-64`, "WebKit Dev@CI
(Yocto Poky Based Distro) [target rpi4-64bits-mesa] 5.0.18_1893387617f6812fb0fd908a04ee1c02 (scarthgap)", kernel
6.6.63-v8, the SD card mmcblk0 59.5 GB (p1 vfat `boot` 130M, p2 ext4 `root` 5G), the USB SSD sda 223.6 GB unused; xz,
dd, sfdisk, blockdev and avahi-daemon present; 3.8 GB; EEPROM `BOOT_ORDER=0xf41` (the SD first, then USB: the bench
medium needs `0xf14`, K21b-24, before its slots are the default boot). The Pi 5's LAN address is not known yet (Q37:
its tailnet port 22 is Tailscale SSH's, which refuses alce; the direct endpoint is not in moose's status).
Read the same way (2026-12-07 20:1x): rpi4-rescue is a Pi 4 Model B rev 1.5 with no rpi-eeprom tools (vcgencmd and mount
only), avahi active but announcing nothing wk resolves; rpi3-rescue a Pi 3 Model B Plus rev 1.4, its card p1 130M, p2
4.2 GB ending at sector 9054208 (4.3 GB, before the image's third partition at about 6.3 GB), then the old tree's
extended p3 with its bench pairs p5 to p8, which the first install replaces. The image gains `rpi-eeprom` on the Pi 4
and 5 (ab.conf) for K21b-24's write from a slot; whether `reboot "3"` from the SD rescue falls through to the USB
medium's partition 3 under `BOOT_ORDER=0xf41` is the first live install's own reading (if not, the EEPROM is written
first from slot r, booted by its own default once the order is the SSD's).

K21b-24 settled by the firmware's documentation (2026-12-07 night, read for wk): `BOOT_WATCHDOG_TIMEOUT` is the
bootloader's own watchdog, cancelled when the kernel starts and handed to `kernel_watchdog_timeout` seamlessly;
`MAX_RESTARTS` counts the RESTART boot mode (default -1, left); `ENABLE_SELF_UPDATE` (default 1) applies `pieeprom.upd`
and `.sig` found on the boot filesystem the bootloader booted from, USB or NVMe, while the ROM runs `recovery.bin` from an
SD card only; and PARTITION_WALK (default 1) makes `reboot "3"` from the SD rescue walk the card's own partitions, so the
boot order must be the medium's before any image on it boots. rpi-eeprom's tools at the recipe's pin (1bd0a105): the
sig is `sha256sum` and `ts: <epoch>` (SOURCE_DATE_EPOCH's where set, so wk-ab.bb unsets it: a self-update refuses a
config older than the EEPROM's), `rpi-eeprom-config --out --config` needs only python3, `--apply` and `--edit` need a
Pi. So the update is made at image build time and the first install copies it to the rescue's boot partition and
reboots plainly: the whole flow is in `wk board flash` (board_flash.py, `EEPROM`, `first`), with the Pi 4 up in slot r
then slot a in the fake world. The image carries no rpi-eeprom after all (the commit before this one added it; undone).
image-rpi4-64 of the old fragment ended on moose (task 32) while this was written; image-rpi3-32 runs; both the Pi 4's
and the Pi 5's images are rebuilt with the fragment once moose has it (the Pi 3's needs no rebuild: no EEPROM).

Q37 read from moose (2026-12-07 night): the old rescues at 192.168.1.41 (the Pi 4) and .37 (the Pi 3) answer wk's LAN
ssh as root with the empty password; `rpi5.local` resolves to the tailnet (MagicDNS, since no mDNS answers), and the
Pi 5's LAN address, 192.168.1.45, came from `tailscale ping rpi5` (its direct endpoint). It is Ubuntu 26.04 on the NVMe,
`jmichaud` with the password 1, root refused, sudo-rs 0.2.13 asking a password: `sudo -S -k -p ''` fed the line on stdin
hands the rest to the command intact (3,000,000 random bytes through it, the same sha256; -k so a cached credential
never leaves the line to the command), so `Ssh` gains `sudo=yes` (machine.py) and board_flash's STREAM sends
`Ssh.stdin` before the bytes. Its EEPROM: `BOOT_ORDER=0xf461`, no watchdog, bootloader 2025-12-08 (the image's update
is rpi-eeprom's latest at the pin, 2025-03-19 for the 2712, 2025-02-11 for the 2711: wk-ab.bb takes `latest`, since
`default` on the 2711 is also 2025-02-11 and on the 2712 2025-03-10). xz, dd, sfdisk, blockdev, mount, tar and python3
are on it. Not on it: any USB device (lsusb: the root hubs; lsblk: the NVMe), after two USB disconnects at 138 s of a
boot a day ago: the SSD the person named is off the bus, and the Pi 5's first install waits for a hand on it. On ante,
two `unittest -k test_board_flash` processes from earlier sessions had run for six hours (the hangs of the fake ssh
stub on an inherited stdin) and the night's selftest sat behind them at two seconds of CPU; killed, re-run.

image-rpi4-64 with bench+ab (moose task 32, ended 2026-12-07 19:02, version `rpi4-64bits-mesa d7e2ca652fceea85c1dc5bf73fa59e1c`)
read back from its .wic.xz's first GB: p1 start 8192 size 681574 vfat active, p2 696320 size 12582912 (6 GiB) ext4, p3
13279232 size 681574 vfat, p4 13967358 extended (its EBR past the first GB; the logicals are the wks's); the boot
partition is sized to its files, not whole MiB (the WRITE's sector copy is for it). Its boot files (the deploy dir
wic copies whole): autoboot.txt `[all] boot_partition=1`; cmdline-r/a/b.txt with root=/dev/sda2, sda5, sda7 and
panic=10; config.txt's `[boot_partition=1|3|6] cmdline=...`, then `[all] kernel_watchdog_timeout=60` and bench.conf's
lines. The rootfs: avahi-daemon, data.mount, var-wk.mount, wk-hostname.service, wk-wifi.service,
wpa_supplicant@wlan0.service, system.conf.d/wk-ab.conf; no tailscale; no EEPROM files yet (built before this
night's wk-ab.bb): it is rebuilt with them, as is image-rpi5-64, once moose has the fragment. image-rpi3-32 (task 33)
runs. moose has no mtools and no passwordless sudo: a partition's files are read from the deploy dir, the table from
the image.

image-rpi3-32 (moose task 33) failed at 19:26 in openjpeg's do_compile: its link took `recipe-sysroot-native/usr/lib/
libz.so` ("file not recognized"), CMakeCache's ZLIB_LIBRARY_RELEASE the native one with the include dir the target's.
Read afterwards: the target sysroot holds libz.so (zlib populated 19:20:40, the recipe sysroot prepared 19:26:16, the
configure the same second); the same `find_package(ZLIB)` under the recipe's own environment and toolchain file, and
the recipe's own run.do_configure into a scratch directory, both find the target's libz.so now. So the cache is a
moment's reading of a sysroot being extended, not a rule, and a retry would skip the stamped configure and fail the
same way: wk's image build now cleans the recipes whose tasks the last bitbake run failed (bitbake's console log's
`ERROR: Task (...) failed` lines; `bitbake -c clean`, the helper's own bitbake line) before the helper runs
(webkit/__init__.py CLEAN; tests). Task 36, queued with the old script, is the confirmation: it should fail at the same
link; the build after it, with the clean, is the reading of the fix. (Done on moose in reading it: openjpeg's
configure re-run in its own build directory, which changed no cached value.)

image-rpi4-64 rebuilt with the EEPROM files (moose task 34, ended 2026-12-07 19:59, version `rpi4-64bits-mesa
73c136fb2fd2816553c8ff285dba7793`, 12474 tasks of which 24 ran): the deploy's bootfiles carry wk-pieeprom.upd (524288
bytes, the 2711's size), wk-pieeprom.sig (the sha256 and `ts: 1796672946`, the build's minute), wk-recovery.bin (97752
bytes) and wk-eeprom.txt: the firmware's own `[all] BOOT_UART=0 WAKE_ON_GPIO=1 POWER_OFF_ON_HALT=0`, then wk's `[all]
BOOT_ORDER=0xf14 BOOT_WATCHDOG_TIMEOUT=60`. The rootfs has no rpi-eeprom. image-rpi5-64 (task 35) builds; the Pi 3's
task 36 (the old script) waits behind it.

image-rpi5-64 rebuilt with the EEPROM files (moose task 35, ended 2026-12-07 20:28, version `rpi5-64bits-mesa
9000d297a8c60b790afa8cf1f3cded91`, 41 of 12474 tasks ran): wk-pieeprom.upd 2097152 bytes (the 2712's size),
wk-pieeprom.sig with `ts: 1796674666`, wk-recovery.bin 102992 bytes, wk-eeprom.txt the firmware's `[all] BOOT_UART=1
NET_INSTALL_AT_POWER_ON=1` (the 2712 latest's own default, kept) then wk's `[all] BOOT_ORDER=0xf614
BOOT_WATCHDOG_TIMEOUT=60`; autoboot.txt and the three cmdlines beside them; no rpi-eeprom in the rootfs. The Pi 3's
task 36 (the old script) runs.

image-rpi3-32 built (moose task 36, the script before the clean step, ended 2026-12-07 22:10; 12456 tasks of which
1333 ran): openjpeg's do_prepare_recipe_sysroot and do_configure ran again at 20:32 under new task hashes (the
fragment's change reached them through their dependencies), the configure found the target's libz.so, and the compile
passed. So the stamped-configure retry the clean step guards against did not arise here; the step stays (bitbake skips
a stamped configure whose hash is unchanged, which is the plain retry). Its version `rpi3-32bits-mesa` per wk-built;
the same table as the Pi 4's (p1 8192/681574 vfat active, p2 6 GiB, p3 13279232, p4 extended); the boot files
autoboot.txt and cmdline-r/a/b.txt (root=/dev/mmcblk0p2, p5, p7), config.txt's slot filters, kernel_watchdog_timeout
and bench.conf's arm_freq=1200; no wk-eeprom files and no rpi-eeprom (no EEPROM on the Pi 3); data.mount,
wk-hostname.service and wk-wifi.service in the rootfs, no tailscale. Task 37, the Pi 3 with the clean step, is queued
after it: with no failure in the last console log it should clean nothing and rebuild nothing.
Task 37, the Pi 3 with the clean step (ended 2026-12-07 22:37, three minutes, version `rpi3-32bits-mesa
bbfb111fdbab544d67f99b2c6a052e1f`): the last console log named no failed task, so it cleaned nothing (no `==> cleans`
line) and the helper found everything built. The three images of the night are in img's build/ on moose, the Pi 4's
and the Pi 5's with their EEPROM updates: the next step is live, the Pi 4's first install from its SD rescue once the
Wi-Fi keys are on the controller (`wk key set wifi-ssid`, `wk key set wifi-psk`, then `wk machine setup moose`),
and the Pi 5's once its USB SSD is back on the bus.

The fleet's Wi-Fi was on the controller all along as `wifi-ssid` and `wifi-psk` (the old tree's names, key_set.py's
list, the Mac install's preflight; read 2026-12-07 night by `wk key ls` on alce): wk's new code had asked for a
`wifi-password` of its own invention. Renamed everywhere to `wifi-psk` (the passphrase: the Mac hands it to
networksetup as one, wpa_passphrase takes it); the credentials role delivers both to every Linux server, so the Pi 4's
first install needs no key typed, only moose's setup.

The Pi 4's first install, live, first try (moose task 38, 2026-12-07 night): the keys were on moose (the credentials
role), the rescue answered, and it ended before a byte was written, twice over. rpi4-rescue says its root is
`/dev/root` (Yocto's name in /proc/mounts), which wk had taken as "not the medium, so the whole image to /dev/sda"
(right by luck here; on the Pi 3 it would have sent the whole image over the card the rescue runs from): ROOT now
resolves /dev/root through the root's block number and /sys/dev/block, and the install refuses a root that names no
device. Then the stream: `exec: -o: not found`, STREAM's `shift` one too many, dropping the ssh word (the same slip
was in the stream since it was written; the fake world does not run scripts). Both with real-sh tests now (the stream,
the landing from an offset); the next try is the same command.

The Pi 4's first install, live, second try (moose task 39, 2026-12-08 00:1x): the SSD took the whole image (26839351296
bytes, read back the same sha256, about 25 minutes over the Wi-Fi with the rescue decompressing), the EEPROM update
went on the card's p1, the rescue rebooted, the EEPROM took (`BOOT_ORDER=0xf14`, `BOOT_WATCHDOG_TIMEOUT=60`, bootloader
2025/02/11), the SSD's partition 1 booted (slot r), the Wi-Fi from wkdata joined, and the board answers wk's LAN ssh
at 192.168.1.41 with the image's version line. The task failed its wait all the same: the board announces
raspberrypi4-64, not rpi4.local, since wk-hostname's hostnamectl timed out on hostname1, and behind that an ordering
cycle (wk-data.service with the default dependencies, after sysinit.target, wanted by local-fs.target through the
binds): systemd dropped local-fs.target, tmpfiles-setup, ldconfig and update-done from the boot and logind,
hostnamed, resolved, polkit and chronyd failed. Fixed in wk-ab.bb (wk-data.service without the default dependencies,
before local-fs.target; the hostname by hostname(1) into /etc/hostname). rpi4.conf names the address until the fixed
image boots, so `wk board flash rpi4 img` reaches slot r and writes slot a with it. The SD rescue (rpi4-rescue) no
longer boots: second in the order, it is the fallback behind the SSD now.

Then (00:4x) the Pi 4 left the LAN: no ping, no neighbour entry, its SD rescue offline. Ten minutes after a boot the
image's wk-watchdog timer reboots an unheld board every minute (the first install died before the hold), and a boot
of that image can lose its Wi-Fi: the ordering cycle is broken by dropping jobs, and the bind of /etc/wpa_supplicant
(where wk-wifi had put the network, deleting wkdata's copy) is among what a boot may not mount. So the board loops
with no network, and wk cannot reach it: **a hand is needed once: unplug the Pi 4's USB SSD, power-cycle it (the SD
rescue boots, on the tailnet), plug the SSD back in**; then `wk board flash rpi4 img` redoes the first install with
the fixed image. Fixed for that image: wk-wifi installs the network from wkdata at every boot and deletes nothing, no
bind of /etc/wpa_supplicant (wk-ab.bb). Also found by reading the board: wkdata (6 GiB) cannot hold the decompressed
image an arm's write made on it (8.5 GB of real bytes), so `wk board flash` now streams the image to the board and
LAND_SLOT lands the two partitions from the stream (the builder's TABLE, EBR and SUMS give their offsets and sha256s,
read back on the board); nothing is stored on the board; a real-sh test on a miniature image of the layout.
rpi4.conf's address line is gone (the next install is a first install, by name).

image-rpi4-64 rebuilt with the fixed units (moose task 42, 2026-12-08 01:5x, version `rpi4-64bits-mesa
094c82c3f5fd85ce428aa12c5b948718`): wk-data.service with `DefaultDependencies=no` and `Before=local-fs.target`,
wk-hostname by `cp /data/hostname /etc/hostname && hostname -F`, wk-wifi installing from wkdata, no
etc-wpa_supplicant.mount; the EEPROM files as before. It is what the Pi 4's next first install writes, once a hand has
let its SD rescue boot (the SSD unplugged for one power-cycle, then back): a watcher on moose's view of the tailnet
queues `wk board flash rpi4 img` when the rescue answers with the SSD on its bus.

A patch is applied where what it touches is read (the person, 2026-12-08: "It doesn't make sense to do yocto changes
in a mac build, or a regular linux build"; tolken's jspi-mac checkout showed patch 0002's Tools/yocto files
unstaged after a Mac build): `webkit.patches(preset)` leaves a patch of Tools/yocto alone out of every build but an
image's and a cross build's (those with a target), and the records, `same_patches` and `current` judge by the same
list; with no preset, every patch (the live check). Tests.

The Pi 5's first install, live (moose task 44, 2026-12-08 08:0x to 08:5x): from its NVMe Ubuntu as the person through
sudo (the stream after the password's line), the whole image to /dev/sda in about 30 minutes, read back the same,
the EEPROM update on the NVMe's partition 1, the plain reboot, the bootloader's self-update from NVMe took
(`BOOT_ORDER=0xf614`), the SSD's partition 1 booted and the board came up as rpi5.local with the fixed units. Then
`run.on_image` asked the running system `wk-ab version a` and the script said "the root is /dev/root" (the same
naming as the first install's ROOT met on the Pi 4): fixed in wk-ab.sh (the block number through /sys/dev/block,
with seams and tests), and a flash now boots the slot it just wrote and read back without asking (`known`). The
Pi 4, held in slot r since 08:23, writes its slot a next; the Pi 5 loops unheld until a boot of it is caught. Both
rescue slots keep the first images' wk-ab.sh (a rescue slot is never benchmarked; its rewrite is a later flash).

The Pi 4's slot a written, live (moose task 48, 2026-12-08 10:xx): from its held rescue slot, the image streamed and
landed into /dev/sda3 and /dev/sda5 and read back (the rebuilt image, 450d7713...; read on the board: slot a's root
has its version line). Then the boot: `wk-ab boot a` on the rescue slot's script runs `systemctl reboot "3"`, and
systemd 255 answers "Too many arguments." (the positional reboot argument is gone; `--reboot-argument=3` is taken, a
dry run says). So no board of wk's had ever rebooted into a slot: wk now issues the reboot itself,
`systemctl reboot --reboot-argument=<3|6>` (run.reboot_into), for an arm's boot and the Pi 3's first install, so the
running system's own script need not be current; wk-ab's boot verb takes the same form for a person. The Pi 4 stays
held in slot r with slot a whole; the Pi 5 (held in slot r) the same once its write runs.

The Pi 5 went dark between 09:17 (held in slot r, up 5 min, no failed units) and 10:45 (its write found nothing at
rpi5.local, then nothing at its address, the NVMe system offline too): no ping, no neighbour entry, no tailnet. Idle,
held, on the rebuilt image. The one suspect wk can name is its bus-powered USB SSD under the Pi 5's 600 mA USB
budget (the NVMe Ubuntu had `usb_max_current_enable=1`; the image had not): the image gains it for the Pi 5 (ab.conf).
A hand again for the board itself: power-cycle it (and the supply had better be the 5 A one); it boots the SSD's
rescue slot and `wk board flash rpi5 img` writes slot a once the image with the line is built.

`wk ab`, the person's three asks of 2026-12-08 (tolken: `wk ab gethostfunction ... <sha> <sha>` ended "names no commit
in gethostfunction-tolken-a": a branch's own commit, in no remote; "validate (~30s) then walk away"; "cleaning up
should also be easy"): a ref the mirror lacks is fetched into each arm's workspace from the workspace `wk ab` is
typed in (WK_WORKSPACE of a `wk enter` shell, or the directory under ws/), by path on the same machine, over wk's ssh
from another; every machine is read with `wk doctor` (a board from its builder) before anything is queued, and one
not ready ends it with the report and nothing queued; `wk ab <name> --rm` removes every arm workspace on every
machine after one question (its builds and its results under build/bench go with it). The results stay in the
workspaces until then; the chain runs under pueue with no one connected, `wk ab <name> --last` reads it.

image-rpi5-64 rebuilt with `usb_max_current_enable=1` in its config.txt (moose, 2026-12-08 11:2x, version
`rpi5-64bits-mesa bfa68d2efeb47578b49fe9298c754d29`): what `wk board flash rpi5 img` writes into slot a once the
board is back (a power-cycle, the person's) and held in slot r.

GitHub private repositories (2026-12-08, the person's paste: `wk new full-ui git@github.com:philips-internal/...
--on tolken` ended 403, "Write access to repository not granted": the store's token, scope public_repo, was never
granted that organization, and wk had rewritten the ssh address to HTTPS and cloned with the token). One rule now, the
person's ("avoid an explosion in cases"): an address is used as given, for the clone, every fetch and every push. An
ssh address goes with a key of the person's (the workstation's ssh agent forwarded by wk's line for `wk new`, `wk
enter` and `wk sync`, Command.person; or the server's own ~/.ssh), an HTTPS one with the session's login through the
helper; no insteadOf rewrites anywhere (env.sh, the git line), GitHub's published ssh host keys answered by
known_hosts.py (on git's own ssh line too), an agent's session started with no ssh agent socket and no login, and a
refused clone names what reaches the host: the key and where to register one, or `wk key set`/`wk key check`, what the
token reads and the ssh address to name instead. The check play clones wk's own repository by its HTTPS address (a
server has no key of the person's; its push, a dry run, goes with the token). A subagent began this and was stopped
by the person; its half was kept and finished here: the tests of the old rewriting (twenty) rewritten to the rule,
DESIGN.md's credentials and workspace passages. Live: `wk new full-ui git@github.com:philips-internal/... --on
tolken` from ante, whose agent holds the person's key, is the reading.

A slot write puts the fleet's Wi-Fi back on wkdata where it holds none (board_flash.py, WIFI): the Pi 4's first image
had deleted it once installed, and the rebuilt slot a came up with no network; the board, unheld, rebooted back to
its rescue slot, where it was caught and held again at 10:57 (wkdata: no wk-wifi.conf). `wk board flash rpi4 img`
now restores the network, rewrites slot a (the rescue slot's old script cannot say what it holds) and boots it.

The one ssh key (the person, 2026-12-08: "wk should just forward a key that works for all repos instead, and that key
remains hidden on ante"): no key is made on any machine for git; the workstation's ssh agent holds it and wk's line
forwards it for a person's `wk new`, `wk enter` and `wk sync` on a server. The messages and the design say so alone (no
"or the server's own"), and the workstation's `wk doctor` gains a row per git host, "ssh key: <host>", read by
`ssh -T git@<host>` with wk's host-key resolver: ok where the host greets a key the agent holds, MISSING with where to
register one (`ssh-add -L` prints them) where it refuses, unknown where it did not answer. Read on ante: the agent holds
`wk ante` (ED25519), which GitHub refuses today, as it refuses tolken's own `wk tolken`: registering ante's at
https://github.com/settings/ssh/new, and authorizing it for the organization, is the person's one step.

The one ssh key, where it lives (the person, 2026-12-08: "stored on alce and forwarded everywhere, plus copied to ante
as a backup"; "The key never gets sent to an agent!"): a store entry `ssh-key`, made by `wk key set ssh-key --new`
(ssh-keygen, ed25519, no passphrase), probed by `wk key check` against each git host (`ssh -i` with it; a host that
refuses it has its public half printed to register, GitHub's with the organization's SSO), delivered by the
credentials role to a workstation's and the controller's ~/.ssh/wk_git_ed25519 (and no server's), loaded into a
person's ssh agent by env.sh (never under WK_AGENT), forwarded by wk's line for a person's `wk new`, `wk enter` and
`wk sync` and never from an agent's session (dispatch). The workstation's doctor row stays as the reading of the agent.

Revised the same day on the person's words ("No, the key needs to reach servers! Humans should get the key, agents
should not get the key. the key should be securely stored on the controller, and a second copy on ante as backup"):
no agent forwarding at all (the `-A` line, Command.person and the workstation's doctor rows are gone with their
tests); the store's `ssh-key` travels to a person's session as WK_SSH_KEY, a login like the tokens, asked of the
controller by `wk enter`, `wk new` and `wk sync` and never by an agent's session (human.names() unsets it with the
rest); the entered shell (drivers.ENTER) and every git line of wk's (human.KEYED) run under an ssh agent of their own
that holds it, started for the shell or the one git process and gone with it, the variable unset before the command
runs. `wk key check` has the `ssh-key` row (the probe against each host, the public half to register); `wk key set
ssh-key --new` makes it; the credentials role copies it to a workstation's and the controller's ~/.ssh as the backup
(env.sh loads that copy into a person's shell's agent) and to no server. The "not stored" line of `wk key check`,
deployed an hour, is gone.

The Pi 4 runs its bench image in slot a, held (moose task 52, 2026-12-08 13:xx): from the held rescue slot, `wk board
flash rpi4 img` put the fleet's Wi-Fi back on wkdata (it held none), landed the rebuilt image's two partitions into
/dev/sda3 and /dev/sda5 from the stream and read them back, rebooted once with `--reboot-argument=3`, and the board
answered as rpi4.local in slot a with the image's version line (450d7713...), the hold written. The first board of
the fleet on the layout end to end: image build, first install, EEPROM, slot write, one-shot boot, verification.

Tolken's setup ended twice at its last step, `wk gc --yes`, with "the controller, alce, did not answer (`tailscale ip
-4 alce` said [Errno 2] No such file or directory: 'tailscale')": under ansible's ssh a Mac's PATH has no `tailscale`,
only the app's own binary. Every `tailscale` wk runs (the API client and server, the doctor's row) now goes through
machine.tailscale(), an sh line that takes the CLI from the PATH, /usr/bin, /usr/local/bin, /opt/homebrew/bin or the
app bundle on whatever machine runs it, and says so when none is there; the fake world sees the words through it, so
the tests' scripts stay as they were; the doctor's "did not answer" names the words.

The Pi 5's slot write, 2026-12-08 16:04 (moose, task 53, `wk board flash rpi5 img` queued after moose's setup): "rpi5
runs slot r, rpi5-64bits-mesa 79af96547ecde261ddc0d2a726ec133b; slot a holds no image; the image goes there", then
nothing for the write's ten minutes and "slot a of rpi5 was not written: `the write` did not answer", exit 1. The
board is gone from the LAN (moose: no ping at rpi5 or 192.168.1.45, the neighbour entry INCOMPLETE; the NVMe system
too). Held idle in slot r it had answered for a day; it died within the first minute of a stream written to its
bus-powered USB SSD, under slot r's image, the first one, which has no `usb_max_current_enable=1` (the rebuilt image
bfa68d2e has it, and was what the write carried). So the slot write is where the budget bites, and no slot write can
run under the first image. The way through is the process already there, run once more with the image that has the
line: with the SSD unplugged, power-cycle the board (its order 0xf614 then boots the NVMe rescue); plug the SSD in;
`wk board flash rpi5 img` finds rpi5 not answering and its rescue, and does the first install again (LAND writes the
whole medium, the rescue slot with the line). Then its slot writes run under an image that allows the SSD its
current. Nothing was done by hand; the board waits for the person's hand.

`wk samply` with MiniBrowser (the person, 2026-12-08: "It should work with minibrowser too"; live on tolken and moose,
2026-12-08 17:3x to 18:1x). No workspace held a whole port, so `wk build jspi-mac mac-release` (tolken, done) and
`wk build k20 wpe-release` (moose, 26 jobs, 46 min) first.
- **A Mac** no longer refuses the whole port. samply is handed a process's task port by a library it has dyld insert,
  which macOS strips from a system program's environment, so not run-minibrowser (the system's perl) but the app's
  own binary, `<build>/Release/Release/MiniBrowser.app/Contents/MacOS/MiniBrowser`, started by samply with what
  webkitdirs.pm's setupMacWebKitEnvironment would have set outside it (DYLD_FRAMEWORK_PATH, DYLD_LIBRARY_PATH, each
  with the `__XPC_` copy XPC strips the prefix from for the app's services, WEBKIT_UNSET_DYLD_FRAMEWORK_PATH=YES) and
  none of the preset's build flags (webkit.record_argv, mac_app_env). samply sets its own two variables with `__XPC_`
  copies as well (src/mac/process_launcher.rs, read), so the web processes register with it.
  `wk samply jspi-mac --preset mac-release -- https://example.org` on a pseudo-terminal from ante, ctrl-C after 60 s:
  "Stopping profile.", served at http://100.117.239.37:3000 with the profiler's URL, a second ctrl-C ended it, nothing
  left. Without a terminal (`</dev/null`, MiniBrowser ended by SIGINT after 25 s): "All tasks terminated.", the two
  paths, exit 0, nothing left. **The profile holds com.apple.WebKit.GPU, .Networking and both .WebContent processes
  (48 threads, about 2200 samples in 60 s at 1 ms) and not MiniBrowser's own process:** dyld prints samply's library
  loaded into it, and its registration never arrives (samply's sampler.rs, read: the first task to register is the
  root; a profile with none when the launched program ends is "Could not obtain the root task"). Why the UI process
  never registers was not found; the page's work is in the web processes, which are there. Started by hand outside
  wk (the same env line, no tty, MiniBrowser ended after 15 s) samply twice got no registration at all and failed
  that way; through wk it worked with and without a terminal. Not chased further.
- **Linux (moose, WPE):** `wk samply k20 --preset wpe-release -- -- --headless https://example.org </dev/null`,
  MiniBrowser ended by SIGINT after 40 s: the profile holds MiniBrowser, WPENetworkProcess and WPEWebProcess (8689
  samples), the two paths printed, exit 0, nothing left. samply printed "Now we have two modules at the same start
  address ... This can't be good." many times and "Lost 45 events" (the container's image: noted, harmless to the
  profile). The second `--` is run-minibrowser's own: what follows it reaches MiniBrowser (`--headless` is WPE's).
- The tests: the Mac refusal's test became the app's line (test_samply), the real-process test as before. DESIGN.md
  and the command's docstring say what the profile holds on a Mac.

The boards, 2026-12-08 evening (the person: "pi 5 is power cycled, go. What is the status of pi 4 and pi 3?").
- **Pi 4:** held in slot a on 450d7713, every doctor row ok (EEPROM BOOT_ORDER=0xf14 BOOT_WATCHDOG_TIMEOUT=60).
- **Pi 5, back on the SSD's slot r** (the SSD was plugged at the power-cycle, so the NVMe rescue never booted): a slot
  write under that image would die as the morning's did. So the budget moves into the EEPROM, which every slot's image
  is under: wk-ab.bb gives the Pi 5's config `PSU_MAX_CURRENT=5000` (the bootloader skips USB-PD and takes the supply
  for 5 A, 1.6 A to the ports: Raspberry Pi's USB-PD white paper; the config.txt line stays too). And a flash brings an
  installed board's EEPROM to the image's before it writes a slot (board_flash.eeprom): the image's build now copies
  wk-ab.bb's wk-eeprom.txt and the update beside the image (webkit.IMAGE, from the deploy's bootfiles/); where the
  board's `vcgencmd bootloader_config` lacks a line of the config's last [all] block, the three files go as one tar
  (STREAM_EEPROM) onto the medium's first partition, the default boot's (STAGE_EEPROM, the medium read from the
  running root as ROOT reads a rescue's), a plain `systemctl reboot` writes the EEPROM and lands in slot r, the config
  is read again and must have the lines; an image without the config (the Pi 3's, or one built before) stages nothing.
  Tests: the stage, the plain boot, the write and the slot's boot in that order; nothing where the board has the lines;
  an update that did not take ends the flash with nothing written. image-rpi5-64 rebuilt (845e6e2a, wk-eeprom.txt
  beside it with the line). First live run: the step engaged ("rpi5's EEPROM has PSU_MAX_CURRENT=nothing ... goes on
  /dev/sda1"), and tar on the FAT partition failed, "Cannot change ownership to uid 1000": the tar is now made with
  root's ownership and one mode and extracted with neither (GNU tar 1.35 on the image), and the stage script unmounts
  whatever way it ends (the failed run had left /dev/sda1 mounted at /run/wk-eeprom; unmounted by hand once, which the
  script now does itself). Second run after this commit.
- **Pi 3, its first install at last** (`wk board flash rpi3 img`, moose task 55: the rescue rpi3-rescue, a Yocto system
  of the old tools on the SD itself, util-linux 2.39.3): the image's partitions 3 to 8 written behind the rescue and
  read back (20040384512 bytes from 6798966784, sha256 985ddecc, about 30 min), then "the partition entries 3 and 4
  were not written: Re-reading the partition table failed: Device or resource busy ... blockdev: ioctl error on
  BLKRRPART": a medium the rescue runs from takes no whole re-read. And the table read afterwards had the image's
  start and size for 3 and 4 with the old types (5, an extended with the old tools' logicals 5 to 8, and 83): `sfdisk
  -N 3` left an extended partition's type. ENTRIES now deletes what the medium held as 3 and 4 first, writes the two,
  and tells the kernel with `partx -u` (BLKPG per partition, which a busy medium takes); the sequence proven on a 64 GB
  file on moose with the old table. A hand-run of the step on the rescue for its full output was refused by the
  session's classifier; the task's next run is the reading. The first install writes the 20 GB again (one mechanism).
- The Pi 5's chain and the Pi 3's rerun follow this commit's deploy to moose.

**The Pi 5's writes died of its own watchdog, not its supply** (21:2x). The second run after the deploy: the EEPROM
step worked end to end ("rpi5's EEPROM has PSU_MAX_CURRENT=nothing ... goes on /dev/sda1", the plain boot, "rpi5's
EEPROM is written: BOOT_ORDER=0xf614 BOOT_WATCHDOG_TIMEOUT=60 PSU_MAX_CURRENT=5000", `vcgencmd` agreeing), then the
stream to slot a ended "the write did not answer" again, and the board answered a minute later, up 1 min, throttled
0x0. Its journal is on wkdata (persistent), and the previous boot's end is an orderly shutdown at 604 s: "Starting wk:
reboot unless a task holds /run/wk-keep-running", wk-watchdog.timer. The boots before it, since the person's
power-cycle, each lasted ten minutes too: a power-cycle holds nothing, the EEPROM's plain boot empties /run, and a
flash never held the board before its stream of twenty minutes (a bench task holds it first, run.hold). So the
morning's write at 16:04 died the same way, under a board that had rebooted itself every ten minutes all afternoon.
The flash now holds the board (run.hold) after the EEPROM step and before the stream, says so, and the fake board's
boots empty its hold as a real one's do (the two tests that read the hold after a failed boot pass as before). The
supply suspicion of the morning stands unproven: the board that went dark at 09:17 to 10:45 was held and idle;
PSU_MAX_CURRENT=5000 stays (its SSD has it under every slot now), and the line in config.txt too.

**Held, the Pi 5 still died under the stream** (task 60, 21:4x: "rpi5 held (/run/wk-keep-running) through the write",
the EEPROM step quiet since the config matched, then "the write did not answer" at 21:49). This time no watchdog: the
board is off the LAN, no ping for four minutes after, as on the morning's two occasions (held and idle 09:17 to 10:45;
the write at 16:04). Three hard deaths in a day, two under a stream to the USB SSD and one idle, each ended by the
person's power-cycle: the supply or its USB-C seating is the one suspect left; PSU_MAX_CURRENT=5000 did not change it.
Nothing more runs on the Pi 5 until a hand brings it back; its previous boot's journal end (on wkdata) then says
whether it died abruptly (power) or with a kernel's word (USB reset under load). The chain itself is proven as far as
the board lets it: the EEPROM step and the hold ran as designed. Not tried, a capped stream rate (a knob for a marginal
supply; the person's call).

**The Pi 3's second first install (task 59)** wrote the 20 GB again, and the entries step passed, then "the image's
EEPROM update was not read from /dev/mmcblk0p3: special device does not exist". Read on the rescue: the table on the
SD had the image's starts and sizes for 3 and 4 with type 83 for both, and the kernel's view was the old one still (no
3, no 4, the old logicals 5 to 8). Two faults, both wk's:
- TABLE's awk took the type from the token after `type=`, but sfdisk's dump pads `start=` and `size=` with spaces and
  prints `type=c` as one token: so no type was ever read, and sfdisk gave the entries its default, 83. Only the Pi 3's
  path uses ENTRIES (a rescue on the medium itself; the Pi 4 and 5 were written whole, MBR included, so their tables
  are the image's). TABLE now reads the token itself.
- `partx -u` beside stale logicals of the old extended 3 adds nothing right. Proven on the rescue with a loop device
  over a scratch file whose kernel view was an old table (extended 3, logicals 5 and 6) and whose disk held the new
  (3 primary, 4 extended, 5, 6): `-u` kept 3 at size 1, added no 4 or 5 and resized 6 wrong; `partx -d --nr 3:` then
  `partx -a --nr 3:` left the kernel with the new 3, 4, 5 and 6 at their sizes. ENTRIES does that now, the rescue's
  own 1 and 2 untouched; a delete with nothing to delete exits 0, and its status is ignored anyway.
  Also seen there: sfdisk's `--delete 3 4` with no 4 deletes nothing (exit 1); on the real SD the old 3's logicals
  were already overwritten by the image's bytes, so `-N 3` could replace it, which is the case that matters.
The third run follows the deploy; it writes the 20 GB once more.

**The Pi 3's third run (task 61):** the entries right at last (3 type c, 4 type f, the kernel with 3 and 4), then "the
first boot's files were not put on /dev/mmcblk0p8: special device does not exist": the kernel and `partx --show` list
no logicals. Read on the rescue: the SD's sector 13967358, the extended partition's first EBR, is zeros and the
signature; the image's own holds the two entries (a logical of type 83 and the chain). sfdisk writes an empty EBR at
the start of the extended partition it creates, and the entries step ran after the bytes had landed, so it wiped the
image's chain (the two earlier runs had type 83 there, no extended, nothing wiped; the EBR zeros were this run's). The
step is now two: the entries before the stream (ENTRIES, the stream lays the image's EBR over sfdisk's) and the
kernel's view after the read-back (KERNEL: `partx -d --nr 3:`, `partx -a --nr 3:`). The test of the Pi 3's path
asserts the order against the stream. Fourth run after the deploy, the 20 GB once more.

**The Pi 5 never died tonight: its Wi-Fi did** (23:0x). Back on the LAN at 22:59 with `up 1:24`: its boot began at
21:35:08 (after the last watchdog reboot) and ran through the write of 21:4x and the four minutes it answered no ping.
Its journal: the stream's ssh opened at 21:46:36, and at 21:48:42 wpa_supplicant said "CTRL-EVENT-DISCONNECTED
reason=0 locally_generated=1", carrier lost, addresses withdrawn; later it joined again. `iw dev wlan0 link`: the AP's
2.4 GHz radio, channel 6, 13 Mbit/s each way, -63 dBm; a scan from the board: the same AP's 5 GHz radio at 5580 MHz,
-49 dBm. wpa_supplicant 2.10 picked by signal and took 2.4 GHz, and a USB 3 SSD's stream is what takes a 2.4 GHz link
down. So three readings of the day change: the morning's "dark" board (held, idle) and both of the afternoon's writes
were the link, not the supply; the watchdog reboots were real but separate (fixed earlier tonight).
The fix is in the fleet's block (board_flash.network): wpa_passphrase's network twice, first at priority 2 with
`freq_list` of the 5 GHz channels (FIVE_GHZ), then at priority 1 on any band (a Pi 3 B hears no 5 GHz). A flash gives
a board the fleet's block whenever its own differs (none, or the old one-block form) and boots it once, plainly, so
the stream goes over the new link (plain_boot, which the EEPROM step uses too); the first install writes the new
block as before (FILES). Tests: the block's shape, a board with none or with the old block gets it and boots once
before the write, held again after. PSU_MAX_CURRENT=5000 stays in the EEPROM (harmless, and the config.txt line is
there): the supply was never shown at fault. The Pi 5's next flash writes the block, boots, and streams over 5 GHz.

**Fourth round, 2026-12-09 00:xx.** The Pi 5's flash (task 62) wrote the two-block Wi-Fi and asked the plain boot:
"rpi5 still answers after 300 s: it did not reboot", exit 1. The board's journal: the reboot was taken at 23:23:55
(wk-data.service stopped) and systemd-logind said "The system will reboot now!" at 23:33:53, ten minutes of unit stops
under a failing link (timesyncd timing out, the user manager stopped at 23:29). A plain boot is now `systemctl reboot
--force`, and ends the flash where the command itself fails. After that boot the board held the two blocks and
wpa_supplicant tried the 5 GHz radio first: "Trying to associate with ...:9e (freq=5580 MHz)", "CTRL-EVENT-ASSOC-REJECT
status_code=16" twice, the BSS ignored for 10 s, then 2.4 GHz joined (the fallback block, as designed): the AP's
5 GHz radio sits on channel 116 (5580 MHz), a DFS channel, under regulatory domain ES (DFS-ETSI, from the AP's
country IE), and the board's association there times out. So the 5 GHz preference holds but gives nothing here
until the AP's 5 GHz radio is on a non-DFS channel (36 to 48, 5180 to 5240 MHz), or the board is on Ethernet (the Pi 5
has the port). The 2.4 GHz link measured 6.5 Mbit/s receive, 19.5 send, at -66 dBm: a stream of 2.2 GB over it is
hopeless even without the drops. Unheld after the failed task, the board rebooted itself every ten minutes again.
The Pi 3's fourth run (task 63): the entries before the bytes, the kernel told, wkdata given the files, slot a booted
once, "rpi3 did not answer within 300 s of its first boot". Neither rpi3.local nor its rescue answers twenty minutes
later: with no EEPROM the Pi 3 has no boot watchdog, and the image's own watchdog runs only once the image is up, so a
slot a that did not boot stays where it is. A hand: power-cycle the Pi 3; the SD's default boot is its rescue, which
then answers, and slot a's journal, if it booted at all, is on wkdata. The Pi 3's model and band were not read.

**The Pi 3 booted its image and joined 5 GHz; its name was the fault** (00:3x, read from its rescue, which the image's
watchdog brought back ten minutes after the one-shot boot). wkdata's journal of slot a's boot (its clock at the
image's 2025-05-29, no RTC and no NTP yet): a Raspberry Pi 3 Model B Plus; wpa_supplicant took the fleet's new block,
"Trying to associate with ...:9e (freq=5580 MHz)", "Associated", CONNECTED, dhcpcd offered 192.168.1.37: the 3 B+
joins the AP's DFS channel the Pi 5 is rejected on. But "Hostname set to <raspberrypi3>" and "Failed to start
Hostname Service" ("Failed to spawn 'start' task: Not a directory"): the image was built 2026-12-07 22:10, before the
wk-hostname and wk-wifi fixes of 2026-12-08 (the old bind of /etc/wpa_supplicant to wkdata, wk-wifi.conf consumed, the
hostname unit broken), so the board answered as raspberrypi3.local and the flash waited for rpi3 in vain. The image
is rebuilt (moose task 64) and the Pi 3's first install runs again after it; the Pi 5 is flashed once more with the
forced boot deployed, over its 2.4 GHz link, for the record.

**The Pi 3 is on its bench image** (01:3x): image-rpi3-32 rebuilt on moose (task 64, version `rpi3-32bits-mesa
5b500012b1a085dc97ee464dc17c673a`), then `wk board flash rpi3 img` (task 66) end to end: the entries before the
bytes, 20040384512 bytes written behind the rescue and read back (bf6dcb52), the kernel told, wkdata given the fleet's
block and the hostname, "slot a booted once from rpi3-rescue", and "rpi3 runs its bench image, 5b500012, slot a; held
(/run/wk-keep-running); its rescue rpi3-rescue is the next boot after it". Five runs of the Pi 3's first install
found four faults of wk's (the type token, the kernel's view, the EBR under sfdisk's, the old image's hostname),
each fixed in the process and in the tests. (`wk status img --wait` for the build exited 1 while the build itself
ended well: a failed flash task of the workspace's was in its view; not chased.)
**The Pi 5, once more over 2.4 GHz** (task 65, the forced boot deployed, the EEPROM and the block matching, held):
"the write did not answer" again. Its link is the person's to change (the AP's 5 GHz radio off DFS, or Ethernet);
nothing in wk's flash is left to fix for it.

**The Pi 5 joins the AP's 5 GHz radio with country=ES** (2026-12-09 15:0x). The fleet's block now begins with
`country=ES` (wk_wifi_country; the person: "Make sure the region in the pi is set to Spain, not Canada"; nothing in wk
or on the boards had named Canada, the images started in the world domain). The flash (moose task 73) wrote it on
wkdata and booted the board once, forced; the board's journal of that boot: "CTRL-EVENT-REGDOM-CHANGE init=USER
type=COUNTRY alpha2=ES", then "Trying to associate with ...:9e (freq=5580 MHz)", "Associated", CONNECTED, at the first
try: the DFS channel's rejection (status 16) was the world domain's. But the flash ended "rpi5 still answers after
300 s: it did not reboot" while the board ran its new boot: the forced reboot was down and up in under 30 s (kernel at
15:00:27, moose's ssh accepted at 15:00:50), between two polls. A reboot is now seen by the kernel's boot id
(/proc/sys/kernel/random/boot_id; run.rebooted, within twice wk_boot_wait), for the flash's plain boot and the bench's
slot boot alike, not by the board going silent; the fake machine counts a boot each time it comes up. Test: a reboot of
4 s inside one poll. The Pi 5's flash runs again after the deploy, over 5 GHz.
`wk status <ws> --wait` now exits with how the tasks it waited on ended, not with the workspace's latest-added task's
(the build that ended well under a later flash of the workspace that had failed; open item 5 of the handoff).

**The Pi 5's name was taken by its own avahi** (15:3x). The next flash (task 79) began during the board's ten-minute
self-reboot (unheld: boots at 15:00, 15:10, 15:21, 15:31) and took it for absent ("its first install, from its rescue";
none is up). The one after it (task 80) found the board up and on 5 GHz, but `rpi5.local` resolved nowhere: in that
boot DHCP was slow, dhcpcd took a link-local 169.254 address, the lease came at 15:31:40 while avahi was probing, and
avahi said "Host name conflict, retrying with rpi5-2", then rpi5-3.local. An mDNS query on the LAN found nobody else
answering rpi5.local: the conflict was the board's own address flip. The six boots before had no conflict. The image's
dhcpcd now runs with --noipv4ll (a drop-in of wk-ab.bb, beside avahi's); image-rpi5-64 is rebuilt with it before the
next flash. The first fault (a flash typed in a board's own reboot window) is not chased: the board's next answer
decides, and a board held is never in that window.

**The Pi 5's write over 2.4 GHz, once more, with the country line** (task 82, 16:2x to 16:57). The image rebuilt with
dhcpcd's --noipv4ll (image-rpi5-64 7b0cbcf5; `wk status img --wait` on moose exited 0 for it with the failed flash of
the workspace in view: the --wait fix, live). The flash held the board and streamed; but the boot it streamed into
(16:22:46, the board's own ten-minute reboot at 16:22:30, the hold written into the new boot) was rejected twice on
5 GHz (status 16) and joined 2.4 GHz. The bands since the country line, by boot: seven of nine joined 5580 MHz at the
first try, two fell to 2.4 GHz after two rejects and stayed there (before it, one boot joined 5 GHz after five
rejects). The stream lasted 28 min this time (342 MB compressed in its first 5 min, about 1.1 MB/s), wrote slot a's
boot partition (/dev/sda3, read back), and died in the root: moose's ssh timed out at 16:56:45, the board's sshd at
16:57:04, and at 16:57:49 the AP deauthenticated it ("CTRL-EVENT-DISCONNECTED reason=6", not locally generated); then
both radios rejected its association (status 16) for five minutes, and it joined 2.4 GHz again at 17:02:33, held,
same boot. Nothing in wk's flash is left for this link: the remedies are the person's, Ethernet to the Pi 5, the SSD on
a USB 2 port or a cable that keeps it away from the board's antenna (a USB 3 stream's noise at 2.4 GHz is a known
Raspberry Pi fault; USB 2 is still faster than this link), or the AP's 5 GHz radio on a non-DFS channel (36 to 48).
The Pi 5 is not flashed again until one of them is done.

**Why a Mac profile lacks MiniBrowser's own process: the App Sandbox** (tolken, 2026-12-09 17:2x). samply's preload
library (samply-mac-preload 0.13.1, read) registers from a dyld constructor: it reads SAMPLY_BOOTSTRAP_SERVER_NAME,
`bootstrap_look_up`s that name and sends its task port; every failure on the way returns silently. MiniBrowser.app is
signed with com.apple.security.app-sandbox (upstream's MiniBrowser.entitlements, chosen unconditionally by
MiniBrowser.xcconfig unless USE_INTERNAL_SDK), and a sandboxed app may not look up an arbitrary Mach service, so its
registration never leaves it; the web processes enter their own sandbox only after their initialisers, and register.
Proven: the same samply line over jspi-mac's Release MiniBrowser recorded GPU, Networking and WebContent only; a copy
of the app re-signed ad hoc with the same entitlements less app-sandbox, run the same way, recorded MiniBrowser too.
(The copy was a scratch directory on tolken, deleted; the build was not touched.) Not fixed: the ways are a wk patch of
MiniBrowser's entitlements (every Mac build's MiniBrowser unsandboxed), or a re-signed copy for `wk samply` alone; the
person chooses.

**`wk samply` records a Mac's MiniBrowser itself** (tolken, 2026-12-09 evening; the person: "Do a dyld interpose to
disable the sandbox maybe?", after asking whether WebKit's environment variable for it works: it does not on a Mac,
WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS is read by the GTK and WPE ports alone, and a run with it and its `__XPC_` copy
recorded the web processes only). The samply role builds two small programs on a Mac beside the pinned samply
(ansible/roles/samply/files): libunsandbox.dylib interposes `__mac_syscall` and skips the "Sandbox" policy's call 0,
the sandbox's entry from libsystem_secinit, which runs before any inserted constructor (its other calls pass through:
skipping all of them was tried first); unsandbox-exec runs the app with that library ahead of samply's in
DYLD_INSERT_LIBRARIES, which samply sets over any value given, and the XPC copy untouched, so the web processes keep
their sandboxes. It spawns the app and waits rather than exec'ing it: as an exec, samply's root (the first registered
task, unsandbox-exec) ended before the app registered, samply waited half a second with no live task and ended the
profile (the first live run through wk recorded `unsandbox-exec` alone). It ignores SIGINT as system(3) does, passes
SIGTERM and SIGHUP on, and exits as the app did (130 after a SIGINT; before it, `wk samply` exited 0 for the same end).
Live through `wk samply jspi-mac --preset mac-release -- https://example.org </dev/null`, MiniBrowser ended by SIGINT
after 45 s, twice: MiniBrowser 1654 and 1638 samples, GPU, Networking and WebContent beside it, unsandbox-exec 3,
nothing left running. Measured on the way (scratch copies, deleted): the sandboxed app's samply library never
registered (the wrapper with an empty library, three runs); unsandboxed, it did in every run. Not fixed: sampled at
samply's default 1000 Hz, the app's own start is sometimes slow, its main thread loading its window under the
sampler's suspensions (`sample` showed it busy in nib loading and objc's lock at 12 s): the first WebContent came
after 0.6 to 0.9 s in nine runs of ten and after 46.6 s in one (and two of eight 40 s runs had none); at 250 Hz, twelve
of twelve within 1.1 s. Not enough runs to call the rate the cause; the rate is samply's default, unchanged.

**The slow starts under samply: samply's 512-byte path read** (tolken, 2026-12-09 night; the person: "We should figure
out the slow starts now"). Caught live: samply at 100% CPU, MiniBrowser at 0.3%, samply's sampler thread three
quarters in `DyldInfoManager::check_for_changes` and `get_dyld_image_info` (1140 images loaded). samply 0.13.1's code
(proc_maps.rs, identical on main): each sample compares dyld's infoArrayChangeTimestamp with the one saved; on a change
it suspends the task and re-reads every image (its entry, a fixed 512-byte read of its path, its header), and saves
the timestamp only when every read succeeded; an error is dropped by the caller (`if let Ok(...)`), so one image that
cannot be read makes every later sample a full re-read under suspension, and the app barely runs. A probe library
inside the app doing samply's reads every 20 ms (scratch, deleted) found it at once in a slow start: "the 512-byte path
read at 0x10488ff82 failed (1): /System/Library/PrivateFrameworks/InAppMessages.framework/...", the path 126 bytes
before the end of its region; in the fast start before it, no read failed. So the slow start is a samply bug, made
likely by where dyld happens to put a path, not the rate (20 runs each: 1 slow at 1000 Hz, 2 at 500, 0 at 250) and
not the interposer as such (the sandboxed app was never sampled, so it never met it). Not fixed: samply would read
the path up to its region's end (or skip an unreadable image instead of failing the list); wk could also work around
it in libunsandbox (map a page after a region that ends within 512 bytes of an image path). The person chooses.
Building samply from source on tolken was refused by the session's permission check (a Rust toolchain installed in a
scratch directory), so the fix was not tried in samply itself.

## The defects of the two A/B sessions, fixed in code, 2026-12-17 (live: the push and `wk doctor` on ante, `wk status` on moose; the rest not run)

The person (2026-12-16): "pushing is completely broken everywhere for github. Fix that first, then make a plan to
handle all of the reported defects (make sure they are real and reasonable, since the agents tend to state solutions
rather than problems)"; then (2026-12-17) "Looks good, do it. Make sure the benchmarking doesn't stray too far from
upstream methodology (ballast, for example; maintaining the environment stable and perturbing it to measure all cases
encountered in the real world is good, training the allocator beforehand is cheating)". Every item of TOOLING-ISSUES.md
(the Pi 5 session, 2026-12-15 to 16) and extra-tooling-issues.md (the Mac session, 2026-12-10 to 11) was read against the
code first; the commits of 2026-12-17 name each by its number. What was measured, and what was not:

- **The push (live, ante).** The cause was the token replaced on the controller on 2026-12-15 and still at rest in ante's
  `~/wk/secrets/env.sh` (HTTP 401), never the https scheme; `wk machine setup ante --stage workstation` refreshed it,
  and a dry-run push of this repository authenticated, as one from `wk enter` on moose had. That setup then failed its
  checkout's fetch (fork and forkwpe named by ssh addresses, Ansible's git with no agent): the key goes before the
  checkout and the fetch uses it (0c680361; the second run `failed=0`).
- **The A/A on moose did not survive the night** (read 2026-12-17 morning, nothing touched): both arms' instrumented
  builds configured with ENABLE_LLVM_PROFILE_GENERATION=ON (the flags fix held), each collection ran Speedometer 3 on
  the board to its end (score about 4 under perf, 154 s of cpu) and the pull found "0 .profraw files"; no .profraw
  anywhere on the board. run-benchmark's Linux driver SIGKILLs the browser and its children, and an instrumented
  process writes its profile on exit or on SIGTERM (AuxiliaryProcessMain.cpp) alone. Patch 0003 has the driver
  terminate first and kill after 15 s; it applies at c192da3a and at HEAD, and reaches the board with the synced
  Tools/Scripts. Not yet run: the next `wk ab` on the Pi 5 says.
- **Deployed** (moose, tolken, ante, 2026-12-17 10:3x, each `failed=0`). Seen live after it: `wk doctor` on ante with
  its logins row (both tokens answered); `wk status aa-rpi5-a --log --on moose` printing the collection's log, the
  bench after it "not run: a task it waited for did not succeed".
- **In code, unit-tested, not run live:** git-webkit's setup answered on a branch and quiet on stdout; `wk ab`'s
  --dry-run, local refs by their sha, --wait/--last/--rm on the A/B's own machines, the A/B behind a running
  benchmark, a doctor row read once more; `wk stop <ws>`; a board's chain after the image build and flash; `wk-built`'s
  configuration word (every existing PGO record is of none, so one chain runs again from gen after this deploy);
  the gzipped slot without the test programs; the instrumented tree removed after `use`; `wk status --log` of a
  chain whose last task never ran, --wait returning at the first failure, the paused group said and `--start`;
  `wk doctor --on <board>` from a container through the queue; a LAN ssh's master closed on failure; SIGTERM handed
  on to a task's children; the cpu guard waiting before a task and reading each process's share of the whole leg
  after it, a void leg per round; the panel's text; `wk test`'s collection names and existence check, the Mac whole
  suite by CMake; the mirror's webkitglib/2.52; Zed's terminal editing in Zed; `wk doctor` on a workstation with its
  logins row; DerivedData with `wk rm`; the free disk before a build. The Mac items (the panel's text, DerivedData,
  the suite on a Mac) are faked in tests and were not run on tolken.
- **Not done, by design or the person's call:** TOOLING-ISSUES.md 1 (per-arm JSC options) and 15 (a read-only board
  command), extra-tooling-issues.md 16 (a Mac-only build error seen hours later), 18 (a window over the browser:
  the harness starts the binary directly; an agent must never open a browser on a bench machine), 20 (GC ballast:
  cheating, the person), 21 (pooled analysis outside wk), 22, 23 (path padding on a Mac: ASLR, and the arms' names are
  of one length); 6d (`--rm` removes the results with the workspaces) and 19 as it was (two voids end a run; now a
  void per round, the person's "do it").

## Track D, 2026-12-17 afternoon: patch 0003 measured on the Pi 5, `wk board run`, the windows row (live: moose, tolken)

The person: "If there are remaining defects that need to be fixed (aren't wrong) keep going and set a timer to check
that you didn't stop. Use subagents". PLAN.md Track D holds the decisions. What was measured:

- **The Pi 5's A/A, typed again on moose** (`wk ab aa 96cc5027 96cc5027 --machines rpi5 --suites sp3`, 16:2x; tasks
  130 to 140). The image build and the flash took a minute each (the flash: "slot a holds rpi5-64bits-mesa c73bb511
  already: nothing written"); each arm's gen step relinked from ccache in two minutes, as its record named no
  configuration, and wrote one with it (470e3166bbb8) and patch 0003. **Both collections pulled their profiles**: 8
  .profraw files for each of speedometer3, jetstream3 and motionmark on each arm, merged (arm a cea7b7c3..., arm b
  57109723...), "collected: profile merged.profdata", the governor and the clock restored, the gen slot removed from
  the board. So the night's "0 .profraw files" was the driver's SIGKILL, and the driver that terminates first (patch
  0003) is what a Linux PGO collection needs. Arm a's `use` ran next, arm b's behind it, then the bench: its result
  goes below when it ends.
- **`wk board run <board> -- <argv>`** (5a672c73, TOOLING-ISSUES.md 15): live from moose, `wk board run rpi5 -- sh -c
  "which chronyc; df -h /var/wk/slots | tail -1; wk-ab slot"` answered `/usr/bin/chronyc`, the slots' partition (5.8G,
  31% used) and `a`, exit 0. Typed, as it happens, during arm b's collection, which wk allowed: the command had no
  `runs=True`, so the barrier a benchmark holds on its board (`a benchmark owns rpi5`, as `wk doctor --on rpi5` gets)
  did not read it. Fixed in the commit after: refused while a bench task runs in the board's group, `--force`
  crosses it; a collection owns nothing (a build's phase, not a measurement).
- **The windows row** (df1d7b20, extra-tooling-issues.md 18): `wk doctor` on tolken after the deploy reads `ok windows
  no other application's window on screen` beside the panels row, so PANELS' new lines run on the real Mac through
  the task. Its fix (the applications hidden) has not run live: nothing was on tolken's screen.
- **Deployed** (moose ok=73, tolken ok=93, ante ok=59, each `changed=1 failed=0`, 17:0x to 17:2x), with the A/A's
  chain running on moose meanwhile: the pueue role restarts pueued only when its unit changes, and it did not.
- **The measured build's test programs** (f05e72e0; found live at 19:5x). After the library's 80-minute link, arm a's
  `use` was ld.lld again on TestWebCore (44 GB, an hour in), with TestWebKit, TestJSC, TestJavaScriptCore, TestIPC,
  WebKitTestRunner and the two injected bundles still to link under full LTO: most of a day per arm for programs the
  slot leaves out and no benchmark runs. The Linux measured build now passes ENABLE_API_TESTS=OFF and
  ENABLE_LAYOUT_TESTS=OFF (DEVELOPER_MODE stays on: the library is built as in every other preset). Deployed to moose;
  both arms' `use` tasks stopped (`wk stop <ws> --yes`) and `wk ab aa` typed again: each arm "resumes at use" (its
  instrumented products and profile stand), the measured tree built afresh (pgo's fresh rule).
- **A flash refused for the running slot that held the image** (the commit after; found live at 20:0x). That retyped
  A/B's flash of arm a failed: the board had stayed in slot a since arm a's collection, and `wk board flash` refused
  "rpi5 runs slot a, which cannot be written from itself" before reading that slot a held this image already (arm b's
  flash of slot b passed as "holds ... already" seconds later). Arm a's `use` then did not run and the bench was refused
  on arm a's half-built products ("records no commit"). The "already" reading now comes first, whichever slot runs.
- **A full-LTO link read as stalled** (23ac7dc2; found live at 19:3x). `wk status aa-rpi5-a` called arm a's `use`
  stalled (exit 3) while ld.lld linked the library at one core and 54 GB, printing nothing for an hour, and `--wait`
  would have returned on it. A task silent for 1800 s is now stalled only where the machine is idle: pueue's `busy`
  reads `ps -A -o pid,time,comm` twice a second apart, and a process that gained 50 % of a core is work the log does
  not show. Live on both arms' measured links: `use running ... silent for 2196s, aarch64-poky-li at 100%` (Linux's
  `ps` cuts a name at 15 characters), `wk status` exit 2, not 3.
- **The slot's split-DWARF debug objects** (561dd6be; found live at 00:5x on 2026-12-18). Arm a's measured build
  ended (2h15m: the library's link 80 minutes, then the executables in a minute each) and its deploy failed: "tar:
  lib/libWPEWebKit-2.0.so.1.12.0_dwo/0.dwo: Cannot write: No space left on device", the Pi 5's /var/wk (5.8 GB)
  full. The `_dwo` directories (DEBUG_FISSION, which a Release build writes too) were 1.7 GB of arm b's 2.2 GB slot,
  which is 478 MB without them, and nothing on the board reads them. LEFT_OUT gains `*_dwo` (the find prunes the
  directories, tar excludes them). Arm b's slot keeps its 1.7 GB (its chain is "built already" and is not deployed
  again), which the A/A does not read.
- **The use phase typed again** (6ec4cc3d, 31d88ddb). The A/A typed again resumed arm a at `use`, whose products
  stood recorded: it appended the profile's line to `wk-built` a second time (the slot's copy is compared to the byte),
  and ran upstream's incremental build, whose cmake rewrote BuildRevision.h (configure_file in
  Source/WebKit/PlatformWPE.cmake) and so two objects and the full-LTO link, 80 minutes, for nothing. The line is
  written once, and products whose record is complete and current (the fresh rule's judgement) are deployed as they
  stand with no build step. Not seen live: the relink ran before the fix (its deploy with 561dd6be is the live test of
  the slot's size), and the next retyped chain is this fix's.
- **The temperature band between legs** (9dd95098; found live at 02:3x on 2026-12-18). Arm a's use, retyped, ended
  "deployed: /var/wk/slots/aa-rpi5-a-wpe-release-pgo_______________ on rpi5" after its relink (561dd6be's deploy fit:
  the .part of 1.9 GB removed first). The bench then ran its warm-up leg 0-B (4 iterations of 53 s, score 8.3) and
  waited: "waits for the temperature: 49.9 °C, and a leg starts within 2 of 55", then 48.3, 45.5, 46.1... every
  minute. The Pi 5 with its cooler idles at 46 °C and ended the leg at 49.9: the band's floor (53) is out of its reach,
  idle it only cools, and the wait could end by wk_bench_wait alone, two hours before each of 13 legs. A board under
  the band is no longer waited for ("49.9 °C, under 55: as warm as the leg before left it"); one above it is, as cooling
  gets there. The bench was stopped and the A/A typed again.
- **`wk stop` did not end the task** (485c65e8; found live at 03:1x on 2026-12-18). The retyped bench failed at its
  warm-up leg: "run-benchmark on rpi5 exited 255", the board rebooted under it. The stopped bench, which pueue
  reported killed at 02:59, was alive on moose as `timeout --kill-after=60 21600 wk bench ...` with ppid 1's user
  manager: pueue's kill is SIGKILL to the process group of the task's shell (measured on ante with pueue 4.0.5), and
  coreutils' timeout makes a process group of its own, out of its reach. The orphan waited out its temperature band
  (the wait ended at 52.7 °C, 35 minutes on), booted slot a for its leg 0-A at 03:04:24 (the board's journal: "The
  system will reboot now!", with the previous boot's journal cut off, /var/log/journal being on the full /data), ran
  the leg and waited again. It was ended with SIGTERM to its wk process, by hand, as no task of pueue's named it
  any more; wk's handler ended its ssh sessions. Now `timeout --foreground` (the task stays in pueue's group) and
  `pueue kill --signal sigterm` (wk's terminate handler ends its children's sessions, which pueue's SIGKILL never let
  run: extra-tooling-issues.md 17's fix had been for a signal pueue does not send; pueue reports the task killed either
  way, and a task ignoring TERM is killed by timeout a minute later).
- **The products row named the wrong task** (0b43f1e5): "the task waits for the products: aa-rpi5-b:build:wpe-release-pgo
  is queued" when the task ahead was `aa-rpi5-b:flash:rpi5`; it names the task now (live at 03:3x: "aa-rpi5-b:flash:rpi5
  is queued, and the task is queued after it").
- **The fixes set again after each boot** (a2fc85e8; found live at 05:0x on 2026-12-18). The A/A typed again ran
  its legs with no temperature wait (the guard fix live), booting the arm's slot at each change of arm, and the first
  measured leg after each boot was void at its end, "clock: chronyd runs, and NTP slews the clock a leg measures with",
  and run again (1-A and 1-B): the image starts chronyd at boot, and the fixes were set at the task's start alone. They
  are set again after every boot, before the warm-up leg that follows it.
- **A leg lost to the Wi-Fi** (a94ea640; found live at 05:0x to 06:3x on 2026-12-18). That run then FAILED at leg
  2-B, "run-benchmark on rpi5 exited 255", as the run before it had at its warm-up leg (once the stopped bench's
  orphan was ruled out: its reboot came 14 s after the leg's ssh had exited). The leg's output stopped at 04:35:24 and
  its ssh exited at 04:37:09, 45 s of silence (ServerAliveInterval 15, CountMax 3) later; slot b's own journal (each
  system's journal is under its machine-id in /var/log/journal on /data: `journalctl -D <dir>`) shows the board up
  through it, soliciting its router again at 04:36:37 to 04:36:49 and 04:37:07 to 04:37:19 (dhcpcd's hooks on the
  advertisements), and sshd closing the connection at 04:37:21. A 96 s session through the shared connection ran
  whole afterwards. So the Pi 5's Wi-Fi link dropped for about a minute, twice in two hours of legs, the board up.
  The failed task released the board, and the image's watchdog rebooted it ten minutes later into the rescue (the
  one-shot boot of slot b had expired), and every ten minutes since: that is the idle board's design. Now a board's
  step that exits 255 (ssh's own code) makes the leg void, "the connection to rpi5 was lost during it", run again as
  any void leg, within the run's rounds; a leg that fails otherwise still ends the run. Not seen live yet: the A/A
  typed again at 06:3x (task 172) is its first run.
- **The A/A's result** (task 172 on moose, 05:46 to 07:17 UTC on 2026-12-18, the first run on a94ea640). Speedometer 3
  in MiniBrowser through run-benchmark, wpe-release-pgo of 96cc5027cd3e on both arms (arm b's image rpi5-64bits-mesa
  c73bb5111d5a, 6 rounds): a mean 8.30530, b mean 8.30903, pValue 0.83, "Results ARE NOT significant", 1.000 times
  better, the A/A's expected reading. 22 legs in 91 minutes: 12 measured, 10 warm-ups, one after each of the 10 boots
  at the changes of arm; "sets the clock: synchronised, chronyd stopped" 11 times, once at the start and once after
  each boot (a2fc85e8 live); no VOID line, no FAILED line, no "waits for" (9dd95098 live: the Pi 5 between legs at 46
  to 50 °C under the band of 55 was not waited for); the Wi-Fi held through this run, so a94ea640's void leg is not
  seen live yet. The slots on the board after it, read with `wk board run rpi5 -- sh -c "du -sh /var/wk/slots/*;
  df -h /var/wk"`: arm a's 478 MB (deployed after 561dd6be), arm b's 2.2 GB (deployed before it, 1.7 GB of split
  DWARF), /var/wk at 83 % of 5.8 GB. The report, from `wk ab aa --wait` on moose, ends "directory:
  /home/jmichaud/wk/ws/aa-rpi5-a/build/bench/4-sp3"; the four suites not run read "no result: ... has no benchmark
  run of js3" and so on, as designed.
- **Decided, not done** (PLAN.md D3): JSC options per arm (TOOLING-ISSUES.md 1, a feature; a commit per variant is
  the way), the port preset built first on a Mac (extra-tooling-issues.md 16, an order preference, and a failed task
  now notifies), legs pooled across runs (21, statistics outside upstream's compare-results).

## Zed in the workspace's container, 2026-12-28

Zed's remote project on a Linux server was `ssh://<server>/<checkout>`: its remote server, and so its clangd, ran on
the server's host, outside the container (the person, 2026-12-28: "clangd in zed is not working because zed needs to
ssh to inside the container to use the container clangd"). Read on moose: the host's clangd was one Zed had downloaded
itself (`~/.local/share/zed/languages/clangd`), and no build's `compile_commands.json` is where clangd looks, a source
file's parents: wk builds under `ws/<name>/build/<port>/<config>/`, outside the checkout. Now `wk zed` opens
`ssh://wk-<ws>.<server>/<checkout>`, the container by its own name, which the workstation's ssh config reaches with
`ProxyCommand wk sshd wk-<ws>.<server>`: sshd in the container for that one connection (lib/wk/cmd/sshd.py), and
`wk build` leaves `.clangd` in the checkout naming the preset's build directory. Measured on moose (the 2.55-v6 image,
Ubuntu 26.04 inside), from ante:

- The image ships clangd 21.1.6 at `/jhbuild/install/bin` (on the container's PATH), ssh-keygen, and no openssh-server:
  `apt-get install openssh-server` in a running container took about 10 s and left sshd 10.2p1, so it joined the
  packages every command in a container installs first (drivers.PACKAGES).
- sshd as the login, not root, in inetd mode (`-i`) on the stdin and stdout of a ProxyCommand's ssh: a login from ante
  worked through it with `UsePAM=no`, one authorized key and a host key made for the connection. StrictModes refused
  keys under /tmp ("bad ownership or modes for directory /tmp"), so it is off: the container's /tmp is the login's
  own. sshd builds a session's environment new, so the first session had the image's PATH and no clangd; sshd keeps
  the first `SetEnv` line it is given and no later one (`sshd -T` with two `-o SetEnv=` showed one; its manual says
  several directives add up), and one line of quoted `"NAME=VALUE"` words carries them all (a 3000-character value
  too). With it the session has the container's PATH, LD_LIBRARY_PATH and PKG_CONFIG_PATH, WK_WORKSPACE, and finds
  `/jhbuild/install/bin/clangd`.
- Through `wk sshd bytecode --key <ante's key>` typed on moose (from a copy of this tree there, the deployed wk being
  older): the session as above, the key directory `/tmp/wk-sshd-<pid>` gone after the connection, Zed's remote
  server binary (1.33.0, in the shared home's `~/.zed_server`) answering `version` inside the container, a bash marked
  ZED_TERM in the checkout under the new rc running `wk enter bytecode` and opening the entered shell (prompt
  `bytecode:ws`, with the warnings of a session no ssh agent of the person's reaches), and `wk ai claude bytecode -- -p
  ...` typed through the connection answering "ok": Claude runs from inside the container, through the injector.
- Not seen live yet: Zed's own window opening `wk-bytecode.moose` (the ssh config is the next `wk machine setup ante`'s,
  and the server's `wk sshd` the next `wk machine setup moose`'s), the person's agent forwarded into the container
  for `wk enter`'s logins in Zed's terminal, and clangd reading `.clangd` after a `wk build`.

## A plain build applies none of wk's patches, 2026-12-28

The person, on the Zed change above: "wk build should not require changing the cwd. Right now, an agent will try to
build and it will pollute my directory with the patches for a/b testing." Read in the code: every `wk build` applied
wk's patches in the checkout's working tree before building (webkit.RECORD's APPLY), and only the Yocto one was kept
out of a Mac's and a Linux build (2026-12-08). So a plain `wk build fix jsc-release` left patch 0001 (CMake's PGO flags,
Source/cmake/WebKitCommon.cmake and WebKitMacros.cmake) and 0003 (run-benchmark's SIGTERM before SIGKILL,
Tools/Scripts/webkitpy/benchmark_runner/browser_driver/linux_browser_driver.py) as uncommitted changes in the person's
checkout, and, worse, first put each file they touch back as HEAD has it: an edit of the person's to one of those files
was discarded by the build. An agent in the person's own checkout, which Zed's terminal in the container now is, builds
there, so the person's tree was the one patched.

Now a patch says which builds read it, and a plain build applies none: 0001 and 0003 carry `For: pgo` on a line of
their message (PLAN.md Patches; webkit.patches reads the message, before the diff's `---`), so a profile-guided
preset's builds alone apply them, each phase's (pgo.instrumented and pgo.measured carry the preset's `pgo`) and the
collection between them, which runs run-benchmark; 0002, Tools/yocto alone, stays an image's and a cross build's. A
plain build (jsc-release, jsc-debug, gtk-release, wpe-release, mac-release, a plain cross build for a 32-bit board)
records no patch, and changes nothing in the checkout. The products guard reads a build's record against the same
rule, so a plain build made before this (its record naming 0001 and 0003) reads "built with wk's patches as they were,
not as they are" once and is rebuilt, incrementally; a PGO build's record is unchanged in kind. Not changed: a
profile-guided build or an image build in a person's own workspace still patches its tree, as those builds read the
patches; `wk ab`'s workspaces are wk's own. Also today: `.clangd` is written before the build is queued, not after
(crash safety: killed after the queue and typed again, the build is already building, exit 2, and the file must
already be there).

Tests: the patch-selection test has a `For: pgo` patch beside the CMake and Yocto ones, and checks wk's own three
against every plain preset (none) and the PGO presets (0001 and 0003); the fake records of PGO builds in the PGO,
bench and board tests name the PGO preset's patches. The full suite before this change: 1371 tests, OK (2 skipped);
after it, 1371 tests, OK (2 skipped).

## Zed in the container deployed and seen live, 2026-12-29

Deployed from alce (`wk machine setup moose --stage wk`, `wk machine setup ante --stage workstation`) at 5e67fa49 and
read live from ante:

- `ssh wk-bytecode.moose` through the deployed config: a session in the container (hostname wk-bytecode.moose,
  WK_WORKSPACE=bytecode, WEBKIT_CONTAINER_SDK=1, clangd 21.1.6 on PATH at /jhbuild/install/bin); `wk ai claude bytecode
  -- -p ...` typed through it answered. A login bash marked ZED_TERM started in the checkout (what Zed's terminal is)
  ran `wk enter bytecode` from the rc (prompt `bytecode:ws ~/wk/ws/bytecode/src main $`, WK_ENTERED=1), and `wk ai
  claude bytecode` in that shell answered: Claude runs from inside the container from Zed's ssh window (the person's
  ask). `wk zed bytecode` opened Zed's remote project in the container: its remote server (1.33.0) there with the
  SDK's PATH, "ubuntu 26.04", the checkout's git opened; a C++ file opened, clangd started as the remote server's child
  from /jhbuild/install/bin, "found user-installed language server". `clangd --check` of ModuleAnalyzer.cpp in the
  container: `.clangd` loaded, the compilation database from build/JSCOnly/Debug, 0 errors; go-to-definition on its
  first include answered the checkout's own path. Zed uploads its server with `cat > file` over an ssh command (read
  in its binary), so the container's sshd needs no sftp subsystem.
- The compilation database names every source under /sdk/webkit: upstream's common build directory in the SDK
  (webkitdirs.pm runs every build in a private mount namespace there; the welcome message: relocatable builds, ccache
  shared with the bots; the opt-out is WEBKIT_CONTAINER_SDK_INSIDE_MOUNT_NAMESPACE=1), a symlink to the checkout made by
  the first build. Opened by its real path, a file has no entry of its own, and clangd infers its flags from a sibling
  ("Compile command inferred from /sdk/webkit/.../Parser.cpp"), which was right here. Left as upstream has it.
- clangd was slow: two clangds indexed JavaScriptCore at once into the same index directory. One was the person's
  earlier Zed window's, run by Zed's remote server on moose's host through `podman exec -i ... clangd` with no --user,
  so as the container's root (host uid 100000), 18 h old; it outlived its window (podman exec leaves what it started,
  as `wk build --kill` found) and held 21 GB. Ended with `podman unshare kill` (its uid is nobody's on the host); the
  shards it wrote, the container root's, removed (and, by a wrong `-user 0` in the unshare namespace, where the person's
  own uid is 0, the person's shards too: a cache, rebuilt). The other, the container's, had 84 threads (clangd's -j is
  the hardware's 80), ~330 MB each, 27 to 31 GB, 1457% CPU, 1 h 28 min of CPU in its first 6 min (~15 cores average):
  the first background index. The container has no CPU or memory limit (podman inspect: NanoCpus 0, Memory 0; the
  `podman update` of create is not in effect on wk-bytecode), and moose was 87% idle. The workstation role's Zed
  settings now give clangd `-j=16` (`lsp.clangd.binary.arguments`, no path: Zed keeps the binary it found and takes the
  arguments; it restarted clangd within seconds of the settings change, read on moose: `clangd -j=16`, 20 threads,
  1537% CPU a minute in, 6.5 GB; moose at 12 GB used of 125).
- `wk ai claude` inside the workspace (the person, in that shell: "wk ai should infer the workspace name"): a command's
  `<ws>` left out is WK_WORKSPACE's, when nothing is given in its place (decl.parse's `own`; `wk status`, `wk enter`,
  `wk build` too). Not yet deployed to moose: it is in this commit.

## The SDK at 2.55-v9, `.clangd` from the build that succeeded, clangd's threads, 2026-12-29

The person: "Bump wkdev; the wk_entered and .clangd file sound like they are fragile, if a job crashes or gets
killed; Can we do more than 16 threads safely? Also confirm that this will all work on tolken too. Then deploy
everything."

- The pin is `2.55-v9-37794ad`, upstream's tip, and what WebKit's main pins in `.wkdev-sdk-version` (read in the
  mirror on moose). Between v6 and v9 upstream bumped Sparkle-CDM, built the Swift toolchain without assertions, moved
  the image's chown into the steps that create the files, gave wkdev-create `--no-host-home` and a cumulative
  `--shared-dir`, and init a NVIDIA GBM symlink: every option wk passes exists unchanged. A container made of v6
  stays v6 until it is made again (`podman rm --force wk-<ws>`, then `wk enter <ws>`); upstream's `wkdev-update`
  recreates outdated containers from a checkout it first `git pull --rebase`s, which wk's shallow clone at a tag has
  nothing to pull, so it is not wk's path. On moose wk-moose and wk-bytecode are v6, both up 6 days.
- `.clangd` is written by the build task's record step (webkit.RECORD), after the build succeeded and `wk-built` was
  written, where `compile_commands.json` is beside the record (CMake's; Xcode writes none): the file always names a
  build that finished, and a build that fails or is killed leaves the last one's. `wk build` itself writes nothing,
  so the crash-safety question of the morning (the write before or after the queue) is gone with the writer. WK_ENTERED
  is an exported variable of `wk enter`'s shell and nothing on disk: a shell that crashes takes it with it, and a `wk
  enter` that fails in Zed's terminal says why and leaves the plain shell (the rc does not exec it).
- Threads: the first background index of JavaScriptCore finished in about ten minutes at `-j=16` (5537 shards,
  then 0 a minute), at 15.4 cores and 6.5 GB; at 80 threads it had averaged ~15 cores for 27 to 31 GB, so more
  threads would buy memory, not time. 16 stays, one number for every machine: tolken is an M4 with 10 cores and 32 GB,
  where 16 threads are already more than its cores and ~5 GB.
- Containers' limits: `podman inspect wk-bytecode` shows no CPU or memory limit although create() runs `podman update`
  after wkdev-create; to be read on the next container made (B5's recreation).

## Zed's terminal in the container held no login: no tailscale in the container, 2026-12-29

The person, in Zed's terminal in wk-bytecode: `git push -u fork` refused, "this shell holds no GitHub login". Read on
moose: the entered shell (WK_ENTERED=1) had the forwarded agent's socket (sshd 10.2 puts it under `~/.ssh/agent/`,
in the shared home) and no login variable. Reproduced with a throwaway agent forwarded from ante (`ssh -A
wk-bytecode.moose -- wk enter bytecode -- true`): "the controller, alce, did not answer (`tailscale ip -4 alce` said
wk: no tailscale CLI on this machine)". client.controller_address asked the tailscale CLI for the controller's
address everywhere, and a container has no tailscale; the host's resolver, which the container uses through the host
network (podman's copy of resolv.conf, systemd-resolved's stub), answers the tailnet's names (`getent hosts alce` in
the container: its tailnet address). Now, in a container, the name is asked of the resolver. With the fix in a scratch
copy of the checkout on moose, the same run reached the signing step: "the ssh agent this session reaches does not
hold the git hosts' key", the throwaway key's refusal, which the person's agent passes. The forwarded agent itself
works in the container (a second session leaves another's socket alone; `ssh-add -l` through it lists the key), and an
agent's session is still started without SSH_AUTH_SOCK and every login name (wk.agent.session.unset), so an agent
can push or post nothing, in the container as on the host.

Why the tests did not catch it (the person's question): the fake world answers `tailscale ip -4` on every machine,
container or not, and no test typed `wk enter` inside a container with the person's agent; the live check before the
deploy was typed with no agent of the person's, so it read the "no agent" branch alone, and the login with a forwarded
agent was listed as not seen live and deployed anyway. tests/test_enter.py now types `wk enter` inside the container
with the person's agent and expects the logins with the resolver asked and tailscale never run.

## Deployed at 3cf8e910, and four workspaces gone before it, 2026-12-29

`wk machine setup` of moose (changed 7: the checkout, the v9 image and its SDK checkout, the v6 image removed, the
agents' files, env.sh, gc), tolken (changed 1: the checkout) and ante (the workstation role) from alce, 09:58 UTC
on. buildbox4's was stopped during its image pull and is to be typed again. Before the deploys, at 09:40 and 09:44
UTC, `~/wk/ws` on moose and on tolken was emptied: not wk's doing, read in the controller's log (`DELETE /ws/bytecode`
and `/ws/moose` from moose at 09:40:29 and 09:40:48, `/ws/tolken` and `/ws/tolken-base` from tolken at 09:44:33 and
09:44:55, the release `wk rm` makes last, from the server itself) and moose's journal (podman removed wk-bytecode at
09:40:07 and wk-moose at 09:40:19; `sudo apt upgrade` on a terminal there at 09:45): `wk rm` typed on each machine,
while this session waited for the person's push. The suite's last run had ended at 09:38, and nothing of this session
ran on either machine in those minutes.
On tolken (the plain driver, zsh), read with a throwaway workspace `zedcheck` made and removed for it: a login zsh
marked ZED_TERM started in the checkout entered the workspace from the rc (prompt `zedcheck:ws ~/wk/ws/zedcheck/src`,
WK_ENTERED=1), `wk status` there needed no name, and `wk zed zedcheck` would open `ssh://jmichaud@tolken/...`, the
Mac itself, as before. clangd's `-j=16` is the workstation's Zed's, for every project.

## After every workspace was removed: ante's checkout, strays, `wk ai` inside, 2026-12-29

The person: "Tools on ante are detached again, this is a problem; confirm wk ai pi works too; confirm that there is
no garbage data left on any machine, considering that we have cleaned up all of the workspaces (make sure wk gc
handles this, it shouldn't be manual)."

- ante's `~/wk/tools` was detached by the full `wk machine setup ante` typed today: the wk role's git task checks
  the commit out with force on every machine but the controller, and a workstation's checkout is the person's working
  copy (this one), on their branch; force would also have discarded their uncommitted changes. Reattached by hand
  (`git checkout rewrite`, the same commit). The role now clones a workstation's checkout when absent and otherwise
  fast-forwards what is checked out to the commit, never detaching or resetting; one that cannot fast-forward is left
  as it is and said. A server's stays wk's own, exactly the commit.
- Audited after the removals: moose (v9 image alone, no container, no volume, ws empty, `wk gc` nothing; the cache
  holds Yocto's 43 GB of downloads and shared state for the boards' images, and the agents, node and the suites),
  tolken (ws empty, gc nothing; `~/wk/tmp/slow`, 1.1 MB of a by-hand profiling of 2026-12-09, dyldprobe and two
  profiles), buildbox4 (deployed, changed 3; v9 image alone, ws empty, gc nothing), ante (`~/wk/bugzilla-user`, a file
  no role writes). Outside wk's home and not wk's: Zed's `~/.zed_server` (98 MB) and `~/.local/share/zed` (568 MB,
  its remote server's logs) on moose, clangd's `~/.cache/clangd` (7 MB) there.
- `wk gc` now has a lane for strays: what sits directly in a wk home and is not wk's layout (bin, cache, git, ws,
  secrets, tools, pueue, limits, run, logs, codesign, injector, injector-ca.pem, claude-env.sh, claude-login,
  claude-settings.json, api-commit) is listed with its size and removed after gc's one question; a test checks every
  name the roles write against the list. On ante the lane names bugzilla-user; on tolken it will name tmp once the
  checkout there is this commit's.
- `wk ai` inside a container, with a throwaway workspace `aicheck` made and removed on moose (v9; `wk rm` left
  nothing: gc nothing, no container, ws empty): `wk ai claude` with the name inferred answered; `wk ai pi` started pi,
  which answered "Use /login to log into a provider": the credentials role delivers pi's models.json only when the
  controller's conf names their endpoint, and alce's names none, so pi has no provider in this fleet, on the host as in
  the container; wk's part is right. From a Zed-style entered terminal, `exit` after pi's failure left the server's
  shell with "`wk enter aicheck` ended with exit 1": an interactive `wk enter` now returns 0 once its shell opened.
Deployed at 86fb3479 (the person's push, with their GNOME settings saved from ante): the wk stage on moose, buildbox4
and tolken (changed 1, 1 and 2: the checkout, and tolken's reclaim of tmp/slow), the whole setup on ante (changed 1:
the reclaim of bugzilla-user), whose checkout stayed on its branch at the commit, fast-forwarded and not detached.
Every checkout of the fleet is 86fb3479; no workspace exists anywhere; `wk gc` has nothing on any machine.

Recorded late, from SP3-TIERUP-RESULTS.md (the file's finding of 2026-12-16): every wpe-release and wpe-release-pgo
board result before 733ea06f (2026-12-16) measured an -O2 build without DEBUG_FISSION, ENABLE_WPE_PLATFORM, profile
generation or PGO with LTO, since cross-toolchain-helper's bare double quotes cut wk's --cmakeargs at the first inner
one; the Pi numbers of 2026-12-08 and 12-09 above are of that build. The four untracked files of the A/B sessions
(TOOLING-ISSUES.md, extra-tooling-issues.md, SP3-TIERUP-RESULTS.md, a saved planning transcript of 2026-12-14) and
HANDOFF.md were read item by item against the code and this log; what was still open of them is in PLAN.md (N30, N31,
K23 to K26, B9, P11, E11, E12), and the files are the person's to remove. PLAN.md's handovers of 2026-11-30 and 12-01
and its "Where things stand" of that week are gone, and sixteen items done since are ticked with their evidence.

## `wk key check`'s unknowns, and pi's endpoint, 2026-12-29

The person: "wk key check has some unknowns, figure that out. pi should use https://ai.igalia.com for litellm. the
litellm key is set, confirm it works." Read on alce: nine rows unknown. Each, and what became of it:

- litellm-key: "no endpoint to ask". `litellm_url=https://ai.igalia.com` is in machines/alce.conf now; the probe asks
  `<url>/models` with the key, and the credentials role delivers pi's models.json from the same answer.
- claude-login: "the stored copy's access token has expired; the injector holds the refreshed one". The stored copy
  ages as the injector refreshes the login it holds in memory, so the probe now asks the injector itself, on the
  controller's loopback, as `wk doctor` does: ok when it holds the login (with when its refresh token ends), bad when
  it names `wk key login`, unknown when it does not answer.
- tailnet-auth-key: "no probe that does not enroll a node". An auth key is `tskey-auth-<id>-<secret>`, and
  Tailscale's API lists a key by its id to an API access token: the probe asks it with the stored tailnet-api-key
  (expiry, revocation, reusable, tags), enrolling nothing.
- ssh-key: "Igalia GitLab: Host key verification failed". The probe's KnownHostsCommand (lib/wk/core/known_hosts.py)
  answered GitHub's published keys and the tailnet's, and Igalia's GitLab publishes none over HTTPS: its keys (ssh on
  port 4429) are pinned there now, read by ssh-keyscan from ante, the ed25519's fingerprint
  SHA256:xjYtE2PePN8CHuIhFXqYCYCi9DSmfd5HFFZrAs38sLk for a person to compare with the instance's own page.
- wifi-ssid, wifi-psk, sudo-password, bmc/moose/user, bmc/moose/password: first used by `wk machine install`, whose
  --dry-run reads them and asks the BMC; a probe of the BMC's ssh with the stored login is possible (the install's
  own way) and not written: the fleet's conf would have to reach the rules. mac/tolken/password: `wk doctor` on the
  Mac says whether it logs its user in. These stay unknown here, by design, and say where they are read.
Read live after the person's push of 4d48671d, on alce: litellm-key ok, "https://ai.igalia.com accepts it and serves it
22 model(s)"; `wk machine setup moose --stage credentials` wrote pi's models.json there (baseUrl https://ai.igalia.com,
22 models); in a throwaway container workspace `picheck` on moose (v9; made and removed), `wk ai pi -- -p "Reply with
the single word ok"` with the name inferred answered "ok": pi works, through the endpoint, from inside the container.
Two rows are the person's: tailnet-auth-key bad, "Tailscale lists no key kgGgCAvHz311CNTRL: it was deleted or
expired" (a new one before the next `wk machine install`); ssh-key bad, refused by Igalia GitLab now that its host keys
are known, accepted by GitHub: its public half is to be registered there. claude-login: the probe first asked the
injector on loopback, where it does not listen ("Connection refused"): it is asked on the controller's tailnet address,
as the doctor asks it (the fix after 4d48671d, to be read live after the next push).
The person, after the push: "I'm still seeing a number of unknowns". The five install-time rows now ask what uses each,
all as root through the passwordless sudo the install leaves its user (`sudo -n`; sudo itself asks no password on
moose or tolken, so `sudo -S` would have proven nothing), and show no secret: wifi-ssid is the network each Linux
server with wifi= is on (`iw dev <wifi> link`, no root; moose's wlo1); wifi-psk the passphrase that server's netplan
joins it with, read as root and compared; sudo-password is put to PAM's own helper, `unix_chkpwd <user> nullok`, run
as root on each server the install made (bmc= in its conf), the password on its stdin and never on a command line;
bmc/<server>/user and /password are the pair asked of the BMC's Redfish system record with basic auth, the way the
install asks it, over the BMC's own self-signed certificate (net.request's `insecure`); mac/<mac>/password is compared
to /etc/kcpassword read as root and encoded the same way (wk.provision.kcpassword), then the Mac's automatic login
and who holds the console. The rules reach the fleet and its machines through the Context (fleet, machine). Read
live on alce after the next push.

`wk new bytecode-moose --on moose` typed by the person on alce took five minutes (2026-12-29 13:03 UTC). Read on moose:
the mirror's fetch and the clone, 12 s (13:03:23 to 13:03:35); the container made at 13:03:36; `.ready` at 13:11:05.
In between, upstream's .wkdev-init step 2 of 14, "Updating APT repositories": "Fetched 215 MB in 7min 6s (504 kB/s)",
the 50.8 MB resolute-security Contents file from security.ubuntu.com alone from 13:03:44 to 13:10:39; the other twelve
steps took 2 s. The image's sources carry deb-src and the Contents indexes (apt-file), so every new container fetches
them; at 12:47 the same step took 2 min 10 s. PLAN.md N32.
Read live on alce at cb287a4e: every row ok but two. tailnet-auth-key bad, the key Tailscale no longer lists. sudo-password
"bad, moose refuses it as jmichaud's password": the probe's premise, not moose; the rule names it "the password sudo
asks for on a server whose system `wk machine install` replaces; one it installed asks for none", and moose's account
has no usable password at all (`passwd -S`: L, locked; the installed system logs in by key and sudo asks none), so the
stored value was put to PAM as a password it never was. The probe now reads `passwd -S` first and asks PAM only where
the account has a password; where it has none, the row says nothing uses the value there, and that it is for a system
with one that the install replaces. wifi-ssid and wifi-psk ok on moose's wlo1 and netplan; bmc/moose/user and
/password ok, the BMC at 10.99.0.2 accepting the pair with the system powered on; mac/tolken/password ok, tolken logging
jmichaud in by itself with it and holding the console; claude-login ok through the injector.

clangd on tolken, 2026-12-29 15:30 CET (the person: "clangd on tolken is still super slow"; then "we want to include
webcore and everything"; then "make sure that clangd has enough cores and cache space to give me a good index for all
of webkit"). Read there: Xcode's clangd at `-j=16`, 29 threads, 8 to 10 GB, indexing the whole port, since the Mac's
jsc-release is CMake's mac-dev-release preset and its compilation database lists 4,141 unified units (WebCore,
WebKit, JavaScriptCore; the newest shards DOMQuad.h, CommandEvent.cpp), 24,432 source files bundled under them, into
build/cmake-mac/Release/.cache/clangd/index (209 MB at 23,000 shards; the data volume has 509 GB free). With the
build that ran beside it finished: 130 shards a minute, clangd on 2.7 of 10 cores, 31% idle: clangd's default
`--background-index-priority=low`, which macOS schedules on the efficiency cores alone. At
`--background-index-priority=normal` (the workstation role's Zed settings, applied on ante; Zed restarted clangd at
once): 1,188 shards a minute, clangd on 6 cores. The index is whole, as the person wants, and one-time: a later build
of the same preset keeps the shards.
Zed's remote terminal and git's editor: the terminal's environment is the workstation's (Zed's ssh line on ante:
EDITOR=vim, VISUAL=vim, ZED_TERM=true, the credential helpers' GIT_CONFIG_*), so git there opens vim; Zed's remote
server ships no `zed` command. Opening Zed itself from the remote is possible through a socket the ssh connection
forwards back and a listener on the workstation: PLAN.md E13, the person's yes first.

The person: "Confirm that mac build products always go in WebKitBuild, and not in a third location." Read on tolken:
a CMake preset's (jsc-release) go to the workspace alone, build/cmake-mac 2.3 GB and build/ccache 424 MB, no
WebKitBuild in the checkout; an Xcode preset's products go to WEBKIT_OUTPUTDIR in the workspace too, and Xcode's
compilation cache, which WebKit's CommonBase.xcconfig turns on (WK_DEFAULT_COMPILATION_CACHE_ENABLE_CACHING = YES),
lives in ~/Library/Developer/Xcode/DerivedData/CompilationCache.noindex/builtin: 310 GB (170 GB on 2026-12-12), the
chains of 2026-12-10 to 15, with COMPILATION_CACHE_LIMIT_SIZE = 0, no bound. It is a compile cache, ccache's kind:
every compile's output keyed by its inputs, served again to an identical compile across configurations and checkouts.
First written here as "a wk build gains nothing from it" with the cache turned off on build-webkit's line and a `wk gc`
lane removing it: the person's "Are you sure? How does it hold 310gb if it does nothing?", then "Caches should be shared
across workspaces, that's fine": the cache stays on, shared, where Xcode keeps it, and nothing of wk's touches it
(xcodebuild takes COMPILATION_CACHE_CAS_PATH and COMPILATION_CACHE_LIMIT_SIZE from build-webkit's line, read with
-showBuildSettings, should a bound ever be wanted). DerivedData's rest on tolken: ModuleCache.noindex 330 MB, SDK caches
60 MB, 26 ImageDiff-* folders of 4 KB.

Then "But gc should be able to clean this cache optionally": `wk gc --caches` adds the Mac's Xcode compilation cache to
what gc lists and removes (its size, "the next Xcode build compiles cold"), not while a build task runs; plain `wk gc`,
which every setup's reclaim step runs, leaves it. A row of the `caches` hook, beside `gc`'s (wk.provision.hooks).

## clangd in the container reads upstream's own setup, 2026-12-29 evening

The person: "Inside moose, clangd isn't working. In Source/JavaScriptCore/heap/MarkedBlock.h, I ctrl click on PtrHash
and nothing comes up." Read in wk-bytecode-moose with clangd's protocol and `clangd --check`: the header's compile
command was inferred from build/.../DerivedSources/JSCBuiltins.cpp, 25 errors, since every JavaScriptCore unit in the
database is a UnifiedSource and wk's `.clangd` named that database; PtrHash's definition was answered all the same, in
build/JSCOnly/Release/WTF/Headers/wtf/HashFunctions.h, the copy the build makes of WTF's headers (524 of 623, identical),
outside Zed's worktree; JavaScriptCore's own symbols answer in the checkout. Upstream has had its own clangd setup since
2024-08 (4b85cbe26eff, Tools/clangd; `CLANGD_AUTO_SETUP`, WebKitCommon.cmake): a compile database of every real source
file in place of the unified ones (Tools/Scripts/rewrite-compile-commands, build/DeveloperTools/), a `.clangd` from
its template (headers parsed with config.h included, unified sources out of the index, GCC-only flags removed) and the
checkout's `compile_commands.json` symlink, pointed at the first candidate of `update-compile-commands-symlink.conf`
in the checkout that exists, a conf upstream's writer leaves alone when it is not its own. Its default is on only in a
WebKitBuild/ inside the checkout (`ENABLE_DEVELOPER_MODE` in that test, which wk's DEVELOPER_MODE is not), so wk's
builds had it off, and wk's own `.clangd` writer stood in its place. Now: CLANGD_AUTO_SETUP and the exported compile
database are in every CMake preset's line (COMMON; the Mac's cmake line too, reconfiguring a build directory whose
cache lacks it), a jsc-only build names its two targets beside jsc (UpdateClangdConf UpdateCompileCommandsSymlink;
build-webkit hands --makeargs to the shell), `wk build` writes the conf before queuing with the built preset's
../build/<products>/DeveloperTools/compile_commands.json first (webkit.clangd_conf), and removes a `.clangd` wk wrote
before, so upstream's build writes its own. Not changed: WTF's definitions still answer in the build's copies of its
headers, as upstream's include paths have it (`-I<build>/WTF/Headers` before WTF's hmap); whether Zed opens a file
outside its worktree over ssh is to be read live. To read live after the deploy: `wk build bytecode-moose jsc-release`,
then the checkout's `.clangd` and `compile_commands.json`, and `clangd --check` of MarkedBlock.h inferring from
MarkedBlock.cpp with 0 errors.
The person: "Can this be fixed?" (WTF's definitions in the build's copies). Tried and dropped. Read in the container:
with `-I<build>/WTF/Headers` left out of a JavaScriptCore unit's flags, `<wtf/HashFunctions.h>` resolves through WTF's
header map to Source/WTF (under /sdk/webkit, which clangd canonicalises to the checkout), so a clangd configuration
removing the copies' directories (clangd's `Remove` takes a flag whole or with a trailing `*`, not a path pattern:
the directories by their exact paths, which only a file per workspace could carry, `<ws>/.clangd` above the checkout)
moves dataLog's definition to Source/WTF/wtf/DataLog.h; but MarkedBlock.cpp then parses with 11 diagnostics instead of
4, `operator""_s` unresolved and FreeList.h's concept checks failing, WTF's headers reached by two paths at once. Not
done. What stands: clangd answers the right symbol in the build's identical copy, as upstream's include order has it
for every WebKit developer; whether Zed opens a file outside its worktree over ssh is the person's ctrl-click after
the switch. If it does not: `wk zed` could open the workspace directory, src/ and build/ together, with Zed's
exclusions for the build's objects (PLAN.md E14); or upstream's CMake could name the header maps before the copies
for its own targets, the person's to raise.
The person, on the copy: "It opened". Zed opens a file outside its worktree over ssh; E14 ticked: a definition in a
build's copy of a WTF header opens, and an edit made there is lost at the next build.
Deployed (the wk stage on moose, tolken and buildbox4 at c543ce21) and read in wk-bytecode-moose after `wk build
bytecode-moose jsc-release` (34 s, incremental): upstream's `.clangd` in the checkout, the de-unified database at
build/JSCOnly/Release/DeveloperTools/compile_commands.json (1,857 entries, MarkedBlock.cpp its own), and the symlink
step saying "None of the candidates ... exist": the conf's candidates were relative to the checkout, and the build
reads it where the checkout is /sdk/webkit. With whole paths (the fix after c543ce21) and the symlink placed as the
next build places it: MarkedBlock.h's compile command inferred from MarkedBlock.cpp, 0 diagnostics in the header (25
errors before), 4 hints and no error in MarkedBlock.cpp, PtrHash's definition in the build's copy of HashFunctions.h,
which Zed opens.

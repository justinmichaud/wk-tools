# wk: design

`wk` gives a WebKit engineer, or an AI agent working for them, a named
workspace on a server, and builds, runs and tests WebKit in it. A workspace
may be of any other git repository instead: wk gives it the same checkout,
container, shell and agent, and builds nothing in it. The person
works on a server through Zed's remote projects; every server is cattle,
reinstalled from nothing by one command on the controller.

This file is the design and the plan. Where code disagrees with it, one of the
two is a bug.

## Decisions

**Fleet**

- **Servers** (`moose`, Linux; `tolken`, macOS) hold workspaces, build, run,
  test and benchmark WebKit, and drive the bench boards. A server is never
  shared: one person, their agents, nobody else. The exception is a
  **shared machine** (`buildbox4`), somebody else's box that colleagues use
  too: see Shared machines.
- The **controller** (`alce`) is the one authority. It holds every
  credential, the injector, the fleet's list of workspaces, and the one
  checkout of `wk` that provisions. Everything that installs, provisions or
  checks a server is typed there by a person; nothing runs on a schedule.
- The **workstation** (`ante`) runs Zed and drives the servers: a
  workspace's command typed on it runs on the server that holds the
  workspace, through ssh (Shape). It holds no workspace and runs no task. It is also the way through when wk or the
  controller is broken, or is what is being changed, and for that it works
  with wk out of the way: it builds JavaScriptCore by hand with upstream's
  scripts and the system's own compiler, in a checkout its setup makes
  (Workspaces), outside the SDK's container
  (`README.md`, "Building by hand on the workstation"), and it holds the
  person's GitHub and Bugzilla logins at rest, so `git push` and `git-webkit
  pr` work in a checkout of their own (Credentials). The person's own `claude`
  there goes through the injector (Credentials). It is the one machine with
  personal data: the controller alone may ssh into it, to set it up and to
  save its settings. The person installs its Debian and gives the conf's user
  sudo without a password; `wk machine setup` does the rest.
- Every connection is Tailscale, authorised by the tailnet's policy. ssh to a
  Linux machine is Tailscale SSH, and no Linux machine on the tailnet holds an
  `authorized_keys` entry. A Mac is reached by its own OpenSSH on a tailnet
  port of wk's (`wk_mac_ssh_port`, 2222), because Tailscale's ssh server on
  macOS runs every command through `/usr/bin/login`, which exits 0 whatever
  the command did ([tailscale#18256](https://github.com/tailscale/tailscale/issues/18256),
  its fix [#22539](https://github.com/tailscale/tailscale/pull/22539) not
  merged when this was decided; the person, 2026-12-04). Tailscale SSH on
  the Mac's port 22 stays, and is what a Mac's setup first reaches it by:
  site.yml's first play, over it, authorises the key of every machine on
  the tailnet in the Mac's `~/.ssh/authorized_keys` (added, never removed: a
  machine's key that is gone is taken out by hand), writes a key-only
  configuration of wk's for Apple's sshd (`/etc/ssh/wk_sshd_config`: public
  keys alone, no password or keyboard-interactive, the conf's user alone;
  Apple's own `sshd_config` is Remote Login's), and loads a launchd daemon
  (`/Library/LaunchDaemons/wk.sshd.plist`) that runs `sshd -i` for each
  connection on the port, as Apple's `ssh.plist` does on 22. It listens on
  every address, as Remote Login does; on the tailnet the policy says who
  reaches it, and anywhere it takes those keys alone. Every machine on the
  tailnet holds a key of its own for it (`~/.ssh/id_ed25519`, the wk role's),
  and every ssh config wk writes there names the Mac's port (`Host <mac>
  Port <port>`): the difference is the config's, and wk's code has one path.
  A shared machine off the tailnet is the other exception: the controller and
  each workstation hold one key for it, authorised there and on its gateway.
  The person and the controller may ssh into every machine, and servers into
  each other; nothing but the person logs in to the controller.
- A machine on the tailnet is known by the ssh host keys the tailnet
  publishes for it: a node joined with `--ssh` puts the keys its Tailscale
  SSH server presents in its record, which the coordination server hands
  every peer (`tailscale status --json`, each peer's `sshHostKeys`), the
  trust `tailscale ssh` itself gives them. On a Mac they are the keys in its
  `/etc/ssh`, which its OpenSSH presents too, so they vouch for it on its
  port (`[name]:port`, taken out of the brackets). ssh asks for them at each
  connection through `KnownHostsCommand` (OpenSSH 8.5), which runs
  `lib/wk/core/known_hosts.py %H`: wk passes it on its own ssh line and
  Ansible's, and every machine on the tailnet has it in `~/.ssh/config`
  for every other ssh (Zed, git, a person's). A node is named only by the
  tailnet's record of it (its MagicDNS name or a Tailscale address), never
  by the hostname it reports. A reinstalled server is known again as it
  joins, so nobody edits a `known_hosts`, and nothing is taken on first use;
  a name that is no node's falls through to `known_hosts`. A shared machine
  off the tailnet is known by `known_hosts` alone (Shared machines).
- A server reaches the controller only through the controller's API and the
  injector, two ports the tailnet's policy opens to servers. The tags:
  `tag:wk-controller`, `tag:wk-server` (the join key's), `tag:person`
  (the workstation). The API knows
  which server is asking from the tailnet itself (`tailscale whois`).
- Bench boards are WiFi only (pass 2).

**Trust**

- Agents are not malicious and not sandboxed. An agent runs as the person's
  own login, with every tool and file the person has.
- What keeps that safe is what a server holds: no credential of the person's
  at rest. The interesting credentials (the claude.ai login, the tailnet's
  keys, the BMCs' logins) never leave the controller.
- Any process on the workstation can use the claude.ai login through the
  injector, as any on a server can; none can read it.
- Agents neither push nor change anything on GitHub, a git host of the
  person's work or Bugzilla: pushing, commenting and posting in public are
  the person's. An agent is given no login of any, so of a git host it
  reads what is public and nothing else: a repository that asks for a login
  it can neither clone nor fetch. No server holds a
  credential at rest. A person's session on a server asks the controller for
  the git hosts' and Bugzilla's logins (`wk enter`) and holds them in its
  memory alone, as its process's environment: nothing is written, and they
  leave with the session. The line (the person, 2026-12-21): an agent, and
  every process an agent starts, is never one ordinary command from a login;
  raiding another live session's environment, memory or sockets is out of
  scope. So the controller gives the logins only to a session the person's
  own ssh agent reaches: it signs a one-time challenge with the git hosts'
  key, which rests only on the workstation and the controller, in the agent
  of a person's shell there (Credentials). An agent's session has no ssh
  agent, so `env -u WK_AGENT wk enter` gets nothing. One rule for git (the person, 2026-12-08: "avoid
  an explosion in cases"): a repository's address is used as the person gave
  it, for the clone, every fetch and every push alike. An HTTPS address goes
  with the session's login for its host through a credential helper; an ssh
  address goes with the one ssh key for every git host: the store's
  `ssh-key` on the controller (`wk key set ssh-key --new` makes it), given
  to a person's session on any machine as the logins are (`WK_SSH_KEY`,
  asked of the controller, held by an ssh agent started for that shell or
  that one git process and gone with it, the variable unset before the
  command runs), and to no agent's session (the person, 2026-12-08:
  "Humans should get the key, agents should not"). The credentials role
  copies it to each workstation's and the controller's `~/.ssh` as the
  person's backup, where agents do not run, and to no server. It is
  registered with each host once, its public half, which `wk key check`
  prints and probes. Nothing rewrites one address into the other: what the
  token cannot read (a private repository of an organization it was never
  granted) is named by its ssh address. A person's `wk new <ws> <repo>` and
  `wk sync` of a repository that is not WebKit's ask for the logins the same
  way, and the logins are the environment of the one git process that
  clones or fetches: a private
  repository's files then rest on the server, in the workspace, where an
  agent started there reads them, as it reads every file of the person's.
  One model on every server, a shared machine included.
- The workstation is the exception: it holds a copy of those logins at rest
  (`secrets/env.sh`, mode 0600), which every interactive shell there
  exports. It is the person's own machine, used by hand, and the way through
  must not depend on the controller answering. Whatever runs there as the
  person, their `claude` included, can read them: the person decided so.
- A human session is a login shell from `wk enter`, and Zed's terminal in a
  workspace is one (Credentials). `git push`, `git-webkit`
  and `gh` work in it unmodified, with no wrapper, prompt or approval. An
  agent running on the same server could read what that shell holds, so
  `wk enter` says so and goes on: the person decides. `wk ai` typed in it
  starts an agent that inherits none of it.
- A workspace of somebody else's repository is entered the same way: `wk
  enter` there puts the person's GitHub and Bugzilla logins in a shell where
  that repository's own scripts, hooks and build run, and whatever the person
  starts in it can read them. One model, with no switch per repository: the
  person decided so, and enters a repository they do not trust with that in
  mind.
- An agent's session is marked `WK_AGENT`, and `wk enter` under that mark is
  given no credentials. The mark travels on wk's line to the machine a
  command is typed on (`--on`), so what is refused an agent is refused it
  wherever it types it. That stops an agent's mistake, not an agent that
  means to: agents are not malicious.
- Claude runs with `--dangerously-skip-permissions` on a server, and with Remote Control everywhere: Claude Code's
  own setting `remoteControlAtStartup` is on in a server's `~/.claude/settings.json` and in the file the
  workstation's launcher gives it (`--settings <wk home>/claude-settings.json`), and `wk ai claude` names the
  session after the workspace. Remote Control goes through the injector: its bridge is `api.anthropic.com`.
- A server is fresh-installed often, which is how any drift, an agent's
  included, is removed. `wk machine check` proves the fresh server builds and
  runs WebKit before anyone needs it.

**A way through**

- There is always a manual way through when something is broken. A refusal
  that exists because of a rule, or because a reading could not be taken, is
  a barrier: `--force` crosses it, and the command says so again at exit.
- A refusal the command line itself caused (an unknown name, a bad argument)
  is not a barrier: there is nothing to cross.
- `--force` is the only override. No command has another.
- When wk itself is broken, the way through is the upstream tool typed by
  hand, never a wk command or option made for the outage: `claude` when the
  injector cannot serve, `Tools/Scripts/build-webkit` in `wk enter` when a
  build cannot be queued, `ansible-playbook` with the line `wk machine setup`
  prints, `git` and `git-webkit` always. wk stays thin enough for each of
  these to work in a workspace, which the check proves (PLAN.md), so the
  person never waits on wk to get work done. A feature that makes the upstream
  tool stop working when typed by hand is a bug.

**Off the shelf**

- Provisioning and checks: Ansible (Ubuntu's `ansible` package on the
  controller). Beside `ansible.builtin` the playbooks use `containers.podman`
  and `community.general`, which that package bundles. The workstation is
  given the same Ansible for the tests alone (Testing): PyPI's wheels of it
  and of all it runs on, each pinned by version and sha256, in an
  environment of its own under `cache/`; it provisions nothing.
- Installing a Linux server: Ubuntu's autoinstall through the BMC, with
  `xorriso`, `qemu-nbd` and `websocat` on the controller.
- Installing a Mac server: a person reinstalls macOS and joins the tailnet;
  everything after that is the controller's.
- Tasks: `pueue`, one daemon per server.
- Agents: Claude Code from its own installer and pi from npm, each as
  upstream ships it; node is nodejs.org's own tarball.
- Profiling: samply, its own release binary, on a workstation and on every server on the tailnet.
- Secrets: files on the controller, mode 0600, read by Ansible's `file`
  lookup. There is no secrets daemon.
- Network, identity and ssh: Tailscale, with Tailscale SSH on every machine
  (on a Mac, the open-source `tailscaled`, the one macOS variant that serves
  ssh); a Mac is reached by Apple's OpenSSH on a tailnet port (Fleet).
- Linux build environment: the WebKit container SDK image under rootless
  podman. Mac: Xcode, and WebKit's own scripts; its jsc presets are those
  scripts' CMake build, which also needs `cmake`, `ninja` and `ccache`: each
  project's own release for a Mac, pinned.
- Every build is CMake and Ninja, on every platform: one build system to
  measure, cache and bound. A Mac's full-port presets are the last on Xcode's
  own build (PLAN.md, R0).

## Vocabulary

| Term | Meaning |
| --- | --- |
| workstation | Where the person sits: Zed, ssh, wk driving the servers, and their own `claude`. Holds no workspace; holds the person's GitHub and Bugzilla logins at rest and an ssh key of its own for a shared machine and a Mac, and builds JavaScriptCore by hand. |
| controller | The one machine that holds the credentials and the injector, and provisions, installs and checks servers. |
| server | A machine that holds workspaces: `linux` or `mac`. Cattle. |
| workspace | A named, disposable checkout of one git repository for one task, on one server: WebKit's, unless `wk new` named another. |
| driver | How a workspace's commands run: `container` (Linux) or `plain` (Mac). |
| mirror | A server's one bare WebKit repository. Every workspace clones from it. |
| task | Anything that outlives its terminal. A pueue task. |
| build preset | One way to build WebKit (`jsc-release`, `mac-release`, ...). |
| agent session | Claude Code or pi running in a workspace. |
| shared machine | Somebody else's Linux box off the tailnet, reached through an ssh gateway (`buildbox4`). |
| remote machine | A machine somebody else runs that the person reaches by ssh (`devbox-arm64-2`). wk only names it, as a `Host` in a workstation's ssh config: it holds no workspace, is no Ansible host, and wk never provisions, installs, checks or runs a command on it. |
| bench board | A Raspberry Pi a benchmark runs on (`kind=board`, PLAN.md K21b): it holds no workspace, has no driver, runs no wk and is no Ansible host. Its image is its whole setup, built on its `builder=` by `wk build <ws> <image>` and installed from its rescue by `wk board flash` (PLAN.md K21b-22); on the fleet's Wi-Fi and no tailnet, its builder's tasks reach it as root at `<name>.local` by password, its host key never saved (K21b-25). |

## Shape

```
workstation           server (linux | mac)                      controller (alce)
-----------           --------------------                      -----------------
Zed  --ssh-->         wk <cmd> <ws> ...                         secrets/   every credential, 0600
wk ls, wk zed, --on     |- workspace: ~/wk/ws/<name>/src        injector   the one claude.ai login
secrets/env.sh: logins  |- driver:    container | plain         wk serve   the API: names, a person's logins
                        |- tasks:     pueue                     wk-tunnel-<machine>, to a shared machine
                        |- secrets/:  env.sh, no secret         wk machine install | setup | check | save
                        '- mirror:    ~/wk/git/WebKit.git       wk key set | ls | check | login
```

A command that works on a workspace runs on the server that holds it. Typed
there, in Zed's terminal or over ssh, it runs at once. Typed on the workstation
or the controller, wk asks the controller which server holds the workspace
(`GET /ws`) and types the same line there through ssh, with the terminal when
there is one; the exit code is the server's. `--on <machine>`, a global flag,
names the machine instead: `wk new <ws> --on <server>` makes a workspace from
the workstation, and `wk status --on <server>` reads a server's tasks. A bare
`wk status` there is typed on every server the controller says holds a
workspace, each in turn, and exits with the worst of their codes. Which
server holds what is never a setting of the machine typed on: no command
searches the servers for a workspace, and what the fleet as a whole knows, the
controller holds.

The exit code is ssh's, which is the far command's: a Mac is reached by its
OpenSSH on the tailnet port (Fleet), because Tailscale's ssh server there
loses it. wk's line runs the command in the login shell (`"$SHELL" -lc`),
whose PATH has wk's bin. ssh's own failure is 255, which wk calls
unreachable, never an answer. On a terminal (`ssh -t`) ctrl-C is a byte to
the far terminal: a far `wk` catches it and exits 130 as it does here, and a
far program a signal ends (ctrl-C, a kill) ends ssh with 255, OpenSSH's report
of its exit-signal, which wk passes on as its own code rather than calling
the machine unreachable; whatever ssh said of a failure of its own is already
on that terminal. Without a terminal, ctrl-C is this side's: wk kills its ssh
and exits 130.

The controller's API (`wk serve`, one systemd user unit, standard library
HTTP on the tailnet address):

| Request | Answer |
| --- | --- |
| `PUT /ws/<name>` | reserves the name for the asking server; 409 naming its holder when another holds it |
| `DELETE /ws/<name>` | releases it, when the asking server holds it |
| `GET /ws` | every name and its server |
| `POST /logins` | a person's session's on a server: the GitHub and Bugzilla logins, which it holds in memory alone |

The caller is the tailnet node `tailscale whois` names for the request's
address; a node with no conf is refused. A shared machine off the tailnet is
answered on a Unix socket of its own, which its tunnel forwards to: the socket
is the caller (Shared machines).

## Rules every command obeys

These are enforced once, in the dispatcher, from a table each command declares.

- A command is data: name, the kinds of machine it runs on, positionals,
  options, subverbs, `readonly` or `destructive`, plus one `main(args, inv)`.
- A command is one module in `lib/wk/cmd/`, found by listing the directory:
  `build.py` is `wk build`, `key_set.py` is the verb `wk key set`. No file
  lists the commands.
- A command's `<ws>` left out inside a workspace (WK_WORKSPACE: a container's
  session, Zed's terminal there, `wk enter`'s shell, an agent's) is that
  workspace, when nothing is given in its place: `wk ai claude`, `wk status`,
  `wk build` (the person, 2026-12-29). A word in its place is a name as ever:
  `wk build jsc-release` names no preset.
- A workspace's command typed on a machine that holds none is typed, through
  ssh, on the server that holds the workspace (Shape), whatever else the
  command runs on. Any other command typed on a kind of machine it does not
  run on is refused, naming where it runs and `--on <machine>`.
- `--on <machine>` types any command on that machine through ssh, wherever
  the flag stands before `--`; the other global flags travel with it.
  `wk --on <machine> -- <argv>`, with no command, types the argv itself
  there, on wk's line, and exits with its code: the one way anything of wk's
  types a line that is not a wk command on a server (the check from a
  workstation). It is a state change: `--dry-run` prints it.
- `inv` is the one object a command reaches machines, the clock, the fleet,
  drivers, tasks and secrets through. A test builds it of fakes. A machine's
  wk home is asked of it and computed nowhere else.
- `--dry-run`: every state change goes through one function, `act`, which
  under dry-run prints the command and runs nothing.
- What a command starts (`wk enter`, `wk run`, `wk ai`, `wk samply`, and
  the ssh that types a command on its server) is given a terminal only when
  the command's input and its output are both one. With the output a pipe or
  a file, the program's bytes arrive as it wrote them: a terminal made for it
  would end every line with a carriage return.
- Only a destructive action prompts. It asks once, defaults to No, declines
  without a terminal; `--yes` answers it.
- A refusal says why and names the remedy. A barrier also names `--force`.
- Exit codes: 0 ok, 1 failed, 2 busy, 3 stalled, 4 needs a person, 75
  refused for now.
- Anything undeclared is refused with the usage line.

## Seams

Every effect goes through one of these, so a command runs unchanged against a
fake in a unit test.

| Seam | Interface | Implementations |
| --- | --- | --- |
| `Machine` | run, act, read, write, create, remove, exists, listdir, and on the host itself lock, locked | `Local`, `Ssh`, `Fake` |
| `Clock` | now, sleep, wait_until | real, fake |
| `Driver` | create, destroy, state, exec argv, enter argv | `Container`, `Plain`, fake |
| `Tasks` | add, status, log, forget, kill, wait, follow, quiet, read | pueue, fake |
| `Secrets` | get, put, list | files under the controller's `secrets/`, fake |

A task's label is `<ws>:<what>:<preset>`. A workspace's tasks are those whose
label's first `:`-field is its name.

## State

- **Recomputed on every read:** a workspace's state, reachability, health,
  what is running.
- **Stored because it cannot be recomputed:** credentials (the controller's
  files), the fleet's workspace names (the controller's `ws/`), task history
  and logs (pueue), a workspace's files.
- **Artifacts:** the mirror, compiler caches, the SDK image, pinned downloads.
- The controller's `ws/` is the one record `wk` keeps: one file per name,
  holding its server, made with `O_EXCL` so two reservations cannot both win.

Layout under a machine's wk home, `~/wk` (or `$WK_HOME`):

| Path | Where | Holds |
| --- | --- | --- |
| `tools/` | all | wk itself; on a server, exactly the controller's commit |
| `bin/wk` | all | a link to `tools/wk`, on the login shell's `PATH` |
| `secrets/` | controller | every credential, one file per name (`bmc/<machine>/user` is a path), mode 0600 in 0700 directories |
| `injector/` | controller | the injector, its CA key and the real login |
| `ws/<name>` | controller | the fleet's workspace names: the file holds the server's name |
| `run/api-<machine>.sock` | controller | the API's socket for one shared machine, which its tunnel forwards to |
| `run/` | shared machine | `api.sock`, the tunnel's forward of the API, 0600 |
| `limits` | Linux server | wk's share, which the container driver gives each container; no container without it |
| `git/WebKit.git` | server | the mirror; `gc.auto 0`, since a repack would stop its objects sharing disk with the checkouts |
| `ws/<name>/src` | server | the checkout: WebKit's is a `git clone` from the mirror, its objects hard-linked, borrowing nothing; another repository's is a clone of its own address |
| `ws/<name>/build` | server | build output, a directory per preset, and the workspace's ccache |
| `ws/<name>/.ready` | server | written last by `wk new`; absent means half-made |
| `ws/<name>/.making` | server | the file `wk new` holds locked (`flock`) while it runs: locked means one is making it |
| `cache/` | all | pinned downloads; `wk gc` reclaims an entry nothing pins, and anything in the wk home outside the layout; `wk gc --caches` adds a Mac's Xcode compilation cache, shared across workspaces and otherwise kept |
| `pueue/` | server | pueue's config, socket, state and task logs |
| `secrets/` | server | `env.sh` alone, which holds no secret |
| `secrets/` | workstation | `env.sh`, mode 0600: the person's GitHub and Bugzilla logins and the same git configuration |
| `claude-login/` | server, workstation | the placeholder claude.ai login |
| `injector-ca.pem` | server, workstation | the injector's CA, which an agent session and the person's `claude` trust |
| `claude-env.sh` | server, workstation | what Claude Code sources before each shell command of a session: it unsets the proxy |
| `bin/claude` | workstation | the launcher of the person's `claude`: the pinned Claude Code under the injector's environment |
| `bin/claude-direct` | workstation | the same Claude Code as the person's own: the shell's logins and ssh agent kept, no injector |

Every mutating command is crash-only: killed at any point and re-run, it
converges. A half-made workspace is wiped, never repaired.

## Workspaces

- `wk new <ws>` on a server reserves the name with the controller (refused,
  naming the holder, when another server holds it; the controller not
  answering is a barrier). Then: fetch the mirror from GitHub, clone, wire the
  remotes, create the container if the driver has one, write `.ready`. A name
  this server already holds is made again from wherever it got to. From the
  reservation on it holds a lock on `.making`, which the kernel drops when
  the process ends, however it ends: a second `wk new` of the name is refused
  meanwhile, and `wk ls` says `creating`. The mirror
  is fetched first so that the checkout is the day's WebKit; one that cannot
  be fetched is a barrier, and forced, the clone is of the mirror as it is.
  The clone hard-links the mirror's object files (copies them, on another
  filesystem) and checks the tree out on every core (`checkout.workers=0`). It
  is a whole repository of its own, not a link to another: it borrows nothing,
  so a checkout outlives anything done to the mirror, and what it costs is
  the checked-out tree alone. A workspace made when wk cloned with `--shared`
  keeps its `alternates` into the mirror; it is not migrated, and the mirror
  never repacks by itself.
- Remotes: `origin` (WebKit on GitHub, its main alone, as WebKit's setup has
  it: git-webkit's pre-push hook classifies commits by the remotes' URLs), `wpe`
  (WPE's downstream, WebPlatformForEmbedded/WPEWebKit), `fork` and `forkwpe`
  (yours of each, pushed to as their address says: the mirror's are HTTPS,
  with a person's session's token), the
  last three with every branch. The mirror holds them all (`refs/heads/main`,
  and `refs/remotes/<name>/*` for the others), and the clone takes those refs
  as its own, so every remote is fetched as `wk new` ends, with nothing more
  asked of the network. `git pull` and `git fetch <remote>` later go to GitHub
  for what the checkout lacks.
  Git settings carry the measured fixes: no tags, commit-graph writing off.
  The person's identity is every server's (`roles/wk/files/person.gitconfig`).
- The first person's `wk enter` in a checkout runs `git-webkit setup
  --defaults --merge` there, under the system's `PATH` first (a login's newer
  `python3` lacks archives WebKit pins), with their GitHub login: WebKit's git configuration and
  hooks, and their fork verified. `git-webkit pr` then asks nothing. `--merge` is upstream's own
  switch away from rebasing (the person, 2026-12-04: "turn off rebasing by default"): it sets
  `pull.rebase false`, which `git pull` and `git-webkit pr` both read.
- **A workspace of another repository:** `wk new <ws> <repo>` makes a
  workspace of any git repository, in the same `ws/<ws>/src`, with the same
  reservation, lock, container and `.ready`. With no `<repo>` it is WebKit's,
  as above, and a `<repo>` that is WebKit's own is that too: one way. The
  person names a repository by its ssh address on a host wk holds a login
  for (Credentials, A git host is one entry): `git@<host>:<path>` or
  `ssh://git@<host>/<path>` on GitHub, `ssh://git@gitlab.igalia.com:4429/<path>`
  on Igalia's GitLab, whose ssh is on that port; the address is the one git
  itself would take, so another port, or none where the host has one, is
  refused with the address that is right. A repository on any other host is
  refused before the name is reserved, since a person's session could push
  nothing there. An `https://` address is taken as well, and there is no
  shorthand. The checkout's `origin` is the address as typed, which `wk new`
  says ("over ssh, with your key" or "over HTTPS, with the store's login"):
  a plain `git clone` of it, no mirror, the branch the clone checks out,
  `origin` alone. A server holds no ssh key at rest (its own reaches a Mac
  alone: Fleet); a person's `wk new`, `wk enter` and `wk sync` are given the
  store's key for the command, and GitHub's ssh host keys are wk's
  known_hosts resolver's answer (its published /meta), so a machine that
  never saw the host clones all the same. An agent's session is started
  with no agent socket and no login.
- **The login a clone and a fetch go with.** One rule for every host: the
  git that clones or fetches a repository that is not WebKit's has its
  prompt off and each host's credential helper as that one command's
  configuration, and is answered a login from its own environment alone. A
  public repository asks for none. Typed by a person, `wk new <ws> <repo>`
  and `wk sync` first ask the controller for the person's logins, as `wk
  enter` does, and give them to that git process as its environment and to
  nothing else: nothing is written, the checkout's configuration holds no
  helper and no token, and a repository that needs the login (a private one
  on Igalia's GitLab) is cloned. Typed in an agent's session (`WK_AGENT`)
  they ask for nothing, so an agent makes and fetches a workspace of a
  public repository, and is refused one that asks for a login with the
  helper's words and a line saying the command is a person's. A clone
  refused for want of a login the controller does not hold names the `wk
  key set` that stores it; one refused with the login held names `wk key
  check`, what the token reads (GitHub's is asked for `public_repo` alone,
  and an organization that enforces SSO must authorize it) and the ssh
  address to name instead; one of an ssh address refused names the key that
  reaches the host and where to register one. This replaces "private
  repositories never": the person asked for a repository on their work's
  GitLab, and for one of an organization on GitHub the token was never
  granted (tolken, 2026-12-08: HTTP 403 "Write access to repository not
  granted"), both private by nature. A person's push from `wk enter` goes to
  the origin as its address says, as every push does.
- Whether a workspace is WebKit's is read from its checkout's `origin` at
  each command and stored nowhere: the controller's record is a name and its
  server, as before. `wk enter`, `wk zed`, `wk ai`, `wk rm`, `wk gc`, `wk
  status`, `wk stop` and `wk doctor` work for any workspace. `wk build`, `wk
  run`, `wk samply` and `wk test` are WebKit's: for another repository each is refused in
  one line that names `wk enter <ws> -- <command>`, and nothing is queued or
  sized. What is built in such a workspace is typed by hand or by its agent,
  in the same SDK container on Linux, under wk's share; a `jsc` another
  workspace built is run there by its path. `wk enter` runs no `git-webkit
  setup` in it, and `wk doctor <ws>` has no `remotes` or `git-webkit` row
  for it: those, and the server's `mirror` row, are the WebKit lane's.
- `wk sync [<ws>]` fetches the mirror from GitHub, then every remote in one
  workspace or in every one. Only remote-tracking branches move. Every setup
  of a server runs it. `wk sync <ws>` of another repository's workspace
  fetches its remotes and leaves the mirror alone, with the person's login
  where the repository asks for one (above); a workspace of WebKit is
  fetched with none, as before.
- The workstation's own checkout, `~/src/WebKit`, is its setup's: made once
  with the same clone and remotes from a copy of the mirror of the fleet's
  seed (the controller's conf, `seed=<server>`), taken as files through ssh
  and removed after, and fetched at every setup. A checkout already there is
  the person's and is never remade.
- Drivers:
  - `container`: Linux. Upstream's own container (the person's decision of
    2026-12-03): one per workspace, `wk-<ws>`, made by `wkdev-create` and
    entered by `wkdev-enter` of webkit-container-sdk, the sdk role's checkout
    at the SDK image's tag (`<wk home>/cache/webkit-container-sdk-<tag>`),
    with everything upstream gives it: its initialisation (sudo with no
    password, the apt cache), `SYS_PTRACE`, the host's pid, ipc and network
    namespaces, its devices, buses and podman socket, the host's time zone and
    ulimits. The login's home is upstream's `--home` (the container's
    `/home/<user>`, the server's own path on a server) and the wk home its
    `--shared-dir`, at its own path, the mirror in it: inside reads what the
    login reads. A command, a shell and a task are `wkdev-enter --exec`, given
    the directory, `WK_WORKSPACE` and a person's logins by name in its
    `--additional-flags`. A stopped container is started by `wkdev-enter`. A
    container `wkdev-create` did not make (an earlier wk's) is broken, and
    never replaced by wk: `wk enter` names `podman rm --force wk-<ws>`, the
    person's to type, and makes the new one after it. Inside, the hostname
    is upstream's `wk-<ws>.<server>`, and wk takes the server's from it.
  - `plain`: Mac. Commands run in the checkout.
- `wk enter <ws> [-- <command>]` is a login shell in the checkout (inside the
  container on Linux) that has sourced `secrets/env.sh`, with the person's
  logins in its environment (Credentials). Zed's terminal in a workspace
  opened by `wk zed` is that shell, with nothing typed: a push and
  `git-webkit pr` work there. On a Mac it is marked `WK_WORKSPACE` as the
  container's is, so its prompt names the workspace too.
- `wk ls` asks the controller for every name and its server; on a server,
  `wk ls` lists that server's own workspaces with their state and the
  repository each is a checkout of (its `origin`).
- `wk zed <ws>` on the workstation asks the controller which server holds
  `<ws>` and opens its checkout in Zed: on a Linux server as
  `ssh://wk-<ws>.<server>/<checkout>`, the workspace's container by its own
  name, so Zed's remote server, its language servers (the SDK's clangd, on the
  container's PATH) and its terminal are the container's processes; on a Mac,
  whose workspace is its checkout, as `ssh://<server>/<checkout>`. The
  workstation's ssh config reaches `wk-<ws>.<server>` through the connection
  to the server (`ProxyCommand wk sshd wk-<ws>.<server>`), and `ssh
  wk-fix.moose` typed there is a shell in the container. `wk sshd <ws>
  --key <public key>` on the server enters the container (made when it is
  not) and runs upstream's openssh-server there for that one connection, as
  the login: on the connection itself (inetd mode), with a host key made for
  it and gone with it, which the workstation does not check (the connection
  to the server is, by the tailnet's keys), the one key let in being the
  workstation's own, given on the line. sshd builds a session's environment
  new, so every session is given the container's (`SetEnv`, one line: sshd
  keeps the first) and the workspace's mark, and no login. A CMake build runs
  upstream's clangd setup (CLANGD_AUTO_SETUP, Tools/clangd: its `.clangd` in
  the checkout, a compile database of every real source file, the checkout's
  `compile_commands.json` pointed at the preset built last through the conf
  `wk build` writes, webkit.clangd_conf), which clangd reads. Every other command of
  a workspace's typed there (`wk build <ws>`, `wk status <ws>`, `wk enter
  <ws>`, `wk rm <ws>`) is typed on that server through ssh, and `wk new <ws>
  --on <server>` makes one.
- `wk rm <ws>` refuses under a queued or running task, asks, then removes
  container and directory, and releases the name last. The `.ready` marker
  goes first. Its one question names what the removal would lose, for any
  workspace: how many files of the tree differ from the last commit (`git
  status --porcelain`) and how many commits are on no remote, with their
  branches (`git log HEAD --branches --not --remotes`). A checkout git
  cannot read is said so in the question and removed all the same.
- `wk rm a b 'ab-*'` removes several: a word with `*`, `?` or `[` is every
  workspace name it matches (quoted, so the shell leaves it to wk). A server
  judges all of its own first, refusing them all if one is busy or unknown,
  then asks one question with a line for each. Typed off a server, the
  controller says which server holds each name and the command is typed on
  each server for its own, one after the other.
- The shell completes a wk command line (`wk __complete`, which no list of
  the commands names): commands, options, machines, presets and the
  workspaces, a server's own or every name the controller holds. A pattern
  completed is replaced by the workspaces it matches: `wk rm ab-*<Tab>` is
  `wk rm ab-1 ab-2`, read before Enter. In zsh, Tab on a wk line completes
  rather than expanding the pattern as files.
- `wk machine install <server>` releases every name the server held: its
  disk is gone.

## Tasks

- pueue runs from wk's pinned binaries under wk's own config in `pueue/`:
  one daemon per server, kept running by a systemd user unit of a lingering
  user on Linux and a launchd agent on a Mac. The agent's `ProcessType` is
  `Interactive`: launchd starts an agent of any other type as a daemon, and
  what pueued runs then has the scheduler's priority 20 where a login
  shell's processes have 31. Measured on tolken with two temporary agents,
  the same cold `jsc-debug` build run alternately: 144 and 168 s under the
  plain agent, 75 s under the interactive one. The agent's `PATH` is the
  system's, declared in its plist: no task is given the daemon's
  environment. A changed plist is booted out, launchd is asked until it no
  longer holds the agent, and the new one is bootstrapped (in code, unproven
  on a Mac).
- A task starts from an empty environment: the system's `PATH`
  (`/usr/bin:/bin:/usr/sbin:/sbin`) and the login's `HOME`, `USER`,
  `LOGNAME`, `SHELL`, `TMPDIR`, `LANG` and `XDG_RUNTIME_DIR`. pueue would give
  it the environment `wk` was typed in, where a login's `PATH`, or the
  `SDKROOT` Apple's `/usr/bin/python3` exports, breaks WebKit's scripts.
- `wk build <ws> [<preset>] [--detach]` adds a pueue task in the `build`
  group, whose parallel limit is 1, where `wk test` and `wk bench` add
  theirs too. With no preset it repeats the last.
  The task reads the checkout's commit as it starts and, once the build
  has succeeded, writes it and the preset in the build's output directory
  (`wk-built`): `wk bench`'s products guard refuses a build of another
  commit than the checkout's, or of none recorded.
- `wk status [<ws>]`, `--log`, `--follow`, `--wait` read pueue. A line is
  the task's label, then its state, then its age. Silence is computed from
  the log's age on each read.
- `wk build <ws> --kill` and `wk stop` kill through pueue.
- A task that fails or is killed while wk follows it (`wk build`, `wk
  test`, `wk bench`) ends the command with the last 30 lines of its log and
  the log's path on the server (pueue's `task_logs/<id>.log`), in the
  failure itself.
- **wk's share:** on a Linux server every workspace runs under one systemd
  slice, the user manager's own `user.slice`, where rootless podman makes
  every container (`wkdev-create` names no other), with wk's drop-in
  (`~/.config/systemd/user/user.slice.d/wk.conf`): a `MemoryMax` the kernel
  enforces, with no swap, and a `CPUQuota`. Past it a build is killed, never
  the machine's own services or another user's work. pueued runs there too.
  The share is the conf's `memory` and `cores`, or all the cores and all the
  memory but 8 GB. Each container is given the same ceiling on itself by
  `podman update` as `wk new` makes it, which job sizing reads; without the
  share's `limits` file no container is made.
- **Job sizing:** jobs = min(cores, available memory / memory per job), with
  the measured figures (1536 MB JSC-only, 4608 MB other CMake ports, 3072 MB
  Xcode) and a reserve. A Mac's jsc presets are sized as JSC-only: ten jobs
  of `jsc-release` peaked at 10.7 GB together, the largest compiler at 2.9 GB. A reading that cannot be taken is fatal. This is the
  one thing never left to WebKit's scripts.
- **Release builds keep symbols:** a Linux `*-release` preset is
  `RelWithDebInfo` with `-O3 -g` pinned and `DEBUG_FISSION=ON`. It is wk's
  one deliberate difference from upstream `--release`: the symbols are there
  for profiling and debugging, so the build is not byte-identical to EWS's
  Release. A Mac's `jsc-release` keeps them as upstream's own
  `mac-dev-release` CMake preset does, which is what it is configured by:
  `Release` with `-O3 -DNDEBUG -g` for C, C++, Objective-C and
  Objective-C++. The debug information stays in the
  object files and the linker writes a debug map into the products, which
  lldb and atos read from the build directory; no dSYM is made, and
  upstream's CMake build makes none unless asked (`GENERATE_DSYM`).
- **A Mac's jsc presets** are CMake itself, by upstream's presets
  (`CMakePresets.json`): `cmake --preset mac-dev-debug` or `mac-dev-release`
  into `build/cmake-mac/<configuration>`, once, then `cmake --build` of the
  `jsc` target alone. It writes `compile_commands.json` and keeps
  precompiled headers. One file of wk's,
  `lib/wk/webkit/webkit-fast-build.cmake`, is included at the top of the
  project. The test programs are not built until the whole suite is asked
  for. `mac-debug` and `mac-release`, the whole port, stay Xcode's.
- `wk build`, `wk run`, `wk samply`, `wk test` and `wk bench` are for a workspace of WebKit alone
  (Workspaces): there is no preset, sizing or script of wk's for another
  repository.
- `wk ab <name> <ref-a> <ref-b>` (PLAN.md K21a) is an A/B of two refs across
  the fleet's servers, queued at once: on each, two workspaces at their
  refs, the suites' PGO presets built for both arms and a bench of A
  against B per suite the kind has, every step an existing command typed
  on that machine (`wk new`, `wk enter -- git checkout`, `wk build
  --detach`, `wk bench --against --detach`), a chain in its one-slot
  queue, where a bench queued behind a build of its preset waits for it
  (the products guard). `wk ab <name> --wait` waits for each machine's
  chain and prints the report from `wk bench <ws> <suite> --last` on
  each: nothing of wk's own on a schedule, no file of its own.
- A performance build is a PGO build (PLAN.md K20; the person: "all perf
  builds should be pgo builds"): `jsc-release-pgo` and `mac-release-pgo`
  are rows of PRESETS whose `pgo` names the plain preset, and `wk build`
  of one is a task that re-enters wk (`lib/wk/bench/pgo.py`) for three
  phases of upstream commands: the plain preset built instrumented
  (`ENABLE_LLVM_PROFILE_GENERATION`) into `<products>-gen`; the
  collection, gated by the benchmark guards as a benchmark's task is (a
  port's speedometer3, jetstream3 and motionmark plans in MiniBrowser of
  the pinned payloads, a jsc build's one JetStream 3 run), merged,
  combined and compressed by upstream's `pgo-profile`, and read back
  through its `summarize` (more than `wk_pgo_functions` functions
  counted, the top count above zero, or NOT BUILT); and the measured
  build with the profile and full LTO, otherwise upstream's defaults
  (the person, Q10), into the preset's products, recorded as any build.
  `wk bench` measures the PGO preset by default (micro: `jsc-release`).
- `wk bench <ws> <suite>` (PLAN.md Track K) measures a suite of the table
  `lib/wk/bench/suites.py` on the suite's preset (`--preset` names another
  of its kind) by **upstream's own runner**; wk adds the guards around it
  and nothing between. A run is legs, one upstream run of one arm each,
  and in an A/B (`--against <ws>`) the arms alternate between legs:
  `--rounds` rounds of a leg per arm, the order flipped each round (A B,
  B A, ...) so drift cancels instead of landing on one arm; alone,
  `--rounds` legs of the one arm. The order is wk's only addition (the
  person, 2026-12-04: "WebKit should alternate, but run-benchmark isn't
  the place to do it; multiple run-benchmark runs should be stitched
  together"). `micro` is one leg, `Tools/Scripts/run-jsc-benchmarks
  --outer <rounds> --microbenchmarks` given one jsc, or A's and B's (each
  named by its letter, a Linux one with its products' `lib/` for itself),
  which interleaves them itself and writes its report, its 95% intervals
  and "definitely" faster or slower: that report is the result. On a
  server micro measures `jsc-release` by default and reads the products
  guard alone, before it queues and in its task: no wait, no fix, no
  screen (the person, 2026-12-22: "microbenchmark runs on tolken should
  work without any special checks ... super fast and easy"); its own
  random interleaving is what keeps the machine's doings off one arm. On
  a bench board it is guarded as every suite.
  run-jsc-benchmarks runs no JetStream, and run-benchmark runs them in a
  browser alone, so a `js2` or `js3` leg is JetStream's own `cli.js` in
  jsc once (JetStream 2 from A's checkout, JetStream 3 from its own
  repository at `wk_jetstream3`, which the bench role fetches into the
  cache): alone each leg's score line is the result; in an A/B each
  dumps run-benchmark's JSON (JetStream's flag) and
  `Tools/Scripts/compare-results -a <A's legs> -b <B's legs>` over every
  leg's file is (it pools the files' iterations itself and runs Welch's
  t: no statistics of wk's), on the server itself, with the scipy the
  bench role (Linux, the distribution's) or the xcode role's wheels (a
  Mac) give its python3. An `sp2`, `sp3` or `motionmark` leg (a Mac) is
  `Tools/Scripts/run-benchmark --plan <plan> --browser minibrowser
  --platform osx --build-directory <products> --diagnose-directory
  <leg>/diagnose --output-file <leg>/result.json` at the plan's own count
  (its iterations restart the browser each), from A's checkout, in the
  logged-in session (pueued is its launchd agent), its JSON and
  upstream's screenshot of each successful iteration kept (the screenshot
  is why pueued has Screen Recording, the `screen capture` guard);
  Speedometer 3's plan names a moving branch, so its leg is given
  `--local-copy` of the bench role's pinned copy (`wk_speedometer3`), and
  every leg of both arms sees one revision with no clone over the
  network: alone `run-benchmark --read-results-json` of each leg's JSON
  is the result, in an A/B compare-results over A's legs and B's. Before
  it queues it reads the benchmark guards (micro's on a server: the
  products alone): a bad or unread one refuses,
  naming each and its remedy, through `barrier`, so `--force` crosses it
  and says so; one only time ends is waited for. An agent's session
  (WK_AGENT) may not force it. Past the guards it queues itself: a pueue
  task in the one group of builds and tests (`build`, one at a time, so
  pueue keeps them apart), `<ws>:bench:<suite>`, which is `wk bench`
  again with the words it was typed with; it knows itself by the group
  pueue gives a task (`PUEUE_GROUP`, the one variable of pueue's a task
  keeps). The task reads the guards at its start (the load and other
  tasks again every `wk_bench_poll`, then the rest and the uptime slept
  once to their computed end, up to `wk_bench_wait`) and after every
  leg, never during one (watching would be noise): one still bad at the
  start runs nothing; one bad after a leg, or another task that ran,
  voids that leg alone (the rest, load and uptime are then its own),
  whose outputs move aside (`void-<leg>/`), the waits are waited out
  again, the fixes run, and the leg is run once more; more void legs
  over the run than it has rounds end it NOT MEASURED (2026-12-17; two
  had, and a long run on tolken never survived its daemons), and a void
  leg's numbers are never the result. The cpu after a leg is each
  process's share of the whole leg (its cpu time over the leg's length),
  not a second's sample at the leg's end. `<ws>/build/bench/<n>-<suite>/` keeps `log`, `guards.json`
  (the start's reading and each leg's), each leg's upstream outputs
  (`1-A/`, `1-B/`, ...; micro's `micro/`), `result.out` and
  `summary.txt` (wk's lines, then upstream's result), printed last and
  by `wk bench <ws> --last`; an upstream command that fails ends it with
  the last 30 lines of its output and the file's path.
- `wk run <ws> -- <args>` and `wk test <ws> -- <tests and options>` run
  `Tools/Scripts` in the workspace for the preset built last (`--preset`
  names another); a test run is a task too. A jsc preset's tests are the
  whole suite, as upstream runs it; `--memory-limited` after `--` asks
  run-javascriptcore-tests for the smaller one, as any option passes through.
  With tests named after `--`, the stress and Mozilla collections alone are
  run, filtered to those names: the test programs (testmasm, testair, testb3,
  testdfg, testapi and the rest) are not. On a Mac the whole suite is run
  without `--no-build`: upstream's script builds the test programs first
  (`build-jsc`, the `jsc-all` target in the same CMake tree), with wk's job
  count. On Linux `wk build` of a jsc preset builds `jsc` alone too, and
  the whole suite first has CMake build `jsc-all` in the build's tree.
- `wk samply <ws> -- <args>` is `wk run` recorded by samply: the person asked
  for it ("just like wk run, but collecting a samply profile. It should give
  the profile url over the tailnet so it can be accessed anywhere until ctrl
  c kills the samply server"). The same program, of the same preset, is
  started by the server's pinned `samply record --save-only
  --unstable-presymbolicate`, in the container on Linux, which holds the wk
  home and so samply at the server's own path. The profile is the
  workspace's `build/profile.json.gz`, and what samply resolved of its
  frames is `build/profile.json.syms.json` beside it (the flag is samply's
  own word at the pinned version): the last ones are removed first, so what
  is left is this run's or nothing. On a terminal, when the program ends,
  `samply load --no-open --address <the server's tailnet address>` serves
  the profile, on the server itself, and prints profiler.firefox.com's URL, which names that address for the
  profile and for its symbols. ctrl-C ends the server and the command, and
  nothing is left running or listening.
  - **Without a terminal** (an agent's session, a pipe, a task) it records
    the same and ends: its last two lines of output are `profile <path>`
    and `symbols <path>`, and nothing is served, since no ctrl-C could end
    a server. That is how an agent profiles, from its own session in the
    workspace's container too, where the recording runs as `wk run` does:
    it reads the two files with a script of its own (the agents'
    instructions say how). Recording needs no terminal on either system.
  - **ctrl-C** while the program is recorded is the program's: wk does not
    end at it, samply saves what it recorded (measured on both systems) and
    the profile is served. Typed on the workstation, the command runs on the
    server under ssh's terminal, so the ctrl-C typed there reaches the
    server's wk and samply, and a terminal that goes away (a dropped ssh)
    hangs both up.
  - **The exit code** is `samply record`'s: on a Mac the program's own, on
    Linux 0 whatever the program's was (samply 0.13.1, measured). A recording
    that leaves no profile ends the command with samply's code, and nothing
    is served.
  - **An address, and plain HTTP,** because nothing else gives the browser
    both the profile and its symbols. Firefox Profiler takes symbols from the
    server its URL names only when that is an address of a private network
    (the tailnet's 100.64.0.0/10 among them), a name with no dot, or one of
    Mozilla's own hosts (`_shouldAllowSymbolServerUrl`): given the tailnet's
    HTTPS name, as `tailscale serve` would make one, it showed the profile
    and no symbols. And a browser lets an https page fetch plain HTTP only
    from such an address: Chromium asks once whether profiler.firefox.com may
    reach the local network, then fetches both (measured, 156, with the
    permission given beforehand); Firefox refuses it as mixed content while
    `about:config` has `security.mixed_content.block_active_content` true,
    and with it false has its own local-network check to pass (measured,
    153 ESR: `STATUS.md`). The tailnet's short name in place of the
    address (`http://moose:3000`), which the profiler would take, the same
    Chromium blocked as mixed content, and samply binds no name.
    The profile is at a path samply makes of a random token, served to
    whichever nodes the tailnet's policy lets reach the server.
  - **On Linux** the server outside the container has not the image's
    libraries, and answers the profiler from the symbols file. The kernel
    must let a user profile (`kernel.perf_event_paranoid` 1 or lower) and
    give them samply's buffer for each core (`kernel.perf_event_mlock_kb`
    1028 or more: at the kernel's 516 samply's mappings were refused on
    moose's 80 cores), both the samply role's; where it does not, the
    command is refused naming the stage, or, on a shared machine, its
    admins (buildbox4's is 3: nothing is recorded there).
  - **On a Mac** samply is handed a process's task port by a library it
    has dyld insert, which macOS strips from a system program's
    environment: so samply starts the program itself, its framework path
    set outside it, and never `run-minibrowser`, a script of the system's
    perl. jsc is the built jsc; the whole port is MiniBrowser.app's own
    binary with the environment `webkitdirs.pm` would have set (the
    framework paths and their `__XPC_` copies, which XPC hands the web
    processes), and samply's own `__XPC_` copies of its two variables put
    the web processes in the profile (GPU, Networking, every WebContent:
    measured on tolken). The app itself is sandboxed by its entitlements,
    and samply's library cannot register it from inside: it is started
    through the samply role's `unsandbox-exec`, which inserts a library
    that interposes the sandbox's entry and skips it, in the app alone.
    No `samply setup` is needed for a program samply starts.
  - **Serving needs a tailnet address,** asked for before anything is
    recorded. It is the source of the machine's route to the tailnet (a
    datagram socket connected to Tailscale's 100.100.100.100, which sends
    nothing), not `tailscale ip -4`: a workspace's container on Linux is in
    the server's network (upstream's `wkdev-create`) and has no tailscale,
    so typed in `wk enter` it serves on the server's address as outside (the
    person, 2026-12-04: "wk samply should work in containers"). A shared
    machine off the tailnet is refused, naming the way to record alone, and
    is given no samply.

## Where wk departs from upstream

wk runs WebKit's own scripts, as a person would from the checkout, and
departs from them only where this list says why. Whatever is not here is
upstream's: a departure that is not listed is a bug, and one whose reason no
longer holds is removed. The lines are in `lib/wk/webkit/`.

| Departure | Why |
| --- | --- |
| Job sizing: `NUMBER_OF_PROCESSORS` (Linux), `-j<n>` to `cmake --build` (a Mac's jsc, and Linux's whole jsc suite), `-jobs <n>` (Xcode) | WebKit's scripts size by cores alone, and a build sized so has taken a server down (Tasks). On Linux the count is in the environment alone: build-webkit makes it ninja's `-j` (`build-webkit`, where `NUMBER_OF_PROCESSORS` is defined), and it configures again whenever one of its arguments differs from the last build's (`shouldRemoveCMakeCache`). With `--makeargs=-j<n>` as well, a build with nothing to do took 20.5 s on moose after one at another count, and 2.2 s at the same count; without it 2.2 s either way. The count differs whenever the free memory does. Job counts themselves, cold `jsc-debug` on moose (80 cores): 64 jobs 164 s, 76 jobs 166 to 169 s, 80 jobs 167 and 170 s, 82 jobs (Ninja's own default) 171 s, peak memory 25 to 30 GB at each: the 1536 MB a job, which gives moose 76, stays |
| `WEBKIT_NINJA_LINK_MAX=1` | a job is budgeted as a compile; two gtk-debug links measured 5.5 + 4.2 GB |
| `-DCMAKE_Swift_NUM_THREADS=1` | one ninja job otherwise runs a swift-frontend per core |
| Release presets: `RelWithDebInfo`, `-O3 -g`, `DEBUG_FISSION=ON` | symbols for profiling and debugging (Tasks) |
| `-DDEVELOPER_MODE=ON -DUSE_VULKAN=OFF -DENABLE_THUNDER=OFF`, `CC=clang`, `--no-fatal-warnings` | a developer's build in the SDK image; each is an upstream option, and one that disappears upstream is removed here |
| `WEBKIT_OUTPUTDIR` per preset under the workspace's `build/` | the presets of one workspace never share a build directory; the scripts read it (`webkitdirs.pm`) |
| `--use-ccache` on Linux's jsc presets; `CCACHE_DIR`, and on Linux `CCACHE_SLOPPINESS`, `CCACHE_NOHASHDIR`, `CCACHE_DEPEND` | a ccache per workspace that hits across rebuilds (measured on moose: 777 of 777 calls cacheable, a clean rebuild all hits, the precompiled headers too). On a Mac the launcher sets the rest, and ccache is on unless refused. wk's own `CCACHE_BASEDIR` is gone: measured inert, since the SDK compiles the sources as `/sdk/webkit/...`. `CCACHE_DEPEND=true` is what upstream's launcher sets on a Mac and not on Linux (`WebKitCCache.cmake`): ccache reads the compiler's own dependency file instead of running the preprocessor a second time on a miss. Measured on moose at WebKit e2b43476ec88, cold `jsc-debug`, run alternately: 189.1, 189.9 and 189.1 s without, 175.5, 175.3 and 175.5 s with (14 s, 7%); a clean rebuild after it 58 s, 779 of 779 hits. What it costs: an edit that changes only a comment is compiled again (20 s) where the preprocessor's output used to hit (5.5 s). `CCACHE_PCH_EXTSUM`, which upstream's launcher sets beside it, did nothing here (175.3 s with `CCACHE_DEPEND` alone) and is not set |
| `-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=<tools>/lib/wk/webkit/webkit-fast-build.cmake` on Linux's jsc presets | JavaScriptCore is a shared library there, and every one of its compiles is ordered after `LLIntAssembly.h`, the end of a serial chain; the file links the object instead of the target. Measured on moose (80 cores, 76 jobs, WebKit 421dbcb42db4): no JavaScriptCore compile started before 121 s; cold `jsc-debug` 267 s to 188 s, cold `jsc-release` 461 s to 392 s; a clean rebuild on a warm ccache unchanged at 60 s. The file's second change, on Linux alone (a Mac is not measured, and the file leaves it as it was there): the commands that generate JavaScriptCore's sources (the `.lut.h` tables, the builtins) are scripts, yet CMake orders them after every WTF and bmalloc object, because their target links those; the file names the generated sources in a target of its own that depends on nothing, and CMake orders a command that several targets use after only what all of them depend on. JavaScriptCore's precompiled headers then start 4 s into ninja's run on moose instead of 35 to 38 s. Measured at WebKit e2b43476ec88, with `CCACHE_DEPEND` and `jsc` alone in both: cold `jsc-release` 351.1, 349.0 and 347.4 s without it, 329.8, 331.5 and 329.1 s with it, run alternately (19 s, 5%: the last compile, the bundle that holds `LiteralParser.cpp`, starts that much sooner); cold `jsc-debug` gains nothing that exceeds the noise (169.1 and 170.3 s without, 166.1 to 169.4 s with, building `jsc-all`), since there the serial LLInt chain ends the build either way. No object and no link line differs: a utility target is added and nothing else |
| A Mac's `jsc-debug` and `jsc-release`: `cmake --preset mac-dev-debug\|mac-dev-release -B <ws>/build/cmake-mac/<Debug\|Release>` where there is no `build.ninja` yet, then `cmake --build <that> --target jsc -j<n>`; not `build-jsc`, neither its default Xcode build nor `--cmake` | upstream's own CMake and Ninja build by upstream's own presets, which write `compile_commands.json` (xcodebuild's `--export-compile-commands` turns precompiled headers off; Xcode's debug build measured 467 s on a busy tolken where CMake's took 155 to 174 s). CMake is called directly because `build-jsc --cmake` builds `jsc-all`, the test programs with `jsc`, and takes neither a target nor `--generate-project-only`: 741 ninja steps where `jsc` is 648. Measured on tolken (M4, fanless) at WebKit 8457cc509074, ten jobs, typed in a shell into a directory Spotlight does not index, the machine rested 60 s before each cold build: `jsc-debug` cold 77.1 and 77.2 s by `build-jsc --cmake`, 66.4 and 66.1 s so; a clean rebuild on a warm ccache 27.8 to 28.7 s against 26.8 to 27.6 s, 431 of 431 hits; `jsc-release` cold 211.5 s against 172.1 s, warm 27.8 s against 26.9 to 27.4 s. The two configure alike (the caches differ in nothing that is built: 10.6 s of either cold total, CMake configuring the whole port), so the target is all of the difference: ninja's own time 67 to 68 s for `jsc-all` and 55 to 56 s for `jsc`. Configuring once is what `build-jsc` does too: ninja reruns CMake when its files change, and a build with nothing to do takes 0.3 s. The release preset is `-O3 -DNDEBUG -g` (upstream's `build-jsc --cmake --release` has no `-g`): the debug information stays in the object files, no dSYM is made, and lldb and atos read it there (measured before: 144 s cold without `-g`, 235 s with, 178 s with line tables alone, which show no variables or types). The tests and `jsc` are given the build's directory as `WEBKIT_OUTPUTDIR`, which the scripts take whole whatever built it |
| `-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=<tools>/lib/wk/webkit/webkit-fast-build.cmake` on a Mac's jsc presets | the file does two things to an unmodified tree. It writes the ccache launcher with the `ivfsoverlay` sloppiness: a public SDK's compiles pass `-ivfsoverlay`, and with WebKit's own launcher 0 of 503 were cacheable, with this one 503 of 503, all hits on a clean rebuild (measured building `jsc-all`; `jsc` alone is 431 of 431, and 27 s where the cold build is 66 s). And it links `LowLevelInterpreter`'s object file instead of its target, so that JavaScriptCore's compiles do not wait for `LLIntAssembly.h`: its first compile starts 17 s into ninja's run instead of 25 s, and a cold debug build with ccache disabled took 74.4 and 78.5 s with the file against 81.7 and 85.5 s without, run alternately (7 s, 9%). Either is removed when upstream does it |
| Linux's `jsc-debug` and `jsc-release` build `jsc` alone: `--makeargs=jsc` | as a Mac's do, and for the same reason. `--makeargs` is what build-webkit hands to ninja, which takes a target; without one the script builds everything: the test programs, TestWebKitAPI's two, MallocBench. Measured on moose at WebKit e2b43476ec88, 76 jobs, cold, the rest of the line the same: `jsc-debug` 158.5 and 159.8 s for `jsc`, 166.1 to 169.4 s (four runs) for `jsc-all`, which is `jsc` and the seven test programs, 174.4 s for everything; `jsc-release` 329.1 to 331.5 s against 348.8 s for `jsc-all`. 541 compiles in place of 779, and an edit relinks one program, not eight |
| `wk test` on Linux's jsc preset with no test named: `cmake --build <the build's directory> --target jsc-all -j<n>` first, with the build's ccache settings, then the script with `--no-build` as before | the whole suite starts with the test programs, which `wk build` no longer builds; `jsc-all` is upstream's own target for `jsc` and them (what `build-jsc` builds). CMake is called directly, in the tree build-webkit configured, as build-webkit itself calls it: the script's own build step is `build-jsc`, whose arguments are not build-webkit's, so it would configure the tree again without wk's CMake arguments (read in `webkitdirs.pm`, `shouldRemoveCMakeCache`; not measured). With tests named `jsc` is all that is needed and nothing is built |
| A Mac's jsc build, and its whole test suite, which builds, have the directories of the pinned `cmake`, `ninja` and `ccache` (`<wk home>/cache/cmake-<version>/CMake.app/Contents/bin`, `cache/ninja-<version>`, `cache/ccache-<version>`) on their `PATH`, after the system's | the three are not Xcode's, and a task's `PATH` is the system's alone. They are each project's own release at the version and sha256 in `group_vars/all.json`, not Homebrew's of the day: a build's tools do not change under a benchmark machine. Homebrew's bin and `/usr/local/bin` are no longer there, so `python3`, `ruby` and `perl` are the system's whatever Homebrew holds. In code, unproven on a Mac: the old tolken's builds were measured with Homebrew's cmake 4.1.2, ninja 1.13.1 and ccache 4.12.1, and CMake chose Homebrew's python3 there |
| A Mac's pueued is a launchd agent with `ProcessType` `Interactive` | a task is to run as the same command typed in a terminal does: under a plain agent every compile of a build ran at priority 20 and took about twice as long (Tasks) |
| `--validateOptions=1` on every `jsc` that `wk run` starts | a mistyped option is refused instead of ignored |
| `-DENABLE_WPE_PLATFORM=ON` on `wpe-release` | the WPE platform API, which the port's default leaves off |
| `wk test` on a jsc preset: `--no-build --no-fail-fast --child-processes=<n>`, and the tests named after `--` made into `--filter` | the build is `wk build`'s, sized; run-javascriptcore-tests takes no path, and ignores a bare word |
| `wk test` on a jsc preset with tests named: `--jsc-stress --mozilla-tests` before the `--filter` | a filter reaches the stress and Mozilla collections alone, and the script still ran its test programs first (testmasm, testair, testb3, testdfg, testapi and those after them): one stress test took 708 s on tolken's debug build, and 13 s with these. Naming the two collections is the script's own way to say that nothing else runs (`$specificTestsSpecified`), so a test program upstream adds later is skipped too; with no test named neither is passed and the whole suite runs |
| `wk test` on a Mac's jsc preset with no test named: `--cmake --makeargs=-j<n>` in place of `--no-build`, with the build's `PATH` and `CCACHE_DIR` | the whole suite starts with the test programs, which `wk build` no longer builds there. Without `--no-build` run-javascriptcore-tests runs `build-jsc` itself, which builds `jsc-all` in the tree `wk build` configured (it configures nothing where a `build.ninja` is): `--cmake` names the build system, which the script hands on, and `--makeargs` is the sizing. Measured on tolken: 94 steps and 16 s in debug after `wk build`, then testmasm starts. With tests named `--no-build` stays, since `jsc` is all they need |
| `wk test` on a full port: `--no-build --no-retry-failures --child-processes=<n>` | the build is `wk build`'s, sized; a failure is reported once |
| `wk run` on a jsc preset runs `jsc` itself, its libraries first on `LD_LIBRARY_PATH` (Linux) or `DYLD_FRAMEWORK_PATH` (Mac) | `run-jsc` always adds `--useDollarVM=1` and re-splits its arguments through a shell |
| `wk test` on a full port: software GL in the environment, and the named layout tests checked to exist first | a server has no GPU, and run-webkit-tests exits 0 for a path it cannot find |
| A task's environment is emptied to the system's `PATH` and a few of the login's variables | a login's `PATH`, or the `SDKROOT` Apple's `python3` exports, breaks WebKit's scripts (Tasks) |
| `git-webkit setup --defaults --merge` runs under the system's `PATH` | a login's newer `python3` finds no archives WebKit pins (Workspaces) |
| The checkout: cloned from the mirror with `--no-tags`, `origin` fetching `main` alone, commit-graph writing off | the measured fixes: tag negotiation, lock collisions (Workspaces) |
| The container: upstream's `wkdev-create` and `wkdev-enter`, with `--home <login's home> --shared-dir <wk home> --shell /bin/bash --no-pull`, then `podman update --memory --memory-swap --cpus` with wk's share; the first `wkdev-enter`'s tries given again while the container's log grows | `wkdev-create` takes no podman argument: the share is given after, and the ceiling of every container together is the user slice podman makes them under. `--no-pull` because the sdk role pulled the image the checkout names. Podman 4.9 or later, which the sdk role asserts (`wk_podman_minimum`; the person, 2026-12-04): before it `podman update` bounds the container's init cgroup alone, and `podman exec`, so every build, runs in the scope above it unbounded (devbox-arm64-2's 4.3.1). The home and the wk home at the server's paths, where Claude's and git's settings and the mirror are. The first entry waits for upstream's initialisation for as long as its log grows (the person, 2026-12-04: "Replace waiting with a check for forward progress"): a stalled one ends the command once its log has not grown for `wk_sdk_init_stall`, longer than its longest silent step (the chown of /opt/rust, 4.5 min on buildbox4). The image itself and the SDK's scripts are used unchanged |
| `wkdev-enter`'s additional flags: `--workdir`, `--env WK_WORKSPACE=<ws>` and a person's logins as `--env <NAME>` | the command runs in the checkout or the directory named, marked as a workspace's (the prompt, wk typed inside); a login reaches the container by name and is never on a command line |
| A command on a terminal in a container: `--env WK_SESSION=<wk's pid>` among the additional flags, and wkdev-enter run under a shell that, finding its terminal gone when wkdev-enter returns, ends every process so marked in the container (`podman exec`) | the terminal podman exec makes inside is not hung up when the person's goes: a dropped ssh left `wk samply`'s server listening in the container (the person, 2026-12-04: "Stop samply when drops"). A command that ends with its terminal still there leaves what it started, as a terminal would |
| A workstation's `claude` is a launcher in the wk home's `bin`, not Claude Code's own link in `~/.local/bin`: it execs the pinned binary under `env`, with the login variables unset and the variables `wk ai claude` sets (the injector as proxy, its CA, the placeholder login's directory, `DISABLE_AUTOUPDATER=1`) | the claude.ai login never rests on the workstation and nobody signs in there; the variables are that one process's, since a proxy exported in the login shell would send all of the workstation's HTTPS through the controller, and `~/.claude/settings.json` is the person's own file, whose `env` block was not shown to give Claude Code its proxy, CA and login directory at start-up; the pin is the fleet's, so it does not update itself |
| A push to GitHub over HTTPS through a credential helper, and the logins as `git-webkit`'s `<HOST>_USERNAME`/`_TOKEN` variables | no credential at rest on a server (Credentials); `webkitcorepy`'s credentials read those variables before its keyring |

## Shared machines

A shared machine is a box wk borrows and others use too (`buildbox4`). wk
supports building, running, testing, pushing, `git-webkit pr` and agents there,
and is respectful: a bounded share of the machine, nothing of the person's
left at rest, nothing of the person's another user of the machine can read
(they can use the claude.ai login through the injector's port, below), and
nothing done that changes the machine for them.

- Its conf is `kind=linux` with `gateway=<host>:<port>`, the ssh gateway it
  is reached through (it is off the tailnet), and `memory` and `cores`, wk's
  share. It is never installed: it is set up, checked and used as it is.
- The controller reaches it by ssh through the gateway with a key of its own
  (`~/.ssh/id_wk_shared`); a person authorises that key once, on the gateway
  and the machine, and `wk machine setup` says so until they have. Each setup
  authorises every workstation's key there too, for the person and Zed.
- **Its host keys.** No tailnet vouches for it or its gateway, so ssh takes
  each one's key on first contact (`accept-new`) and never replaces it. The
  ssh config asks the tailnet for neither name, the tailnet knows neither
  where wk's own ssh line asks, and the machine itself is not given the
  config. A changed key is refused, and is an
  alarm: a person asks the machine's admins whether it was reinstalled,
  checks the new fingerprint with them, then removes the old line on the
  controller and each workstation (`ssh-keygen -R <machine>`,
  `ssh-keygen -R '[<gateway>]:<port>'`).
- **The tunnel.** A systemd user unit on the controller,
  `wk-tunnel-<machine>`, holds `ssh -N` with two remote forwards: the
  Unix socket `<wk home>/run/api.sock` on the machine, which ssh makes
  0600, to the API's own socket for that machine
  (`<wk home>/run/api-<machine>.sock` on the controller); and the machine's
  own `127.0.0.1:<injector port>` to the injector. The socket is the API's
  asker: it cannot be spoofed by another machine, and no other user of the
  shared machine reaches it. The injector's port every user of the machine
  reaches: they can use the claude.ai login through it, never read it (the
  person, 2026-12-03: its users are trusted).
- **When the tunnel is down**, the unit starts it again every 15 s, removing
  the sockets a dropped connection left first; it is enabled under the
  controller's lingering login, so it comes back with the controller. A
  forwarded connection reaches the API's socket and the injector only when
  it is made, so neither needs to run before the tunnel. Meanwhile `wk ai
  claude` on the machine refuses to start (`--force` crosses it), `wk enter`
  opens a shell without the logins, and each names where to look:
  `systemctl --user status wk-tunnel-<machine>` on the controller. `wk doctor`
  asks the injector through the tunnel there, and reports each tunnel's unit
  on the controller. An agent's proxy is the forwarded port, so it works
  again once the tunnel is back, with nothing done in its container.
- **Agents.** Every container is in the host's network (upstream's
  `wkdev-create`), so an agent's proxy is the machine's
  `127.0.0.1:<injector port>`, the tunnel's forward.
- **Nothing of wk's reaches the machine's other users:** the user's own
  units, slice drop-in and podman socket, and containers under the user's
  share. `wkdev-create` and `wkdev-enter` are used as upstream intends, their
  own system steps theirs (the person, 2026-12-04: "Trust in upstream
  wkdev"); wk reads nothing before them, and what fails is reported with
  its output.
- **A shared home.** Several machines may mount the same home (buildbox2, 3
  and 4 do), so its `~/.config/systemd/user` is theirs alike, and a unit one
  machine's setup enabled is started by every one whose user manager runs.
  Every user unit wk installs (`wk-pueued`, the controller's `wk-api`,
  `wk-injector` and `wk-tunnel-<machine>`) carries systemd's
  `ConditionHost=` with the name of the machine whose setup wrote it (its
  `gethostname`, Ansible's `nodename`), and upstream's `podman.socket` is
  given the same in a drop-in (`podman.socket.d/wk.conf`): each starts on
  that machine alone. One path for every machine; where the home is a
  machine's own the condition is simply true. The `user.slice` drop-in is
  left without it: a slice whose condition failed would be worse, and on
  another machine its limit bounds only the person's own processes.
- **No benchmark** runs there (the person, 2026-12-04: "Ab tasks won't
  happen on shared boxes"): `wk bench` is refused, `wk doctor` has no
  benchmark row, and the setup gives it no bench role.
- **A person's credentials** are as on every server (Credentials): the
  session's memory alone. `wkdev-enter` takes them by name, never on a
  command line, which every user of the machine can read.

## Credentials

- On the controller, each is a file `~/wk/secrets/<name>`. `wk key set
  <name>` writes one from stdin, checked by its rule. `wk key ls` lists the
  names. `wk key check` runs each one's live probe, which writes nothing.
- The names: `github-user`, `github-token` (classic, `public_repo`: what
  `git-webkit` and `gh` use, and what a person's push to a fork goes with),
  `igalia-gitlab-token` (a personal access token of gitlab.igalia.com,
  scopes `read_repository` and `write_repository`: what a person's clone,
  fetch and push there go with; GitLab takes any user name beside it),
  `bugzilla-user`,
  `bugzilla-password`, `litellm-key`, `claude-login`, `tailnet-auth-key`,
  `tailnet-api-key`, `wifi-ssid`, `wifi-psk`, `bmc/<machine>/user` and
  `bmc/<machine>/password`, `mac/<machine>/password` (a Mac server's
  account's, which its setup has it log in with by itself: Installing a Mac
  server), and `sudo-password` while a system being replaced asks for one.
- What a server holds, under `secrets/`: `env.sh` alone, which holds no
  secret. It configures git's credential helper for each host, which answers
  an HTTPS remote with the session's token, and with nothing in a shell that
  has none (an agent's, or one `wk enter` did not open: a plain ssh), where
  it first says so and names `wk enter <ws>`: git's own words for the
  refusal name nothing. It rewrites no address: an ssh remote goes with the
  key the shell's ssh agent holds. An interactive shell's rc sources it, and the rc is a
  link into the checkout (Provisioning): no line in a dotfile names it.
  pi's `litellm-key` sits in `~/.pi/agent/models.json`.
  A Mac server also holds its own account's password, in root's
  `/etc/kcpassword`, which logs it in by itself: the person decided so, and
  it holds nothing sensitive.
- **Who is a person** is proven by their ssh agent. wk's line from the
  workstation or the controller forwards the person's ssh agent to a server
  for a command that asks for the logins (`wk enter`, `wk new`, `wk sync`:
  decl's `logins`), on a connection of its own (a shared connection forwards
  the agent of whoever opened it, which could be the person's, to a later
  command of an agent's), and only from a process that has one; every other
  connection of wk's says `ForwardAgent=no`. The workstation's ssh config
  forwards it into a workspace's container (`wk-<ws>.<server>`, Zed's
  connection) and to the servers (a person's own `ssh moose`), so Zed's
  terminal proves the person too. On the server, `wk enter` asks the API for a
  challenge (`GET /challenge`: random, for that server alone, one use, 60 s),
  has the forwarded agent sign it with the git hosts' key (`ssh-keygen -Y
  sign`, namespace `wk-logins`), and sends the signature with `POST
  /logins`; the controller verifies it against the key's public half in its
  `~/.ssh` (`ssh-keygen -Y verify`). A session with no ssh agent, or one
  whose agent lacks the key, is given nothing and says why. An agent's
  session is started without `SSH_AUTH_SOCK` (`wk ai`, and the
  workstation's `claude`), and a task's processes never had one.
- **A person's credentials.** Every `wk enter` asks the API's `POST /logins`
  and gives the shell the logins (`github-token` and the Bugzilla login, as
  `git-webkit` and `gh` read them) as its environment, which `wkdev-enter`
  takes by name (podman exec's `--env <NAME>`). Nothing is written: they
  leave with the shell. An agent's
  session (`WK_AGENT`) is given none. A running agent could read the shell's
  environment, so `wk enter` says so and goes on, naming every agent on the
  server, not only the workspace's: what keeps a login from an agent is that
  it is never given one, not the container. The agent is the person's user,
  with the home and wk's checkout writable, and upstream's container gives
  it the host's session bus and podman socket (`systemd-run --user` and
  `podman-host` reach the host from inside: measured on moose, 2026-12-03).
  What upstream's host pid namespace does not open: a process's environment
  in another container, or on the host, is refused to a container even
  under its sudo (each container is a user namespace of its own; measured).
  The claude.ai login is never on a server, and GitHub's token is
  `public_repo`.
- **Zed.** Of all Zed runs on a server, the terminal a person types in holds
  the logins and nothing else does. The shell's rc makes it so, with no file
  of Zed's in the checkout and no setting: an interactive shell with no
  command, on a terminal, marked `ZED_TERM` (Zed marks its terminals so),
  started under `ws/<name>/src` and not entered yet (`WK_ENTERED`, the mark
  of the shell `wk enter` opens), runs `wk enter <name>` and ends with it, so
  the terminal holds what `wk enter` asked for, in memory alone. On Linux
  Zed is in the container already (`wk zed` opens `wk-<ws>.<server>`,
  Workspaces): its session there has the container's environment and the
  workspace's mark and no login, and `wk enter` typed in it, by the rc, is
  the shell that has them. Zed's tasks (a shell given a command, `-i -c`),
  its language servers and its git integration (started from an environment
  Zed reads with `-l -i -c`, on no terminal, unmarked) are that session's
  own processes with no login, the container's on Linux and the Mac's on a
  Mac: a fetch works there and a push is refused with the helper's words. A
  terminal opened in a subdirectory starts at the checkout's root. A `wk
  enter` that ends in failure (the workspace not made, the container not
  starting, or the shell's own last command) says so and leaves the shell it
  was typed in, which holds nothing. `wk ai` typed in the terminal starts
  the agent under `env` with every login variable unset, so the agent holds
  none and its push is refused by name; what it could read of the person's
  shell is as above.
- **The workstation** holds the same logins at rest: its setup writes
  `secrets/env.sh` (0600, in a 0700 directory) with each login the controller
  holds exported under the name `git-webkit` and `gh` read it by, and the
  server's git configuration after them. An interactive shell's rc sources
  it, so `git push`, `git-webkit pr` and `gh` work in any checkout there with
  no command of wk's and no controller. A changed credential reaches it at
  the workstation's next setup.
- There are no push keys at rest: the session's token pushes to the forks
  (HTTPS remotes), and a push to an ssh remote goes with the person's own
  agent, forwarded for the command.
- **A git host is one entry.** The hosts wk holds a login for are a table
  in `lib/wk/creds/rules.py` (`HOSTS`): GitHub, and Igalia's GitLab
  (`gitlab.igalia.com`, ssh on port 4429). An entry is the host's name, where
  it serves git over HTTPS, the port of its ssh address when it is not
  ssh's own, its token's name in the store with how it is checked, the
  session's variables that hold it, and the same for an account's name
  where the host or its tools want one (GitHub's; GitLab validates none).
  Everything wk does for a host is derived from its entry: the addresses
  `wk new` accepts (its ssh forms and its HTTPS one, each the origin as
  typed), the credential helper in `env.sh` and on the git line that clones
  and fetches, where a person registers an ssh key and what its token reads
  (said when a clone is refused),
  the variables `wk enter` gives a session and a workstation's `env.sh`
  exports, those `wk ai` unsets, and what `wk key set` and `wk key check`
  store and probe. No other code names a host. Adding one is an entry
  there, `wk key set` of its names on the controller, and a setup of each
  machine for its `env.sh`. Bugzilla is no git host, and its login stays
  beside the table.
- The injector is a forward proxy on the controller, reachable only on the
  tailnet. For Claude's hosts it terminates TLS with its own CA and replaces
  the placeholder with the real login, which it alone refreshes. Every other
  host is tunnelled untouched. The proxy is Claude Code's own: the shell
  commands a session runs (a `git fetch`, a download) source `claude-env.sh`
  first, by Claude Code's `CLAUDE_ENV_FILE`, which unsets it, so they reach
  the network from the machine itself and not through the controller's
  uplink. Nobody logs in to Claude on a server while
  the injector serves; when it cannot, `claude` typed by hand is the way
  through (Agent sessions).
- **The person's `claude` on the workstation** goes through the injector
  too: the workstation is given the same pinned Claude Code, the injector's
  CA and the placeholder login, and `claude` on its `PATH` is a launcher that
  starts the pinned binary with the environment `wk ai claude` gives an agent,
  for that process alone (the login shell exports no proxy). No claude.ai
  login rests there and nobody signs in in a browser. `claude-direct` beside
  it is the person's own (the person, 2026-12-21: no special case for the
  workstation, but a command to run Claude Code unstripped): the pinned
  Claude Code with the shell's environment as it is, the logins and the ssh
  agent kept, and no injector, for when the controller is down or the person
  wants it so; its `/login` rests in `~/.claude/.credentials.json` until the
  workstation's next setup.
- **Logging in to Claude again** is a routine, every few weeks, and one
  command typed on the controller: `wk key login`. Claude Code's own `auth
  login --claudeai` runs there, the agents role's pinned one (the controller
  role installs it under `cache/`, for this alone: no agent runs on the
  controller), in a scratch directory of 0700 under the wk home that is
  `CLAUDE_CONFIG_DIR` and `CLAUDE_SECURESTORAGE_CONFIG_DIR`. The person opens
  the URL it prints and pastes the code back. The login it writes is checked and stored as `wk key set
  claude-login` stores one, the scratch directory is removed whatever happens,
  `ansible/login.yml` (the controller role's delivery alone) gives it to the
  injector, and one request through the injector that needs the login (the
  placeholder's, for Anthropic's model list, trusting the injector's CA) proves
  it: `claude-login: ok, ...`. The real login is never on a server, and the
  store holds the one copy at rest. Without a terminal it needs a person (4).
- The login is delivered only when it is new to the injector (its digest is
  not the one delivered last) or the injector holds none, so a later setup
  leaves the injector's refreshed login alone. The injector reads its file at
  each request: no restart, and the refusal of the old login holds back
  nothing of the new. Servers keep their placeholder, so running agents work
  again with nothing done on any server.
- **When to log in again** is known as far as Claude Code knows it: it writes
  `refreshTokenExpiresAt` into the login (the token endpoint's
  `refresh_token_expires_in`, or 30 days from the login when the endpoint
  gives none), and the injector keeps it, or takes a refresh's new one, as
  Claude Code does. The injector's state, and `wk doctor`'s injector row with
  it, says the days left; three days before the end (when Claude Code itself
  starts to warn) the row is missing and names `wk key login`, typed on the
  controller. When the login is refused, ends or is missing, the injector says
  so in its state and in the 401 it answers an agent's request with.

## Agent sessions

- `wk ai claude|pi <ws>` on a server starts the agent in the workspace
  (inside the container on Linux, where it has upstream's sudo with no
  password, as a person's shell there has: the person accepted it), its
  session marked `WK_AGENT` and every
  login variable unset, so one started from a person's shell inherits none.
  It runs with Remote Control on, named after the workspace, the injector as
  its proxy and its CA trusted. It asks the controller for nothing: there is
  nothing on the server to take away. On a shared machine `wk ai claude`
  first asks the injector through the tunnel, and refuses to start when it
  does not answer (Shared machines). The words after `--` are the agent's; given any, it runs
  without a terminal too (`-- -p <prompt>`).
- **When the injector cannot serve** (Claude changed its OAuth, the injector
  or a tunnel is down), the way through is Claude Code typed by hand, with
  no option of wk's: `wk enter <ws>`, then the pinned `claude` (or any other)
  with the injector's variables unset, and `/login`. That login rests in
  Claude's own place on the server (`~/.claude/.credentials.json`, the login
  keychain on a Mac), which no server otherwise holds: `wk doctor` names the
  file, and `wk machine setup <server> --stage credentials` removes it. The
  person's own keychain item on a Mac is never touched: a Mac server may be
  the person's own Mac too.
- On the workstation `claude` is the person's own, not an agent session of
  wk's: typed at the command line, in any directory, with Claude Code's
  normal permission prompts. It is given no login variable, and none of an
  agent's instructions, settings, `WK_AGENT` mark or Remote Control. When the
  injector does not answer (the controller is down, and Claude is what would
  recover it), `claude` says so and starts the same pinned binary without the
  injector's variables and with its updater off, and `/login` signs it in; the
  login rests in `~/.claude/.credentials.json`, which
  `wk machine setup <workstation>` removes, and the next `claude` once the
  injector answers goes through it again. The setup also removes a second
  Claude Code that its own updater installed (the pinned one started by
  hand updates itself into `~/.local`, behind `bin` on `PATH`): its link in
  `~/.local/bin`, when it points into its copy, the copy, its staging and
  its locks. When the injector answers but
  cannot serve (its login refused), `wk key login` on the controller is the
  way, typed over ssh.
- An agent's instructions say to build, run and test WebKit through `wk`,
  which is what sizes the jobs, and that a workspace of another repository
  is built with that repository's own tools, sized by the agent. The kernel
  enforces wk's share whatever an agent runs in its container.
- Claude Code is pinned and fetched once per server. pi is set up on every
  server too, with no package of a package manager's: node is nodejs.org's
  official tarball, pinned and checksummed like pueue's binaries and
  unpacked under `cache/node-<version>/`; pi is installed from npm by that
  node at its pinned version, under `cache/agents/pi/<version>/`, so a new
  pin is installed at the next setup and `wk gc` reclaims the earlier one;
  `wk ai pi` runs it with that node's `bin` first on the session's
  `PATH` (in the container too, where the wk home is at the same path). pi
  answers once the controller's conf has `litellm_url` and the controller
  holds `litellm-key`: its `models.json` is delivered then, and expected by
  `wk doctor` only then.

## Provisioning

All of it runs on the controller, typed by the person.

- `wk machine setup <server>` runs
  `ansible-playbook -i ansible/inventory.py --limit <server> ansible/site.yml`
  and returns its exit code. `--stage <role>` adds `--tags <role>`;
  `--dry-run` adds `--check --diff`. The same line typed by hand does the
  same.
- **The controller runs unbounded.** wk puts no memory cap on it: every
  playbook runs as the line typed by hand, and the injector, the API and each
  tunnel are plain user units in no slice of wk's. Its VM is sized for what
  it runs (a setup, Claude Code's installer, `wk key login`), and the host
  under it protects itself, reserving the VM's memory with no overcommit. The
  API closes an asker silent for 30 s.
- The inventory is `machines/*.conf`: a host per machine (a workstation too), a group per kind,
  each conf literal as `wk_<key>`, this checkout's commit. A remote machine
  is no host and in no group: every host's `wk_remotes` names each with its
  conf's `user`, `host` and `gateway`, as `wk_users` and `wk_gateways` name
  the fleet's logins and the shared machines' gateways.
- Roles: `wk` (with the shell's startup files, on every machine, and the ssh
  config that asks the tailnet for host keys, on every machine on the
  tailnet; the controller is given both), `pueue`, `mirror` (`wk sync`, at
  every setup), `sdk` (Linux), `agents` (the pinned Claude Code, the pinned node, the pinned pi and
  Claude's configuration), `credentials`
  (servers: `env.sh`, the injector's CA, the placeholder login, pi's models
  when the controller's conf has `litellm_url`, and no claude.ai login at
  rest),
  `xcode` (Mac: macOS itself at its pinned version, the pinned cmake, ninja
  and ccache, Xcode, the Mac's own state, and pyobjc for the user's python3, pinned by digest, which
  upstream's `run-benchmark` imports), `controller` (websocat, the agents role's pinned Claude Code
  for `wk key login`, the injector and the API, `wk serve`),
  `gateway` (a shared machine: the controller's key and ssh config for it,
  its tunnel unit, and the controller's and each workstation's key authorised
  on the machine and its gateway),
  `samply` (a workstation and every server on the tailnet: the pinned samply
  under `cache/`, linked into `bin` and asked its version, and on Linux
  `kernel.perf_event_paranoid` at 1, which the kernel needs before a user
  may profile their own processes, and `kernel.perf_event_mlock_kb` at 1028,
  the buffer samply maps for each core: root writes both for the kernel's
  next start, and tells the running kernel each only while it is stricter),
  `workstation` (the pinned Ansible the tests run, with `ansible-playbook`
  and `ansible` linked into `bin`, Zed by its own per-user installer, the person's Zed settings
  and keymap, their GNOME settings, merged into their own dconf as them over
  their session's bus and left for the next setup when nobody is logged in,
  Nextcloud's client from apt, whose account is theirs to sign in to, the
  person's `claude` through the injector (the
  agents role's pinned Claude Code and the credentials role's CA and
  placeholder login, by those roles' own task files, a launcher in `bin`, and
  no claude.ai login at rest; none of the agents' instructions or settings),
  an ssh `Host` per machine with its conf's `user`, an ssh `Host`
  per remote machine with its conf's `user`, `host` (`HostName`) and
  `gateway` (`ProxyJump`), an ssh `Host wk-*.<server>` per Linux server
  reaching a workspace's container through it (`ProxyCommand wk sshd`,
  Workspaces), its own key
  and the shared machines' ssh config, their git settings, the packages
  JavaScriptCore builds with from apt, their own checkout `~/src/WebKit`
  from the seed's mirror (Workspaces), their GitHub and Bugzilla logins in
  `secrets/env.sh`, and no sleep:
  logind refuses every suspend, the one mechanism, since asleep it leaves the
  tailnet and ante's S3 did not come back from an idle suspend).
- **The shell's startup files** are links on every machine (the controller,
  a server, a shared machine, a workstation): `~/.profile`, `~/.bash_profile`
  and `~/.zprofile` to `shell/profile`, and `~/.bashrc` and `~/.zshrc` to
  `shell/rc`, both among the `wk` role's files in that machine's checkout. A
  setup's new commit is so every shell's next start; a file already there is
  replaced, and nothing is ever appended to a dotfile. `profile` is POSIX sh
  (dash reads `~/.profile`, which is how `sh -lc` finds `wk` on a
  workstation) and sets `PATH` alone: the wk home's `bin` first, then
  `~/.local/bin`, then Homebrew's on a Mac, each once however shells nest;
  an interactive bash then reads the rc, as zsh does by itself. `rc` is the
  person's interactive shell, bash and zsh alike: `env.sh` where there is one
  (Credentials), a `TERM` the machine knows, zsh in place of an interactive
  bash where there is one (`NO_ZSH=1` stays in bash), history, keys and the
  prompt. In a shell that is not interactive neither prints, fails or changes
  a status: wk runs every remote command in a login shell, and
  `wk enter <ws> -- <command>` is one. A setup asks no login shell for its
  `PATH`: every role runs under one declared in `site.yml`, the wk home's
  `bin`, a workstation's `~/.local/bin`, then the system's directories. While a checkout is
  missing the links dangle, and every shell starts without them, silently.
- `wk machine save <workstation>` runs `ansible/save.yml`, which fetches the
  person's Zed settings and keymap and their GNOME settings (`dconf dump /`,
  less what the role's `filter.awk` drops as one machine's or one moment's)
  from the workstation into the role's files in this checkout; committed and pushed, every later setup writes them back.
  The controller's checkout pushes with the stored `github-token`, which a
  git credential helper of that checkout alone reads from its file.
  Every setting and workaround of a workstation lives in the role, so a setup
  re-applies all of it. Every task is idempotent: a second run reports
  nothing changed.
- A server fetches exactly the controller's commit from the repository's
  public URL. Uncommitted changes, and a commit on no remote branch, are
  barriers.
- `wk machine setup` installs nothing on a server with a package manager: a
  fresh install put every package there, and what is absent is named. A
  workstation, which a person installed, gets its few packages from apt.
- `wk machine check <server> [--from <workstation>]` runs `ansible/check.yml`:
  on the server, a workspace `check-<time>` is made, a dry run of `wk rm` and
  `wk new` changes nothing, a workstation's command is refused, a workspace
  of another repository (wk's own, named by its ssh address) is made, is
  that repository's checkout with `origin` alone, is fetched, refused by `wk
  build`, pushed from as a person's dry run and removed, the
  workspace's container is bounded by wk's share, a build killed while it
  compiles ends whole, the workspace is built with each of the
  server's check presets (`jsc-release` everywhere, `mac-release` on a Mac),
  `jsc` runs a line, Claude answers a prompt through the injector, an agent's
  shell is refused a push and a person's dry-run push to an HTTPS remote goes
  through with the session's token, git-webkit has set the checkout up, the server
  holds nothing but `env.sh` under `secrets/` and no claude.ai login, `git pull` is GitHub's main,
  the checkout has its four remotes each fetched, one
  JSC stress test passes, the upstream tools typed by hand work (A way
  through: `run-javascriptcore-tests` told where wk's build is, `git-webkit
  --help`, the pinned `pueue status` under wk's config, and on Linux
  upstream's `wkdev-enter` in the workspace's container), and the workspace is removed. `--from` types every
  step on the workstation through wk's line (`wk --on <server> -- <step>`), as the person there does, and adds its
  own: `wk ls` names the workspace, a workspace's command typed there runs
  on the server, `wk zed` would open it, the workstation's `claude` answers a
  prompt through the injector, it never suspends, and it has nothing to
  reclaim. It is the
  end-to-end proof that a fresh server, with today's WebKit and today's
  distribution, works. Its exit code is the playbook's.
- Renewing a server is three commands typed together:
  `wk machine install moose --yes && wk machine setup moose && wk machine check moose`.
- `wk doctor` reports each thing a machine needs as ok, missing or unknown,
  with the command that fixes it; on the controller and each server on the
  tailnet, `host keys`: an OpenSSH of 8.5 or newer whose config asks this
  checkout's `known_hosts.py`. `wk gc` reclaims what loses no work.
- A server's `wk doctor` begins with the benchmark guards (`lib/wk/bench/guards.py`,
  one table, PLAN.md Track K), which `wk bench` reads before it queues: on a Mac
  the lid, the session at the screen (logged in, unlocked), `screen capture`
  (whether the session's pueued may record the screen, which run-benchmark's
  screenshot of each run needs and macOS's TCC asks of the task's pueued: a
  one-shot task's `CGPreflightScreenCaptureAccess`, which raises no panel;
  read for the browser suites, not the shell's; where it is missing, a Mac's
  setup asks once by a one-shot task's `CGRequestScreenCaptureAccess`, whose
  panel a person answers), `accessibility` (whether pueued may use the
  Accessibility API, which dismissing notifications needs: a one-shot
  task's `AXIsProcessTrusted`, no panel; where it is missing the setup
  asks once by a task's `AXIsProcessTrustedWithOptions` with the prompt,
  the bench role's accessibility.py, whose panel a person answers),
  `panels` (no notification, alert or system panel on screen: a one-shot
  task lists the windows through CoreGraphics and names each, above the
  desktop, of an agent rather than a regular application or above normal
  windows, but the menu bar's, the Dock's and MiniBrowser's, whose image
  alone shows a pixel; read for every suite, a banner's animation being
  WindowServer's and the cpu's whatever runs; its `fix`, the bench role's
  dismiss.py as a task, performs every "Close" or "Clear All" action under
  Notification Center's windows through the Accessibility API and says
  what it closed, and nothing of another process: a consent panel or an
  alert stays a person's; the person, 2026-12-04: "Notifications must be
  dismissed automatically, and we must stop runs when we detect them",
  the stop being the task's own rule, a leg read bad after it void), `windows` (no
  other application's ordinary window on screen: the same task's list, printed
  before the Screen Recording preflight as it needs no image, names each regular
  application's window at the normal level but MiniBrowser's, which the panel
  lines skip on purpose; tolken, 2026-12-11: Safari's window, opened by `open` a
  second after an agent published an Artifact page, covered MiniBrowser's, macOS
  reported it occluded, WebKit stopped requestAnimationFrame and a PGO
  collection of Speedometer 3 hung twice until the harness's timeout,
  tolken, 2026-12-11; its `fix` hides each such application through
  NSRunningApplication, which the person undoes, and quits nothing; a leg read
  bad after it is void as under a panel), the charger, Low
  Power Mode, the thermal pressure (powermetrics), the display at the
  setup's brightness with automatic brightness off (`wk_display_brightness`,
  DisplayServices; a guard wk puts right itself, its `fix`: a benchmark's task
  runs the setup's `brightness.py` at its start, logged and kept in
  guards.json, then reads it, and `wk bench` does not refuse it before
  queuing but says "wk sets it at the start"), Time Machine (no destination, or
  automatic backups off: a backup during a leg is its disk and cpu), Spotlight and the software-update preferences, the
  uptime past Apple's update scan; on any
  server the load, the rest since the last build or test pueue lists ended,
  no other task, and no process above a share of a core. A guard only time
  ends (uptime, load, rest, another task) is `waits`, not missing: doctor's
  exit code does not count it and `wk bench` does not refuse it. A busy
  process read while a task of wk's runs is `waits` too (K10): a build's
  compilers end with it, and the benchmark's task, queued behind it, reads
  the cpu again at its start, where one still busy runs nothing. Which task
  started a process is not read (a process tree per system), so a busy
  process of no task's typed beside a build is named at the start, not
  before queuing. **A benchmark's task owns the machine** (K22; the
  person, 2026-12-04: the planner locks other tasks out): while one runs
  on a server, a command declared `runs` (one that starts a process on
  the machine itself, not a task: `enter`, `run`, `samply`, `ai`, `new`,
  `sync`, `doctor`) is refused by the dispatcher naming the task, a
  barrier `--force` crosses; a build, test or benchmark typed meanwhile
  is a task, queued behind it in the one group, and `wk status` reads.
  Where the task queue does not answer nothing runs, and nothing is
  refused. The
  constants are pins in `all.json` (`wk_bench_*`).
- Nothing accumulates. A pin names a path in `cache/`, and `wk gc` reclaims
  every entry beside one, at any depth (an earlier Claude Code, pi, node,
  websocat, samply, a workstation's Ansible, Ubuntu image, Xcode or a Mac's cmake, ninja or ccache). Each lane pins what its roles
  install on that kind of machine and nothing else. `wk machine setup` ends
  with `wk gc --yes` on every machine it sets up: the controller, a server
  and a workstation. `wk rm` removes the workspace's ended tasks
  and their logs, and what Claude Code keeps of its checkout; `wk gc` takes
  the same of a workspace that is gone. Both leave a build or test that
  ended less than a benchmark's longest rest ago (K11): the rest guard reads
  pueue's list alone, so removing a workspace never shortens the rest, and
  `wk gc` takes it once it is older. The `sdk` role
  removes every image but the pinned one that no container uses. The install
  forgets its bridge's job. A server holds no credential of a person's.
- A machine is one `machines/<name>.conf`: `kind` (`workstation`,
  `controller`, `linux`, `mac`, `remote`) and literal values. Code never
  names a machine. The file's name is the machine's lowercase short hostname,
  which is also its tailnet name.
- A remote machine's conf is `kind=remote`, `user=` (ssh's `User`), and
  where they apply `host=` (ssh's `HostName`, when it is not the file's name)
  and `gateway=` (ssh's `ProxyJump`). The file's name is the `Host` a person
  types, and no template names one. `wk machine ls` lists it;
  `wk machine setup`, `install`, `check` and `save` of one are refused saying
  what it is, no command of wk's runs on one, and the API answers one
  nothing. A gateway is a `Host` some other block writes: Igalia's is the
  shared machines' block's, from `buildbox4`'s `gateway=`.

The controller itself is set up by hand once, from Ubuntu: `sudo apt install
ansible git xorriso qemu-utils`, `sudo tailscale set --accept-routes` (the
BMCs are behind tailnet subnet routes), `websocat` pinned in
`group_vars/all.json`, a clone of this repository at `~/wk/tools`, `~/wk/bin`
on `PATH`. Then `wk machine setup alce` runs the `controller` role there,
whose links to the shell's startup files keep `~/wk/bin` on `PATH`. Its `secrets/` is the one
copy of every credential; it is backed up by the person.

## Installing a Linux server

A server's operating system is installed from nothing, unattended, through
its BMC. The installer is Ubuntu's own (autoinstall: subiquity and
cloud-init), and every other part is a tool that exists: `xorriso` puts the
one file into Ubuntu's image, `qemu-nbd` serves the image, `websocat` carries
it to the BMC, `community.general`'s Redfish modules set the boot, and the
tailnet's API says when the new system has joined. All of them run on the
controller. The BMC is OpenBMC.

- `wk machine install <server>` asks once, then runs
  `ansible-playbook -i ansible/inventory.py --limit <server> ansible/install.yml`
  and returns its exit code. `--dry-run` adds `--check --diff`. `--rehearse`
  adds `--skip-tags wipe`: the image is made, attached, seen from the running
  server as a USB disk and detached, and nothing boots.
- It refuses a machine with no `bmc=`. A server that holds a workspace is a
  barrier. A server that does not answer is installed: that is what a
  machine being reinstalled usually does.
- The image: Ubuntu's pinned live-server image for the conf's `arch`, with
  `/autoinstall.yaml` added and each kernel command line ending
  `autoinstall fsck.mode=skip --- console=<the conf's> console=tty0`.
- The media: OpenBMC's virtual media is a websocket, `wss://<bmc>/vm/0/0`,
  behind which the BMC runs an NBD client. The controller runs `qemu-nbd` on
  the image, on a Unix socket, and `websocat --binary` between the two, again
  whenever the BMC closes the websocket.
- The pace: this BMC loses NBD replies that arrive together. `qemu-nbd`'s
  throttle spaces them (`wk_install_media_bps`, measured: `STATUS.md`).
- The boot: Redfish sets a one-time UEFI boot from `Usb`, then the server is
  restarted: `shutdown --reboot` when it answers ssh, the BMC's reset when it
  does not.
- The tailnet: the old node is kept until the new one exists. The play asks
  the tailnet's API for a node of the server's name made since the install
  began; then it deletes the old node, names the new one and waits for ssh.
  The new node publishes its new host keys as it joins, and ssh asks the
  tailnet for them (Fleet): the old system's line in `known_hosts`, if any,
  is left, unused.
- However the run ends, the bridge and the image's server are stopped, the
  boot override cleared and the image removed: it holds the WiFi passphrase,
  the tailnet auth key and the BMC's login.
- The way through by hand is the BMC's serial console:
  `ssh -p 2200 <BMC login>@<bmc>`.
- Conf keys: `bmc`, `arch` (`arm64`, `amd64`), `os` (`24.04`), `wifi`
  (optional interface; the setup's wifi role keeps its power saving off, by
  `iw` now and a udev rule at each appearance, and `wk doctor`'s `wifi` row
  reads it), `console` (optional, `ttyAMA0,115200`), `user`.
- The installed system: Ubuntu on LVM over the largest disk; one user with
  sudo without a password and no ssh key (its first setup makes the one it
  reaches a Mac with: Fleet); the packages of
  `wk_install_packages` in `ansible/group_vars/all.json` (git, podman, uidmap,
  python3, curl, openssl, tar, xz-utils, ca-certificates,
  dbus-user-session, tailscale), and wpasupplicant and iw where the conf names a
  `wifi` interface; Tailscale joined under the server's name with `--ssh`;
  lingering on.

## Installing a Mac server

A person reinstalls macOS; the controller does everything after the tailnet.
A Mac server's user has sudo with no password, as a Linux server's has: it
holds no personal data, and root's steps of its setup are plain tasks. All of
this section is in code and unproven on a Mac: the Mac it was written for was
out of reach.

1. `wk machine install <mac>`, typed on the controller, is the whole
   instruction, and is typed again for every install. It refuses, naming all
   that is missing and what mends each, unless the controller holds
   `tailnet-api-key`, `mac/<mac>/password` (the account's password: the setup
   updates macOS and switches automatic login on with it) and the pinned
   Xcode's `.xip` in its cache. Asked once, it retires the tailnet's node named exactly for the Mac,
   the erased system's, as a Linux server's install retires the one it
   replaces: left there, the new node would be `<mac>-1`. A node of that name
   still connected is a barrier: that Mac is not erased, or has joined
   already. It makes a one-off auth key, good for 24 hours, and prints what
   the person does, in order: Erase All Content and Settings (or a recovery
   reinstall); Setup Assistant creating the conf's `user` as an administrator
   with that password, no Apple Account, FileVault off (with it on, no Mac
   logs its user in by itself), Siri, analytics, Screen Time and Location
   Services declined; the lock screen never asking for a password; on its
   charger, lid open; then one line in Terminal, which is all the command
   writes to its standard output: it gives the conf's `user` sudo with no
   password (a line in `/etc/sudoers.d/wk`, root's and mode 0440, which
   `visudo -cf` checks before root puts it in place; this is the one time
   the password is asked for), installs Homebrew and its `tailscale` formula
   and nothing else, runs `sudo tailscaled install-system-daemon`, and joins
   with the key (`tailscale up --ssh --auth-key ...`), naming the machine
   after its conf. A conf with no `user` is refused. `--dry-run` reads the
   store and the tailnet, prints what it would retire and changes nothing.
2. The controller, once the node answers Tailscale SSH: `wk machine setup
   <mac>` first brings macOS itself to the version pinned in
   `group_vars/all.json` (`wk_macos_version`), which the pinned Xcode needs:
   a person installs whatever the Mac's recovery holds, and no update is
   typed by hand. Where `sw_vers -productVersion` says the pin, nothing
   runs. Otherwise the setup stops unless the controller holds
   `mac/<machine>/password` (on Apple silicon only a volume owner may
   install an update), asks `softwareupdate --list` for the label that
   starts `macOS <pin>-` (the label ends in a build no pin names) and stops,
   naming what is offered, when there is none; then root starts
   `softwareupdate --install <label> --restart --agree-to-license --user
   <login> --stdinpass` with the password on its standard input, as a task
   started and left, since the Mac restarts under it. The controller then
   asks the Mac for its version every 30 s by an ssh of its own, with the
   options Ansible's ssh has (the tailnet's host keys), for at most
   `wk_macos_minutes`; an ssh the restarting Mac does not answer is one more
   not yet. When the Mac says the pin, the setup reaches it again, removes
   the started task's record and reads its facts again. It then
   fetches `cmake`, `ninja` and `ccache`, which Xcode does not hold,
   as it fetches pueue and node: each project's own release for a Mac
   (Kitware's `cmake-<v>-macos-universal.tar.gz`, Ninja's `ninja-mac.zip`,
   ccache's `ccache-<v>-darwin.tar.gz`), its version and sha256 pinned in
   `group_vars/all.json`, unpacked under `cache/<tool>-<version>/`, linked
   into the wk home's `bin` for a person's shell, and asked its version,
   which fails the setup where the Mac will not run it (a fetched file
   carries no quarantine, so Gatekeeper is not expected to object: unproven).
   A build finds each by its pinned directory (Where wk departs from
   upstream), and `wk doctor` on a Mac has a row for each: there, at the
   pinned version. Homebrew holds `tailscale` and builds nothing. The setup
   then installs Xcode from the `.xip` kept in the
   controller's `cache/` (downloaded once by the person: Apple's download
   needs an Apple Account), and as root accepts its licence, runs its first
   launch and selects it, each a task of its own that runs only while what
   it asked first says it is not yet so. Between them the user has Xcode
   download its Metal toolchain at the pinned build version
   (`wk_metal_toolchain`; `xcodebuild -showComponent`, then
   `-downloadComponent`, from Apple, with no account): Xcode 27 does not
   hold it, and the whole port does not build without it. Root then turns Spotlight's
   indexing off for `/` and `/System/Volumes/Data`, each asked
   (`mdutil -s <volume>`) and switched (`mdutil -i off <volume>`) by itself:
   a server needs no Spotlight, and `mds_stores` took 180% of a core during
   builds; `mdutil -a` also names volumes that never say they are disabled,
   and every setup would report a change. The rest of the Mac's own state
   is declared the same way, each setting read first. It never sleeps:
   `pmset -a` of `sleep`, `displaysleep`, `disksleep`, `powernap` and
   `lowpowermode` to 0, one key a call and only a key `pmset -g custom`
   lists with another value (pmset applies nothing at all when one key of a
   call is unknown to the model), and `disablesleep 1` while `pmset -g` does
   not say `SleepDisabled 1`. Nothing updates itself: the system's
   `com.apple.SoftwareUpdate` preferences `AutomaticDownload`,
   `AutomaticallyInstallMacOSUpdates`, `ConfigDataInstall` and
   `CriticalUpdateInstall` and `com.apple.commerce`'s `AutoUpdate` are false
   (`community.general.osx_defaults`). `AutomaticCheckEnabled` is not among
   them: `softwareupdated` erases it when the Mac starts, so the Mac still
   asks Apple what there is, and fetches and installs none of it. The lists
   are in `group_vars/all.json`. Last, the Mac logs its user in by itself:
   pueued is the login session's launchd agent, and a benchmark's browser
   needs its window server. The switch takes the account's password, which
   the controller holds as `mac/<machine>/password` (`wk key set`): the
   controller's checkout encodes it as loginwindow reads it
   (`lib/wk/provision/kcpassword.py`: the password and a zero byte, padded
   to a multiple of 12 bytes, XOR-ed with a fixed key of 11) into a scratch
   directory that is removed whatever happens, root copies that to
   `/etc/kcpassword`, mode 0600, and sets `com.apple.loginwindow`'s
   `autoLoginUser` to the login's name, as Mozilla's macOS testers are
   given both (ronin_puppet). The encoding hides nothing: the Mac holds
   nothing of a person's. Where the controller holds no password these
   steps are skipped and nothing fails (a failure in the first role a Mac
   runs would stop every role after it): `wk doctor`'s row says so. Then
   every role runs as on any server. `wk doctor` on a Mac has the rows `sudo` (`sudo -n true`; the
   line `wk machine install` prints is what makes it so), `macos`
   (`sw_vers -productVersion` is the pin), `xcode` (the
   selected developer directory is Xcode's, its first launch has run, and it
   holds the pinned Metal toolchain), `sleep` and
   `automatic login` (`fdesetup status` does not say FileVault is on, and
   `com.apple.loginwindow`'s `autoLoginUser` is the user; its remedy is
   `wk key set mac/<machine>/password` and the setup; the others are the
   same readings as the setup's). `spotlight` (the same two volumes) and
   `updates` are benchmark guards, with the rows of those.

The rest of the Mac's provisioning is the same `site.yml` as Linux's.

## Tree

```
wk                      launcher (python3 -I)
README.md               where each command works, and building by hand on the workstation
DESIGN.md               the design
STATUS.md               what is implemented, tested and verified on a real machine
PLAN.md                 what is left to do, in order: the next agent's work
machines/               one conf per machine
ansible/site.yml        provisioning
ansible/install.yml     a Linux server's operating system, through its BMC (tasks in ansible/install/)
ansible/check.yml       the end-to-end check of a server
ansible/save.yml        a workstation's settings, fetched back into the workstation role
ansible/inventory.py    prints `wk machine inventory`
ansible/group_vars/     all.json: the pins and ports the playbooks and the program share
ansible/roles/          wk, pueue, mirror, bench, wifi, sdk, samply, agents, credentials, xcode, controller, gateway, workstation
lib/wk/core/            dispatch, decl, act, inv, machine, clock, conf, fleet, errors, seams, hooks, fakes, vars,
                        known_hosts (ssh's KnownHostsCommand: the tailnet's host keys)
lib/wk/cmd/             one module per command: COMMAND table + main
lib/wk/workspace/       drivers, mirror, place, lifecycle (git wiring), repo (a repository's ssh address, and the
                        HTTPS one a server fetches)
lib/wk/tasks/           pueue client, launch (what build, run and test share), sizing, status
lib/wk/webkit/          project.json, presets, Tools/Scripts command lines (the only WebKit names), which workspace
                        is WebKit's, and the doctor rows of WebKit alone
lib/wk/creds/           store (the secrets files), rules, human (a person's logins), agent (an agent's
                        environment), net (wk's one HTTP client), injector
lib/wk/api/             the controller's API: server, client, names (the workspace names)
lib/wk/agent/           session (`wk ai`, its tunnel check on a shared machine)
lib/wk/bench/           guards (the conditions a benchmark runs in, one table; `wk doctor`'s benchmark rows)
lib/wk/provision/       the inventory and the ansible-playbook lines, the Mac's join line, doctor rows
lib/wk/*/hooks.py       each lane's `wk doctor` rows and what `wk gc` keeps
tests/                  unittest, one test per behaviour, against fakes
```

Python, standard library only, 3.9 syntax. YAML only in `ansible/`.

## Testing

- `wk selftest` runs `tests/`: a command is typed into an in-memory world and
  the test asserts the exit code, the line a person acts on, the commands
  recorded in order, and the final state.
- Crash safety is enumerated (`tests/test_crash_safety.py`): each mutating
  command is killed after every effect and re-run, and must reach the
  uninterrupted final state, or is listed there with the reason a kill
  leaves no half-state of wk's. A new command in neither list fails.
- In unit tests the tools that reach a machine are unreachable: `ssh`, `scp`,
  `podman`, `pueue`, `pueued`, `tailscale`, `zed` and `ansible-playbook` are
  shims first on `PATH`, and a test that reaches one fails. `git`, `openssl`,
  `sh` and the other shells, and python itself run for real, in a scratch
  directory under an empty `HOME`: they are on every machine that runs the
  suite, they reach no other machine, and what wk asks of them (a clone's
  refs, the credential helper's answer, the injector's certificates, the
  startup files, a lock that dies with its process) only the tool itself
  proves. The playbooks' fronts are tested (inventory, the exact
  `ansible-playbook` lines, the refusals).
- A behaviour that needs a real tool this machine may lack (Ansible) is a test
  marked `live`, skipped by name when the tool is absent. The controller and
  the workstation both have Ansible, at the same version (Off the shelf), so
  the suite plays the roles where wk is written.
- `wk machine check <server>` is the live end-to-end test of a server.

## Plan

**Pass 1: the controller and both servers, end to end.**

1. Cut: the borrowed kind, the hand-over and its reverse forward, the memory
   guard, the agent wrapper, the shims, the Seatbelt and bwrap paths.
2. Controller: kinds `workstation`/`controller`; OpenBao replaced by files;
   provisioning, install and `wk key` run on the controller; `wk zed`.
3. Mac server: tolken provisioned from the controller, `mac-*` presets built,
   run and tested through `wk`.
4. `wk machine check`, run green on moose and tolken.

5. Centralise: the controller's API (`wk serve`): workspace names and a
   person's logins; Tailscale SSH everywhere, no ssh keys; `wk new` free of offline
   servers; `wk ls` and `wk zed` from the controller; the Mac's install line.
6. One credential model: a person's session holds the logins (`wk enter`,
   and at rest on the workstation alone); the push keys, their rotation (`wk key rotate`, its
   forced-command key, `POST /credentials` and `/revoke`) and the ssh aliases
   removed.
7. A shared machine (`buildbox4`): the `gateway` role, the tunnel.

**Pass 2: the bench lab.** Boards, images, boot selection, the benchmark
pipeline and its statistics, driven from both servers.

What is implemented, tested and verified on a real machine is in `STATUS.md`.
What is left to do, in order and in small steps, is in `PLAN.md`.

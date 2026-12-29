# wk

`wk` gives a WebKit engineer, or an AI agent working for them, a named workspace on a build server, and builds,
runs and tests WebKit in it. `DESIGN.md` is the design, `STATUS.md` what was measured on real machines, `PLAN.md`
what is left to do. `wk help` lists the commands; `wk <command> -h` explains one; `wk help <topic>` prints a
section of the design.

## Where each command works

| Machine | Commands |
| --- | --- |
| a server (`moose`, `tolken`, `buildbox4`) | `wk new`, `build`, `run`, `samply`, `test`, `bench`, `status`, `enter`, `ai`, `rm`, `sync`, `ls`, `doctor`, `gc` |
| the workstation (`ante`) | `wk ls`, `wk zed <ws>`, `wk gc`, and `claude`; every server command, typed there through ssh; `wk sshd`, its ssh config's way into a workspace's container (`ssh wk-fix.moose`) |
| the controller (`alce`) | `wk machine setup|install|check|save|ls`, `wk key ...`, `wk doctor`, `wk gc` |

The workstation holds no workspace, and drives every server's. A command that names a workspace is typed on the
server the controller says holds it; `--on <machine>` names the machine for one that names none:

```
wk new fix --on moose        # made on moose in seconds: today's main; origin, wpe, fork and forkwpe fetched
wk build fix jsc-release     # the controller says moose holds fix: typed there through ssh
wk status fix --follow
wk samply fix -- bench.js    # jsc recorded by samply; then a profiler URL on the tailnet, until ctrl-C
wk enter fix                 # a shell in its container, with your logins
wk zed fix                   # the checkout, in Zed's remote project: in the container on Linux (ssh://wk-fix.moose/...), so clangd is the SDK's
ssh wk-fix.moose             # a shell in that container, from the workstation
wk status                    # the tasks of every server that holds a workspace
wk status --on buildbox4     # that machine's tasks
wk rm fix
wk rm 'ab-*' old             # several at once, one question; Tab completes the names, and ab-*<Tab> is every one it matches
wk new jspi git@github.com:justinmichaud/jspi-tests.git --on tolken    # a workspace of another public repository
```

## Building by hand on the workstation

The workstation is also the way through when wk or the controller is broken, or is what you are changing. It
works with wk out of the way: `wk machine setup` gives it what JavaScriptCore builds with (Debian's clang and lld, CMake,
Ninja, Ruby, ICU, ccache) and your GitHub and Bugzilla logins, which every interactive shell exports from
`~/wk/secrets/env.sh`. You build in your own checkout, `~/src/WebKit`, with upstream's scripts, outside the SDK's
container:

```
cd ~/src/WebKit        # made and fetched by the setup: origin, wpe, fork and forkwpe
Tools/Scripts/build-webkit --jsc-only --release --no-fatal-warnings
WebKitBuild/JSCOnly/Release/bin/jsc -e 'print(1+1)'
Tools/Scripts/git-webkit setup      # once: your fork, the hooks
Tools/Scripts/git-webkit pr         # commit, push to your fork, open the pull request
```

`--no-fatal-warnings` is upstream's own option: Debian 13's clang 19 is one WebKit supports, and it warns where the
SDK's clang 21 does not. Measured on ante (6 cores, 16 GB): 591 s cold. `git push` to GitHub goes over HTTPS with
the token, as on a server. Nothing here asks the controller.

# wk

`wk` gives a WebKit engineer, or an AI agent working for them, a named workspace on a build server, and builds,
runs and tests WebKit in it. `DESIGN.md` is the design, `STATUS.md` what was measured on real machines, `PLAN.md`
what is left to do. `wk help` lists the commands; `wk <command> -h` explains one; `wk help <topic>` prints a
section of the design.

## Where each command works

| Machine | Commands |
| --- | --- |
| a server (`moose`, `tolken`, `buildbox4`) | `wk new`, `build`, `run`, `test`, `status`, `enter`, `ai`, `rm`, `sync`, `ls`, `doctor`, `gc` |
| the workstation (`ante`) | `wk ls`, `wk zed <ws>`, `wk logins -- <command>`, `wk gc`, and `claude`; every server command, typed there through ssh |
| the controller (`alce`) | `wk machine setup|install|check|save|ls`, `wk key ...`, `wk doctor`, `wk gc` |

The workstation holds no workspace, and drives every server's. A command that names a workspace is typed on the
server the controller says holds it; `--on <machine>` names the machine for one that names none:

```
wk new fix --on moose        # made on moose
wk build fix jsc-release     # the controller says moose holds fix: typed there through ssh
wk status fix --follow
wk enter fix                 # a shell in its container, with your logins
wk zed fix                   # the checkout, in Zed's remote project
wk status --on buildbox4     # that machine's tasks
wk rm fix
```

## Building by hand on the workstation

The workstation has podman and the SDK's image and nothing else of a server's. You build in a checkout of your
own with upstream's scripts, in the image:

```
cd ~/src/WebKit        # a checkout of yours
podman run --rm -it --userns=keep-id -v "$PWD:$PWD" -w "$PWD" \
    -e CCACHE_DIR="$HOME/.cache/ccache-webkit" -v "$HOME/.cache/ccache-webkit:$HOME/.cache/ccache-webkit" \
    -e CCACHE_SLOPPINESS=pch_defines,time_macros,include_file_mtime,include_file_ctime \
    ghcr.io/igalia/wkdev-sdk:2.55-v6-e170d4c Tools/Scripts/build-webkit --jsc-only --release --use-ccache
```

- The image is the one `lib/wk/webkit/project.json` pins (`podman images` shows it; `wk machine setup` pulls it).
- Measured on ante (6 cores, 16 GB) with the bare line `Tools/Scripts/build-webkit --jsc-only --release`: 712 s
  cold, 9.2 GB at its peak, no swap; the script chose 8 jobs. No other `podman run` option was needed.
- The first `podman run --userns=keep-id` of a new image takes a few minutes and some 12 to 21 GB: podman copies
  the image's layers once for your user.
- Without `CCACHE_DIR`, ccache writes into the checkout (`HOME` is the working directory in the container).
  Without `CCACHE_SLOPPINESS`, the precompiled-header compiles are not cached and a rebuild on a warm cache was
  518 s; with it a server's rebuild caches every call. The `CCACHE_*` and `--use-ccache` part of the line above is
  what a server's `wk build` passes; it has not yet been timed on the workstation itself.
- The built shell is `WebKitBuild/JSCOnly/Release/bin/jsc`; run it in the same `podman run`, where its libraries
  are.

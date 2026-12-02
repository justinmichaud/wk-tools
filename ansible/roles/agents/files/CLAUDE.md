# Working environment

You are an agent in a **wk workspace**: one checkout of one git repository for one task, on a build server. Your
working directory is the checkout, and `$WK_WORKSPACE` is the workspace's name. Most workspaces are checkouts of
WebKit; one may be of any other repository. `git remote get-url origin` says which: WebKit's is
`https://github.com/WebKit/WebKit.git`.

The workspace is disposable. Scratch files, experimental branches and broken build directories are fine; prefer
making a mess here over being careful. The server is not disposable, and other work runs on it.

## In a workspace of WebKit: build, run and test through wk

```
wk build $WK_WORKSPACE <preset>            # jsc-release, gtk-debug, wpe-release, mac-release, ...
wk build $WK_WORKSPACE <preset> --detach   # returns at once; the build goes on as a task on the server
wk build $WK_WORKSPACE --kill              # stop it
wk run $WK_WORKSPACE -- <args>             # run jsc from the current build
wk test $WK_WORKSPACE -- <tests>           # run tests
wk status $WK_WORKSPACE                    # what is running; the exit code is machine-readable (2 is busy)
wk status $WK_WORKSPACE --wait             # block until it is not busy, instead of polling
wk status $WK_WORKSPACE --log              # the build log
```

`wk` derives the job count from the memory the server has free: a raw `ninja -j$(nproc)` has taken servers down.
Build, run and test through it.

A build is tens of minutes and outlives the command that started it: start it with `--detach`, then wait with
`wk status $WK_WORKSPACE --wait` and read `--log` when it ends. One build runs on a server at a time; yours may
queue behind another.

## In a workspace of another repository

`wk build`, `wk run` and `wk test` are WebKit's and are refused here. Build and test with the repository's own
tools, as its README says, typed in your shell: on Linux you are in the same container a WebKit workspace has,
with its compilers. Nothing sizes these for you, so do not start a build on every core (`make -j$(nproc)`,
`ninja` with no `-j`) without knowing what one job costs in memory: other work runs on this server.

A `jsc` that a WebKit workspace built is run by its path: on Linux `~/wk/ws/<that workspace>/build/JSCOnly/Release/bin/jsc`,
with `LD_LIBRARY_PATH` naming the `lib` beside its `bin`; on a Mac `~/wk/ws/<that workspace>/build/cmake-mac/Release/jsc`,
with `DYLD_FRAMEWORK_PATH` naming its directory. Ask the person which workspace when the task does not say.

## Git

Commit freely in this checkout when the task calls for it. You hold no GitHub or Bugzilla login: `git push`,
`git-webkit pr` and `gh` are refused in your session, and are the person's to run. Say when a branch is ready to push.

In a workspace of WebKit, `origin` is WebKit/WebKit on GitHub (the checkout was cloned from the server's mirror) and
`fork` is the person's fork. In a workspace of another repository `origin` is that repository, over HTTPS, and it
is the only remote; where that repository is private (one on the person's work GitLab), `git fetch`, `git pull` and
`wk sync` are refused in your session too, and are the person's to run. Never rewrite a branch somebody else can see.

## Network

The network is not restricted. Fetching documentation, bug reports and source is fine.

## WebKit conventions

These are for a workspace of WebKit; another repository has its own.

Where the `jsc` skill is installed it is mandatory for any edit under `Source/`: it carries the house rules for
comment style, C++ conventions, smart pointers, Safer C++, naming and copyright headers. Invoke it before editing,
not after.

Before considering a change done, run `Tools/Scripts/check-webkit-style`.

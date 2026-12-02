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
wk samply $WK_WORKSPACE -- <args>          # the same run, recorded by samply, a sampling profiler
wk test $WK_WORKSPACE -- <tests>           # run tests
wk status $WK_WORKSPACE                    # what is running; the exit code is machine-readable (2 is busy)
wk status $WK_WORKSPACE --wait             # block until it is not busy, instead of polling
wk status $WK_WORKSPACE --log              # the build log
```

`wk` derives the job count from the memory the server has free: a raw `ninja -j$(nproc)` has taken servers down.
Build, run and test through it.

`wk samply` in your session records and ends; it serves nothing. Its last two lines of output are `profile <path>`
and `symbols <path>`: `build/profile.json.gz` and `build/profile.json.syms.json` in the workspace, each replaced by
the next run. Read them with a script of your own, no browser. The profile is gzipped JSON in Firefox Profiler's
processed format and holds addresses, not names: in each of `threads`, a sample's `samples.stack[i]` indexes
`stackTable` (`frame`, and `prefix`, the caller's stack or null), a frame's `frameTable.address[f]` is its offset in
the library `libs[resourceTable.lib[funcTable.resource[frameTable.func[f]]]]`, and `samples.weight[i]` (1 where
there is none) is how many samples the row stands for. The symbols file names the offsets: for the entry of `data`
whose `debug_name` is the library's `debugName`, the function is the `symbol_table` row with `rva <= address < rva
+ size`, and its name is `string_table[symbol]`. Sum weights by function for where the time went, the leaf frame for
self time and every frame of the stack for total. JIT-compiled JavaScript has no library and stays an address. The
exit code is not the program's on Linux (it is 0). The person, on a terminal, gets the same profile in a browser.

A build is tens of minutes and outlives the command that started it: start it with `--detach`, then wait with
`wk status $WK_WORKSPACE --wait` and read `--log` when it ends. One build runs on a server at a time; yours may
queue behind another.

## In a workspace of another repository

`wk build`, `wk run`, `wk samply` and `wk test` are WebKit's and are refused here. Build and test with the repository's own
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

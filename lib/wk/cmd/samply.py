"""Run what a workspace built under samply, the profiler; on a terminal, serve the profile on the tailnet until ctrl-C.

`wk samply <ws> -- <args>` is `wk run <ws> -- <args>` recorded: the same program, of the preset the workspace built
last or the one `--preset` names, started by the server's pinned `samply record` (in the workspace's container on
Linux). When the program ends, the profile is the workspace's `build/profile.json.gz`, replaced by the next, and what
samply resolved of its frames is `build/profile.json.syms.json` beside it.

Without a terminal (an agent's session, a pipe, a task) that is all: the two paths are the last lines of the output,
`profile <path>` and `symbols <path>`, and the command ends. The first is gzipped JSON in Firefox Profiler's processed
format, holding addresses; the second names them.

On a terminal samply then serves the profile on the server's tailnet address and prints a profiler.firefox.com URL
that names it, which any of your devices on the tailnet opens; ctrl-C while the program runs ends the program, and
ctrl-C at the server ends the server and the command, leaving nothing running. The browser fetches the profile and
its symbols from the server over plain HTTP: Chrome and its kin ask once whether profiler.firefox.com may reach the
local network; Firefox refuses it as mixed content while `security.mixed_content.block_active_content` is true in
about:config. Inside a workspace's container on Linux it is the same: the container is in the server's network.
A shared machine off the tailnet serves nothing (no device reaches it).

The exit code is `samply record`'s: the program's on a Mac, and 0 on Linux whatever the program's was. A Mac's whole
port is MiniBrowser.app's own binary started by samply, not run-minibrowser (a script of the system's perl, into
which macOS lets samply nothing), with the environment that script sets, through the samply role's unsandbox-exec:
the app is sandboxed, and samply's library could not register it from inside its sandbox, so a library of the role's
skips the sandbox's entry in the app alone. The profile holds the app, its web processes (GPU, Networking, every
WebContent) in their own sandboxes as ever, and unsandbox-exec itself, the app's parent and the root samply launched
(tolken, 2026-12-09)."""

import contextlib
import signal

from wk import webkit
from wk.core import act
from wk.core.act import die, info
from wk.core.decl import SERVERS, Command, Opt
from wk.core.vars import VARS
from wk.tasks import launch

COMMAND = Command(on=SERVERS, more=webkit.presets_help, takes=("ws",), runs=True, opts=(Opt("--preset", "the build to record, not the last one", "preset"),), tail=True)
ADDRESS_TIMEOUT = 10
# Tailscale's own address, 100.100.100.100, which every node routes into the tailnet: a datagram socket connected
# there (connecting sends nothing) is given this machine's tailnet address as its source.
ROUTE = ("import socket; s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(('100.100.100.100', 53)); "
         "print(s.getsockname()[0])")
PARANOID = "/proc/sys/kernel/perf_event_paranoid"
MLOCK = "/proc/sys/kernel/perf_event_mlock_kb"


def address(inv, ws):
    """This server's tailnet address, which the profiler's URL names. An address and not the server's name: samply
    binds an address alone, Firefox Profiler takes its symbols from no named host but Mozilla's unless the name has no
    dot, and a browser lets an https page fetch plain HTTP only at an address (the tailnet's short name, with no dot,
    was blocked as mixed content by the Chromium that fetched the address: STATUS.md). Read from the route and not from
    `tailscale ip -4`: a workspace's container on Linux is in the server's network, and has no tailscale."""
    nothing = "\n    with no terminal (`wk samply %s ... < /dev/null`) it records and serves nothing" % ws
    if inv.fleet.here.gateway:
        die("%s is off the tailnet, so no device could open a profile served there%s" % (inv.fleet.hostname, nothing))
    r = inv.here.run(["python3", "-I", "-c", ROUTE], timeout=ADDRESS_TIMEOUT)
    if not r.ok or not r.out.split():
        said = (r.err or r.out).strip().splitlines() or ["nothing"]
        die("%s has no route to the tailnet to serve a profile on, so no device could open it: %s%s" % (inv.fleet.hostname, said[-1], nothing))
    return r.out.split()[0]


def allowed(inv):
    """Linux lets a user profile their own processes at kernel.perf_event_paranoid 1 or lower, which the samply role
    sets; samply's own refusal names a command for root instead. A shared machine's kernel is its admins', and the
    role sets nothing there."""
    level = (inv.here.read(PARANOID) or "").strip()
    if level.lstrip("-").isdigit() and int(level) > 1:
        die("the kernel of %s lets no user profile: kernel.perf_event_paranoid is %s, and samply needs 1 or lower\n    %s"
            % (inv.fleet.hostname, level, "it is a shared machine's, set by its admins and not by wk" if inv.fleet.here.gateway else
               "`wk machine setup %s --stage samply`, typed on %s, sets it" % (inv.fleet.hostname, inv.fleet.controller.name)))
    # samply maps 1 MB and a page of perf buffer for every core; with less allowed for each, a machine of many cores
    # refuses one of the mappings and samply says only "mmap failed" (moose, 80 cores: STATUS.md).
    each = (inv.here.read(MLOCK) or "").strip()
    if each.isdigit() and int(each) < VARS["wk_samply_mlock_kb"]:
        die("the kernel of %s gives a user %s kB of perf buffer for each core, and samply maps %d: kernel.perf_event_mlock_kb\n"
            "    `wk machine setup %s --stage samply`, typed on %s, sets it"
            % (inv.fleet.hostname, each, VARS["wk_samply_mlock_kb"], inv.fleet.hostname, inv.fleet.controller.name))


@contextlib.contextmanager
def recording():
    """While the program is recorded, ctrl-C is the program's: it ends, samply saves what it recorded, and wk goes on to
    serve that. A handler that does nothing and not SIG_IGN, which the program would inherit."""
    before = signal.signal(signal.SIGINT, lambda number, frame: None)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, before)


def main(args, inv):
    ws = launch.workspace(inv, args.ws, "samply")
    preset = launch.preset(inv, ws, args.preset, "samply")
    m, home, out, tty = inv.here, inv.wk_home, ws.path + "/build", inv.terminal()
    record = webkit.record_argv(preset, home, out, args.tail)
    # Only a terminal is served to: its ctrl-C is what ends the server, and with none the command ends with the
    # recording. The address is asked for before anything runs, so a person is not left with a profile and no URL.
    if inv.fleet.here.kind == "linux":
        allowed(inv)
    at = address(inv, ws.name) if tty else None
    if not m.exists(webkit.samply_bin(home)):
        die("%s has no %s\n    `wk machine setup %s --stage samply`, typed on %s, installs it"
            % (inv.fleet.hostname, webkit.samply_bin(home), inv.fleet.hostname, inv.fleet.controller.name))
    # The last run's profile goes first, so what is left is this run's or nothing.
    for path in (webkit.profile(out), webkit.syms(out)):
        m.remove(path)
    with recording() if tty else contextlib.nullcontext():
        rc = m.act(inv.driver(ws.driver, m).exec_argv(ws, record, tty=tty), stream=True, tty=tty).rc
    if not act.flags.dry_run and not m.exists(webkit.profile(out)):
        die("samply recorded no profile of %s (exit %d): what it said is above" % (ws.name, rc), rc or 1)
    if not tty:
        print("profile %s\nsymbols %s" % (webkit.profile(out), webkit.syms(out)), flush=True)
        return rc
    info("serving the profile on the tailnet: the URL below opens on any of your devices, until ctrl-C here")
    # ctrl-C reaches samply as it reaches wk, and the seam ends what it started before the interrupt leaves it: the
    # server is gone when this returns. Interrupted, samply exits 0.
    with contextlib.suppress(KeyboardInterrupt):
        served = m.act(webkit.serve_argv(home, out, at), stream=True, tty=True)
        if not served.ok:
            die("samply did not serve the profile of %s (exit %d): what it said is above" % (ws.name, served.rc), served.rc)
    return rc

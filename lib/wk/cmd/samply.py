"""Run what a workspace built under samply, the profiler, and serve the profile on the tailnet until ctrl-C.

`wk samply <ws> -- <args>` is `wk run <ws> -- <args>` recorded: the same program, of the preset the workspace built
last or the one `--preset` names, started on this terminal by the server's pinned `samply record` (in the workspace's
container on Linux). When the program ends, by itself or at ctrl-C, samply serves the profile on the server's
tailnet address and prints a profiler.firefox.com URL that names it, which any of your devices on the tailnet opens.
ctrl-C then ends the server and the command; nothing is left running. The profile is the workspace's
`build/profile.json.gz`, replaced by the next.

The browser fetches the profile and its symbols from the server over plain HTTP. Chrome and its kin ask once whether
profiler.firefox.com may reach the local network. Firefox refuses it as mixed content while
`security.mixed_content.block_active_content` is true in about:config.

The exit code is `samply record`'s: the program's on a Mac, and 0 on Linux whatever the program's was. It needs a
terminal, a server on the tailnet, and on a Mac a jsc preset."""

import contextlib
import signal

from wk import webkit
from wk.core import act
from wk.core.act import die, info
from wk.core.decl import SERVERS, Command, Opt
from wk.core.errors import NEEDS_PERSON
from wk.tasks import launch

COMMAND = Command(on=SERVERS, more=webkit.presets_help, takes=("ws",), opts=(Opt("--preset", "the build to record, not the last one", "preset"),), tail=True)
ADDRESS_TIMEOUT = 10
PARANOID = "/proc/sys/kernel/perf_event_paranoid"


def address(inv):
    """This server's tailnet address, which the profiler's URL names. An address and not the server's name: Firefox
    Profiler takes its symbols from a server it is given only at an address of a private network, and a browser
    fetches plain HTTP from an https page only at one."""
    r = inv.here.run(["tailscale", "ip", "-4"], timeout=ADDRESS_TIMEOUT)
    if not r.ok or not r.out.split():
        die("%s has no tailnet address to serve a profile on, so no device could open it: `tailscale ip -4` said %s\n"
            "    `wk samply` is typed on a server on the tailnet, outside a workspace's container"
            % (inv.fleet.hostname, (r.err or r.out).strip() or "nothing"))
    return r.out.split()[0]


def allowed(inv):
    """Linux lets a user profile their own processes at kernel.perf_event_paranoid 1 or lower, which the samply role
    sets; samply's own refusal names a command for root instead."""
    level = (inv.here.read(PARANOID) or "").strip()
    if level.lstrip("-").isdigit() and int(level) > 1:
        die("the kernel of %s lets no user profile: kernel.perf_event_paranoid is %s, and samply needs 1 or lower\n"
            "    `wk machine setup %s --stage samply`, typed on %s, sets it"
            % (inv.fleet.hostname, level, inv.fleet.hostname, inv.fleet.controller.name))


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
    preset = launch.preset(inv, ws, args.preset)
    if not inv.stdin.isatty():
        die("`wk samply` serves the profile until ctrl-C, and there is no terminal to type it on: nothing would end samply's "
            "server\n    type it in a terminal", NEEDS_PERSON)
    m, home, out = inv.here, inv.wk_home, ws.path + "/build"
    record = webkit.record_argv(preset, home, out, args.tail)
    at = address(inv)
    if inv.fleet.here.kind == "linux":
        allowed(inv)
    if not m.exists(webkit.samply_bin(home)):
        die("%s has no %s\n    `wk machine setup %s --stage samply`, typed on %s, installs it"
            % (inv.fleet.hostname, webkit.samply_bin(home), inv.fleet.hostname, inv.fleet.controller.name))
    # The last run's profile goes first, so what is served is this run's or nothing.
    for path in (webkit.profile(out), webkit.syms(out)):
        m.remove(path)
    with recording():
        rc = m.act(inv.driver(ws.driver, m).exec_argv(ws, record, tty=True), stream=True, tty=True).rc
    if not act.flags.dry_run and not m.exists(webkit.profile(out)):
        die("samply recorded no profile of %s (exit %d): what it said is above" % (ws.name, rc), rc or 1)
    info("serving the profile on the tailnet: the URL below opens on any of your devices, until ctrl-C here")
    # ctrl-C reaches samply as it reaches wk, and the seam ends what it started before the interrupt leaves it: the
    # server is gone when this returns. Interrupted, samply exits 0.
    with contextlib.suppress(KeyboardInterrupt):
        served = m.act(webkit.serve_argv(home, out, at), stream=True, tty=True)
        if not served.ok:
            die("samply did not serve the profile of %s (exit %d): what it said is above" % (ws.name, served.rc), served.rc)
    return rc

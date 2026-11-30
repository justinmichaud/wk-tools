"""Fetch WebKit into the server's mirror, then into its workspaces.

The mirror fetches every remote from GitHub (origin's main, and every branch of wpe, fork and forkwpe); each workspace
then fetches its remotes, which are GitHub's too.
`wk sync <ws>` fetches that one workspace; `wk sync` fetches every one on the server. Only remote-tracking branches
move: no checkout is touched."""

from wk.core.act import info
from wk.core.decl import SERVERS, Command
from wk.workspace import lifecycle, mirror

COMMAND = Command(on=SERVERS, takes=("ws?",))


def main(args, inv):
    m, home = inv.here, inv.wk_home
    found = [lifecycle.need(inv, args.ws)] if args.ws else [ws for ws in lifecycle.listing(inv, m) if lifecycle.made(m, ws)]
    info("fetching the mirror from GitHub")
    mirror.configure(m, home)
    mirror.fetch(m, home)
    for ws in found:
        info("fetching every remote in %s" % ws.name)
        lifecycle.fetch(m, ws)

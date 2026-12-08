"""Fetch WebKit into the server's mirror, then into its workspaces.

The mirror fetches every remote from GitHub (origin's main, and every branch of wpe, fork and forkwpe); each workspace
then fetches its remotes, which are GitHub's too.
`wk sync <ws>` fetches that one workspace; `wk sync` fetches every one on the server. Only remote-tracking branches
move: no checkout is touched. The mirror is WebKit's: `wk sync <ws>` of a workspace of another repository fetches
that workspace's remotes and leaves the mirror alone."""

from wk import webkit
from wk.core.act import info
from wk.core.decl import SERVERS, Command
from wk.workspace import lifecycle, mirror

COMMAND = Command(on=SERVERS, takes=("ws?",), runs=True, person=True)


def main(args, inv):
    m, home = inv.here, inv.wk_home
    found = [lifecycle.need(inv, args.ws)] if args.ws else [ws for ws in lifecycle.listing(inv, m) if lifecycle.made(m, ws)]
    others = [ws for ws in found if not webkit.owns(lifecycle.origin(m, ws))]
    if not args.ws or not others:
        info("fetching the mirror from GitHub")
        mirror.configure(m, home)
        mirror.fetch(m, home)
    # A repository that is not WebKit's may ask for a login: a person's, held by each fetch's own process.
    held = lifecycle.logins(inv) if others else {}
    for ws in found:
        info("fetching every remote in %s" % ws.name)
        if ws in others:
            lifecycle.fetch_other(inv, ws, held)
        else:
            lifecycle.fetch(m, ws)

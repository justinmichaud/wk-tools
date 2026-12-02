"""List the workspaces.

On a server, its own: name, server, driver, state, and the repository it is a checkout of (its origin). Elsewhere, every workspace name the controller holds and the
server holding it."""

from wk.api import client
from wk.core.decl import CONTROLLER, SERVERS, WORKSTATION, Command
from wk.workspace import lifecycle

COMMAND = Command(on=WORKSTATION + CONTROLLER + SERVERS, readonly=True)


def main(args, inv):
    if inv.fleet.here.holds_workspaces:
        for ws in sorted(lifecycle.listing(inv, inv.here), key=lambda ws: ws.name):
            print(("%-24s %-16s %-10s %-10s %s" % (ws.name, ws.server, ws.driver, ws.state, lifecycle.origin(inv.here, ws) or "")).rstrip())
    else:
        for name, server in sorted(client.holders(inv).items()):
            print("%-24s %s" % (name, server))

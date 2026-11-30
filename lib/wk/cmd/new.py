"""Make a workspace: a checkout of WebKit, and its container where the server has one.

The name is first reserved with the controller, which refuses a name another server holds, naming it. A controller
that does not answer is a barrier: forced, the workspace is made here with no reservation. The mirror is fetched from
GitHub first, then the checkout is cloned from it with its objects hard-linked: today's WebKit, with the remotes origin,
wpe, fork and forkwpe wired and every one fetched. A mirror that cannot be fetched is a barrier: forced, the clone is of
the mirror as it is. It holds a lock on the workspace's `.making` for as long as it runs, so a second `wk new` of the name
is refused meanwhile. Killed and typed again, it remakes the workspace from wherever it got to."""

from wk.api import client
from wk.core.decl import SERVERS, Command
from wk.workspace import lifecycle

COMMAND = Command(on=SERVERS, takes=("ws",))


def main(args, inv):
    lifecycle.check(args.ws)
    client.reserve(inv, args.ws)
    return lifecycle.make(inv, args.ws)

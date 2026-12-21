"""Make a workspace: a checkout of WebKit or of the repository named, and its container where the server has one.

The name is first reserved with the controller, which refuses a name another server holds, naming it. A controller
that does not answer is a barrier: forced, the workspace is made here with no reservation. The mirror is fetched from
GitHub first, then the checkout is cloned from it with its objects hard-linked: today's WebKit, with the remotes origin,
wpe, fork and forkwpe wired and every one fetched. A mirror that cannot be fetched is a barrier: forced, the clone is of
the mirror as it is. It holds a lock on the workspace's `.making` for as long as it runs, so a second `wk new` of the name
is refused meanwhile. Killed and typed again, it remakes the workspace from wherever it got to.

`wk new <ws> <repo>` makes a workspace of another git repository instead, named by its address on a host wk holds
a login for, which is its origin as typed: `git@github.com:<owner>/<name>.git` or
`ssh://git@gitlab.igalia.com:4429/<path>.git` goes over ssh with the one ssh key the store holds (`ssh-key`),
given to this command as the logins are and held by an ssh agent of its own for as long as it runs (nothing rests on
the server; the key is registered with each host once, `wk key check`), and
`https://github.com/<owner>/<name>.git` over HTTPS with the store's login for that host, asked of the controller as
`wk enter` asks and held by that one git process. The token reads public repositories; a private one is named by
its ssh address. An agent's `wk new` holds no login and no key, and reaches a public repository alone. `wk enter`,
`wk ai`, `wk zed` and `wk rm` work in it as in any workspace, and a push from `wk enter` goes the way the origin
says; `wk build`, `wk run` and `wk test` are WebKit's. A <repo> that is WebKit's own is a workspace of WebKit, as
with none."""

from wk import webkit
from wk.api import client
from wk.core.decl import SERVERS, Command
from wk.workspace import lifecycle, repo

COMMAND = Command(on=SERVERS, takes=("ws", "repo?"), runs=True, logins=True)


def main(args, inv):
    lifecycle.check(args.ws)
    origin = args.repo and repo.origin(args.repo)
    client.reserve(inv, args.ws)
    if not origin or webkit.owns(origin):
        return lifecycle.make(inv, args.ws)
    return lifecycle.make(inv, args.ws, origin, args.repo, lifecycle.logins(inv))

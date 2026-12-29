"""Open a workspace in Zed, on the server that holds it.

The controller says which server holds <ws>; its checkout there is opened as Zed's remote project. On a Linux server
that is `ssh://<user>@wk-<ws>.<server>/<checkout>`, the workspace's container by its own name, which the workstation's
ssh config reaches through the server (`wk sshd`): Zed's remote server, its language servers (the SDK's clangd) and its
terminal run in the container. On a Mac, whose workspace is its checkout, it is `ssh://<user>@<server>/<checkout>`."""

from wk.api import client
from wk.core.act import die
from wk.core.decl import WORKSTATION, Command

COMMAND = Command(on=WORKSTATION, takes=("ws",))


def main(args, inv):
    server = client.holders(inv).get(args.ws)
    if server is None:
        die("no server holds a workspace named %s: `wk ls` lists them" % args.ws)
    conf = inv.fleet.get(server)
    user = conf.get("user")
    host = "wk-%s.%s" % (args.ws, server) if conf.driver == "container" else server
    src = "%s/ws/%s/src" % (inv.wk_home_on(inv.machine(server)), args.ws)
    return inv.here.act(["zed", "ssh://%s%s%s" % (user + "@" if user else "", host, src)]).rc

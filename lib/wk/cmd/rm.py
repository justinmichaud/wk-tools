"""Remove a workspace: its container, its checkout and its build, and on a Mac Xcode's DerivedData of its checkout;
then its name is released with the controller.

Refused while a task of the workspace is queued or running (`wk stop <ws>` ends them), and while a `wk new` is making it. Its one question
names what the removal would lose: the files of the tree that are not committed, and the commits on no remote with
their branches. A name this server holds with no workspace here, which a removal killed before its release leaves,
is released. Its ended tasks and their logs go, but a build or test the rest guard still counts (guards.resting), which
`wk gc` takes later."""

from wk.agent import session
from wk.api import client
from wk.bench import guards
from wk.core.act import barrier, confirm, die, info
from wk.core.decl import SERVERS, Command
from wk.core.errors import BUSY
from wk.core.seams import ABSENT, CREATING
from wk.workspace import lifecycle

COMMAND = Command(on=SERVERS, takes=("ws",), destructive=True)


DERIVED = "/Library/Developer/Xcode/DerivedData"


def derived_data(m, ws):
    """Xcode's DerivedData folders of the workspace's checkout: ~/Library/Developer/Xcode/DerivedData/WebKit-<hash>, each
    naming its checkout in its info.plist's WorkspacePath (tolken, 2026-12-10: 42 GB of removed workspaces' stayed, 6 to
    11 GB each, extra-tooling-issues.md 6). A machine with no such directory has none."""
    root = m.home + DERIVED
    found = []
    for name in sorted(m.listdir(root)) if m.exists(root) else []:
        r = m.run(["plutil", "-extract", "WorkspacePath", "raw", "-o", "-", "%s/%s/info.plist" % (root, name)])
        if r.ok and r.out.strip().rstrip("/") + "/" == ws.path + "/" or r.ok and r.out.strip().startswith(ws.path + "/"):
            found.append("%s/%s" % (root, name))
    return found


def main(args, inv):
    lifecycle.check(args.ws)
    ws = lifecycle.find(inv, inv.here, args.ws)
    if ws.state == ABSENT:
        if client.holders(inv).get(ws.name) != ws.server:
            die("no workspace named %s on %s: `wk ls` lists them" % (ws.name, ws.server))
        confirm("release the name %s, which %s holds with no workspace?" % (ws.name, ws.server))
        client.release(inv, ws.name)
        info("released the name %s" % ws.name)
        return
    if ws.state == CREATING:
        barrier("a `wk new %s` is making it on %s: wait for it to end" % (ws.name, ws.server), BUSY)
    tasks = [t for t in inv.tasks(inv.here).status() if not t.ended and t.ws == ws.name]
    if tasks:
        barrier("workspace %s has a %s task (%s): wait for it, or end it with `wk stop %s`"
                % (ws.name, tasks[0].state, tasks[0].label, ws.name), BUSY)
    lost = lifecycle.unsaved(inv.here, ws)
    confirm("remove workspace %s on %s, with its checkout and its build%s?" % (ws.name, ws.server, lost and ", and with them " + lost))
    lifecycle.wipe(inv, inv.here, ws)
    for path in derived_data(inv.here, ws):
        inv.here.remove(path)
        info("removed %s, Xcode's DerivedData of %s" % (path, ws.name))
    # Nothing of it stays behind: its ended tasks and their logs, and what Claude Code kept of its checkout; but for a build
    # or test the rest guard still counts, which `wk gc` takes once it is older.
    inv.tasks(inv.here).forget([t.id for t in inv.tasks(inv.here).status() if t.ended and t.ws == ws.name and not guards.resting(inv, t)])
    session.forget(inv.here, ws.path + "/src")
    client.release(inv, ws.name)
    info("removed workspace %s from %s%s" % (ws.name, ws.server, lost and ", with " + lost))

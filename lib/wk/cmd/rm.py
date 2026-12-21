"""Remove workspaces: each one's container, checkout and build, and on a Mac Xcode's DerivedData of its checkout; then
its name is released with the controller.

`wk rm a b 'ab-*'` removes several: a word with `*`, `?` or `[` is every workspace name it matches, quoted so the shell
leaves it to wk. Typed off a server, each server holding some of them is asked for its own.

Refused while a task of the workspace is queued or running (`wk stop <ws>` ends them), and while a `wk new` is making
it. Its one question, for every workspace together, names what each removal would lose: the files of the tree that are
not committed, and the commits on no remote with their branches. A name this server holds with no workspace here, which
a removal killed before its release leaves, is released. Its ended tasks and their logs go, but a build or test the rest
guard still counts (guards.resting), which `wk gc` takes later."""

from wk.agent import session
from wk.api import client
from wk.bench import guards
from wk.core.act import barrier, confirm, die, info
from wk.core.decl import SERVERS, Command, matching
from wk.core.errors import BUSY
from wk.core.seams import ABSENT, CREATING
from wk.workspace import lifecycle
from wk.workspace.place import place

COMMAND = Command(on=SERVERS, takes=("ws...",), destructive=True)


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


def judged(inv, names):
    """[(Workspace, what its removal would lose)] for the names, in order; what is lost is None for a name this server
    holds with no workspace, which is released alone. A name held nowhere here ends the command, and a workspace a
    `wk new` makes or a queued or running task uses is a barrier, before anything is asked."""
    holders, live, out = None, [t for t in inv.tasks(inv.here).status() if not t.ended], []
    for name in names:
        lifecycle.check(name)
        ws = lifecycle.find(inv, inv.here, name)
        if ws.state == ABSENT:
            holders = holders if holders is not None else client.holders(inv)
            if holders.get(ws.name) != ws.server:
                die("no workspace named %s on %s: `wk ls` lists them" % (ws.name, ws.server))
            out.append((ws, None))
            continue
        if ws.state == CREATING:
            barrier("a `wk new %s` is making it on %s: wait for it to end" % (ws.name, ws.server), BUSY)
        tasks = [t for t in live if t.ws == ws.name]
        if tasks:
            barrier("workspace %s has a %s task (%s): wait for it, or end it with `wk stop %s`"
                    % (ws.name, tasks[0].state, tasks[0].label, ws.name), BUSY)
        out.append((ws, lifecycle.unsaved(inv.here, ws)))
    return out


def question(plan):
    """The one question: in a sentence for one workspace, a line each for several."""
    def said(ws, lost, where=""):
        if lost is None:
            return "the name %s, which %s holds with no workspace" % (ws.name, ws.server)
        return "workspace %s%s, with its checkout and its build%s" % (ws.name, where, lost and ", and with them " + lost)
    server = plan[0][0].server
    if len(plan) == 1:
        return "%s %s?" % ("release" if plan[0][1] is None else "remove", said(*plan[0], where=" on " + server))
    return "on %s, this removes:\n%s\nremove these %d?" % (server, "\n".join("  " + said(*p) for p in plan), len(plan))


def main(args, inv):
    root = place(inv, inv.here)[1] + "/ws"
    plan = judged(inv, matching(args.ws, inv.here.listdir(root) if inv.here.exists(root) else []))
    confirm(question(plan))
    for ws, lost in plan:
        if lost is None:
            client.release(inv, ws.name)
            info("released the name %s" % ws.name)
        else:
            remove(inv, ws, lost)


def remove(inv, ws, lost):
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

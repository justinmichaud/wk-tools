"""The agents' part of `wk doctor` and of the cache `wk gc` keeps."""

import re

from wk.agent import session
from wk.core.hooks import MISSING, OK, UNKNOWN, DoctorRow, GcRow
from wk.core.vars import VARS

NODE = tuple(int(n) for n in VARS["wk_node"].split("."))    # the oldest node pi runs on


def pins(inv, conf):
    """The pinned Claude Code (an earlier pin's is reclaimed) and pi's npm prefix."""
    return ["agents/claude/" + VARS["wk_claude_version"], "agents/pi"]


def node(m):
    """(ok | missing | unknown, why) for the node pi needs."""
    r = m.run(["node", "--version"])
    found = re.match(r"v(\d+)\.(\d+)\.", r.out)
    if not r.ok:
        return MISSING, "no node runs"
    if not found:
        return UNKNOWN, "node --version printed %r" % r.out.strip()
    if tuple(map(int, found.groups())) < NODE:
        return MISSING, "node %s is older than %s" % (r.out.strip(), VARS["wk_node"])
    return OK, r.out.strip()


def doctor(inv, conf, ws):
    if not conf.holds_workspaces or ws:
        return []
    m, fix = inv.machine(conf.name), "wk machine setup %s, typed on %s" % (conf.name, inv.fleet.controller.name)
    home = inv.wk_home_on(m)

    def row(name, paths, detail):
        good = all(m.exists(path) for path in paths)
        return DoctorRow(name, OK if good else MISSING, "" if good else detail, "" if good else fix)
    status, why = node(m)
    return [row("claude", [session.claude_bin(home)], "no Claude Code %s in the cache" % VARS["wk_claude_version"]),
            DoctorRow("node", status, why, "" if status == OK else "install node >= %s and npm on %s, then: %s" % (VARS["wk_node"], conf.name, fix)),
            row("pi", [session.pi_bin(home)], "no pi in the cache"),
            row("agent config", [m.home + "/.claude/" + name for name in ("CLAUDE.md", "settings.json")],
                "CLAUDE.md or settings.json is absent from ~/.claude")]



def gc(inv, conf):
    """What Claude Code keeps of a workspace's checkout once the workspace is gone, which `wk rm` takes but an older wk
    or a killed one left: its sessions, and its start-up answers in ~/.claude.json."""
    if not conf.holds_workspaces:
        return []
    m = inv.machine(conf.name)
    ws_dir = inv.wk_home_on(m) + "/ws/"
    rows = []
    for name in session.kept_workspaces(m, ws_dir):
        if not m.exists(ws_dir + name):
            rows.append(GcRow("claude %s" % name, "Claude Code's sessions and answers of the removed workspace %s" % name,
                              lambda name=name: session.forget(m, ws_dir + name + "/src")))
    return rows

"""The agents' part of `wk doctor` and of the cache `wk gc` keeps."""

from wk.agent import session
from wk.core.hooks import MISSING, OK, DoctorRow, GcRow
from wk.core.vars import VARS


def pins(inv, conf):
    """The pinned Claude Code (an earlier pin's is reclaimed), which every kind of machine is given: a server for its
    agents, the controller for `wk key login`, a workstation for the person's `claude`. A server's agents role installs
    the pinned node and the pinned pi's npm prefix too."""
    claude = ["agents/claude/" + VARS["wk_claude_version"]]
    return claude + ["agents/pi/" + VARS["wk_pi_version"], "node-" + VARS["wk_node"]] if conf.holds_workspaces else claude


def doctor(inv, conf, ws):
    if not conf.holds_workspaces or ws:
        return []
    m, fix = inv.machine(conf.name), "wk machine setup %s, typed on %s" % (conf.name, inv.fleet.controller.name)
    home = inv.wk_home_on(m)

    def row(name, paths, detail):
        good = all(m.exists(path) for path in paths)
        return DoctorRow(name, OK if good else MISSING, "" if good else detail, "" if good else fix)
    return [row("claude", [session.claude_bin(home)], "no Claude Code %s in the cache" % VARS["wk_claude_version"]),
            row("node", [session.node_bin(home) + "/node"], "no node %s in the cache" % VARS["wk_node"]),
            row("pi", [session.pi_bin(home)], "no pi %s in the cache" % VARS["wk_pi_version"]),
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

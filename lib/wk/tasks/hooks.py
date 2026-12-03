"""What a server needs for tasks: the pinned pueue and its daemon."""

from wk.bench import guards
from wk.core.hooks import MISSING, OK, DoctorRow, GcRow
from wk.tasks.pueue import VERSION, Pueue


def pins(inv, conf):
    """The pinned pueue, which a server alone is given."""
    return ["pueue-" + VERSION] if conf.holds_workspaces else []


def doctor(inv, conf, ws):
    if ws is not None or not conf.holds_workspaces:
        return []
    m, remedy = inv.machine(conf.name), "wk machine setup %s, typed on %s" % (conf.name, inv.fleet.controller.name)
    pueue = Pueue(inv, m)
    installed = all(m.exists("%s/%s" % (pueue.bin, tool)) for tool in ("pueue", "pueued"))
    r = m.run(pueue.argv("status", "--json"))
    rows = [DoctorRow("pueue", OK, VERSION) if installed else DoctorRow("pueue", MISSING, "%s is not in %s" % (VERSION, pueue.bin), remedy)]
    if not r.ok:
        return rows + [DoctorRow("pueued", MISSING, "the daemon does not answer", remedy)]
    return rows + [DoctorRow("pueued", OK)]


def gc(inv, conf):
    """The ended tasks of a workspace that is gone, and their logs, which `wk rm` takes but an older wk or a killed one
    left, and a build or test once the rest guard no longer counts it (guards.resting)."""
    if not conf.holds_workspaces:
        return []
    m = inv.machine(conf.name)
    tasks, ws_dir, gone = inv.tasks(m), inv.wk_home_on(m) + "/ws/", {}
    for task in tasks.status():
        if task.ended and task.ws and not m.exists(ws_dir + task.ws) and not guards.resting(inv, task):
            gone.setdefault(task.ws, []).append(task.id)
    return [GcRow("tasks %s" % name, "%d ended tasks of the removed workspace %s, and their logs" % (len(ids), name),
                  lambda ids=ids: tasks.forget(ids)) for name, ids in sorted(gone.items())]

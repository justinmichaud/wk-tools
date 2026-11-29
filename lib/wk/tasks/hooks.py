"""What a server needs for tasks: the pinned pueue, its daemon, and the one-at-a-time build group."""

import json

from wk.core.hooks import MISSING, OK, UNKNOWN, DoctorRow, GcRow
from wk.tasks.pueue import LIMITS, VERSION, Pueue


def pins(inv, conf):
    return ["pueue-" + VERSION]


def doctor(inv, conf, ws):
    if ws is not None or not conf.holds_workspaces:
        return []
    m, remedy = inv.machine(conf.name), "wk machine setup %s" % conf.name
    pueue = Pueue(inv, m)
    installed = all(m.exists("%s/%s" % (pueue.bin, tool)) for tool in ("pueue", "pueued"))
    r = m.run(pueue.argv("status", "--json"))
    rows = [DoctorRow("pueue", OK, VERSION) if installed else DoctorRow("pueue", MISSING, "%s is not in %s" % (VERSION, pueue.bin), remedy)]
    if not r.ok:
        return rows + [DoctorRow("pueued", MISSING, "the daemon does not answer", remedy),
                       DoctorRow("build group", UNKNOWN, "the daemon does not answer", remedy)]
    limit = json.loads(r.out)["groups"].get("build", {}).get("parallel_tasks")
    return rows + [DoctorRow("pueued", OK), DoctorRow("build group", OK, "one build at a time") if limit == LIMITS["build"]
                   else DoctorRow("build group", MISSING, "its parallel limit is %s, not %d" % (limit, LIMITS["build"]), remedy)]


def gc(inv, conf):
    """The ended tasks of a workspace that is gone, and their logs, which `wk rm` takes but an older wk or a killed one
    left."""
    if not conf.holds_workspaces:
        return []
    m = inv.machine(conf.name)
    tasks, ws_dir, gone = inv.tasks(m), inv.wk_home_on(m) + "/ws/", {}
    for task in tasks.status():
        if task.ended and task.ws and not m.exists(ws_dir + task.ws):
            gone.setdefault(task.ws, []).append(task.id)
    return [GcRow("tasks %s" % name, "%d ended tasks of the removed workspace %s, and their logs" % (len(ids), name),
                  lambda ids=ids: tasks.forget(ids)) for name, ids in sorted(gone.items())]

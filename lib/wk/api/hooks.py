"""The controller's API in `wk doctor`: whether it answers this machine, asked from here as a command would ask it; on the
controller, whether each shared machine's tunnel runs."""

from wk.api import client
from wk.core.hooks import MISSING, OK, UNKNOWN, DoctorRow


def doctor(inv, conf, ws):
    if ws is not None:
        return []
    controller = inv.fleet.controller.name
    status, doc = client.ask(inv, "GET", "/ws")
    # The controller reports each shared machine's tunnel; a shared machine asks through its own.
    rows = [tunnel(inv, conf, shared) for shared in inv.fleet.machines() if shared.gateway] if conf.kind == "controller" else []
    remedy = client.tunnel(inv) if conf.gateway else ("wk machine setup %s --stage controller; and the tailnet's policy lets %s reach %s:%d"
                                                      % (controller, conf.name, controller, client.port(inv.fleet.controller)))
    if status == 200:
        return [DoctorRow("api", OK, "%s answers: %d workspace names" % (controller, len(doc.get("names", {}))))] + rows
    return [DoctorRow("api", MISSING if status else UNKNOWN, client.said(inv, status, doc), remedy)] + rows


def tunnel(inv, conf, shared):
    """On the controller, one row per shared machine off the tailnet: whether its tunnel's unit runs."""
    unit = "wk-tunnel-%s" % shared.name
    r = inv.machine(conf.name).run(["systemctl", "--user", "is-active", unit])
    state = r.out.strip() or r.err.strip() or "no answer (exit %d)" % r.rc
    return DoctorRow("tunnel", OK if state == "active" else MISSING, "%s: %s" % (unit, state),
                     "`systemctl --user status %s` says why; `wk machine setup %s` starts it again" % (unit, shared.name))

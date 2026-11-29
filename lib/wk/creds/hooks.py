"""Credentials in `wk doctor`: what delivery leaves on a server, and the store and the injector on the controller."""

from wk.core import hooks
from wk.core.hooks import MISSING, OK, UNKNOWN, DoctorRow
from wk.api import client
from wk.creds import agent, injector, net


# What an older wk wrote under a server's secrets/ for the push keys, the controller's rotation and a person's
# credentials at rest, which no server holds now (DESIGN.md, Credentials): the credentials role removes it.
LEFT = ("deploy", "credentials.sh", "ssh_config", "known_hosts", "rotate-key")


def delivered(inv, conf, m, wk):
    """One row for what delivery leaves on a server, and nothing an older wk left there."""
    want = {"%s/%s/.credentials.json" % (wk, agent.LOGIN_DIR): "600", "%s/%s" % (wk, agent.CA): "644",
            wk + "/secrets": "d700", wk + "/secrets/env.sh": "600", m.home + "/.pi/agent/models.json": "600"}
    lacking = hooks.lacking(m, want)
    left = [path for path in ("%s/secrets/%s" % (wk, name) for name in LEFT) if m.exists(path)]
    said = "; ".join(filter(None, [lacking and "absent or wrongly moded: " + ", ".join(sorted(lacking)),
                                   left and "left by an older wk: " + ", ".join(left)]))
    return DoctorRow("credentials", MISSING if said else OK, said,
                     "wk machine setup %s --stage credentials, typed on %s" % (conf.name, inv.fleet.controller.name))


def holds(status, body):
    """The injector answers a plain request with its banner and whether it holds a login."""
    said = body.decode(errors="replace").splitlines()
    if not said or not said[0].startswith(injector.BANNER.decode()):
        return False, "something else answers there"
    if said[1:] != ["login held"]:
        return False, "".join(said[1:])
    return True, "it holds the claude.ai login"


def answering(url, remedy):
    """The injector's row: it is asked one plain request."""
    try:
        good, detail = holds(*net.request("GET", url))
    except net.NoAnswer as e:
        return DoctorRow("injector", UNKNOWN, "%s did not answer (%s)" % (url, e), remedy)
    return DoctorRow("injector", OK if good else MISSING, detail, remedy)


def through_tunnel(inv, wk, timeout=net.TIMEOUT):
    """On a shared machine off the tailnet: (whether the injector answers through the tunnel's socket under `wk`, and
    holds the login; what it said, or why no answer came; whether any answer came)."""
    path = "%s/%s" % (wk, agent.INJECTOR_SOCKET)
    try:
        good, detail = holds(*net.request("GET", net.unix_url(path, "/"), timeout=timeout))
    except net.NoAnswer as e:
        return False, "nothing answers at %s (%s)" % (path, e), False
    return good, detail, True


def doctor(inv, conf, ws):
    if ws is not None:
        return []
    m = inv.machine(conf.name)
    if conf.holds_workspaces and conf.gateway:
        good, detail, answered = through_tunnel(inv, inv.wk_home_on(m))
        remedy = "wk machine setup %s --stage controller" % inv.fleet.controller.name if answered else client.tunnel(inv)
        row = DoctorRow("injector", OK if good else MISSING if answered else UNKNOWN, detail, remedy)
        return [delivered(inv, conf, m, inv.wk_home_on(m)), row]
    if conf.holds_workspaces:
        return [delivered(inv, conf, m, inv.wk_home_on(m))]
    store = inv.wk_home_on(m) + "/secrets"
    lacking = hooks.lacking(m, {store: "d700"})
    return [DoctorRow("secrets", MISSING if lacking else OK, lacking and "%s is absent or not mode 0700" % store or "",
                      "mkdir -m 700 %s, then `wk key set <name>` for each" % store),
            injector_row(inv, conf, m)]


def injector_row(inv, conf, m):
    """The controller asks its injector at its tailnet address, where it listens: its own name is loopback's there."""
    remedy = "wk machine setup %s --stage controller" % conf.name
    address, why = client.controller_address(inv, m)
    if not address:
        return DoctorRow("injector", UNKNOWN, why, remedy)
    return answering("http://%s:%s/" % (address, agent.port(inv)), remedy)

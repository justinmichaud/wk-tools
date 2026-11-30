"""Credentials in `wk doctor`: what delivery leaves on a server, and the store and the injector on the controller."""

from wk.core import hooks
from wk.core.hooks import MISSING, OK, UNKNOWN, DoctorRow
from wk.api import client
from wk.creds import agent, injector, net, rules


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


def is_login(text):
    try:
        injector.parse(text)
    except ValueError:
        return False
    return True


def at_rest(inv, conf, m, wk):
    """One row for a claude.ai login at rest on a server, which none should hold: one Claude's /login wrote in its own
    place, as it does when `claude` is typed by hand while the injector cannot serve, or over the placeholder. The
    credentials role removes each."""
    found = [path for path in (m.home + "/.claude/.credentials.json",) if m.exists(path)]
    placeholder = "%s/%s/.credentials.json" % (wk, agent.LOGIN_DIR)
    if is_login(m.read(placeholder) or ""):
        found.append(placeholder + ", in place of the placeholder")
    remedy = "wk machine setup %s --stage credentials, typed on %s" % (conf.name, inv.fleet.controller.name)
    if found:
        return DoctorRow("claude login", MISSING, "a claude.ai login at rest, which no server holds: " + "; ".join(found), remedy)
    return DoctorRow("claude login", OK, "", remedy)


SOMETHING_ELSE = "something else answers there"
HELD = "login held"


def holds(status, body):
    """The injector answers a plain request with its banner and its state: "login held" and when its refresh token
    ends, or why it can give no request the login."""
    said = body.decode(errors="replace").splitlines()
    if not said or not said[0].startswith(injector.BANNER.decode()):
        return False, SOMETHING_ELSE
    state = "".join(said[1:])
    if state != HELD and not state.startswith(HELD + "; "):
        return False, state
    return True, "it holds the claude.ai login" + state[len(HELD):]


def relogin(inv):
    """What a person does when the injector's login is refused, ends soon or is missing."""
    return "log in to Claude again: `wk key login`, typed on %s" % inv.fleet.controller.name


def remedy_for(inv, good, detail, setup):
    """The injector's row's remedy: a new login when the injector says its login needs one (it names `wk key login`),
    else `setup`. A refresh that failed for now is tried again by the injector itself."""
    return relogin(inv) if not good and "`wk key login`" in detail else setup


def answering(inv, url, remedy):
    """The injector's row: it is asked one plain request."""
    try:
        good, detail = holds(*net.request("GET", url))
    except net.NoAnswer as e:
        return DoctorRow("injector", UNKNOWN, "%s did not answer (%s)" % (url, e), remedy)
    return DoctorRow("injector", OK if good else MISSING, detail, remedy_for(inv, good, detail, remedy))


def through_tunnel(inv, wk, timeout=net.TIMEOUT):
    """On a shared machine off the tailnet: (whether the injector answers through the tunnel's socket under `wk`, and
    holds the login; what it said, or why no answer came; whether any answer came)."""
    path = "%s/%s" % (wk, agent.INJECTOR_SOCKET)
    try:
        good, detail = holds(*net.request("GET", net.unix_url(path, "/"), timeout=timeout))
    except net.NoAnswer as e:
        return False, "nothing answers at %s (%s)" % (path, e), False
    return good, detail, True


def proven(inv, m):
    """(ok | bad | unknown, one line) of one request through the controller's injector that needs its login: the
    placeholder's request for Anthropic's model list, as an agent's would be, with the injector's CA alone trusted.
    No model is run."""
    address, why = client.controller_address(inv, m)
    if not address:
        return rules.UNKNOWN, why
    proxy = "http://%s:%s" % (address, agent.port(inv))
    headers = dict(rules.OAUTH_HEADERS, Authorization="Bearer " + injector.PLACEHOLDER)
    try:
        status, body = net.request("GET", rules.ANTHROPIC_API + "/v1/models?limit=1", headers, proxy=proxy,
                                   ca="%s/%s/ca.pem" % (inv.wk_home_on(m), agent.INJECTOR_DIR))
    except net.NoAnswer as e:
        return rules.UNKNOWN, "the injector at %s did not answer (%s)" % (proxy, e)
    if status == 200:
        return rules.OK, "Anthropic answered a request through the injector, which put the login on it"
    said = body.decode(errors="replace").strip().splitlines()
    return rules.BAD, "a request through the injector was answered HTTP %d%s" % (status, said and ": " + said[0][:300] or "")


def doctor(inv, conf, ws):
    if ws is not None:
        return []
    m = inv.machine(conf.name)
    if conf.holds_workspaces and conf.gateway:
        good, detail, answered = through_tunnel(inv, inv.wk_home_on(m))
        setup = "wk machine setup %s --stage controller" % inv.fleet.controller.name
        remedy = remedy_for(inv, good, detail, setup) if answered else client.tunnel(inv)
        row = DoctorRow("injector", OK if good else MISSING if answered else UNKNOWN, detail, remedy)
        return [delivered(inv, conf, m, inv.wk_home_on(m)), row, at_rest(inv, conf, m, inv.wk_home_on(m))]
    if conf.holds_workspaces:
        return [delivered(inv, conf, m, inv.wk_home_on(m)), at_rest(inv, conf, m, inv.wk_home_on(m))]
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
    return answering(inv, "http://%s:%s/" % (address, agent.port(inv)), remedy)

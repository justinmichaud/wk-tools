"""What a machine asks the controller's API (wk.api.server), over HTTP on the tailnet.

    reserve(inv, "x")      wk new: the name is this server's, or the command ends
    release(inv, "x")      wk rm: the name is free again
    holders(inv)           {name: server}: wk ls and wk zed off a server, and wk rm of a name with no workspace
    logins(inv)            wk enter: a person's GitHub and Bugzilla logins, for one session's environment
                           alone; nothing is written (DESIGN.md, Credentials). Given to the session the person's
                           own ssh agent reaches, which signs the controller's challenge

A request that changes the record is printed, not sent, under --dry-run. A shared machine off the tailnet asks over
the Unix socket <wk home>/run/api.sock, which the controller's tunnel forwards to the API (DESIGN.md, Shared machines)."""

import json

from wk.core import act
from wk.core import machine
from wk.core.act import barrier, die, info, warn
from wk.core.errors import NEEDS_PERSON
from wk.core.vars import VARS
from wk.creds import human, net, rules
from wk.workspace import drivers

LOGINS_TIMEOUT = 30
ADDRESS_TIMEOUT = 10
SOCKET = "run/api.sock"


def port(conf):
    return int(conf.get("api_port", VARS["wk_api_port"]))


def controller_address(inv, m=None):
    """(the controller's tailnet address, None), or (None, why), as machine m (this one) has it. On the controller its
    own name is loopback's, from /etc/hosts, where nothing listens: the tailnet is asked for the address, everywhere.
    In a workspace's container there is no tailscale (the person's Zed terminal there, 2026-12-29: `wk enter` held no
    login, "the controller, alce, did not answer"), and the name is asked of the resolver, the host's own through the
    host network (podman's copy of its resolv.conf), which answers the tailnet's names: `getent hosts alce` there gave
    its tailnet address."""
    name, m = inv.fleet.controller.name, m or inv.here
    if drivers.inside(m):
        r = m.run(["getent", "hosts", name], timeout=ADDRESS_TIMEOUT)
        if not r.ok or not r.out.split():
            return None, "`getent hosts %s` in the container said %s" % (name, (r.err or r.out).strip() or "nothing")
        return r.out.split()[0], None
    r = m.run(machine.tailscale(["ip", "-4", name]), timeout=ADDRESS_TIMEOUT)
    if not r.ok or not r.out.split():
        return None, "`tailscale ip -4 %s` said %s" % (name, (r.err or r.out).strip() or "nothing")
    return r.out.split()[0], None


def ask(inv, method, path, timeout=None, body=None):
    """(status, the answer), or (None, {"message": why}) when the controller gave none. A change goes through `act`.
    The controller is reached at the address the tailnet gives its name: on the controller the name is loopback's."""
    controller = inv.fleet.controller
    if inv.fleet.here.gateway:
        url = net.unix_url("%s/%s" % (inv.wk_home, SOCKET), path)
    else:
        address, why = controller_address(inv)
        if not address:
            return None, {"message": why}
        url = "http://%s:%d%s" % (address, port(controller), path)
    data = {"body": json.dumps(body).encode(), "headers": {"Content-Type": "application/json"}} if body is not None else {}
    send = lambda: rules.ask(method, url, **dict(data, **({"timeout": timeout} if timeout else {})))     # noqa: E731
    return send() if method == "GET" else act.act(controller.name, "%s %s" % (method, path), send, (200, {}))


def tunnel(inv):
    """On a shared machine off the tailnet, where a person looks when the controller's tunnel to it is down."""
    return "on %s, `systemctl --user status wk-tunnel-%s` says why the tunnel is down; `wk machine setup %s` there starts it again" % (
        inv.fleet.controller.name, inv.fleet.here.name, inv.fleet.here.name)


def said(inv, status, doc):
    name = inv.fleet.controller.name
    if status is None and inv.fleet.here.gateway:
        return "the controller, %s, did not answer through its tunnel to %s (%s): %s" % (name, inv.fleet.here.name, doc["message"], tunnel(inv))
    if status is None:
        return "the controller, %s, did not answer (%s)" % (name, doc["message"])
    return "the controller, %s, answered HTTP %d: %s" % (name, status, doc.get("message", ""))


def reserve(inv, name):
    status, doc = ask(inv, "PUT", "/ws/" + name)
    if status == 409:
        die("workspace %s is %s's: `wk rm %s` there removes it, or pick another name" % (name, doc.get("holder"), name))
    if status != 200:
        barrier("%s\n    so %s is not reserved for this server; forced, the workspace is made here with no reservation"
                % (said(inv, status, doc), name), NEEDS_PERSON)


def release(inv, name):
    status, doc = ask(inv, "DELETE", "/ws/" + name)
    if status == 409:
        warn("the name %s is %s's, so it is left as it is" % (name, doc.get("holder")))
    elif status not in (200, 404):
        barrier("%s\n    so the name %s is still reserved: `wk rm %s` again releases it" % (said(inv, status, doc), name, name), NEEDS_PERSON)


def holders(inv):
    status, doc = ask(inv, "GET", "/ws")
    if status != 200 or not isinstance(doc.get("names"), dict):
        die("%s\n    so which server holds which workspace is unknown: check `tailscale status`" % said(inv, status, doc), NEEDS_PERSON)
    return doc["names"]


def logins(inv, what="this shell"):
    """The person's logins, {variable: value}, for one session's environment alone: nothing is written. None, said,
    when they cannot be had."""
    sock = inv.env.get("SSH_AUTH_SOCK")
    if not sock:
        warn("%s has no ssh agent of the person's, so it holds no login of theirs: the logins are given to the session the "
             "person's own ssh agent reaches, `wk enter` typed on the workstation or the controller, or Zed's terminal there" % what)
        return None
    status, doc = ask(inv, "GET", "/challenge")
    if status != 200 or not isinstance(doc.get("challenge"), str) or not isinstance(doc.get("key"), str):
        warn("%s\n    so %s holds no login of the person's" % (said(inv, status, doc), what))
        return None
    signed = human.sign(inv.here, sock, doc["challenge"], doc["key"])
    if not signed.ok:
        warn("the ssh agent this session reaches does not hold the git hosts' key (`%s`), so %s holds no login of the "
             "person's: `ssh-add ~/.ssh/%s` where wk was typed" % (doc["key"][:60] + "...", what, rules.SSH_KEY_FILE))
        return None
    status, doc = ask(inv, "POST", "/logins", LOGINS_TIMEOUT, {"challenge": doc["challenge"], "signature": signed.out})
    if act.flags.dry_run:
        return {}
    env = doc.get("env") if status == 200 else None
    if not (isinstance(env, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in env.items())):
        warn("%s\n    so %s holds no login of the person's" % (said(inv, status, doc) if status != 200 else
             "the controller's answer holds no logins", what))
        return None
    info("this session holds the logins (%s) in its memory alone" % (", ".join(sorted(env)) or "none"))
    return env

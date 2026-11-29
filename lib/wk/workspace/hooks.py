"""What doctor reports and gc reclaims for workspaces: the mirror, the container driver's build environment (podman,
subordinate ids and the SDK image), one workspace's state, remotes and git-webkit setup, and half-made workspaces."""

import re

from wk.core.hooks import MISSING, OK, UNKNOWN, DoctorRow, GcRow
from wk import webkit
from wk.api import client
from wk.core.seams import BROKEN, READY
from wk.workspace import lifecycle, mirror
from wk.webkit import PROJECT
from wk.workspace.place import image, place


def subids(m):
    """Rootless podman maps a container's other users onto the ranges /etc/subuid and /etc/subgid grant this one."""
    user = m.run(["id", "-un"]).out.strip()
    lacking = [f for f in ("/etc/subuid", "/etc/subgid") if not any(line.startswith(user + ":") for line in (m.read(f) or "").splitlines())]
    return DoctorRow("subordinate ids", MISSING if lacking else OK, "no range for %s in %s" % (user, " or ".join(lacking)) if lacking else "",
                     "on %s: sudo usermod --add-subuids 100000-165535 --add-subgids 100000-165535 %s" % (m.name, user))


def sdk(m, conf):
    r = m.run(["podman", "image", "exists", image(conf)])
    status = OK if r.ok else MISSING if r.rc == 1 else UNKNOWN
    return DoctorRow("sdk image", status, image(conf) if r.rc < 2 else "podman failed (exit %d): %s" % (r.rc, r.err.strip()),
                     "wk machine setup %s" % conf.name)


def environment(m, conf):
    """The rows of the container driver's build environment; the plain driver has none."""
    if conf.driver == "plain":
        return []
    return [DoctorRow("podman", OK if m.run(["podman", "--version"]).ok else MISSING, "", "install podman on %s" % conf.name),
            subids(m), sdk(m, conf)]


def remote(config, name):
    """The url of the remote `name` in a .git/config's text, or None."""
    found = re.search(r'^\[remote "%s"\]\n((?:[ \t].*\n?)*)' % re.escape(name), config, re.M)
    url = found and re.search(r"^[ \t]*url[ \t]*=[ \t]*(\S+)", found.group(1), re.M)
    return url.group(1) if url else None


def one(m, ws):
    """A workspace's rows: its state, its remotes as `wk new` wires them, and git-webkit's setup of its checkout."""
    config = m.read(ws.path + "/src/.git/config") or ""
    wrong = ["%s is %s, not %s" % (name, url or "absent", want)
             for name, want, url in (("origin", PROJECT["upstream"], remote(config, "origin")), ("fork", PROJECT["fork"], remote(config, "fork")))
             if url != want]
    return [DoctorRow("workspace", OK if ws.state == READY else MISSING, ws.state, "`wk enter %s` starts its container" % ws.name),
            DoctorRow("remotes", MISSING if wrong else OK, "; ".join(wrong),
                      "`wk enter %s -- git remote set-url <remote> <url>`, or `wk rm %s` and `wk new %s`" % ((ws.name,) * 3)),
            DoctorRow("git-webkit", OK if webkit.set_up(config) else MISSING, "" if webkit.set_up(config) else "the checkout is not set up",
                      "a person's first `wk enter %s` sets it up" % ws.name)]


def doctor(inv, conf, ws):
    if not conf.holds_workspaces:
        return []
    if ws is not None:
        return one(inv.machine(conf.name), ws)
    m = inv.machine(conf.name)
    home = place(inv, m)[1]
    held = m.read(mirror.where(home) + "/config") == mirror.CONFIG and mirror.fetched(m, home)
    return [DoctorRow("mirror", OK if held else MISSING, mirror.where(home), "wk sync")] + environment(m, conf)


def reclaim(inv, m, ws):
    """A half-made workspace is wiped and its name released, as `wk rm` releases it last: else the controller holds the
    name for this server with no workspace."""
    lifecycle.wipe(inv, m, ws)
    client.release(inv, ws.name)


def gc(inv, conf):
    if not conf.holds_workspaces:
        return []
    m = inv.machine(conf.name)
    return [GcRow("workspace %s" % ws.name, "half-made on %s: no .ready, and no `wk new` is making it" % conf.name,
                  lambda ws=ws: reclaim(inv, m, ws))
            for ws in lifecycle.listing(inv, m) if ws.state == BROKEN and not lifecycle.made(m, ws)]

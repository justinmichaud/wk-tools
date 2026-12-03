"""What doctor reports and gc reclaims for workspaces: the container driver's build environment (podman, subordinate
ids, the SDK image and upstream's SDK checkout), one workspace's state, and half-made workspaces. What is WebKit's alone (the mirror, a
checkout's remotes and git-webkit's setup) is the webkit lane's."""

from wk.core.hooks import MISSING, OK, UNKNOWN, DoctorRow, GcRow
from wk.api import client
from wk.core.seams import BROKEN, READY
from wk.workspace import lifecycle
from wk.workspace.place import image, sdk, sdk_name


def subids(m):
    """Rootless podman maps a container's other users onto the ranges /etc/subuid and /etc/subgid grant this one."""
    user = m.run(["id", "-un"]).out.strip()
    lacking = [f for f in ("/etc/subuid", "/etc/subgid") if not any(line.startswith(user + ":") for line in (m.read(f) or "").splitlines())]
    return DoctorRow("subordinate ids", MISSING if lacking else OK, "no range for %s in %s" % (user, " or ".join(lacking)) if lacking else "",
                     "on %s: sudo usermod --add-subuids 100000-165535 --add-subgids 100000-165535 %s" % (m.name, user))


def sdk_image(m, conf):
    r = m.run(["podman", "image", "exists", image(conf)])
    status = OK if r.ok else MISSING if r.rc == 1 else UNKNOWN
    return DoctorRow("sdk image", status, image(conf) if r.rc < 2 else "podman failed (exit %d): %s" % (r.rc, r.err.strip()),
                     "wk machine setup %s" % conf.name)


def checkout(inv, m, conf):
    """upstream's webkit-container-sdk at the image's tag, whose wkdev-create and wkdev-enter the container driver runs."""
    path = sdk(inv.wk_home_on(m))
    there = m.exists(path + "/.wkdev-sdk-root")
    return DoctorRow("sdk checkout", OK if there else MISSING, path if there else "no %s" % path, "wk machine setup %s" % conf.name)


def environment(inv, m, conf):
    """The rows of the container driver's build environment; the plain driver has none."""
    if conf.driver == "plain":
        return []
    return [DoctorRow("podman", OK if m.run(["podman", "--version"]).ok else MISSING, "", "install podman on %s" % conf.name),
            subids(m), sdk_image(m, conf), checkout(inv, m, conf)]


def doctor(inv, conf, ws):
    if not conf.holds_workspaces:
        return []
    if ws is not None:
        return [DoctorRow("workspace", OK if ws.state == READY else MISSING, ws.state, "`wk enter %s` starts its container" % ws.name)]
    return environment(inv, inv.machine(conf.name), conf)


def pins(inv, conf):
    """The SDK checkout, which a server of the container driver alone is given."""
    return [sdk_name()] if conf.holds_workspaces and conf.driver == "container" else []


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

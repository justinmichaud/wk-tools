"""The provisioning lane's own rows: wk itself on a server, what the controller needs, and the downloads in a cache no
lane pins."""

from wk.core import hooks, seams
from wk.core.errors import Refused
from wk.core.act import die
from wk.core.vars import VARS
from wk.provision import rows
from wk import webkit


def doctor(inv, conf, ws):
    if ws is not None:
        return []
    if conf.kind == "workstation":
        return rows.workstation(inv, conf)
    return rows.server(inv, conf) if conf.holds_workspaces else rows.controller(inv, conf)


def pins(inv, conf):
    """The downloads no other lane owns. samply: a workstation's and a server's, but a shared machine off the tailnet,
    which is given none. A Mac's build tools. A workstation's Ansible, which its tests run. The controller's: websocat,
    the Xcode a Mac is installed from, and Ubuntu's image for each Linux server's release and architecture."""
    if conf.kind == "workstation":
        return ["ansible-" + VARS["wk_ansible_wheels"]["ansible"]["version"], "samply-" + VARS["wk_samply_version"]]
    if conf.kind != "controller":
        tools = ["%s-%s" % (name, VARS["wk_%s_version" % name]) for name in webkit.MAC_TOOLS] if conf.kind == "mac" else []
        return tools + ([] if conf.gateway else ["samply-" + VARS["wk_samply_version"]])
    images = {VARS["wk_ubuntu"][c.get("os")][c.get("arch")]["url"].rsplit("/", 1)[-1] for c in inv.fleet.machines()
              if c.kind == "linux" and c.get("os") in VARS["wk_ubuntu"] and c.get("arch") in VARS["wk_ubuntu"][c.get("os")]}
    return ["websocat-" + VARS["wk_websocat_version"], VARS["wk_xcode_xip"]] + sorted(images)


def stale(m, path, rel):
    r = m.run(["du", "-sk", path])
    if not r.ok:
        die("cannot size %s on %s: %s" % (path, m.name, r.err.strip()))
    return hooks.GcRow("cache/" + rel, "%d MB" % (int(r.out.split()[0]) // 1024), lambda: m.remove(path))


def unpinned(m, path, under, pinned):
    """The entries under `path` that no pin names: a pin is a path in the cache, and an entry on the way to a pin is
    looked into, so a lane that pins agents/claude/2.1.308 has every other agents/claude/<version> reclaimed."""
    rows = []
    for name in sorted(m.listdir(path) or []):
        rel = under + name
        if rel in pinned:
            continue
        if any(pin.startswith(rel + "/") for pin in pinned):
            rows += unpinned(m, path + "/" + name, rel + "/", pinned)
        else:
            rows.append(stale(m, path + "/" + name, rel))
    return rows


# What wk's roles and code put directly under a wk home, by name: the wk role's layout (bin, cache, git, ws, secrets),
# the checkout, the pueue role's, the credentials', a Mac's codesign, the controller's (injector, logs, api-commit, the
# registry under ws/) and the tunnel's socket under run/. Anything else there is somebody's leftover (tolken's tmp/slow
# of a by-hand profiling, 2026-12-09; ante's bugzilla-user), which `wk gc` names with its size and removes after its one
# question (the person, 2026-12-29: "no garbage data left on any machine ... wk gc handles this, it shouldn't be
# manual"). tests/test_provision_gc.py checks every name the roles write against this.
LAYOUT = frozenset(("bin", "cache", "git", "ws", "secrets", "tools", "pueue", "limits", "run", "logs", "codesign", "injector",
                    "injector-ca.pem", "claude-env.sh", "claude-login", "claude-settings.json", "api-commit"))


def stray(m, path, name):
    r = m.run(["du", "-sk", path])
    if not r.ok:
        die("cannot size %s on %s: %s" % (path, m.name, r.err.strip()))
    return hooks.GcRow(name, "%d MB, not wk's layout in %s" % (int(r.out.split()[0]) // 1024, path.rsplit("/", 1)[0]), lambda: m.remove(path))


def gc(inv, conf):
    m = inv.machine(conf.name)
    home = inv.wk_home_on(m)
    return (unpinned(m, home + "/cache", "", set(hooks.collect("pins", inv, conf)))
            + [stray(m, home + "/" + name, name) for name in sorted(m.listdir(home) or []) if name not in LAYOUT])


# Xcode's compilation cache, in the login's DerivedData: a compile cache of ccache's kind that WebKit's xcconfig turns
# on, shared across workspaces by the person's decision (310 GB on tolken, 2026-12-29, bounded by nothing), which
# `wk gc --caches` alone reclaims, and not while a build task runs, whose xcodebuild may be writing it.
XCODE_CACHE = "/Library/Developer/Xcode/DerivedData/CompilationCache.noindex"


def caches(inv, conf):
    m = inv.machine(conf.name)
    path = m.home + XCODE_CACHE
    if conf.kind != "mac" or not m.exists(path):
        return []
    try:
        if any(t.state == seams.RUNNING and t.label.split(":")[1:2] == ["build"] for t in inv.tasks(m).status()):
            return []
    except Refused:
        pass
    r = m.run(["du", "-sk", path])
    if not r.ok:
        die("cannot size %s on %s: %s" % (path, m.name, r.err.strip()))
    return [hooks.GcRow("Xcode's compilation cache", "%d MB in ~%s: the next Xcode build compiles cold" % (int(r.out.split()[0]) // 1024, XCODE_CACHE),
                        lambda: m.remove(path))]

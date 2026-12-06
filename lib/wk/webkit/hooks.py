"""What doctor reports for WebKit alone: a server's mirror, and for a workspace of WebKit its remotes as `wk new` wires
them and git-webkit's setup of its checkout. A workspace of another repository has neither row."""

from wk import webkit
from wk.core.hooks import MISSING, OK, DoctorRow
from wk.webkit import PROJECT
from wk.workspace import mirror, repo
from wk.workspace.place import place


def one(m, ws):
    """A workspace's rows, when its origin says it is WebKit's."""
    config = m.read(ws.path + "/src/.git/config") or ""
    if not webkit.owns(repo.remote(config, "origin")):
        return []
    wrong = ["%s is %s, not %s" % (name, url or "absent", want)
             for name, want in (("origin", PROJECT["upstream"]),) + mirror.REMOTES for url in [repo.remote(config, name)]
             if url != want]
    return [DoctorRow("remotes", MISSING if wrong else OK, "; ".join(wrong),
                      "`wk enter %s -- git remote set-url <remote> <url>`, or `wk rm %s` and `wk new %s`" % ((ws.name,) * 3)),
            DoctorRow("git-webkit", OK if webkit.set_up(config) else MISSING, "" if webkit.set_up(config) else "the checkout is not set up",
                      "a person's first `wk enter %s` sets it up" % ws.name)]


def doctor(inv, conf, ws):
    if not conf.holds_workspaces:
        return []
    m = inv.machine(conf.name)
    if ws is not None:
        return one(m, ws)
    home = place(inv, m)[1]
    held = m.read(mirror.where(home) + "/config") == mirror.CONFIG and mirror.fetched(m, home)
    return [DoctorRow("mirror", OK if held else MISSING, mirror.where(home), "wk sync")]


def pins(inv, conf):
    """The Yocto downloads and shared state, and Buildroot's downloads and ccache, a board's image keeps in the cache
    (webkit.image_argv), on a Linux server, where images are built."""
    return ["yocto", "buildroot"] if conf.kind == "linux" else []

"""A workspace's state, read from its directory, `.ready` and the driver's word; and the steps that make, fetch and
remove one. Nothing is stored: `.ready` is written last and removed first, so its absence is a half-made workspace."""

import dataclasses
import re

from wk.api import client
from wk.core.act import barrier, die, info, must
from wk.core.errors import Refused
from wk.core.seams import ABSENT, BROKEN, CREATING, READY, Workspace
from wk.creds import human
from wk.webkit import PROJECT
from wk.workspace import mirror, repo
from wk.workspace.place import place

NAME = re.compile(r"[a-z0-9][a-z0-9-]*")


def check(name):
    """Refuse a name that cannot be a directory and a container."""
    if not NAME.fullmatch(name):
        die("%s cannot name a workspace: use lowercase letters, digits and hyphens, starting with a letter or digit" % name)


def made(m, ws):
    return m.exists(ws.path + "/.ready")


def state(inv, m, ws):
    if not m.exists(ws.path):
        return ABSENT
    if made(m, ws):
        part = inv.driver(ws.driver, m).state(ws)
        return BROKEN if part == ABSENT else part
    return CREATING if m.locked(making(ws)) else BROKEN


def making(ws):
    """The file a `wk new` holds locked for as long as it runs: the lock dies with the process, so nothing stale is read."""
    return ws.path + "/.making"


def at(inv, m, name, state):
    conf, home = place(inv, m)
    return Workspace(name, conf.name, "%s/ws/%s" % (home, name), conf.driver, state)


def find(inv, m, name):
    """The Workspace `name` on the machine `m`, whatever its state."""
    ws = at(inv, m, name, ABSENT)
    return dataclasses.replace(ws, state=state(inv, m, ws))


def listing(inv, m):
    return [find(inv, m, name) for name in m.listdir(place(inv, m)[1] + "/ws")]


def need(inv, name):
    """The made workspace `name` on this server; at worst its driver's part is not up."""
    ws = find(inv, inv.here, name)
    if ws.state == ABSENT:
        die("no workspace named %s on %s: `wk ls` lists them, `wk new %s` makes it" % (name, ws.server, name))
    if not made(inv.here, ws):
        die("workspace %s on %s is not made (%s): wait for its `wk new`, or `wk new %s` remakes a broken one"
            % (name, ws.server, ws.state, name))
    return ws


def up(ws):
    """The made workspace `ws`, its driver's part running: what a build, a run and an agent session start from."""
    if ws.state != READY:
        barrier("workspace %s on %s is %s, not ready\n    `wk enter %s` starts its container" % (ws.name, ws.server, ws.state, ws.name))
    return ws


def ready(inv, name):
    """The ready workspace `name` on this server."""
    return up(need(inv, name))


def origin(m, ws):
    """The address of the checkout's origin, or None where it has none: which repository a workspace is of is read here
    each time and stored nowhere."""
    return repo.remote(m.read(ws.path + "/src/.git/config"), "origin")


def unsaved(m, ws):
    """What removing the workspace would lose, in words for `wk rm`'s question, or "" for nothing: the files of its tree
    that differ from the last commit or are in none, and the commits that are on no remote, with the branches they are
    on. A checkout git cannot read is said to be one: nothing is known of it, and it is removed all the same."""
    src = ws.path + "/src"
    if not m.exists(src + "/.git"):
        return ""
    tree = m.run(["git", "-C", src, "status", "--porcelain"])
    # %D is each commit's ref names: a line per commit, empty but at a branch's tip. HEAD too, for commits made on no branch.
    ahead = m.run(["git", "-C", src, "log", "HEAD", "--branches", "--not", "--remotes", "--format=%D"])
    if not (tree.ok and ahead.ok):
        return "a checkout git cannot read"
    files, commits = len(tree.out.splitlines()), ahead.out.splitlines()
    branches = sorted({ref.split(" -> ")[-1] for line in commits for ref in line.split(", ") if ref and ref != "HEAD" and not ref.startswith("tag: ")})
    return " and ".join(
        ["%d file%s not committed" % (files, "s" * (files != 1))] * bool(files)
        + ["%d commit%s on no remote%s" % (len(commits), "s" * (len(commits) != 1), " (%s)" % ", ".join(branches) if branches else "")] * bool(commits))


def wipe(inv, m, ws):
    m.remove(ws.path + "/.ready")
    inv.driver(ws.driver, m).destroy(ws)
    m.remove(ws.path)


def checkout(store, src):
    """The git command lines, in order, that make the checkout `src` from the mirror `store`: the clone, then the remotes.
    `wk new` runs them on a server, and a workstation's setup for the person's own checkout (the inventory's wk_checkout)."""
    # A clone of a path hard-links the mirror's object files rather than borrowing them (`--shared`): nothing is copied,
    # and nothing done to the mirror afterwards, a repack or its removal, reaches the checkout. On another filesystem git
    # copies them instead, slower but acceptable; an explicit `--local` makes that fatal (measured, git 2.54).
    # checkout.workers=0 checks the tree out on every core: 10 s for WebKit's 480 000 files on moose, 33 s on one.
    # The second refspec brings the mirror's refs/remotes/<name>/* as the checkout's own: every remote is fetched as the
    # clone ends, with nothing asked of the network.
    clone = ["git", "clone", "--no-tags", "-c", "fetch.writeCommitGraph=false", "-c", "gc.writeCommitGraph=false",
             "-c", "checkout.workers=0", "-c", "remote.origin.fetch=+refs/remotes/*:refs/remotes/*", store, src]
    # origin is GitHub's, as WebKit's own setup has it: its pre-push hook classifies a commit by the remotes' URLs, and a
    # push URL of any other shape left origin unclassified and refused every push. Pushing there needs commit rights,
    # which no server holds. It is fetched there for the mirror's branches alone. GitHub's URL is also where the PR tool
    # reads the project from. The other remotes are wired with every branch, as the mirror holds them.
    refspecs = ["+refs/heads/%s:refs/remotes/origin/%s" % (b, b) for b in PROJECT["branches"]]
    wiring = ([["remote", "set-url", "origin", PROJECT["upstream"]], ["config", "--replace-all", "remote.origin.fetch", refspecs[0]]]
              + [["config", "--add", "remote.origin.fetch", r] for r in refspecs[1:]]
              + [words for name, url in mirror.REMOTES
                 for words in (["remote", "add", name, url], ["config", "remote.%s.tagOpt" % name, "--no-tags"])])
    return [clone] + [["git", "-C", src] + words for words in wiring]


def logins(inv):
    """The logins a clone or a fetch of a repository that is not WebKit's is run with, as its one git process's
    environment: a person's, asked of the controller as `wk enter` asks, and none in an agent's session."""
    if inv.env.get("WK_AGENT"):
        return {}
    return client.logins(inv, "this command") or {}


def unanswered(inv, origin, held):
    """The line under a clone or a fetch of `origin` that failed: what git could have been answered with, and what
    gives it that. A public repository needs none, so this is said only once git has failed."""
    host = repo.hosted(origin)
    if not host:
        return "wk holds no login for the host of %s" % origin
    if inv.env.get("WK_AGENT"):
        return ("an agent's session (%s) is given no login and no key, so it reaches a public repository alone: where %s asks for "
                "one, this command is a person's to type" % (inv.env["WK_AGENT"], host.name))
    if repo.over_ssh(origin):
        if "WK_SSH_KEY" not in held:
            return ("it is an ssh address, so what reaches %s is the store's ssh key, and this command was given none: `wk key set ssh-key --new`, "
                    "typed on %s, makes and stores one" % (host.name, inv.fleet.controller.name))
        return ("it is an ssh address, so what reaches %s is the store's ssh key, which this command held: `wk key check`, typed on %s, says "
                "whether %s accepts it and prints its public half to register%s"
                % (host.name, inv.fleet.controller.name, host.name, " (%s)" % host.keys if host.keys else ""))
    if host.token_env[0] not in held:
        return ("this command was given no %s login, so it reaches a public repository alone: `wk key set %s`, typed on %s, "
                "stores one" % (host.name, host.token.name, inv.fleet.controller.name))
    return ("this command held the %s login: `wk key check`, typed on %s, says whether %s is accepted, and the repository "
            "may be one it cannot read (%s): grant the token the repository, or name the repository by its ssh address, "
            "%s, which a key of yours reaches" % (host.name, inv.fleet.controller.name, host.token.name, host.token_reads, repo.ssh_address(origin)))


def make(inv, name, origin=None, typed=None, held=None):
    """Converge this server on a ready workspace `name`: WebKit's, or with `origin` a plain clone of that address as
    the person `typed` it, run with the logins `held`. A half-made one is wiped and remade."""
    m, home = inv.here, inv.wk_home
    ws = at(inv, m, name, CREATING)
    store, src, again = mirror.where(home), ws.path + "/src", "`wk new %s` again remakes it" % " ".join(filter(None, [name, typed]))
    if made(m, ws):
        die("workspace %s is already on %s: `wk enter %s` uses it, `wk rm %s` removes it" % (name, ws.server, name, name))
    lock = m.lock(making(ws))
    if not lock:
        die("a `wk new %s` is making it on %s already: wait for it to end" % (name, ws.server))
    with lock:
        if origin:
            # Another repository: no mirror, the branch its clone checks out, origin alone, as typed. The login an HTTPS
            # address may ask for is that one git process's environment, and the helper that reads it that one command's
            # configuration; an ssh address is reached with the key the process's own ssh agent holds, and asks nobody.
            lines = [human.git() + ["clone", origin, src]]
            saying = "cloning %s from %s, its origin: over %s" % (src, origin, "ssh, with your key" if repo.over_ssh(origin) else "HTTPS, with the store's login")
            again, held = "%s\n    %s" % (unanswered(inv, origin, held or {}), again), held or None
        else:
            held = None
            # The mirror is fetched first, so the clone is today's WebKit with every remote's branches, and the next is quick too.
            info("fetching the mirror from GitHub")
            mirror.configure(m, home)
            try:
                mirror.fetch(m, home)
            except Refused as e:
                barrier("%s\n    forced, the workspace is cloned from the mirror as it is" % e)
            if not mirror.fetched(m, home):
                die("the mirror on %s lacks a branch of %s: `wk machine setup %s` makes it" % (ws.server, ", ".join(PROJECT["branches"]), ws.server))
            lines, saying = checkout(store, src), "cloning %s from the mirror" % src
        # The lock's file stays: removed and made again, a second `wk new` could lock the new one.
        rest = [path for path in (ws.path + "/" + entry for entry in m.listdir(ws.path)) if path != making(ws)]
        if rest:
            info("wiping the half-made %s" % ws.path)
            inv.driver(ws.driver, m).destroy(ws)
            for path in rest:
                m.remove(path)
        info(saying)
        for argv in lines:
            must(m, argv, again, env=held)
        must(m, ["mkdir", "-p", ws.path + "/build"], again)
        inv.driver(ws.driver, m).create(ws)
        m.write(ws.path + "/.ready", "")
        info("workspace %s is ready on %s: `wk enter %s`" % (name, ws.server, name))


def fetch(m, ws):
    must(m, ["git", "-C", ws.path + "/src", "fetch", "--all", "--prune", "--jobs=4"], "`wk sync %s` again" % ws.name)


def fetch_other(inv, ws, held):
    """Fetch every remote of a workspace of a repository that is not WebKit's, with the logins `held` as `make` clones it."""
    must(inv.here, human.git() + ["-C", ws.path + "/src", "fetch", "--all", "--prune", "--jobs=4"],
         "%s\n    `wk sync %s` again" % (unanswered(inv, origin(inv.here, ws), held), ws.name), env=held or None)

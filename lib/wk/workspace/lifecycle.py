"""A workspace's state, read from its directory, `.ready` and the driver's word; and the steps that make, fetch and
remove one. Nothing is stored: `.ready` is written last and removed first, so its absence is a half-made workspace."""

import dataclasses
import re

from wk.core.act import barrier, die, info, must
from wk.core.errors import Refused
from wk.core.seams import ABSENT, BROKEN, CREATING, READY, Workspace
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


# git for a clone that asks nobody for a login: no prompt, and no credential helper (the empty value drops every one
# read before it, the environment's too: measured with git 2.47.3, where env.sh's helper otherwise answered with a
# session's token). A repository that needs a login is so refused whatever shell `wk new` was typed in.
ANONYMOUS = ["env", "GIT_TERMINAL_PROMPT=0", "git", "-c", "credential.helper="]


def make(inv, name, origin=None, typed=None):
    """Converge this server on a ready workspace `name`: WebKit's, or with `origin` a plain clone of that address,
    which the person `typed` as its ssh one. A half-made one is wiped and remade."""
    m, home = inv.here, inv.wk_home
    ws = at(inv, m, name, CREATING)
    store, src, again = mirror.where(home), ws.path + "/src", "`wk new %s` again remakes it" % " ".join(filter(None, [name, typed]))
    if made(m, ws):
        die("workspace %s is already on %s: `wk enter %s` uses it, `wk rm %s` removes it" % (name, ws.server, name, name))
    held = m.lock(making(ws))
    if not held:
        die("a `wk new %s` is making it on %s already: wait for it to end" % (name, ws.server))
    with held:
        if origin:
            # Another repository: no mirror, the branch its clone checks out, origin alone.
            lines, saying = [ANONYMOUS + ["clone", origin, src]], "cloning %s from %s, its origin: over HTTPS, with no login" % (src, origin)
            again = ("wk clones a public repository alone, over HTTPS and with no login: one that asks for a login, or whose host "
                     "serves none there, cannot be a workspace\n    " + again)
        else:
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
            must(m, argv, again)
        must(m, ["mkdir", "-p", ws.path + "/build"], again)
        inv.driver(ws.driver, m).create(ws)
        m.write(ws.path + "/.ready", "")
        info("workspace %s is ready on %s: `wk enter %s`" % (name, ws.server, name))


def fetch(m, ws):
    must(m, ["git", "-C", ws.path + "/src", "fetch", "--all", "--prune", "--jobs=4"], "`wk sync %s` again" % ws.name)

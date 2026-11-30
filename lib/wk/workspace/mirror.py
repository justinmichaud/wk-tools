"""The mirror: a server's one bare WebKit repository, which every workspace's checkout is cloned from. It holds
origin's branches as its own and every branch of each other remote (REMOTES) under refs/remotes/<name>/, so a clone
of it is a checkout with every remote fetched.

Its `config` file is wk's whole: written, never edited, so a wrong setting is found by comparing two strings.
`wk sync` owns it: the playbook's mirror role runs `wk sync` on a server whose mirror lacks a branch."""

from wk.core.act import must
from wk.webkit import PROJECT

# gc.auto 0: a repack writes the mirror's objects to new files, and the checkouts' hard links to the old ones then cost
# the mirror's size again (12 GB for WebKit); a workspace made when wk cloned with `--shared` still borrows the old
# ones, and a repack would break it. No tags: every fetch would re-negotiate each tag upstream has. Two fetches writing the commit graph at once collide on its lock.
CONFIG = """[core]
\trepositoryformatversion = 0
\tbare = true
[gc]
\tauto = 0
\twriteCommitGraph = false
[fetch]
\twriteCommitGraph = false
[remote "origin"]
\turl = %s
\ttagOpt = --no-tags
%s""" % (PROJECT["upstream"], "".join("\tfetch = +refs/heads/%s:refs/heads/%s\n" % (b, b) for b in PROJECT["branches"]))
# A checkout's remotes beside origin, each with all its branches: WPE's downstream and the person's forks of both.
# followRemoteHEAD never: git 2.48 on would add refs/remotes/<name>/HEAD at a fetch, a ref no checkout wants cloned.
REMOTES = tuple((name, PROJECT[name]) for name in ("wpe", "fork", "forkwpe"))
CONFIG += "".join('[remote "%s"]\n\turl = %s\n\ttagOpt = --no-tags\n\tfetch = +refs/heads/*:refs/remotes/%s/*\n\tfollowRemoteHEAD = never\n' % (name, url, name)
                  for name, url in REMOTES)


def where(home):
    return "%s/git/%s" % (home, PROJECT["mirror"])


def configure(m, home):
    """Make the mirror exist with exactly wk's configuration."""
    path = where(home)
    if not m.exists(path + "/HEAD"):
        must(m, ["git", "init", "--bare", "--quiet", path], "git must be installed on %s" % m.name)
    if m.read(path + "/config") != CONFIG:
        m.write(path + "/config", CONFIG)


def fetched(m, home):
    """Whether the mirror holds every branch a checkout asks it for."""
    return all(m.run(["git", "-C", where(home), "rev-parse", "--verify", "--quiet", "refs/heads/" + b]).ok for b in PROJECT["branches"])


def fetch(m, home):
    path = where(home)
    must(m, ["git", "-C", path, "fetch", "--multiple", "--prune", "--jobs=4", "origin"] + [name for name, _ in REMOTES],
         "check that %s reaches github.com, then `wk sync` again" % m.name)
    # `git fetch` in a bare repository overwrites HEAD with the remote's default branch (measured, git 2.48.1).
    must(m, ["git", "-C", path, "symbolic-ref", "HEAD", "refs/heads/" + PROJECT["branches"][0]], "`wk sync` again")


import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests.world import World
from tests.ws import HOME, MIRROR, git
from wk import webkit
from wk.core import act, seams
from wk.core.fleet import Fleet
from wk.core.inv import Inv
from wk.core.machine import Local
from wk.workspace import lifecycle, mirror
from wk.workspace.drivers import Plain

INIT = "[lin] git init --bare --quiet %s" % MIRROR
CONFIG = "[lin] write %s/config" % MIRROR


B = "webkitglib/2.52"


class TestMirror(unittest.TestCase):
    def setUp(self):
        self.w = World(here="lin")
        self.m = self.w.machines["lin"]
        git(self.m, fetched=False)

    def test_it_is_a_bare_repository_that_never_repacks_fetches_no_tags_and_only_the_named_branches(self):
        self.assertEqual(mirror.CONFIG, '[core]\n\trepositoryformatversion = 0\n\tbare = true\n[gc]\n\tauto = 0\n\twriteCommitGraph = false\n'
                         '[fetch]\n\twriteCommitGraph = false\n[remote "origin"]\n\turl = https://github.com/WebKit/WebKit.git\n'
                         '\ttagOpt = --no-tags\n\tfetch = +refs/heads/main:refs/heads/main\n\tfetch = +refs/heads/%s:refs/heads/%s\n'
                         '[remote "wpe"]\n\turl = https://github.com/WebPlatformForEmbedded/WPEWebKit.git\n\ttagOpt = --no-tags\n'
                         '\tfetch = +refs/heads/*:refs/remotes/wpe/*\n\tfollowRemoteHEAD = never\n'
                         '[remote "fork"]\n\turl = https://github.com/justinmichaud/WebKit.git\n\ttagOpt = --no-tags\n'
                         '\tfetch = +refs/heads/*:refs/remotes/fork/*\n\tfollowRemoteHEAD = never\n'
                         '[remote "forkwpe"]\n\turl = https://github.com/justinmichaud/WPEWebKit.git\n\ttagOpt = --no-tags\n'
                         '\tfetch = +refs/heads/*:refs/remotes/forkwpe/*\n\tfollowRemoteHEAD = never\n' % (B, B))
        self.assertEqual(mirror.where("/srv/wk"), "/srv/wk/git/WebKit.git")

    def test_configure_makes_it_and_writes_the_whole_config_once(self):
        mirror.configure(self.m, HOME)
        self.assertEqual(self.w.journal.effects(), [INIT, CONFIG])
        mirror.configure(self.m, HOME)
        self.assertEqual(self.w.journal.effects(), [INIT, CONFIG])

    def test_a_config_that_drifted_is_written_again(self):
        mirror.configure(self.m, HOME)
        self.m.files[MIRROR + "/config"] += "[gc]\n\tauto = 6700\n"
        mirror.configure(self.m, HOME)
        self.assertEqual(self.w.journal.effects()[2:], [CONFIG])
        self.assertEqual(self.m.files[MIRROR + "/config"], mirror.CONFIG)


class TestRealGit(unittest.TestCase):
    """The commands as git itself takes them: a mirror fetched from a local upstream, and a checkout made from it."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(act.begin, act.flags)
        act.begin(act.Flags(quiet=True))
        self.home, self.m = os.path.realpath(tmp.name), Local()
        self.up, self.store = self.home + "/upstream", mirror.where(self.home)
        who = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.org"}
        for argv in (["init", "--quiet", "--initial-branch", "main", self.up], ["-C", self.up, "commit", "--quiet", "--allow-empty", "-m", "one"],
                     ["-C", self.up, "tag", "v1"], ["-C", self.up, "branch", "side"], ["-C", self.up, "branch", B]):
            self.assertEqual(self.m.run(["git"] + argv, env=who).err, "")
        # The other remotes, each a repository of its own with a branch of its name and a tag.
        self.others = {name: self.home + "/" + name for name, _ in mirror.REMOTES}
        for name, path in self.others.items():
            for argv in (["init", "--quiet", "--initial-branch", name + "-work", path],
                         ["-C", path, "commit", "--quiet", "--allow-empty", "-m", "of " + name], ["-C", path, "tag", "v-" + name]):
                self.assertEqual(self.m.run(["git"] + argv, env=who).err, "")
        self.who = who
        # GitHub is these directories, in the mirror's configuration alone: a checkout is wired to the real URLs.
        local = mirror.CONFIG.replace("https://github.com/WebKit/WebKit.git", self.up)
        for name, url in mirror.REMOTES:
            local = local.replace("url = %s\n" % url, "url = %s\n" % self.others[name])
        patch = mock.patch.object(mirror, "CONFIG", local)
        patch.start()
        self.addCleanup(patch.stop)

    def git(self, *argv):
        r = self.m.run(["git"] + list(argv))
        self.assertEqual(r.rc, 0, r.err)
        return r.out.strip()

    def test_the_mirror_holds_origins_named_branch_and_every_branch_of_the_others_and_a_workspace_cloned_from_it_has_them_all_and_outlives_it(self):
        mirror.configure(self.m, self.home)
        self.assertFalse(mirror.fetched(self.m, self.home))
        mirror.fetch(self.m, self.home)
        self.assertTrue(mirror.fetched(self.m, self.home))
        refs = ["refs/heads/main", "refs/heads/" + B, "refs/remotes/fork/fork-work", "refs/remotes/forkwpe/forkwpe-work", "refs/remotes/wpe/wpe-work"]
        self.assertEqual(self.git("-C", self.store, "for-each-ref", "--format=%(refname)").split(), refs)
        self.assertEqual(self.git("-C", self.store, "symbolic-ref", "HEAD"), "refs/heads/main")
        # A branch made upstream after that fetch: `wk new` fetches the mirror first, so the checkout has it.
        self.assertEqual(self.m.run(["git", "-C", self.others["fork"], "branch", "late"]).rc, 0)

        w = World(here="mac")
        fleet = Fleet(lambda: w.confs, "mac", None, self.m)
        lifecycle.make(Inv("/", {"WK_HOME": self.home}, fleet, w.clock, None, {}, {"driver": lambda inv, kind, machine: Plain(self.home)}), "x")
        src = self.home + "/ws/x/src"
        self.assertEqual(self.m.listdir(self.home + "/ws/x"), [".making", ".ready", "build", "src"])
        # Every remote is wired to GitHub and fetched as the clone ends: its branches are there, and no tag.
        self.assertEqual(self.git("-C", src, "for-each-ref", "--format=%(refname)").split(),
                         ["refs/heads/main", "refs/remotes/fork/fork-work", "refs/remotes/fork/late", "refs/remotes/forkwpe/forkwpe-work",
                          "refs/remotes/origin/HEAD", "refs/remotes/origin/main", "refs/remotes/origin/" + B, "refs/remotes/wpe/wpe-work"])
        self.assertEqual(self.git("-C", src, "log", "--format=%s", "-1", "wpe/wpe-work"), "of wpe")
        self.assertEqual([self.git("-C", src, "remote", "get-url", name) for name, _ in mirror.REMOTES], [url for _, url in mirror.REMOTES])
        # Its origin, read from the config git wrote, is what says the workspace is WebKit's.
        origin = lifecycle.origin(self.m, seams.Workspace("x", "mac", self.home + "/ws/x", "plain", seams.READY))
        self.assertEqual((origin, webkit.owns(origin)), ("https://github.com/WebKit/WebKit.git", True))
        self.assertEqual([self.git("-C", src, "config", "--get-all", "remote.%s.fetch" % name) for name, _ in mirror.REMOTES],
                         ["+refs/heads/*:refs/remotes/%s/*" % name for name, _ in mirror.REMOTES])
        # The checkout borrows nothing: its objects are the mirror's files, hard-linked.
        self.assertFalse(self.m.exists(src + "/.git/objects/info/alternates"))
        self.assertTrue(self.linked(self.store + "/objects", src + "/.git/objects"))
        self.assertEqual(self.git("-C", src, "config", "--get", "remote.origin.url"), "https://github.com/WebKit/WebKit.git")
        self.assertEqual(self.git("-C", src, "remote", "get-url", "origin"), "https://github.com/WebKit/WebKit.git")
        self.assertEqual(self.git("-C", src, "config", "--get-all", "remote.origin.fetch"),
                         "+refs/heads/main:refs/remotes/origin/main\n+refs/heads/%s:refs/remotes/origin/%s" % (B, B))
        self.assertEqual(self.git("-C", src, "remote", "get-url", "--push", "origin"), "https://github.com/WebKit/WebKit.git")
        self.assertEqual(self.git("-C", src, "remote", "get-url", "--push", "fork"), "https://github.com/justinmichaud/WebKit.git")
        self.assertEqual([self.git("-C", src, "config", "--get", key) for key in
                          ("remote.origin.tagOpt", "remote.fork.tagOpt", "fetch.writeCommitGraph", "gc.writeCommitGraph")],
                         ["--no-tags", "--no-tags", "false", "false"])
        self.assertNotEqual(self.m.run(["git", "-C", src, "push", "origin", "main"]).rc, 0)

        # GitHub, here the local upstream: a workspace's fetch reaches it without the mirror, which it needs nothing from.
        self.git("-C", src, "remote", "set-url", "origin", self.up)
        for name, path in self.others.items():
            self.git("-C", src, "remote", "set-url", name, path)
        self.assertEqual(self.m.run(["git", "-C", self.up, "commit", "--quiet", "--allow-empty", "-m", "two"], env=self.who).err, "")
        self.assertEqual(self.m.run(["git", "-C", self.up, "branch", "other"]).rc, 0)
        lifecycle.fetch(self.m, seams.Workspace("x", "mac", self.home + "/ws/x", "plain", seams.READY))
        self.assertEqual(self.git("-C", src, "log", "--format=%s", "-1", "origin/main"), "two")
        self.assertEqual(self.git("-C", src, "tag"), "")

        # The mirror repacked, then removed: the checkout is whole.
        self.git("-C", self.store, "repack", "-a", "-d", "--quiet")
        self.git("-C", self.store, "prune")
        shutil.rmtree(self.store)
        self.git("-C", src, "fsck", "--full", "--no-progress")
        self.assertEqual(self.git("-C", src, "log", "--format=%s", "main"), "one")

    def linked(self, store, objects):
        """Whether some object file under `objects` is the same file as the one at its path under `store`."""
        for top, _, names in os.walk(store):
            for name in names:
                there = os.path.join(objects, os.path.relpath(os.path.join(top, name), store))
                if os.path.exists(there) and os.path.samefile(os.path.join(top, name), there):
                    return True
        return False

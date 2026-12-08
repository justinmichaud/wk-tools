import unittest

from tests.killpoints import converges, dry_run_is_the_plan
from tests.world import World
from tests.ws import ASK, GIT, HOME, MIRROR, git, server
from wk.core import seams
from wk.core.machine import Result
from wk.creds import human
from wk.workspace import mirror

REFRESH = ["[lin] git -C %s fetch --multiple --prune --jobs=4 origin wpe fork forkwpe" % MIRROR, "[lin] git -C %s symbolic-ref HEAD refs/heads/main" % MIRROR]


def fetch(name, on="lin"):
    return "[%s] git -C %s/ws/%s/src fetch --all --prune --jobs=4" % (on, HOME, name)


def other(name, on="lin"):
    """The fetch of a workspace of a repository that is not WebKit's."""
    return "[%s] %s -C %s/ws/%s/src fetch --all --prune --jobs=4" % (on, GIT, HOME, name)


def make(**how):
    w = World(**how)
    server(w, "lin")
    w.workspace("x")
    w.workspace("y")
    w.workspace("half", state=seams.BROKEN)
    return w


class TestSync(unittest.TestCase):
    def setUp(self):
        self.w = make(here="lin")

    def test_the_mirror_is_fetched_and_its_head_reset_then_every_made_workspace_fetches_from_it(self):
        r = self.w.wk("sync")
        self.assertEqual((r.code, r.effects), (0, REFRESH + [fetch("x"), fetch("y")]))

    def test_naming_a_workspace_fetches_the_mirror_and_that_one(self):
        self.assertEqual(self.w.wk("sync", "y").effects, REFRESH + [fetch("y")])

    def test_naming_a_workspace_of_another_repository_fetches_its_remotes_and_leaves_the_mirror_alone(self):
        self.w.workspace("jspi", origin="https://github.com/justinmichaud/jspi-tests.git")
        r = self.w.wk("sync", "jspi")
        self.assertEqual((r.code, r.effects), (0, [ASK, other("jspi")]))
        self.assertEqual(r.err, "==> this session holds the logins (none) in its memory alone\n==> fetching every remote in jspi\n")
        self.assertEqual([c for c in r.calls if MIRROR in c], [])

    def test_with_none_named_the_mirror_is_fetched_and_a_workspace_of_another_repository_fetches_with_the_rest(self):
        self.w.workspace("jspi", origin="https://github.com/justinmichaud/jspi-tests.git")
        self.assertEqual(self.w.wk("sync").effects, REFRESH + [ASK, other("jspi"), fetch("x"), fetch("y")])

    def test_a_workspace_of_webkit_alone_asks_the_controller_for_nothing(self):
        self.assertNotIn(ASK, self.w.wk("sync").effects + self.w.wk("sync", "x").effects)

    def test_the_fetch_holds_the_persons_login_by_name_alone_and_an_agents_holds_none_and_is_told_so_when_refused(self):
        self.w.workspace("jspi", origin="https://gitlab.igalia.com/jmichaud/comcast-2026-jsc.git")
        self.w.secrets.values["igalia-gitlab-token"] = "glpat-" + "a" * 20
        lin = self.w.machines["lin"]
        r = self.w.wk("sync", "jspi")
        self.assertEqual((r.code, lin.calls[-1].env), (0, {"GITLAB_IGALIA_COM_TOKEN": "glpat-" + "a" * 20}))
        self.assertNotIn("glpat-", " ".join(r.calls) + r.err)
        lin.on(tuple(human.git()) + ("-C",), lambda call: Result(0) if call.env else Result(128, "", "fatal: credential helper told us to quit\n"))
        r = self.w.wk("sync", "jspi", env={"WK_AGENT": "pi"})
        self.assertEqual((r.code, r.effects, lin.calls[-1].env), (1, [other("jspi")], None))
        self.assertIn("told us to quit\n    an agent's session (pi) is given no login and no key, so it reaches a public repository alone: where Igalia GitLab "
                      "asks for one, this command is a person's to type\n    `wk sync jspi` again\n", r.err)
        self.assertEqual(self.w.wk("sync", "jspi").code, 0)

    def test_a_mirror_that_is_absent_is_made_and_configured_first(self):
        w = World(here="lin")
        git(w.machines["lin"])
        r = w.wk("sync")
        self.assertEqual(r.effects, ["[lin] git init --bare --quiet %s" % MIRROR, "[lin] write %s/config" % MIRROR] + REFRESH)
        self.assertEqual(w.machines["lin"].files[MIRROR + "/config"], mirror.CONFIG)

    def test_a_fetch_that_fails_ends_it_with_what_git_said(self):
        self.w.machines["lin"].on(("git", "-C", MIRROR, "fetch"), Result(128, "", "fatal: unable to access\n"))
        r = self.w.wk("sync")
        self.assertEqual((r.code, r.effects), (1, REFRESH[:1]))
        self.assertIn("(exit 128): fatal: unable to access\n    check that lin reaches github.com, then `wk sync` again\n", r.err)

    def test_a_workspaces_fetch_that_fails_names_the_retry(self):
        self.w.machines["lin"].on(("git", "-C", HOME + "/ws/x/src", "fetch"), Result(1, "", "fatal: bad object\n"))
        r = self.w.wk("sync", "x")
        self.assertEqual(r.code, 1)
        self.assertIn("fatal: bad object\n    `wk sync x` again\n", r.err)

    def test_a_workspace_that_is_not_made_is_refused_before_anything_is_fetched(self):
        r = self.w.wk("sync", "half")
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertIn("error: workspace half on lin is not made (broken)", r.err)

    def test_killed_after_any_effect_and_typed_again_it_converges(self):
        def bare():
            w = World(here="lin")
            git(w.machines["lin"], fetched=False)
            w.workspace("x")
            return w
        converges(self, bare, "sync")
        dry_run_is_the_plan(self, bare, "sync")


class TestSyncOnAWorkstation(unittest.TestCase):
    def test_it_is_refused_naming_the_servers(self):
        r = make().wk("sync")
        self.assertEqual((r.code, r.calls), (1, []))
        self.assertIn("error: wk sync runs on a Linux server or a Mac server (box, lin, mac), and this is desk, a workstation", r.err)

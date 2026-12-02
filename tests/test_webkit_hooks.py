import unittest

from tests.world import World
from tests.ws import MIRROR, git, inv, server
from wk.core import hooks, seams
from wk.core.hooks import MISSING, OK, DoctorRow
from wk.webkit import hooks as mine


class TestDoctor(unittest.TestCase):
    """The rows that are WebKit's alone: a server's mirror, and a WebKit checkout's remotes and git-webkit setup."""

    def setUp(self):
        self.w = World()
        self.inv = inv(self.w)

    def rows(self, name, ws=None):
        return mine.doctor(self.inv, self.w.confs[name], ws)

    def test_a_server_whose_mirror_is_configured_and_fetched_is_ok_and_a_machine_that_holds_no_workspace_has_no_row(self):
        for name in ("lin", "mac"):
            server(self.w, name)
            self.assertEqual(self.rows(name), [DoctorRow("mirror", OK, MIRROR, "wk sync")])
        self.assertEqual((self.rows("desk"), self.rows("vault")), ([], []))

    def test_a_mirror_with_another_config_or_never_fetched_is_missing(self):
        m = server(self.w)
        del m.files[MIRROR + "/config"]
        self.assertEqual(self.rows("lin"), [DoctorRow("mirror", MISSING, MIRROR, "wk sync")])
        git(server(self.w), fetched=False)
        self.assertEqual(self.rows("lin")[0].status, MISSING)

    def wired(self, ws, origin="https://github.com/WebKit/WebKit.git", fork="https://github.com/justinmichaud/WebKit.git", setup=True):
        self.w.machines["lin"].files[ws.path + "/src/.git/config"] = (
            '[core]\n\tbare = false\n[remote "origin"]\n\turl = %s\n\tfetch = +refs/heads/main:refs/remotes/origin/main\n'
            '[remote "fork"]\n\turl = %s\n\ttagOpt = --no-tags\n' % (origin, fork)
            + '[remote "wpe"]\n\turl = https://github.com/WebPlatformForEmbedded/WPEWebKit.git\n'
            + '[remote "forkwpe"]\n\turl = https://github.com/justinmichaud/WPEWebKit.git\n' + "[webkitscmpy]\n\tsetup = true\n" * setup)
        return ws

    def test_a_workspace_of_webkit_wired_and_set_up_is_all_ok(self):
        ws = self.wired(self.w.workspace("x"))
        self.assertEqual(self.rows("lin", ws), [
            DoctorRow("remotes", OK, "", "`wk enter x -- git remote set-url <remote> <url>`, or `wk rm x` and `wk new x`"),
            DoctorRow("git-webkit", OK, "", "a person's first `wk enter x` sets it up")])

    def test_a_wrong_remote_and_no_setup_are_each_missing(self):
        ws = self.wired(self.w.workspace("x", state=seams.BROKEN), fork="https://example.test/w.git", setup=False)
        self.w.machines["lin"].files[ws.path + "/src/.git/config"] = self.w.machines["lin"].files[ws.path + "/src/.git/config"].replace('[remote "wpe"]', '[remote "was-wpe"]')
        self.assertEqual([(r.name, r.status, r.detail) for r in self.rows("lin", ws)], [
            ("remotes", MISSING, "wpe is absent, not https://github.com/WebPlatformForEmbedded/WPEWebKit.git; "
                                 "fork is https://example.test/w.git, not https://github.com/justinmichaud/WebKit.git"),
            ("git-webkit", MISSING, "the checkout is not set up")])

    def test_a_workspace_of_another_repository_has_neither_row(self):
        ws = self.w.workspace("x", origin="https://github.com/justinmichaud/jspi-tests.git")
        self.assertEqual(self.rows("lin", ws), [])
        self.assertEqual(self.rows("lin", self.wired(ws, origin="https://example.test/w.git", setup=False)), [])

    def test_wk_doctor_of_a_workspace_collects_webkits_rows_before_its_state_and_of_another_repository_the_state_alone(self):
        w = World(here="lin")
        x, y = w.workspace("x"), w.workspace("y", origin="https://github.com/justinmichaud/jspi-tests.git")
        named = [[r.name for r in hooks.collect("doctor", w.inv("lin"), w.confs["lin"], ws) if r.name in ("remotes", "git-webkit", "workspace")]
                 for ws in (x, y)]
        self.assertEqual(named, [["remotes", "git-webkit", "workspace"], ["workspace"]])

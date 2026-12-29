"""`wk zed <ws>` on a workstation: the controller says which server holds the workspace, and Zed opens its checkout there."""

import unittest

from tests.world import CONFS, World
from wk.core.machine import Result


def make(**confs):
    w = World(confs=dict(CONFS, **confs))
    w.machines["desk"].on(("zed",), "")
    return w


class TestZed(unittest.TestCase):
    def test_it_opens_the_checkout_on_the_server_that_holds_it_as_its_confs_user(self):
        """On a Mac, whose workspace is its checkout, the server itself; on a Linux server the workspace's container by
        its own name, wk-<ws>.<server>, which the workstation's ssh config reaches through the server (`wk sshd`)."""
        w = make(mac="kind=mac\nuser=jm", lin="kind=linux\nuser=jm")
        w.workspace("x", on="mac")
        w.workspace("y", on="lin")
        r = w.wk("zed", "x")
        self.assertEqual((r.code, r.effects), (0, ["[desk] zed ssh://jm@mac/home/u/wk/ws/x/src"]))
        self.assertEqual(r.calls[:2], ["[desk] tailscale ip -4 vault", "[vault] GET /ws"])
        self.assertEqual(w.wk("zed", "y").effects, ["[desk] zed ssh://jm@wk-y.lin/home/u/wk/ws/y/src"])

    def test_a_server_with_no_user_is_reached_as_this_login(self):
        w = make()
        w.workspace("y", on="lin")
        self.assertEqual(w.wk("zed", "y").effects, ["[desk] zed ssh://wk-y.lin/home/u/wk/ws/y/src"])

    def test_the_checkout_is_under_the_servers_own_home(self):
        w = make(mac="kind=mac")
        w.reserve("y", "mac")
        w.machines["mac"].home = "/Users/jm"
        self.assertEqual(w.wk("zed", "y").effects, ["[desk] zed ssh://mac/Users/jm/wk/ws/y/src"])

    def test_zeds_exit_code_is_its_own(self):
        w = make()
        w.workspace("y", on="lin")
        w.machines["desk"].on(("zed",), Result(2))
        self.assertEqual(w.wk("zed", "y").code, 2)

    def test_a_name_no_server_holds_is_refused(self):
        r = make().wk("zed", "x")
        self.assertEqual((r.code, r.err, r.effects), (1, "error: no server holds a workspace named x: `wk ls` lists them\n", []))

    def test_a_controller_that_does_not_answer_needs_a_person(self):
        w = make()
        w.machines["vault"].down = True
        r = w.wk("zed", "x")
        self.assertEqual((r.code, r.effects), (4, []))
        self.assertIn("error: the controller, vault, did not answer", r.err)

    def test_a_server_that_does_not_answer_needs_a_person(self):
        w = make()
        w.workspace("x", on="lin")
        w.machines["lin"].down = True
        self.assertEqual(w.wk("zed", "x").code, 4)

    def test_a_dry_run_opens_nothing(self):
        w = make()
        w.workspace("x", on="lin")
        r = w.wk("zed", "x", "--dry-run")
        self.assertEqual((r.code, r.effects, r.plan), (0, [], ["[desk] zed ssh://wk-x.lin/home/u/wk/ws/x/src"]))

    def test_it_runs_on_a_workstation_alone(self):
        self.assertIn("error: wk zed runs on a workstation (desk), and this is lin, a Linux server", make().wk("zed", "x", on="lin").err)

import unittest

from tests.world import World
from wk.core import seams


class TestLsOnAServer(unittest.TestCase):
    def setUp(self):
        self.w = World(here="lin")

    def test_a_server_with_no_workspace_lists_none(self):
        r = self.w.wk("ls")
        self.assertEqual((r.code, r.out), (0, ""))

    def test_text_is_one_line_per_workspace_in_name_order(self):
        self.w.workspace("b")
        self.w.workspace("a", state=seams.BROKEN)
        self.w.workspace("c", origin="https://github.com/justinmichaud/jspi-tests.git")
        del self.w.machines["lin"].files["/home/u/wk/ws/a/src/.git/config"]
        self.assertEqual(self.w.wk("ls").out, "a                        lin              container  broken\n"
                                              "b                        lin              container  ready      https://github.com/WebKit/WebKit.git\n"
                                              "c                        lin              container  ready      https://github.com/justinmichaud/jspi-tests.git\n")

    def test_it_lists_its_own_and_asks_no_controller(self):
        self.w.workspace("x")
        self.w.reserve("y", "mac")
        self.w.machines["vault"].down = True
        r = self.w.wk("ls")
        self.assertEqual((r.code, r.out.split()), (0, ["x", "lin", "container", "ready", "https://github.com/WebKit/WebKit.git"]))

    def test_no_ready_and_a_wk_new_running_is_creating(self):
        self.w.workspace("my-ws", state=seams.BROKEN)
        with self.w.machines["lin"].lock("/home/u/wk/ws/my-ws/.making"):
            self.assertEqual(self.w.wk("ls").out.split()[3], "creating")
        self.assertEqual(self.w.wk("ls").out.split()[3], "broken")

    def test_ready_whose_drivers_part_is_not_up_is_broken(self):
        self.w.workspace("x")
        self.w.made.clear()
        self.assertEqual(self.w.wk("ls").out.split()[3], "broken")

    def test_listing_changes_nothing(self):
        self.w.workspace("x", state=seams.BROKEN)
        before = self.w.state()
        self.assertEqual((self.w.wk("ls").effects, self.w.state()), ([], before))


class TestLsOffAServer(unittest.TestCase):
    def setUp(self):
        self.w = World()
        self.w.workspace("b", on="lin")
        self.w.workspace("a", on="mac", state=seams.BROKEN)

    def test_every_name_the_controller_holds_is_listed_with_its_server_and_no_server_is_asked(self):
        r = self.w.wk("ls")
        self.assertEqual((r.code, r.err, r.out), (0, "", "a                        mac\nb                        lin\n"))
        self.assertEqual(r.calls, ["[desk] tailscale ip -4 vault", "[vault] GET /ws"])

    def test_a_controller_that_does_not_answer_needs_a_person(self):
        self.w.machines["vault"].down = True
        r = self.w.wk("ls")
        self.assertEqual((r.code, r.out), (4, ""))
        self.assertEqual(r.err, "error: the controller, vault, did not answer (the fake is down)\n"
                                "    so which server holds which workspace is unknown: check `tailscale status`\n")

    def test_the_controller_asks_its_own_api_too(self):
        self.assertEqual(self.w.wk("ls", on="vault").out, self.w.wk("ls").out)

    def test_listing_changes_nothing(self):
        before = self.w.state()
        self.assertEqual((self.w.wk("ls").effects, self.w.state()), ([], before))

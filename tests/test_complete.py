"""`wk __complete <n> <word>...`: the words the shell's completion offers, read from the commands' tables."""

import unittest

from tests.world import World
from wk import webkit


class TestComplete(unittest.TestCase):
    def setUp(self):
        self.w = World(here="lin")
        for name in ("ab-1", "ab-2", "fix"):
            self.w.workspace(name)
        self.w.workspace("old", on="mac")

    def offered(self, *typed, on=None):
        """What completes the last of the typed words."""
        r = self.w.wk("__complete", str(len(typed) - 1), *typed, on=on)
        self.assertEqual((r.code, r.err, r.effects), (0, "", []))
        return r.out.split()

    def test_the_first_word_is_a_command_and_a_groups_second_its_verb(self):
        self.assertEqual(self.offered("r"), ["rm", "run"])
        self.assertIn("ls", self.offered("machine", ""))
        self.assertNotIn("__complete", self.offered(""))

    def test_an_option_is_the_commands_own_or_a_global_one(self):
        self.assertEqual(self.offered("status", "--f"), ["--follow", "--force"])
        self.assertEqual(self.offered("--y"), ["--yes"])

    def test_a_workspace_is_one_of_this_servers_and_off_a_server_one_the_controller_holds(self):
        self.assertEqual(self.offered("rm", ""), ["ab-1", "ab-2", "fix"])
        self.assertEqual(self.offered("enter", "", on="desk"), ["ab-1", "ab-2", "fix", "old"])
        self.assertEqual(self.offered("build", "fix", "jsc-r"), [p for p in webkit.names() if p.startswith("jsc-r")])

    def test_rm_takes_more_than_one_and_a_name_given_is_not_offered_again(self):
        self.assertEqual(self.offered("rm", "ab-1", "--yes", ""), ["ab-2", "fix"])
        self.assertEqual(self.offered("enter", "fix", ""), [])

    def test_a_pattern_is_every_workspace_it_matches(self):
        self.assertEqual(self.offered("rm", "ab-*"), ["ab-1", "ab-2"])
        self.assertEqual(self.offered("rm", "zz-*"), [])

    def test_a_machine_after_on_and_the_shells_own_files_after_the_tail(self):
        self.assertEqual(self.offered("status", "--on", "m"), ["mac"])
        self.assertEqual(self.offered("run", "fix", "--", ""), [":files"])

    def test_with_no_controller_nothing_is_offered_and_nothing_said(self):
        self.w.machines["vault"].down = True
        self.assertEqual(self.offered("rm", "", on="desk"), [])

"""A git host is one entry of wk.creds.rules.HOSTS, and everything wk does for a host is derived from it: proven here by
adding an entry no code names and running what is derived, the real git included."""

import os
import subprocess
import tempfile
import unittest
from unittest import mock

from tests.credsworld import world
from tests.test_agent_session import make
from tests.test_trust import git_env
from tests.world import World
from wk.agent import session
from wk.creds import human, rules

ACCEPTS = lambda value, ctx: (rules.OK, "the forge knows it")       # noqa: E731
FORGE = rules.Host("the forge", "git.example.test",
                   rules.Rule("forge-user", "your account on the forge", rules.one_word, ACCEPTS), ("GIT_EXAMPLE_TEST_USERNAME",),
                   rules.Rule("forge-token", "a token of the forge's", rules.one_word, ACCEPTS), ("GIT_EXAMPLE_TEST_TOKEN", "FORGE_TOKEN"))
HELD = {"GIT_EXAMPLE_TEST_USERNAME": "me", "GIT_EXAMPLE_TEST_TOKEN": "t0ken", "FORGE_TOKEN": "t0ken"}


class TestAHostAdded(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(rules, "HOSTS", rules.HOSTS + (FORGE,))
        patch.start()
        self.addCleanup(patch.stop)

    def git(self, words, held, input=None, cwd=None):
        with tempfile.TemporaryDirectory() as home:
            env = dict({"PATH": os.environ["PATH"], "HOME": home, "GIT_CONFIG_NOSYSTEM": "1"}, **git_env(human.https_push()))
            return subprocess.run(["git"] + words, input=input, env=dict(env, **held), cwd=cwd, capture_output=True, text=True, timeout=20)

    def test_the_real_git_is_answered_with_its_token_by_a_session_that_holds_it_and_refused_by_name_in_one_that_does_not(self):
        asked = "protocol=https\nhost=git.example.test\n\n"
        r = self.git(["credential", "fill"], HELD, asked)
        self.assertEqual((r.returncode, "username=me\n" in r.stdout, "password=t0ken\n" in r.stdout), (0, True, True), r.stderr)
        # GitHub's token is not the forge's, and the forge's is not GitHub's.
        for held, host in (({"GITHUB_COM_TOKEN": "ghp_t"}, "git.example.test"), (HELD, "github.com")):
            r = self.git(["credential", "fill"], held, "protocol=https\nhost=%s\n\n" % host)
            self.assertEqual((r.returncode != 0, "password" in r.stdout), (True, False), host)
        self.assertIn("wk: this shell holds no the forge login, so git is told to stop: push from `wk enter x`", self.git(["credential", "fill"], {"WK_WORKSPACE": "x"}, asked).stderr)
        self.assertIn("(pi), which is given no the forge login", self.git(["credential", "fill"], {"WK_AGENT": "pi"}, asked).stderr)

    def test_the_real_git_sends_a_push_to_its_ssh_address_over_https(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.git(["init", "--quiet", tmp], {}).returncode, 0)
            for typed in ("git@git.example.test:o/n.git", "ssh://git@git.example.test/o/n.git"):
                self.assertEqual(self.git(["-C", tmp, "remote", "add", "r", typed], {}).returncode, 0)
                self.assertEqual(self.git(["-C", tmp, "remote", "get-url", "--push", "r"], {}).stdout, "https://git.example.test/o/n.git\n")
                self.git(["-C", tmp, "remote", "remove", "r"], {})

    def test_a_persons_session_is_given_its_login_and_an_agents_is_stripped_of_it(self):
        w = make()
        w.secrets.values.update({"forge-user": "me", "forge-token": "t0ken", "github-token": "ghp_t"})
        entered = w.wk("enter", "x", "--", "true")
        self.assertEqual(entered.effects[-1], "[lin] fake-enter --env=FORGE_TOKEN --env=GH_TOKEN --env=GITHUB_COM_TOKEN "
                                              "--env=GIT_EXAMPLE_TEST_TOKEN --env=GIT_EXAMPLE_TEST_USERNAME x true")
        started = w.wk("ai", "pi", "x", "--", "-p", "hi").effects[-1]
        for var in list(HELD) + ["GITHUB_COM_TOKEN", "GH_TOKEN"]:
            self.assertIn(" -u %s " % var, started)
        # The line an agent is started under, run for real from a shell that holds the login: nothing of it is left.
        r = subprocess.run(session.env_line({}) + ["env"], env=dict(HELD, PATH=os.environ["PATH"]), capture_output=True, text=True)
        self.assertEqual([line for line in r.stdout.splitlines() if line.split("=")[0] in HELD], [])

    def test_wk_new_makes_a_workspace_of_a_repository_on_it_and_refuses_one_on_a_host_with_no_entry_naming_both_it_holds(self):
        w = World(here="lin")
        r = w.wk("new", "x", "git@git.example.test:o/n.git")
        self.assertEqual((r.code, r.effects[2]), (0, "[lin] env GIT_TERMINAL_PROMPT=0 git -c credential.helper= clone https://git.example.test/o/n.git /home/u/wk/ws/x/src"))
        r = w.wk("new", "y", "git@codeberg.org:o/n.git")
        self.assertEqual((r.code, r.calls), (1, []))
        self.assertIn("is on codeberg.org, and wk holds a login for GitHub and the forge alone", r.err)

    def test_wk_key_set_stores_each_half_checked_by_the_entrys_own_rule(self):
        w = world()
        r = w.wk("key", "set", "forge-token", stdin="t0ken\n")
        self.assertEqual((r.code, w.secrets.values), (0, {"forge-token": "t0ken"}))
        self.assertIn("==> stored forge-token: the forge knows it", r.err)
        self.assertEqual(w.wk("key", "set", "forge-user", stdin="two words\n").code, 1)
        self.assertIn("forge-user, forge-token", w.wk("key", "set", "nope", stdin="x").err)


class TestTheHostsThereAre(unittest.TestCase):
    def test_with_no_host_added_nothing_is_derived_for_one(self):
        self.assertEqual([pair for pair in human.https_push() if "example.test" in pair[0]] + [v for v in human.names() if "EXAMPLE" in v], [])

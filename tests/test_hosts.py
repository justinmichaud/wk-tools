"""A git host is one entry of wk.creds.rules.HOSTS, and everything wk does for a host is derived from it: proven here by
adding an entry no code names and running what is derived, the real git included."""

import os
import shlex
import subprocess
import tempfile
import unittest
from unittest import mock

from tests.credsworld import world
from tests.forge import Forge
from tests.test_agent_session import make
from tests.test_trust import git_env
from tests.world import World
from wk.agent import session
from wk.core import act, seams
from wk.core.errors import Refused
from wk.core.fleet import Fleet
from wk.core.inv import Inv
from wk.core.machine import Local
from wk.creds import human, rules
from wk.workspace import lifecycle
from wk.workspace.drivers import Plain

ACCEPTS = lambda value, ctx: (rules.OK, "the forge knows it")       # noqa: E731
# One with an account's name beside its token and ssh's own port, as GitHub; one with a token alone and a port, as a GitLab.
FORGE = rules.Host("the forge", "git.example.test", rules.Rule("forge-token", "a token of the forge's", rules.one_word, ACCEPTS),
                   ("GIT_EXAMPLE_TEST_TOKEN", "FORGE_TOKEN"),
                   rules.Rule("forge-user", "your account on the forge", rules.one_word, ACCEPTS), ("GIT_EXAMPLE_TEST_USERNAME",))
LAB = rules.Host("the lab", "lab.example.test", rules.Rule("lab-token", "a token of the lab's", rules.one_word, ACCEPTS), ("LAB_TOKEN",), ssh_port=2200)
HELD = {"GIT_EXAMPLE_TEST_USERNAME": "me", "GIT_EXAMPLE_TEST_TOKEN": "t0ken", "FORGE_TOKEN": "t0ken"}


class TestAHostAdded(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(rules, "HOSTS", rules.HOSTS[:1] + (FORGE, LAB))
        patch.start()
        self.addCleanup(patch.stop)

    def git(self, words, held, input=None, cwd=None):
        with tempfile.TemporaryDirectory() as home:
            env = dict({"PATH": os.environ["PATH"], "HOME": home, "GIT_CONFIG_NOSYSTEM": "1"}, **git_env(human.helpers()))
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

    def test_a_host_with_a_token_alone_answers_git_with_it_under_any_name_and_a_push_goes_to_the_address_as_typed(self):
        r = self.git(["credential", "fill"], {"LAB_TOKEN": "l4b"}, "protocol=https\nhost=lab.example.test\n\n")
        self.assertEqual((r.returncode, r.stdout.splitlines()[-2:]), (0, ["username=wk", "password=l4b"]), r.stderr)
        self.assertIn(("LAB_TOKEN", "lab-token"), human.env())
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.git(["init", "--quiet", tmp], {}).returncode, 0)
            for typed, pushed in (("ssh://git@lab.example.test:2200/o/n.git", "ssh://git@lab.example.test:2200/o/n.git"),
                                  ("git@lab.example.test:o/n.git", "git@lab.example.test:o/n.git")):      # no rewriting: one rule
                self.git(["-C", tmp, "remote", "add", "r", typed], {})
                self.assertEqual(self.git(["-C", tmp, "remote", "get-url", "--push", "r"], {}).stdout, pushed + "\n")
                self.git(["-C", tmp, "remote", "remove", "r"], {})

    def test_the_real_git_sends_a_push_to_its_ssh_address_over_ssh_as_typed(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.git(["init", "--quiet", tmp], {}).returncode, 0)
            for typed in ("git@git.example.test:o/n.git", "ssh://git@git.example.test/o/n.git"):
                self.assertEqual(self.git(["-C", tmp, "remote", "add", "r", typed], {}).returncode, 0)
                self.assertEqual(self.git(["-C", tmp, "remote", "get-url", "--push", "r"], {}).stdout, typed + "\n")
                self.git(["-C", tmp, "remote", "remove", "r"], {})

    def test_a_persons_session_is_given_its_login_and_an_agents_is_stripped_of_it(self):
        w = make()
        w.secrets.values.update({"forge-user": "me", "forge-token": "t0ken", "github-token": "ghp_t"})
        entered = w.wk("enter", "x", "--", "true")
        self.assertEqual(entered.effects[-1], "[lin] fake-enter --env=FORGE_TOKEN --env=GH_TOKEN --env=GITHUB_COM_TOKEN "
                                              "--env=GIT_EXAMPLE_TEST_TOKEN --env=GIT_EXAMPLE_TEST_USERNAME x true")
        w.secrets.values["lab-token"] = "l4b"
        self.assertIn(" --env=LAB_TOKEN ", w.wk("enter", "x", "--", "true").effects[-1])
        started = w.wk("ai", "pi", "x", "--", "-p", "hi").effects[-1]
        for var in list(HELD) + ["GITHUB_COM_TOKEN", "GH_TOKEN", "LAB_TOKEN"]:
            self.assertIn(" -u %s " % var, started)
        # The line an agent is started under, run for real from a shell that holds the login: nothing of it is left.
        r = subprocess.run(session.env_line({}) + ["env"], env=dict(HELD, PATH=os.environ["PATH"]), capture_output=True, text=True)
        self.assertEqual([line for line in r.stdout.splitlines() if line.split("=")[0] in HELD], [])

    def test_wk_new_makes_a_workspace_of_a_repository_on_each_named_by_its_own_ssh_address_and_refuses_a_host_with_no_entry_naming_those_it_holds(self):
        w = World(here="lin")
        for name, typed, origin in (("x", "git@git.example.test:o/n.git", "git@git.example.test:o/n.git"),
                                    ("y", "ssh://git@lab.example.test:2200/o/n.git", "ssh://git@lab.example.test:2200/o/n.git")):
            r = w.wk("new", name, typed)
            self.assertEqual((r.code, r.effects[3]), (0, "[lin] %s clone %s /home/u/wk/ws/%s/src" % (shlex.join(human.git()), origin, name)))
        self.assertIn("is not the ssh address of a repository on the lab, whose ssh is on port 2200: ssh://git@lab.example.test:2200/o/n.git",
                      w.wk("new", "z", "git@lab.example.test:o/n.git").err)
        r = w.wk("new", "z", "git@codeberg.org:o/n.git")
        self.assertEqual((r.code, r.calls), (1, []))
        self.assertIn("is on codeberg.org, and wk holds a login for GitHub and the forge and the lab alone", r.err)

    def test_wk_key_set_stores_each_half_checked_by_the_entrys_own_rule(self):
        w = world()
        r = w.wk("key", "set", "forge-token", stdin="t0ken\n")
        self.assertEqual((r.code, w.secrets.values), (0, {"forge-token": "t0ken"}))
        self.assertIn("==> stored forge-token: the forge knows it", r.err)
        self.assertEqual(w.wk("key", "set", "forge-user", stdin="two words\n").code, 1)
        self.assertIn("forge-user, forge-token, lab-token, ", w.wk("key", "set", "nope", stdin="x").err)


class TestTheHostsThereAre(unittest.TestCase):
    def test_with_no_host_added_nothing_is_derived_for_one(self):
        self.assertEqual([pair for pair in human.helpers() if "example.test" in pair[0]] + [v for v in human.names() if "EXAMPLE" in v], [])


class TestARepositoryThatAsksForALogin(unittest.TestCase):
    """The clone and the fetch of a workspace that is not WebKit's, typed for real against a git host on this machine
    whose `private/` asks for a login, as a work GitLab does: the login is the one git process's, and nothing of it stays."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = os.path.realpath(tmp.name) + "/wk"
        self.forge = Forge(tmp.name, token="t0ken").__enter__()
        self.addCleanup(self.forge.__exit__)
        for path in ("private/n.git", "public/p.git"):
            self.forge.repository(path)
        here = rules.Host("the forge", self.forge.host, rules.Rule("forge-token", "a token of the forge's", rules.one_word, ACCEPTS), ("FORGE_TOKEN",))
        for patch in (mock.patch.object(rules, "HOSTS", rules.HOSTS[:1] + (here,)), mock.patch.dict(os.environ, self.forge.env),
                      mock.patch.object(act, "flags", act.Flags(quiet=True))):
            patch.start()
            self.addCleanup(patch.stop)
        self.private, self.public = ("https://%s/%s" % (self.forge.host, path) for path in ("private/n.git", "public/p.git"))

    def inv(self, **env):
        w = World(here="mac")
        return Inv("/", dict(env, WK_HOME=self.home), Fleet(lambda: w.confs, "mac", None, Local()), w.clock, None, {},
                   {"driver": lambda inv, kind, machine: Plain(self.home)})

    def ws(self, name):
        return seams.Workspace(name, "mac", "%s/ws/%s" % (self.home, name), "plain", seams.READY)

    def git(self, name, *words):
        r = subprocess.run(["git", "-C", self.ws(name).path + "/src"] + list(words), capture_output=True, text=True,
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
        return r.returncode, r.stdout.strip()

    def refused(self, do):
        with self.assertRaises(Refused) as caught:
            do()
        return str(caught.exception)

    def test_a_person_clones_it_with_the_login_their_command_holds_which_is_then_nowhere(self):
        lifecycle.make(self.inv(), "x", self.private, "typed", {"FORGE_TOKEN": "t0ken", "GH_TOKEN": "ghp_other"})
        self.assertEqual({login for path, login in self.forge.asked if login}, {"wk:t0ken"})
        self.assertEqual((self.git("x", "remote", "-v")[1].split()[:2], self.git("x", "log", "--format=%s")), (["origin", self.private], (0, "one")))
        src = self.ws("x").path + "/src"
        kept = subprocess.run(["grep", "-rlE", "t0ken|credential|FORGE_TOKEN", src + "/.git"], capture_output=True, text=True)
        self.assertEqual((kept.returncode, kept.stdout, "FORGE_TOKEN" in os.environ), (1, "", False))
        # With no login in its environment the same git, in that checkout, is answered by nobody.
        self.assertNotEqual(self.git("x", "fetch", "origin")[0], 0)
        self.assertTrue(os.path.exists(self.ws("x").path + "/.ready"))

    def test_with_no_login_it_is_refused_naming_the_wk_key_set_to_type_and_with_a_wrong_one_wk_key_check_and_neither_is_ready(self):
        said = self.refused(lambda: lifecycle.make(self.inv(), "x", self.private, "typed", {}))
        self.assertIn("wk: this shell holds no the forge login", said)
        self.assertIn("\n    this command was given no the forge login, so it reaches a public repository alone: `wk key set forge-token`, "
                      "typed on vault, stores one\n    `wk new x typed` again remakes it", said)
        said = self.refused(lambda: lifecycle.make(self.inv(), "x", self.private, "typed", {"FORGE_TOKEN": "wrong"}))
        self.assertIn("this command held the the forge login: `wk key check`, typed on vault, says whether forge-token is accepted", said)
        self.assertFalse(os.path.exists(self.ws("x").path + "/.ready"))

    def test_an_agent_makes_and_fetches_a_public_one_with_no_login_and_is_refused_a_private_one_by_name(self):
        agent = self.inv(WK_AGENT="pi")
        lifecycle.make(agent, "p", self.public, "typed", lifecycle.logins(agent))
        lifecycle.fetch_other(agent, self.ws("p"), lifecycle.logins(agent))
        self.assertEqual(([login for path, login in self.forge.asked if login], self.git("p", "log", "--format=%s")), ([], (0, "one")))
        said = self.refused(lambda: lifecycle.make(agent, "x", self.private, "typed", lifecycle.logins(agent)))
        self.assertIn("\n    an agent's session (pi) is given no login and no key, so it reaches a public repository alone: where the forge asks for one, "
                      "this command is a person's to type\n", said)

    def test_a_persons_fetch_brings_what_is_new_with_the_login_and_an_agents_fetch_of_the_same_workspace_is_refused_cleanly(self):
        lifecycle.make(self.inv(), "x", self.private, "typed", {"FORGE_TOKEN": "t0ken"})
        self.forge.commit("private/n.git", "two")
        agent = self.inv(WK_AGENT="pi")
        said = self.refused(lambda: lifecycle.fetch_other(agent, self.ws("x"), lifecycle.logins(agent)))
        self.assertIn("which is given no the forge login", said)
        self.assertIn("this command is a person's to type\n    `wk sync x` again", said)
        self.assertEqual(self.git("x", "log", "--format=%s", "origin/trunk"), (0, "one"))
        lifecycle.fetch_other(self.inv(), self.ws("x"), {"FORGE_TOKEN": "t0ken"})
        self.assertEqual(self.git("x", "log", "--format=%s", "origin/trunk"), (0, "two\none"))
        self.assertEqual(lifecycle.unsaved(Local(), self.ws("x")), "")


class TestTheSessionsKey(unittest.TestCase):
    """The store's ssh key given to a person's command (WK_SSH_KEY) is held by an ssh agent started for the command and gone
    with it, the variable unset before the command (wk.creds.human.KEYED); with no key the command runs as it is. Run
    by a real sh, ssh-keygen, ssh-agent and ssh-add."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        path = os.path.join(self.tmp.name, "k")
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "wk git", "-f", path], check=True)
        with open(path) as f:
            self.key = f.read()
        self.fingerprint = subprocess.run(["ssh-keygen", "-lf", path], capture_output=True, text=True, check=True).stdout.split()[1]

    def run_keyed(self, env):
        argv = human.keyed(["sh", "-c", 'ssh-add -l 2>&1; echo "var=${WK_SSH_KEY-unset}"; echo "sock=${SSH_AUTH_SOCK-none}"'])
        return subprocess.run(argv, env=dict(os.environ, **env), capture_output=True, text=True)

    def test_with_the_key_the_command_runs_under_an_agent_that_holds_it_and_the_variable_is_gone(self):
        r = self.run_keyed({"WK_SSH_KEY": self.key, "SSH_AUTH_SOCK": ""})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(self.fingerprint, r.stdout)
        self.assertIn("var=unset\n", r.stdout)
        self.assertNotIn("sock=none", r.stdout)
        self.assertNotIn(self.key.splitlines()[1], r.stdout + r.stderr, "the key's text is nowhere in the command's words")

    def test_without_the_key_the_command_runs_as_it_is(self):
        env = {k: v for k, v in os.environ.items() if k not in ("WK_SSH_KEY", "SSH_AUTH_SOCK")}
        argv = human.keyed(["sh", "-c", 'echo "var=${WK_SSH_KEY-unset}"; echo "sock=${SSH_AUTH_SOCK-none}"'])
        r = subprocess.run(argv, env=env, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, "var=unset\nsock=none\n"), r.stderr)

    def test_gits_line_is_keyed_and_the_entered_shell_too(self):
        self.assertEqual(human.git()[:4], ["sh", "-c", human.KEYED, "sh"])
        self.assertEqual(human.git()[4:7], ["env", "GIT_TERMINAL_PROMPT=0", "GIT_SSH_COMMAND=" + human.GIT_SSH])
        from wk.workspace import drivers
        r = subprocess.run(["sh", "-c", drivers.ENTER, self.tmp.name, self.tmp.name + "/no-env.sh", "-c", 'ssh-add -l; echo "var=${WK_SSH_KEY-unset}"'],
                           env=dict(os.environ, WK_SSH_KEY=self.key, SHELL="/bin/sh", SSH_AUTH_SOCK=""), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(self.fingerprint, r.stdout)
        self.assertIn("var=unset", r.stdout)

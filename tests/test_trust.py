"""DESIGN.md, Trust: agents neither push nor change anything on GitHub, and a person's session does both.

This was lost once, in a redesign that delivered the push keys and github-token to every server at setup, where any
agent read them. Now no machine but the controller holds a credential at rest: a person's session asks for the logins
and holds them in its memory alone, and an agent's is given none and inherits none. These tests are that rule; a
change that fails one is a change to the design, made there first."""

import glob
import os
import re
import shutil
import subprocess
import tempfile
import unittest

from tests import ROOT
from tests.world import World
from wk.agent import session
from wk.api import server
from wk.creds import agent, hooks, human, injector

# Store names a playbook may read for a server: pi's model key is the one an agent may hold, and sudo's password is
# Ansible's to become root with on a Mac, never written there.
AGENT_MAY_HOLD = {"litellm-key", "sudo-password"}
HOME = "/home/u/wk"


def server_playbooks():
    """Every task file, template and playbook that runs against a server: all but the controller's role and the install."""
    paths = glob.glob(os.path.join(ROOT, "ansible", "roles", "*", "**", "*"), recursive=True) + \
        [os.path.join(ROOT, "ansible", name) for name in ("site.yml", "check.yml")]
    return {p: open(p).read() for p in paths if os.path.isfile(p) and "/roles/controller/" not in p}


class TestNothingDeliversAPersonsCredentialsToAServer(unittest.TestCase):
    def test_no_playbook_reads_a_github_or_bugzilla_login_from_the_store_for_a_server(self):
        read = {name for text in server_playbooks().values() for name in re.findall(r"wk_store ~ '/([\w/-]+)'", text)}
        self.assertEqual(read - AGENT_MAY_HOLD, set())

    def test_no_playbook_writes_a_push_key_or_a_persons_logins(self):
        for path, text in server_playbooks().items():
            self.assertNotRegex(text, r"dest: .*/(deploy|credentials\.sh)", path)

    def test_env_sh_which_an_agent_sources_holds_no_secret_and_sources_none(self):
        with open(os.path.join(ROOT, "ansible", "roles", "credentials", "templates", "env.sh.j2")) as f:
            text = f.read()
        self.assertNotIn("lookup(", text)
        self.assertNotRegex(text, r"(^|\n)\s*(\.|source) ")
        self.assertIn("wk_https_push", text)

    def test_setup_removes_what_an_older_wk_left_on_a_server(self):
        with open(os.path.join(ROOT, "ansible", "roles", "credentials", "tasks", "main.yml")) as f:
            text = f.read()
        self.assertIn("loop: [%s]" % ", ".join(hooks.LEFT), text)
        self.assertIn("rotate-key", hooks.LEFT)


class TestNoClaudeLoginRestsOnAServer(unittest.TestCase):
    """`wk ai claude --own-login` is the way through when the injector cannot serve, and leaves a claude.ai login at rest:
    the next setup removes it, the person's own keychain item excepted, and the check proves none is left."""

    def read(self, *path):
        with open(os.path.join(ROOT, "ansible", *path)) as f:
            return f.read()

    def test_setup_removes_the_own_logins_directory_claudes_default_file_and_wks_two_keychain_items(self):
        text = self.read("roles", "credentials", "tasks", "claude.yml")
        self.assertIn('loop: ["{{ wk_home }}/%s", "{{ ansible_facts[\'env\'][\'HOME\'] }}/.claude/.credentials.json"]' % agent.OWN_LOGIN_DIR, text)
        self.assertIn("\"Claude Code-credentials-{{ ((wk_home ~ '/' ~ item) | hash('sha256'))[:8] }}\"", text)
        self.assertIn("loop: [%s, %s]" % (agent.OWN_LOGIN_DIR, agent.LOGIN_DIR), text)
        self.assertNotRegex(text, r"-s ['\"]?Claude Code-credentials['\"]?[ ;]")

    def test_the_check_proves_the_placeholder_is_one_and_no_login_rests_in_a_file(self):
        text = self.read("check.yml")
        for words in ("grep -qF %s" % injector.PLACEHOLDER, 'test ! -e "${WK_HOME:-$HOME/wk}/%s"' % agent.OWN_LOGIN_DIR, "test ! -e ~/.claude/.credentials.json"):
            self.assertIn(words, text)


class TestAPersonsSessionHoldsThemInMemoryAlone(unittest.TestCase):
    def test_on_every_server_wk_enter_asks_for_the_logins_and_writes_nothing(self):
        for on in ("lin", "mac", "box"):
            w = World(here=on)
            w.secrets.values.update({"github-token": "ghp_t"})
            w.workspace("x", on=on)
            before = dict(w.machines[on].files)
            r = w.wk("enter", "x", "--", "git", "push")
            self.assertEqual(r.effects[0], "[vault] POST /logins", on)
            self.assertEqual(w.machines[on].files, before, on)
            self.assertNotIn("ghp_t", " ".join(r.calls), on)

    def test_the_controller_has_no_request_that_hands_out_or_revokes_a_push_key(self):
        w = World()
        for path in ("/credentials", "/revoke"):
            self.assertEqual(server.answer(w.inv("vault"), "POST", path, None, w.confs["lin"])[0], 404, path)


class TestGitAsksTheSessionAlone(unittest.TestCase):
    """The real git, with the configuration env.sh and `wk logins` give it, asked for GitHub's login with no terminal."""

    def fill(self, token):
        git = shutil.which("git")
        if git is None:
            self.skipTest("live: no git here")
        with tempfile.TemporaryDirectory() as tmp:
            # A helper configured before wk's that knows a login, as Xcode's git's osxkeychain does with a person's keychain.
            with open(os.path.join(tmp, "gitconfig"), "w") as f:
                f.write('[credential]\n\thelper = "!f() { echo username=kc; echo password=from-the-keychain; }; f"\n')
            env = dict({"PATH": os.environ.get("PATH", ""), "HOME": tmp, "GIT_CONFIG_NOSYSTEM": "1",
                        "GIT_CONFIG_GLOBAL": os.path.join(tmp, "gitconfig")}, **human.git_env(human.HTTPS_PUSH))
            if token:
                env["GITHUB_COM_TOKEN"] = token
            return subprocess.run([git, "credential", "fill"], input="protocol=https\nhost=github.com\n\n", env=env,
                                  capture_output=True, text=True, timeout=20, start_new_session=True)

    def test_a_session_with_the_token_is_answered_with_it_and_nothing_else(self):
        r = self.fill("ghp_t")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("password=ghp_t\n", r.stdout)
        self.assertNotIn("from-the-keychain", r.stdout)

    def test_a_session_with_none_is_refused_at_once_and_given_no_other_helpers_login(self):
        r = self.fill(None)
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("from-the-keychain", r.stdout)


class TestAnAgentStartsWithNone(unittest.TestCase):
    def setUp(self):
        self.w = World(here="lin")
        self.w.workspace("x")
        self.w.machines["lin"].files[session.pi_bin(HOME)] = "pi"

    def test_it_starts_marked_with_every_login_variable_unset_and_asks_the_controller_for_nothing(self):
        r = self.w.wk("ai", "pi", "x", tty=True)
        self.assertEqual(len(r.effects), 1)
        self.assertIn(" ".join("-u " + var for var in human.NAMES) + " WK_AGENT=pi ", r.effects[0])
        self.assertEqual(set(human.NAMES), {var for var, _ in human.ENV})
        self.assertNotIn("[vault]", " ".join(r.calls))

    def test_typed_in_a_persons_shell_it_still_starts_with_none(self):
        logins = {var: "secret" for var in human.NAMES}
        r = self.w.wk("ai", "pi", "x", tty=True, env=logins)
        self.assertNotIn("secret", " ".join(r.calls))
        self.assertIn("-u GH_TOKEN", r.effects[-1])

    def test_an_agents_shell_asks_for_none(self):
        r = self.w.wk("enter", "x", "--", "git", "push", env={"WK_AGENT": "claude"})
        self.assertEqual(r.effects, ["[lin] fake-enter x git push"])
        self.assertNotIn("[vault]", " ".join(r.calls))


class TestTheCheckProvesIt(unittest.TestCase):
    def test_wk_machine_check_refuses_an_agents_push_and_makes_a_persons(self):
        with open(os.path.join(ROOT, "ansible", "check.yml")) as f:
            text = f.read()
        self.assertIn("- name: An agent's shell cannot push", text)
        self.assertIn("- name: A person's shell pushes to the fork, as a dry run", text)


class TestTheDesignSaysIt(unittest.TestCase):
    def test_design_md_states_the_rule(self):
        with open(os.path.join(ROOT, "DESIGN.md")) as f:
            self.assertIn("Agents neither push nor change anything on GitHub", f.read())

"""DESIGN.md, Trust: agents neither push nor change anything on GitHub, and a person's session does both.

This was lost once, in a redesign that delivered the push keys and github-token to every server at setup, where any
agent read them. Now no server holds a credential at rest: a person's session asks for the logins
and holds them in its memory alone, and an agent's is given none and inherits none. These tests are that rule; a
change that fails one is a change to the design, made there first."""

import glob
import http.server
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import threading
import unittest

from tests import ROOT
from tests.world import World
from wk.agent import session
from wk.api import server
from wk.creds import human, rules

# Store names a playbook may read for a server: pi's model key is the one an agent may hold, sudo's password is
# Ansible's to become root with on a Mac, never written there, and a Mac's own account's password (mac/<machine>/password)
# is what its loginwindow logs the user in with, in root's /etc/kcpassword: the Mac holds nothing of a person's.
AGENT_MAY_HOLD = {"litellm-key", "sudo-password", "mac/"}
HOME = "/home/u/wk"


def git_env(pairs):
    """git's configuration as its environment (GIT_CONFIG_COUNT, _KEY_<n>, _VALUE_<n>; git 2.31 on)."""
    env = {"GIT_CONFIG_COUNT": str(len(pairs))}
    for n, (key, value) in enumerate(pairs):
        env.update({"GIT_CONFIG_KEY_%d" % n: key, "GIT_CONFIG_VALUE_%d" % n: value})
    return env


def server_playbooks():
    """Every task file, template and playbook that runs against a server: all but the controller's and the workstation's
    roles and the install. A workstation holds the person's logins at rest (DESIGN.md, Credentials)."""
    paths = glob.glob(os.path.join(ROOT, "ansible", "roles", "*", "**", "*"), recursive=True) + \
        [os.path.join(ROOT, "ansible", name) for name in ("site.yml", "check.yml")]
    found = {}
    for p in paths:
        if os.path.isfile(p) and "/roles/controller/" not in p and "/roles/workstation/" not in p:
            with open(p) as f:
                found[p] = f.read()
    return found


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
        self.assertIn("wk_helpers", text)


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
    """The real git, with the configuration env.sh gives it, asked for GitHub's login with no terminal."""

    def fill(self, token, **marks):
        git = shutil.which("git")
        if git is None:
            self.skipTest("live: no git here")
        with tempfile.TemporaryDirectory() as tmp:
            # A helper configured before wk's that knows a login, as Xcode's git's osxkeychain does with a person's keychain.
            with open(os.path.join(tmp, "gitconfig"), "w") as f:
                f.write('[credential]\n\thelper = "!f() { echo username=kc; echo password=from-the-keychain; }; f"\n')
            env = dict({"PATH": os.environ.get("PATH", ""), "HOME": tmp, "GIT_CONFIG_NOSYSTEM": "1",
                        "GIT_CONFIG_GLOBAL": os.path.join(tmp, "gitconfig")}, **git_env(human.helpers()))
            env.update(marks)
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

    def test_a_refusal_says_what_to_type_before_gits_own_words_and_tells_an_agent_the_push_or_fetch_is_not_its(self):
        """git's words alone are the helper's text and "told us to quit": a push from a plain ssh shell on moose."""
        r = self.fill(None)
        self.assertIn("wk: this shell holds no GitHub login, so git is told to stop: push from `wk enter <ws>`", r.stderr)
        self.assertLess(r.stderr.index("wk: this shell"), r.stderr.index("told us to quit"))
        self.assertIn("push from `wk enter x`", self.fill(None, WK_WORKSPACE="x").stderr)
        r = self.fill(None, WK_AGENT="pi", WK_WORKSPACE="x")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("wk: this is the session of an agent (pi), which is given no GitHub login: what asks for one, a push or a fetch, is the person's to type\n", r.stderr)
        self.assertNotIn("wk enter", r.stderr.split("fatal:")[0])
        self.assertEqual(self.fill("ghp_t").stderr, "")


class TestAnAgentsFetchIsRefusedInTheSameWords(unittest.TestCase):
    """git asks the helper for a fetch as for a push and tells it neither: the real git fetching from a local server that
    asks for a login, with GitHub's helper configured for that server."""

    def test_a_fetch_that_asks_for_a_login_in_an_agents_session_is_refused_naming_a_fetch_too(self):
        git = shutil.which("git")
        if git is None:
            self.skipTest("live: no git here")

        class Asks(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="x"')
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        httpd = http.server.HTTPServer(("127.0.0.1", 0), Asks)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        url = "http://127.0.0.1:%d/" % httpd.server_address[1]
        github = [host for host in rules.HOSTS if host.host == "github.com"][0]
        with tempfile.TemporaryDirectory() as tmp:
            env = dict({"PATH": os.environ.get("PATH", ""), "HOME": tmp, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0",
                        "WK_AGENT": "pi"}, **git_env([("credential.%s.helper" % url, human.helper(github))]))
            r = subprocess.run([git, "ls-remote", url + "r.git"], env=env, capture_output=True, text=True, timeout=20, start_new_session=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("wk: this is the session of an agent (pi), which is given no GitHub login: what asks for one, a push or a fetch, "
                      "is the person's to type\n", r.stderr)


class TestAnAgentStartsWithNone(unittest.TestCase):
    def setUp(self):
        self.w = World(here="lin")
        self.w.workspace("x")
        self.w.machines["lin"].files.update({session.pi_bin(HOME): "pi", session.node_bin(HOME) + "/node": "node"})

    def test_it_starts_marked_with_every_login_variable_unset_and_asks_the_controller_for_nothing(self):
        r = self.w.wk("ai", "pi", "x", tty=True)
        self.assertEqual(len(r.effects), 1)
        self.assertIn(" ".join("-u " + var for var in session.unset()) + " WK_AGENT=pi ", r.effects[0])
        self.assertEqual(set(human.names()), {var for var, _ in human.env()})
        self.assertNotIn("[vault]", " ".join(r.calls))

    def test_no_request_gives_an_agent_a_login_and_a_session_with_the_whole_store_behind_it_holds_none(self):
        """Pushing, commenting and posting in public are the person's: an agent is given no GitHub and no Bugzilla login."""
        self.w.secrets.values.update({"github-user": "me", "github-token": "ghp_t", "bugzilla-user": "me@example.org", "bugzilla-password": "b pw"})
        self.assertEqual(server.answer(self.w.inv("vault"), "POST", "/logins/agent", None, self.w.confs["lin"])[0], 404)
        seen = []
        self.w.machines["lin"].on(("fake-enter",), lambda call: seen.append(call) and None)
        r = self.w.wk("ai", "pi", "x", tty=True)
        self.assertEqual((r.code, seen[0].env), (0, None))
        for word in ("ghp_t", "b pw", "me@example.org", "[vault]"):
            self.assertNotIn(word, " ".join(r.calls))
        self.assertIn(" ".join("-u " + var for var in session.unset()) + " WK_AGENT=pi ", r.effects[-1])

    def test_typed_in_a_persons_shell_it_still_starts_with_none(self):
        logins = {var: "secret" for var in human.names()}
        r = self.w.wk("ai", "pi", "x", tty=True, env=logins)
        self.assertNotIn("secret", " ".join(r.calls))
        self.assertIn("-u GH_TOKEN", r.effects[-1])

    def test_the_line_wk_ai_starts_an_agent_under_really_run_in_a_persons_shell_leaves_it_no_login_and_git_says_so(self):
        """`wk ai` typed in the shell `wk enter` opens (Zed's terminal is one): the line it starts each agent under, run
        by the real `env` from an environment holding every login the controller answers, and the real git asked for
        GitHub's login under it, as an agent's push asks."""
        git = shutil.which("git")
        if git is None:
            self.skipTest("live: no git here")
        self.w.machines["lin"].files[session.claude_bin(HOME)] = "claude"
        self.w.secrets.values.update({"github-user": "gh-user-7", "github-token": "ghp_t", "bugzilla-user": "bz-7@example.org", "bugzilla-password": "b pw 7",
                                      "igalia-gitlab-token": "glpat-7", "ssh-key": "-----BEGIN OPENSSH PRIVATE KEY-----\nk\n-----END OPENSSH PRIVATE KEY-----"})
        held = server.answer(self.w.inv("vault"), "POST", "/logins", "lin", body=self.w.proof("lin"))[1]["env"]
        self.assertEqual(set(held), set(human.names()))
        for agent in session.START:
            with self.subTest(agent=agent), tempfile.TemporaryDirectory() as tmp:
                words = shlex.split(self.w.wk("ai", agent, "x", tty=True, env=held).effects[-1].split("] ", 1)[1])
                first = end = words.index("env")    # env's own words: each -u <variable>, then each <variable>=<value>
                while words[end + 1] == "-u" or re.fullmatch(r"\w+=.*", words[end + 1]):
                    end += 2 if words[end + 1] == "-u" else 1
                under = words[first:end + 1]
                self.assertIn("WK_AGENT=" + agent, under)
                shell = dict(held, PATH=os.environ.get("PATH", ""), HOME=tmp, GIT_CONFIG_NOSYSTEM="1", WK_WORKSPACE="x", **git_env(human.helpers()))
                has = subprocess.run(under + ["env"], env=shell, capture_output=True, text=True, timeout=20).stdout
                self.assertEqual([line for line in has.splitlines() if line.split("=")[0] in human.names()], [])
                for value in held.values():
                    self.assertNotIn(value, has)
                self.assertIn("WK_AGENT=%s\n" % agent, has)
                r = subprocess.run(under + [git, "credential", "fill"], input="protocol=https\nhost=github.com\n\n", env=shell,
                                   capture_output=True, text=True, timeout=20, start_new_session=True)
                self.assertNotEqual(r.returncode, 0)
                self.assertEqual(r.stdout, "")
                self.assertIn("wk: this is the session of an agent (%s), which is given no GitHub login: what asks for one, a push or a fetch, is the person's to type\n" % agent, r.stderr)
                # The same question in the person's shell itself is answered.
                r = subprocess.run([git, "credential", "fill"], input="protocol=https\nhost=github.com\n\n", env=shell,
                                   capture_output=True, text=True, timeout=20, start_new_session=True)
                self.assertIn("password=ghp_t\n", r.stdout)

    def test_an_agents_shell_asks_for_none(self):
        r = self.w.wk("enter", "x", "--", "git", "push", env={"WK_AGENT": "claude"})
        self.assertEqual(r.effects, ["[lin] fake-enter x git push"])
        self.assertNotIn("[vault]", " ".join(r.calls))

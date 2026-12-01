import json
import os
import shlex
import subprocess
import tempfile
import unittest

from tests import agent_toy
from tests.world import CONFS, World
from wk.agent import session
from wk.core.machine import Result
from wk.core.vars import VARS
from wk.creds import human

HOME = "/home/u/wk"
SRC = HOME + "/ws/x/src"
ASK = "[vault] POST /logins/agent"
INJECTED = {"CLAUDE_ENV_FILE": HOME + "/claude-env.sh", "CLAUDE_SECURESTORAGE_CONFIG_DIR": HOME + "/claude-login", "DISABLE_AUTOUPDATER": "1", "HTTPS_PROXY": "http://vault:3128",
            "NODE_EXTRA_CA_CERTS": HOME + "/injector-ca.pem", "https_proxy": "http://vault:3128"}
CLAUDE = [session.claude_bin(HOME), "--dangerously-skip-permissions", "--remote-control", "x"]
NODE = "%s/cache/node-%s/bin" % (HOME, VARS["wk_node"])
# pi is run by a shell that puts the pinned node's bin first on the PATH the session has.
PI = ["sh", "-c", 'PATH="$0:$PATH" exec "$@"', NODE, HOME + "/cache/agents/pi/node_modules/.bin/pi"]
ANSWERED = session.answered(None, SRC)
# Every login variable a person's shell may hold, unset in the agent's session.
UNSET = [w for var in human.NAMES for w in ("-u", var)]


def make(on="lin", state="ready", confs=CONFS):
    """A world whose server `on` holds the workspace x and both agents, and is where the commands are typed."""
    w = World(here=on, commands=[agent_toy], confs=confs)
    w.workspace("x", on=on, state=state)
    w.machines[on].files.update({session.claude_bin(HOME): "claude", session.pi_bin(HOME): "pi", NODE + "/node": "node"})
    return w


def line(on, argv, env, tty=False):
    """The shell `wk enter` opens, running the agent under `env`."""
    return "[%s] %s" % (on, shlex.join(["fake-enter"] + ["-t"] * tty + ["x", "env"] + UNSET + ["WK_AGENT=%s" % ("pi" if argv[0] == PI[0] else "claude"), "WK_WORKSPACE=x"] + ["%s=%s" % kv for kv in sorted(env.items())] + argv))


class TestStart(unittest.TestCase):
    def test_claude_is_started_in_the_login_shell_on_the_terminal_through_the_injector_with_remote_control_named_for_the_workspace(self):
        w = make()
        r = w.wk("ai", "claude", "x", tty=True)
        self.assertEqual(r.effects, ["[lin] write /home/u/.claude.json", ASK, line("lin", CLAUDE, INJECTED, tty=True)])
        self.assertEqual(r.code, 0)
        self.assertEqual((w.machines["lin"].read("/home/u/.claude.json"), w.machines["lin"].modes["/home/u/.claude.json"]), (ANSWERED, "600"))
        self.assertEqual(r.err, "==> this session holds the logins (none) in its memory alone\n==> starting claude in x\n")

    def test_pi_gets_no_proxy_no_ca_and_no_claude_state(self):
        r = make().wk("ai", "pi", "x", tty=True)
        self.assertEqual(r.effects, [ASK, line("lin", PI, {}, tty=True)])
        self.assertNotIn("PROXY", "".join(r.calls).upper())

    def test_pi_is_started_with_the_pinned_nodes_bin_first_on_the_sessions_path_and_given_the_words_after_the_dashes(self):
        for on in ("lin", "mac"):
            r = make(on).wk("ai", "pi", "x", "--", "-p", "say OK")
            self.assertEqual((r.code, r.err), (0, "==> this session holds the logins (none) in its memory alone\n==> starting pi in x\n"))
            self.assertEqual(r.effects, [ASK, "[%s] fake-enter x env %s WK_AGENT=pi WK_WORKSPACE=x sh -c 'PATH=\"$0:$PATH\" exec \"$@\"' "
                                         "%s/cache/node-%s/bin %s/cache/agents/pi/node_modules/.bin/pi -p 'say OK'"
                                         % (on, " ".join(UNSET), HOME, VARS["wk_node"], HOME)])

    def test_that_start_line_run_for_real_finds_a_launchers_node_in_the_pinned_bin_before_the_paths_own(self):
        with tempfile.TemporaryDirectory() as d:
            for name, text in (("pinned/node", '#!/bin/sh\necho "pinned node runs $*"\n'), ("other/node", "#!/bin/sh\necho another node\n"),
                               ("pi", "#!/usr/bin/env node\n")):
                os.makedirs(os.path.dirname(os.path.join(d, name)), exist_ok=True)
                with open(os.path.join(d, name), "w") as f:
                    f.write(text)
                os.chmod(os.path.join(d, name), 0o755)
            _, argv, extra = session.pi(None, None, HOME)
            self.assertEqual((argv[3:], extra), (PI[3:], {}))
            ran = subprocess.run(argv[:3] + [d + "/pinned", d + "/pi", "-p", "say OK"], capture_output=True, text=True,
                                 env={"PATH": "%s/other:%s" % (d, os.environ["PATH"])})
            self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, "pinned node runs %s/pi -p say OK\n" % d, ""))

    def test_a_mac_starts_it_the_same_way(self):
        r = make("mac").wk("ai", "claude", "x", tty=True)
        self.assertEqual(r.calls[-1], line("mac", CLAUDE, INJECTED, tty=True))

    def test_the_words_after_the_dashes_go_to_the_agent_and_its_exit_code_comes_back(self):
        w = make()
        w.machines["lin"].on(("fake-enter", "-t"), Result(3))
        r = w.wk("ai", "claude", "x", "--", "-r", "--model", "opus", tty=True)
        self.assertEqual((r.code, r.calls[-1]), (3, line("lin", CLAUDE + ["-r", "--model", "opus"], INJECTED, tty=True)))

    def test_given_words_and_no_terminal_the_agent_runs_without_one(self):
        r = make().wk("ai", "claude", "x", "--", "-p", "say OK")
        self.assertEqual((r.code, r.calls[-1]), (0, line("lin", CLAUDE + ["-p", "say OK"], INJECTED)))
        self.assertNotIn("fake-enter -t", r.calls[-1])

    def test_no_words_and_no_terminal_is_refused_naming_the_prompt_form(self):
        r = make().wk("ai", "claude", "x")
        self.assertEqual((r.code, r.calls), (4, []))
        self.assertEqual(r.err, "error: an agent's session needs a terminal and there is none: give the agent its prompt, "
                                "`wk ai claude x -- -p <prompt>`\n")

    def test_the_injectors_port_is_the_controllers_conf_when_it_names_one(self):
        r = make(confs=dict(CONFS, vault=CONFS["vault"] + "\ninjector_port=9000")).wk("ai", "claude", "x", tty=True)
        self.assertIn("HTTPS_PROXY=http://vault:9000 ", r.calls[-1])
        self.assertIn("https_proxy=http://vault:9000 ", r.calls[-1])

    def test_on_a_workstation_it_is_refused_for_a_workspace_no_server_holds(self):
        r = World(commands=[agent_toy]).wk("ai", "claude", "x", tty=True)
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertIn("error: no server holds a workspace named x", r.err)

    def test_answers_claude_already_holds_are_not_written_again(self):
        w = make()
        w.machines["lin"].files["/home/u/.claude.json"] = ANSWERED
        self.assertEqual(w.wk("ai", "claude", "x", tty=True).effects, [ASK, line("lin", CLAUDE, INJECTED, tty=True)])

    def test_a_dry_run_writes_nothing_and_starts_nothing(self):
        r = make().wk("--dry-run", "ai", "claude", "x", tty=True)
        self.assertEqual((r.code, r.effects, r.plan), (0, [], ["[lin] write /home/u/.claude.json", ASK, line("lin", CLAUDE, INJECTED, tty=True)]))


class TestNoCredentials(unittest.TestCase):
    """No server holds a person's credentials at rest, so an agent's session takes nothing away first: it is marked and
    inherits no login (DESIGN.md, Agent sessions)."""

    def test_typed_in_a_persons_shell_the_agent_inherits_no_login(self):
        logins = {var: "secret-%s" % var for var in human.NAMES}
        r = make().wk("ai", "pi", "x", tty=True, env=logins)
        self.assertEqual(r.effects, [ASK, line("lin", PI, {}, tty=True)])
        self.assertNotIn("secret-", " ".join(r.calls))

    def test_it_asks_the_controller_for_the_bugzilla_login_alone_and_holds_it_in_the_sessions_environment(self):
        w = make()
        w.secrets.values.update({"github-user": "me", "github-token": "ghp_t", "bugzilla-user": "me@example.org", "bugzilla-password": "b pw"})
        seen = []
        w.machines["lin"].on(("fake-enter",), lambda call: seen.append(call) and None)
        r = w.wk("ai", "pi", "x", tty=True)
        held = [human.BUGZILLA + "_PASSWORD", human.BUGZILLA + "_USERNAME"]
        self.assertEqual((r.code, r.effects[0]), (0, ASK))
        # The two names are given to the session by name and are the only login variables not unset; no value is on
        # the command line, and nothing of GitHub's is anywhere.
        self.assertIn("fake-enter -t --env=%s --env=%s x env -u GH_TOKEN -u GITHUB_COM_TOKEN -u GITHUB_COM_USERNAME WK_AGENT=pi" % tuple(held), r.effects[1])
        self.assertEqual(seen[0].env, {held[0]: "b pw", held[1]: "me@example.org"})
        self.assertNotIn("b pw", " ".join(r.calls))
        self.assertNotIn("ghp_t", " ".join(r.calls) + repr(seen[0].env))
        self.assertIn("==> this session holds the logins (%s) in its memory alone\n" % ", ".join(held), r.err)

    def test_with_the_controller_down_it_says_so_and_starts_with_no_login(self):
        w = make()
        w.machines["vault"].down = True
        r = w.wk("ai", "pi", "x", tty=True)
        self.assertEqual((r.code, r.effects), (0, [line("lin", PI, {}, tty=True)]))
        self.assertIn("warning: the controller, vault, did not answer", r.err)
        self.assertIn("so the agent's session has no GitHub or Bugzilla login", r.err)


class TestRefusals(unittest.TestCase):
    def refused(self, w, want, *words):
        r = w.wk(*(words or ("ai", "claude", "x")), tty=True)
        self.assertEqual((r.code, r.err, r.effects), (1, "error: %s\n" % want, []))

    def test_an_agent_that_is_neither(self):
        self.refused(make(), "no agent named codex: the agents are claude and pi", "ai", "codex", "x")

    def test_a_workspace_this_server_does_not_hold(self):
        self.refused(make(), "no workspace named y on lin: `wk ls` lists them, `wk new y` makes it", "ai", "claude", "y")

    def test_a_workspace_that_is_not_ready(self):
        self.refused(make(state="broken"), "workspace x on lin is not made (broken): wait for its `wk new`, or `wk new x` remakes a broken one")

    def test_an_agent_that_is_not_installed(self):
        for agent, path in (("claude", session.claude_bin(HOME)), ("pi", session.pi_bin(HOME)), ("pi", NODE + "/node")):
            w = make()
            del w.machines["lin"].files[path]
            self.refused(w, "%s is not installed on lin: there is no %s\n    wk machine setup lin, typed on vault" % (agent, path), "ai", agent, "x")

    def test_a_claude_json_that_is_not_claudes(self):
        for text in ("not json", "[]", '{"projects": {"%s": []}}' % SRC):
            w = make()
            w.machines["lin"].files["/home/u/.claude.json"] = text
            self.refused(w, "/home/u/.claude.json is not the JSON object Claude Code keeps there, so its start-up answers cannot be recorded\n"
                            "    remove it and start again")


class TestForce(unittest.TestCase):
    def test_force_alone_still_starts_claude_through_the_injector(self):
        r = make().wk("ai", "claude", "x", "--force", tty=True)
        self.assertEqual(r.calls[-1], line("lin", CLAUDE, INJECTED, tty=True))


class TestStartUpAnswers(unittest.TestCase):
    def test_the_start_up_answers_are_added_to_what_claude_already_keeps(self):
        new = json.loads(session.answered('{"numStartups": 3, "projects": {"/other": {"x": 1}}}', "/w/src"))
        self.assertEqual(new, {"numStartups": 3, "hasCompletedOnboarding": True, "remoteDialogSeen": True,
                               "projects": {"/other": {"x": 1}, "/w/src": {"hasTrustDialogAccepted": True}}})

    def test_no_file_is_an_empty_one_and_an_answered_one_is_left(self):
        text = session.answered(None, "/w/src")
        self.assertEqual((sorted(json.loads(text)), session.answered(text, "/w/src")), (["hasCompletedOnboarding", "projects", "remoteDialogSeen"], None))

import hashlib
import json
import shlex
import unittest

from tests import agent_toy
from tests.world import CONFS, World
from wk.agent import session
from wk.core.machine import Result
from wk.creds import human

HOME = "/home/u/wk"
SRC = HOME + "/ws/x/src"
INJECTED = {"CLAUDE_SECURESTORAGE_CONFIG_DIR": HOME + "/claude-login", "DISABLE_AUTOUPDATER": "1", "HTTPS_PROXY": "http://vault:3128",
            "NODE_EXTRA_CA_CERTS": HOME + "/injector-ca.pem", "https_proxy": "http://vault:3128"}
CLAUDE = [session.claude_bin(HOME), "--dangerously-skip-permissions", "--remote-control", "x"]
PI = [session.pi_bin(HOME)]
ANSWERED = session.answered(None, SRC)
# Every login variable a person's shell may hold, unset in the agent's session.
UNSET = [w for var in human.NAMES for w in ("-u", var)]


def make(on="lin", state="ready", confs=CONFS):
    """A world whose server `on` holds the workspace x and both agents, and is where the commands are typed."""
    w = World(here=on, commands=[agent_toy], confs=confs)
    w.workspace("x", on=on, state=state)
    w.machines[on].files.update({session.claude_bin(HOME): "claude", session.pi_bin(HOME): "pi"})
    return w


def line(on, argv, env, tty=False):
    """The shell `wk enter` opens, running the agent under `env`."""
    return "[%s] %s" % (on, shlex.join(["fake-enter"] + ["-t"] * tty + ["x", "env"] + UNSET + ["WK_AGENT=%s" % ("pi" if argv[0] == PI[0] else "claude"), "WK_WORKSPACE=x"] + ["%s=%s" % kv for kv in sorted(env.items())] + argv))


class TestStart(unittest.TestCase):
    def test_claude_is_started_in_the_login_shell_on_the_terminal_through_the_injector_with_remote_control_named_for_the_workspace(self):
        w = make()
        r = w.wk("ai", "claude", "x", tty=True)
        self.assertEqual(r.calls, ["[lin] write /home/u/.claude.json", line("lin", CLAUDE, INJECTED, tty=True)])
        self.assertEqual((r.code, r.effects), (0, r.calls))
        self.assertEqual((w.machines["lin"].read("/home/u/.claude.json"), w.machines["lin"].modes["/home/u/.claude.json"]), (ANSWERED, "600"))
        self.assertEqual(r.err, "==> starting claude in x\n")

    def test_pi_gets_no_proxy_no_ca_and_no_claude_state(self):
        r = make().wk("ai", "pi", "x", tty=True)
        self.assertEqual(r.effects, [line("lin", PI, {}, tty=True)])
        self.assertNotIn("PROXY", "".join(r.calls).upper())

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

    def test_it_is_refused_on_a_workstation(self):
        r = World(commands=[agent_toy]).wk("ai", "claude", "x", tty=True)
        self.assertEqual((r.code, r.calls), (1, []))
        self.assertIn("error: wk ai runs on a Linux server or a Mac server (box, lin, mac), and this is desk", r.err)

    def test_answers_claude_already_holds_are_not_written_again(self):
        w = make()
        w.machines["lin"].files["/home/u/.claude.json"] = ANSWERED
        self.assertEqual(w.wk("ai", "claude", "x", tty=True).effects, [line("lin", CLAUDE, INJECTED, tty=True)])

    def test_a_dry_run_writes_nothing_and_starts_nothing(self):
        r = make().wk("--dry-run", "ai", "claude", "x", tty=True)
        self.assertEqual((r.code, r.effects, r.plan), (0, [], ["[lin] write /home/u/.claude.json", line("lin", CLAUDE, INJECTED, tty=True)]))


class TestNoCredentials(unittest.TestCase):
    """No server holds a person's credentials at rest, so an agent's session takes nothing away first: it is marked and
    inherits no login (DESIGN.md, Agent sessions)."""

    def test_typed_in_a_persons_shell_the_agent_inherits_no_login(self):
        logins = {var: "secret-%s" % var for var in human.NAMES}
        r = make().wk("ai", "pi", "x", tty=True, env=logins)
        self.assertEqual(r.effects, [line("lin", PI, {}, tty=True)])
        self.assertNotIn("secret-", " ".join(r.calls))

    def test_it_asks_the_controller_for_nothing_and_starts_when_the_controller_is_down(self):
        w = make()
        w.machines["vault"].down = True
        r = w.wk("ai", "pi", "x", tty=True)
        self.assertEqual((r.code, r.effects), (0, [line("lin", PI, {}, tty=True)]))
        self.assertNotIn("vault", " ".join(r.calls))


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
        for agent, path, needs in (("claude", session.claude_bin(HOME), ""), ("pi", session.pi_bin(HOME), "install node >= 22.19 and npm on lin, then: ")):
            w = make()
            del w.machines["lin"].files[path]
            self.refused(w, "%s is not installed on lin: there is no %s\n    %swk machine setup lin, typed on vault" % (agent, path, needs), "ai", agent, "x")

    def test_a_claude_json_that_is_not_claudes(self):
        for text in ("not json", "[]", '{"projects": {"%s": []}}' % SRC):
            w = make()
            w.machines["lin"].files["/home/u/.claude.json"] = text
            self.refused(w, "/home/u/.claude.json is not the JSON object Claude Code keeps there, so its start-up answers cannot be recorded\n"
                            "    remove it and start again")


OWN = HOME + "/claude-own-login"
OWN_ENV = {"CLAUDE_SECURESTORAGE_CONFIG_DIR": OWN, "DISABLE_AUTOUPDATER": "1"}
# A login of its own: the injector's variables are unset beside the logins, a person's shell's included.
OWN_UNSET = [w for var in human.NAMES + ("HTTPS_PROXY", "https_proxy", "NODE_EXTRA_CA_CERTS") for w in ("-u", var)]


def own_line(on, tail=(), tty=True):
    return "[%s] %s" % (on, shlex.join(["fake-enter"] + ["-t"] * tty + ["x", "env"] + OWN_UNSET + ["WK_AGENT=claude", "WK_WORKSPACE=x"]
                                      + ["%s=%s" % kv for kv in sorted(OWN_ENV.items())] + CLAUDE + list(tail)))


def rule(on="lin", where=OWN, remove="rm -rf " + OWN, shared=""):
    return ("--own-login: Claude logs in on %s itself, not through the injector, and its claude.ai login stays at rest in %s until it is "
            "removed, where no server holds a credential (DESIGN.md, Trust)%s\n"
            "    in the session: /login, then /remote-control if Claude says Remote Control needs a login\n"
            "    to remove it: %s, or `wk machine setup %s --stage credentials`, typed on vault\n"
            "    the way through without it: log in to Claude again for the injector, `wk key set claude-login` then "
            "`wk machine setup vault --stage controller`, typed on vault" % (on, where, shared, remove, on))


class TestOwnLogin(unittest.TestCase):
    """The way through when the injector's path is broken: Claude logs in on the server itself. Its login then rests
    there, so it is a barrier that --force alone crosses, said at start and again at exit."""

    def test_it_is_a_barrier_naming_where_the_login_would_rest_how_to_remove_it_and_the_way_through_without_it(self):
        r = make().wk("ai", "claude", "x", "--own-login", tty=True)
        self.assertEqual((r.code, r.calls), (1, []))
        self.assertEqual(r.err, "error: %s\n    --force crosses this\n" % rule())

    def test_forced_claude_starts_without_the_injector_keeping_its_login_in_a_directory_of_wks_and_says_so_at_start_and_exit(self):
        w = make()
        logins = dict({var: "secret-%s" % var for var in human.NAMES}, HTTPS_PROXY="http://vault:3128", NODE_EXTRA_CA_CERTS="/x.pem")
        r = w.wk("ai", "claude", "x", "--own-login", "--force", tty=True, env=logins)
        self.assertEqual((r.code, r.effects), (0, ["[lin] mkdir -p -m 700 " + OWN, "[lin] write /home/u/.claude.json", own_line("lin")]))
        self.assertNotIn("secret-", " ".join(r.calls))
        self.assertNotIn("vault:3128", r.calls[-1])
        self.assertEqual(r.err, "warning: forced past: %s\n==> starting claude in x with a login of its own\n"
                                "warning: this command was forced past: %s\n" % (rule(), rule()))

    def test_a_prompt_runs_without_a_terminal_too(self):
        r = make().wk("ai", "claude", "x", "--own-login", "--force", "--", "-p", "say OK")
        self.assertEqual((r.code, r.calls[-1]), (0, own_line("lin", ["-p", "say OK"], tty=False)))

    def test_on_a_mac_the_login_keychains_item_for_that_directory_is_named_and_removed_too(self):
        item = "Claude Code-credentials-" + hashlib.sha256(OWN.encode()).hexdigest()[:8]
        r = make("mac").wk("ai", "claude", "x", "--own-login", tty=True)
        self.assertEqual(r.err, "error: %s\n    --force crosses this\n" % rule(
            "mac", "%s or the login keychain's item `%s`" % (OWN, item), "rm -rf %s; security delete-generic-password -s '%s'" % (OWN, item)))

    def test_pi_has_no_claude_login(self):
        r = make().wk("ai", "pi", "x", "--own-login", "--force", tty=True)
        self.assertEqual((r.code, r.err, r.calls), (1, "error: --own-login is Claude's: pi has no claude.ai login\n", []))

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

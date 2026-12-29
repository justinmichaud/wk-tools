import os
import shlex
import unittest

from tests.world import World
from wk.core import seams
from wk.core.machine import Result
from wk.creds import human
from wk.workspace import driver
from wk.workspace.drivers import ENTER, HANGUP, PACKAGED
IMAGE = __import__("wk.webkit", fromlist=["PROJECT"]).PROJECT["sdk_image"]     # the pin, wherever it moves

SRC = "/home/u/wk/ws/x/src"
ASK = "[vault] POST /logins"
LOGINS = {"GITHUB_COM_TOKEN": "ghp_t", "GH_TOKEN": "ghp_t", human.BUGZILLA + "_USERNAME": "me@example.org"}


class TestEnter(unittest.TestCase):
    """A shell in the workspace."""

    def setUp(self):
        self.w = World(here="lin")
        self.w.workspace("x")

    def test_at_a_terminal_it_is_the_persons_shell_on_that_terminal(self):
        r = self.w.wk("enter", "x", tty=True)
        self.assertEqual((r.code, r.effects), (0, [ASK, "[lin] fake-enter -t x"]))

    def test_at_a_terminal_a_command_is_run_by_that_shell(self):
        r = self.w.wk("enter", "x", "--", "echo", "a b", tty=True)
        self.assertEqual(r.effects, [ASK, "[lin] fake-enter -t x echo 'a b'"])

    def test_at_a_terminal_with_its_output_piped_a_command_is_given_no_terminal_so_its_lines_end_as_it_wrote_them(self):
        """`$(wk enter x -- git remote)`: a terminal made for git would end each line with a carriage return."""
        r = self.w.wk("enter", "x", "--", "git", "remote", tty=True, piped=True)
        self.assertEqual((r.code, r.effects), (0, [ASK, "[lin] fake-enter x git remote"]))
        typed_far = self.w.wk("enter", "x", "--", "git", "remote", on="desk", tty=True, piped=True)
        self.assertEqual((typed_far.calls[2], typed_far.effects), ("[lin] wk enter x -- git remote", [ASK, "[lin] fake-enter x git remote"]))
        self.assertEqual(self.w.wk("enter", "x", tty=True, piped=True).code, 4)

    def test_the_interactive_shell_exits_0_once_it_opened_whatever_its_last_command_did(self):
        # The rc runs `wk enter` for Zed's terminal and reads a non-zero as a shell that could not open (2026-12-29:
        # `exit` after a command that failed left the person in the server's own shell).
        self.w.machines["lin"].on(("fake-enter",), Result(3))
        r = self.w.wk("enter", "x", tty=True)
        self.assertEqual((r.code, r.effects), (0, [ASK, "[lin] fake-enter -t x"]))

    def test_without_a_terminal_a_command_is_run_by_the_same_shell_and_its_exit_code_comes_back(self):
        self.w.machines["lin"].on(("fake-enter",), Result(3))
        r = self.w.wk("enter", "x", "--", "make", "-j", "4")
        self.assertEqual((r.code, r.effects), (3, [ASK, "[lin] fake-enter x make -j 4"]))

    def test_typed_on_a_workstation_it_is_typed_on_the_server_that_holds_the_workspace(self):
        r = self.w.wk("enter", "x", "--", "true", on="desk")
        self.assertEqual((r.code, r.effects), (0, [ASK, "[lin] fake-enter x true"]))
        self.assertEqual(r.calls[:3], ["[desk] tailscale ip -4 vault", "[vault] GET /ws", "[lin] wk enter x -- true"])

    def test_typed_on_a_workstation_for_a_workspace_no_server_holds_it_is_refused_naming_the_servers(self):
        r = World().wk("enter", "x", "--", "true")
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertEqual(r.err, 'error: no server holds a workspace named x: `wk ls` lists them, and `--on <server>` says where to make one (box, lin, mac)\n')

    def test_on_each_real_driver_with_and_without_a_terminal_it_is_the_one_wrapper_that_sources_the_delivered_environment(self):
        sdk = "/home/u/wk/cache/webkit-container-sdk-" + IMAGE.rsplit(":", 1)[1]
        upstream = ("env WKDEV_SDK={s} {s}/scripts/host-only/wkdev-enter --quiet --exec --name wk-x%s --additional-flags "
                    "'--workdir {src} --env WK_WORKSPACE=x' -- " + shlex.join(["sh", "-c", PACKAGED, "wk-packages"]).replace("{", "{{").replace("}", "}}").replace("%", "%%")
                    + " env SHELL=/bin/bash ")
        hung = "sh -c %s wk-x WK_SESSION=%d " % (shlex.quote(HANGUP), os.getpid())
        for on, before in (("lin", upstream), ("mac", "%.0senv WK_WORKSPACE=x ")):
            w = World(here=on, seams={"driver": driver})
            w.workspace("x", on=on)
            w.machines[on].on(("podman", "container", "exists"), Result(0))
            w.machines[on].on(("podman", "container", "inspect"), "/home/u\n")
            for tty in (False, True):
                start = before.format(s=sdk, src=SRC) % (" --no-tty" * (not tty))
                if on == "lin" and tty:
                    start = hung + start.replace("WK_WORKSPACE=x'", "WK_WORKSPACE=x --env WK_SESSION=%d'" % os.getpid())
                wrapper = "[%s] %ssh -c %s %s /home/u/wk/secrets/env.sh" % (on, start, shlex.quote(ENTER), SRC)
                self.assertEqual(w.wk("enter", "x", "--", "git", "push", tty=tty).effects, [ASK, wrapper + " -c 'git push'"])
            self.assertEqual(w.wk("enter", "x", tty=True).effects, [ASK, wrapper])

    def test_a_shell_without_a_terminal_is_refused_naming_the_command_form(self):
        r = self.w.wk("enter", "x")
        self.assertEqual((r.code, r.err, r.calls),
                         (4, "error: a shell needs a terminal and there is none: name a command, `wk enter x -- <command>`\n", []))

    def test_a_drivers_part_that_is_not_up_is_made_first(self):
        self.w.made.clear()
        r = self.w.wk("enter", "x", "--", "true")
        self.assertEqual((r.code, r.effects), (0, [ASK, "[lin] driver create x", "[lin] fake-enter x true"]))

    def test_a_name_the_server_does_not_hold_is_refused(self):
        r = self.w.wk("enter", "y", "--", "true")
        self.assertEqual((r.code, r.err), (1, "error: no workspace named y on lin: `wk ls` lists them, `wk new y` makes it\n"))

    def test_a_half_made_workspace_is_refused(self):
        self.w.workspace("h", state=seams.BROKEN)
        r = self.w.wk("enter", "h", "--", "true")
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertEqual(r.err, "error: workspace h on lin is not made (broken): wait for its `wk new`, or `wk new h` remakes a broken one\n")

    def test_a_dry_run_prints_the_command_and_runs_nothing(self):
        r = self.w.wk("--dry-run", "enter", "x", "--", "true")
        self.assertEqual((r.plan, r.effects), ([ASK, "[lin] fake-enter x true"], []))


class TestLogins(unittest.TestCase):
    """A person's logins, asked of the controller by every shell and held in its environment alone."""

    def setUp(self):
        self.w = World(here="lin")
        self.w.workspace("x")
        self.w.secrets.values.update({"github-token": "ghp_t", "bugzilla-user": "me@example.org"})

    def test_they_are_asked_for_given_to_the_shell_by_name_and_written_nowhere(self):
        before = dict(self.w.machines["lin"].files)
        r = self.w.wk("enter", "x", "--", "true")
        self.assertEqual(r.effects, [ASK, "[lin] fake-enter --env=%s x true" % " --env=".join(sorted(LOGINS))])
        self.assertEqual(self.w.machines["lin"].files, before)
        self.assertNotIn("ghp_t", " ".join(r.calls))
        self.assertIn("==> this session holds the logins (%s) in its memory alone" % ", ".join(sorted(LOGINS)), r.err)

    def test_in_the_container_the_controller_is_found_by_the_resolver_since_there_is_no_tailscale_there(self):
        # The person, 2026-12-29, in Zed's terminal in the container: `git push` refused, the shell given no login,
        # `wk enter` there said "the controller, alce, did not answer (`tailscale ip -4 alce` said wk: no tailscale
        # CLI on this machine)". The forwarded agent reaches the session; the host's resolver answers the name.
        from tests.world import PERSON_AGENT
        from wk.workspace.drivers import INSIDE
        self.w.machines["lin"].files[INSIDE] = ""
        r = self.w.wk("enter", "x", "--", "true", env={"SSH_AUTH_SOCK": PERSON_AGENT, "WK_WORKSPACE": "x", "WEBKIT_CONTAINER_SDK": "1"})
        self.assertEqual(r.code, 0)
        self.assertIn("==> this session holds the logins (%s) in its memory alone" % ", ".join(sorted(LOGINS)), r.err)
        self.assertIn("[lin] getent hosts vault", r.calls)
        self.assertFalse([c for c in r.calls if "tailscale" in c], r.calls)

    def test_every_shell_asks_again(self):
        self.w.wk("enter", "x", "--", "true")
        self.assertEqual(self.w.wk("enter", "x", "--", "true").effects[0], ASK)

    def test_a_running_agent_session_is_named_and_the_shell_still_opens(self):
        self.w.machines["lin"].on(("ps", "-A", "-o", "pid=,args="), "  1 /sbin/init\n 4241 podman exec wk-x env WK_AGENT=claude /home/u/wk/cache/agents/claude/2/claude\n"
                                                                     " 4242 /home/u/wk/cache/agents/claude/2/claude --remote-control x\n")
        r = self.w.wk("enter", "x", "--", "true")
        self.assertEqual(r.code, 0)
        self.assertIn("warning: an agent session runs on lin and can read this shell's credentials:\n"
                      "    4242 claude --remote-control x\n", r.err)
        self.assertEqual(r.effects[0], ASK)

    def test_a_controller_that_cannot_give_them_is_said_and_the_shell_opens_without(self):
        self.w.machines["vault"].down = True
        r = self.w.wk("enter", "x", "--", "true")
        self.assertEqual((r.code, r.effects), (0, ["[lin] fake-enter x true"]))
        self.assertIn("warning: the controller, vault, did not answer (the fake is down)\n"
                      "    so this shell holds no login of the person's", r.err)

    def test_an_agents_shell_is_given_none(self):
        r = self.w.wk("enter", "x", "--", "true", env={"WK_AGENT": "claude"})
        self.assertEqual((r.code, r.effects), (0, ["[lin] fake-enter x true"]))
        self.assertIn("==> this shell is in claude's session (WK_AGENT), so it is given no credentials", r.err)


class TestGitWebkitSetup(unittest.TestCase):
    """A checkout git-webkit has not set up yet is set up in the first person's shell, once."""

    def setUp(self):
        self.w = World(here="lin")
        self.w.workspace("x")
        self.lin = self.w.machines["lin"]
        self.lin.files["/home/u/wk/ws/x/src/.git/config"] = '[core]\n\tbare = false\n[remote "origin"]\n\turl = https://github.com/WebKit/WebKit.git\n'

    def test_a_workspace_of_another_repository_is_not_set_up_and_its_shell_is_given_the_logins_all_the_same(self):
        self.lin.files["/home/u/wk/ws/x/src/.git/config"] = '[remote "origin"]\n\turl = https://github.com/justinmichaud/jspi-tests.git\n'
        self.w.secrets.values.update({"github-user": "me", "github-token": "ghp_" + "a" * 36})
        r = self.w.wk("enter", "x", "--", "true")
        self.assertEqual((r.code, r.effects), (0, [ASK, "[lin] fake-enter --env=GH_TOKEN --env=GITHUB_COM_TOKEN --env=GITHUB_COM_USERNAME x true"]))
        self.assertNotIn("git-webkit", r.err)

    def test_it_runs_once_before_the_shell(self):
        r = self.w.wk("enter", "x", "--", "true")
        self.assertEqual(r.effects, [ASK, "[lin] fake-enter x sh -c 'PATH=/usr/bin:/bin:/usr/sbin:/sbin:\"$PATH\"; printf \"Yes\\n\" | "
                                     "Tools/Scripts/git-webkit setup --defaults --merge 1>&2'",
                                     "[lin] fake-enter x true"])
        self.assertIn("==> setting up git-webkit in x, once", r.err)

    def test_a_checkout_it_set_up_is_left(self):
        self.lin.files["/home/u/wk/ws/x/src/.git/config"] += "[webkitscmpy]\n\tpull-request = append\n\tsetup = true\n"
        self.assertEqual(self.w.wk("enter", "x", "--", "true").effects, [ASK, "[lin] fake-enter x true"])

    def test_an_agents_shell_does_not_run_it(self):
        self.assertEqual(self.w.wk("enter", "x", "--", "true", env={"WK_AGENT": "claude"}).effects, ["[lin] fake-enter x true"])

    def test_one_that_fails_is_said_and_the_shell_opens(self):
        self.lin.on(("fake-enter", "x", "sh", "-c"), Result(1))
        r = self.w.wk("enter", "x", "--", "true")
        self.assertEqual((r.code, r.effects[-1]), (0, "[lin] fake-enter x true"))
        self.assertIn("warning: git-webkit setup exited 1", r.err)


class TestOnlyAPersonsAgentGetsTheLogins(unittest.TestCase):
    """The person, 2026-12-21: an agent and its subprocesses are never one ordinary command from a login. The logins
    go to the session the person's own ssh agent reaches, which signs the controller's one-time challenge."""

    def setUp(self):
        self.w = World(here="lin")
        self.w.workspace("x")
        self.w.secrets.values.update({"github-token": "ghp_t"})

    def test_a_session_with_no_ssh_agent_asks_nothing_and_is_given_none_whatever_its_marks(self):
        """`env -u WK_AGENT wk enter x` in an agent's session: no WK_AGENT, and no agent of the person's either."""
        for env in ({}, {"WK_WORKSPACE": "x"}):
            r = self.w.wk("enter", "x", "--", "git", "push", env=env)
            self.assertEqual((r.code, r.effects, [c for c in r.calls if "/challenge" in c]), (0, ["[lin] fake-enter x git push"], []))
            self.assertIn("warning: this shell has no ssh agent of the person's, so it holds no login of theirs", r.err)

    def test_an_ssh_agent_without_the_git_hosts_key_signs_nothing_and_is_given_none(self):
        r = self.w.wk("enter", "x", "--", "true", env={"SSH_AUTH_SOCK": "/tmp/ssh-other/agent.9"})
        self.assertEqual((r.code, r.effects), (0, ["[lin] fake-enter x true"]))
        self.assertIn("does not hold the git hosts' key", r.err)

    def test_typed_on_the_workstation_its_agent_is_forwarded_for_enter_alone_on_a_connection_of_its_own(self):
        r = self.w.wk("enter", "x", "--", "true", on="desk")
        self.assertEqual((r.code, r.effects), (0, [ASK, "[lin] fake-enter --env=GH_TOKEN --env=GITHUB_COM_TOKEN x true"]))
        far = [c for c in self.w.machines["lin"].calls if c.argv[:1] == ("wk",)]
        self.assertEqual([c.agent for c in far], [True])
        self.w.wk("status", "x", on="desk")
        self.assertEqual([c.agent for c in self.w.machines["lin"].calls if c.argv[:1] == ("wk",)], [True, False])

    def test_an_agents_session_on_the_workstation_has_no_agent_to_forward_and_is_given_none(self):
        r = self.w.wk("enter", "x", "--", "true", on="desk", env={})
        self.assertEqual((r.code, r.effects), (0, ["[lin] fake-enter x true"]))
        self.assertEqual([c.agent for c in self.w.machines["lin"].calls if c.argv[:1] == ("wk",)], [False])

"""`wk key login`: Claude Code's own login on the controller, in a scratch directory removed whatever happens; the login
checked and stored as `wk key set` stores it, given to the injector by ansible/login.yml alone, and proven by one
request through the injector."""

import shlex
import unittest

from tests import ROOT
from tests.credsworld import Http, login, world
from tests.provision import controller
from wk.agent import session
from wk.core.machine import Result
from wk.creds import injector, net, rules
from wk.provision import ansible

HOME = "/home/u/wk"
SCRATCH = HOME + "/key-login"
CLAUDE = session.claude_bin(HOME)
LOGIN = (["env", "-u", "HTTPS_PROXY", "-u", "https_proxy", "-u", "NODE_EXTRA_CA_CERTS", "-u", "ANTHROPIC_API_KEY", "-u",
          "ANTHROPIC_AUTH_TOKEN", "-u", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR=" + SCRATCH,
          "CLAUDE_SECURESTORAGE_CONFIG_DIR=" + SCRATCH, "DISABLE_AUTOUPDATER=1", CLAUDE, "auth", "login", "--claudeai"])
PLAY = ["ansible-playbook", "-i", ROOT + "/ansible/inventory.py", "--limit", "vault", ROOT + "/ansible/login.yml"]
MODELS = ("GET", "https://api.anthropic.com/v1/models?limit=1")
NEW = login(access="access-new", refresh="refresh-new")


class TestKeyLogin(unittest.TestCase):
    def setUp(self):
        self.w = world()
        self.vault = self.w.machines["vault"]
        controller(self.vault)
        self.vault.files[CLAUDE] = "claude"
        self.vault.on(("env",), self.logs_in(NEW))

    def logs_in(self, text, rc=0):
        """Claude Code's login, as the fake runs it: it writes `text` where CLAUDE_SECURESTORAGE_CONFIG_DIR says."""
        def run(call):
            if "--claudeai" not in call.argv:
                return Result(0)    # the bounded scope's other command: the playbook
            self.seen = call
            if text is not None:
                self.vault.files[SCRATCH + "/.credentials.json"] = text
            return Result(rc)
        return run

    def login(self, answers=None, *flags, tty=True, env=None):
        # The store's probe asks Anthropic directly; the proof asks through the injector.
        self.http = Http({MODELS: [(200, {}), (200, {"data": []})]} if answers is None else answers)
        with self.http.patch():
            return self.w.wk(*flags, "key", "login", tty=tty, env=env)

    def scratch_left(self):
        return [p for p in self.vault.files if p.startswith(SCRATCH)]

    def test_it_logs_in_here_stores_delivers_and_proves_the_login_and_leaves_no_second_copy(self):
        r = self.login()
        self.assertEqual((r.code, r.out), (0, "claude-login: ok, Anthropic answered a request through the injector, which put the "
                                              "login on it\n"))
        self.assertEqual(r.effects, ["[vault] remove " + SCRATCH, "[vault] mkdir -m 700 " + SCRATCH, "[vault] " + shlex.join(LOGIN),
                                     "[vault] remove " + SCRATCH, "[store] secret put claude-login", "[vault] " + shlex.join(PLAY)])
        self.assertEqual((self.w.secrets.values, self.scratch_left()), ({"claude-login": NEW}, []))
        self.assertEqual(self.seen.tty, True)
        self.assertIn("==> stored claude-login: Anthropic accepts it; only the injector holds it\n", r.err)
        self.assertIn("==> Claude Code logs in: open the URL it prints, sign in with the account kept for the injector, and paste the "
                      "code back\n", r.err)

    def test_the_proof_is_the_placeholders_request_through_the_injector_trusting_its_ca_alone(self):
        self.login()
        (_, _, direct, _), (_, url, through, _) = self.http.asked
        self.assertEqual((direct, self.http.through[0]), (dict(rules.OAUTH_HEADERS, Authorization="Bearer access-new"), (None, None)))
        self.assertEqual((url, through, self.http.through[1]),
                         (MODELS[1], {"anthropic-version": "2023-06-01", "anthropic-beta": "oauth-2025-04-20",
                                      "Authorization": "Bearer " + injector.PLACEHOLDER},
                          ("http://vault:3128", HOME + "/injector/ca.pem")))

    def test_the_login_is_never_in_an_argv_or_the_output(self):
        r = self.login()
        seen = r.out + r.err + "\n".join(r.calls)
        for secret in ("access-new", "refresh-new"):
            self.assertNotIn(secret, seen)

    def test_without_a_terminal_it_needs_a_person_and_does_nothing(self):
        r = self.login({}, tty=False)
        self.assertEqual((r.code, r.effects), (4, []))
        self.assertEqual(r.err, "error: Claude Code's login prints a URL and asks for the code it leads to, and there is no terminal\n"
                                "    type `wk key login` on vault, in a terminal\n")

    def test_without_the_pinned_claude_code_it_names_the_controller_stage(self):
        del self.vault.files[CLAUDE]
        r = self.login({})
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertEqual(r.err, "error: Claude Code 2.1.308, which makes the login, is not installed on vault: there is no %s\n"
                                "    wk machine setup vault --stage controller\n" % CLAUDE)

    def test_a_scratch_directory_a_killed_run_left_is_removed_first(self):
        self.vault.files[SCRATCH + "/.credentials.json"] = login(access="old")
        self.vault.on(("env",), self.logs_in(None, rc=1))
        self.login({})
        self.assertEqual(self.scratch_left(), [])

    def test_a_login_that_fails_stores_nothing_and_leaves_no_scratch(self):
        self.vault.on(("env",), self.logs_in(None, rc=1))
        r = self.login({})
        self.assertEqual((r.code, self.w.secrets.values, self.scratch_left()), (1, {}, []))
        self.assertEqual(r.err.splitlines()[-2:], ["error: Claude Code's login ended with exit 1, and nothing is stored",
                                                   "    `wk key login` again, typed on vault"])

    def test_ctrl_c_during_the_login_stores_nothing_and_leaves_no_scratch(self):
        def interrupted(call):
            self.vault.files[SCRATCH + "/.claude.json"] = "{}"
            raise KeyboardInterrupt
        self.vault.on(("env",), interrupted)
        r = self.login({})
        self.assertEqual((r.code, self.w.secrets.values, self.scratch_left(), r.effects[-1]), (130, {}, [], "[vault] remove " + SCRATCH))

    def test_a_login_that_wrote_no_credentials_file_stores_nothing(self):
        self.vault.on(("env",), self.logs_in(None))
        r = self.login({})
        self.assertEqual((r.code, self.w.secrets.values, self.scratch_left()), (1, {}, []))
        self.assertIn("error: Claude Code's login wrote no %s/.credentials.json, and nothing is stored\n" % SCRATCH, r.err)

    def test_what_is_no_login_is_refused_by_the_rule_and_not_stored(self):
        self.vault.on(("env",), self.logs_in(injector.placeholder()))
        r = self.login({})
        self.assertEqual((r.code, self.w.secrets.values, self.scratch_left(), self.http.asked), (1, {}, [], []))
        self.assertIn(": it is a server's placeholder, not a login\n    nothing is stored\n", r.err)

    def test_a_login_anthropic_refuses_is_a_barrier_and_is_neither_stored_nor_delivered(self):
        r = self.login({MODELS: (401, {})})
        self.assertEqual((r.code, self.w.secrets.values, [e for e in r.effects if "ansible-playbook" in e]), (1, {}, []))
        self.assertIn("error: claude-login: Anthropic does not accept it (HTTP 401): the login was revoked, or another holder refreshed "
                      "it and spent this one; log in to Claude again: `wk key login`, typed on vault\n    nothing is stored\n", r.err)

    def test_a_delivery_that_fails_names_the_controller_stage(self):
        self.vault.on(("ansible-playbook", "-i"), Result(2))
        r = self.login()
        self.assertEqual((r.code, self.w.secrets.values), (1, {"claude-login": NEW}))
        self.assertIn("error: claude-login is stored, and its delivery to the injector failed (ansible-playbook exit 2)\n"
                      "    wk machine setup vault --stage controller\n", r.err)

    def test_a_request_through_the_injector_that_is_refused_fails_and_one_unanswered_needs_a_person(self):
        r = self.login({MODELS: [(200, {}), (401, b"the wk injector put no claude.ai login on this request: x\r\nmore\r\n")]})
        self.assertEqual(r.code, 1)
        self.assertIn("error: claude-login is stored and given to the injector, but a request through the injector was answered "
                      "HTTP 401: the wk injector put no claude.ai login on this request: x\n    `wk doctor` says what the injector "
                      "holds; journalctl --user -u wk-injector says what it did\n", r.err)
        r = self.login({MODELS: [(200, {}), net.NoAnswer("ConnectionRefusedError")]})
        self.assertEqual(r.code, 4)
        self.assertIn("but the injector at http://vault:3128 did not answer (ConnectionRefusedError)", r.err)

    def test_under_a_user_manager_the_login_runs_in_the_controllers_bounded_scope(self):
        self.vault.files["/run/user/1000/bus"], self.vault.files[ansible.SYSTEMD_RUN] = "", ""
        self.vault.on((ansible.SYSTEMD_RUN,), self.logs_in(NEW))
        r = self.login(env={"XDG_RUNTIME_DIR": "/run/user/1000"})
        self.assertEqual(r.code, 0)
        self.assertEqual(self.seen.argv[:5] + self.seen.argv[-len(LOGIN):],
                         (ansible.SYSTEMD_RUN, "--user", "--scope", "--quiet", "--collect") + tuple(LOGIN))

    def test_a_dry_run_says_each_step_and_changes_nothing(self):
        r = self.login({}, "--dry-run")
        self.assertEqual((r.code, r.effects, self.w.secrets.values), (0, [], {}))
        self.assertEqual(r.plan, ["[vault] remove " + SCRATCH, "[vault] mkdir -m 700 " + SCRATCH, "[vault] " + shlex.join(LOGIN),
                                  "[vault] remove " + SCRATCH, "[vault] store the login as claude-login, give it to the injector "
                                  "(ansible/login.yml), and ask Anthropic through the injector"])

    def test_it_runs_on_the_controller_only(self):
        self.w.machines["lin"].files[CLAUDE] = "claude"
        r = self.w.wk("key", "login", on="lin", tty=True)
        self.assertIn("error: wk key login runs on the controller (vault), and this is lin", r.err)

    def test_its_help_says_it_is_the_every_few_weeks_routine(self):
        self.assertIn("the every-few-weeks routine", self.w.wk("key", "login", "-h").out)


class TestTheLoginPlaybook(unittest.TestCase):
    def test_it_runs_the_controller_roles_delivery_alone_after_the_stores_names(self):
        with open(ROOT + "/ansible/login.yml") as f:
            text = f.read()
        self.assertIn("hosts: controller\n", text)
        self.assertEqual([line.strip() for line in text.splitlines() if line.strip().startswith(("name: credentials", "name: controller",
                                                                                                  "tasks_from:"))],
                         ["name: credentials", "tasks_from: names", "name: controller", "tasks_from: login"])

    def test_the_controller_role_installs_the_agents_roles_pinned_claude_code(self):
        with open(ROOT + "/ansible/roles/controller/tasks/main.yml") as f:
            self.assertIn("    name: agents\n    tasks_from: claude\n", f.read())
        with open(ROOT + "/ansible/roles/agents/tasks/main.yml") as f:
            self.assertIn("ansible.builtin.import_tasks: claude.yml", f.read())

    def test_the_injectors_unit_names_the_controller_it_tells_a_person_to_type_on(self):
        with open(ROOT + "/ansible/roles/controller/templates/wk-injector.service.j2") as f:
            self.assertIn("{{ wk_injector_dir }} {{ wk_injector_port }} {{ inventory_hostname }}\n", f.read())


if __name__ == "__main__":
    unittest.main()


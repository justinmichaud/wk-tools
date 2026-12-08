"""The credentials lane in `wk doctor`, and what it gives an agent session."""

import unittest

from tests.credsworld import Http, injector_says, login
from tests.world import CONFS, World
from tests.ws import inv
from wk import creds
from wk.core.hooks import MISSING, OK, UNKNOWN, DoctorRow
from wk.creds import hooks, injector, net
from wk.core.machine import Result

HOME = "/home/u/wk"
INJECTOR = ("GET", "http://vault:3128/")
FIX = "wk machine setup vault --stage controller"
STORE_FIX = "mkdir -m 700 %s/secrets, then `wk key set <name>` for each" % HOME
HELD = injector_says()
RELOGIN = "log in to Claude again: `wk key login`, typed on vault"
DELIVERED = {HOME + "/claude-login/.credentials.json": "-rw-------", HOME + "/injector-ca.pem": "-rw-r--r--",
             HOME + "/claude-env.sh": "-rw-r--r--", HOME + "/secrets": "drwx------", HOME + "/secrets/env.sh": "-rw-r--r--"}
MODELS = "/home/u/.pi/agent/models.json"


class TestDoctor(unittest.TestCase):
    def setUp(self):
        self.w = World()
        self.inv = inv(self.w)

    def rows(self, name, modes, answers=None):
        self.w.machines[name].on(("ls", "-ld"), lambda c: "".join("%s 1 u u 9 Nov 22 16:07 %s\n" % (modes[p], p) for p in c.argv[2:] if p in modes))
        with Http(answers or {}).patch():
            return hooks.doctor(self.inv, self.w.confs[name], None)

    def test_a_workstation_asks_each_git_host_whether_it_accepts_a_key_in_its_ssh_agent_the_one_wk_forwards(self):
        """The person, 2026-12-08: one key, kept on the workstation and forwarded by wk's line, never made on each machine."""
        desk, said = self.w.machines["desk"], {}
        desk.on(("ssh",), lambda c: said.get(c.argv[-1], Result(255, "", "ssh: connect to host: Network is unreachable\n")))
        said["git@github.com"] = Result(1, "", "Hi me! You've successfully authenticated, but GitHub does not provide shell access.\n")
        said["git@gitlab.igalia.com"] = Result(255, "", "git@gitlab.igalia.com: Permission denied (publickey).\n")
        rows = hooks.doctor(self.inv, self.w.confs["desk"], None)
        self.assertEqual([(r.name, r.status) for r in rows], [("ssh key: GitHub", OK), ("ssh key: Igalia GitLab", MISSING)])
        self.assertEqual(rows[0].detail, "GitHub accepts a key in the ssh agent, which wk forwards to a server for a person's clone, fetch and push")
        self.assertEqual((rows[1].detail, rows[1].remedy), ("Igalia GitLab accepts no key the ssh agent holds (`ssh-add -L`)",
                                                            "register a key the agent holds (`ssh-add -L` prints them): https://gitlab.igalia.com/-/user_settings/ssh_keys registers one"))
        asked = [list(c.argv) for c in desk.calls if c.argv[0] == "ssh"]
        self.assertEqual(asked[0][-2:], ["-T", "git@github.com"])
        self.assertEqual(asked[0][1:5], ["-o", "BatchMode=yes", "-o", "ConnectTimeout=10"])
        self.assertIn("KnownHostsCommand=", asked[0][6])
        self.assertEqual(asked[1][-4:], ["-p", "4429", "-T", "git@gitlab.igalia.com"], "GitLab's ssh is on its own port")
        del said["git@github.com"]
        rows = hooks.doctor(self.inv, self.w.confs["desk"], None)
        self.assertEqual((rows[0].status, rows[0].detail), (UNKNOWN, "GitHub did not answer `ssh -T git@github.com`: ssh: connect to host: Network is unreachable"))
        said["git@gitlab.igalia.com"] = Result(255, "", "Host key verification failed.\n")
        rows = hooks.doctor(self.inv, self.w.confs["desk"], None)
        self.assertEqual((rows[1].status, rows[1].detail, rows[1].remedy), (UNKNOWN, "Igalia GitLab's host key is not in this machine's known_hosts",
                                                                            "accept it once, from here: `ssh -p 4429 -T git@gitlab.igalia.com`"))

    def test_a_server_with_everything_delivered_and_no_login_at_rest_is_two_ok_rows(self):
        for name in ("lin", "mac"):
            fix = "wk machine setup %s --stage credentials, typed on vault" % name
            self.assertEqual(self.rows(name, DELIVERED), [DoctorRow("credentials", OK, "", fix), DoctorRow("claude login", OK, "", fix)])

    def test_pis_models_are_part_of_what_is_delivered_only_when_the_controllers_conf_names_their_endpoint(self):
        fix = "wk machine setup lin --stage credentials, typed on vault"
        self.assertEqual(self.rows("lin", DELIVERED)[0], DoctorRow("credentials", OK, "", fix))
        self.w = World(confs=dict(CONFS, vault="kind=controller\nlitellm_url=https://llm.example/v1"))
        self.inv = inv(self.w)
        self.assertEqual(self.rows("lin", DELIVERED)[0], DoctorRow("credentials", MISSING, "absent or wrongly moded: " + MODELS, fix))
        self.assertEqual(self.rows("lin", dict(DELIVERED, **{MODELS: "-rw-r--r--"}))[0].status, MISSING)
        self.assertEqual(self.rows("lin", dict(DELIVERED, **{MODELS: "-rw-------"}))[0], DoctorRow("credentials", OK, "", fix))

    def test_what_is_absent_or_moded_otherwise_is_named_and_the_credentials_role_is_the_remedy(self):
        modes = dict(DELIVERED, **{HOME + "/injector-ca.pem": "-rw-------"})
        del modes[HOME + "/secrets/env.sh"]
        self.assertEqual(self.rows("lin", modes)[0], DoctorRow("credentials", MISSING, "absent or wrongly moded: %s/injector-ca.pem, %s/secrets/env.sh"
                                                               % (HOME, HOME), "wk machine setup lin --stage credentials, typed on vault"))

    def test_the_controller_answers_for_its_secrets_directory_and_the_injector_and_is_delivered_nothing(self):
        self.assertEqual(self.rows("vault", {HOME + "/secrets": "drwx------"}, {INJECTOR: HELD}),
                         [DoctorRow("secrets", OK, "", STORE_FIX), DoctorRow("injector", OK, "it holds the claude.ai login", FIX)])

    def test_a_secrets_directory_that_is_absent_or_open_to_others_is_missing(self):
        for modes in ({}, {HOME + "/secrets": "drwxr-xr-x"}):
            self.assertEqual(self.rows("vault", modes, {INJECTOR: HELD})[0],
                             DoctorRow("secrets", MISSING, "%s/secrets is absent or not mode 0700" % HOME, STORE_FIX))

    def test_an_injector_without_a_login_or_something_else_at_its_port_is_missing(self):
        none, failed = ("this machine holds no claude.ai login: `wk key login`, typed on vault",
                        "could not refresh the claude.ai login at x (down); it is tried again")
        for answer, detail, fix in ((injector_says(none), none, RELOGIN), (injector_says(failed), failed, FIX),
                                    ((200, b"<html>nginx</html>"), "something else answers there", FIX),
                                    ((200, b""), "something else answers there", FIX)):
            self.assertEqual(self.rows("vault", {}, {INJECTOR: answer})[1], DoctorRow("injector", MISSING, detail, fix))

    def test_the_days_left_to_the_logins_refresh_token_are_shown_and_a_few_days_before_it_ends_it_is_missing(self):
        held = injector_says("login held; its refresh token ends in 20 day(s), on 2026-12-20")
        self.assertEqual(self.rows("vault", {}, {INJECTOR: held})[1],
                         DoctorRow("injector", OK, "it holds the claude.ai login; its refresh token ends in 20 day(s), on 2026-12-20", FIX))
        due = ("the claude.ai login here ends within 2 day(s), on 2026-12-02, with its refresh token; before then, log in to Claude "
               "again: `wk key login`, typed on vault")
        self.assertEqual(self.rows("vault", {}, {INJECTOR: injector_says(due)})[1],
                         DoctorRow("injector", MISSING, due, RELOGIN))

    def test_an_injector_that_does_not_answer_is_unknown_never_missing(self):
        row = self.rows("vault", {}, {INJECTOR: net.NoAnswer("timed out")})[1]
        self.assertEqual((row.status, row.detail), (UNKNOWN, "http://vault:3128/ did not answer (timed out)"))

    def test_the_controller_asks_its_injector_at_its_tailnet_address_since_its_own_name_is_loopbacks_there(self):
        self.w.machines["vault"].on(("tailscale", "ip", "-4", "vault"), "100.76.0.1\nfd7a::1\n")
        self.assertEqual(self.rows("vault", {}, {("GET", "http://100.76.0.1:3128/"): HELD})[1],
                         DoctorRow("injector", OK, "it holds the claude.ai login", FIX))

    def test_a_controller_the_tailnet_gives_no_address_has_an_unknown_injector(self):
        self.w.machines["vault"].on(("tailscale", "ip", "-4", "vault"), Result(1, "", "not running\n"))
        self.assertEqual(self.rows("vault", {})[1], DoctorRow("injector", UNKNOWN, "`tailscale ip -4 vault` said not running", FIX))

    def test_a_workspace_has_no_row_of_its_own(self):
        self.assertEqual(hooks.doctor(self.inv, self.w.confs["lin"], self.w.workspace("x")), [])


class TestALoginAtRest(unittest.TestCase):
    """No server holds a claude.ai login (DESIGN.md, Trust): one Claude's /login wrote is named with the setup that
    removes it."""

    def setUp(self):
        self.w = World()
        self.inv = inv(self.w)

    def row(self, name):
        return hooks.at_rest(self.inv, self.w.confs[name], self.w.machines[name], HOME)

    def found(self, name, said):
        self.assertEqual(self.row(name), DoctorRow("claude login", MISSING, "a claude.ai login at rest, which no server holds: " + said,
                                                   "wk machine setup %s --stage credentials, typed on vault" % name))

    def test_none_is_ok_and_the_placeholder_is_none(self):
        self.w.machines["lin"].files[HOME + "/claude-login/.credentials.json"] = injector.placeholder()
        self.assertEqual(self.row("lin").status, OK)

    def test_claudes_default_one_and_one_over_the_placeholder_are_named(self):
        self.w.machines["lin"].files.update({"/home/u/.claude/.credentials.json": login(), HOME + "/claude-login/.credentials.json": login()})
        self.found("lin", "/home/u/.claude/.credentials.json; %s/claude-login/.credentials.json, in place of the placeholder" % HOME)


class TestWhatASessionTakes(unittest.TestCase):
    def test_the_session_is_pointed_at_the_injector(self):
        w = World()
        self.assertEqual(creds.agent_env(inv(w, "lin")), {
            "HTTPS_PROXY": "http://vault:3128", "https_proxy": "http://vault:3128", "NODE_EXTRA_CA_CERTS": HOME + "/injector-ca.pem",
            "CLAUDE_SECURESTORAGE_CONFIG_DIR": HOME + "/claude-login", "CLAUDE_ENV_FILE": HOME + "/claude-env.sh"})

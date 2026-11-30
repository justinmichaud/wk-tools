"""The credentials lane in `wk doctor`, and what it gives an agent session."""

import hashlib
import unittest

from tests.credsworld import Http, login
from tests.world import World
from tests.ws import inv
from wk import creds
from wk.core.hooks import MISSING, OK, UNKNOWN, DoctorRow
from wk.creds import agent, hooks, injector, net
from wk.core.machine import Result

HOME = "/home/u/wk"
INJECTOR = ("GET", "http://vault:3128/")
FIX = "wk machine setup vault --stage controller"
STORE_FIX = "mkdir -m 700 %s/secrets, then `wk key set <name>` for each" % HOME
HELD = (200, b"wk injector\nlogin held\n")
RELOGIN = ("log in to Claude again: `wk key login`, typed on vault; meanwhile `wk ai claude <ws> --own-login --force` on a "
           "server, a login at rest there until its next setup removes it")
DELIVERED = {HOME + "/claude-login/.credentials.json": "-rw-------", HOME + "/injector-ca.pem": "-rw-r--r--",
             HOME + "/secrets": "drwx------", HOME + "/secrets/env.sh": "-rw-------", "/home/u/.pi/agent/models.json": "-rw-------"}


class TestDoctor(unittest.TestCase):
    def setUp(self):
        self.w = World()
        self.inv = inv(self.w)

    def rows(self, name, modes, answers=None):
        self.w.machines[name].on(("ls", "-ld"), lambda c: "".join("%s 1 u u 9 Nov 22 16:07 %s\n" % (modes[p], p) for p in c.argv[2:] if p in modes))
        with Http(answers or {}).patch():
            return hooks.doctor(self.inv, self.w.confs[name], None)

    def test_a_server_with_everything_delivered_and_no_login_at_rest_is_two_ok_rows(self):
        for name in ("lin", "mac"):
            fix = "wk machine setup %s --stage credentials, typed on vault" % name
            self.assertEqual(self.rows(name, DELIVERED), [DoctorRow("credentials", OK, "", fix), DoctorRow("claude login", OK, "", fix)])

    def test_what_an_older_wk_left_for_the_push_keys_is_named_and_the_credentials_role_removes_it(self):
        self.w.machines["lin"].files.update({HOME + "/secrets/deploy/o--r": "key", HOME + "/secrets/credentials.sh": "export GH_TOKEN=t\n"})
        self.assertEqual(self.rows("lin", DELIVERED)[0], DoctorRow("credentials", MISSING, "left by an older wk: %s/secrets/deploy, "
                                                                   "%s/secrets/credentials.sh" % (HOME, HOME),
                                                                   "wk machine setup lin --stage credentials, typed on vault"))

    def test_what_is_absent_or_moded_otherwise_is_named_and_the_credentials_role_is_the_remedy(self):
        modes = dict(DELIVERED, **{HOME + "/secrets": "drwxr-xr-x"})
        del modes[HOME + "/secrets/env.sh"]
        self.assertEqual(self.rows("lin", modes)[0], DoctorRow("credentials", MISSING, "absent or wrongly moded: %s/secrets, %s/secrets/env.sh"
                                                               % (HOME, HOME), "wk machine setup lin --stage credentials, typed on vault"))

    def test_the_controller_answers_for_its_secrets_directory_and_the_injector_and_is_delivered_nothing(self):
        self.assertEqual(self.rows("vault", {HOME + "/secrets": "drwx------"}, {INJECTOR: HELD}),
                         [DoctorRow("secrets", OK, "", STORE_FIX), DoctorRow("injector", OK, "it holds the claude.ai login", FIX)])

    def test_a_secrets_directory_that_is_absent_or_open_to_others_is_missing(self):
        for modes in ({}, {HOME + "/secrets": "drwxr-xr-x"}):
            self.assertEqual(self.rows("vault", modes, {INJECTOR: HELD})[0],
                             DoctorRow("secrets", MISSING, "%s/secrets is absent or not mode 0700" % HOME, STORE_FIX))

    def test_an_injector_without_a_login_or_something_else_at_its_port_is_missing(self):
        for body, detail, fix in ((b"wk injector: a forward proxy\nthis machine holds no claude.ai login: `wk key login`, typed on vault\n",
                                   "this machine holds no claude.ai login: `wk key login`, typed on vault", RELOGIN),
                                  (b"wk injector\ncould not refresh the claude.ai login at x (down); it is tried again\n",
                                   "could not refresh the claude.ai login at x (down); it is tried again", FIX),
                                  (b"<html>nginx</html>", "something else answers there", FIX), (b"", "something else answers there", FIX)):
            self.assertEqual(self.rows("vault", {}, {INJECTOR: (200, body)})[1], DoctorRow("injector", MISSING, detail, fix))

    def test_the_days_left_to_the_logins_refresh_token_are_shown_and_a_few_days_before_it_ends_it_is_missing(self):
        held = b"wk injector: a forward proxy\nlogin held; its refresh token ends in 20 day(s), on 2026-12-20\n"
        self.assertEqual(self.rows("vault", {}, {INJECTOR: (200, held)})[1],
                         DoctorRow("injector", OK, "it holds the claude.ai login; its refresh token ends in 20 day(s), on 2026-12-20", FIX))
        due = ("the claude.ai login here ends within 2 day(s), on 2026-12-02, with its refresh token; before then, log in to Claude "
               "again: `wk key login`, typed on vault")
        self.assertEqual(self.rows("vault", {}, {INJECTOR: (200, b"wk injector\n" + due.encode() + b"\n")})[1],
                         DoctorRow("injector", MISSING, due, RELOGIN))

    def test_the_injectors_remedy_for_its_login_is_wk_key_login_on_the_controller_and_the_way_through_meanwhile(self):
        self.assertEqual(RELOGIN, "log in to Claude again: `wk key login`, typed on vault; meanwhile `wk ai claude <ws> --own-login "
                                  "--force` on a server, a login at rest there until its next setup removes it")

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
    """No server holds a claude.ai login (DESIGN.md, Trust): `wk ai claude --own-login`'s, or one Claude's /login wrote,
    is named with the setup that removes it."""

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

    def test_an_own_login_claudes_default_one_and_one_over_the_placeholder_are_named(self):
        self.w.machines["lin"].files.update({HOME + "/claude-own-login/.credentials.json": login(), "/home/u/.claude/.credentials.json": login(),
                                             HOME + "/claude-login/.credentials.json": login()})
        self.found("lin", "%s/claude-own-login/.credentials.json; /home/u/.claude/.credentials.json; "
                          "%s/claude-login/.credentials.json, in place of the placeholder" % (HOME, HOME))

    def test_on_a_mac_the_login_keychains_items_of_wks_two_directories_are_asked_for_and_named(self):
        own, placeholder = agent.keychain_item(HOME + "/claude-own-login"), agent.keychain_item(HOME + "/claude-login")
        self.w.machines["mac"].on(("security", "find-generic-password", "-s", own), "")
        self.found("mac", "the login keychain's item `%s`" % own)
        self.assertIn(("security", "find-generic-password", "-s", placeholder), [c.argv for c in self.w.machines["mac"].calls])

    def test_a_keychain_that_cannot_be_asked_is_unknown(self):
        self.w.machines["mac"].on(("security", "find-generic-password"), Result(36))
        row = self.row("mac")
        self.assertEqual((row.status, row.detail.count("exited 36")), (UNKNOWN, 2))

    def test_the_keychain_item_is_claudes_name_for_the_directory(self):
        self.assertEqual(agent.keychain_item("/a/dir"), "Claude Code-credentials-" + hashlib.sha256(b"/a/dir").hexdigest()[:8])


class TestWhatASessionTakes(unittest.TestCase):
    def test_the_session_is_pointed_at_the_injector(self):
        w = World()
        self.assertEqual(creds.agent_env(inv(w, "lin")), {
            "HTTPS_PROXY": "http://vault:3128", "https_proxy": "http://vault:3128", "NODE_EXTRA_CA_CERTS": HOME + "/injector-ca.pem",
            "CLAUDE_SECURESTORAGE_CONFIG_DIR": HOME + "/claude-login"})

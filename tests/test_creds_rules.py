import json
import mmap
import os
import pwd
import unittest

from tests.credsworld import TOKEN, URL, Http, login
from tests.world import World
from wk.provision import kcpassword
from wk.agent import session
from wk.core.errors import Refused
from wk.core.machine import Result
from wk.creds import injector, net, rules
from wk.creds.rules import BAD, OK, UNKNOWN

GH = "https://api.github.com"
USER = ("GET", GH + "/user")
PULLS = ("POST", GH + "/repos/WebKit/WebKit/pulls")
BZ = ("GET", "https://bugs.webkit.org/rest/user/me%40example.test?login=me%40example.test&password=k%2B1")
MODELS = ("GET", URL + "/models")
ANTHROPIC = ("GET", "https://api.anthropic.com/v1/models?limit=1")
DOWN = net.NoAnswer("URLError: down")


class Rules(unittest.TestCase):
    def probe(self, name, value, answers, store=None, now=1000.0, litellm=URL, injector=None, world=None):
        self.http = Http(answers)
        inv = world.inv("vault") if world else None
        with self.http.patch():
            return rules.find(name).probe(value, rules.Context((store or {}).get, now, litellm, "vault", injector=injector,
                                                               fleet=inv.fleet if inv else None, machine=inv.machine if inv else None))

    def verdict(self, *args, **kwargs):
        return self.probe(*args, **kwargs)[0]

    def checks(self, name, good, bad):
        check = rules.find(name).check
        self.assertEqual([check(v) for v in good], [None] * len(good))
        for value in bad:
            self.assertIsInstance(check(value), str, value)


class TestFind(Rules):
    def test_every_rule_says_what_it_is_for(self):
        self.assertEqual([r.name for r in rules.every()], ["github-user", "github-token", "igalia-gitlab-token", "bugzilla-user", "bugzilla-password", "litellm-key",
                                                         "claude-login", "tailnet-auth-key", "tailnet-api-key", "wifi-ssid", "wifi-psk", "sudo-password", "ssh-key"])
        self.assertTrue(all(r.what for r in rules.every()))

    def test_an_unknown_name_is_refused_naming_the_names(self):
        for name in ("bogus", "deploy-key/o/r", "rotate-key"):
            with self.assertRaisesRegex(Refused, "no credential is named %s: the names are github-user, .*, ssh-key, "
                                                 r"bmc/<machine>/user\|password and mac/<machine>/password" % name):
                rules.find(name)

    def test_the_named_credentials_in_the_store_are_those_of_a_machine(self):
        self.assertEqual(rules.named(["github-token", "deploy-key/o/r", "bmc/lin/user", "bmc/lin/pin", "bmc/Lin/user", "mac/mac/password",
                                      "mac/mac/user"]), ["bmc/lin/user", "mac/mac/password"])


class TestGithub(Rules):
    def test_a_user_is_one_word_and_github_knows_it_or_not(self):
        self.checks("github-user", ["some-one"], ["two words", ""])
        url = ("GET", GH + "/users/some-one")
        self.assertEqual([self.verdict("github-user", "some-one", {url: a}) for a in ((200, {}), (404, {}), (500, {}), DOWN)],
                         [OK, BAD, UNKNOWN, UNKNOWN])

    def test_a_token_is_a_classic_one(self):
        self.checks("github-token", [TOKEN], ["gho_abc", "ghp_a b", ""])
        self.assertIn("fine-grained", rules.find("github-token").check("github_pat_abc"))

    def test_an_authorised_token_answers_422_to_an_empty_pull_request(self):
        got = self.probe("github-token", TOKEN, {USER: (200, {"login": "me"}), PULLS: (422, {})})
        self.assertEqual(got, (OK, "as me, and it can open a pull request on WebKit/WebKit"))
        self.assertEqual(self.http.asked, [("GET", GH + "/user", {"Authorization": "Bearer " + TOKEN}, None),
                                           ("POST", GH + "/repos/WebKit/WebKit/pulls", {"Authorization": "Bearer " + TOKEN}, b"{}")])

    def test_a_token_github_refuses_is_bad(self):
        self.assertEqual(self.verdict("github-token", TOKEN, {USER: (401, {})}), BAD)

    def test_a_token_refused_a_pull_request_is_bad(self):
        self.assertEqual(self.probe("github-token", TOKEN, {USER: (200, {"login": "me"}), PULLS: (403, {})}),
                         (BAD, "WebKit/WebKit refuses this token a pull request (HTTP 403): a classic token needs the public_repo scope"))

    def test_a_token_of_another_account_than_github_user_is_bad(self):
        got = self.probe("github-token", TOKEN, {USER: (200, {"login": "other"})}, {"github-user": "me"})
        self.assertEqual(got, (BAD, "it is other's token, and github-user is me"))

    def test_github_not_answering_either_question_is_unknown(self):
        self.assertEqual(self.probe("github-token", TOKEN, {USER: DOWN}), (UNKNOWN, "GET /user did not answer (URLError: down)"))
        self.assertEqual(self.probe("github-token", TOKEN, {USER: (200, {"login": "me"}), PULLS: (500, b"<html>")}, {"github-user": "me"}),
                         (UNKNOWN, "POST /repos/WebKit/WebKit/pulls answered HTTP 500"))


class TestIgaliaGitlab(Rules):
    SELF = ("GET", "https://gitlab.igalia.com/api/v4/personal_access_tokens/self")
    GLPAT = "glpat-" + "a1B2_c3D4-e5F6g7H8i9"

    def said(self, status, doc):
        return self.probe("igalia-gitlab-token", self.GLPAT, {self.SELF: (status, doc)})

    def test_a_token_is_one_word_of_twenty_characters_or_more_whatever_its_prefix(self):
        self.checks("igalia-gitlab-token", [self.GLPAT, "glpat-AbCdEf0123456789_-AbCdEf01.01.1a2b3c4d5", "a" * 20],
                    ["", "glpat-short", "glpat-with a space in it 0000", self.GLPAT + "\nsecond"])

    def test_it_is_asked_about_itself_in_gitlabs_own_header_and_ok_with_both_repository_scopes_or_api(self):
        self.assertEqual(self.said(200, {"active": True, "revoked": False, "scopes": ["read_repository", "write_repository"], "expires_at": "2027-06-01"}),
                         (OK, "gitlab.igalia.com accepts it, with read_repository, write_repository, until 2027-06-01"))
        self.assertEqual(self.http.asked[0][2], {"PRIVATE-TOKEN": self.GLPAT})
        self.assertEqual(self.said(200, {"active": True, "scopes": ["api"], "expires_at": None}), (OK, "gitlab.igalia.com accepts it, with api, with no end"))

    def test_one_that_cannot_push_or_is_revoked_or_refused_is_bad_and_an_instance_that_does_not_say_is_unknown(self):
        self.assertEqual(self.said(200, {"active": True, "scopes": ["read_repository"]}),
                         (BAD, "the token lacks the scope write_repository: a clone needs read_repository and a push write_repository"))
        self.assertEqual(self.said(200, {"active": False, "revoked": True, "scopes": ["api"]})[0], BAD)
        self.assertEqual(self.said(401, {"message": "401 Unauthorized"}), (BAD, "gitlab.igalia.com does not accept this token (HTTP 401): revoked, expired or mistyped"))
        self.assertEqual(self.said(403, {"error": "insufficient_scope"}), (UNKNOWN, "GET /personal_access_tokens/self answered HTTP 403"))
        self.assertEqual(self.probe("igalia-gitlab-token", self.GLPAT, {self.SELF: DOWN})[0], UNKNOWN)


class TestBugzilla(Rules):
    STORE = {"bugzilla-user": "me@example.test", "bugzilla-password": "k+1"}

    def test_the_login_is_an_email_and_the_key_one_word(self):
        self.checks("bugzilla-user", ["me@example.test"], ["me", "a b@c", ""])
        self.checks("bugzilla-password", ["k+1"], ["two words", ""])

    def test_both_halves_are_checked_with_git_webkits_own_request(self):
        for name in ("bugzilla-user", "bugzilla-password"):
            verdicts = [self.verdict(name, self.STORE[name], {BZ: a}, self.STORE) for a in ((200, {}), (401, {}), (500, {}), DOWN)]
            self.assertEqual(verdicts, [OK, BAD, UNKNOWN, UNKNOWN])

    def test_one_half_alone_is_unknown_and_names_the_other(self):
        self.assertEqual(self.probe("bugzilla-password", "k+1", {}), (UNKNOWN, "it is checked with its other half: `wk key set bugzilla-user`"))
        self.assertEqual(self.probe("bugzilla-user", "me@example.test", {}), (UNKNOWN, "it is checked with its other half: `wk key set bugzilla-password`"))


class TestLitellm(Rules):
    def test_the_key_is_one_word_and_not_an_anthropic_key(self):
        self.checks("litellm-key", ["sk-abc_1"], ["sk-ant-api-1", "a b", "a$b", ""])

    def test_the_endpoint_accepts_refuses_or_does_not_answer(self):
        self.assertEqual(self.probe("litellm-key", "sk-1", {MODELS: (200, {"data": [{"id": "a"}, {"id": "b"}]})}),
                         (OK, URL + " accepts it and serves it 2 model(s)"))
        self.assertEqual(self.http.asked[0][2], {"Authorization": "Bearer sk-1"})
        self.assertEqual([self.verdict("litellm-key", "sk-1", {MODELS: a}) for a in ((401, {}), (502, {}), DOWN)], [BAD, UNKNOWN, UNKNOWN])

    def test_without_an_endpoint_in_the_conf_it_is_unknown(self):
        self.assertEqual(self.probe("litellm-key", "sk-1", {}, litellm=None),
                         (UNKNOWN, "no endpoint to ask: set litellm_url= in the controller's machines/<name>.conf"))


class TestClaudeLogin(Rules):
    def test_it_is_a_login_document_and_not_the_placeholder(self):
        self.checks("claude-login", [login()], ["sk-ant-oat-1", "{}", injector.placeholder()])

    def test_anthropic_accepts_refuses_or_does_not_answer_a_live_access_token(self):
        self.assertEqual([self.verdict("claude-login", login(), {ANTHROPIC: a}) for a in ((200, {}), (401, {}), (529, {}), DOWN)],
                         [OK, BAD, UNKNOWN, UNKNOWN])
        self.assertEqual(self.http.asked[0][2], {"anthropic-version": "2023-06-01", "anthropic-beta": "oauth-2025-04-20",
                                                 "Authorization": "Bearer access-one"})

    def test_an_expired_stored_copy_is_unknown_and_asks_nobody_where_no_injector_is_named(self):
        got = self.probe("claude-login", login(expires_ms=999000), {}, now=1000.0)
        self.assertEqual((got[0], self.http.asked), (UNKNOWN, []))
        self.assertIn("the injector holds the refreshed one", got[1])

    def test_an_expired_stored_copy_asks_the_injector_which_holds_the_refreshed_login_or_says_why_not(self):
        # The person, 2026-12-29: `wk key check` had unknowns; the stored copy ages as the injector refreshes the login.
        inj = ("GET", "http://127.0.0.1:3128/")
        held = (200, b"wk injector\nlogin held; its refresh token ends 2027-01-10")
        got = self.probe("claude-login", login(expires_ms=999000), {inj: held}, now=1000.0, injector="http://127.0.0.1:3128/")
        self.assertEqual(got, (OK, "the stored copy's access token has expired, and it holds the claude.ai login; its refresh token ends 2027-01-10"))
        self.assertEqual(self.http.asked, [("GET", "http://127.0.0.1:3128/", {}, None)])
        self.assertEqual(self.verdict("claude-login", login(expires_ms=999000), {inj: (200, b"wk injector\nno login: log in with `wk key login`")},
                                      now=1000.0, injector="http://127.0.0.1:3128/"), BAD)
        self.assertEqual(self.verdict("claude-login", login(expires_ms=999000), {inj: (200, b"wk injector\nrefresh failed for now")},
                                      now=1000.0, injector="http://127.0.0.1:3128/"), UNKNOWN)
        self.assertEqual(self.verdict("claude-login", login(expires_ms=999000), {inj: DOWN}, now=1000.0, injector="http://127.0.0.1:3128/"), UNKNOWN)

    def test_a_copy_whose_refresh_token_has_expired_is_bad_and_asks_nobody(self):
        dead = json.loads(login(expires_ms=999000))
        dead["claudeAiOauth"]["refreshTokenExpiresAt"] = (1000 - 3 * 86400) * 1000
        got = self.probe("claude-login", json.dumps(dead), {}, now=1000.0)
        self.assertEqual((got, self.http.asked), ((BAD, "its refresh token expired 3 day(s) ago, so nothing can refresh it: log in to Claude "
                                                        "again: `wk key login`, typed on vault"), []))
        dead["claudeAiOauth"]["refreshTokenExpiresAt"] = 1001000
        self.assertEqual(self.verdict("claude-login", json.dumps(dead), {}, now=1000.0), UNKNOWN)


class TestTheOAuthHeaders(unittest.TestCase):
    def test_live_the_pinned_claude_code_sends_the_same_beta_beside_a_bearer(self):
        path = session.claude_bin(pwd.getpwuid(os.getuid()).pw_dir + "/wk")
        if not os.path.exists(path):
            self.skipTest("live: the pinned Claude Code is not at %s" % path)
        beta = rules.OAUTH_HEADERS["anthropic-beta"].encode()
        with open(path, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as binary:
            # The minified name of the value changes with each build; the shape of its use beside a bearer does not.
            self.assertNotEqual(binary.find(b'="' + beta + b'"'), -1)
            self.assertNotEqual(binary.find(b'Authorization:`Bearer ${e.accessToken}`,"anthropic-beta":'), -1)


class TestTailnet(Rules):
    def test_an_auth_key_is_checked_by_shape_and_listed_by_its_id_with_the_stored_api_token(self):
        # The person, 2026-12-29: `wk key check` had unknowns; Tailscale lists a key by its id without enrolling anything.
        self.checks("tailnet-auth-key", ["tskey-auth-abc"], ["tskey-api-abc", "tskey-auth-a b", ""])
        got = self.probe("tailnet-auth-key", "tskey-auth-kABC-secret", {})
        self.assertEqual((got[0], self.http.asked), (UNKNOWN, []))
        self.assertIn("none is stored", got[1])
        keys = ("GET", "https://api.tailscale.com/api/v2/tailnet/-/keys/kABC")
        store = {"tailnet-api-key": "tskey-api-abc"}
        listed = {"id": "kABC", "expires": "2027-03-01T00:00:00Z", "capabilities": {"devices": {"create": {"reusable": True, "tags": ["tag:server"]}}}}
        self.assertEqual(self.probe("tailnet-auth-key", "tskey-auth-kABC-secret", {keys: (200, listed)}, store=store),
                         (OK, "Tailscale lists it, expiring 2027-03-01, reusable, tagged tag:server"))
        self.assertEqual(self.http.asked[0][2], {"Authorization": "Bearer tskey-api-abc"})
        self.assertEqual(self.verdict("tailnet-auth-key", "tskey-auth-kABC-secret", {keys: (200, dict(listed, revoked="2026-12-01T00:00:00Z"))}, store=store), BAD)
        self.assertEqual(self.verdict("tailnet-auth-key", "tskey-auth-kABC-secret", {keys: (200, dict(listed, expires="1969-01-01T00:00:00Z"))}, store=store), BAD)
        self.assertEqual([self.verdict("tailnet-auth-key", "tskey-auth-kABC-secret", {keys: a}, store=store) for a in ((404, {}), (403, {}), (500, {}), DOWN)],
                         [BAD, UNKNOWN, UNKNOWN, UNKNOWN])


    def test_an_api_token_is_checked_by_shape_and_by_listing_the_devices(self):
        self.checks("tailnet-api-key", ["tskey-api-abc"], ["tskey-auth-abc", "tskey-api-a b", ""])
        devices = ("GET", "https://api.tailscale.com/api/v2/tailnet/-/devices")
        self.assertEqual(self.probe("tailnet-api-key", "tskey-api-abc", {devices: (200, {"devices": [{}, {}]})}),
                         (OK, "Tailscale accepts it, and it lists 2 device(s)"))
        self.assertEqual(self.http.asked[0][2], {"Authorization": "Bearer tskey-api-abc"})
        self.assertEqual([self.verdict("tailnet-api-key", "tskey-api-abc", {devices: a}) for a in ((401, {}), (403, {}), (500, {}), DOWN)],
                         [BAD, BAD, UNKNOWN, UNKNOWN])


class TestInstall(Rules):
    """The install-time credentials, each asked of what uses it (the person, 2026-12-29: "I'm still seeing a number of
    unknowns"): a server's Wi-Fi link and netplan, PAM's helper for the sudo password, the BMC's Redfish, a Mac's
    kcpassword; all through the passwordless sudo the install leaves, and never shown."""

    def setUp(self):
        self.w = World(confs={"vault": "kind=controller", "lin": "kind=linux\nuser=u\nbmc=10.0.0.9\nwifi=wlan0", "mac": "kind=mac\nuser=u"})
        self.lin, self.mac = self.w.machines["lin"], self.w.machines["mac"]
        self.lin.on(("iw", "dev", "wlan0", "link"), "Connected to 00:11:22:33:44:55 (on wlan0)\n\tSSID: Net\n\tfreq: 5180.0\n")
        self.lin.on(("sudo", "-n", "sh", "-c", rules.NETPLAN), 'network:\n  wifis:\n    wlan0:\n      access-points:\n        "Net":\n          password: "pw"\n')
        self.lin.on(("sudo", "-n", "passwd", "-S", "u"), "u P 2026-11-28 0 99999 7 -1\n")
        self.lin.on(("sudo", "-n", rules.CHKPWD, "u", "nullok"), lambda call: Result(0 if call.input == "pw\0" else 7))
        self.mac.on(("sudo", "-n", "od", "-An", "-tx1", "-v", "/etc/kcpassword"), " ".join(kcpassword.encode("pw").hex()[i:i + 2] for i in range(0, 24, 2)) + "\n")
        self.mac.on(("defaults", "read", rules.LOGINWINDOW, "autoLoginUser"), "u\n")
        self.mac.on(("stat", "-f", "%Su", "/dev/console"), "u\n")

    def test_the_shapes(self):
        self.checks("wifi-ssid", ["Some Network"], ["", "two\nlines"])
        self.checks("wifi-psk", ["8 chars!", "f" * 64], ["short", "f" * 65, "eight or\nmore"])
        self.checks("bmc/lin/user", ["admin"], ["", "a\nb"])
        self.checks("sudo-password", ["1"], ["", "a\nb"])

    def test_without_a_fleet_nothing_is_asked(self):
        for name in ("wifi-ssid", "wifi-psk", "sudo-password", "bmc/lin/user", "bmc/lin/password", "mac/mac/password"):
            self.assertEqual(self.probe(name, "any value", {}), (UNKNOWN, "no fleet to ask here"))

    def test_the_wifi_name_is_the_network_each_servers_interface_is_on(self):
        self.assertEqual(self.probe("wifi-ssid", "Net", {}, world=self.w), (OK, "lin's wlan0 on it"))
        self.assertEqual(self.verdict("wifi-ssid", "Other", {}, world=self.w), BAD)
        self.lin.on(("iw", "dev", "wlan0", "link"), "Not connected.\n")
        got = self.probe("wifi-ssid", "Net", {}, world=self.w)
        self.assertEqual((got[0], got[1]), (UNKNOWN, "lin's wlan0 is on no network (Not connected.)"))
        w = World(confs={"vault": "kind=controller", "lin": "kind=linux"})
        self.assertEqual(self.probe("wifi-ssid", "Net", {}, world=w), (UNKNOWN, "no server has wifi= in machines/, so nothing here is on it"))

    def test_the_passphrase_is_the_one_in_each_servers_netplan_read_as_root_and_never_shown(self):
        got = self.probe("wifi-psk", "pw", {}, world=self.w)
        self.assertEqual(got, (OK, "lin's netplan joins its network with it"))
        self.assertEqual(self.verdict("wifi-psk", "another1", {}, world=self.w), BAD)
        self.lin.on(("sudo", "-n", "sh", "-c", rules.NETPLAN), Result(1, "", "sudo: a password is required\n"))
        self.assertEqual(self.probe("wifi-psk", "pw", {}, world=self.w), (UNKNOWN, "sudo on lin did not read its netplan (sudo: a password is required)"))

    def test_the_sudo_password_is_asked_of_pams_helper_on_each_installed_server_as_its_users(self):
        self.assertEqual(self.probe("sudo-password", "pw", {}, world=self.w), (OK, "accepted by lin as u"))
        self.assertEqual(self.probe("sudo-password", "s3cret", {}, world=self.w), (BAD, "lin refuses it as u's password"))
        self.assertNotIn("s3cret", " ".join(str(c.argv) for c in self.lin.calls))     # on stdin alone, never on a command line
        self.lin.on(("sudo", "-n", rules.CHKPWD, "u", "nullok"), Result(1, "", "sudo: a password is required\n"))
        self.assertEqual(self.verdict("sudo-password", "pw", {}, world=self.w), UNKNOWN)
        # The account wk installed has no password (moose, 2026-12-29: locked, sudo asking none): nothing uses this there.
        self.lin.on(("sudo", "-n", "passwd", "-S", "u"), "u L 2026-11-28 0 99999 7 -1\n")
        self.assertEqual(self.probe("sudo-password", "pw", {}, world=self.w),
                         (UNKNOWN, "lin's u has no password (locked), so sudo asks none there and nothing uses this: it is for a system with one "
                                   "that `wk machine install` replaces, and none stands"))
        self.assertEqual([c.argv[2] for c in self.lin.calls if c.argv[:2] == ("sudo", "-n")][-1], "passwd")     # PAM not asked

    def test_the_bmc_pair_is_asked_of_its_redfish_as_the_install_asks_it(self):
        system = ("GET", "https://10.0.0.9/redfish/v1/Systems/system")
        store = {"bmc/lin/user": "admin", "bmc/lin/password": "pw"}
        self.assertEqual(self.probe("bmc/lin/password", "pw", {system: (200, {"PowerState": "On"})}, store=store, world=self.w),
                         (OK, "the BMC at 10.0.0.9 accepts the pair, power On"))
        self.assertEqual(self.http.asked[0][2], {"Authorization": "Basic YWRtaW46cHc="})
        self.assertEqual(self.probe("bmc/lin/user", "admin", {system: (401, {})}, store=store, world=self.w), (BAD, "the BMC at 10.0.0.9 refuses the pair (HTTP 401)"))
        self.assertEqual(self.verdict("bmc/lin/user", "admin", {system: DOWN}, store=store, world=self.w), UNKNOWN)
        self.assertEqual(self.probe("bmc/lin/user", "admin", {}, world=self.w), (UNKNOWN, "the other half, bmc/lin/password, is not stored: `wk key set bmc/lin/password`"))
        self.assertEqual(self.verdict("bmc/mac/user", "admin", {}, store=store, world=self.w), UNKNOWN)

    def test_a_macs_password_is_what_its_kcpassword_holds_and_it_logs_its_user_in(self):
        self.assertEqual(self.probe("mac/mac/password", "pw", {}, world=self.w), (OK, "mac logs u in with it by itself, and u is logged in now"))
        self.assertEqual(self.probe("mac/mac/password", "other", {}, world=self.w), (BAD, "mac's /etc/kcpassword holds another password: `wk machine setup mac` writes this one"))
        self.mac.on(("defaults", "read", rules.LOGINWINDOW, "autoLoginUser"), "\n")
        self.assertEqual(self.probe("mac/mac/password", "pw", {}, world=self.w), (UNKNOWN, "mac's /etc/kcpassword holds it, and nobody is logged in automatically"))
        self.mac.on(("sudo", "-n", "od", "-An", "-tx1", "-v", "/etc/kcpassword"), Result(1, "", "cat: /etc/kcpassword: No such file or directory\n"))
        self.assertEqual(self.verdict("mac/mac/password", "pw", {}, world=self.w), UNKNOWN)
        self.assertEqual(self.verdict("mac/lin/password", "pw", {}, world=self.w), UNKNOWN)


KEY = "-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEAAAAA\n-----END OPENSSH PRIVATE KEY-----"


class TestSshKey(Rules):
    """The one ssh key for the git hosts (2026-12-08): checked for its shape, probed against each host with it, made here."""

    def runs(self, answers):
        calls = []

        def run(argv):
            calls.append(list(argv))
            if argv[0] == "ssh-keygen" and argv[1] == "-y":
                return Result(0, "ssh-ed25519 AAAAC3Nz wk git\n")
            return answers.get(argv[-1], Result(255, "", "ssh: connect to host: Network is unreachable\n"))
        return run, calls

    def test_its_shape_is_an_openssh_private_key(self):
        self.assertIsNone(rules.ssh_key_check(KEY))
        self.assertIn("starts with -----BEGIN OPENSSH PRIVATE KEY-----; `wk key set ssh-key --new` makes one", rules.ssh_key_check("ghp_abc"))
        self.assertIn("an OpenSSH private key", rules.ssh_key_check("-----BEGIN OPENSSH PRIVATE KEY-----\n"))

    def test_the_probe_asks_each_host_with_the_key_in_a_file_of_its_own_and_prints_the_public_half_to_register_where_refused(self):
        run, calls = self.runs({"git@github.com": Result(1, "", "Hi me! You've successfully authenticated, but GitHub does not provide shell access.\n"),
                                "git@gitlab.igalia.com": Result(255, "", "git@gitlab.igalia.com: Permission denied (publickey).\n")})
        ctx = rules.Context(lambda n: None, 0, None, "vault", run)
        verdict, detail = rules.ssh_key_probe(KEY, ctx)
        self.assertEqual(verdict, rules.BAD)
        self.assertEqual(detail, "refused by Igalia GitLab (https://gitlab.igalia.com/-/user_settings/ssh_keys registers one): register its public "
                                 "half there, `ssh-ed25519 AAAAC3Nz wk git`; accepted by GitHub")
        ssh = [c for c in calls if c[0] == "ssh"]
        self.assertEqual([c[-1] for c in ssh], ["git@github.com", "git@gitlab.igalia.com"])
        self.assertEqual(ssh[0][1:6], ["-i", ssh[0][2], "-o", "IdentitiesOnly=yes", "-o"])
        self.assertTrue(ssh[0][2].endswith("/wk_git_ed25519"), "the key in a file of the probe's own, gone after")
        self.assertFalse(os.path.exists(ssh[0][2]))
        self.assertEqual(ssh[1][-4:], ["-p", "4429", "-T", "git@gitlab.igalia.com"])
        run, _ = self.runs({"git@github.com": Result(1, "", "successfully authenticated\n"), "git@gitlab.igalia.com": Result(0, "Welcome to GitLab, @me!\n")})
        self.assertEqual(rules.ssh_key_probe(KEY, rules.Context(lambda n: None, 0, None, "vault", run)),
                         (rules.OK, "accepted by GitHub, Igalia GitLab; its public half is `ssh-ed25519 AAAAC3Nz wk git`"))
        run, _ = self.runs({"git@github.com": Result(1, "", "successfully authenticated\n")})
        verdict, detail = rules.ssh_key_probe(KEY, rules.Context(lambda n: None, 0, None, "vault", run))
        self.assertEqual((verdict, detail), (rules.UNKNOWN, "one host did not answer: Igalia GitLab: ssh: connect to host: Network is unreachable; accepted by GitHub"))

    def test_it_is_made_here_by_ssh_keygen_with_no_passphrase(self):
        calls = []

        def run(argv):
            calls.append(list(argv))
            with open(argv[-1], "w") as f:
                f.write(KEY + "\n")
            return Result(0, "")
        self.assertEqual(rules.ssh_key_make(rules.Context(lambda n: None, 0, None, "vault", run)), KEY + "\n")
        self.assertEqual(calls[0][:8], ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "wk git"])
        self.assertFalse(os.path.exists(calls[0][-1]), "the file is gone with the directory")
        self.assertEqual(rules.find("ssh-key").make, rules.ssh_key_make)
        self.assertEqual(rules.find("ssh-key").set_by, "`wk key set ssh-key --new` makes one")

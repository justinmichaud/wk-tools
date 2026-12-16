from wk.core.machine import Result
import unittest
from unittest import mock

from tests.credsworld import MODELS, TOKEN, Http, login, world
from wk.creds import injector, net

GH = "https://api.github.com"
GOOD = {("GET", GH + "/user"): (200, {"login": "me"}), ("POST", GH + "/repos/WebKit/WebKit/pulls"): (422, {})}


class TestKeySet(unittest.TestCase):
    def set(self, name, value, answers, w=None, **how):
        self.w = w or world()
        self.http = Http(answers)
        with self.http.patch():
            return self.w.wk("key", "set", name, stdin=value, **how)

    def test_a_value_its_issuer_accepts_is_stored_from_stdin(self):
        r = self.set("github-token", TOKEN + "\n", GOOD)
        self.assertEqual((r.code, r.effects, self.w.secrets.values), (0, ["[store] secret put github-token"], {"github-token": TOKEN}))
        self.assertIn("==> stored github-token: as me, and it can open a pull request on WebKit/WebKit; `wk machine setup <server>` delivers it, and `wk machine setup desk --stage workstation` rewrites the env.sh that holds the old one until then\n", r.err)

    def test_new_makes_the_ssh_key_here_stores_it_and_says_what_each_host_answered(self):
        """The person, 2026-12-08: the one key, made and stored on the controller, probed, then delivered."""
        w = world()
        key = "-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEAAAAA\n-----END OPENSSH PRIVATE KEY-----"

        def keygen(call):
            with open(call.argv[-1], "w") as f:
                f.write(key + "\n")
            return ""
        w.machines["vault"].on(("ssh-keygen", "-q"), keygen)
        w.machines["vault"].on(("ssh-keygen", "-y"), "ssh-ed25519 AAAAC3Nz wk git\n")
        w.machines["vault"].on(("ssh",), lambda call: Result(255, "", "%s: Permission denied (publickey).\n" % call.argv[-1]))
        r = w.wk("key", "set", "ssh-key", "--new")
        self.assertEqual((r.code, w.secrets.values.get("ssh-key")), (0, key), r.err)
        self.assertIn("ssh-key is stored; refused by GitHub (https://github.com/settings/ssh/new registers one, and an organization that enforces SSO authorizes it there too); "
                      "Igalia GitLab (https://gitlab.igalia.com/-/user_settings/ssh_keys registers one): register its public half there, `ssh-ed25519 AAAAC3Nz wk git`",
                      r.err)
        self.assertNotIn("b3BlbnNzaC1rZXktdjEAAAAA", r.out + r.err + "\n".join(r.calls))
        self.assertIn("a person's `wk enter`, `wk new` and `wk sync` are given it from here; `wk machine setup <workstation>` copies it there as the backup", r.err)
        r = w.wk("key", "set", "github-token", "--new")
        self.assertEqual((r.code, r.err.splitlines()[-1]), (1, "error: github-token is made by its issuer, not here: `wk key set github-token`"))

    def test_the_value_is_never_in_an_argv_a_log_line_or_the_output(self):
        r = self.set("github-token", TOKEN, GOOD)
        seen = r.out + r.err + "\n".join(r.calls) + repr([c for m in self.w.machines.values() for c in m.calls])
        self.assertNotIn(TOKEN, seen)

    def test_at_a_terminal_it_is_asked_for_without_echo(self):
        with mock.patch("getpass.getpass", return_value=TOKEN) as asked:
            r = self.set("github-token", "", GOOD, tty=True)
        self.assertEqual((r.code, self.w.secrets.values["github-token"]), (0, TOKEN))
        self.assertRegex(asked.call_args[0][0], r"^github-token \(a classic GitHub personal access token")
        self.assertIn("==> github-token makes one, its name and scopes filled in: https://github.com/settings/tokens/new?scopes=public_repo&description=wk\n", r.err)

    def test_a_credential_an_issuer_makes_at_a_page_is_given_that_page_when_asked_for_and_when_absent(self):
        page = "https://gitlab.igalia.com/-/user_settings/personal_access_tokens?name=wk&scopes=read_repository,write_repository"
        with mock.patch("getpass.getpass", return_value="glpat-" + "x" * 20), mock.patch("wk.creds.rules.ask", return_value=(200, {"scopes": ["read_repository", "write_repository"], "active": True})):
            r = self.set("igalia-gitlab-token", "", {}, tty=True)
        self.assertIn("==> igalia-gitlab-token makes one, its name and scopes filled in: %s\n" % page, r.err)
        with Http({}).patch():
            r = world().wk("key", "check")
        self.assertIn("`wk key set igalia-gitlab-token`, made at %s\n" % page, r.out)

    def test_a_value_of_the_wrong_shape_is_refused_unstored_and_unasked(self):
        r = self.set("github-token", "hunter2-not-a-token", {})
        self.assertEqual((r.code, r.effects, self.http.asked), (1, [], []))
        self.assertIn("error: that is not a classic GitHub personal access token (scope public_repo), for git-webkit, gh and a person's push: "
                      "a classic GitHub personal access token starts `ghp_`\n    nothing is stored\n", r.err)
        self.assertNotIn("hunter2", r.err)

    def test_a_value_its_issuer_refuses_is_not_stored(self):
        r = self.set("github-token", TOKEN, {("GET", GH + "/user"): (401, {})})
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertIn("error: github-token: GitHub does not accept this token (HTTP 401)", r.err)

    def test_force_stores_a_value_its_issuer_refuses_and_says_so_again_at_exit(self):
        w = world()
        with Http({("GET", GH + "/user"): (401, {})}).patch():
            r = w.wk("key", "set", "github-token", "--force", stdin=TOKEN)
        self.assertEqual((r.code, w.secrets.values), (0, {"github-token": TOKEN}))
        self.assertIn("warning: this command was forced past: github-token: GitHub does not accept this token (HTTP 401)", r.err)

    def test_a_value_nobody_could_verify_is_stored_and_said_to_be_unverified(self):
        r = self.set("github-token", TOKEN, {("GET", GH + "/user"): net.NoAnswer("down")})
        self.assertEqual((r.code, self.w.secrets.values), (0, {"github-token": TOKEN}))
        self.assertIn("warning: github-token is stored unverified: GET /user did not answer (down)\n", r.err)
        self.assertIn("==> stored github-token; `wk machine setup <server>` delivers it, and `wk machine setup desk --stage workstation` rewrites the env.sh that holds the old one until then\n", r.err)

    def test_a_multi_line_value_is_piped_in(self):
        r = self.set("claude-login", login() + "\n", {("GET", "https://api.anthropic.com/v1/models?limit=1"): (200, {})})
        self.assertEqual((r.code, self.w.secrets.values), (0, {"claude-login": login()}))

    def test_a_new_claude_login_is_said_to_go_to_the_injector_by_the_controllers_own_setup(self):
        r = self.set("claude-login", login(), {("GET", "https://api.anthropic.com/v1/models?limit=1"): (200, {})})
        self.assertIn("==> stored claude-login: Anthropic accepts it; only the injector holds it; "
                      "`wk machine setup vault --stage controller` gives it to the injector; `wk key login`, typed on vault, makes a "
                      "login, stores it and gives it at once\n", r.err)

    def test_the_placeholder_or_a_file_that_is_no_login_is_refused_saying_why(self):
        for value, why in ((injector.placeholder(), "it is a server's placeholder, not a login"),
                           ('{"claudeAiOauth": {"accessToken": "a"}}', "its claudeAiOauth has no refreshToken"),
                           ("{}", "it has no claudeAiOauth object, which the Claude CLI's /login writes")):
            r = self.set("claude-login", value, {})
            self.assertEqual((r.code, r.effects), (1, []))
            self.assertIn(": %s\n    nothing is stored\n" % why, r.err)

    def test_the_probe_sees_the_store_the_clock_and_the_controllers_endpoint(self):
        r = self.set("litellm-key", "sk-1", {MODELS: (200, {"data": []})})
        self.assertEqual((r.code, self.http.asked[0][:2]), (0, MODELS))

    def test_an_unknown_name_is_refused_before_anything_is_read(self):
        r = self.set("bogus", TOKEN, {})
        self.assertEqual(r.code, 1)
        self.assertIn("error: no credential is named bogus", r.err)

    def test_it_runs_on_the_controller_only(self):
        r = self.set("github-token", TOKEN, {}, on="lin")
        self.assertIn("error: wk key set runs on the controller (vault), and this is lin", r.err)

    def test_a_dry_run_checks_the_value_and_stores_nothing(self):
        wet = self.set("github-token", TOKEN, GOOD)
        w = world()
        with Http(GOOD).patch():
            dry = w.wk("--dry-run", "key", "set", "github-token", stdin=TOKEN)
        self.assertEqual((dry.code, dry.plan, dry.effects, w.secrets.values), (0, wet.effects, [], {}))


class TestKeyCheck(unittest.TestCase):
    def test_one_row_per_credential_present_or_absent_with_the_probes_verdict(self):
        w = world(github_user="me", github_token=TOKEN, tailnet_auth_key="tskey-auth-a", **{"bmc/lin/user": "admin"})
        answers = dict(GOOD)
        answers[("GET", GH + "/users/me")] = (200, {})
        with Http(answers).patch():
            r = w.wk("key", "check")
        rows = [line.split(None, 3) for line in r.out.splitlines()]
        self.assertEqual((r.code, r.effects, [row[:3] for row in rows]),
                         (0, [], [["github-user", "present", "ok"], ["github-token", "present", "ok"], ["igalia-gitlab-token", "absent", "-"],
                              ["bugzilla-user", "absent", "-"],
                                  ["bugzilla-password", "absent", "-"], ["litellm-key", "absent", "-"], ["claude-login", "absent", "-"],
                                  ["tailnet-auth-key", "present", "unknown"], ["tailnet-api-key", "absent", "-"], ["wifi-ssid", "absent", "-"],
                                  ["wifi-psk", "absent", "-"], ["sudo-password", "absent", "-"], ["ssh-key", "absent", "-"], ["bmc/lin/user", "present", "unknown"]]))
        self.assertEqual(rows[3][3], "your https://bugs.webkit.org login, an email address: `wk key set bugzilla-user`")
        self.assertNotIn(TOKEN, r.out + r.err)

    def test_a_bad_credential_exits_1(self):
        w = world(github_token=TOKEN)
        with Http({("GET", GH + "/user"): (401, {})}).patch():
            r = w.wk("key", "check")
        self.assertEqual(r.code, 1)
        self.assertIn("github-token                 present  bad      GitHub does not accept this token", r.out)

    def test_key_alone_is_key_check(self):
        self.assertEqual(world().wk("key").out, world().wk("key", "check").out)


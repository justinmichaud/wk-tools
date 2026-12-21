import json
import unittest

from tests.killpoints import converges, dry_run_is_the_plan
from tests.world import World
from tests.ws import ASK, CLONE, FETCH, GIT, HOME, JSPI, JSPI_HTTPS, LOCK, MAKE, MIRROR, OTHER, RESERVE, server
from wk.core import seams
from wk.core.machine import Result
from wk.creds import human

RECORD = "/home/u/wk/ws/x"
IGALIA = "ssh://git@gitlab.igalia.com:4429/jmichaud/comcast-2026-jsc.git"


def make(**how):
    w = World(here="lin", **how)
    server(w)
    return w


class TestNew(unittest.TestCase):
    def setUp(self):
        self.w = make()

    def test_it_reserves_the_name_then_clones_wires_makes_the_drivers_part_and_writes_ready_last(self):
        r = self.w.wk("new", "x")
        self.assertEqual((r.code, r.effects), (0, [RESERVE, LOCK] + FETCH + MAKE))
        self.assertIn("==> workspace x is ready on lin: `wk enter x`\n", r.err)
        self.assertEqual((self.w.machines["lin"].files[HOME + "/ws/x/.ready"], self.w.machines["vault"].files[RECORD]), ("", "lin"))
        self.assertEqual(self.w.made, {("lin", "x")})

    def test_a_half_made_workspace_is_wiped_and_remade(self):
        self.w.workspace("x", state=seams.BROKEN)
        self.w.machines["lin"].files[HOME + "/ws/x/build/junk"] = "1"
        r = self.w.wk("new", "x")
        self.assertEqual((r.code, r.effects), (0, [RESERVE, LOCK] + FETCH + ["[lin] driver destroy x", "[lin] remove %s/ws/x/build" % HOME, "[lin] remove %s/ws/x/src" % HOME] + MAKE))
        self.assertNotIn(HOME + "/ws/x/build/junk", self.w.machines["lin"].files)

    def test_a_made_workspace_is_refused(self):
        self.w.workspace("x")
        r = self.w.wk("new", "x")
        self.assertEqual((r.code, r.err, r.effects),
                         (1, "error: workspace x is already on lin: `wk enter x` uses it, `wk rm x` removes it\n", [RESERVE]))

    def test_a_mirror_that_was_never_fetched_is_refused_naming_setup(self):
        self.w.machines["lin"].on(("git", "-C", MIRROR, "rev-parse"), Result(128))
        r = self.w.wk("new", "x")
        self.assertEqual((r.code, r.err, r.effects), (1, "==> fetching the mirror from GitHub\nerror: the mirror on lin lacks a branch of main, webkitglib/2.52: "
                                                         "`wk machine setup lin` makes it\n", [RESERVE, LOCK] + FETCH))

    def test_a_mirror_that_cannot_be_fetched_is_a_barrier_and_forced_the_clone_is_of_the_mirror_as_it_is(self):
        self.w.machines["lin"].on(("git", "-C", MIRROR, "fetch"), Result(128, "", "fatal: unable to access github.com\n"))
        r = self.w.wk("new", "x")
        self.assertEqual((r.code, r.effects), (1, [RESERVE, LOCK, FETCH[0]]))
        self.assertIn("fatal: unable to access github.com\n    check that lin reaches github.com, then `wk sync` again\n"
                      "    forced, the workspace is cloned from the mirror as it is\n    --force crosses this\n", r.err)
        r = self.w.wk("new", "x", "--force")
        self.assertEqual((r.code, r.effects), (0, [RESERVE, LOCK, FETCH[0]] + MAKE))

    def test_a_clone_that_fails_ends_it_with_what_git_said_and_no_ready(self):
        self.w.machines["lin"].on(("git", "clone"), Result(128, "", "fatal: no space left\n"))
        r = self.w.wk("new", "x")
        self.assertEqual(r.code, 1)
        self.assertIn("failed on lin (exit 128): fatal: no space left\n    `wk new x` again remakes it\n", r.err)
        self.assertEqual(r.effects, [RESERVE, LOCK] + FETCH + [CLONE])

    def test_a_name_that_cannot_be_a_directory_and_a_container_is_refused(self):
        for name in ("X", "a_b", "a/b", "a.b"):
            r = self.w.wk("new", name)
            self.assertEqual((r.code, r.calls), (1, []), name)
        self.assertIn("error: a_b cannot name a workspace: use lowercase letters, digits and hyphens", self.w.wk("new", "a_b").err)

    def test_killed_after_any_effect_and_typed_again_it_converges(self):
        converges(self, lambda: make(), "new", "x")

    def test_a_remake_converges_too(self):
        def half():
            w = make()
            w.workspace("x", state=seams.BROKEN)
            return w
        converges(self, half, "new", "x")

    def test_the_dry_run_is_the_plan(self):
        dry_run_is_the_plan(self, lambda: make(), "new", "x")

    def test_the_name_is_reserved_before_anything_is_made(self):
        self.assertEqual(self.w.wk("new", "x").effects[0], RESERVE)

    def test_a_name_another_server_holds_is_refused_naming_it(self):
        self.w.reserve("x", "mac")
        r = self.w.wk("new", "x")
        self.assertEqual((r.code, r.err, r.effects),
                         (1, "error: workspace x is mac's: `wk rm x` there removes it, or pick another name\n", [RESERVE]))
        self.assertEqual(self.w.machines["vault"].files[RECORD], "mac")

    def test_a_controller_that_does_not_answer_is_a_barrier(self):
        self.w.machines["vault"].down = True
        r = self.w.wk("new", "x")
        self.assertEqual((r.code, r.effects, r.err), (4, [], "error: the controller, vault, did not answer (the fake is down)\n"
                                                             "    so x is not reserved for this server; forced, the workspace is made here with no "
                                                             "reservation\n    --force crosses this\n"))

    def test_force_makes_it_here_with_no_reservation_and_says_so_again_at_exit(self):
        self.w.machines["vault"].down = True
        r = self.w.wk("new", "x", "--force")
        self.assertEqual((r.code, r.effects), (0, [LOCK] + FETCH + MAKE))
        self.assertTrue(r.err.splitlines()[-2].startswith("warning: this command was forced past: the controller, vault, did not answer"), r.err)

    def test_a_refusal_of_the_controllers_is_a_barrier_naming_what_it_said(self):
        self.w.machines["vault"].on(("tailscale", "whois", "--json", "lin"), json.dumps({"Node": {"Name": "stranger.tail.ts.net."}}))
        r = self.w.wk("new", "x")
        self.assertEqual((r.code, r.effects), (4, [RESERVE]))
        self.assertIn("error: the controller, vault, answered HTTP 403: stranger has no conf on the controller\n", r.err)

    def test_of_two_at_once_one_makes_it_and_the_other_says_one_is_making_it(self):
        other = self.w.machines["lin"].lock(HOME + "/ws/x/.making")      # the first `wk new x`, still running
        r = self.w.wk("new", "x")
        self.assertEqual((r.code, r.effects, r.err), (1, [RESERVE, LOCK], "error: a `wk new x` is making it on lin already: wait for it to end\n"))
        self.assertEqual(self.w.wk("ls").out.split()[-1], "creating")
        other.close()       # it is killed, and its lock dies with it
        self.assertEqual(self.w.wk("ls").out.split()[-1], "broken")
        r = self.w.wk("new", "x")
        self.assertEqual((r.code, r.effects), (0, [RESERVE, LOCK] + FETCH + MAKE))

    def test_the_lock_is_let_go_when_it_ends_however_it_ends(self):
        self.w.machines["lin"].on(("git", "clone"), Result(128, "", "fatal: no space left\n"))
        self.assertEqual((self.w.wk("new", "x").code, self.w.machines["lin"].locks), (1, set()))

    def test_on_a_workstation_it_is_refused_until_a_server_is_named(self):
        r = World().wk("new", "x")
        self.assertEqual((r.code, r.effects, r.err), (1, [], 'error: no server holds a workspace named x: `wk ls` lists them, and `--on <server>` says where to make one (box, lin, mac)\n'))


class TestNewOfAnotherRepository(unittest.TestCase):
    def setUp(self):
        self.w = make()

    def test_it_is_a_plain_clone_of_its_https_address_with_no_mirror_then_the_drivers_part_and_ready(self):
        r = self.w.wk("new", "x", JSPI)
        self.assertEqual((r.code, r.effects), (0, [RESERVE, ASK, LOCK] + OTHER))
        self.assertEqual(r.err, "==> this session holds the logins (none) in its memory alone\n"
                                "==> cloning %s/ws/x/src from %s, its origin: over ssh, with your key\n"
                                "==> workspace x is ready on lin: `wk enter x`\n" % (HOME, JSPI))
        self.assertEqual([c for c in r.calls if MIRROR in c], [])
        self.assertEqual((self.w.machines["lin"].files[HOME + "/ws/x/.ready"], self.w.machines["vault"].files[RECORD], self.w.made),
                         ("", "lin", {("lin", "x")}))

    def test_webkits_own_address_is_a_workspace_of_webkit_as_with_none(self):
        for typed in ("git@github.com:WebKit/WebKit.git", "ssh://git@github.com/webkit/WebKit"):
            r = make().wk("new", "x", typed)
            self.assertEqual((r.code, r.effects), (0, [RESERVE, LOCK] + FETCH + MAKE), typed)

    def test_an_https_address_is_cloned_over_https_with_the_stores_login_and_a_bare_name_is_refused_before_the_name_is_reserved(self):
        """One rule (the person, 2026-12-08): the address as given; HTTPS with the store's login, ssh with a key of theirs."""
        r = self.w.wk("new", "x", JSPI_HTTPS)
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("[lin] %s clone %s %s/ws/x/src" % (GIT, JSPI_HTTPS, HOME), r.effects)
        self.assertIn("its origin: over HTTPS, with the store's login\n", r.err)
        self.assertEqual((self.w.wk("new", "y", "justinmichaud/jspi-tests").code, [f for f in self.w.machines["vault"].files if "/y" in f]), (1, []))

    def test_a_repository_on_another_host_is_refused_before_the_name_is_reserved(self):
        r = self.w.wk("new", "x", "git@codeberg.org:owner/name.git")
        self.assertEqual((r.code, r.calls, [p for p in self.w.machines["vault"].files if "/.ssh/" not in p]), (1, [], []))
        self.assertEqual(r.err, "error: git@codeberg.org:owner/name.git is on codeberg.org, and wk holds a login for GitHub and Igalia GitLab alone: "
                                "a repository on another host cannot be a workspace\n")

    def refused(self, typed=JSPI, **how):
        self.w.machines["lin"].on(tuple(human.git()) + ("clone",), Result(128, "", "fatal: credential helper told us to quit\n"))
        r = self.w.wk("new", "x", typed, **how)
        self.assertEqual((r.code, r.effects[-1].split(" clone ")[0]), (1, "[lin] " + GIT))
        self.assertNotIn(HOME + "/ws/x/.ready", self.w.machines["lin"].files)
        self.assertEqual(self.w.wk("ls").out.split()[3], "broken")
        return r.err.split("told us to quit\n")[1]

    def test_a_clone_of_an_ssh_address_refused_names_the_key_that_reaches_it_whatever_login_the_store_holds(self):
        """One rule: an ssh address goes with a key of the person's, never with the token (the person, 2026-12-08)."""
        none = ("    it is an ssh address, so what reaches Igalia GitLab is the store's ssh key, and this command was given none: "
                "`wk key set ssh-key --new`, typed on vault, makes and stores one\n    `wk new x %s` again remakes it\n" % IGALIA)
        self.assertEqual(self.refused(IGALIA), none)
        self.w.secrets.values["igalia-gitlab-token"] = "glpat-" + "a" * 20
        self.assertEqual(self.refused(IGALIA), none, "the token is no key")
        self.w.secrets.values["ssh-key"] = "-----BEGIN OPENSSH PRIVATE KEY-----\nk\n-----END OPENSSH PRIVATE KEY-----"
        self.assertEqual(self.refused(IGALIA), "    it is an ssh address, so what reaches Igalia GitLab is the store's ssh key, which this command held: "
                                               "`wk key check`, typed on vault, says whether Igalia GitLab accepts it and prints its public half to register "
                                               "(https://gitlab.igalia.com/-/user_settings/ssh_keys registers one)\n    `wk new x %s` again remakes it\n" % IGALIA)
        self.assertIn("what reaches GitHub is the store's ssh key, which this command held: `wk key check`, typed on vault, says whether GitHub accepts it "
                      "and prints its public half to register (https://github.com/settings/ssh/new registers one, and an organization that enforces SSO "
                      "authorizes it there too)", self.refused())

    def test_a_clone_of_an_https_address_refused_names_the_login_to_store_or_the_check_and_the_ssh_address_a_key_reaches(self):
        """tolken, 2026-12-08: a private repository of an organization the token was never granted (403)."""
        self.assertEqual(self.refused(JSPI_HTTPS), "    this command was given no GitHub login, so it reaches a public repository alone: "
                                                   "`wk key set github-token`, typed on vault, stores one\n    `wk new x %s` again remakes it\n" % JSPI_HTTPS)
        self.w.secrets.values["github-token"] = "ghp_" + "a" * 36
        self.assertEqual(self.refused(JSPI_HTTPS), "    this command held the GitHub login: `wk key check`, typed on vault, says whether github-token is accepted, "
                                                   "and the repository may be one it cannot read (it is asked for the scope public_repo alone, which reads no "
                                                   "private repository, and an organization that enforces SSO must authorize it): grant the token the "
                                                   "repository, or name the repository by its ssh address, %s, which a key of yours reaches\n"
                                                   "    `wk new x %s` again remakes it\n" % (JSPI, JSPI_HTTPS))

    def test_an_agents_wk_new_asks_for_no_login_and_one_refused_says_the_command_is_a_persons(self):
        self.w.secrets.values["igalia-gitlab-token"] = "glpat-" + "a" * 20
        said = self.refused(IGALIA, env={"WK_AGENT": "pi"})
        self.assertEqual(said, "    an agent's session (pi) is given no login and no key, so it reaches a public repository alone: where Igalia GitLab "
                               "asks for one, this command is a person's to type\n    `wk new x %s` again remakes it\n" % IGALIA)
        r = make().wk("new", "x", JSPI, env={"WK_AGENT": "pi"})
        self.assertEqual((r.code, r.effects), (0, [RESERVE, LOCK] + OTHER))

    def test_a_repository_on_igalias_gitlab_is_named_by_its_ssh_address_on_port_4429_and_cloned_with_the_login_by_name_alone(self):
        self.w.secrets.values["igalia-gitlab-token"] = "glpat-" + "a" * 20
        r = self.w.wk("new", "x", IGALIA)
        self.assertEqual((r.code, r.effects[:4]), (0, [RESERVE, ASK, LOCK, "[lin] %s clone ssh://git@gitlab.igalia.com:4429/jmichaud/comcast-2026-jsc.git %s/ws/x/src" % (GIT, HOME)]))
        clone = [c for c in self.w.machines["lin"].calls if "clone" in c.argv][0]
        self.assertEqual(clone.env, {"GITLAB_IGALIA_COM_TOKEN": "glpat-" + "a" * 20})
        self.assertNotIn("glpat-", " ".join(r.calls) + r.err + r.out)
        for typed in ("git@gitlab.igalia.com:jmichaud/comcast-2026-jsc.git", "ssh://git@gitlab.igalia.com/jmichaud/comcast-2026-jsc.git",
                      "ssh://git@gitlab.igalia.com:22/jmichaud/comcast-2026-jsc.git"):
            r = make().wk("new", "y", typed)
            self.assertEqual((r.code, r.calls), (1, []))
            self.assertEqual(r.err, "error: %s is not the ssh address of a repository on Igalia GitLab, whose ssh is on port 4429: %s\n" % (typed, IGALIA))

    def test_a_half_made_workspace_of_webkit_is_wiped_and_remade_as_the_repository_named(self):
        self.w.workspace("x", state=seams.BROKEN)
        r = self.w.wk("new", "x", JSPI)
        self.assertEqual((r.code, r.effects), (0, [RESERVE, ASK, LOCK, "[lin] driver destroy x", "[lin] remove %s/ws/x/src" % HOME] + OTHER))

    def test_killed_after_any_effect_and_typed_again_it_converges_and_its_dry_run_is_its_plan(self):
        converges(self, lambda: make(), "new", "x", JSPI)
        dry_run_is_the_plan(self, lambda: make(), "new", "x", JSPI)

    def test_typed_on_a_workstation_with_a_server_named_it_is_typed_there_with_the_repository(self):
        w = World()
        server(w)
        r = w.wk("--on", "lin", "new", "x", JSPI)
        self.assertEqual((r.code, r.effects[-4:]), (0, OTHER))

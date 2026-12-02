import json
import os
import tempfile
import unittest

from tests.killpoints import converges, dry_run_is_the_plan
from tests.world import World
from tests.ws import CLONE, FETCH, HOME, JSPI, JSPI_HTTPS, LOCK, MAKE, MIRROR, OTHER, RESERVE, server
from wk.core import seams
from wk.core.machine import Local, Result
from wk.creds import human
from wk.workspace import lifecycle

RECORD = "/home/u/wk/ws/x"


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
        self.assertEqual((r.code, r.err, r.effects), (1, "==> fetching the mirror from GitHub\nerror: the mirror on lin lacks a branch of main: "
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
        self.assertEqual((r.code, r.effects), (0, [RESERVE, LOCK] + OTHER))
        self.assertEqual(r.err, "==> cloning %s/ws/x/src from %s, its origin: over HTTPS, with no login\n"
                                "==> workspace x is ready on lin: `wk enter x`\n" % (HOME, JSPI_HTTPS))
        self.assertEqual([c for c in r.calls if MIRROR in c], [])
        self.assertEqual((self.w.machines["lin"].files[HOME + "/ws/x/.ready"], self.w.machines["vault"].files[RECORD], self.w.made),
                         ("", "lin", {("lin", "x")}))

    def test_webkits_own_address_is_a_workspace_of_webkit_as_with_none(self):
        for typed in ("git@github.com:WebKit/WebKit.git", "ssh://git@github.com/webkit/WebKit"):
            r = make().wk("new", "x", typed)
            self.assertEqual((r.code, r.effects), (0, [RESERVE, LOCK] + FETCH + MAKE), typed)

    def test_an_address_that_is_not_an_ssh_one_is_refused_before_the_name_is_reserved(self):
        r = self.w.wk("new", "x", JSPI_HTTPS)
        self.assertEqual((r.code, r.calls), (1, []))
        self.assertEqual(r.err, "error: %s is an HTTPS address, and a repository is named by its ssh one: %s\n" % (JSPI_HTTPS, JSPI))
        self.assertEqual((self.w.wk("new", "x", "justinmichaud/jspi-tests").code, self.w.machines["vault"].files), (1, {}))

    def test_a_repository_on_another_host_is_refused_before_the_name_is_reserved(self):
        r = self.w.wk("new", "x", "git@codeberg.org:owner/name.git")
        self.assertEqual((r.code, r.calls, self.w.machines["vault"].files), (1, [], {}))
        self.assertEqual(r.err, "error: git@codeberg.org:owner/name.git is on codeberg.org, and wk holds a login for GitHub alone: "
                                "a repository on another host cannot be a workspace\n")

    def test_a_clone_that_fails_says_public_repositories_alone_and_leaves_no_ready(self):
        self.w.machines["lin"].on(tuple(lifecycle.ANONYMOUS) + ("clone",),
                                  Result(128, "", "fatal: could not read Username for 'https://github.com': terminal prompts disabled\n"))
        r = self.w.wk("new", "x", JSPI)
        self.assertEqual((r.code, r.effects), (1, [RESERVE, LOCK, OTHER[0]]))
        self.assertIn("failed on lin (exit 128): fatal: could not read Username for 'https://github.com': terminal prompts disabled\n"
                      "    wk clones a public repository alone, over HTTPS and with no login: one that asks for a login, or whose host "
                      "serves none there, cannot be a workspace\n    `wk new x %s` again remakes it\n" % JSPI, r.err)
        self.assertNotIn(HOME + "/ws/x/.ready", self.w.machines["lin"].files)
        self.assertEqual(self.w.wk("ls").out.split()[3], "broken")

    def test_a_half_made_workspace_of_webkit_is_wiped_and_remade_as_the_repository_named(self):
        self.w.workspace("x", state=seams.BROKEN)
        r = self.w.wk("new", "x", JSPI)
        self.assertEqual((r.code, r.effects), (0, [RESERVE, LOCK, "[lin] driver destroy x", "[lin] remove %s/ws/x/src" % HOME] + OTHER))

    def test_killed_after_any_effect_and_typed_again_it_converges_and_its_dry_run_is_its_plan(self):
        converges(self, lambda: make(), "new", "x", JSPI)
        dry_run_is_the_plan(self, lambda: make(), "new", "x", JSPI)

    def test_typed_on_a_workstation_with_a_server_named_it_is_typed_there_with_the_repository(self):
        w = World()
        server(w)
        r = w.wk("--on", "lin", "new", "x", JSPI)
        self.assertEqual((r.code, r.effects[-4:]), (0, OTHER))


class TestTheCloneOfAnotherRepositoryWithTheRealGit(unittest.TestCase):
    """The git line itself, typed for real: a shell that holds a person's login, as `wk enter`'s does, clones with none."""

    def setUp(self):
        self.env = {"GIT_CONFIG_COUNT": str(len(human.https_push())), "GITHUB_COM_TOKEN": "a-persons-token", "GIT_CONFIG_NOSYSTEM": "1"}
        for i, (key, value) in enumerate(human.https_push()):
            self.env.update({"GIT_CONFIG_KEY_%d" % i: key, "GIT_CONFIG_VALUE_%d" % i: value})
        self.asked = "protocol=https\nhost=github.com\n\n"

    def test_a_persons_shell_answers_git_with_its_token_and_the_clones_git_is_answered_by_nobody(self):
        theirs = Local().run(["git", "credential", "fill"], input=self.asked, env=self.env)
        self.assertEqual((theirs.rc, "password=a-persons-token" in theirs.out), (0, True), theirs.err)
        r = Local().run(lifecycle.ANONYMOUS + ["credential", "fill"], input=self.asked, env=self.env)
        self.assertEqual((r.rc, r.out), (128, ""))
        self.assertIn("terminal prompts disabled", r.err)

    def test_the_line_clones_a_repository_whole_with_origin_alone_on_the_branch_it_checks_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            there, src = tmp + "/there", tmp + "/ws/x/src"
            for words in (["init", "--quiet", "--initial-branch=trunk", there],
                          ["-C", there, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "--quiet", "--allow-empty", "-m", "one"]):
                self.assertEqual(Local().run(["git"] + words).rc, 0)
            line = lifecycle.ANONYMOUS + ["clone", "file://" + there, src]
            r = Local().run(line, env=self.env)
            self.assertEqual(r.rc, 0, r.err)
            said = [Local().run(["git", "-C", src] + words).out.strip() for words in (["remote"], ["branch", "--show-current"], ["config", "remote.origin.url"])]
            self.assertEqual(said, ["origin", "trunk", "file://" + there])
            self.assertTrue(os.path.exists(src + "/.git/HEAD"))
            with open(src + "/.git/config") as f:
                self.assertNotIn("credential", f.read())

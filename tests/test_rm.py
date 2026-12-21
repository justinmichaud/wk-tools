import tempfile
import unittest

from tests.killpoints import converges, dry_run_is_the_plan
from tests.world import World
from tests.ws import RELEASE, WIPE
from wk.bench import guards
from wk.core import seams
from wk.core.machine import Local, Result
from wk.workspace import lifecycle

SRC = "/home/u/wk/ws/x/src"


def make(**how):
    w = World(here="lin", **how)
    w.workspace("x")
    return w


class TestRm(unittest.TestCase):
    def setUp(self):
        self.w = make()

    def test_ready_goes_first_then_the_drivers_part_then_the_directory(self):
        r = self.w.wk("rm", "x", "--yes")
        self.assertEqual((r.code, r.effects), (0, WIPE + [RELEASE]))
        self.assertIn("==> removed workspace x from lin\n", r.err)
        self.assertEqual((self.w.machines["lin"].files, self.w.made, self.w.wk("ls").out), ({}, set(), ""))

    def test_it_asks_once_and_a_no_changes_nothing(self):
        r = self.w.wk("rm", "x", stdin="n\n", tty=True)
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertEqual(r.err, "remove workspace x on lin, with its checkout and its build? [y/N] error: declined: nothing is changed\n")

    def test_a_yes_at_the_terminal_removes_it(self):
        self.assertEqual(self.w.wk("rm", "x", stdin="y\n", tty=True).effects, WIPE + [RELEASE])

    def test_on_a_mac_xcodes_derived_data_of_the_checkout_goes_with_it(self):
        # tolken, 2026-12-10 (extra-tooling-issues.md 6): 42 GB of removed workspaces' DerivedData stayed.
        w = World(here="mac")
        w.workspace("x", on="mac")
        m = w.machines["mac"]
        derived = m.home + "/Library/Developer/Xcode/DerivedData"
        for name, path in (("WebKit-aaaa", "/home/u/wk/ws/x/src/WebKit.xcworkspace"), ("WebKit-bbbb", "/home/u/wk/ws/xy/src/WebKit.xcworkspace"),
                           ("WebKit-cccc", "/home/u/wk/ws/x/src")):
            m.files["%s/%s/info.plist" % (derived, name)] = path
            m.on(("plutil", "-extract", "WorkspacePath", "raw", "-o", "-", "%s/%s/info.plist" % (derived, name)), path + "\n")
        m.files[derived + "/ModuleCache.noindex/x"] = ""
        m.on(("plutil", "-extract", "WorkspacePath", "raw", "-o", "-", derived + "/ModuleCache.noindex/info.plist"), Result(1, "", "no such file"))
        r = w.wk("rm", "x", "--yes")
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual([e for e in r.effects if "DerivedData" in e], ["[mac] remove %s/WebKit-aaaa" % derived, "[mac] remove %s/WebKit-cccc" % derived])
        self.assertIn("==> removed %s/WebKit-aaaa, Xcode's DerivedData of x\n" % derived, r.err)

    def test_without_a_terminal_it_declines(self):
        r = self.w.wk("rm", "x")
        self.assertEqual((r.code, r.effects), (4, []))

    def test_a_half_made_workspace_is_removed_too(self):
        w = World(here="lin")
        w.workspace("x", state=seams.BROKEN)
        self.assertEqual(w.wk("rm", "x", "--yes").effects, WIPE + [RELEASE])
        self.assertEqual(w.machines["lin"].files, {})

    def test_a_workspace_corrupted_in_any_way_is_removed_the_same_way_and_its_name_released(self):
        """`wk rm` reads nothing of what it removes: each of these was typed on a real server too (STATUS.md, 2026-12-01)."""
        path = "/home/u/wk/ws/x"
        src = [path + "/src/.git/HEAD", path + "/src/.git/config"]

        def no_checkout(w):
            for name in src:
                del w.machines["lin"].files[name]

        def no_git(w):
            del w.machines["lin"].files[src[0]]
            w.machines["lin"].files[path + "/src/.git/config"] = "\0not a config\0"

        def no_container(w):
            w.made.clear()

        def no_ready_and_half_a_tree(w):
            del w.machines["lin"].files[path + "/.ready"]
            w.machines["lin"].files[path + "/src/Source/junk"] = "half"

        def only_the_lock_file(w):
            w.machines["lin"].files = {path + "/.making": ""}
            w.made.clear()

        for corrupt in (no_checkout, no_git, no_container, no_ready_and_half_a_tree, only_the_lock_file):
            w = make()
            corrupt(w)
            r = w.wk("rm", "x", "--yes")
            self.assertEqual((r.code, r.effects), (0, WIPE + [RELEASE]), corrupt.__name__)
            self.assertEqual((w.machines["lin"].files, w.made, w.wk("ls").out, w.wk("ls", on="desk").out), ({}, set(), "", ""), corrupt.__name__)

    def test_a_running_or_queued_task_of_the_workspace_refuses_it_as_busy(self):
        for label, state in (("x:build", seams.RUNNING), ("x", seams.QUEUED)):
            w = make()
            w.tasks("lin").tasks.append(seams.Task(0, label, "build", state, "make"))
            r = w.wk("rm", "x", "--yes")
            self.assertEqual((r.code, r.effects), (2, []))
            self.assertIn("error: workspace x has a %s task (%s): wait for it, or end it with `wk stop x`\n" % (state, label), r.err)

    def test_an_ended_task_and_another_workspaces_task_do_not(self):
        self.w.tasks("lin").tasks += [seams.Task(0, "x:build", "build", seams.DONE, "make", 0),
                                      seams.Task(1, "xy:build", "build", seams.RUNNING, "make")]
        self.assertEqual(self.w.wk("rm", "x", "--yes").code, 0)

    def test_one_that_a_wk_new_is_making_is_refused_as_busy(self):
        w = World(here="lin")
        w.workspace("x", state=seams.BROKEN)
        w.machines["lin"].lock("/home/u/wk/ws/x/.making")
        r = w.wk("rm", "x", "--yes")
        self.assertEqual((r.code, r.effects), (2, []))
        self.assertIn("error: a `wk new x` is making it on lin: wait for it to end\n", r.err)
        self.assertEqual(w.wk("rm", "x", "--yes", "--force").code, 0)
        self.assertEqual(w.machines["lin"].listdir("/home/u/wk/ws"), [])

    def test_a_name_the_server_does_not_hold_is_refused(self):
        r = self.w.wk("rm", "y", "--yes")
        self.assertEqual((r.code, r.err, r.effects), (1, "error: no workspace named y on lin: `wk ls` lists them\n", []))

    def test_the_name_is_released_last_and_the_controllers_record_is_left_without_it(self):
        r = self.w.wk("rm", "x", "--yes")
        self.assertEqual(r.effects[-1], RELEASE)
        self.assertEqual(self.w.machines["vault"].listdir("/home/u/wk/ws"), [])

    def test_a_name_another_server_holds_is_left_with_a_warning(self):
        self.w.reserve("x", "mac")
        r = self.w.wk("rm", "x", "--yes")
        self.assertEqual((r.code, r.effects[-1]), (0, RELEASE))
        self.assertIn("warning: the name x is mac's, so it is left as it is\n", r.err)
        self.assertEqual(self.w.machines["vault"].files["/home/u/wk/ws/x"], "mac")

    def test_a_workspace_made_with_no_reservation_is_removed_and_nothing_is_released(self):
        del self.w.machines["vault"].files["/home/u/wk/ws/x"]
        r = self.w.wk("rm", "x", "--yes")
        self.assertEqual((r.code, r.effects, r.err), (0, WIPE + [RELEASE], "==> removed workspace x from lin\n"))

    def test_a_controller_that_does_not_answer_the_release_is_a_barrier_after_the_removal(self):
        self.w.machines["vault"].down = True
        r = self.w.wk("rm", "x", "--yes")
        self.assertEqual((r.code, r.effects), (4, WIPE))
        self.assertIn("error: the controller, vault, did not answer (the fake is down)\n    so the name x is still reserved: "
                      "`wk rm x` again releases it\n    --force crosses this\n", r.err)
        self.w.machines["vault"].down = False
        again = self.w.wk("rm", "x", "--yes")
        self.assertEqual((again.code, again.effects, again.err), (0, [RELEASE], "==> released the name x\n"))
        self.assertEqual(self.w.machines["vault"].listdir("/home/u/wk/ws"), [])

    def test_a_name_held_here_with_no_workspace_asks_before_it_is_released(self):
        self.w.reserve("y", "lin")
        r = self.w.wk("rm", "y", stdin="n\n", tty=True)
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertIn("release the name y, which lin holds with no workspace? [y/N]", r.err)

    def test_with_no_workspace_and_no_answer_from_the_controller_it_needs_a_person(self):
        self.w.machines["vault"].down = True
        r = self.w.wk("rm", "y", "--yes")
        self.assertEqual((r.code, r.effects), (4, []))
        self.assertIn("error: the controller, vault, did not answer (the fake is down)\n    so which server holds which workspace is unknown", r.err)

    def test_killed_after_any_effect_and_typed_again_it_converges(self):
        converges(self, make, "rm", "x", "--yes")

    def test_the_dry_run_is_the_plan(self):
        dry_run_is_the_plan(self, make, "rm", "x", "--yes")


class TestSeveral(unittest.TestCase):
    """`wk rm a b 'ab-*'`: one question for all of them, on their server; typed off a server, each server for its own."""

    def setUp(self):
        self.w = World(here="lin")
        for name in ("ab-1", "ab-2", "fix"):
            self.w.workspace(name)
        self.w.workspace("old", on="mac")

    def left(self, on="lin"):
        return self.w.machines[on].listdir("/home/u/wk/ws")

    def test_one_question_names_each_and_a_yes_removes_them_all_in_order(self):
        self.w.reserve("gone", "lin")
        r = self.w.wk("rm", "fix", "ab-*", "gone", stdin="y\n", tty=True)
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("on lin, this removes:\n  workspace fix, with its checkout and its build\n  workspace ab-1, with its checkout and its build\n"
                      "  workspace ab-2, with its checkout and its build\n  the name gone, which lin holds with no workspace\n"
                      "remove these 4? [y/N] ", r.err)
        self.assertEqual(r.err.count("[y/N]"), 1)
        self.assertEqual([e for e in r.effects if e.startswith("[vault]")], ["[vault] DELETE /ws/%s" % n for n in ("fix", "ab-1", "ab-2", "gone")])
        self.assertEqual(self.left(), [])

    def test_a_no_changes_nothing(self):
        r = self.w.wk("rm", "ab-*", stdin="n\n", tty=True)
        self.assertEqual((r.code, r.effects, self.left()), (1, [], ["ab-1", "ab-2", "fix"]))

    def test_a_pattern_matches_this_servers_workspaces_alone_and_one_matching_none_is_refused(self):
        r = self.w.wk("rm", "*", "--yes")
        self.assertEqual((r.code, self.left(), self.left("mac")), (0, [], ["old"]))
        r = self.w.wk("rm", "zz-*", "--yes")
        self.assertEqual((r.code, r.err, r.effects), (1, "error: no workspace matches zz-*: `wk ls` lists them\n", []))

    def test_one_busy_or_unknown_refuses_them_all_before_anything_is_removed(self):
        self.w.tasks("lin").tasks.append(seams.Task(0, "ab-2:build", "build", seams.RUNNING, "make"))
        r = self.w.wk("rm", "ab-*", "fix", "--yes")
        self.assertEqual((r.code, r.effects), (2, []))
        self.assertIn("error: workspace ab-2 has a running task (ab-2:build)", r.err)
        r = self.w.wk("rm", "fix", "nope", "--yes")
        self.assertEqual((r.code, r.err, r.effects), (1, "error: no workspace named nope on lin: `wk ls` lists them\n", []))

    def test_typed_off_a_server_each_server_is_typed_its_own_and_a_pattern_matches_every_name_the_controller_holds(self):
        r = self.w.wk("rm", "old", "ab-*", "--yes", on="desk")
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual([c for c in r.calls if " wk " in c], ["[mac] wk --yes rm old", "[lin] wk --yes rm ab-1 ab-2"])
        self.assertEqual((self.left(), self.left("mac")), (["fix"], []))

    def test_typed_off_a_server_a_name_no_server_holds_is_refused_before_any_is_typed(self):
        r = self.w.wk("rm", "fix", "nope", "--yes", on="desk")
        self.assertEqual((r.code, r.err, r.effects), (1, "error: no server holds a workspace named nope: `wk ls` lists them\n", []))


class TestNothingStaysBehind(unittest.TestCase):
    """A removed workspace leaves no task, no log and nothing of Claude Code's: nothing accumulates."""

    def setUp(self):
        self.w = make()
        self.w.workspace("y")
        self.lin = self.w.machines["lin"]
        tasks = self.w.tasks("lin")
        for label in ("x:build:jsc-release", "y:build:jsc-release", "x:test:jsc-release"):
            tasks.finish(tasks.add(["true"], label), 0, "log")
        self.w.clock.sleep(15 * 60)     # past a benchmark's longest rest
        self.lin.files.update({"/home/u/.claude/projects/-home-u-wk-ws-x-src/s.jsonl": "{}",
                               "/home/u/.claude/projects/-home-u-wk-ws-y-src/s.jsonl": "{}",
                               "/home/u/.claude.json": '{"projects": {"/home/u/wk/ws/x/src": {}, "/home/u/wk/ws/y/src": {}}}'})

    def test_its_ended_tasks_and_claudes_sessions_and_answers_go_and_another_workspaces_stay(self):
        r = self.w.wk("rm", "x", "--yes")
        self.assertEqual(r.code, 0)
        self.assertIn("[lin] task forget 0 2", r.effects)
        self.assertEqual([t.label for t in self.w.tasks("lin").status()], ["y:build:jsc-release"])
        self.assertEqual(sorted(p for p in self.lin.files if "/.claude/projects/" in p), ["/home/u/.claude/projects/-home-u-wk-ws-y-src/s.jsonl"])
        self.assertIn("/home/u/wk/ws/y/src", self.lin.files["/home/u/.claude.json"])
        self.assertNotIn("/home/u/wk/ws/x/src", self.lin.files["/home/u/.claude.json"])

    def test_wk_gc_takes_the_ended_tasks_of_a_workspace_that_is_gone_and_keeps_another_workspaces(self):
        self.lin.remove("/home/u/wk/ws/x")
        r = self.w.wk("gc", "--yes")
        self.assertEqual(r.code, 0)
        self.assertIn("tasks x", r.out)
        self.assertIn("[lin] task forget 0 2", r.effects)
        self.assertEqual([t.label for t in self.w.tasks("lin").status()], ["y:build:jsc-release"])

    def test_a_build_the_rest_guard_still_counts_stays_in_the_list_and_the_rest_guard_reads_it_until_gc_takes_it_after(self):
        tasks = self.w.tasks("lin")
        tasks.finish(tasks.add(["true"], "x:build:jsc-release", group="build"), 0, "log")
        tasks.finish(tasks.add(["true"], "x:run:jsc-release"), 0, "log")
        self.w.clock.sleep(60)
        r = self.w.wk("rm", "x", "--yes")
        self.assertEqual(r.code, 0)
        self.assertIn("[lin] task forget 0 2 4", r.effects)
        self.assertEqual([t.label for t in tasks.status()], ["y:build:jsc-release", "x:build:jsc-release"])
        rest = guards.rest(guards.context(self.w.inv("lin"), self.w.confs["lin"]))
        self.assertEqual(rest.detail, "1 min since x:build:jsc-release ended, and a benchmark rests 8 min after a jsc build")
        self.assertNotIn("tasks x", self.w.wk("gc", "--yes").out)
        self.w.clock.sleep(14 * 60)
        r = self.w.wk("gc", "--yes")
        self.assertIn("[lin] task forget 3", r.effects)
        self.assertEqual([t.label for t in tasks.status()], ["y:build:jsc-release"])


class TestWhatARemovalWouldLose(unittest.TestCase):
    """`wk rm`'s one question names the files not committed and the commits on no remote, for any workspace."""

    def setUp(self):
        self.w = make()
        self.lin = self.w.machines["lin"]

    def lose(self, status="", log=""):
        self.lin.on(("git", "-C", SRC, "status"), status)
        self.lin.on(("git", "-C", SRC, "log"), log)

    def test_the_question_names_them_and_is_still_the_one_question(self):
        self.lose(" M a.js\n?? notes.txt\n", "HEAD -> topic\n\nother, tag: v1\n")
        r = self.w.wk("rm", "x", stdin="n\n", tty=True)
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertEqual(r.err, "remove workspace x on lin, with its checkout and its build, and with them 2 files not committed and "
                                "3 commits on no remote (other, topic)? [y/N] error: declined: nothing is changed\n")
        self.assertEqual(r.calls, ["[lin] git -C %s status --porcelain" % SRC, "[lin] git -C %s log HEAD --branches --not --remotes --format=%%D" % SRC])

    def test_one_of_each_and_commits_on_no_branch_are_said_in_the_singular_and_without_a_name(self):
        self.lose("?? notes.txt\n", "HEAD\n")
        self.assertIn("and with them 1 file not committed and 1 commit on no remote? [y/N]", self.w.wk("rm", "x", stdin="n\n", tty=True).err)
        self.lose("", "HEAD -> main\n")
        self.assertIn("its build, and with them 1 commit on no remote (main)? [y/N]", self.w.wk("rm", "x", stdin="n\n", tty=True).err)

    def test_answered_yes_beforehand_it_is_removed_and_the_last_line_says_what_went_with_it(self):
        self.lose(" M a.js\n")
        r = self.w.wk("rm", "x", "--yes")
        self.assertEqual((r.code, r.effects, r.err), (0, WIPE + [RELEASE], "==> removed workspace x from lin, with 1 file not committed\n"))

    def test_without_a_terminal_the_refusal_names_them_too(self):
        self.lose(" M a.js\n")
        r = self.w.wk("rm", "x")
        self.assertEqual((r.code, r.effects), (4, []))
        self.assertIn("and with them 1 file not committed? -- not asked: there is no terminal", r.err)

    def test_a_checkout_git_cannot_read_is_said_and_removed_all_the_same(self):
        self.lin.on(("git", "-C", SRC, "status"), Result(128, "", "fatal: not a git repository\n"))
        r = self.w.wk("rm", "x", stdin="y\n", tty=True)
        self.assertEqual((r.code, r.effects), (0, WIPE + [RELEASE]))
        self.assertIn("its build, and with them a checkout git cannot read? [y/N]", r.err)

    def test_a_workspace_with_no_checkout_asks_git_nothing(self):
        self.lin.files = {"/home/u/wk/ws/x/.making": ""}
        r = self.w.wk("rm", "x", "--yes")
        self.assertEqual((r.code, [c for c in r.calls if " git " in c]), (0, []))

    def test_a_workspace_of_another_repository_is_asked_the_same(self):
        self.w.workspace("x", origin="https://github.com/justinmichaud/jspi-tests.git")
        self.lose("", "HEAD -> main\n\n")
        self.assertIn("and with them 2 commits on no remote (main)? [y/N]", self.w.wk("rm", "x", stdin="n\n", tty=True).err)


class TestWhatARemovalWouldLoseWithTheRealGit(unittest.TestCase):
    """The two readings as git itself answers them, in a clone of a repository with one commit."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.m, self.there, self.ws = Local(), tmp.name + "/there", seams.Workspace("x", "lin", tmp.name + "/ws/x", "plain", seams.READY)
        self.src = self.ws.path + "/src"
        self.git("init", "--quiet", "--initial-branch=main", self.there)
        self.commit(self.there, "one")
        self.git("clone", "--quiet", self.there, self.src)

    def git(self, *words):
        r = self.m.run(["git"] + list(words))
        self.assertEqual(r.rc, 0, r.err)

    def commit(self, where, subject):
        self.git("-C", where, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "--quiet", "--allow-empty", "-m", subject)

    def test_a_fresh_clone_loses_nothing(self):
        self.assertEqual(lifecycle.unsaved(self.m, self.ws), "")

    def test_changed_and_untracked_files_and_commits_on_a_branch_on_a_second_and_on_none_are_counted_and_the_branches_named(self):
        with open(self.src + "/notes.txt", "w") as f:
            f.write("mine\n")
        self.assertEqual(lifecycle.unsaved(self.m, self.ws), "1 file not committed")
        self.commit(self.src, "two")
        self.commit(self.src, "three")
        self.git("-C", self.src, "branch", "topic", "HEAD~1")
        self.assertEqual(lifecycle.unsaved(self.m, self.ws), "1 file not committed and 2 commits on no remote (main, topic)")
        self.git("-C", self.src, "checkout", "--quiet", "--detach")
        self.commit(self.src, "on no branch")
        self.assertEqual(lifecycle.unsaved(self.m, self.ws), "1 file not committed and 3 commits on no remote (main, topic)")

    def test_a_commit_a_remote_branch_holds_is_not_counted_and_a_tag_is_not_a_branch(self):
        self.commit(self.src, "two")
        self.git("-C", self.src, "tag", "v2")
        self.assertEqual(lifecycle.unsaved(self.m, self.ws), "1 commit on no remote (main)")
        self.git("-C", self.src, "update-ref", "refs/remotes/origin/pushed", "HEAD")
        self.assertEqual(lifecycle.unsaved(self.m, self.ws), "")

    def test_a_directory_that_is_no_repository_is_a_checkout_git_cannot_read(self):
        with open(self.src + "/.git/HEAD", "w") as f:
            f.write("nothing\n")
        self.assertEqual(lifecycle.unsaved(self.m, self.ws), "a checkout git cannot read")

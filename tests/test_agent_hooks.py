import json
import os
import json
import unittest

from tests import ROOT, agent_toy
from tests.world import World
from wk.agent import hooks, session
from wk.core.machine import Result

HOME = "/home/u/wk"
FILES = os.path.join(ROOT, "ansible", "roles", "agents")
FIX = "wk machine setup lin, typed on vault"


def make(node="v22.19.0\n"):
    w = World(commands=[agent_toy])
    w.machines["lin"].on(("node", "--version"), node)
    return w


def installed(w, home=HOME):
    """What the playbook's agents role leaves on lin."""
    w.machines["lin"].files.update(dict({session.claude_bin(home): "claude", session.pi_bin(home): "pi", "/home/u/.claude/CLAUDE.md": "",
                                         "/home/u/.claude/settings.json": "{}"}))


class TestDoctor(unittest.TestCase):
    def rows(self, w, *words, **how):
        return [line.split(" | ") for line in w.wk("agentdoctor", *words, **how).out.splitlines()]

    def test_a_fresh_server_misses_everything_and_each_row_names_setup(self):
        self.assertEqual(self.rows(make(), "lin"), [
            ["claude", "missing", "no Claude Code 2.1.308 in the cache", FIX],
            ["node", "ok", "v22.19.0", ""],
            ["pi", "missing", "no pi in the cache", FIX],
            ["agent config", "missing", "CLAUDE.md or settings.json is absent from ~/.claude", FIX]])

    def test_after_the_agents_role_every_row_is_ok(self):
        w = make()
        installed(w)
        self.assertEqual([row[1:] for row in self.rows(w, "lin")], [["ok", "", ""], ["ok", "v22.19.0", ""]] + [["ok", "", ""]] * 2)

    def test_node_is_missing_when_absent_or_old_and_unknown_when_its_version_cannot_be_read(self):
        fix = "install node >= 22.19 and npm on lin, then: wk machine setup lin, typed on vault"
        for node, row in ((Result(127), ["node", "missing", "no node runs", fix]), ("v20.1.0\n", ["node", "missing", "node v20.1.0 is older than 22.19", fix]),
                          ("?\n", ["node", "unknown", "node --version printed '?'", fix])):
            self.assertEqual(self.rows(make(node=node), "lin")[1], row)
        self.assertEqual(self.rows(make(node="v24.7.0\n"), "lin")[1][1], "ok")

    def test_on_the_server_itself_the_rows_are_about_its_own_wk_home(self):
        w = make()
        installed(w, "/srv/wk")
        self.assertEqual([row[1] for row in self.rows(w, "lin", on="lin", env={"WK_HOME": "/srv/wk"})], ["ok", "ok", "ok", "ok"])

    def test_a_workspace_has_no_row_of_its_own(self):
        w = make()
        w.workspace("x", on="lin")
        self.assertEqual(self.rows(w, "lin", "x"), [])

    def test_gc_keeps_the_pinned_claude_and_pi_and_reclaims_an_earlier_claude(self):
        self.assertEqual(hooks.pins(None, None), ["agents/claude/2.1.308", "agents/pi"])


class TestWhatTheRoleInstalls(unittest.TestCase):
    def read(self, *path):
        with open(os.path.join(FILES, *path)) as f:
            return f.read()

    def test_the_settings_allow_the_shell_and_the_network_and_answer_the_dangerous_mode_dialog(self):
        doc = json.loads(self.read("templates", "settings.json.j2"))
        self.assertEqual(doc["permissions"]["allow"][:3], ["Bash(*)", "WebSearch", "WebFetch"])
        self.assertNotIn("deny", doc["permissions"])
        self.assertEqual(doc["skipDangerousModePermissionPrompt"], True)

    def test_the_agents_instructions_name_the_wk_commands(self):
        text = self.read("files", "CLAUDE.md")
        for said in ("wk build $WK_WORKSPACE <preset>", "wk run $WK_WORKSPACE -- <args>", "wk test $WK_WORKSPACE -- <tests>",
                     "wk status $WK_WORKSPACE", "Commit freely", "`git push`, `git-webkit` and `gh` work", "The network is not restricted."):
            self.assertIn(said, text)


class TestGc(unittest.TestCase):
    """Claude Code's sessions and answers of a workspace that is gone are reclaimed; a present one's are kept."""

    def test_a_removed_workspaces_are_listed_and_reclaimed_and_a_present_ones_kept(self):
        from tests.world import World
        w = World(here="lin")
        w.workspace("x")
        lin = w.machines["lin"]
        lin.files.update({"/home/u/.claude/projects/-home-u-wk-ws-x-src/s.jsonl": "{}",
                          "/home/u/.claude/projects/-home-u-wk-ws-old-one-src/s.jsonl": "{}",
                          "/home/u/.claude/projects/-home-u-elsewhere/s.jsonl": "{}",
                          "/home/u/.claude.json": '{"projects": {"/home/u/wk/ws/x/src": {}, "/home/u/wk/ws/gone/src": {}, "/home/u/other": {}}}'})
        rows = hooks.gc(w.inv("lin"), w.confs["lin"])
        self.assertEqual([r.name for r in rows], ["claude gone", "claude old-one"])
        for r in rows:
            r.reclaim()
        self.assertEqual(sorted(p for p in lin.files if "/.claude/projects/" in p),
                         ["/home/u/.claude/projects/-home-u-elsewhere/s.jsonl", "/home/u/.claude/projects/-home-u-wk-ws-x-src/s.jsonl"])
        self.assertEqual(sorted(json.loads(lin.files["/home/u/.claude.json"])["projects"]), ["/home/u/other", "/home/u/wk/ws/x/src"])

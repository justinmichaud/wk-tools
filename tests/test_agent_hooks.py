import json
import os
import json
import unittest

from tests import ROOT, agent_toy
from tests.world import World
from wk.agent import hooks, session
from wk.core.vars import VARS

HOME = "/home/u/wk"
FILES = os.path.join(ROOT, "ansible", "roles", "agents")
FIX = "wk machine setup lin, typed on vault"


NODE = "/cache/node-%s/bin/node" % VARS["wk_node"]


def make():
    return World(commands=[agent_toy])


def installed(w, home=HOME):
    """What the playbook's agents role leaves on lin."""
    w.machines["lin"].files.update(dict({session.claude_bin(home): "claude", home + NODE: "node", session.pi_bin(home): "pi",
                                         "/home/u/.claude/CLAUDE.md": "", "/home/u/.claude/settings.json": "{}"}))


class TestDoctor(unittest.TestCase):
    def rows(self, w, *words, **how):
        return [line.split(" | ") for line in w.wk("agentdoctor", *words, **how).out.splitlines()]

    def test_a_fresh_server_misses_everything_and_each_row_names_setup(self):
        self.assertEqual(self.rows(make(), "lin"), [
            ["claude", "missing", "no Claude Code 2.1.308 in the cache", FIX],
            ["node", "missing", "no node %s in the cache" % VARS["wk_node"], FIX],
            ["pi", "missing", "no pi in the cache", FIX],
            ["agent config", "missing", "CLAUDE.md or settings.json is absent from ~/.claude", FIX]])

    def test_after_the_agents_role_every_row_is_ok(self):
        w = make()
        installed(w)
        self.assertEqual([row[1:] for row in self.rows(w, "lin")], [["ok", "", ""]] * 4)

    def test_the_node_row_is_the_pinned_node_in_the_cache_whatever_node_the_server_has_of_its_own(self):
        w = make()
        installed(w)
        lin = w.machines["lin"]
        lin.on(("node", "--version"), "v24.7.0\n")
        lin.files[HOME + "/cache/node-22.19.0/bin/node"] = lin.files.pop(HOME + NODE)
        self.assertEqual(self.rows(w, "lin")[1], ["node", "missing", "no node %s in the cache" % VARS["wk_node"], FIX])
        self.assertEqual([call.argv for call in lin.calls if call.argv[0] == "node"], [])

    def test_on_the_server_itself_the_rows_are_about_its_own_wk_home(self):
        w = make()
        installed(w, "/srv/wk")
        self.assertEqual([row[1] for row in self.rows(w, "lin", on="lin", env={"WK_HOME": "/srv/wk"})], ["ok", "ok", "ok", "ok"])

    def test_a_workspace_has_no_row_of_its_own(self):
        w = make()
        w.workspace("x", on="lin")
        self.assertEqual(self.rows(w, "lin", "x"), [])

    def test_gc_keeps_the_pinned_claude_on_every_kind_of_machine_and_node_and_pi_on_a_server(self):
        w = make()
        self.assertEqual([hooks.pins(None, w.confs[name]) for name in ("lin", "mac")], [["agents/claude/2.1.308", "agents/pi", "node-" + VARS["wk_node"]]] * 2)
        self.assertEqual([hooks.pins(None, w.confs[name]) for name in ("desk", "vault")], [["agents/claude/2.1.308"]] * 2)


class TestWhatTheRoleInstalls(unittest.TestCase):
    def read(self, *path):
        with open(os.path.join(FILES, *path)) as f:
            return f.read()

    def test_the_settings_allow_the_shell_and_the_network_and_answer_the_dangerous_mode_dialog(self):
        doc = json.loads(self.read("templates", "settings.json.j2"))
        self.assertEqual(doc["permissions"]["allow"][:3], ["Bash(*)", "WebSearch", "WebFetch"])
        self.assertNotIn("deny", doc["permissions"])
        self.assertEqual(doc["skipDangerousModePermissionPrompt"], True)
        self.assertEqual(doc["remoteControlAtStartup"], True)

    def test_the_agents_instructions_name_the_wk_commands(self):
        text = self.read("files", "CLAUDE.md")
        for said in ("wk build $WK_WORKSPACE <preset>", "wk run $WK_WORKSPACE -- <args>", "wk test $WK_WORKSPACE -- <tests>",
                     "wk status $WK_WORKSPACE", "Commit freely", "You hold no GitHub or Bugzilla login", "The network is not restricted."):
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

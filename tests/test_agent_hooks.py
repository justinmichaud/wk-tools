import importlib
import os
import json
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest

from tests import REAL_PATH, ROOT, agent_toy
from tests.world import World
import wk.cmd
from wk import webkit
from wk.agent import hooks, session
from wk.core import decl, dispatch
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
            ["pi", "missing", "no pi %s in the cache" % VARS["wk_pi_version"], FIX],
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
        self.assertEqual([hooks.pins(None, w.confs[name]) for name in ("lin", "mac")], [["agents/claude/2.1.308", "agents/pi/" + VARS["wk_pi_version"], "node-" + VARS["wk_node"]]] * 2)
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

    def test_live_pi_is_installed_at_its_pin_by_the_pinned_npm_once_and_a_new_pin_is_installed_beside_it(self):
        """The role's main.yml, run by a real Ansible on this machine, where the pinned Claude Code and node already are
        and the pinned node's `npm` is a script of the test's, which says what it was asked and leaves pi's launcher."""
        ansible = shutil.which("ansible-playbook", path=REAL_PATH)
        if not ansible:
            self.skipTest("live: ansible-playbook is not installed on this machine")
        with tempfile.TemporaryDirectory() as tmp:
            self.addCleanup(shutil.rmtree, os.environ["HOME"] + "/.claude", True)
            home = tmp + "/wk"
            for path, text in ((session.claude_bin(home), ""), (session.node_bin(home) + "/node", ""),
                               (session.node_bin(home) + "/npm", '#!/bin/sh\necho "$(command -v node): $*" >> %s/asked\n'
                                                                 'mkdir -p "$4/node_modules/.bin" && touch "$4/node_modules/.bin/pi"\n' % tmp)):
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w") as f:
                    f.write(text)
                os.chmod(path, 0o755)
            with open(tmp + "/play.yml", "w") as f:
                f.write("- hosts: localhost\n  connection: local\n  gather_facts: false\n  tasks:\n"
                        "    - ansible.builtin.setup:\n        gather_subset: [min]\n"
                        "    - ansible.builtin.include_role:\n        name: agents\n")
            with open(tmp + "/vars.json", "w") as f:
                json.dump({"wk_home": home, "wk_path": REAL_PATH}, f)

            def play(*extra):
                r = subprocess.run([ansible, "-i", "localhost,", "-e", "@" + ROOT + "/ansible/group_vars/all.json", "-e", "@" + tmp + "/vars.json",
                                    "-e", "ansible_python_interpreter={{ ansible_playbook_python }}", *extra, tmp + "/play.yml"],
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=tmp,
                                   env=dict(os.environ, PATH=REAL_PATH, ANSIBLE_ROLES_PATH=ROOT + "/ansible/roles",
                                            ANSIBLE_LOCAL_TEMP=tmp + "/local", ANSIBLE_REMOTE_TEMP=tmp + "/remote"))
                self.assertEqual(r.returncode, 0, r.stdout.decode())
                with open(tmp + "/asked") as f:
                    return r.stdout.decode(), f.read().splitlines()

            asked = "%s/node: install --ignore-scripts --prefix %s/cache/agents/pi/%%s %s@%%s" % (session.node_bin(home), home, VARS["wk_pi_package"])
            pinned = asked % ((VARS["wk_pi_version"],) * 2)
            self.assertEqual((play()[1], os.path.exists(session.pi_bin(home))), ([pinned], True))
            out, said = play()
            self.assertEqual(("changed=0" in out, said), (True, [pinned]), out)
            self.assertEqual(play("-e", "wk_pi_version=9.9.9")[1], [pinned, asked % ("9.9.9", "9.9.9")])
            self.assertEqual(sorted(os.listdir(home + "/cache/agents/pi")), sorted([VARS["wk_pi_version"], "9.9.9"]))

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


class TestTheInstructions(unittest.TestCase):
    """What the agents' CLAUDE.md tells an agent to type is what wk takes, in a workspace of WebKit and of another repository."""

    def setUp(self):
        with open(os.path.join(FILES, "files", "CLAUDE.md")) as f:
            self.text = f.read()

    def test_every_wk_line_it_gives_is_a_command_wk_parses(self):
        commands = dispatch.discover(wk.cmd)
        lines = [line.split("#")[0].strip() for block in re.findall(r"```\n(.*?)```", self.text, re.S) for line in block.splitlines()]
        self.assertEqual(len(lines), 9)
        for line in lines:
            words = shlex.split(line.replace("$WK_WORKSPACE", "x"))
            head, _, tail = (words[1:words.index("--")], True, words[words.index("--") + 1:]) if "--" in words else (words[1:], False, None)
            command = importlib.import_module(commands[(head[0],)]).COMMAND
            self.assertEqual(decl.parse(command, head[1:], tail).ws, "x", line)

    def test_the_commands_it_says_another_repository_is_refused_are_refused_there(self):
        w = World(here="lin")
        w.workspace("x", origin="https://github.com/justinmichaud/jspi-tests.git")
        named = re.search(r"((?:`wk \w+`(?:, | and )?)+) are WebKit's and are refused here", self.text).group(1)
        self.assertEqual(re.findall(r"`wk (\w+)`", named), ["build", "run", "samply", "test"])
        for command in re.findall(r"`wk (\w+)`", named):
            self.assertIn("is for WebKit's alone", w.wk(command, "x").err)

    def test_the_paths_it_gives_for_a_jsc_another_workspace_built_are_where_wk_run_finds_it(self):
        linux = webkit.run_argv(webkit.resolve("jsc-release", "linux"), "/ws/y/build", [])
        mac = webkit.run_argv(webkit.resolve("jsc-release", "mac"), "/ws/y/build", [])
        self.assertIn('exec "$0/bin/jsc"', linux[2])
        for jsc in (linux[3] + "/bin/jsc", mac[2]):
            self.assertIn("`~/wk/ws/<that workspace>/%s`" % jsc[len("/ws/y/"):], self.text)

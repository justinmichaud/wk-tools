"""`wk machine check` is a front to Ansible: its refusals and the `ansible-playbook` line that runs ansible/check.yml.
One step of the playbook is run for real here, and all of it is parsed by a real Ansible where there is one; it reaches no machine."""

import ast
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

from tests import REAL_PATH, ROOT
from tests.provision import checkout, controller
from tests.world import World
from wk.core.machine import Result
from wk.core.vars import VARS
from wk.workspace import repo

CONFS = {"desk": "kind=workstation", "lin": "kind=linux\nuser=jm", "mac": "kind=mac", "vault": "kind=controller"}
CHECK = [ROOT + "/ansible/check.yml"]


def make():
    w = World(here="vault", confs=CONFS)
    checkout(w.machines["vault"])
    controller(w.machines["vault"])
    w.machines["vault"].on(("ansible-playbook", "-i"), "")
    return w


def played(run):
    return [line[len("[vault] "):].split() for line in run.calls if line.startswith("[vault] ansible-playbook -i")]


def playbook():
    with open(CHECK[0]) as f:
        return f.read()


class TestMachineCheck(unittest.TestCase):
    def setUp(self):
        self.w = make()

    def test_it_is_one_ansible_playbook_of_check_yml_limited_to_the_server_whose_exit_code_it_returns(self):
        line = ["ansible-playbook", "-i", ROOT + "/ansible/inventory.py", "--limit", "mac"] + CHECK
        r = self.w.wk("machine", "check", "mac")
        self.assertEqual((r.code, played(r), r.effects), (0, [line], ["[vault] write /home/u/wk/logs/check-mac.log", "[vault] " + " ".join(line)]))
        self.w.machines["vault"].on(("ansible-playbook", "-i"), Result(2))
        self.assertEqual(self.w.wk("machine", "check", "lin").code, 2)

    def test_a_dry_run_is_ansibles_check_mode_with_diffs_and_is_run(self):
        r = self.w.wk("machine", "check", "lin", "--dry-run")
        self.assertEqual((r.code, played(r), r.effects),
                         (0, [["ansible-playbook", "-i", ROOT + "/ansible/inventory.py", "--limit", "lin", "--check", "--diff"] + CHECK], []))

    def test_only_a_server_is_checked(self):
        for name, said in (("vault", "vault holds no workspace: it is the controller"), ("desk", "desk holds no workspace: it is a workstation"),
                           ("nope", "no machine named nope: machines/ has desk, lin, mac, vault")):
            r = self.w.wk("machine", "check", name)
            self.assertEqual((r.code, r.calls), (1, []))
            self.assertIn("error: " + said, r.err)

    def test_it_is_typed_on_the_controller(self):
        r = self.w.wk("machine", "check", "lin", on="lin")
        self.assertIn("error: wk machine check runs on the controller (vault), and this is lin", r.err)

    def test_a_controller_without_ansible_is_refused_naming_how_to_install_it(self):
        self.w.machines["vault"].on(("ansible-playbook", "--version"), Result(127, "", "not found\n"))
        r = self.w.wk("machine", "check", "lin")
        self.assertEqual((r.code, r.effects), (4, []))
        self.assertIn("sudo apt install ansible", r.err)


class TestFrom(unittest.TestCase):
    def test_from_a_workstation_the_play_is_told_where_to_type(self):
        r = make().wk("machine", "check", "lin", "--from", "desk")
        self.assertEqual(played(r), [["ansible-playbook", "-i", ROOT + "/ansible/inventory.py", "--limit", "lin", "-e", "wk_check_from=desk"] + CHECK])

    def test_from_a_machine_that_is_not_a_workstation_is_refused(self):
        r = make().wk("machine", "check", "lin", "--from", "mac")
        self.assertEqual((r.code, r.err, played(r)), (1, "error: mac is a Mac server, and a check is typed from a workstation\n", []))


class TestThePlaybook(unittest.TestCase):
    def step(self, name):
        text = playbook()
        start = text.index("- name: " + name)
        return text[start:text.index("\n        - name: ", start)]

    def test_the_workstations_claude_step_run_for_real_answers_only_from_wks_launcher_with_no_login_at_rest(self):
        """The step's own line, in a login shell whose HOME is the test's and whose ~/.profile is the link the wk role
        makes, with a `claude` of the test's in wk's bin and another in ~/.local/bin."""
        script = re.search(r"\n +- '(test .*)'\n", self.step("claude on the workstation answers")).group(1)
        profile = os.path.join(ROOT, "ansible", "roles", "wk", "files", "shell", "profile")
        with tempfile.TemporaryDirectory() as home:
            for directory in ("wk/bin", ".local/bin"):
                os.makedirs(os.path.join(home, directory))
                with open(os.path.join(home, directory, "claude"), "w") as f:
                    f.write('#!/bin/sh\necho "$0 $*"\n')
                os.chmod(os.path.join(home, directory, "claude"), 0o755)

            def typed(link):
                if os.path.lexists(home + "/.profile"):
                    os.remove(home + "/.profile")
                if link:
                    os.symlink(profile, home + "/.profile")
                else:
                    with open(home + "/.profile", "w") as f:
                        f.write('export PATH=%s/.local/bin:%s/wk/bin:"$PATH"\n' % (home, home))
                r = subprocess.run(["sh", "-lc", script, "claude", "-p", "Reply with exactly: OK"], capture_output=True, text=True,
                                   env={"HOME": home, "PATH": "/usr/bin:/bin"})
                return r.returncode, r.stdout

            self.assertEqual(typed(True), (0, "%s/wk/bin/claude -p Reply with exactly: OK\n" % home))
            self.assertEqual(typed(False), (1, ""))
            os.makedirs(home + "/.claude")
            with open(home + "/.claude/.credentials.json", "w") as f:
                f.write("a login\n")
            self.assertEqual(typed(True), (1, ""))
    def test_the_steps_typed_by_hand_run_for_real_reach_upstreams_script_and_wks_pueue_and_fail_when_they_do(self):
        """The steps' own scripts, with a script of the test's where upstream's is and a pueue of the test's in wk's cache."""
        text = playbook()
        tests = re.search(r"\n    wk_check_tests: '(.*)'\n", text).group(1)
        by_hand = re.search(r"""\n    wk_check_by_hand: "\{\{ (\[.*\]) if 'mac' in group_names else (\[.*\]) \}\}"\n""", text)
        pueue = re.search(r"""\n +wk_script: '(exec .*/pueue" .*)'\n""", self.step("By hand, pueue answers")).group(1)
        self.assertIn("""wk_args: "{{ ['wk', 'enter', wk_check_ws, '--', 'sh', '-c', wk_check_tests] + wk_check_by_hand }}\"""",
                      self.step("By hand, upstream's script runs"))
        self.assertIn('wk_args: ["{{ wk_pueue_version }}"]', self.step("By hand, pueue answers"))
        said = '#!/bin/sh\necho "$0 $* ${WEBKIT_OUTPUTDIR-}"\nexit %d\n'
        with tempfile.TemporaryDirectory() as home:
            home = os.path.realpath(home)
            src, cache = home + "/wk/ws/w/src", home + "/wk/cache/pueue-9.9"
            tools = (src + "/Tools/Scripts/run-javascriptcore-tests", cache + "/pueue")

            def answering(code):
                for tool in tools:
                    os.makedirs(os.path.dirname(tool), exist_ok=True)
                    with open(tool, "w") as f:
                        f.write(said % code)
                    os.chmod(tool, 0o755)

            def typed(script, args, cwd):
                r = subprocess.run(["sh", "-c", script] + args, capture_output=True, text=True, cwd=cwd, env={"HOME": home, "PATH": "/usr/bin:/bin"})
                return r.returncode, r.stdout

            answering(0)
            for words, products in ((ast.literal_eval(by_hand.group(1)), "Release/Release"), (ast.literal_eval(by_hand.group(2)), "JSCOnly/Release")):
                self.assertEqual(typed(tests, words, src), (0, "Tools/Scripts/run-javascriptcore-tests %s --no-build --jsc-stress --mozilla-tests --filter=stress/array-push.js %s/../build/%s\n"
                                                             % (" ".join(words[1:]), src, products)))
            self.assertEqual(typed(pueue, ["9.9"], home), (0, "%s/pueue --config %s/wk/pueue/pueue.yml status \n" % (cache, home)))
            answering(3)
            self.assertEqual(typed(tests, ["JSCOnly/Release", "--jsc-only", "--release"], src)[0], 3)
            self.assertEqual(typed(pueue, ["9.9"], home)[0], 3)

    def test_the_step_of_a_workspace_of_another_repository_run_for_real_passes_on_what_wk_answers_and_fails_on_each_thing_amiss(self):
        """The step's own script, with a `wk` of the test's that answers as wk does for such a workspace, or with one thing amiss."""
        text = playbook()
        step = text[text.index("- name: It is that repository's checkout"):text.index("- name: Remove the workspace of another repository")]
        script = " ".join(line.strip() for line in re.search(r"wk_script: >-\n(.*?)\n +wk_args:", step, re.S).group(1).splitlines())
        self.assertIn('wk_args: ["{{ wk_check_ws }}-other", "{{ wk_repo }}"]', step)
        self.assertIn('wk_args: [wk, new, "{{ wk_check_ws }}-other", "{{ wk_check_other }}", --force]', text)
        # The address the play types is the ssh one of wk_repo, which wk makes wk_repo again: what the step compares origin with.
        self.assertIn("wk_check_other: \"{{ 'git@' ~ wk_repo.split('/')[2] ~ ':' ~ (wk_repo.split('/')[3:] | join('/')) }}\"\n", text)
        parts = VARS["wk_repo"].split("/")
        self.assertEqual(repo.origin("git@" + parts[2] + ":" + "/".join(parts[3:])), VARS["wk_repo"])
        fake = """#!/bin/sh
echo "$*" >> "$HOME/typed"
case "$1" in
ls) echo "w-other                  lin              container  ${STATE-ready}      ${ORIGIN-https://example.test/o/n.git}";;
enter) shift 3; case "$*" in "git remote get-url origin") echo "${ORIGIN-https://example.test/o/n.git}";; "git remote") printf 'origin\\n%s' "${REMOTES-}";;
       "git push"*) exit "${PUSH-0}";; esac;;
doctor) echo "w-other (workspace on lin)"; echo "${ROWS-}"; echo "  ok       workspace      ready";;
build) test "${BUILD-1}" = 1 && echo "error: w-other is a workspace of o/n, and \\`wk build\\` is for WebKit's alone" >&2; exit "${BUILD-1}";;
status) echo "${TASKS-}";;
sync) exit "${SYNC-0}";;
esac
"""
        with tempfile.TemporaryDirectory() as home:
            os.makedirs(home + "/bin")
            with open(home + "/bin/wk", "w") as f:
                f.write(fake)
            os.chmod(home + "/bin/wk", 0o755)

            def typed(**amiss):
                r = subprocess.run(["sh", "-c", script, "w-other", "https://example.test/o/n.git"], capture_output=True, text=True,
                                   env=dict({"HOME": home, "PATH": home + "/bin:/usr/bin:/bin"}, **amiss))
                return r.returncode

            self.assertEqual(typed(), 0)
            with open(home + "/typed") as f:
                self.assertEqual(f.read().splitlines()[-1], "enter w-other -- git push --dry-run origin HEAD:refs/heads/w-other")
            for amiss in ({"STATE": "broken"}, {"ORIGIN": "https://example.test/another.git"}, {"REMOTES": "fork\n"}, {"SYNC": "1"},
                          {"ROWS": "  MISSING  remotes        origin is absent"}, {"ROWS": "  ok       git-webkit"}, {"BUILD": "0"}, {"BUILD": "2"},
                          {"TASKS": "w-other:build:jsc-release running 3s"}, {"PUSH": "128"}):
                self.assertNotEqual(typed(**amiss), 0, amiss)


class TestLive(unittest.TestCase):
    def test_live_ansible_accepts_the_playbooks_syntax(self):
        ansible = shutil.which("ansible-playbook", path=REAL_PATH)
        if not ansible:
            self.skipTest("live: ansible-playbook is not installed on this machine")
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "inventory.json"), "w") as f:
                json.dump({"linux": {"hosts": {"lin": {}}}, "mac": {"hosts": {"mac": {}}}}, f)
            r = subprocess.run([ansible, "-i", os.path.join(tmp, "inventory.json"), "--syntax-check"] + CHECK,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=tmp, env=dict(os.environ, PATH=REAL_PATH))
        self.assertEqual(r.returncode, 0, r.stdout.decode())

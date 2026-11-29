"""`wk machine check` is a front to Ansible: its refusals and the `ansible-playbook` line that runs ansible/check.yml.
The playbook is read as text here, and parsed by a real Ansible where there is one; it reaches no machine."""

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
        self.assertEqual((r.code, played(r), r.effects), (0, [line], ["[vault] " + " ".join(line)]))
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
    def test_the_steps_are_these_in_this_order(self):
        self.assertEqual(re.findall(r"\n +- name: (.+)", playbook()), [
            "Gather the login's shell", "Name the workspace once", "Make, build, run and test the workspace",
            "Make the workspace", "The workspace is bounded by wk's share of the machine", "Build each preset", "Run a line in jsc",
            "An agent answers through the injector, its session taking a person's credentials away",
            "An agent's shell cannot push", "A person's shell pushes to the fork, as a dry run", "git-webkit has set the checkout up",
            "git pull is GitHub's main", "Take the person's credentials away again", "Run a JSC stress test",
            "The workstation lists the workspace on this server", "wk zed on the workstation opens the checkout on this server",
            "The workstation never suspends by itself", "Remove the workspace", "Nothing of the workspace is left, and nothing is left to reclaim"])

    def test_each_step_is_typed_in_the_servers_login_shell_there_or_through_ssh_from_the_workstation(self):
        text = playbook()
        self.assertIn("""wk_check_line: "{{ [ansible_facts['user_shell'], '-lc', wk_script] + wk_args }}\"""", text)
        self.assertIn("""{{ wk_check_line if not wk_check_from
         else ['ssh', '-o', 'BatchMode=yes', inventory_hostname, wk_check_line | map('quote') | join(' ')] }}""", text)
        self.assertIn("""wk_check_at: "{{ wk_check_from or inventory_hostname }}\"""", text)
        self.assertIn("""      delegate_to: "{{ wk_check_at }}"\n      block:""", text)
        self.assertEqual(text.count('argv: "{{ wk_check_argv }}"'), 13)

    def test_an_agent_answers_its_shell_is_refused_a_push_and_a_persons_is_not(self):
        text = playbook()
        answer, agent, person, take = (text.index("- name: " + n) for n in (
            "An agent answers", "An agent's shell cannot push", "A person's shell pushes", "Take the person's credentials away again"))
        self.assertLess(answer, agent)
        self.assertLess(agent, person)
        self.assertLess(person, take)
        self.assertIn("""wk_args: [wk, ai, claude, "{{ wk_check_ws }}", --, -p, "Reply with exactly: OK"]""", text[answer:agent])
        self.assertIn("failed_when: wk_check_answer.rc != 0 or (wk_check_answer.stdout | regex_replace('\\x1b\\\\[[0-9;?]*[A-Za-z]', '') | trim) != 'OK'",
                      text[answer:agent])
        self.assertIn('wk_script: "{{ wk_check_agent }}"', text[agent:person])
        self.assertIn("failed_when: wk_check_agent_push.rc == 0", text[agent:person])
        self.assertIn("""wk_check_agent: 'WK_AGENT=check exec wk "$@"'""", text)
        self.assertIn("""wk_check_take: [wk, ai, claude, "{{ wk_check_ws }}", --, --version]""", text)

    def test_git_webkit_is_set_up_and_git_pull_is_githubs_main(self):
        text = playbook()
        self.assertIn("failed_when: wk_check_setup.rc != 0 or wk_check_setup.stdout_lines != ['true']", text)
        self.assertIn("""'git pull -q && test "$(git rev-parse HEAD)" = "$(git ls-remote "$0" refs/heads/main | cut -f1)"'""", text)
        self.assertIn('- "{{ wk_project.upstream }}"', text)

    def test_the_workstation_lists_the_workspace_and_would_open_it_in_zed(self):
        text = playbook()
        self.assertEqual(text.count("when: wk_check_from | length > 0"), 3)
        self.assertIn("""argv: [sh, -lc, 'exec wk "$@"', wk, ls]""", text)
        self.assertIn("""argv: [sh, -lc, 'exec wk "$@"', wk, --dry-run, zed, "{{ wk_check_ws }}"]""", text)

    def test_the_workstation_never_suspends_by_itself_in_a_session_or_at_the_login_screen(self):
        text = playbook()
        self.assertIn("for profile in user /usr/share/dconf/profile/gdm; do", text)
        self.assertIn("""failed_when: wk_check_sleep.rc != 0 or wk_check_sleep.stdout_lines != ["'nothing'"] * 4 + ['s "na"']""", text)

    def test_the_presets_are_built_in_turn_and_the_first_that_fails_ends_the_check(self):
        text = playbook()
        self.assertIn("""wk_script: 'for p in "$@"; do wk build "$0" "$p" || exit; done'""", text)
        self.assertIn('wk_args: "{{ [wk_check_ws] + wk_check_presets }}"', text)

    def test_jsc_release_is_checked_everywhere_and_mac_release_on_a_mac(self):
        self.assertIn("""wk_check_presets: "{{ ['jsc-release', 'mac-release'] if 'mac' in group_names else ['jsc-release'] }}\"""", playbook())

    def test_jsc_prints_the_lines_answer_and_one_stress_test_runs(self):
        text = playbook()
        self.assertIn("--, -e, print(1+1)]", text)
        self.assertIn("failed_when: wk_check_run.rc != 0 or wk_check_run.stdout_lines != ['2']", text)
        self.assertIn("--, stress/array-push.js]", text)

    def test_the_workspace_is_named_once_and_removed_however_the_run_ends(self):
        text = playbook()
        self.assertEqual(text.count("now("), 1)
        self.assertIn('''      always:
        - name: Remove the workspace
          ansible.builtin.command:
            argv: "{{ wk_check_argv }}"
          vars:
            wk_args: [wk, rm, "{{ wk_check_ws }}", --yes]
''', text)

    def test_after_it_nothing_of_the_workspace_is_left_and_nothing_to_reclaim(self):
        text = playbook()
        last = text[text.index("- name: Nothing of the workspace is left"):]
        for needle in ('grep -qF "/ws/$0/src" ~/.claude.json', '-ws-$0-src', 'wk status', 'test "$(wk gc)" = "nothing to reclaim"'):
            self.assertIn(needle, last)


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

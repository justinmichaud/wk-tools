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
            "Make the workspace", "A dry run prints what it would change and changes nothing",
            "A command typed on a server that a workstation runs is refused, naming where it runs",
            "The workspace is bounded by wk's share of the machine",
            "wk build --kill ends a running build, all of it, and --follow and --wait see it end", "Build each preset", "Run a line in jsc",
            "An agent answers through the injector", "pi answers from the model endpoint",
            "An agent's shell cannot push", "A person's shell pushes to the fork, as a dry run", "git-webkit has set the checkout up",
            "git pull is GitHub's main", "The server holds no credential of a person's", "Run a JSC stress test",
            "The workstation lists the workspace on this server",
            "A command typed on the workstation that a server runs is refused, naming where it runs",
            "wk zed on the workstation opens the checkout on this server",
            "claude on the workstation answers through the injector",
            "The workstation never suspends by itself", "The workstation has nothing to reclaim", "Remove the workspace",
            "Nothing of the workspace is left, and nothing is left to reclaim"])

    def test_each_step_is_typed_in_the_servers_login_shell_there_or_through_ssh_from_the_workstation(self):
        text = playbook()
        self.assertIn("""wk_check_line: "{{ [ansible_facts['user_shell'], '-lc', wk_script] + wk_args }}\"""", text)
        self.assertIn("""{{ wk_check_line if not wk_check_from
         else ['ssh', '-o', 'BatchMode=yes', inventory_hostname, wk_check_line | map('quote') | join(' ')] }}""", text)
        self.assertIn("""wk_check_at: "{{ wk_check_from or inventory_hostname }}\"""", text)
        self.assertIn("""      delegate_to: "{{ wk_check_at }}"\n      block:""", text)
        self.assertEqual(text.count('argv: "{{ wk_check_argv }}"'), 17)

    def test_an_agent_answers_its_shell_is_refused_a_push_a_persons_is_not_and_the_server_holds_nothing_after(self):
        text = playbook()
        answer, agent, person, held = (text.index("- name: " + n) for n in (
            "An agent answers", "An agent's shell cannot push", "A person's shell pushes", "The server holds no credential of a person's"))
        self.assertLess(answer, agent)
        self.assertLess(agent, person)
        self.assertLess(person, held)
        self.assertIn('test "$(ls -A "${WK_HOME:-$HOME/wk}/secrets")" = env.sh', text[held:])
        self.assertIn("""wk_args: [wk, ai, claude, "{{ wk_check_ws }}", --, -p, "Reply with exactly: OK"]""", text[answer:agent])
        self.assertIn("failed_when: wk_check_answer.rc != 0 or (wk_check_answer.stdout | regex_replace('\\x1b\\\\[[0-9;?]*[A-Za-z]', '') | trim) != 'OK'",
                      text[answer:agent])
        self.assertIn('wk_script: "{{ wk_check_agent }}"', text[agent:person])
        self.assertIn("failed_when: wk_check_agent_push.rc == 0", text[agent:person])
        self.assertIn("""wk_check_agent: 'WK_AGENT=check exec wk "$@"'""", text)

    def test_git_webkit_is_set_up_and_git_pull_is_githubs_main(self):
        text = playbook()
        self.assertIn("failed_when: wk_check_setup.rc != 0 or wk_check_setup.stdout_lines != ['true']", text)
        self.assertIn("""'git pull -q && test "$(git rev-parse HEAD)" = "$(git ls-remote "$0" refs/heads/main | cut -f1)"'""", text)
        self.assertIn('- "{{ wk_project.upstream }}"', text)

    def test_the_workstation_lists_the_workspace_and_would_open_it_in_zed(self):
        text = playbook()
        self.assertEqual(text.count("when: wk_check_from | length > 0"), 6)
        self.assertIn("""argv: [sh, -lc, 'exec wk "$@"', wk, ls]""", text)
        self.assertIn("""argv: [sh, -lc, 'exec wk "$@"', wk, --dry-run, zed, "{{ wk_check_ws }}"]""", text)

    def test_the_workstation_never_suspends(self):
        self.assertIn("""wk_check_sleep.stdout_lines not in [['s "no"'], ['s "na"']]""", playbook())

    def step(self, name):
        text = playbook()
        start = text.index("- name: " + name)
        return text[start:text.index("\n        - name: ", start)]

    def test_a_dry_run_of_rm_prints_the_removal_and_of_new_makes_nothing_and_the_workspace_stays_ready(self):
        step = self.step("A dry run prints what it would change")
        for needle in ('out=$(wk --dry-run rm "$0" 2>&1)', 'grep -q "^would: \\[.*\\] remove .*/ws/$0$"',
                       'wk --dry-run new "$0-dry"', 'test ! -e "${WK_HOME:-$HOME/wk}/ws/$0-dry"', 'wk ls | grep -Eq "^$0 .* ready$"'):
            self.assertIn(needle, step)

    def test_a_command_on_the_wrong_kind_of_machine_is_refused_naming_where_it_runs_on_the_server_and_the_workstation(self):
        server, desk = self.step("A command typed on a server that"), self.step("A command typed on the workstation that")
        self.assertIn("wk_args: [wk, zed, \"{{ wk_check_ws }}\"]", server)
        self.assertIn("failed_when: wk_check_kind.rc != 1 or 'wk zed runs on a workstation' not in wk_check_kind.stderr", server)
        self.assertIn("""argv: [sh, -lc, 'exec wk "$@"', wk, build, "{{ wk_check_ws }}", "{{ wk_check_presets[0] }}"]""", desk)
        self.assertIn("'wk build runs on a Linux server or a Mac server' not in wk_check_kind_at.stderr", desk)
        self.assertIn("('and this is ' ~ wk_check_from ~ ', a workstation') not in wk_check_kind_at.stderr", desk)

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

    def test_a_build_killed_while_it_compiles_ends_whole_and_follow_and_wait_say_killed(self):
        text = playbook()
        self.assertLess(text.index("- name: wk build --kill ends"), text.index("- name: Build each preset"))
        step = self.step("wk build --kill ends")
        for needle in ('wk build "$0" "$1" --detach', 'wk status "$0" --follow > "$f"', 'until pgrep -f -- "/ws/$0/build/"',
                       'wk build "$0" --kill', 'wait $p; test $? = 1 && test -s "$f"', 'wk status "$0" --wait; test $? = 1',
                       'grep -q "^killed "', 'while pgrep -f -- "/ws/$0/build/"', 'test $i -lt 60', 'wk_args: ["{{ wk_check_ws }}", "{{ wk_check_presets[0] }}"]'):
            self.assertIn(needle, step)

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

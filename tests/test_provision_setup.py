"""`wk machine setup` is a front to Ansible: the inventory made of the confs, and the one command line."""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest

from tests import REAL_PATH, ROOT
from tests.provision import SHA, checkout, controller
from tests.world import World
from wk.core.conf import NAME
from wk.core.machine import Result
from wk.creds import agent, human, injector
from wk.core.vars import VARS
from wk.provision import ansible
from wk.provision.ansible import LOCALE
from wk.webkit import PROJECT

CONFS = {"desk": "kind=workstation", "lin": "kind=linux\nuser=jm", "mac": "kind=mac\ncmake=/opt/cmake",
         "vault": "kind=controller\ninjector_port=3129\nlitellm_url=https://llm.example/v1"}
PLAYBOOK = ["ansible-playbook", "-i", ROOT + "/ansible/inventory.py"]
SITE = [ROOT + "/ansible/site.yml"]
ROLES = ["agents", "controller", "credentials", "gateway", "mirror", "pueue", "sdk", "wk", "workstation", "xcode"]
INSTALL = "    sudo apt install ansible\n"


def make(**how):
    w = World(here="vault", confs=CONFS)
    checkout(w.machines["vault"], **how)
    controller(w.machines["vault"])
    w.machines["vault"].on(PLAYBOOK, "")
    return w


def played(run):
    """The ansible-playbook lines a command ran, as argvs: the question whether it is installed, then the play."""
    return [line[len("[vault] "):].split() for line in run.calls if line.startswith("[vault] ansible-playbook")]


class TestInventory(unittest.TestCase):
    def setUp(self):
        self.inventory = json.loads(make().wk("machine", "inventory").out)

    def test_there_is_a_group_per_kind(self):
        self.assertEqual({name: group["hosts"] for name, group in self.inventory.items() if "hosts" in group},
                         {"workstation": ["desk"], "linux": ["lin"], "mac": ["mac"], "controller": ["vault"]})

    def test_a_machines_kind_and_literals_are_its_variables_its_user_is_ansibles_login_and_the_controller_is_local(self):
        self.assertEqual(self.inventory["_meta"]["hostvars"], {
            "desk": {"wk_kind": "workstation"},
            "lin": {"wk_kind": "linux", "wk_user": "jm", "ansible_user": "jm"},
            "mac": {"wk_kind": "mac", "wk_cmake": "/opt/cmake"},
            "vault": {"wk_kind": "controller", "wk_injector_port": "3129", "wk_litellm_url": "https://llm.example/v1", "ansible_connection": "local"}})

    def test_every_host_gets_the_controllers_literals_name_and_wk_home_the_commit_and_the_project(self):
        home = "/home/u/wk"
        self.assertEqual(self.inventory["all"]["vars"], {
            "wk_injector_port": "3129", "wk_litellm_url": "https://llm.example/v1",
            "wk_root": ROOT, "wk_commit": SHA, "wk_project": PROJECT, "wk_controller": "vault", "wk_controller_home": home,
            "wk_store": home + "/secrets", "wk_websocat": home + "/cache/websocat-1.14.0/websocat",
            "wk_claude_placeholder": json.loads(injector.placeholder()),
            "ansible_ssh_common_args": "-o ConnectTimeout=10 -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -o StrictHostKeyChecking=accept-new",
            "ansible_python_interpreter": "/usr/bin/python3",
            "wk_users": {"lin": "jm"}, "wk_gateways": {}, "wk_https_push": [list(pair) for pair in human.HTTPS_PUSH]})

    def test_the_controllers_wk_home_is_where_wk_runs_from(self):
        inventory = json.loads(make().wk("machine", "inventory", env={"WK_HOME": "/srv/wk"}).out)["all"]["vars"]
        self.assertEqual((inventory["wk_controller_home"], inventory["wk_store"]), ("/srv/wk", "/srv/wk/secrets"))

    def test_it_changes_nothing_and_is_typed_on_the_controller(self):
        w = make()
        self.assertEqual(w.wk("machine", "inventory").effects, [])
        self.assertIn("error: wk machine inventory runs on the controller (vault), and this is lin", w.wk("machine", "inventory", on="lin").err)


class TestMachineSetup(unittest.TestCase):
    def setUp(self):
        self.w = make()

    def test_it_is_one_ansible_playbook_limited_to_the_server_whose_exit_code_it_returns(self):
        self.assertEqual(played(self.w.wk("machine", "setup", "vault"))[1], PLAYBOOK + ["--limit", "vault"] + SITE)
        r = self.w.wk("machine", "setup", "lin")
        self.assertEqual((r.code, played(r)), (0, [["ansible-playbook", "--version"], PLAYBOOK + ["--limit", "lin"] + SITE]))
        self.assertEqual(r.effects, ["[vault] " + " ".join(PLAYBOOK + ["--limit", "lin"] + SITE)])
        self.w.machines["vault"].on(PLAYBOOK, Result(2))
        self.assertEqual(self.w.wk("machine", "setup", "lin").code, 2)

    def test_stage_runs_the_role_of_that_name_alone(self):
        r = self.w.wk("machine", "setup", "mac", "--stage", "pueue")
        self.assertEqual(played(r)[1], PLAYBOOK + ["--limit", "mac", "--tags", "pueue"] + SITE)

    def test_the_stages_are_the_roles_and_an_unknown_one_is_refused_naming_them(self):
        r = self.w.wk("machine", "setup", "lin", "--stage", "fourth")
        self.assertEqual((r.code, r.err, r.calls), (1, "error: no stage named fourth: the stages are %s\n" % ", ".join(ROLES), []))

    def test_a_dry_run_is_ansibles_check_mode_with_diffs_and_is_run(self):
        r = self.w.wk("machine", "setup", "lin", "--dry-run")
        self.assertEqual((r.code, played(r)[1], r.effects, r.plan), (0, PLAYBOOK + ["--limit", "lin", "--check", "--diff"] + SITE, [], []))

    def test_every_ansible_playbook_runs_in_a_locale_the_controller_has(self):
        self.w.wk("machine", "setup", "lin")
        self.assertEqual([call.env for call in self.w.machines["vault"].calls if call.argv[0] == "ansible-playbook"], [LOCALE] * 2)
        self.assertEqual(LOCALE, {"LC_ALL": "C.UTF-8"})

    def test_a_controller_without_ansible_is_refused_naming_how_to_install_it(self):
        self.w.machines["vault"].on(("ansible-playbook", "--version"), Result(127, "", "sh: ansible-playbook: command not found\n"))
        r = self.w.wk("machine", "setup", "lin")
        self.assertEqual((r.code, r.err, r.effects),
                         (4, "error: this machine has no ansible-playbook, which is what provisions a server\n" + INSTALL, []))

    def test_uncommitted_changes_are_a_barrier_that_force_crosses(self):
        w = make(status=" M wk\n")
        r = w.wk("machine", "setup", "lin")
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertEqual(r.err, "error: this checkout has uncommitted changes, and a machine is given a commit and nothing else\n"
                                "    commit or remove them: git -C %s status --short\n    --force crosses this\n" % ROOT)
        forced = w.wk("machine", "setup", "lin", "--force")
        self.assertEqual((forced.code, played(forced)[1]), (0, PLAYBOOK + ["--limit", "lin"] + SITE))
        self.assertIn("warning: this command was forced past: this checkout has uncommitted changes", forced.err)

    def test_a_commit_on_no_remote_branch_is_a_barrier_that_force_crosses(self):
        w = make(pushed="")
        r = w.wk("machine", "setup", "lin")
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertEqual(r.err, "error: commit 5e1f5e1f5e1f is on no remote branch, and a machine fetches its commit from "
                                "https://github.com/justinmichaud/wk-tools.git\n    git -C %s push\n    --force crosses this\n" % ROOT)
        self.assertEqual(w.wk("machine", "setup", "lin", "--force").code, 0)

    def test_a_checkout_with_no_commit_has_nothing_to_give(self):
        r = make(sha="").wk("machine", "setup", "lin", "--force")
        self.assertEqual((r.code, r.err, r.effects),
                         (1, "error: %s has no commit to give a machine: run wk from a clone of its repository\n" % ROOT, []))

    def bounded(self):
        """A controller whose login has a systemd user manager: its bus, and systemd-run."""
        vault = self.w.machines["vault"]
        vault.files["/run/user/1000/bus"], vault.files[ansible.SYSTEMD_RUN] = "", ""
        return {"XDG_RUNTIME_DIR": "/run/user/1000"}

    def test_under_a_user_manager_the_playbook_runs_in_a_scope_bounded_never_swapped(self):
        r = self.w.wk("machine", "setup", "lin", env=self.bounded())
        scope = [ansible.SYSTEMD_RUN, "--user", "--scope", "--quiet", "--collect", "--property=MemoryHigh=40%",
                 "--property=MemoryMax=50%", "--property=MemorySwapMax=0", "--property=TasksMax=512", "--"]
        self.assertEqual((r.code, r.effects), (0, ["[vault] " + " ".join(scope + PLAYBOOK + ["--limit", "lin"] + SITE)]))
        self.assertEqual([c.env for c in self.w.machines["vault"].calls if c.argv[0] == ansible.SYSTEMD_RUN], [LOCALE])

    def test_a_dry_run_is_bounded_too(self):
        env = self.bounded()
        self.w.machines["vault"].on((ansible.SYSTEMD_RUN,), "")
        r = self.w.wk("machine", "setup", "lin", "--dry-run", env=env)
        self.assertIn("[vault] %s --user --scope" % ansible.SYSTEMD_RUN, "\n".join(r.calls))

    def test_without_a_user_managers_bus_the_playbook_runs_as_typed_by_hand(self):
        self.w.machines["vault"].files[ansible.SYSTEMD_RUN] = ""
        r = self.w.wk("machine", "setup", "lin", env={"XDG_RUNTIME_DIR": "/run/user/1000"})
        self.assertEqual(r.effects, ["[vault] " + " ".join(PLAYBOOK + ["--limit", "lin"] + SITE)])

    def test_a_playbook_the_kernel_killed_says_where_to_look(self):
        self.w.machines["vault"].on((ansible.SYSTEMD_RUN,), Result(137))
        r = self.w.wk("machine", "setup", "lin", env=self.bounded())
        self.assertEqual(r.code, 137)
        self.assertIn("warning: the playbook was killed: past the controller's bounds (MemoryHigh=40%, MemoryMax=50%, "
                      "MemorySwapMax=0, TasksMax=512), or by a person\n    journalctl --user -b | grep -i oom, and free -m, say which\n", r.err)

    def test_the_controllers_bounds_are_shares_of_its_memory_and_leave_the_system_a_quarter(self):
        play, units = VARS["wk_controller_play"], VARS["wk_controller_slice"]
        self.assertEqual((play["MemorySwapMax"], units["MemorySwapMax"]), ("0", "0"))
        self.assertLessEqual(int(play["MemoryMax"].rstrip("%")) + int(units["MemoryMax"].rstrip("%")), 75)

    def test_a_workstation_is_set_up_as_any_machine(self):
        self.assertEqual(played(self.w.wk("machine", "setup", "desk"))[-1], ["ansible-playbook", "-i", ROOT + "/ansible/inventory.py", "--limit", "desk"] + SITE)

    def test_an_unknown_machine_is_refused(self):
        self.assertEqual(self.w.wk("machine", "setup", "nope").err, "error: no machine named nope: machines/ has desk, lin, mac, vault\n")


class TestThePlaybook(unittest.TestCase):
    def test_the_roles_on_disk_are_the_stages_and_site_yml_tags_each_with_its_own_name(self):
        with open(os.path.join(ROOT, "ansible", "site.yml")) as f:
            tagged = re.findall(r"import_role:\n +name: (\S+)\n(?: +when: .*\n)? +tags: \[(\S+)\]\n", f.read())
        self.assertEqual(sorted(os.listdir(os.path.join(ROOT, "ansible", "roles"))), ROLES)
        self.assertEqual(sorted(tagged), [(role, role) for role in ROLES])

    def test_the_shared_variables_are_one_json_file_that_pins_every_download(self):
        with open(os.path.join(ROOT, "ansible", "group_vars", "all.json")) as f:
            shared = json.load(f)
        self.assertEqual((shared["wk_pueue_version"], shared["wk_websocat_version"], shared["wk_claude_version"]), ("4.0.5", "1.14.0", "2.1.308"))
        digests = [d for assets in (shared["wk_pueue_assets"], shared["wk_websocat_assets"]) for asset in assets.values()
                   for name, d in asset.items() if name != "target"]
        self.assertEqual((len(digests), [d for d in digests if not re.fullmatch("[0-9a-f]{64}", d)]), (7, []))

    def test_the_fork_is_pushed_to_over_https_with_the_sessions_token_on_every_server(self):
        self.assertTrue(PROJECT["fork"].startswith("https://github.com/"))
        with open(os.path.join(ROOT, "ansible", "roles", "credentials", "templates", "env.sh.j2")) as f:
            text = f.read()
        self.assertIn("{% for key, value in wk_https_push %}", text)
        self.assertNotIn("{% if", text)
        self.assertEqual(dict(human.HTTPS_PUSH)["credential.https://github.com.helper"], human.HELPER)

    def test_every_module_is_named_in_full(self):
        """A module is a key of its task, beside the task's name; the same word deeper in is a module's own option."""
        short = []
        for directory, _, names in os.walk(os.path.join(ROOT, "ansible")):
            for name in [n for n in names if n.endswith(".yml")]:
                with open(os.path.join(directory, name)) as f:
                    for line in f:
                        task = re.match(r"( *)- ", line)
                        key = re.match(r"( *)(- )?(shell|command|copy|file|template|git|uri|stat|debug|assert|set_fact|get_url|lineinfile):", line)
                        if task:
                            beside = len(task.group(1)) + 2
                        if key and (key.group(2) or len(key.group(1)) == beside):
                            short.append("%s: %s" % (name, line.strip()))
        self.assertEqual(short, [])

    def test_nothing_waits_on_a_handler_which_a_failed_or_killed_run_forgets(self):
        notified = []
        for directory, dirs, names in os.walk(os.path.join(ROOT, "ansible")):
            notified += [d for d in dirs if d == "handlers"]
            for name in [n for n in names if n.endswith(".yml")]:
                with open(os.path.join(directory, name)) as f:
                    notified += ["%s: %s" % (name, line.strip()) for line in f if re.match(r" *(notify|listen):", line)]
        self.assertEqual(notified, [])

    def test_no_registered_result_or_fact_hides_a_variable_of_the_inventory(self):
        """A registered result outranks an inventory variable of its name for the rest of the play."""
        inventory = json.loads(make().wk("machine", "inventory").out)
        given = set(inventory["all"]["vars"]) | {k for hostvars in inventory["_meta"]["hostvars"].values() for k in hostvars}
        hidden = []
        for directory, _, names in os.walk(os.path.join(ROOT, "ansible")):
            for name in [n for n in names if n.endswith(".yml")]:
                with open(os.path.join(directory, name)) as f:
                    hidden += ["%s: %s" % (name, n) for n in re.findall(r"^ *register: (\w+)$", f.read(), re.M) if n in given]
        self.assertEqual(hidden, [])


class TestTheInventoryScript(unittest.TestCase):
    """ansible/inventory.py as Ansible runs it: a real process, a machines directory of the test's, the real git."""

    def setUp(self):
        self.host = socket.gethostname().split(".")[0].lower()
        if not NAME.fullmatch(self.host):
            self.skipTest("this machine's hostname, %s, cannot name a conf" % self.host)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.machines = tmp.name
        for name, text in (("srv-a", "kind=linux"), ("srv-b", "kind=mac"), (self.host, "kind=controller")):
            with open(os.path.join(self.machines, name + ".conf"), "w") as f:
                f.write(text + "\n")

    def test_it_prints_wk_machine_inventory_for_ansibles_list(self):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "ansible", "inventory.py"), "--list"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           env=dict(os.environ, WK_MACHINES_DIR=self.machines))
        self.assertEqual((r.returncode, r.stderr), (0, b""))
        inventory = json.loads(r.stdout)
        self.assertEqual((inventory["controller"], inventory["linux"], inventory["mac"], sorted(inventory["_meta"]["hostvars"])),
                         ({"hosts": [self.host]}, {"hosts": ["srv-a"]}, {"hosts": ["srv-b"]}, sorted([self.host, "srv-a", "srv-b"])))
        self.assertRegex(inventory["all"]["vars"]["wk_commit"], "^[0-9a-f]{40}$")

    def test_it_is_executable_as_ansibles_script_inventory_plugin_needs(self):
        self.assertTrue(os.access(os.path.join(ROOT, "ansible", "inventory.py"), os.X_OK))

    def test_live_ansible_accepts_the_playbooks_syntax(self):
        ansible = shutil.which("ansible-playbook", path=REAL_PATH)
        if not ansible:
            self.skipTest("live: ansible-playbook is not installed on this machine")
        r = subprocess.run([ansible, "-i", os.path.join(ROOT, "ansible", "inventory.py"), "--syntax-check", os.path.join(ROOT, "ansible", "site.yml")],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=dict(os.environ, PATH=REAL_PATH, WK_MACHINES_DIR=self.machines))
        self.assertEqual(r.returncode, 0, r.stdout.decode())


class TestWksShare(unittest.TestCase):
    """Every workspace on a Linux server runs under one kernel-enforced ceiling, so a build cannot take the machine down."""

    def read(self, *path):
        with open(os.path.join(ROOT, "ansible", "roles", *path)) as f:
            return f.read()

    def test_the_slice_bounds_memory_with_no_swap_and_the_cores(self):
        text = self.read("pueue", "templates", "wk.slice.j2")
        for line in ("MemoryMax={{ wk_slice_memory_mb }}M", "MemorySwapMax=0", "CPUQuota={{ wk_slice_cores | int * 100 }}%"):
            self.assertIn(line, text)

    def test_the_share_is_the_confs_or_all_but_8_gb_and_pueued_runs_in_it(self):
        tasks = self.read("pueue", "tasks", "main.yml")
        self.assertIn("else (ansible_facts['memtotal_mb'] - 8192)", tasks)
        self.assertIn("wk_cores | default(ansible_facts['processor_nproc'])", tasks)
        self.assertIn('dest: "{{ wk_home }}/limits"', tasks)
        self.assertIn("Slice=wk.slice", self.read("pueue", "templates", "wk-pueued.service.j2"))


class TestAStepOnlyAPersonCanTake(unittest.TestCase):
    """Xcode's first launch needs root, and the store's sudo-password is seldom a Mac's: the rest still runs."""

    def test_a_refused_root_step_of_xcode_is_left_to_a_person_and_the_setup_fails_last_naming_it(self):
        with open(os.path.join(ROOT, "ansible", "roles", "xcode", "tasks", "main.yml")) as f:
            xcode = f.read()
        with open(os.path.join(ROOT, "ansible", "site.yml")) as f:
            site = f.read()
        self.assertRegex(xcode, r"(?s)become: true.*\n  rescue:\n.*wk_person_steps: .*'sudo '")
        self.assertIn("-runFirstLaunch']] if wk_xcode_ready.results[1].rc != 0", xcode)
        last = site[site.rindex("    - name: "):]
        self.assertIn("ansible.builtin.fail:", last)
        self.assertIn("when: wk_person_steps is defined", last)
        self.assertIn("tags: [always]", last)


class TestAWorkstationNeverSleeps(unittest.TestCase):
    """Asleep, a workstation leaves the tailnet: GNOME's settings alone did not hold (STATUS.md, 29 Nov)."""

    def test_logind_refuses_every_sleep_and_the_power_key_asks_instead(self):
        with open(os.path.join(ROOT, "ansible", "roles", "workstation", "tasks", "main.yml")) as f:
            tasks = f.read()
        for line in ("AllowSuspend=no", "AllowHibernation=no", "AllowHybridSleep=no", "AllowSuspendThenHibernate=no",
                     "sleep-inactive-ac-type='nothing'", "power-button-action='interactive'",
                     "/org/gnome/settings-daemon/plugins/power/power-button-action"):
            self.assertIn(line, tasks)


class TestTheClaudeCodeInstallersScope(unittest.TestCase):
    """agents/tasks/claude.yml by a real Ansible, Claude Code already there: on the controller with a user manager the
    installer would run in a scope of its own with the play's bounds; on a server, or without one, as it is."""

    def setUp(self):
        self.ansible = shutil.which("ansible-playbook", path=REAL_PATH)
        if not self.ansible:
            self.skipTest("live: ansible-playbook is not installed on this machine")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        os.makedirs(self.tmp + "/run")
        os.makedirs(self.tmp + "/wk/cache/agents/claude/2.1.308/.local/share/claude/versions")
        open(self.tmp + "/wk/cache/agents/claude/2.1.308/.local/share/claude/versions/2.1.308", "w").close()
        with open(self.tmp + "/hosts", "w") as f:
            f.write("[controller]\nvault ansible_connection=local\n[linux]\nlin ansible_connection=local\n")
        with open(self.tmp + "/play.yml", "w") as f:
            f.write("- hosts: all\n  gather_facts: false\n  tasks:\n"
                    "    - ansible.builtin.import_role: {name: agents, tasks_from: claude}\n"
                    "    - ansible.builtin.copy: {content: \"{{ wk_claude_scope | to_json }}\", dest: \"%s/scope-{{ inventory_hostname }}\"}\n"
                    % self.tmp)

    def scopes(self):
        with open(self.tmp + "/vars.json", "w") as f:
            json.dump({"wk_home": self.tmp + "/wk", "wk_user_bus": {"XDG_RUNTIME_DIR": self.tmp + "/run"},
                       "wk_systemd_run": self.tmp + "/systemd-run"}, f)
        r = subprocess.run([self.ansible, "-i", self.tmp + "/hosts", "-e", "@" + ROOT + "/ansible/group_vars/all.json", "-e",
                            "@" + self.tmp + "/vars.json", "-e", "ansible_python_interpreter={{ ansible_playbook_python }}", self.tmp + "/play.yml"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.tmp,
                           env=dict(os.environ, PATH=REAL_PATH, ANSIBLE_ROLES_PATH=ROOT + "/ansible/roles",
                                    ANSIBLE_LOCAL_TEMP=self.tmp + "/local", ANSIBLE_REMOTE_TEMP=self.tmp + "/remote"))
        self.assertEqual(r.returncode, 0, r.stdout.decode())
        found = {}
        for host in ("vault", "lin"):
            with open("%s/scope-%s" % (self.tmp, host)) as f:
                found[host] = json.load(f)
        return found

    def test_live_on_the_controller_with_a_user_manager_the_installer_has_a_scope_of_its_own_with_the_plays_bounds(self):
        self.assertEqual(self.scopes(), {"vault": [], "lin": []})
        open(self.tmp + "/run/bus", "w").close()
        open(self.tmp + "/systemd-run", "w").close()
        scope = [self.tmp + "/systemd-run", "--user", "--scope", "--quiet", "--collect", "--property=MemoryHigh=40%",
                 "--property=MemoryMax=50%", "--property=MemorySwapMax=0", "--property=TasksMax=512", "--"]
        self.assertEqual(self.scopes(), {"vault": scope, "lin": []})
        # The same line as wk's own bounded play, and the same systemd-run by default.
        self.assertEqual(scope[1:], ansible.bounded(make_bounded(self.tmp), [])[1:])
        with open(os.path.join(ROOT, "ansible", "roles", "agents", "defaults", "main.yml")) as f:
            self.assertIn("wk_systemd_run: %s\n" % ansible.SYSTEMD_RUN, f.read())


def make_bounded(tmp):
    """An Inv whose controller has a user manager, for wk's own bounded play line."""
    w = World(here="vault", confs={"vault": "kind=controller"})
    w.machines["vault"].files[tmp + "/run/bus"], w.machines["vault"].files[ansible.SYSTEMD_RUN] = "", ""
    return w.inv("vault", env={"XDG_RUNTIME_DIR": tmp + "/run"})


class TestTheInjectorsLoginDelivery(unittest.TestCase):
    """The controller role's login.yml, run alone by a real Ansible against a scratch store and injector directory: a
    new `wk key set claude-login` replaces the injector's login, and a setup without one leaves its refresh alone."""

    def setUp(self):
        self.ansible = shutil.which("ansible-playbook", path=REAL_PATH)
        if not self.ansible:
            self.skipTest("live: ansible-playbook is not installed on this machine")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.store, self.dir = self.tmp + "/secrets", self.tmp + "/injector"
        os.makedirs(self.store, mode=0o700)
        os.makedirs(self.dir + "/login", mode=0o700)
        with open(self.tmp + "/play.yml", "w") as f:
            f.write("- hosts: localhost\n  connection: local\n  gather_facts: false\n  tasks:\n"
                    "    - ansible.builtin.import_tasks: %s/ansible/roles/controller/tasks/login.yml\n" % ROOT)

    def setup_(self, names=("claude-login",)):
        with open(self.tmp + "/vars.json", "w") as f:
            json.dump({"wk_store": self.store, "wk_injector_dir": self.dir, "wk_store_names": list(names)}, f)
        r = subprocess.run([self.ansible, "-i", "localhost,", "-e", "@" + self.tmp + "/vars.json", "-e",
                            "ansible_python_interpreter={{ ansible_playbook_python }}", self.tmp + "/play.yml"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.tmp,
                           env=dict(os.environ, PATH=REAL_PATH, ANSIBLE_LOCAL_TEMP=self.tmp + "/local", ANSIBLE_REMOTE_TEMP=self.tmp + "/remote"))
        self.assertEqual(r.returncode, 0, r.stdout.decode())
        return r.stdout.decode()

    def key_set(self, access, refresh):
        with open(self.store + "/claude-login", "w") as f:
            f.write(json.dumps({"claudeAiOauth": {"accessToken": access, "refreshToken": refresh, "expiresAt": 1}}, indent=2) + "\n")

    def held(self):
        path = self.dir + "/login/.credentials.json"
        if not os.path.exists(path):
            return None
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        with open(path) as f:
            oauth = json.load(f)["claudeAiOauth"]
        return oauth["accessToken"], oauth["refreshToken"]

    def refresh(self, access, refresh):
        """What the injector does at a refresh: the file rewritten whole with the new tokens."""
        with open(self.dir + "/login/.credentials.json", "w") as f:
            json.dump({"claudeAiOauth": {"accessToken": access, "refreshToken": refresh, "expiresAt": 2}}, f)

    def test_live_a_new_login_replaces_the_injectors_and_a_setup_without_one_leaves_a_refreshed_login_alone(self):
        self.setup_(names=())
        self.assertIsNone(self.held())
        self.key_set("access-1", "refresh-1")
        self.setup_()
        self.assertEqual(self.held(), ("access-1", "refresh-1"))
        self.refresh("access-1b", "refresh-1b")
        self.setup_()
        self.assertEqual(self.held(), ("access-1b", "refresh-1b"))
        self.key_set("access-2", "refresh-2")
        self.setup_()
        self.assertEqual(self.held(), ("access-2", "refresh-2"))
        self.refresh("access-2b", "refresh-2b")
        self.assertIn("changed=0", self.setup_())
        self.assertEqual(self.held(), ("access-2b", "refresh-2b"))

    def test_live_the_credentials_role_names_the_keychain_items_as_wk_doctor_and_claude_do(self):
        with open(os.path.join(ROOT, "ansible", "roles", "credentials", "tasks", "claude.yml")) as f:
            expression = re.search(r'- "(Claude Code-credentials-\{\{.*\}\})"', f.read()).group(1)
        with open(self.tmp + "/play.yml", "w") as f:
            json.dump([{"hosts": "localhost", "connection": "local", "gather_facts": False, "tasks": [
                {"ansible.builtin.copy": {"content": "%s\n" % expression, "dest": self.tmp + "/item-{{ item }}"},
                 "loop": [agent.OWN_LOGIN_DIR, agent.LOGIN_DIR]}]}], f)
        with open(self.tmp + "/vars.json", "w") as f:
            json.dump({"wk_home": "/home/u/wk"}, f)
        r = subprocess.run([self.ansible, "-i", "localhost,", "-e", "@" + self.tmp + "/vars.json", "-e",
                            "ansible_python_interpreter={{ ansible_playbook_python }}", self.tmp + "/play.yml"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.tmp,
                           env=dict(os.environ, PATH=REAL_PATH, ANSIBLE_LOCAL_TEMP=self.tmp + "/local", ANSIBLE_REMOTE_TEMP=self.tmp + "/remote"))
        self.assertEqual(r.returncode, 0, r.stdout.decode())
        for name in (agent.OWN_LOGIN_DIR, agent.LOGIN_DIR):
            with open(self.tmp + "/item-" + name) as f:
                self.assertEqual(f.read(), agent.keychain_item("/home/u/wk/" + name) + "\n")

    def test_live_wk_key_logins_playbook_delivers_the_stored_login_to_the_controller_alone_and_only_when_new(self):
        bin_ = self.tmp + "/root"
        os.makedirs(bin_)
        with open(bin_ + "/wk", "w") as f:
            f.write("#!/bin/sh\necho claude-login\n")       # what `wk key ls` says
        os.chmod(bin_ + "/wk", 0o755)
        with open(self.tmp + "/hosts", "w") as f:
            f.write("[controller]\nvault ansible_connection=local\n[linux]\nlin ansible_connection=local\n")
        with open(self.tmp + "/vars.json", "w") as f:
            json.dump({"wk_store": self.store, "wk_controller_home": self.tmp, "wk_root": bin_}, f)

        def play():
            r = subprocess.run([self.ansible, "-i", self.tmp + "/hosts", "--limit", "vault", "-e", "@" + self.tmp + "/vars.json", "-e",
                                "ansible_python_interpreter={{ ansible_playbook_python }}", ROOT + "/ansible/login.yml"],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.tmp,
                               env=dict(os.environ, PATH=REAL_PATH, ANSIBLE_LOCAL_TEMP=self.tmp + "/local", ANSIBLE_REMOTE_TEMP=self.tmp + "/remote"))
            self.assertEqual(r.returncode, 0, r.stdout.decode())
            return r.stdout.decode()
        self.key_set("access-1", "refresh-1")
        self.assertIn("changed=3", play())
        self.assertEqual(self.held(), ("access-1", "refresh-1"))
        self.refresh("access-1b", "refresh-1b")
        self.assertIn("changed=0", play())
        self.assertEqual(self.held(), ("access-1b", "refresh-1b"))

    def test_live_an_injector_that_lost_its_login_is_given_the_stored_one_again(self):
        self.key_set("access-1", "refresh-1")
        self.setup_()
        os.remove(self.dir + "/login/.credentials.json")
        self.setup_()
        self.assertEqual(self.held(), ("access-1", "refresh-1"))

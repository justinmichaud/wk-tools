"""`wk machine setup` is a front to Ansible: the inventory made of the confs, and the one command line."""

import getpass
import hashlib
import http.server
import json
import os
import plistlib
import re
import shlex
import shutil
import socket
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
import zipfile
from unittest import mock

from tests import REAL_PATH, ROOT, agent_toy
from tests.provision import SHA, checkout, controller
from tests.world import World
from wk.agent import session
from wk.core.conf import NAME
from wk.core.machine import ALIVE, Result
from wk.core.vars import VARS
from wk.creds import human, injector, rules
from wk.provision import kcpassword
from wk.provision.ansible import LOCALE
from wk import webkit
from wk.webkit import PROJECT
from wk.workspace import lifecycle, mirror

CONFS = {"desk": "kind=workstation", "lin": "kind=linux\nuser=jm", "mac": "kind=mac\ncmake=/opt/cmake",
         "vault": "kind=controller\ninjector_port=3129\nlitellm_url=https://llm.example/v1"}
PLAYBOOK = ["ansible-playbook", "-i", ROOT + "/ansible/inventory.py"]
SITE = [ROOT + "/ansible/site.yml"]
ROLES = ["agents", "bench", "controller", "credentials", "gateway", "mirror", "pueue", "samply", "sdk", "wifi", "wk", "workstation", "xcode"]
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
            "wk_claude_placeholder": json.loads(injector.placeholder()), "wk_claude_shell_env": "unset HTTPS_PROXY https_proxy\n",
            "wk_claude_start": ["env"] + [w for var in session.unset() for w in ("-u", var)] + [
                "CLAUDE_ENV_FILE={{ wk_home }}/claude-env.sh", "CLAUDE_SECURESTORAGE_CONFIG_DIR={{ wk_home }}/claude-login", "DISABLE_AUTOUPDATER=1", "HTTPS_PROXY=http://vault:3129",
                "NODE_EXTRA_CA_CERTS={{ wk_home }}/injector-ca.pem", "https_proxy=http://vault:3129"],
            "wk_claude_direct": ["env"] + [w for var in ("CLAUDE_ENV_FILE", "CLAUDE_SECURESTORAGE_CONFIG_DIR", "HTTPS_PROXY", "NODE_EXTRA_CA_CERTS", "https_proxy")
                                          + session.unset() for w in ("-u", var)] + ["DISABLE_AUTOUPDATER=1"],
            "wk_claude_person": ["env"] + [w for var in ("CLAUDE_ENV_FILE", "CLAUDE_SECURESTORAGE_CONFIG_DIR", "HTTPS_PROXY", "NODE_EXTRA_CA_CERTS", "https_proxy")
                                          for w in ("-u", var)] + ["DISABLE_AUTOUPDATER=1"],
            "wk_injector_url": "http://vault:3129/",
            "ansible_ssh_common_args": "-o ConnectTimeout=10 -o ServerAliveInterval=15 -o ServerAliveCountMax=3 "
                                       "-o 'KnownHostsCommand=%s/lib/wk/core/known_hosts.py %%H'" % ROOT,
            "ansible_python_interpreter": "/usr/bin/python3",
            "wk_users": {"lin": "jm"}, "wk_gateways": {}, "wk_remotes": {}, "wk_helpers": [list(pair) for pair in human.helpers()],
            "wk_logins": [list(pair) for pair in human.env()],
            "wk_git_webkit_setup": webkit.SETUP_ARGV,
            "wk_checkout": lifecycle.checkout("{{ wk_home }}/git/WebKit.git", "{{ wk_workstation_src }}")})
        self.assertEqual(self.inventory["all"]["vars"]["wk_checkout"][0][-2:], ["{{ wk_home }}/git/WebKit.git", "{{ wk_workstation_src }}"])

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
        self.assertEqual(r.effects, ["[vault] write /home/u/wk/logs/site-lin.log", "[vault] " + " ".join(PLAYBOOK + ["--limit", "lin"] + SITE)])
        self.w.machines["vault"].on(PLAYBOOK, Result(2))
        self.assertEqual(self.w.wk("machine", "setup", "lin").code, 2)

    def test_a_setup_that_fails_ends_with_the_last_30_lines_of_ansibles_log_and_its_path(self):
        vault, log = self.w.machines["vault"], "/home/u/wk/logs/site-lin.log"
        vault.files[log] = "the last run's\n"

        def playbook(call):
            # Ansible appends to the log it is given, each message prefixed (ansible-core 2.20 on alce).
            self.assertEqual((call.env["ANSIBLE_LOG_PATH"], vault.files[log]), (log, ""))
            vault.files[log] += "".join("2026-12-03 11:11:%02d,630 p=1154408 u=u n=ansible INFO| TASK [step %d]\n" % (i, i) for i in range(39))
            vault.files[log] += "2026-12-03 11:11:46,564 p=1154408 u=u n=ansible ERROR| [ERROR]: Task failed: Module failed\nOrigin: <adhoc>\n"
            return Result(2)
        vault.on(PLAYBOOK, playbook)
        r = self.w.wk("machine", "setup", "lin")
        shown = ["TASK [step %d]" % i for i in range(11, 39)] + ["[ERROR]: Task failed: Module failed", "Origin: <adhoc>"]
        self.assertEqual((r.code, r.err), (2, "error: ansible-playbook site.yml --limit lin failed (exit 2); the last 30 lines of its log, %s:\n%s\n"
                                              % (log, "\n".join("    | " + line for line in shown))))
        vault.on(PLAYBOOK, Result(4))
        vault.files[log] = ""
        self.assertEqual(self.w.wk("machine", "setup", "lin").err, "error: ansible-playbook site.yml --limit lin failed (exit 4); its log, %s, is empty\n" % log)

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
        self.assertEqual([call.env["LC_ALL"] for call in self.w.machines["vault"].calls if call.argv[0] == "ansible-playbook"], ["C.UTF-8"] * 2)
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

    def test_the_playbook_runs_as_typed_by_hand_even_under_a_user_manager(self):
        vault = self.w.machines["vault"]
        vault.files["/run/user/1000/bus"], vault.files["/usr/bin/systemd-run"] = "", ""
        r = self.w.wk("machine", "setup", "lin", env={"XDG_RUNTIME_DIR": "/run/user/1000"})
        self.assertEqual((r.code, r.effects), (0, ["[vault] write /home/u/wk/logs/site-lin.log", "[vault] " + " ".join(PLAYBOOK + ["--limit", "lin"] + SITE)]))

    def test_a_workstation_is_set_up_as_any_machine(self):
        self.assertEqual(played(self.w.wk("machine", "setup", "desk"))[-1], ["ansible-playbook", "-i", ROOT + "/ansible/inventory.py", "--limit", "desk"] + SITE)

    def test_an_unknown_machine_is_refused(self):
        self.assertEqual(self.w.wk("machine", "setup", "nope").err, "error: no machine named nope: machines/ has desk, lin, mac, vault\n")


class TestThePlaybook(unittest.TestCase):
    def test_the_roles_on_disk_are_the_stages_and_site_yml_tags_each_with_its_own_name(self):
        with open(os.path.join(ROOT, "ansible", "site.yml")) as f:
            tagged = re.findall(r"- role: (\S+)\n(?: +when: .*\n)? +tags: \[(\S+)\]\n", f.read())
        self.assertEqual(sorted(os.listdir(os.path.join(ROOT, "ansible", "roles"))), ROLES)
        self.assertEqual(sorted(tagged), [(role, role) for role in ROLES])

    def test_the_shared_variables_are_one_json_file_that_pins_every_download(self):
        with open(os.path.join(ROOT, "ansible", "group_vars", "all.json")) as f:
            shared = json.load(f)
        self.assertEqual((shared["wk_pueue_version"], shared["wk_websocat_version"], shared["wk_claude_version"], shared["wk_samply_version"],
                          shared["wk_pi_version"]), ("4.0.5", "1.14.0", "2.1.308", "0.13.1", "1.7.0"))
        self.assertEqual((shared["wk_cmake_version"], shared["wk_ninja_version"], shared["wk_ccache_version"]), ("4.1.6", "1.13.2", "4.12.3"))
        digests = [d for assets in (shared["wk_pueue_assets"], shared["wk_websocat_assets"], shared["wk_samply_assets"]) for asset in assets.values()
                   for name, d in asset.items() if name != "target"] + [shared["wk_%s_sha256" % name] for name in webkit.MAC_TOOLS]
        self.assertEqual((len(digests), [d for d in digests if not re.fullmatch("[0-9a-f]{64}", d)]), (13, []))

    def test_the_fork_is_pushed_to_over_https_with_the_sessions_token_on_every_server(self):
        self.assertTrue(PROJECT["fork"].startswith("https://github.com/"))
        with open(os.path.join(ROOT, "ansible", "roles", "credentials", "templates", "env.sh.j2")) as f:
            text = f.read()
        self.assertIn("{% for key, value in wk_helpers %}", text)
        self.assertNotIn("{% if", text)
        self.assertEqual(dict(human.helpers())["credential.https://github.com.helper"], human.helper(rules.HOSTS[0]))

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


# A Mac's code-signing tools as the pueue role's sign.yml and identity.sh call them: each writes who ran it and its words
# to `signing`. openssl writes the files it is asked for and gives the certificate's fingerprint; security keeps the
# keychain; codesign appends its identity to the file it signs, as a
# signature lives in the file (a copy of the pin's is unsigned again), and gives the requirement it makes.
SIGNING_TOOL = '#!/bin/sh\nT=%s\necho "${WK_T_ROOT:-user} ${0##*/} $*" >> $T/signing\n'
SIGNING_TOOLS = {
    "openssl": 'case "$1" in\nx509) echo "SHA1 Fingerprint=0A:1B:2C:3D:4E" ;;\n'
               '*) while [ $# -gt 0 ]; do case "$1" in -keyout|-out) echo made > "$2" ;; esac; shift; done ;;\nesac\n',
    "security": 'case "$1" in\ncreate-keychain) touch "$4-db" ;;\nesac\n',
    "codesign": 'case "$1" in\n-d) f=$4; echo "Executable=$f" >&2\n'
                '    id=$(sed -n "s/^# signed //p" "$f")\n'
                '    if [ -n "$id" ]; then echo "designated => identifier pueued and certificate leaf = H\\"$id\\""; else echo \'designated => cdhash H"5f"\'; fi ;;\n'
                '--force) eval f=\\${$#}; echo "# signed $3" >> "$f" ;;\nesac\n',
}


class TestAMacsTasksRunAsAPersonsWould(unittest.TestCase):
    """pueued's launchd agent, as the pueue role run by a real Ansible on this machine as a Mac leaves it: the pinned
    binaries are scripts of the test's already in the cache, and `launchctl` is a script of the test's that holds an
    agent it is told to boot out until it is next asked about it. launchd starts an agent of any other ProcessType as a
    daemon, and every build and test under it then runs at a lower scheduler priority than a login shell's (measured on
    tolken: 20 against 31)."""

    def setUp(self):
        self.ansible = shutil.which("ansible-playbook", path=REAL_PATH)
        if not self.ansible:
            self.skipTest("live: ansible-playbook is not installed on this machine")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp, self.agents = tmp.name, os.environ["HOME"] + "/Library/LaunchAgents"
        self.addCleanup(shutil.rmtree, os.environ["HOME"] + "/Library")
        os.makedirs(self.agents)
        self.bin = "%s/wk/cache/pueue-%s" % (self.tmp, VARS["wk_pueue_version"])
        self.signed, self.codesign = self.tmp + "/wk/pueue/pueued", self.tmp + "/wk/codesign"
        t = self.tmp
        for path, text in ((self.bin + "/pueue", "#!/bin/sh\necho '{}'\n"), (self.bin + "/pueued", "#!/bin/sh\necho 'pueued %s'\n" % VARS["wk_pueue_version"]),
                           *[(t + "/bin/" + name, SIGNING_TOOL % t + script) for name, script in SIGNING_TOOLS.items()], (t + "/bin/sudo", SUDO),
                           (t + "/bin/launchctl", '#!/bin/sh\necho "$*" >> %s/asked\ncase "$1" in\n'
                                                  'print) if [ -e %s/going ]; then rm %s/going; else [ -e %s/loaded ]; fi ;;\n'
                                                  'bootout) mv %s/loaded %s/going ;;\n'
                                                  'bootstrap) if [ -e %s/loaded ] || [ -e %s/going ]; then echo "Bootstrap failed: 5: Input/output error" >&2; exit 5; fi\n'
                                                  '    cp "$3" %s/loaded ;;\nesac\n' % ((t,) * 9))):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(text)
            os.chmod(path, 0o755)
        with open(self.bin + "/pueue", "rb") as f, open(self.bin + "/pueued", "rb") as d:
            assets = {"toy": {"target": "toy", "pueue": hashlib.sha256(f.read()).hexdigest(), "pueued": hashlib.sha256(d.read()).hexdigest()}}
        with open(t + "/hosts", "w") as f:
            f.write("[mac]\nlocalhost ansible_connection=local\n")
        with open(t + "/play.yml", "w") as f:
            f.write("- hosts: mac\n  gather_facts: false\n  tasks:\n"
                    "    - ansible.builtin.setup:\n        gather_subset: [min]\n"
                    "    - ansible.builtin.include_role:\n        name: pueue\n")
        with open(t + "/vars.json", "w") as f:
            json.dump({"wk_home": t + "/wk", "wk_pueue_platform": "toy", "wk_pueue_assets": assets}, f)

    def play(self, *extra, code=0):
        """(what Ansible printed, what launchctl was asked since the last play)."""
        r = subprocess.run([self.ansible, "-i", self.tmp + "/hosts", "-e", "@" + ROOT + "/ansible/group_vars/all.json", "-e", "@" + self.tmp + "/vars.json",
                            "-e", "ansible_python_interpreter={{ ansible_playbook_python }}", *extra, self.tmp + "/play.yml"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.tmp,
                           env=dict(os.environ, PATH=self.tmp + "/bin" + os.pathsep + REAL_PATH, ANSIBLE_ROLES_PATH=ROOT + "/ansible/roles",
                                    ANSIBLE_LOCAL_TEMP=self.tmp + "/local", ANSIBLE_REMOTE_TEMP=self.tmp + "/remote"))
        self.assertEqual(r.returncode, code, r.stdout.decode())
        asked = []
        if os.path.exists(self.tmp + "/asked"):
            with open(self.tmp + "/asked") as f:
                asked = f.read().splitlines()
            os.remove(self.tmp + "/asked")
        return r.stdout.decode(), asked

    def signing(self):
        """What openssl, security and codesign were asked since the last call, and by whom, the test's directory as T."""
        if not os.path.exists(self.tmp + "/signing"):
            return []
        with open(self.tmp + "/signing") as f:
            lines = [line.replace(self.tmp, "T") for line in f.read().splitlines()]
        os.remove(self.tmp + "/signing")
        return lines

    def test_live_the_agent_is_interactive_and_runs_pueued_under_wks_config_with_the_systems_path(self):
        self.play()
        with open(self.agents + "/wk.pueued.plist", "rb") as f:
            agent = plistlib.load(f)
        self.assertEqual(agent, {"Label": "wk.pueued", "ProgramArguments": [self.signed, "--config", self.tmp + "/wk/pueue/pueue.yml"],
                                 "EnvironmentVariables": {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}, "ProcessType": "Interactive",
                                 "RunAtLoad": True, "KeepAlive": True})

    def test_live_the_agent_is_loaded_once_and_a_changed_plist_is_booted_out_waited_for_and_loaded(self):
        service, plist = "gui/%d/wk.pueued" % os.getuid(), self.agents + "/wk.pueued.plist"
        self.assertEqual(self.play()[1], ["print " + service, "bootstrap gui/%d %s" % (os.getuid(), plist)])
        out, asked = self.play()
        self.assertEqual(("changed=0" in out, asked), (True, ["print " + service]), out)
        moved = ["-e", '{"wk_pueued": ["/elsewhere/pueued"]}']
        # A dry run asks and changes nothing.
        self.assertEqual(self.play("--check", *moved)[1], ["print " + service])
        # launchd still holds the agent at the first question after the bootout, and refuses a bootstrap until it does not.
        self.assertEqual(self.play(*moved)[1], ["print " + service, "bootout " + service, "print " + service, "print " + service,
                                                "bootstrap gui/%d %s" % (os.getuid(), plist)])
        with open(self.tmp + "/loaded", "rb") as f:
            self.assertEqual(plistlib.load(f)["ProgramArguments"], ["/elsewhere/pueued"])
        out, asked = self.play(*moved)
        self.assertEqual(("changed=0" in out, asked), (True, ["print " + service]), out)


    def test_live_pueued_is_a_copy_signed_by_an_identity_made_once_never_trusted_and_its_requirement_is_read_back(self):
        service, plist = "gui/%d/wk.pueued" % os.getuid(), self.agents + "/wk.pueued.plist"
        made = ["user openssl req -x509 -newkey rsa:2048 -nodes -days 7300 -config req.conf -keyout key.pem -out new.pem",
                "user openssl pkcs12 -export -inkey key.pem -in new.pem -out id.p12 -passout pass:wk -certpbe PBE-SHA1-3DES -keypbe PBE-SHA1-3DES -macalg sha1",
                "user security create-keychain -p  T/wk/codesign/wk.keychain", "user security set-keychain-settings T/wk/codesign/wk.keychain",
                "user security unlock-keychain -p  T/wk/codesign/wk.keychain",
                "user security import id.p12 -k T/wk/codesign/wk.keychain -P wk -T /usr/bin/codesign",
                "user security set-key-partition-list -S apple-tool:,apple: -s -k  T/wk/codesign/wk.keychain"]
        # Never trusted: the leaf's hash names no anchor, and the System keychain's trust cannot be set with nobody at the
        # screen (tolken, 2026-12-06; sign.yml says).
        read = ["user openssl x509 -in T/wk/codesign/cert.pem -noout -fingerprint -sha1"]
        requirement = "user codesign -d -r - T/wk/pueue/pueued"
        signs = [requirement, "user security unlock-keychain -p  T/wk/codesign/wk.keychain",
                 "user codesign --force --sign 0a1b2c3d4e --identifier pueued --keychain T/wk/codesign/wk.keychain T/wk/pueue/pueued", requirement]
        # A dry run makes nothing.
        out, asked = self.play("--check")
        self.assertEqual((self.signing(), os.path.exists(self.codesign + "/cert.pem")), ([], False), out)
        # The first setup: the identity made, the copy signed with it, and the agent loaded running it.
        out, asked = self.play()
        self.assertEqual(self.signing(), made + read + signs, out)
        self.assertEqual(asked, ["print " + service, "bootstrap gui/%d %s" % (os.getuid(), plist)])
        self.assertIn('"msg": "%s: designated => identifier pueued and certificate leaf = H\\"0a1b2c3d4e\\""' % self.signed, out)
        self.assertEqual((sorted(os.listdir(self.codesign)), stat.S_IMODE(os.stat(self.codesign).st_mode)), (["cert.pem", "wk.keychain-db"], 0o700))
        # Again: the identity and the signature read, nothing made, and the agent left alone.
        out, asked = self.play()
        self.assertEqual(("changed=0" in out, self.signing(), asked), (True, read + [requirement, requirement], ["print " + service]), out)
        # A copy of another pin (as a new pin finds it): the pin's copied over it and signed with the same identity, so
        # the requirement is the same, and the agent booted out and loaded again to run it.
        with open(self.signed, "w") as f:
            f.write("#!/bin/sh\necho 'pueued 0.0.1'\n# signed 0A:1B:2C:3D:4E\n")
        out, asked = self.play()
        self.assertEqual(self.signing(), read + signs, out)
        self.assertEqual(asked, ["print " + service, "bootout " + service, "print " + service, "print " + service,
                                 "bootstrap gui/%d %s" % (os.getuid(), plist)])
        self.assertEqual(subprocess.run([self.signed, "--version"], stdout=subprocess.PIPE, text=True).stdout, "pueued %s\n" % VARS["wk_pueue_version"])

    def test_live_a_signature_whose_requirement_does_not_name_the_identity_fails_the_setup(self):
        with open(self.tmp + "/bin/codesign", "w") as f:
            f.write(SIGNING_TOOL % self.tmp + 'echo \'designated => cdhash H"5f"\'\n')
        out, asked = self.play(code=2)
        self.assertIn("Read its designated requirement again", out)
        self.assertEqual(asked, [])


class TestAMacLetsOpenSSHIn(unittest.TestCase):
    """The wk role's openssh.yml, run by a real Ansible on this machine as site.yml's first play runs it on a Mac: every
    host of the test's is this machine, its key the one in the test's home; sshd and launchctl are scripts of the
    test's (launchctl as in TestAMacsTasksRunAsAPersonsWould), and root is not asked for."""

    KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIMZbmtaMK5kvBlzzJF5yF+T8DSwMFc++NgMpS5CXUccy wk desk"

    def setUp(self):
        self.ansible = shutil.which("ansible-playbook", path=REAL_PATH)
        if not self.ansible:
            self.skipTest("live: ansible-playbook is not installed on this machine")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(shutil.rmtree, os.environ["HOME"] + "/.ssh", True)
        t = self.tmp = tmp.name
        os.makedirs(os.environ["HOME"] + "/.ssh")
        with open(os.environ["HOME"] + "/.ssh/id_ed25519.pub", "w") as f:
            f.write(self.KEY + "\n")
        for path, text in ((t + "/bin/sshd", '#!/bin/sh\necho "sshd $*" >> %s/asked\n' % t),
                           (t + "/bin/launchctl", '#!/bin/sh\necho "$*" >> %s/asked\ncase "$1" in\n'
                                                  'print) if [ -e %s/going ]; then rm %s/going; else [ -e %s/loaded ]; fi ;;\n'
                                                  'bootout) mv %s/loaded %s/going ;;\n'
                                                  'bootstrap) cp "$3" %s/loaded ;;\nesac\n' % ((t,) * 7))):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(text)
            os.chmod(path, 0o755)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.listening = socket.socket()
        self.addCleanup(self.listening.close)
        self.listening.bind(("127.0.0.1", self.port))
        self.listening.listen()
        with open(t + "/hosts", "w") as f:
            f.write("[mac]\ntolken ansible_user=jm\n[workstation]\ndesk\n[controller]\nvault\n[linux]\nshared wk_gateway=gw.example:22\n"
                    "[all:vars]\nansible_connection=local\n")
        with open(t + "/play.yml", "w") as f:
            f.write("- hosts: mac\n  gather_facts: false\n  tasks:\n"
                    "    - ansible.builtin.import_role:\n        name: wk\n        tasks_from: openssh\n")
        with open(t + "/vars.json", "w") as f:
            json.dump({"wk_mac_sshd": t + "/bin/sshd", "wk_mac_sshd_config": t + "/wk_sshd_config",
                       "wk_mac_sshd_daemon": t + "/wk.sshd.plist", "wk_mac_ssh_port": self.port, "ansible_become": False}, f)

    def play(self, *extra):
        """(what Ansible printed, what sshd and launchctl were asked since the last play)."""
        r = subprocess.run([self.ansible, "-i", self.tmp + "/hosts", "-e", "@" + ROOT + "/ansible/group_vars/all.json", "-e", "@" + self.tmp + "/vars.json",
                            "-e", "ansible_python_interpreter={{ ansible_playbook_python }}", *extra, self.tmp + "/play.yml"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.tmp,
                           env=dict(os.environ, PATH=self.tmp + "/bin" + os.pathsep + REAL_PATH, ANSIBLE_ROLES_PATH=ROOT + "/ansible/roles",
                                    ANSIBLE_LOCAL_TEMP=self.tmp + "/local", ANSIBLE_REMOTE_TEMP=self.tmp + "/remote"))
        self.assertEqual(r.returncode, 0, r.stdout.decode())
        asked = []
        if os.path.exists(self.tmp + "/asked"):
            with open(self.tmp + "/asked") as f:
                asked = f.read().splitlines()
            os.remove(self.tmp + "/asked")
        return r.stdout.decode(), asked

    def test_live_each_tailnet_machines_key_is_authorized_once_and_a_shared_machine_is_not_asked(self):
        out = self.play()[0]
        self.assertIn("item=desk", out)
        self.assertIn("item=vault", out)
        self.assertNotIn("item=shared", out)
        self.assertNotIn("item=tolken", out)
        self.play()
        with open(os.environ["HOME"] + "/.ssh/authorized_keys") as f:
            self.assertEqual(f.read(), self.KEY + "\n")
        self.assertEqual(stat.S_IMODE(os.stat(os.environ["HOME"] + "/.ssh/authorized_keys").st_mode), 0o600)

    def test_live_sshd_takes_keys_alone_for_the_confs_user_and_its_configuration_is_checked_before_it_is_put_in_place(self):
        asked = self.play()[1]
        with open(self.tmp + "/wk_sshd_config") as f:
            said = {line.split()[0]: line.split(None, 1)[1] for line in f.read().splitlines() if line and not line.startswith("#")}
        self.assertEqual({k: said[k] for k in ("AuthenticationMethods", "PasswordAuthentication", "KbdInteractiveAuthentication",
                                               "PermitRootLogin", "AllowUsers", "Subsystem")},
                         {"AuthenticationMethods": "publickey", "PasswordAuthentication": "no", "KbdInteractiveAuthentication": "no",
                          "PermitRootLogin": "no", "AllowUsers": "jm", "Subsystem": "sftp /usr/libexec/sftp-server"})
        self.assertTrue([a for a in asked if re.fullmatch(r"sshd -t -f \S+", a)], asked)

    def test_live_launchd_runs_sshd_for_each_connection_on_the_port_and_a_changed_plist_is_booted_out_and_loaded(self):
        plist = self.tmp + "/wk.sshd.plist"
        self.assertEqual([a for a in self.play()[1] if not a.startswith("sshd")], ["print system/wk.sshd", "bootstrap system " + plist])
        with open(plist, "rb") as f:
            daemon = plistlib.load(f)
        self.assertEqual((daemon["Label"], daemon["ProgramArguments"], daemon["Sockets"], daemon["inetdCompatibility"]["Wait"]),
                         ("wk.sshd", [self.tmp + "/bin/sshd", "-i", "-f", self.tmp + "/wk_sshd_config"],
                          {"Listeners": {"SockServiceName": str(self.port)}}, False))
        out, asked = self.play()
        self.assertEqual(("changed=0" in out, [a for a in asked if not a.startswith("sshd")]), (True, ["print system/wk.sshd"]), out)
        moved = ["-e", '{"wk_mac_sshd_config": "%s/elsewhere"}' % self.tmp]
        self.assertEqual([a for a in self.play(*moved)[1] if not a.startswith("sshd")],
                         ["print system/wk.sshd", "bootout system/wk.sshd", "print system/wk.sshd", "print system/wk.sshd",
                          "bootstrap system " + plist])


class TestWhatAWorkstationIsGiven(unittest.TestCase):
    """The workstation role's gnome.yml and claude.yml, each run alone by a real Ansible on this machine: GNOME's
    settings into a `dconf` of the test's, and the person's `claude` from a controller's home of the test's, with a
    Claude Code of the test's where the pinned one is installed."""

    def setUp(self):
        self.ansible = shutil.which("ansible-playbook", path=REAL_PATH)
        if not self.ansible:
            self.skipTest("live: ansible-playbook is not installed on this machine")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        os.makedirs(self.tmp + "/bin")
        os.makedirs(self.tmp + "/run")
        with open(self.tmp + "/bin/dconf", "w") as f:
            f.write('#!/bin/sh\ncase "$*" in\n"dump /") cat %s/dconf 2>/dev/null ;;\n"load /") cat > %s/dconf ;;\n*) exit 2 ;;\nesac\n'
                    % (self.tmp, self.tmp))
        os.chmod(self.tmp + "/bin/dconf", 0o755)

    def play(self, tasks, *extra, **more):
        with open(self.tmp + "/play.yml", "w") as f:
            f.write("- hosts: localhost\n  connection: local\n  gather_facts: false\n  tasks:\n"
                    "    - ansible.builtin.setup:\n        gather_subset: [min]\n"
                    "    - ansible.builtin.include_role:\n        name: workstation\n        tasks_from: %s\n" % tasks)
        with open(self.tmp + "/vars.json", "w") as f:
            json.dump(dict({"wk_home": self.tmp + "/wk", "wk_user_bus": {"XDG_RUNTIME_DIR": self.tmp + "/run"}}, **more), f)
        r = subprocess.run([self.ansible, "-i", "localhost,", "-e", "@" + ROOT + "/ansible/group_vars/all.json", "-e", "@" + self.tmp + "/vars.json",
                            "-e", "ansible_python_interpreter={{ ansible_playbook_python }}", *extra, self.tmp + "/play.yml"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.tmp,
                           env=dict(os.environ, PATH=self.tmp + "/bin" + os.pathsep + REAL_PATH, ANSIBLE_ROLES_PATH=ROOT + "/ansible/roles",
                                    ANSIBLE_LOCAL_TEMP=self.tmp + "/local", ANSIBLE_REMOTE_TEMP=self.tmp + "/remote"))
        return r.returncode, r.stdout.decode()

    def test_live_the_gnome_settings_are_merged_over_the_session_bus_and_changed_only_when_they_change_any(self):
        with open(self.tmp + "/run/bus", "w") as f:
            f.write("")
        with open(self.tmp + "/bin/dconf", "a") as f:
            f.write('echo "$DBUS_SESSION_BUS_ADDRESS" > %s/asked\n' % self.tmp)
        code, out = self.play("gnome")
        self.assertEqual((code, "changed=1" in out), (0, True), out)
        with open(self.tmp + "/dconf") as f, open(os.path.join(ROOT, "ansible", "roles", "workstation", "files", "gnome", "settings.dconf")) as saved:
            self.assertEqual(f.read(), saved.read())
        with open(self.tmp + "/asked") as f:
            self.assertEqual(f.read(), "unix:path=%s/run/bus\n" % self.tmp)
        code, out = self.play("gnome")
        self.assertEqual((code, "changed=0" in out), (0, True), out)
        code, out = self.play("gnome", "--check")
        self.assertEqual((code, "changed=0" in out), (0, True), out)

    def test_live_without_a_session_bus_the_gnome_settings_wait_and_the_setup_goes_on(self):
        code, out = self.play("gnome")
        self.assertEqual((code, "changed=0" in out, os.path.exists(self.tmp + "/dconf")), (0, True, False), out)
        self.assertRegex(out, r"\w+ has no session bus on localhost, so the GNOME settings are not loaded: log in there, then wk machine setup localhost again")

    def injector(self):
        """The URL of an HTTP server that answers every request as the injector answers a plain one, with a 400."""
        class Refuse(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_error(400)

            def log_message(self, *args):
                pass
        server = http.server.HTTPServer(("127.0.0.1", 0), Refuse)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return "http://127.0.0.1:%d/" % server.server_port

    def nothing(self):
        """The URL of a port nothing listens on."""
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return "http://127.0.0.1:%d/" % s.getsockname()[1]

    def claude(self, *extra, installed=True, url=None):
        """claude.yml played with the inventory's own variables, the injector's CA in a controller's home of the test's,
        and, when `installed`, a Claude Code that prints its environment and its words where the pinned one is. The
        launcher asks for the injector at `url`, the inventory's own when none is given."""
        w = World(here="vault")
        checkout(w.machines["vault"])
        controller(w.machines["vault"])
        home, shared = self.tmp + "/wk", json.loads(w.wk("machine", "inventory").out)["all"]["vars"]
        for path, text, mode in ((self.tmp + "/vault/injector/ca.pem", "the injector's CA\n", 0o644),
                                 (session.claude_bin(home), '#!/bin/sh\nenv\nprintf "word: %s\\n" "$@"\n', 0o755))[:1 + installed]:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(text)
            os.chmod(path, mode)
        return self.play("claude", *extra, wk_controller="vault", wk_controller_home=self.tmp + "/vault", wk_injector_url=url or shared["wk_injector_url"],
                         **{name: shared[name] for name in ("wk_claude_placeholder", "wk_claude_start", "wk_claude_direct", "wk_claude_person", "wk_claude_shell_env")})

    def test_live_the_workstations_claude_launcher_starts_the_pinned_claude_code_as_wk_ai_claude_starts_it_on_a_server(self):
        code, out = self.claude()
        self.assertEqual(code, 0, out)
        home = self.tmp + "/wk"
        with open(home + "/bin/claude") as f:
            launcher = f.read().splitlines()
        # What `wk ai claude` runs on a server, less what makes it an agent's session in a workspace: the marks, the
        # mode and Remote Control.
        w = World(here="lin", commands=[agent_toy])
        w.workspace("x", on="lin")
        w.machines["lin"].files[session.claude_bin("/home/u/wk")] = "claude"
        ran = shlex.split(w.wk("ai", "claude", "x", tty=True).calls[-1])
        self.assertEqual(ran[-3:], session.MODE + ["--remote-control", "x"])
        on_a_server = [word.replace("/home/u/wk", home) for word in ran[ran.index("env"):-3] if not word.startswith(("WK_AGENT=", "WK_WORKSPACE="))]
        settings = home + "/claude-settings.json"
        url = "http://vault:3128/"
        message = ("claude: the injector (%s) does not answer, so Claude Code starts without it: /login signs it in, and the login rests in "
                   "~/.claude/.credentials.json until `wk machine setup localhost`, typed on vault, removes it" % url)
        # Without the injector, the same line with the injector's variables unset instead of set.
        injectors = ("CLAUDE_ENV_FILE", "CLAUDE_SECURESTORAGE_CONFIG_DIR", "HTTPS_PROXY", "NODE_EXTRA_CA_CERTS", "https_proxy")
        direct = ["env"] + [w for var in injectors for w in ("-u", var)] + [word for word in on_a_server[1:] if not word.startswith(tuple(v + "=" for v in injectors))]
        self.assertEqual([line for line in launcher if not line.startswith("# ")], [
            "#!/bin/sh",
            "if curl -s -o /dev/null --max-time 3 %s; then" % url,
            '  exec %s --settings %s "$@"' % (shlex.join(on_a_server), settings),
            "fi",
            "echo %s >&2" % shlex.quote(message),
            'exec %s --settings %s "$@"' % (shlex.join(direct), settings)])
        with open(settings) as f:
            self.assertEqual(json.load(f), {"remoteControlAtStartup": True})
        self.assertEqual(os.stat(home + "/bin/claude").st_mode & 0o777, 0o755)
        code, out = self.claude()
        self.assertEqual((code, "changed=0" in out), (0, True), out)

    def typed(self, launcher="claude"):
        """The launcher typed in a shell that holds logins, an ssh agent and another proxy: (its exit, what it printed on
        stderr, the environment Claude Code was given less a shell's own, and Claude Code's words)."""
        home = self.tmp + "/wk"
        typed_in = dict({name: "a login" for name in human.names()}, PATH=REAL_PATH, HOME=self.tmp, KEPT="kept", SSH_AUTH_SOCK="/agent",
                        HTTPS_PROXY="http://elsewhere:1", https_proxy="http://elsewhere:1", NODE_EXTRA_CA_CERTS="/elsewhere.pem",
                        CLAUDE_SECURESTORAGE_CONFIG_DIR="/elsewhere")
        ran = subprocess.run([home + "/bin/" + launcher, "-p", "say OK"], env=typed_in, capture_output=True, text=True)
        lines = ran.stdout.splitlines()
        got = dict(line.split("=", 1) for line in lines if not line.startswith("word: "))
        # A shell's own, which sh sets for whatever it runs.
        for own in ("PWD", "OLDPWD", "SHLVL", "_"):
            got.pop(own, None)
        return ran.returncode, ran.stderr, got, [line for line in lines if line.startswith("word: ")]

    def test_live_the_launcher_gives_claude_the_injector_and_no_login_whatever_the_shell_it_is_typed_in_holds(self):
        code, out = self.claude(url=self.injector())
        self.assertEqual(code, 0, out)
        home = self.tmp + "/wk"
        code, err, got, words = self.typed()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(got, {"PATH": REAL_PATH, "HOME": self.tmp, "KEPT": "kept", "DISABLE_AUTOUPDATER": "1",
                               "HTTPS_PROXY": "http://vault:3128", "https_proxy": "http://vault:3128",
                               "NODE_EXTRA_CA_CERTS": home + "/injector-ca.pem", "CLAUDE_SECURESTORAGE_CONFIG_DIR": home + "/claude-login",
                               "CLAUDE_ENV_FILE": home + "/claude-env.sh"})
        # What Claude Code sources before each shell command takes the proxy out of it, in a real shell.
        sourced = subprocess.run(["sh", "-c", '. "$CLAUDE_ENV_FILE" && echo "${HTTPS_PROXY-none} ${https_proxy-none} $NODE_EXTRA_CA_CERTS"'],
                                 env=dict(got, PATH=REAL_PATH), capture_output=True, text=True)
        self.assertEqual(sourced.stdout, "none none %s/injector-ca.pem\n" % home)
        self.assertEqual(words, ["word: --settings", "word: " + home + "/claude-settings.json", "word: -p", "word: say OK"])

    def test_live_claude_direct_is_the_persons_own_claude_code_with_their_logins_and_ssh_agent_and_no_injector(self):
        code, out = self.claude(url=self.injector())
        self.assertEqual(code, 0, out)
        self.assertEqual(os.stat(self.tmp + "/wk/bin/claude-direct").st_mode & 0o777, 0o755)
        code, err, got, words = self.typed("claude-direct")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(got, dict({name: "a login" for name in human.names()}, PATH=REAL_PATH, HOME=self.tmp, KEPT="kept",
                                   SSH_AUTH_SOCK="/agent", DISABLE_AUTOUPDATER="1"))
        self.assertEqual(words, ["word: --settings", "word: " + self.tmp + "/wk/claude-settings.json", "word: -p", "word: say OK"])

    def test_live_when_the_injector_does_not_answer_the_launcher_says_so_and_starts_claude_without_it_and_without_its_updater(self):
        url = self.nothing()
        code, out = self.claude(url=url)
        self.assertEqual(code, 0, out)
        home = self.tmp + "/wk"
        code, err, got, words = self.typed()
        self.assertEqual((code, err), (0, "claude: the injector (%s) does not answer, so Claude Code starts without it: /login signs it in, and the "
                                          "login rests in ~/.claude/.credentials.json until `wk machine setup localhost`, typed on vault, removes it\n" % url))
        self.assertEqual(got, {"PATH": REAL_PATH, "HOME": self.tmp, "KEPT": "kept", "DISABLE_AUTOUPDATER": "1"})
        self.assertEqual(words, ["word: --settings", "word: " + home + "/claude-settings.json", "word: -p", "word: say OK"])

    def test_live_a_workstation_is_given_the_ca_and_the_placeholder_and_nothing_of_a_servers_agents_and_keeps_no_claude_login(self):
        at_rest = os.environ["HOME"] + "/.claude/.credentials.json"
        os.makedirs(os.path.dirname(at_rest), exist_ok=True)
        self.addCleanup(shutil.rmtree, os.path.dirname(at_rest))
        with open(at_rest, "w") as f:
            f.write("a login /login wrote\n")
        code, out = self.claude()
        self.assertEqual(code, 0, out)
        home = self.tmp + "/wk"
        with open(home + "/injector-ca.pem") as ca, open(home + "/claude-login/.credentials.json") as login:
            self.assertEqual((ca.read(), json.load(login)), ("the injector's CA\n", json.loads(injector.placeholder())))
        self.assertEqual((os.stat(home + "/claude-login/.credentials.json").st_mode & 0o777, os.path.exists(at_rest)), (0o600, False))
        # Nothing of an agent's on a server: no instructions, no settings, no pi, no env.sh.
        self.assertEqual((sorted(os.listdir(home)), os.listdir(os.path.dirname(at_rest))), (["bin", "cache", "claude-env.sh", "claude-login", "claude-settings.json", "injector-ca.pem"], []))
        self.assertEqual((sorted(os.listdir(home + "/bin")), os.listdir(home + "/cache")), (["claude", "claude-direct"], ["agents"]))

    def test_live_a_claude_code_its_own_updater_installed_is_removed_and_a_persons_own_claude_is_left(self):
        home = os.environ["HOME"]
        for under in (".local/share/claude", ".cache/claude", ".local/state/claude", ".local/bin"):
            os.makedirs(home + "/" + under, exist_ok=True)
            self.addCleanup(shutil.rmtree, home + "/" + under.split("/")[0] + "/" + under.split("/")[1], True)
        os.makedirs(home + "/.local/share/claude/versions")
        os.makedirs(home + "/.cache/claude/staging")
        with open(home + "/.local/share/claude/versions/2.1.346", "w") as f:
            f.write("a Claude Code\n")
        os.symlink(home + "/.local/share/claude/versions/2.1.346", home + "/.local/bin/claude")
        code, out = self.claude()
        self.assertEqual(code, 0, out)
        self.assertEqual([os.path.lexists(home + "/" + path) for path in (".local/bin/claude", ".local/share/claude", ".cache/claude", ".local/state/claude")],
                         [False] * 4)
        with open(home + "/.local/bin/claude", "w") as f:
            f.write("the person's own\n")
        code, out = self.claude()
        self.assertEqual(code, 0, out)
        with open(home + "/.local/bin/claude") as f:
            self.assertEqual(f.read(), "the person's own\n")

    def test_live_a_workstations_env_sh_holds_the_logins_the_store_has_and_gits_push_is_answered_with_the_token(self):
        os.makedirs(self.tmp + "/store")
        for name, value in (("github-user", "me"), ("github-token", "ghp_t 'q'"), ("bugzilla-password", "b pw")):
            with open(self.tmp + "/store/" + name, "w") as f:
                f.write(value + "\n")
        how = {"wk_store": self.tmp + "/store", "wk_logins": [list(pair) for pair in human.env()],
               "wk_helpers": [list(pair) for pair in human.helpers()]}
        code, out = self.play("logins", **how)
        self.assertEqual(code, 0, out)
        self.assertNotIn("ghp_t", out)
        path = self.tmp + "/wk/secrets/env.sh"
        self.assertEqual((os.stat(path).st_mode & 0o777, os.stat(os.path.dirname(path)).st_mode & 0o777), (0o600, 0o700))
        # A shell that has sourced it, as an interactive shell's rc does: the variables, and the real git answered.
        script = '. "$1" && printf "%s|%s|%s|%s\\n" "$GITHUB_COM_USERNAME" "$GITHUB_COM_TOKEN" "$GH_TOKEN" "${' + human.BUGZILLA + '_USERNAME-unset} ${' + human.BUGZILLA + '_PASSWORD-unset}" && git credential fill'
        r = subprocess.run(["sh", "-c", script, "sh", path], input="protocol=https\nhost=github.com\n\n", capture_output=True, text=True,
                           env={"PATH": REAL_PATH, "HOME": self.tmp, "GIT_CONFIG_NOSYSTEM": "1"}, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        # Each login the store holds, the Bugzilla password among them, and none it does not.
        self.assertEqual(r.stdout.splitlines()[0], "me|ghp_t 'q'|ghp_t 'q'|unset b pw")
        self.assertIn("username=me\npassword=ghp_t 'q'\n", r.stdout)
        self.assertEqual(self.play("logins", **how)[0], 0)
        self.assertIn("changed=0", self.play("logins", **how)[1])

    def seed(self):
        """A seed server as the checkout's tasks see one: `ssh` is a script of the test's that runs the command in the
        seed's home, where a real mirror holds main and a branch of each other remote, fetched from repositories of the
        test's. GitHub's URLs are those repositories, by git's own `insteadOf`, in a config the play's git reads.
        WebKit there holds a `git-webkit` of the test's, which says what it was given and marks the checkout set up."""
        git = shutil.which("git", path=REAL_PATH)
        who = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.org", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.org",
                   GIT_CONFIG_GLOBAL="/dev/null")

        def run(*argv, cwd=None):
            r = subprocess.run([git] + list(argv), cwd=cwd, env=who, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)

        urls = dict(mirror.REMOTES, origin=PROJECT["upstream"])
        ups, store = {name: "%s/up/%s" % (self.tmp, name) for name in urls}, self.tmp + "/seed/wk/git/" + PROJECT["mirror"]
        for name, path in ups.items():
            run("init", "--quiet", "--initial-branch", "main" if name == "origin" else name + "-work", path)
            if name == "origin":
                os.makedirs(path + "/Tools/Scripts")
                with open(path + "/Tools/Scripts/git-webkit", "w") as f:
                    f.write('#!/bin/sh\necho "$GITHUB_COM_TOKEN $*" > .git/git-webkit.said\nexec git config webkitscmpy.setup true\n')
                os.chmod(path + "/Tools/Scripts/git-webkit", 0o755)
                run("add", "Tools", cwd=path)
            run("commit", "--quiet", "--allow-empty", "-m", "of " + name, cwd=path)
        for branch in PROJECT["branches"][1:]:
            run("-C", ups["origin"], "branch", branch)
        run("init", "--quiet", "--bare", store)
        for branch in PROJECT["branches"]:
            run("-C", store, "fetch", "--quiet", ups["origin"], "+refs/heads/%s:refs/heads/%s" % (branch, branch))
        run("-C", store, "symbolic-ref", "HEAD", "refs/heads/main")
        for name, _ in mirror.REMOTES:
            run("-C", store, "fetch", "--quiet", ups[name], "+refs/heads/*:refs/remotes/%s/*" % name)
        # The fork is named by its ssh address, as a person's often is: its fetch goes through this ssh, which says what it was
        # given (the key) and serves the path, as the seed's copy goes through it.
        ups["fork"] = "ssh://git@seedhost" + ups["fork"]
        with open(self.tmp + "/bin/ssh", "w") as f:
            f.write('#!/bin/sh\necho "$*" >> %s\nfor last; do :; done\ncd %s && exec sh -c "$last"\n'
                    % (shlex.quote(self.tmp + "/ssh.said"), shlex.quote(self.tmp + "/seed")))
        os.chmod(self.tmp + "/bin/ssh", 0o755)
        with open(self.tmp + "/gitconfig", "w") as f:
            f.write("".join('[url "%s"]\n\tinsteadOf = %s\n' % (ups[name], url) for name, url in urls.items()))
        os.makedirs(self.tmp + "/wk/secrets")
        with open(self.tmp + "/wk/secrets/env.sh", "w") as f:
            f.write("export GITHUB_COM_TOKEN=ghp_t\n")
        with open(self.tmp + "/wk/secrets/ssh-key", "w") as f:
            f.write("-----BEGIN OPENSSH PRIVATE KEY-----\nnot one\n-----END OPENSSH PRIVATE KEY-----\n")
        src = self.tmp + "/home/src/WebKit"
        how = {"wk_workstation_src": src, "wk_project": PROJECT, "wk_seed": "seedhost", "wk_users": {"seedhost": "jm"}, "wk_controller": "vault",
               "wk_store": self.tmp + "/wk/secrets",
               "wk_checkout": lifecycle.checkout(self.tmp + "/wk/git/" + PROJECT["mirror"], src), "wk_git_webkit_setup": webkit.SETUP_ARGV}
        return git, src, how

    def test_live_a_workstations_checkout_is_made_from_the_seeds_mirror_with_every_remote_fetched_and_set_up_for_git_webkit_once(self):
        git, src, how = self.seed()
        heard = src + "/.git/git-webkit.said"
        with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": self.tmp + "/gitconfig"}):
            code, out = self.play("checkout", "-e", "ansible_async_dir=" + self.tmp + "/async", **how)
            self.assertEqual(code, 0, out)

            def said(*argv):
                return subprocess.run([git, "-C", src] + list(argv), capture_output=True, text=True).stdout.strip()

            # As `wk new` leaves a workspace's: GitHub's URLs, every remote's branches there, nothing borrowed.
            self.assertEqual({name: said("config", "--get", "remote.%s.url" % name) for name in ("origin", "wpe", "fork", "forkwpe")},
                             dict(mirror.REMOTES, origin=PROJECT["upstream"]))
            # The fork, an ssh address, was fetched with the git hosts' key the store holds, through no agent (measured on
            # ante, 2026-12-16: without it, "Permission denied (publickey)" ended the setup).
            with open(self.tmp + "/ssh.said") as f:
                fetched = [line for line in f.read().splitlines() if "git-upload-pack" in line]
            self.assertTrue(fetched and all("-o BatchMode=yes -o IdentitiesOnly=yes -i " in line and "/.ssh/wk_git_ed25519 " in line for line in fetched), fetched)
            # (git 2.48 and newer also record each remote's HEAD at the setup's fetch.)
            self.assertEqual([ref for ref in said("for-each-ref", "--format=%(refname)", "refs/remotes").split() if not ref.endswith("/HEAD")],
                             ["refs/remotes/fork/fork-work", "refs/remotes/forkwpe/forkwpe-work", "refs/remotes/origin/main",
                              "refs/remotes/origin/" + PROJECT["branches"][1], "refs/remotes/wpe/wpe-work"])
            self.assertEqual((said("log", "-1", "--format=%s", "wpe/wpe-work"), os.path.exists(src + "/.git/objects/info/alternates"),
                              os.path.exists(self.tmp + "/wk/git/" + PROJECT["mirror"])), ("of wpe", False, False))
            # git-webkit's setup ran once, in the checkout, with the login this machine holds.
            with open(heard) as f:
                self.assertEqual(f.read(), "ghp_t setup --defaults --merge\n")
            self.assertEqual(said("config", "--get", "webkitscmpy.setup"), "true")
            self.assertNotIn("ghp_t", out)
            # Again: nothing is made or set up again, and what the person has there stays.
            os.remove(heard)
            with open(src + "/mine.txt", "w") as f:
                f.write("the person's work\n")
            code, out = self.play("checkout", "-e", "ansible_async_dir=" + self.tmp + "/async", **how)
            self.assertEqual((code, "changed=0" in out, os.path.exists(heard), os.path.exists(src + "/mine.txt")),
                             (0, True, False, True), out)
            # A setup killed while it made the checkout left the mirror's copy beside it: both are made again.
            os.makedirs(self.tmp + "/wk/git/" + PROJECT["mirror"])
            code, out = self.play("checkout", "-e", "ansible_async_dir=" + self.tmp + "/async", **how)
            self.assertEqual((code, os.path.exists(src + "/mine.txt"), os.path.exists(src + "/.git/HEAD"),
                              os.path.exists(self.tmp + "/wk/git/" + PROJECT["mirror"])), (0, False, True, False), out)

    def test_live_a_dry_run_on_a_workstation_with_no_wk_home_yet_writes_nothing(self):
        code, out = self.claude("--check", installed=False)
        self.assertEqual((code, os.path.exists(self.tmp + "/wk")), (0, False), out)


# The kernel's setting as `sysctl` reads it and root alone writes it: a file of the test's. Who asked what goes to `calls`.
    def index(self, says=None, **wheels):
        """A package index as PyPI serves one (a page per project that links its wheels), of wheels the test makes:
        `ansible`, which asks for `ansible-core`, whose `ansible-playbook` says the version it is of (or `says`), and
        `packaging`. Each is at its pin, or the version given for it. The variables that name the index and the pins."""
        made = {}
        for name, requires in (("ansible", "ansible-core"), ("ansible-core", ""), ("packaging", "")):
            version = wheels.get(name.replace("-", "_"), VARS["wk_ansible_wheels"][name]["version"])
            under, module = "%s-%s" % (name.replace("-", "_"), version), "toy_" + name.replace("-", "_")
            files = {module + ".py": 'def main():\n    print("ansible-playbook [core %s]")\n' % (says or version),
                     under + ".dist-info/METADATA": "Metadata-Version: 2.1\nName: %s\nVersion: %s\n%s" % (name, version, requires and "Requires-Dist: %s\n" % requires),
                     under + ".dist-info/WHEEL": "Wheel-Version: 1.0\nGenerator: wk's tests\nRoot-Is-Purelib: true\nTag: py3-none-any\n"}
            if name == "ansible-core":
                files[under + ".dist-info/entry_points.txt"] = "[console_scripts]\nansible-playbook = %s:main\nansible = %s:main\n" % (module, module)
            os.makedirs("%s/index/%s" % (self.tmp, name), exist_ok=True)
            packed = "%s/index/%s/%s-py3-none-any.whl" % (self.tmp, name, under)
            with zipfile.ZipFile(packed, "w") as z:
                for path, text in files.items():
                    z.writestr(path, text)
                z.writestr(under + ".dist-info/RECORD", "".join("%s,,\n" % path for path in list(files) + [under + ".dist-info/RECORD"]))
            with open(packed, "rb") as f:
                made[name] = {"version": version, "sha256": hashlib.sha256(f.read()).hexdigest()}
            with open("%s/index/%s/index.html" % (self.tmp, name), "w") as f:
                f.write('<!DOCTYPE html><html><body><a href="%s#sha256=%s">%s</a></body></html>\n'
                        % (os.path.basename(packed), made[name]["sha256"], os.path.basename(packed)))
        return {"wk_ansible_index": "file://%s/index" % self.tmp, "wk_ansible_wheels": made}

    def venv(self):
        """Skip where this machine's python3 makes no environment with pip in it (Debian's and Ubuntu's python3-venv)."""
        if subprocess.run(["python3", "-c", "import ensurepip, venv"], env=dict(os.environ, PATH=REAL_PATH), stderr=subprocess.DEVNULL).returncode:
            self.skipTest("live: this machine's python3 has no ensurepip (python3-venv)")

    def test_live_ansible_is_the_pinned_wheels_in_an_environment_of_its_own_under_cache_linked_into_bin_and_made_again_when_it_holds_anything_else(self):
        self.venv()
        how, home = self.index(), self.tmp + "/wk"
        at = "%s/cache/ansible-%s" % (home, VARS["wk_ansible_wheels"]["ansible"]["version"])
        self.assertEqual(self.play("ansible", "--check", **how)[0], 0)
        self.assertFalse(os.path.exists(home))

        def holds():
            return sorted(subprocess.run([at + "/bin/python", "-m", "pip", "--disable-pip-version-check", "freeze"], stdout=subprocess.PIPE).stdout.decode().split())

        pins = sorted("%s==%s" % (name, VARS["wk_ansible_wheels"][name]["version"]) for name in ("ansible", "ansible-core", "packaging"))
        code, out = self.play("ansible", **how)
        self.assertEqual((code, holds()), (0, pins), out)
        self.assertEqual([os.readlink("%s/bin/%s" % (home, name)) for name in ("ansible-playbook", "ansible")], [at + "/bin/ansible-playbook", at + "/bin/ansible"])
        self.assertEqual(subprocess.run([home + "/bin/ansible-playbook", "--version"], stdout=subprocess.PIPE).stdout.decode(),
                         "ansible-playbook [core %s]\n" % VARS["wk_ansible_wheels"]["ansible-core"]["version"])
        code, out = self.play("ansible", **how)
        self.assertEqual((code, "changed=0" in out), (0, True), out)
        # Half of one, as a setup killed while pip installed leaves it: made again whole.
        subprocess.run([at + "/bin/python", "-m", "pip", "--disable-pip-version-check", "uninstall", "--yes", "ansible"], stdout=subprocess.DEVNULL, check=True)
        code, out = self.play("ansible", **how)
        self.assertEqual((code, holds(), "changed=0" in out), (0, pins, False), out)
        # A new pin of anything in it, ansible's own aside: the environment is made again with it.
        code, out = self.play("ansible", **self.index(packaging="99.0"))
        self.assertEqual((code, holds()), (0, sorted(pins[:2] + ["packaging==99.0"])), out)

    def test_live_a_wheel_of_another_digest_a_dependency_no_pin_names_and_an_ansible_of_another_version_each_fail_the_setup(self):
        self.venv()
        how, home = self.index(), self.tmp + "/wk"
        wheels = how["wk_ansible_wheels"]
        code, out = self.play("ansible", **dict(how, wk_ansible_wheels=dict(wheels, packaging=dict(wheels["packaging"], sha256="0" * 64))))
        self.assertEqual((code, wheels["packaging"]["sha256"] in out, os.path.lexists(home + "/bin/ansible-playbook")), (2, True, False), out)
        code, out = self.play("ansible", **dict(how, wk_ansible_wheels={name: wheels[name] for name in ("ansible", "packaging")}))
        self.assertEqual((code, os.path.lexists(home + "/bin/ansible-playbook")), (2, False), out)
        self.assertIn("ansible-core", out)
        code, out = self.play("ansible", **self.index(says="2.19.0"))
        self.assertEqual((code, "failed=1" in out), (2, True), out)
        self.assertRegex(out, r"TASK \[workstation : Ask Ansible for its version\] \*+\n(\[ERROR\].*\n(?:.*\n)*?)?fatal:")


SYSCTL = ('#!/bin/sh\nT=%s\necho "${WK_T_ROOT:-user} sysctl $*" >> $T/calls\ncase "$*" in\n"-n kernel.perf_event_paranoid") cat $T/paranoid ;;\n'
          '"-n kernel.perf_event_mlock_kb") cat $T/mlock ;;\n'
          '"-w kernel.perf_event_paranoid="*) [ -n "${WK_T_ROOT-}" ] || { echo "sysctl: permission denied" >&2; exit 1; }; echo "${2#*=}" > $T/paranoid ;;\n'
          '"-w kernel.perf_event_mlock_kb="*) [ -n "${WK_T_ROOT-}" ] || { echo "sysctl: permission denied" >&2; exit 1; }; echo "${2#*=}" > $T/mlock ;;\n'
          '*) exit 64 ;;\nesac\n')


class TestWhatProfiles(unittest.TestCase):
    """The samply role, played alone by a real Ansible on this machine: samply from a release the test makes, and on
    Linux the kernel's setting, which is a file a `sysctl` of the test's reads and root alone writes; `become` reaches
    a `sudo` of the test's, which asks nothing. The kernel here starts as Ubuntu's does, at 4, with 516 kB of perf
    buffer for each core."""

    def setUp(self):
        self.ansible = shutil.which("ansible-playbook", path=REAL_PATH)
        if not self.ansible:
            self.skipTest("live: ansible-playbook is not installed on this machine")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        os.makedirs(self.tmp + "/bin")
        os.makedirs(self.tmp + "/etc")
        for name, script in (("sudo", SUDO), ("sysctl", SYSCTL % self.tmp)):
            with open("%s/bin/%s" % (self.tmp, name), "w") as f:
                f.write(script)
            os.chmod("%s/bin/%s" % (self.tmp, name), 0o755)
        self.kernel(4, 516)

    def kernel(self, level=None, mlock=None):
        """The running kernel's kernel.perf_event_paranoid and kernel.perf_event_mlock_kb, each set first when given."""
        for name, value in (("paranoid", level), ("mlock", mlock)):
            if value is not None:
                with open("%s/%s" % (self.tmp, name), "w") as f:
                    f.write("%d\n" % value)
        with open(self.tmp + "/paranoid") as f, open(self.tmp + "/mlock") as g:
            return int(f.read()), int(g.read())

    def calls(self):
        """What was asked of `sysctl` since the last asking, and by whom."""
        if not os.path.exists(self.tmp + "/calls"):
            return []
        with open(self.tmp + "/calls") as f:
            lines = f.read().splitlines()
        os.remove(self.tmp + "/calls")
        return lines

    def play(self, *extra, **more):
        with open(self.tmp + "/play.yml", "w") as f:
            f.write("- hosts: localhost\n  connection: local\n  gather_facts: false\n  tasks:\n"
                    "    - ansible.builtin.setup:\n        gather_subset: [min]\n"
                    "    - ansible.builtin.include_role:\n        name: samply\n        public: true\n"
                    "    - ansible.builtin.debug:\n        msg: \"from {{ wk_samply_url }} {{ wk_samply_assets[wk_samply_platform].sha256 }}\"\n")
        with open(self.tmp + "/vars.json", "w") as f:
            json.dump(dict({"wk_home": self.tmp + "/wk", "wk_samply_platform": "Linux x86_64", "wk_samply_sysctl": self.tmp + "/etc/60-wk-samply.conf"},
                           **more), f)
        r = subprocess.run([self.ansible, "-i", "localhost,", "-e", "@" + ROOT + "/ansible/group_vars/all.json", "-e", "@" + self.tmp + "/vars.json",
                            "-e", "ansible_python_interpreter={{ ansible_playbook_python }}", *extra, self.tmp + "/play.yml"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.tmp,
                           env=dict(os.environ, PATH=self.tmp + "/bin" + os.pathsep + REAL_PATH, ANSIBLE_ROLES_PATH=ROOT + "/ansible/roles",
                                    ANSIBLE_LOCAL_TEMP=self.tmp + "/local", ANSIBLE_REMOTE_TEMP=self.tmp + "/remote"))
        return r.returncode, r.stdout.decode()

    def release(self):
        """A release as upstream packs one: samply-<target>/samply in a tar.xz. Its URL and its digest."""
        os.makedirs(self.tmp + "/pack/samply-toy")
        with open(self.tmp + "/pack/samply-toy/samply", "w") as f:
            f.write("#!/bin/sh\necho samply 0.13.1\n")
        os.chmod(self.tmp + "/pack/samply-toy/samply", 0o755)
        with tarfile.open(self.tmp + "/samply-toy.tar.xz", "w:xz") as tar:
            tar.add(self.tmp + "/pack/samply-toy", "samply-toy")
        with open(self.tmp + "/samply-toy.tar.xz", "rb") as f:
            return "file://" + self.tmp + "/samply-toy.tar.xz", hashlib.sha256(f.read()).hexdigest()

    def installed(self, says="samply 0.13.1"):
        """A samply already in the cache, so nothing is fetched."""
        os.makedirs(self.tmp + "/wk/cache/samply-0.13.1", exist_ok=True)
        os.makedirs(self.tmp + "/wk/bin", exist_ok=True)
        with open(self.tmp + "/wk/cache/samply-0.13.1/samply", "w") as f:
            f.write("#!/bin/sh\necho %s\n" % says)
        os.chmod(self.tmp + "/wk/cache/samply-0.13.1/samply", 0o755)

    def test_live_samply_is_upstreams_pinned_release_for_a_linux_machine_of_either_architecture_and_an_arm_mac(self):
        self.installed()
        for platform, target, digest in (("Linux x86_64", "x86_64-unknown-linux-gnu", "61875daad67888798690dea3cb2748279df6ac299c5c6a857d67eed7642473d9"),
                                         ("Linux aarch64", "aarch64-unknown-linux-gnu", "aa465162b62830168775b7ff4804bc35049436dcbc29bb3d1ea9f580380ea06a"),
                                         ("Darwin arm64", "aarch64-apple-darwin", "7597239aa3769e75058be5ed359dbfe067f5e7714a5f052c45dd81d509aec17f")):
            code, out = self.play(wk_samply_platform=platform)
            self.assertEqual(code, 0, out)
            self.assertIn("from https://github.com/mstange/samply/releases/download/samply-v0.13.1/samply-%s.tar.xz %s" % (target, digest), out)
        code, out = self.play(wk_samply_platform="Linux riscv64")
        self.assertEqual(code, 2, out)
        self.assertIn("samply 0.13.1 has no pinned release for localhost (Linux riscv64): the pinned ones are for Linux x86_64, Linux aarch64, Darwin arm64", out)

    def test_live_samply_is_fetched_verified_unpacked_under_cache_linked_into_bin_and_asked_its_version_once(self):
        url, digest = self.release()
        how = {"wk_samply_url": url, "wk_samply_assets": {"Linux x86_64": {"target": "toy", "sha256": digest}}}
        self.assertEqual(self.play("--check", **how)[0], 0)
        self.assertFalse(os.path.exists(self.tmp + "/wk") or os.listdir(self.tmp + "/etc"))
        code, out = self.play(**how)
        self.assertEqual(code, 0, out)
        self.assertEqual(os.readlink(self.tmp + "/wk/bin/samply"), self.tmp + "/wk/cache/samply-0.13.1/samply")
        self.assertEqual(subprocess.run([self.tmp + "/wk/bin/samply"], stdout=subprocess.PIPE).stdout, b"samply 0.13.1\n")
        self.assertEqual(os.listdir(self.tmp + "/wk/cache"), ["samply-0.13.1"])
        code, out = self.play(**how)
        self.assertEqual((code, "changed=0" in out), (0, True), out)

    def test_live_a_release_of_another_digest_is_refused_and_nothing_is_linked(self):
        url, digest = self.release()
        code, out = self.play(wk_samply_url=url, wk_samply_assets={"Linux x86_64": {"target": "toy", "sha256": "0" * 64}})
        self.assertEqual(code, 2, out)
        self.assertIn(digest, out)
        self.assertFalse(os.path.lexists(self.tmp + "/wk/bin/samply") or os.path.exists(self.tmp + "/wk/cache/samply-0.13.1"))

    def test_live_a_samply_that_does_not_run_or_says_another_version_fails_the_setup(self):
        for says in ("killed >&2; exit 137", "samply 0.13.10"):
            self.installed(says)
            code, out = self.play()
            self.assertEqual((code, "failed=1" in out), (2, True), out)

    def test_live_on_linux_root_tells_the_kernel_each_setting_once_and_writes_them_for_the_next_start_and_a_kernel_set_freer_is_left(self):
        if not sys.platform.startswith("linux"):
            self.skipTest("the kernel's setting is Linux's")
        self.installed()
        kept, asked = self.tmp + "/etc/60-wk-samply.conf", ["user sysctl -n kernel.perf_event_paranoid", "user sysctl -n kernel.perf_event_mlock_kb"]
        self.assertEqual((self.play("--check")[0], self.calls(), self.kernel(), os.path.exists(kept)), (0, asked, (4, 516), False))
        code, out = self.play()
        self.assertEqual((code, self.calls(), self.kernel()),
                         (0, [asked[0], "root sysctl -w kernel.perf_event_paranoid=1", asked[1], "root sysctl -w kernel.perf_event_mlock_kb=1028"], (1, 1028)), out)
        with open(kept) as f:
            self.assertEqual(f.read().splitlines()[-2:], ["kernel.perf_event_paranoid = 1", "kernel.perf_event_mlock_kb = 1028"])
        code, out = self.play()
        self.assertEqual((code, "changed=0" in out, self.calls()), (0, True, asked), out)
        self.kernel(-1, 4096)
        code, out = self.play()
        self.assertEqual((code, "changed=0" in out, self.calls(), self.kernel()), (0, True, asked, (-1, 4096)), out)


IW = ('#!/bin/sh\nT=%s\necho "${WK_T_ROOT:-user} iw $*" >> $T/calls\ncase "$*" in\n'
      '"dev wlo1 get power_save") echo "Power save: $(cat $T/power)" ;;\n'
      '"dev wlo1 set power_save off") [ -n "${WK_T_ROOT-}" ] || { echo "command failed: Operation not permitted (-1)" >&2; exit 1; }; echo off > $T/power ;;\n'
      '*) echo "command failed: No such device (-19)" >&2; exit 237 ;;\nesac\n')


class TestTheWiFiStaysAwake(unittest.TestCase):
    """The wifi role, played alone by a real Ansible on this machine against an `iw` of the test's, which keeps the
    interface's power saving in a file and lets root alone change it; `become` reaches the test's `sudo`. iw is there,
    so nothing is installed."""

    def setUp(self):
        self.ansible = shutil.which("ansible-playbook", path=REAL_PATH)
        if not self.ansible:
            self.skipTest("live: ansible-playbook is not installed on this machine")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        os.makedirs(self.tmp + "/bin")
        os.makedirs(self.tmp + "/rules")
        for name, script in (("sudo", SUDO), ("iw", IW % self.tmp)):
            with open("%s/bin/%s" % (self.tmp, name), "w") as f:
                f.write(script)
            os.chmod("%s/bin/%s" % (self.tmp, name), 0o755)
        with open(self.tmp + "/power", "w") as f:
            f.write("on\n")

    def calls(self):
        if not os.path.exists(self.tmp + "/calls"):
            return []
        with open(self.tmp + "/calls") as f:
            lines = f.read().splitlines()
        os.remove(self.tmp + "/calls")
        return lines

    def play(self, *extra):
        with open(self.tmp + "/play.yml", "w") as f:
            f.write("- hosts: localhost\n  connection: local\n  gather_facts: false\n  roles:\n    - wifi\n")
        with open(self.tmp + "/vars.json", "w") as f:
            json.dump({"wk_wifi": "wlo1", "wk_wifi_iw": self.tmp + "/bin/iw", "wk_wifi_rule": self.tmp + "/rules/90-wk-wifi-no-powersave.rules"}, f)
        r = subprocess.run([self.ansible, "-i", "localhost,", "-e", "@" + self.tmp + "/vars.json",
                            "-e", "ansible_python_interpreter={{ ansible_playbook_python }}", *extra, self.tmp + "/play.yml"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.tmp,
                           env=dict(os.environ, PATH=self.tmp + "/bin" + os.pathsep + REAL_PATH, ANSIBLE_ROLES_PATH=ROOT + "/ansible/roles",
                                    ANSIBLE_LOCAL_TEMP=self.tmp + "/local", ANSIBLE_REMOTE_TEMP=self.tmp + "/remote"))
        return r.returncode, r.stdout.decode()

    def test_live_root_switches_power_saving_off_once_and_udev_is_told_to_for_every_appearance(self):
        rule, get = self.tmp + "/rules/90-wk-wifi-no-powersave.rules", "user iw dev wlo1 get power_save"
        self.assertEqual((self.play("--check")[0], self.calls(), os.listdir(self.tmp + "/rules")), (0, [get], []))
        code, out = self.play()
        self.assertEqual((code, self.calls()), (0, [get, "root iw dev wlo1 set power_save off"]), out)
        with open(rule) as f:
            self.assertEqual(f.read().splitlines()[-1],
                             'ACTION=="add", SUBSYSTEM=="net", KERNEL=="wlo1", RUN+="%s/bin/iw dev %%k set power_save off"' % self.tmp)
        code, out = self.play()
        self.assertEqual((code, "changed=0" in out, self.calls()), (0, True, [get]), out)

    def test_live_an_interface_iw_does_not_know_fails_the_setup(self):
        with open(self.tmp + "/bin/iw", "w") as f:
            f.write("#!/bin/sh\necho 'command failed: No such device (-19)' >&2\nexit 237\n")
        os.chmod(self.tmp + "/bin/iw", 0o755)
        code, out = self.play()
        self.assertEqual((code, "failed=1" in out, "No such device" in out), (2, True, True), out)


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

    def setup_(self):
        with open(self.tmp + "/vars.json", "w") as f:
            json.dump({"wk_store": self.store, "wk_injector_dir": self.dir}, f)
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
        self.setup_()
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

    def test_live_wk_key_logins_playbook_delivers_the_stored_login_to_the_controller_alone_and_only_when_new(self):
        with open(self.tmp + "/hosts", "w") as f:
            f.write("[controller]\nvault ansible_connection=local\n[linux]\nlin ansible_connection=local\n")
        with open(self.tmp + "/vars.json", "w") as f:
            json.dump({"wk_store": self.store, "wk_controller_home": self.tmp}, f)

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


SUDO = ('#!/bin/sh\nu=\nwhile [ $# -gt 0 ]; do case "$1" in -u) [ "$2" = root ] || u=1; shift 2 ;; -*) shift ;; *) break ;; esac; done\n'
        '[ -z "$u" ] || exec env -u WK_T_ROOT "$@"\nWK_T_ROOT=root exec "$@"\n')
# Each of a Mac's tools the role runs, as a shim: it writes who ran it and its words to `calls`, keeps what it was told
# under `state`, and refuses to change anything unless root runs it.
MAC_TOOL = ('#!/bin/sh\nT=%s\necho "${WK_T_ROOT:-user} ${0##*/} $*" >> $T/calls\n'
            'root() { [ -n "${WK_T_ROOT-}" ] || { echo "$0 $*: not root" >&2; exit 77; }; }\n')
MAC_TOOLS = {
    "xcode-select": 'case "$1" in\n--print-path) cat $T/state/selected ;;\n--switch) root "$@"; test -e $T/state/licence || { echo "selected before its licence: every tool now waits" >&2; exit 70; }; echo "$2/Contents/Developer" > $T/state/selected ;;\nesac\n',
    "xcodebuild": 'case "$*" in\n"-license check") sleep 3600 ;;\n"-license accept") root "$@"; touch $T/state/licence ;;\n'
                  '-checkFirstLaunchStatus) test -e $T/state/launched ;;\n-runFirstLaunch) root "$@"; touch $T/state/launched ;;\n'
                  # The Metal toolchain of one build version, as Xcode 27.2 says it (read on tolken with "uninstalled").
                  '"-showComponent MetalToolchain -buildVersion "*" -json") printf \'{\\n  "buildVersion" : "%s",\\n  "status" : "%s"\\n}\' "$4" '
                  '"$(test -e "$T/state/metal-$4" && echo installed || echo uninstalled)" ;;\n'
                  '"-downloadComponent MetalToolchain -buildVersion "*) touch "$T/state/metal-$4" ;;\n*) exit 64 ;;\nesac\n',
    "mdutil": 'off() { echo "$T/state/spotlight$(echo "$1" | tr / _)"; }\ncase "$1 $2" in\n'
              '"-s "*) printf "%s:\\n\\tIndexing %s. \\n" "$2" "$(test -e "$(off "$2")" && echo disabled || echo enabled)" ;;\n'
              '"-i off") root "$@"; touch "$(off "$3")" ;;\n*) exit 64 ;;\nesac\n',
    # A setting is a file under state/pmset; like pmset, it sets nothing of a key the model does not list.
    "pmset": 'cd $T/state/pmset\ncase "$*" in\n"-g custom") for source in Battery AC; do echo "$source Power:"; '
             'for key in *; do [ "$key" = SleepDisabled ] || echo " $key         $(cat "$key")"; done; done ;;\n'
             '-g) echo "System-wide power settings:"; echo " SleepDisabled		$(cat SleepDisabled)"; echo "Currently in use:" ;;\n'
             '"-a disablesleep 1") root "$@"; echo 1 > SleepDisabled ;;\n'
             '"-a "*) root "$@"; [ -e "$2" ] || { echo "Usage: pmset" >&2; exit 64; }; echo "$3" > "$2" ;;\n*) exit 64 ;;\nesac\n',
    # A preference is a file under state/defaults, its domain's slashes dots (a -currentHost one's under ByHost); a
    # boolean reads 1 or 0, the one integer is the screen saver's idle time, and the one string is the user loginwindow
    # logs in. A domain of /Library is root's to write. AutomaticCheckEnabled is not kept: softwareupdated erases it
    # when the Mac starts (tolken, 2026-12-02), so a setup that wrote it would report a change after every restart.
    # The licence Xcode holds is EA1, and the one agreed to is it once root has accepted.
    "defaults": 'by=\n[ "$1" != -currentHost ] || { by=ByHost.; shift; }\nat="$T/state/defaults/$by$(echo "$2" | tr / .)/$3"\ncase "$1 $3" in\n"read licenseID") echo EA1; exit ;;\n'
                '"read IDELastGMLicenseAgreedTo") test -e $T/state/licence || exit 1; echo EA1; exit ;;\nesac\ncase "$1" in\nread) cat "$at" 2>/dev/null || exit 1 ;;\n'
                'read-type) [ -e "$at" ] || exit 1; case "$3" in autoLoginUser) echo "Type is string" ;; idleTime) echo "Type is integer" ;; *) echo "Type is boolean" ;; esac ;;\n'
                'write) case "$2" in /Library/*) root "$@" ;; esac; [ "$3" != AutomaticCheckEnabled ] || exit 0; mkdir -p "${at%/*}"; case "$4 $5" in "-bool FALSE") echo 0 > "$at" ;; "-string "*|"-int "*) echo "$5" > "$at" ;; '
                '*) exit 64 ;; esac ;;\n*) exit 64 ;;\nesac\n',
    # Whether waking the screen asks for a password, as macOS 27.2.1 says it on its standard error in the logged-in
    # session (both read on tolken, 2026-12-02), and switched off by the user with the account's password on its standard input, which is
    # state/password; another is refused with the error and status a wrong one had there, and changes nothing.
    "sysadminctl": 'case "$*" in\n"-screenLock status") test -e $T/state/unlocked && echo "sysadminctl[1:2] screenLock is off" >&2 || '
                   'echo "sysadminctl[1:2] screenLock delay is immediate" >&2 ;;\n"-screenLock off -password -") cat > $T/state/typed; '
                   'cmp -s $T/state/typed $T/state/password || { echo "sysadminctl[1:2] ### MKBDeviceSetGracePeriod error -17" >&2; exit 239; }; touch $T/state/unlocked ;;\n'
                   '*) exit 64 ;;\nesac\n',
    # Root's way into the logged-in session: what follows runs there.
    "launchctl": 'case "$1" in\nasuser) root "$@"; shift 2; exec "$@" ;;\n*) exit 64 ;;\nesac\n',
    "sw_vers": 'case "$*" in\n-productVersion) cat $T/state/macos ;;\n*) exit 64 ;;\nesac\n',
    # What Apple offers is state/offered. An install keeps its words, one a line, and what it read, and the version
    # in its label is the Mac's once it has restarted, which is the first ssh after it.
    "softwareupdate": 'case "$1" in\n--list) echo "Software Update Tool"; echo; echo "Finding available software"; '
                      'echo "Software Update found the following new or updated software:"; cat $T/state/offered ;;\n'
                      '--install) root "$@"; printf "%s\\n" "$@" > $T/state/words; cat > $T/state/typed; v=${2#macOS }; '
                      'echo "${v%%-*}" > $T/state/next.new; mv $T/state/next.new $T/state/next ;;\n*) exit 64 ;;\nesac\n',
    # The controller's ssh to the Mac: its options, each one word after -o (a KnownHostsCommand split at its space would
    # leave no command to run), then the login, then the command, run here. A Mac that is restarting does not answer.
    "ssh": 'while [ "$1" = -o ]; do shift 2; done\nshift\n'
           '[ ! -e $T/state/next ] || { mv $T/state/next $T/state/macos; echo "ssh: connect to host: Operation timed out" >&2; exit 255; }\n'
           'exec "$@"\n',
}
# AppKit's screens and NSWorkspace as wallpaper.py calls them, after pyobjc: a screen's picture is state/desktop-<n>, and
# a setting returns (done, error).
AERIAL = "/System/Library/CoreServices/DefaultDesktop.heic"
FAKE_APPKIT = '''
class URL:
    def __init__(self, path):
        self.at = path

    def path(self):
        return self.at


class NSScreen:
    def __init__(self, n):
        self.n = n

    @staticmethod
    def screens():
        with open(T + "/state/screens") as f:
            return [NSScreen(n) for n in range(int(f.read()))]


class NSWorkspace:
    @staticmethod
    def sharedWorkspace():
        return NSWorkspace()

    def desktopImageURLForScreen_(self, screen):
        with open("%s/state/desktop-%d" % (T, screen.n)) as f:
            return URL(f.read())

    def setDesktopImageURL_forScreen_options_error_(self, url, screen, options, error):
        import os
        with open(T + "/calls", "a") as f:
            f.write("user setDesktopImageURL %d %s\\n" % (screen.n, url.path()))
        if not os.path.exists(T + "/state/stuck"):
            with open("%s/state/desktop-%d" % (T, screen.n), "w") as f:
                f.write(url.path())
        return True, None
'''
# ctypes as brightness.py calls DisplayServices through it: the main display's level is state/brightness, whether the
# ambient light sensor moves it state/auto; a setting does nothing where state/stuck is.
FAKE_CTYPES = '''
import os


class c_uint32:
    pass


class c_float:
    def __init__(self, value=0.0):
        self.value = value


class c_bool(c_float):
    pass


def byref(box):
    return box


def state(name, value=None):
    if value is not None and not os.path.exists(T + "/state/stuck"):
        with open(T + "/state/" + name, "w") as f:
            f.write(value)
    with open(T + "/state/" + name) as f:
        return f.read()


def called(*words):
    with open(T + "/calls", "a") as f:
        f.write("user %s\\n" % " ".join(map(str, words)))


class Call:
    def __init__(self, run):
        self.run = run

    def __call__(self, *args):
        return self.run(*args)


class CDLL:
    def __init__(self, path):
        self.CGMainDisplayID = Call(lambda: 1)
        self.DisplayServicesCanChangeBrightness = self.DisplayServicesHasAmbientLightCompensation = Call(lambda d: True)
        self.DisplayServicesGetBrightness = Call(lambda d, box: setattr(box, "value", float(state("brightness"))) or 0)
        self.DisplayServicesAmbientLightCompensationEnabled = Call(lambda d, box: setattr(box, "value", state("auto") == "1") or 0)
        self.DisplayServicesSetBrightness = Call(lambda d, level: called("DisplayServicesSetBrightness", d, level) or state("brightness", repr(level)) and 0)
        self.DisplayServicesEnableAmbientLightCompensation = Call(
            lambda d, on: called("DisplayServicesEnableAmbientLightCompensation", d, on) or state("auto", "1" if on else "0") and 0)
'''
LOGIN_WRITE = "defaults write /Library/Preferences/com.apple.loginwindow autoLoginUser -string %s"
UPDATES = ["defaults write %s %s -bool FALSE" % (domain, key) for domain, keys in VARS["wk_updates_off"].items() for key in keys]


# Info-ZIP's unzip as the role calls it, for a machine that has none: `unzip -q <archive> -d <directory>`, modes kept.
UNZIP = ('#!/usr/bin/env python3\nimport os, sys, zipfile\nwith zipfile.ZipFile(sys.argv[2]) as z:\n    for member in z.infolist():\n'
         '        os.chmod(z.extract(member, sys.argv[4]), member.external_attr >> 16)\n')


# pueue as the bench role's screen.yml calls it: `add` runs the task's command at once with sh -c, as `--immediate` starts
# it, and keeps its output; `wait`, `log --json --full` and `remove` as pueue 4.0.5's. Every call is in `calls`, and the
# tasks still held are state/task-<id>.
FAKE_PUEUE = """#!/bin/sh
T=%s
echo "pueue $*" | head -n 1 | sed 's/ -c .*/ -c <script>/' >> $T/calls
while [ "$1" = --config ]; do shift 2; done
case "$1" in
add) id=$(ls $T/state | grep -c '^task-'); while [ "$1" != -- ]; do shift; done; shift
     sh -c "$1" > $T/state/task-$id 2>&1; echo $id ;;
wait) ;;
log) python3 -c 'import json, sys; print(json.dumps({sys.argv[1]: {"output": open(sys.argv[2]).read()}}))' "$2" $T/state/task-$2 ;;
remove) rm $T/state/task-$2 ;;
*) exit 64 ;;
esac
"""
# CoreGraphics as screen_capture.py calls it through ctypes, and ApplicationServices and CoreFoundation as
# accessibility.py does: pueued may record the screen and use Accessibility where state/granted is, and a request is a
# call in `calls`.
FAKE_CG = '''
import os


class Array(type):
    def __mul__(cls, n):
        return lambda *values: list(values)


class c_void_p(metaclass=Array):
    def __init__(self, value=None):
        self.value = value

    @classmethod
    def in_dll(cls, dll, name):
        return cls(name)


class c_char(c_void_p):
    pass


class c_bool:
    pass


class c_long:
    pass


def cast(value, kind):
    return value


def addressof(value):
    return value


class Call:
    def __init__(self, run):
        self.run = run

    def __call__(self, *args):
        return self.run(*args)


def requested(name):
    with open(T + "/calls", "a") as f:
        f.write(name + "\\n")
    return False


class CDLL:
    def __init__(self, path):
        self.CGPreflightScreenCaptureAccess = self.AXIsProcessTrusted = Call(lambda: os.path.exists(T + "/state/granted"))
        self.CGRequestScreenCaptureAccess = Call(lambda: requested("CGRequestScreenCaptureAccess"))
        self.AXIsProcessTrustedWithOptions = Call(lambda options: requested("AXIsProcessTrustedWithOptions"))
        self.CFDictionaryCreate = Call(lambda *args: None)
'''
# The xcode role's brightness.py as the consent scripts run it, in wk's checkout under wk_home: each call is in `calls`.
FAKE_BRIGHTNESS = "import sys\nwith open(%r + '/calls', 'a') as f:\n    f.write('brightness %%s\\n' %% ' '.join(sys.argv[1:]))\n"


class TestPueuedIsAskedForTheScreen(unittest.TestCase):
    """The bench role's screen.yml played alone by a real Ansible on this machine as on a Mac, against a pueue and a
    CoreGraphics of the test's: the request is made by a task of pueued's, only where it may not yet record the screen,
    with the display lit while it asks and set back to wk_display_brightness after (tolken, 2026-12-06: twice the
    panel was raised on a dark screen), and the task is gone after."""
    tasks, request, where = "screen", "CGRequestScreenCaptureAccess", "Screen & System Audio Recording"

    def setUp(self):
        self.ansible = shutil.which("ansible-playbook", path=REAL_PATH)
        if not self.ansible:
            self.skipTest("live: ansible-playbook is not installed on this machine")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        t = self.tmp = tmp.name
        os.makedirs(t + "/state")
        os.makedirs(t + "/fake")
        with open(t + "/fake/ctypes.py", "w") as f:
            f.write("T = %r\n" % t + FAKE_CG)
        os.makedirs(t + "/tools/ansible/roles/xcode/files")
        with open(t + "/tools/ansible/roles/xcode/files/brightness.py", "w") as f:
            f.write(FAKE_BRIGHTNESS % t)
        # Apple's python3 with the test's ctypes: -I would leave PYTHONPATH unread, so it is taken off here alone.
        for path, text in ((t + "/pueue", FAKE_PUEUE % t),
                           (t + "/python3-mac", '#!/bin/sh\n[ "$1" != -I ] || shift\nPYTHONPATH=%s/fake exec %s "$@"\n' % (t, sys.executable))):
            with open(path, "w") as f:
                f.write(text)
            os.chmod(path, 0o755)
        with open(t + "/play.yml", "w") as f:
            f.write("- hosts: localhost\n  connection: local\n  gather_facts: false\n  tasks:\n"
                    "    - ansible.builtin.include_role:\n        name: bench\n        tasks_from: %s\n" % self.tasks)
        with open(t + "/vars.json", "w") as f:
            json.dump({"wk_pueue": [t + "/pueue", "--config", t + "/pueue.yml"], "wk_mac_python": t + "/python3-mac",
                       "wk_consent_wait": 4, "wk_pueued_bin": "/Users/u/wk/pueue/pueued", "wk_home": t}, f)

    def play(self, *extra):
        r = subprocess.run([self.ansible, "-i", "localhost,", "-e", "@" + ROOT + "/ansible/group_vars/all.json", "-e", "@" + self.tmp + "/vars.json",
                            "-e", "ansible_python_interpreter={{ ansible_playbook_python }}", *extra, self.tmp + "/play.yml"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.tmp,
                           env=dict(os.environ, PATH=REAL_PATH, ANSIBLE_ROLES_PATH=ROOT + "/ansible/roles",
                                    ANSIBLE_LOCAL_TEMP=self.tmp + "/local", ANSIBLE_REMOTE_TEMP=self.tmp + "/remote"))
        calls = []
        if os.path.exists(self.tmp + "/calls"):
            with open(self.tmp + "/calls") as f:
                calls = [line.replace(self.tmp, "T") for line in f.read().splitlines()]
            os.remove(self.tmp + "/calls")
        return r.returncode, r.stdout.decode(), calls

    def test_live_a_task_of_pueueds_asks_where_it_may_not_with_the_display_lit_waits_for_the_answer_and_nothing_where_it_may(self):
        pueue = "pueue --config T/pueue.yml "
        asked = [pueue + "add --immediate --print-task-id --group default --label wk:setup -- T/python3-mac -I -c <script>",
                 "brightness 0.7", self.request, "brightness %s" % VARS["wk_display_brightness"],
                 pueue + "wait --quiet 0", pueue + "log 0 --json --full", pueue + "remove 0"]
        # Nobody answers within wk_consent_wait: the display set back all the same, the setup fails, saying what to do at
        # the screen, the task removed.
        code, out, calls = self.play()
        self.assertEqual((code, "failed=1" in out, calls), (2, True, asked), out)
        self.assertIn("answer the panel pueued raised (it stays up): Open System Settings, and pueued switched on in Privacy & Security, "
                      "%s; with no panel, there: +, shift-command-G /Users/u/wk/pueue/pueued, Open. "
                      "Nobody did within 4 s; then type the setup again." % self.where, out)
        self.assertEqual([n for n in os.listdir(self.tmp + "/state") if n.startswith("task-")], [])
        # Answered during the wait: changed, and nothing fails.
        timer = threading.Timer(1.5, lambda: open(self.tmp + "/state/granted", "w").close())
        timer.start()
        self.addCleanup(timer.cancel)
        code, out, calls = self.play()
        self.assertEqual((code, "changed=1" in out, "failed=1" in out, calls), (0, True, False, asked), out)
        # Granted already: nothing asked, the display untouched.
        code, out, calls = self.play()
        self.assertEqual((code, "changed=0" in out, calls), (0, True, [asked[0]] + asked[4:]), out)
        code, out, calls = self.play("--check")
        self.assertEqual((code, calls), (0, []), out)

    def test_live_a_task_that_says_neither_fails_the_setup_and_is_removed(self):
        with open(self.tmp + "/fake/ctypes.py", "w") as f:
            f.write("raise ImportError('no ctypes here')\n")
        code, out, calls = self.play()
        self.assertEqual((code, "failed=1" in out, calls[-1]), (2, True, "pueue --config T/pueue.yml remove 0"), out)


class TestPueuedIsAskedForAccessibility(TestPueuedIsAskedForTheScreen):
    """The bench role's accessibility.yml, as screen.yml above."""
    tasks, request, where = "accessibility", "AXIsProcessTrustedWithOptions", "Accessibility"


class TestThePasswordLoginwindowReads(unittest.TestCase):
    """/etc/kcpassword as lib/wk/provision/kcpassword.py makes it. The expected bytes are worked by hand from the rule
    its sources publish (a zero byte after the password, zero bytes to a multiple of 12, each XOR-ed with the key's
    next byte): none of them publishes a file's bytes."""

    def test_a_password_is_xored_with_the_key_after_a_zero_byte_and_padded_to_twelve(self):
        self.assertEqual(kcpassword.encode("password").hex(), "0de82150a5d3af8ea3b91f7d")
        self.assertEqual(kcpassword.KEY.hex(), "7d895223d2bcddeaa3b91f")

    def test_every_length_ends_in_a_zero_byte_so_a_password_of_twelve_is_twenty_four_bytes(self):
        cycle = kcpassword.KEY * 4
        for length, size in ((0, 12), (11, 12), (12, 24), (13, 24), (23, 24), (24, 36)):
            made = kcpassword.encode("x" * length)
            self.assertEqual(len(made), size, length)
            self.assertEqual(bytes(a ^ b for a, b in zip(made, cycle)), b"x" * length + b"\0" * (size - length), length)
        self.assertEqual(kcpassword.encode(""), kcpassword.KEY + kcpassword.KEY[:1])

    def test_a_password_is_its_utf8_bytes(self):
        self.assertEqual(kcpassword.encode("\u00e9")[:3], bytes((0xc3 ^ 0x7d, 0xa9 ^ 0x89, 0x52)))

    def test_the_stores_file_is_read_without_its_newline_and_the_file_written_is_the_owners_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            for text, password in (("password\n", "password"), ("two words \n", "two words "), ("bare", "bare")):
                with open(tmp + "/stored", "w") as f:
                    f.write(text)
                self.assertEqual(kcpassword.main(["kcpassword.py", tmp + "/stored", tmp + "/made"]), 0)
                with open(tmp + "/made", "rb") as f:
                    self.assertEqual(f.read(), kcpassword.encode(password))
                self.assertEqual(os.stat(tmp + "/made").st_mode & 0o777, 0o600)


class TestWhatAMacIsGiven(unittest.TestCase):
    """The xcode role's task files, each played alone by a real Ansible on this machine. Root's steps run against shims
    of a Mac's tools: `become` reaches a `sudo` of the test's, which asks nothing, as a Mac's does once the line a person
    typed gave its user sudo with no password. The build tools are fetched from releases the test packs as upstream
    packs them. Nothing here is a Mac's own answer."""

    def setUp(self):
        self.ansible = shutil.which("ansible-playbook", path=REAL_PATH)
        if not self.ansible:
            self.skipTest("live: ansible-playbook is not installed on this machine")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        os.makedirs(self.tmp + "/bin")
        os.makedirs(self.tmp + "/state")
        for name, script in dict(MAC_TOOLS, sudo=None).items():
            with open("%s/bin/%s" % (self.tmp, name), "w") as f:
                f.write(MAC_TOOL % self.tmp + script if script else SUDO)
            os.chmod("%s/bin/%s" % (self.tmp, name), 0o755)
        os.makedirs(self.tmp + "/state/pmset")
        # A fresh Mac: it sleeps.
        for path, text in (("selected", "/Library/Developer/CommandLineTools"), ("pmset/SleepDisabled", "0"), ("pmset/sleep", "1"),
                           ("pmset/displaysleep", "10"), ("pmset/disksleep", "10"), ("pmset/lowpowermode", "0")):
            with open("%s/state/%s" % (self.tmp, path), "w") as f:
                f.write(text + "\n")

    def play(self, tasks, *extra, **more):
        with open(self.tmp + "/play.yml", "w") as f:
            f.write("- hosts: localhost\n  connection: local\n  gather_facts: false\n  tasks:\n"
                    "    - ansible.builtin.setup:\n        gather_subset: [min]\n"
                    "    - ansible.builtin.include_role:\n        name: xcode\n        tasks_from: %s\n" % tasks)
        with open(self.tmp + "/vars.json", "w") as f:
            json.dump(dict({"wk_home": self.tmp + "/wk", "wk_root": ROOT, "wk_store": self.tmp + "/store",
                            "wk_kcpassword": self.tmp + "/state/kcpassword", "wk_xcodebuild": "xcodebuild"}, **more), f)
        r = subprocess.run([self.ansible, "-i", "localhost,", "-e", "@" + ROOT + "/ansible/group_vars/all.json", "-e", "@" + self.tmp + "/vars.json",
                            "-e", "ansible_python_interpreter={{ ansible_playbook_python }}", *extra, self.tmp + "/play.yml"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.tmp,
                           env=dict(os.environ, PATH=self.tmp + "/bin" + os.pathsep + REAL_PATH, ANSIBLE_ROLES_PATH=ROOT + "/ansible/roles",
                                    ANSIBLE_LOCAL_TEMP=self.tmp + "/local", ANSIBLE_REMOTE_TEMP=self.tmp + "/remote"))
        return r.returncode, r.stdout.decode()

    def releases(self, **scripts):
        """A release of each build tool as its project packs one for a Mac (read from the real ones, 2026-12-01): cmake's
        application in a directory in a tar.gz, ninja alone in a zip, ccache in a directory in a tar.gz. Each program
        says its pinned version, or runs the script given for it. The variables that name each release and its digest."""
        how = {}
        for name, under in (("cmake", "cmake-%s-macos-universal/CMake.app/Contents/bin/cmake"), ("ninja", "ninja"), ("ccache", "ccache-%s-darwin/ccache")):
            version = VARS["wk_%s_version" % name]
            path = "%s/pack/%s" % (self.tmp, under.replace("%s", version))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write("#!/bin/sh\n%s\n" % scripts.get(name, "echo %s version %s" % (name, version)))
            os.chmod(path, 0o755)
            packed = "%s/%s.release" % (self.tmp, name)
            if name == "ninja":
                with zipfile.ZipFile(packed, "w") as z:
                    z.write(path, "ninja")
            else:
                with tarfile.open(packed, "w:gz") as tar:
                    tar.add(os.path.dirname(path) if name == "ccache" else "%s/pack/cmake-%s-macos-universal" % (self.tmp, version),
                            under.split("/")[0].replace("%s", version))
            with open(packed, "rb") as f:
                how.update({"wk_%s_url" % name: "file://" + packed, "wk_%s_sha256" % name: hashlib.sha256(f.read()).hexdigest()})
        if not shutil.which("unzip", path=REAL_PATH):
            with open(self.tmp + "/bin/unzip", "w") as f:
                f.write(UNZIP)
            os.chmod(self.tmp + "/bin/unzip", 0o755)
        return how

    def test_live_cmake_ninja_and_ccache_are_fetched_verified_unpacked_under_cache_linked_into_bin_and_asked_their_version_once(self):
        how, cache = self.releases(), self.tmp + "/wk/cache"
        self.assertEqual(self.play("tools", "--check", **how)[0], 0)
        self.assertFalse(os.path.exists(self.tmp + "/wk"))
        code, out = self.play("tools", **how)
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(os.listdir(cache)), ["ccache-4.12.3", "cmake-4.1.6", "ninja-1.13.2"])
        self.assertEqual({name: program[len(self.tmp):] for name, program in webkit.mac_tools(self.tmp + "/wk").items()},
                         {"cmake": "/wk/cache/cmake-4.1.6/CMake.app/Contents/bin/cmake", "ninja": "/wk/cache/ninja-1.13.2/ninja",
                          "ccache": "/wk/cache/ccache-4.12.3/ccache"})
        for name, program in webkit.mac_tools(self.tmp + "/wk").items():
            self.assertEqual(os.readlink("%s/wk/bin/%s" % (self.tmp, name)), program)
            self.assertEqual(subprocess.run(["%s/wk/bin/%s" % (self.tmp, name), "--version"], stdout=subprocess.PIPE).stdout.decode(),
                             "%s version %s\n" % (name, VARS["wk_%s_version" % name]))
        code, out = self.play("tools", **how)
        self.assertEqual((code, "changed=0" in out), (0, True), out)
        # A new pin is fetched beside the old one, which `wk gc` then reclaims; the others are left as they are.
        shutil.rmtree(cache + "/ninja-1.13.2")
        code, out = self.play("tools", **how)
        self.assertEqual((code, sorted(os.listdir(cache))), (0, ["ccache-4.12.3", "cmake-4.1.6", "ninja-1.13.2"]), out)

    def test_live_a_release_of_another_digest_is_refused_and_a_tool_that_does_not_run_or_says_another_version_fails_the_setup(self):
        how = self.releases()
        code, out = self.play("tools", **dict(how, wk_ccache_sha256="0" * 64))
        self.assertEqual((code, how["wk_ccache_sha256"] in out, os.path.lexists(self.tmp + "/wk/bin/ccache")), (2, True, False), out)
        for script in ("echo killed >&2; exit 137", "echo ccache version 4.12.30"):
            shutil.rmtree(self.tmp + "/wk")
            shutil.rmtree(self.tmp + "/pack")
            code, out = self.play("tools", **self.releases(ccache=script))
            self.assertEqual((code, "failed=1" in out), (2, True), out)
            self.assertRegex(out, r"failed: \[localhost\] \(item=ccache 4\.12\.3\)")

    def calls(self, who="root"):
        """What `who` ran since the last asking."""
        if not os.path.exists(self.tmp + "/calls"):
            return []
        with open(self.tmp + "/calls") as f:
            lines = f.read().splitlines()
        os.remove(self.tmp + "/calls")
        return [line[len(who) + 1:] for line in lines if line.startswith(who + " ")]

    def test_live_xcode_is_selected_its_licence_accepted_and_its_first_launch_run_by_root_each_once(self):
        code, out = self.play("select", "--check")
        self.assertEqual((code, self.calls()), (0, []), out)
        code, out = self.play("select")
        self.assertEqual((code, "changed=4" in out), (0, True), out)
        self.assertEqual(self.calls(), ["xcodebuild -license accept", "xcodebuild -runFirstLaunch", "xcode-select --switch /Applications/Xcode.app"])
        self.assertEqual(os.listdir(self.tmp + "/state").count("metal-" + VARS["wk_metal_toolchain"]), 1)
        code, out = self.play("select")
        self.assertEqual((code, "changed=0" in out, self.calls()), (0, True, []), out)

    def test_live_the_pinned_metal_toolchain_is_downloaded_by_the_user_once_after_the_first_launch_and_before_xcode_is_selected(self):
        ask = "xcodebuild -showComponent MetalToolchain -buildVersion %s -json" % VARS["wk_metal_toolchain"]
        get = "xcodebuild -downloadComponent MetalToolchain -buildVersion %s" % VARS["wk_metal_toolchain"]
        code, out = self.play("select")
        with open(self.tmp + "/calls") as f:
            said = f.read().splitlines()
        self.assertEqual((code, [line for line in said if "Component" in line or "Launch" in line or "--switch" in line]),
                         (0, ["user xcodebuild -checkFirstLaunchStatus", "root xcodebuild -runFirstLaunch", "user " + ask, "user " + get,
                              "root xcode-select --switch /Applications/Xcode.app"]), out)
        self.calls()
        code, out = self.play("select")
        again = self.calls("user")
        self.assertEqual((code, "changed=0" in out, again.count(ask), again.count(get)), (0, True, 1, 0), out)

    def wheels(self, *extra, says=None):
        """The wheels task file against a python3 of the test's: pip's freeze reads state/pip, an install writes there
        each line of the file it is given as pip freeze names it (the wheel's own capitals), and the import says the
        pyobjc-core held, or what the test makes it say, or fails as Xcode's python3 does with none."""
        script = (MAC_TOOL % self.tmp) + (
            'case "$*" in\n'
            '"-m pip --disable-pip-version-check freeze --user") cat $T/state/pip 2>/dev/null; true ;;\n'
            '"-m pip "*" install "*) for a; do f=$a; done; cp "$f" $T/state/asked; '
            'sed "s/ .*//; s/cocoa/Cocoa/; s/quartz/Quartz/" "$f" > $T/state/pip ;;\n'
            '"-c "*) %s ;;\n*) exit 64 ;;\nesac\n') % (
            'echo %s' % says if says else
            'v=$(sed -n "s/^pyobjc-core==//p" $T/state/pip 2>/dev/null); [ -n "$v" ] || { echo "ModuleNotFoundError: No module named objc" >&2; exit 1; }; echo $v')
        with open(self.tmp + "/bin/python3.9", "w") as f:
            f.write(script)
        os.chmod(self.tmp + "/bin/python3.9", 0o755)
        return self.play("wheels", *extra, wk_mac_python=self.tmp + "/bin/python3.9")

    def test_live_the_users_python3_is_given_the_pinned_pyobjc_and_scipy_by_digest_once_and_imports_them(self):
        code, out = self.wheels("--check")
        self.assertEqual((code, self.calls("user")), (0, ["python3.9 -m pip --disable-pip-version-check freeze --user"]), out)
        code, out = self.wheels()
        self.assertEqual(code, 0, out)
        installs = [call for call in self.calls("user") if " install " in call]
        self.assertEqual(len(installs), 1, out)
        self.assertRegex(installs[0], r"^python3\.9 -m pip --disable-pip-version-check --no-cache-dir install --user --no-warn-script-location "
                                      r"--require-hashes --only-binary :all: --index-url https://pypi\.org/simple -r \S+/requirements\.txt$")
        with open(self.tmp + "/state/asked") as f:
            self.assertEqual(f.read(), "".join("%s==%s%s\n" % (name, wheel["version"], "".join(" --hash=sha256:" + d for d in wheel["sha256"]))
                                               for name, wheel in VARS["wk_mac_wheels"].items()))
        self.assertEqual(sorted(name for name in VARS["wk_mac_wheels"]), ["numpy", "pyobjc-core", "pyobjc-framework-applicationservices", "pyobjc-framework-cocoa",
                                                                          "pyobjc-framework-coretext", "pyobjc-framework-quartz", "scipy"])
        self.assertEqual(len(VARS["wk_mac_wheels"]["numpy"]["sha256"]), 2)
        code, out = self.wheels()
        self.assertEqual((code, "changed=0" in out, [c for c in self.calls("user") if " install " in c]), (0, True, []), out)

    def test_live_another_pyobjc_held_is_replaced_by_the_pins_and_an_import_that_says_another_version_fails_the_setup(self):
        with open(self.tmp + "/state/pip", "w") as f:
            f.write("pyobjc-core==10.3\npyobjc-framework-Cocoa==10.3\n")
        code, out = self.wheels()
        self.assertEqual((code, len([c for c in self.calls("user") if " install " in c])), (0, 1), out)
        code, out = self.wheels(says="10.3")
        self.assertEqual((code, "failed=1" in out), (2, True), out)
        os.remove(self.tmp + "/state/pip")
        code, out = self.wheels("--check")
        self.assertEqual((code, "No module named" in out), (0, False), out)

    def test_live_a_step_already_taken_is_not_taken_again(self):
        for name in ("licence", "launched"):
            with open("%s/state/%s" % (self.tmp, name), "w") as f:
                f.write("")
        with open("%s/state/metal-%s" % (self.tmp, VARS["wk_metal_toolchain"]), "w") as f:
            f.write("")
        code, out = self.play("select")
        self.assertEqual((code, "changed=1" in out, self.calls()), (0, True, ["xcode-select --switch /Applications/Xcode.app"]), out)

    def changes(self):
        """What root ran since the last asking that was not a question (the updates' module asks as root)."""
        return [call for call in self.calls() if not call.startswith("defaults read")]

    def test_live_the_macs_state_is_declared_by_root_each_setting_once_and_only_where_it_differs(self):
        """One volume is already off, the model lists no powernap, and lowpowermode has its value already."""
        with open(self.tmp + "/state/spotlight_", "w") as f:
            f.write("")
        code, out = self.play("quiet", "--check")
        self.assertEqual((code, self.changes()), (0, []), out)
        code, out = self.play("quiet")
        self.assertEqual(code, 0, out)
        with open(self.tmp + "/calls") as f:
            asked = [line for line in f.read().splitlines() if line.startswith("user ")]
        self.assertEqual(asked, ["user mdutil -s /", "user mdutil -s /System/Volumes/Data", "user pmset -g custom", "user pmset -g"])
        self.assertEqual(self.changes(), ["mdutil -i off /System/Volumes/Data", "pmset -a sleep 0", "pmset -a displaysleep 0",
                                          "pmset -a disksleep 0", "pmset -a disablesleep 1"] + UPDATES)
        code, out = self.play("quiet")
        self.assertEqual((code, "changed=0" in out, self.changes()), (0, True, []), out)
        # The controller holds no password for this Mac: nothing of automatic login is written, and nothing failed.
        self.assertEqual((os.path.exists(self.tmp + "/state/kcpassword"), "autoLoginUser" in out), (False, False))

    def test_live_a_mac_whose_password_the_controller_holds_is_given_it_as_loginwindow_reads_it_and_logs_its_user_in_once(self):
        """The password has a byte of the key's in the key's place, which is a zero byte of the file, and is 12 long."""
        password, made, login = "}pass wo\u00e9rd", self.tmp + "/state/kcpassword", LOGIN_WRITE % getpass.getuser()
        os.makedirs(self.tmp + "/store/mac/localhost")
        with open(self.tmp + "/store/mac/localhost/password", "w") as f:
            f.write(password + "\n")
        code, out = self.play("quiet", "--check")
        self.assertEqual((code, self.changes(), os.path.exists(made)), (0, [], False), out)
        code, out = self.play("quiet")
        self.assertEqual((code, self.changes()[-1]), (0, login), out)
        with open(made, "rb") as f:
            self.assertEqual(f.read(), kcpassword.encode(password))
        self.assertEqual((len(kcpassword.encode(password)), kcpassword.encode(password)[0], os.stat(made).st_mode & 0o777), (24, 0, 0o600))
        # No copy of it is left on the controller, and none of its text is printed.
        self.assertEqual([name for name in os.listdir(self.tmp + "/local") if not name.startswith("ansible-")], [])
        self.assertNotIn(password, out)
        code, out = self.play("quiet")
        self.assertEqual((code, "changed=0" in out, self.changes()), (0, True, []), out)
        # A new password in the store is the next setup's to write; the user is named already.
        with open(self.tmp + "/store/mac/localhost/password", "w") as f:
            f.write("another\n")
        code, out = self.play("quiet")
        self.assertEqual((code, "changed=1" in out, self.changes()), (0, True, []), out)
        with open(made, "rb") as f:
            self.assertEqual(f.read(), kcpassword.encode("another"))

    def screen(self, *extra, screens=2, shown=(), password=None, held=None, display=("0.4063", "1")):
        """The screen task file, its wallpaper.py run by this machine's python3 against an AppKit of the test's: a Mac
        with `screens` screens, the first ones showing the pictures `shown` and the rest the aerial default, where nothing
        has been shown yet; a setting
        of a picture is a call of the user's, and does nothing where state/stuck is. The display's level and whether it is
        automatic are `display`, where nothing has set them yet: tolken's, with automatic brightness on, by default. The account's password is
        state/password as sysadminctl reads it, and `held` is the controller's copy, if it holds one."""
        os.makedirs(self.tmp + "/pyobjc", exist_ok=True)
        with open(self.tmp + "/pyobjc/AppKit.py", "w") as f:
            f.write("T = %r\n" % self.tmp + FAKE_APPKIT)
        with open(self.tmp + "/pyobjc/Foundation.py", "w") as f:
            f.write("from AppKit import URL\n\nclass NSURL:\n    fileURLWithPath_ = URL\n")
        with open(self.tmp + "/pyobjc/ctypes.py", "w") as f:
            f.write("T = %r\n" % self.tmp + FAKE_CTYPES)
        for name, value in zip(("brightness", "auto"), display):
            if not os.path.exists("%s/state/%s" % (self.tmp, name)):
                with open("%s/state/%s" % (self.tmp, name), "w") as f:
                    f.write(value)
        with open(self.tmp + "/bin/python3-mac", "w") as f:
            f.write("#!/bin/sh\nPYTHONPATH=%s/pyobjc exec %s \"$@\"\n"
                    % (self.tmp, sys.executable))
        os.chmod(self.tmp + "/bin/python3-mac", 0o755)
        with open(self.tmp + "/state/screens", "w") as f:
            f.write("%d\n" % screens)
        for n in range(screens):
            if not os.path.exists("%s/state/desktop-%d" % (self.tmp, n)):
                with open("%s/state/desktop-%d" % (self.tmp, n), "w") as f:
                    f.write(shown[n] if n < len(shown) else AERIAL)
        if password is not None:
            with open(self.tmp + "/state/password", "w") as f:
                f.write(password + "\n")
        if held is not None:
            os.makedirs(self.tmp + "/store/mac/localhost", exist_ok=True)
            with open(self.tmp + "/store/mac/localhost/password", "w") as f:
                f.write(held + "\n")
        return self.play("screen", *extra, wk_mac_python=self.tmp + "/bin/python3-mac")

    def state(self, name):
        with open("%s/state/%s" % (self.tmp, name)) as f:
            return f.read()

    def shown(self):
        return [open("%s/state/desktop-%d" % (self.tmp, n)).read() for n in range(2)]

    def test_live_the_session_is_given_no_screen_saver_no_password_to_wake_it_and_a_still_desktop_each_once(self):
        """The password is one a template could take for a list and trim: it arrives as its own bytes and a newline."""
        password, still = "[1e5] ", VARS["wk_wallpaper"]
        code, out = self.screen("--check", password=password, held=password)
        self.assertEqual((code, [c for c in self.every_call() if " read" not in c and "status" not in c]), (0, []), out)
        self.assertEqual((os.path.exists(self.tmp + "/state/unlocked"), self.shown()), (False, [AERIAL, AERIAL]))
        code, out = self.screen()
        self.assertEqual((code, "changed=4" in out), (0, True), out)
        self.assertEqual([c for c in self.every_call() if " read" not in c and "status" not in c],
                         ["user defaults -currentHost write com.apple.screensaver idleTime -int 0",
                          "root launchctl asuser %d sudo -n -u %s sysadminctl -screenLock off -password -" % (os.getuid(), getpass.getuser()),
                          "user sysadminctl -screenLock off -password -",
                          "user setDesktopImageURL 0 " + still, "user setDesktopImageURL 1 " + still,
                          "user DisplayServicesEnableAmbientLightCompensation 1 False",
                          "user DisplayServicesSetBrightness 1 %s" % VARS["wk_display_brightness"]])
        self.assertEqual((self.state("brightness"), self.state("auto")), (repr(VARS["wk_display_brightness"]), "0"))
        with open(self.tmp + "/state/defaults/ByHost.com.apple.screensaver/idleTime") as f:
            self.assertEqual(f.read(), "0\n")
        with open(self.tmp + "/state/typed") as f:
            self.assertEqual(f.read(), password + "\n")
        self.assertEqual((os.path.exists(self.tmp + "/state/unlocked"), self.shown(), password in out), (True, [still, still], False))
        code, out = self.screen()
        self.assertEqual((code, "changed=0" in out, [c for c in self.every_call() if " read" not in c and "status" not in c]), (0, True, []), out)

    def test_live_only_a_screen_showing_another_picture_is_set_and_with_no_password_held_waking_is_left_as_it_is(self):
        still = VARS["wk_wallpaper"]
        code, out = self.screen(shown=(still,), password="hunter2", display=(repr(VARS["wk_display_brightness"]), "0"))
        self.assertEqual((code, "changed=2" in out), (0, True), out)
        self.assertEqual([c for c in self.every_call() if "setDesktop" in c or "sysadminctl" in c],
                         ["root launchctl asuser %d sudo -n -u %s sysadminctl -screenLock status" % (os.getuid(), getpass.getuser()),
                          "user sysadminctl -screenLock status", "user setDesktopImageURL 1 " + still])
        self.assertEqual((os.path.exists(self.tmp + "/state/unlocked"), self.shown()), (False, [still, still]))

    def test_live_the_display_is_given_only_what_differs_the_level_or_the_sensor_and_one_that_does_not_stay_fails(self):
        pin = VARS["wk_display_brightness"]
        code, out = self.screen(display=("0.5", "0"))
        self.assertEqual((code, "changed=3" in out), (0, True), out)
        self.assertEqual([c for c in self.every_call() if "DisplayServices" in c], ["user DisplayServicesSetBrightness 1 %s" % pin])
        with open(self.tmp + "/state/auto", "w") as f:
            f.write("1")
        code, out = self.screen()
        self.assertEqual((code, "changed=1" in out), (0, True), out)
        self.assertEqual([c for c in self.every_call() if "DisplayServices" in c], ["user DisplayServicesEnableAmbientLightCompensation 1 False"])
        with open(self.tmp + "/state/brightness", "w") as f:
            f.write("%r" % (pin + 0.0004))      # a level read back as the float it became
        code, out = self.screen()
        self.assertEqual((code, "changed=0" in out, [c for c in self.every_call() if "DisplayServices" in c]), (0, True, []), out)
        with open(self.tmp + "/state/brightness", "w") as f:
            f.write("0.5")
        for name in ("desktop-0", "desktop-1"):
            os.remove("%s/state/%s" % (self.tmp, name))
        open(self.tmp + "/state/stuck", "w").close()
        code, out = self.screen(shown=(VARS["wk_wallpaper"],) * 2)
        self.assertEqual((code, "failed=1" in out, "display 1 was set to %s, and reads 0.5000" % pin in out), (2, True, True), out)

    def test_live_a_password_sysadminctl_refuses_or_a_picture_that_does_not_stay_fails_the_setup_and_prints_no_password(self):
        code, out = self.screen(password="hunter2", held="hunter3")
        self.assertEqual((code, "failed=1" in out, "hunter" in out, os.path.exists(self.tmp + "/state/unlocked")), (2, True, False, False), out)
        shutil.rmtree(self.tmp + "/store")
        open(self.tmp + "/state/stuck", "w").close()
        code, out = self.screen(password="hunter2")
        self.assertEqual((code, "failed=1" in out, "a screen still shows %s" % AERIAL in out), (2, True, True), out)

    def macos(self, version, *offered):
        """A Mac on `version` that Apple offers the labels `offered`, and the variables its role is played with: the
        inventory's ssh options, a second between two askings, and a place of the test's for a started task's record."""
        for name, text in (("macos", version + "\n"), ("offered", "".join(
                "* Label: %s\n\tTitle: %s, Version: %s, Size: 17012345KiB, Recommended: YES, Action: restart, \n"
                % (label, label.split("-")[0], label.split("-")[0].split()[-1]) for label in offered))):
            with open("%s/state/%s" % (self.tmp, name), "w") as f:
                f.write(text)
        return {"ansible_ssh_common_args": shlex.join(ALIVE), "wk_macos_poll": 1, "wk_macos_minutes": 1, "ansible_async_dir": self.tmp + "/async"}

    def every_call(self):
        with open(self.tmp + "/calls") as f:
            lines = f.read().splitlines()
        os.remove(self.tmp + "/calls")
        return lines

    def test_live_a_mac_at_the_pinned_macos_is_asked_its_version_and_nothing_else(self):
        how = self.macos(VARS["wk_macos_version"])
        code, out = self.play("macos", **how)
        self.assertEqual((code, "changed=0" in out, self.every_call()), (0, True, ["user sw_vers -productVersion"]), out)

    def test_live_a_mac_on_another_macos_is_updated_by_root_with_the_password_on_stdin_and_waited_for_through_its_restart_once(self):
        """The password is one a template could take for a list and trim: it arrives as its own bytes and a newline."""
        password, login = "[1e5] ", getpass.getuser()
        how = self.macos("26.7.3", "Command Line Tools for Xcode-27.2", "macOS 27.2.1-26B131", "macOS 27.3-26C50")
        os.makedirs(self.tmp + "/store/mac/localhost")
        with open(self.tmp + "/store/mac/localhost/password", "w") as f:
            f.write(password + "\n")
        code, out = self.play("macos", "--check", **how)
        self.assertEqual((code, self.every_call()), (0, ["user sw_vers -productVersion", "user softwareupdate --list"]), out)
        code, out = self.play("macos", **how)
        self.assertEqual(code, 0, out)
        with open(self.tmp + "/state/words") as words, open(self.tmp + "/state/typed") as typed, open(self.tmp + "/state/macos") as now:
            self.assertEqual((words.read().splitlines(), typed.read(), now.read()),
                             (["--install", "macOS 27.2.1-26B131", "--restart", "--agree-to-license", "--user", login, "--stdinpass"],
                              password + "\n", "27.2.1\n"))
        calls = self.every_call()
        asked = "user ssh -o BatchMode=yes %s %s@localhost sw_vers -productVersion" % (" ".join(ALIVE), login)
        self.assertEqual(calls[:2], ["user sw_vers -productVersion", "user softwareupdate --list"])
        self.assertEqual([call for call in calls if call.startswith("root ")],
                         ["root softwareupdate --install macOS 27.2.1-26B131 --restart --agree-to-license --user %s --stdinpass" % login])
        # The controller asked until the Mac said the pin: once at least while it restarted, and once after.
        self.assertEqual((set(call for call in calls if " ssh " in call), calls.count(asked) >= 2, calls[-1]),
                         ({asked}, True, "user sw_vers -productVersion"), calls)
        # Nothing of the password is printed, and nothing of the started task is left.
        self.assertNotIn(password, out)
        self.assertEqual(os.listdir(self.tmp + "/async"), [])
        code, out = self.play("macos", **how)
        self.assertEqual((code, "changed=0" in out, self.every_call()), (0, True, ["user sw_vers -productVersion"]), out)

    def test_live_a_pinned_macos_that_is_not_offered_fails_the_setup_naming_what_is_and_nothing_is_installed(self):
        for offered, said in ((["macOS 27.2.10-26B900", "macOS 27.3-26C50"], "it offers macOS 27.2.10-26B900, macOS 27.3-26C50"), ([], "it offers nothing")):
            how = self.macos("26.7.3", *offered)
            os.makedirs(self.tmp + "/store/mac/localhost", exist_ok=True)
            with open(self.tmp + "/store/mac/localhost/password", "w") as f:
                f.write("password\n")
            code, out = self.play("macos", **how)
            self.assertEqual((code, self.every_call()), (2, ["user sw_vers -productVersion", "user softwareupdate --list"]), out)
            self.assertIn("localhost is on macOS 26.7.3, and `softwareupdate --list` there offers no update to the pinned 27.2.1: " + said, out)

    def test_live_without_the_accounts_password_a_mac_on_another_macos_fails_the_setup_naming_wk_key_set_before_anything_is_asked_of_apple(self):
        how = self.macos("26.7.3", "macOS 27.2.1-26B131")
        code, out = self.play("macos", **how)
        self.assertEqual((code, self.every_call()), (2, ["user sw_vers -productVersion"]), out)
        self.assertIn("localhost is on macOS 26.7.3, not the pinned 27.2.1, and the controller holds no password of its account to install "
                      "the update with: `wk key set mac/localhost/password`, then this again", out)


class TestPodmanIsNewEnough(unittest.TestCase):
    """The sdk role's podman.yml played alone by a real Ansible against a podman of the test's: one older than the pin
    fails the setup naming the version found and that the machine's admins upgrade it (the person, 2026-12-04)."""

    def setUp(self):
        self.ansible = shutil.which("ansible-playbook", path=REAL_PATH)
        if not self.ansible:
            self.skipTest("live: ansible-playbook is not installed on this machine")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        with open(self.tmp + "/play.yml", "w") as f:
            f.write("- hosts: localhost\n  connection: local\n  gather_facts: false\n  tasks:\n"
                    "    - ansible.builtin.include_role:\n        name: sdk\n        tasks_from: podman\n")

    def play(self, version):
        with open(self.tmp + "/podman", "w") as f:
            f.write("#!/bin/sh\necho 'podman version %s'\n" % version)
        os.chmod(self.tmp + "/podman", 0o755)
        r = subprocess.run([self.ansible, "-i", "localhost,", "-e", "@" + ROOT + "/ansible/group_vars/all.json",
                            "-e", "ansible_python_interpreter={{ ansible_playbook_python }}", self.tmp + "/play.yml"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.tmp,
                           env=dict(os.environ, PATH=self.tmp + ":" + REAL_PATH, ANSIBLE_ROLES_PATH=ROOT + "/ansible/roles",
                                    ANSIBLE_LOCAL_TEMP=self.tmp + "/local", ANSIBLE_REMOTE_TEMP=self.tmp + "/remote"))
        return r.returncode, " ".join(r.stdout.decode().split())

    def test_live_moose_and_buildbox4s_pass_unchanged_and_debian_12s_fails_naming_it_and_its_admins(self):
        self.assertEqual(VARS["wk_podman_minimum"], "4.9")
        for version in ("4.9.3", "5.4.2"):
            code, out = self.play(version)
            self.assertEqual((code, "failed=0" in out, "changed=0" in out), (0, True, True), out)
        code, out = self.play("4.3.1")
        self.assertEqual(code, 2, out)
        self.assertIn("podman 4.3.1 on localhost is older than 4.9, which wk needs: before it, `podman update` bounds a container's "
                      "init alone, and the container's builds run under no ceiling of its own. The admins of localhost must "
                      "upgrade podman to 4.9 or later; then `wk machine setup localhost` again.", out)

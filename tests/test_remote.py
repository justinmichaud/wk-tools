"""A remote machine: one somebody else runs, which wk names in a workstation's ssh config and does nothing else to."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest

from tests import REAL_PATH, ROOT
from tests.provision import checkout, controller
from tests.world import World
from wk.api import server
from wk.core import conf

FAR = "kind=remote\nuser=me\nhost=far-1\ngateway=gw.example"
CONFS = {"desk": "kind=workstation", "lin": "kind=linux\nuser=jm", "box": "kind=linux\nuser=jm\ngateway=gw.example:2222",
         "vault": "kind=controller", "far": FAR, "near": "kind=remote\nuser=you"}
MACHINES = os.path.join(ROOT, "machines")
TEMPLATE = os.path.join(ROOT, "ansible", "roles", "workstation", "templates", "ssh_config.j2")
# What the template itself said of the two machines before their confs did, to the byte (devbox-arm64-2 is the fleet's since S7).
BEFORE = ["Host devbox-arm64-2\n  HostName bbox-12-arm64\n  User jmichaud\n  ProxyJump igalia.com\n",
          "Host devbox-armhf-2\n  HostName bbox-12-armhf\n  User jmichaud\n  ProxyJump igalia.com\n"]
LIN = "Host lin\n  User jm\n  ServerAliveInterval 30\n  ServerAliveCountMax 6\n"


def make(confs=CONFS, here="vault"):
    w = World(here=here, confs=confs)
    checkout(w.machines[here])
    controller(w.machines[here])
    return w


class TestConf(unittest.TestCase):
    def test_it_is_a_kind_that_holds_no_workspace_and_its_keys_are_its_literals(self):
        c = conf.parse("far", FAR)
        self.assertEqual((c.kind, c.holds_workspaces, c.values), ("remote", False, {"user": "me", "host": "far-1", "gateway": "gw.example"}))

    def test_its_gateway_does_not_make_it_a_shared_machine(self):
        self.assertEqual((conf.parse("far", FAR).gateway, conf.parse("box", CONFS["box"]).gateway), (None, "gw.example:2222"))

    def test_one_without_a_user_is_refused(self):
        with self.assertRaises(conf.ConfError) as caught:
            conf.parse("far", "kind=remote\nhost=far-1", "machines/far.conf")
        self.assertEqual(str(caught.exception), "machines/far.conf: kind=remote needs user=, the login ssh uses there")


class TestInventory(unittest.TestCase):
    def setUp(self):
        self.inventory = json.loads(make().wk("machine", "inventory").out)

    def test_a_remote_machine_is_in_no_group_and_has_no_variables(self):
        self.assertEqual({name: group["hosts"] for name, group in self.inventory.items() if "hosts" in group},
                         {"workstation": ["desk"], "linux": ["box", "lin"], "mac": [], "controller": ["vault"]})
        self.assertEqual(sorted(self.inventory["_meta"]["hostvars"]), ["box", "desk", "lin", "vault"])

    def test_it_is_named_once_with_what_its_conf_says_of_ssh_and_is_no_user_or_gateway_of_the_fleets(self):
        shared = self.inventory["all"]["vars"]
        self.assertEqual(shared["wk_remotes"], {"far": {"user": "me", "host": "far-1", "gateway": "gw.example"}, "near": {"user": "you"}})
        self.assertEqual((shared["wk_users"], shared["wk_gateways"]), ({"box": "jm", "lin": "jm"}, {"box": "gw.example:2222"}))
        self.assertNotIn('"far"', json.dumps({key: value for key, value in self.inventory.items() if key != "all"}))


class TestCommands(unittest.TestCase):
    def refused(self, *words):
        r = make().wk(*words)
        self.assertEqual((r.code, r.out, r.effects), (1, "", []))
        self.assertEqual([line for line in r.calls if "ansible-playbook" in line], [], "no playbook runs")
        return r.err

    def test_it_is_listed_with_its_kind(self):
        self.assertEqual(make().wk("machine", "ls").out.splitlines()[2:4], ["far                  remote", "lin                  linux"])

    def test_setup_of_one_is_refused_saying_what_it_is(self):
        self.assertEqual(self.refused("machine", "setup", "far"), "error: far is a remote machine, which somebody else runs: "
                         "wk names it in a workstation's ssh config and sets nothing up there\n")

    def test_install_of_one_is_refused_saying_what_it_is(self):
        self.assertEqual(self.refused("machine", "install", "far"), "error: far is a remote machine, which somebody else runs, "
                         "and install puts an operating system on a server of yours\n")

    def test_a_check_of_one_or_from_one_is_refused_saying_what_it_is(self):
        self.assertEqual(self.refused("machine", "check", "far"), "error: far holds no workspace: it is a remote machine\n    servers: box, lin\n")
        self.assertEqual(self.refused("machine", "check", "lin", "--from", "far"),
                         "error: far is a remote machine, and a check is typed from a workstation\n")

    def test_saving_one_is_refused_saying_what_it_is(self):
        self.assertEqual(self.refused("machine", "save", "far"), "error: far is a remote machine, and only a workstation's settings are saved\n")

    def test_no_command_of_a_machines_runs_on_one(self):
        w = make()
        for words, where in ((("ls",), "a workstation or the controller or a Linux server or a Mac server (box, desk, lin, vault)"),
                             (("stop",), "a Linux server or a Mac server (box, lin)"), (("machine", "ls"), "the controller (vault)")):
            r = w.wk(*words, on="far")
            self.assertEqual((r.code, r.out, r.calls), (1, "", []), words)
            self.assertEqual(r.err, "error: wk %s runs on %s, and this is far, a remote machine: `--on <machine>` types it there\n" % (" ".join(words), where))

    def test_the_api_answers_one_nothing(self):
        w = make()
        for method, path in (("GET", "/ws"), ("PUT", "/ws/x"), ("POST", "/logins")):
            self.assertEqual(server.answer(w.inv("vault"), method, path, "far"),
                             (403, {"message": "far is a remote machine, which wk only names: it asks the controller nothing"}))
        self.assertNotIn("/home/u/wk/ws/x", w.machines["vault"].files)


class TestTheWorkstationsSshConfig(unittest.TestCase):
    """The workstation role's ssh config template, rendered by a real Ansible as the role's task renders it."""

    def render(self, **variables):
        playbook = shutil.which("ansible-playbook", path=REAL_PATH)
        if not playbook:
            self.skipTest("live: ansible-playbook is not installed on this machine")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with open(tmp.name + "/play.yml", "w") as f:
            f.write("- hosts: localhost\n  connection: local\n  gather_facts: false\n  tasks:\n    - ansible.builtin.copy:\n"
                    "        content: \"{{ lookup('ansible.builtin.template', '%s') }}\"\n        dest: %s/config\n        mode: '0600'\n"
                    % (TEMPLATE, tmp.name))
        with open(tmp.name + "/vars.json", "w") as f:
            json.dump(variables, f)
        r = subprocess.run([playbook, "-i", "localhost,", "-e", "@" + tmp.name + "/vars.json", "-e",
                            "ansible_python_interpreter={{ ansible_playbook_python }}", tmp.name + "/play.yml"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=tmp.name,
                           env=dict(os.environ, PATH=REAL_PATH, ANSIBLE_LOCAL_TEMP=tmp.name + "/local", ANSIBLE_REMOTE_TEMP=tmp.name + "/remote"))
        self.assertEqual(r.returncode, 0, r.stdout.decode())
        with open(tmp.name + "/config") as f:
            text = f.read()
        return [block + "\n" for block in text[:-1].split("\n\n")]

    def test_live_the_remote_machine_left_in_the_tree_is_the_host_the_template_named_to_the_byte(self):
        """devbox-arm64-2 is a shared machine of the fleet since S7; devbox-armhf-2 is still only named."""
        confs = {}
        for entry in sorted(os.listdir(MACHINES)):
            with open(os.path.join(MACHINES, entry)) as f:
                confs[entry[:-len(".conf")]] = f.read()
        here = next(name for name, text in confs.items() if "kind=controller\n" in text)
        shared = json.loads(make(confs, here).wk("machine", "inventory").out)["all"]["vars"]
        blocks = self.render(wk_users=shared["wk_users"], wk_remotes=shared["wk_remotes"])
        self.assertEqual([block for block in blocks if block.startswith("Host devbox-armhf")], BEFORE[1:])
        self.assertEqual(len(blocks), 1 + len(shared["wk_users"]) + len(shared["wk_remotes"]),
                         "the comment, a Host per fleet machine, and one per remote machine (devbox-armhf-2 and, since K21b-22, the boards' rescues)")
        with open(TEMPLATE) as f:
            source = f.read()
        self.assertEqual([name for name in list(confs) + ["bbox", "igalia", "Igalia"] if name in source], [])

    def test_live_a_remote_machine_says_only_what_its_conf_does(self):
        blocks = self.render(wk_users={"lin": "jm"}, wk_remotes={"near": {"user": "you"}, "far": {"user": "me", "host": "far-1", "gateway": "gw"}})
        self.assertEqual(blocks[1:], [LIN, "Host far\n  HostName far-1\n  User me\n  ProxyJump gw\n", "Host near\n  User you\n"])

    def test_live_no_remote_machine_is_no_block(self):
        self.assertEqual(self.render(wk_users={"lin": "jm"}, wk_remotes={})[1:], [LIN])

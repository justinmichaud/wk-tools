"""`wk machine save` is a front to Ansible: its refusals, the `ansible-playbook` line that runs ansible/save.yml, and what
it says of the saved files."""

import os
import shutil
import subprocess
import tempfile
import unittest

from tests import REAL_PATH, ROOT
from tests.provision import checkout, controller
from tests.world import World
from wk.core.machine import Result

CONFS = {"desk": "kind=workstation", "lin": "kind=linux\nuser=jm", "vault": "kind=controller"}
LINE = ["ansible-playbook", "-i", ROOT + "/ansible/inventory.py", "--limit", "desk", ROOT + "/ansible/save.yml"]
SAVED = "ansible/roles/workstation/files"
GNOME = ROOT + "/" + SAVED + "/gnome"
DUMP = """[org/gnome/Ptyxis/Profiles/491ed247]
opacity=1.0

[org/gnome/Ptyxis/Shortcuts]
copy-clipboard='<Shift><Control>c'

[org/gnome/nm-applet/eap/2adb305e]
ignore-ca-cert=false

[org/gnome/shell]
command-history=['r']
favorite-apps=['dev.zed.Zed.desktop']
looking-glass-history=['global']
welcome-dialog-last-shown-version='48.0'

[org/gnome/shell/weather]
locations=[<(uint32 2, <('Edmonton', 'CYED')>)>]

[org/gnome/shell/world-clocks]
locations=@av []

[org/gtk/settings/file-chooser]
last-folder-path='/home/jm/Downloads'
last-selected-power-profile='performance'
sort-order='ascending'
"""
KEPT = """[org/gnome/Ptyxis/Shortcuts]
copy-clipboard='<Shift><Control>c'

[org/gnome/shell]
favorite-apps=['dev.zed.Zed.desktop']

[org/gnome/shell/world-clocks]
locations=@av []

[org/gtk/settings/file-chooser]
sort-order='ascending'
"""


def make():
    w = World(here="vault", confs=CONFS)
    checkout(w.machines["vault"])
    controller(w.machines["vault"])
    w.machines["vault"].on(("ansible-playbook", "-i"), "")
    return w


class TestMachineSave(unittest.TestCase):
    def setUp(self):
        self.w = make()

    def played(self, r):
        return [line[len("[vault] "):].split() for line in r.calls if line.startswith("[vault] ansible-playbook -i")]

    def test_it_is_one_ansible_playbook_of_save_yml_limited_to_the_workstation_whose_exit_code_it_returns(self):
        r = self.w.wk("machine", "save", "desk")
        self.assertEqual((r.code, self.played(r)), (0, [LINE]))
        self.w.machines["vault"].on(("ansible-playbook", "-i"), Result(2))
        self.assertEqual(self.w.wk("machine", "save", "desk").code, 2)

    def test_it_names_what_changed_and_how_to_keep_it(self):
        self.w.machines["vault"].on(("git", "-C", ROOT, "status", "--porcelain", "--", SAVED), " M %s/gnome/settings.dconf\n M %s/zed/settings.json\n" % (SAVED, SAVED))
        err = self.w.wk("machine", "save", "desk").err
        self.assertIn("desk's settings are saved in %s/%s, changed:\n M %s/gnome/settings.dconf\n M %s/zed/settings.json\n" % (ROOT, SAVED, SAVED, SAVED), err)
        self.assertIn("keep them: git -C %s commit -m \"desk's settings\" -- %s && git -C %s push" % (ROOT, SAVED, ROOT), err)

    def test_unchanged_settings_are_said_to_be(self):
        self.w.machines["vault"].on(("git", "-C", ROOT, "status", "--porcelain", "--", SAVED), "")
        self.assertIn("desk's settings are saved in %s/%s, unchanged" % (ROOT, SAVED), self.w.wk("machine", "save", "desk").err)

    def test_a_server_is_refused(self):
        r = self.w.wk("machine", "save", "lin")
        self.assertEqual((r.code, r.err, self.played(r)), (1, "error: lin is a Linux server, and only a workstation's settings are saved\n", []))


class TestTheGnomeSettingsSaved(unittest.TestCase):
    """The role's filter, run by a real awk as save.yml runs it, and save.yml itself, run by a real Ansible against a
    scratch checkout and a `dconf` of the test's."""

    def filtered(self, text):
        r = subprocess.run(["awk", "-f", GNOME + "/filter.awk"], input=text.encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           env=dict(os.environ, PATH=REAL_PATH))
        self.assertEqual((r.returncode, r.stderr), (0, b""))
        return r.stdout.decode()

    def test_the_filter_drops_what_is_one_machines_or_one_moments_and_keeps_the_rest(self):
        self.assertEqual(self.filtered(DUMP), KEPT)

    def test_the_settings_in_the_role_are_already_filtered(self):
        with open(GNOME + "/settings.dconf") as f:
            saved = f.read()
        self.assertEqual(self.filtered(saved), saved)
        self.assertIn("[org/gnome/desktop/interface]\n", saved)

    def test_live_save_yml_writes_the_workstations_filtered_dump_and_zeds_files_into_the_checkout(self):
        ansible = shutil.which("ansible-playbook", path=REAL_PATH)
        if not ansible:
            self.skipTest("live: ansible-playbook is not installed on this machine")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home, root = tmp.name + "/home", tmp.name + "/checkout"
        os.makedirs(home + "/.config/zed")
        os.makedirs(root + "/" + SAVED + "/gnome")
        os.makedirs(tmp.name + "/bin")
        for name in ("settings.json", "keymap.json"):
            with open(home + "/.config/zed/" + name, "w") as f:
                f.write("{}\n")
        with open(tmp.name + "/dump", "w") as f:
            f.write(DUMP + "\n")
        with open(tmp.name + "/bin/dconf", "w") as f:
            f.write('#!/bin/sh\ntest "$*" = "dump /" && cat %s/dump\n' % tmp.name)
        os.chmod(tmp.name + "/bin/dconf", 0o755)
        with open(tmp.name + "/hosts", "w") as f:
            f.write("[workstation]\ndesk ansible_connection=local\n")
        r = subprocess.run([ansible, "-i", tmp.name + "/hosts", "--limit", "desk", "-e", "wk_root=" + root, "-e",
                            "ansible_python_interpreter={{ ansible_playbook_python }}", ROOT + "/ansible/save.yml"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=tmp.name,
                           env=dict(os.environ, HOME=home, PATH=tmp.name + "/bin" + os.pathsep + REAL_PATH,
                                    ANSIBLE_LOCAL_TEMP=tmp.name + "/local", ANSIBLE_REMOTE_TEMP=tmp.name + "/remote"))
        self.assertEqual(r.returncode, 0, r.stdout.decode())
        with open(root + "/" + SAVED + "/gnome/settings.dconf") as f:
            self.assertEqual(f.read(), KEPT)
        self.assertEqual(sorted(os.listdir(root + "/" + SAVED + "/zed")), ["keymap.json", "settings.json"])

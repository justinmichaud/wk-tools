"""The sdk role's checkout of webkit-container-sdk, run by a real Ansible against a repository of the test's: cloned at
the image's tag, and refused when the version it declares is not the image's."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest

from tests import REAL_PATH, ROOT
from wk.webkit import PROJECT
from wk.workspace.place import sdk

TAG = PROJECT["sdk_image"].rsplit(":", 1)[1]


class TestTheSdkCheckout(unittest.TestCase):
    def setUp(self):
        self.ansible = shutil.which("ansible-playbook", path=REAL_PATH)
        if not self.ansible:
            self.skipTest("live: ansible-playbook is not installed on this machine")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.repo = self.tmp + "/upstream"
        with open(self.tmp + "/play.yml", "w") as f:
            f.write("- hosts: localhost\n  connection: local\n  gather_facts: false\n  tasks:\n"
                    "    - ansible.builtin.include_role:\n        name: sdk\n        tasks_from: checkout\n")
        with open(self.tmp + "/vars.json", "w") as f:
            json.dump({"wk_home": self.tmp + "/wk", "wk_project": PROJECT, "wk_sdk_repo": "file://" + self.repo}, f)

    def git(self, *words):
        subprocess.run(["git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@example.org"] + list(words), check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=dict(os.environ, PATH=REAL_PATH))

    def upstream(self, version, tag):
        """The repository, its print-sdk-version saying `version`, tagged `tag` (a later commit on main says another)."""
        os.makedirs(self.repo + "/scripts/helpers")
        self.git("init", "-q", "-b", "main")
        for says in (version, "9.9-v9-later"):
            with open(self.repo + "/scripts/helpers/print-sdk-version", "w") as f:
                f.write("#!/bin/sh\necho %s\n" % says)
            os.chmod(self.repo + "/scripts/helpers/print-sdk-version", 0o755)
            self.git("add", "-A")
            self.git("commit", "-q", "-m", says)
            if says == version:
                self.git("tag", tag)

    def play(self):
        r = subprocess.run([self.ansible, "-i", "localhost,", "-e", "@" + self.tmp + "/vars.json", "-e",
                            "ansible_python_interpreter={{ ansible_playbook_python }}", self.tmp + "/play.yml"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.tmp,
                           env=dict(os.environ, PATH=REAL_PATH, ANSIBLE_ROLES_PATH=ROOT + "/ansible/roles",
                                    ANSIBLE_LOCAL_TEMP=self.tmp + "/local", ANSIBLE_REMOTE_TEMP=self.tmp + "/remote"))
        return r.returncode, r.stdout.decode()

    def test_live_it_is_cloned_at_the_images_tag_where_the_driver_looks_and_a_second_run_changes_nothing(self):
        self.upstream(TAG, "wkdev-sdk-" + TAG)
        rc, out = self.play()
        self.assertEqual(rc, 0, out)
        with open(sdk(self.tmp + "/wk") + "/scripts/helpers/print-sdk-version") as f:
            self.assertEqual(f.read(), "#!/bin/sh\necho %s\n" % TAG)
        rc, out = self.play()
        self.assertEqual((rc, "changed=0" in out), (0, True), out)

    def test_live_a_tag_whose_checkout_makes_another_version_is_refused(self):
        self.upstream("2.0-v1-abc", "wkdev-sdk-" + TAG)
        rc, out = self.play()
        self.assertEqual(rc, 2, out)
        self.assertIn("makes containers of 2.0-v1-abc, not of the pinned " + PROJECT["sdk_image"], out)

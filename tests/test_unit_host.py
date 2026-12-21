"""Every user unit wk installs starts on the machine whose setup installed it alone: systemd's ConditionHost, the
machine's own name as gethostname gives it. A home that several machines mount (buildbox2, 3 and 4 share one) is the
same ~/.config/systemd/user on each, and a unit enabled there by one machine's setup was started by another's user
manager (DESIGN.md, Shared machines)."""

import configparser
import glob
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import tempfile
import unittest

from tests import REAL_PATH, ROOT

ROLES = os.path.join(ROOT, "ansible", "roles")
# What each template reads besides the condition, as a setup would give it.
VARIABLES = {"wk_pueued": ["/h/wk/cache/pueue/pueued", "--config", "/h/wk/pueue/pueue.yml"], "wk_pueue_dir": "/h/wk/pueue", "wk_root": "/h/wk/tools",
             "wk_injector_dir": "/h/wk/injector", "wk_injector_port": 3128, "wk_gateway_run": "/h/wk/run",
             "wk_controller_home": "/h/wk", "wk_controller_address": "100.64.0.1"}
# wk's share is a drop-in of the user manager's own user.slice, and is left without the condition: a slice whose
# condition failed would be worse than a limit that bounds only the person's own processes on the other machine.
SLICE = os.path.join(ROLES, "pueue", "templates", "share.conf.j2")


def read(path):
    with open(path) as f:
        return f.read()


def units():
    """Every template of a user unit, or of a unit's drop-in, that a role writes: each with a [Unit] or [Service]."""
    return sorted(path for path in glob.glob(os.path.join(ROLES, "*", "templates", "*.j2"))
                  if re.search(r"^\[(Unit|Service)\]$", read(path), re.M))


def unit_host():
    """The expression site.yml gives every play for the machine's name."""
    return re.search(r'^    wk_unit_host: "(.*)"$', read(os.path.join(ROOT, "ansible", "site.yml")), re.M).group(1)


class TestTheUnits(unittest.TestCase):
    def test_they_are_wks_four_units_and_the_podman_sockets_drop_in(self):
        self.assertEqual([os.path.relpath(path, ROLES) for path in units()],
                         ["controller/templates/wk-api.service.j2", "controller/templates/wk-injector.service.j2",
                          "gateway/templates/wk-tunnel.service.j2", "pueue/templates/wk-pueued.service.j2",
                          "sdk/templates/podman.socket.conf.j2"])

    def test_the_machines_name_is_the_one_gethostname_gives(self):
        self.assertEqual(unit_host(), "{{ ansible_facts['nodename'] }}")

    def test_the_tunnel_is_the_controllers_and_names_the_controller(self):
        tasks = read(os.path.join(ROLES, "gateway", "tasks", "main.yml"))
        self.assertIn("argv: [sh, -c, 'id -u && tailscale ip -4 && uname -n']\n  delegate_to: \"{{ wk_controller }}\"\n", tasks)
        self.assertIn('    wk_unit_host: "{{ wk_controller_ids.stdout_lines[2] }}"\n  delegate_to: "{{ wk_controller }}"\n', tasks)

    def test_the_podman_socket_is_started_after_its_drop_in_is_read(self):
        tasks = read(os.path.join(ROLES, "sdk", "tasks", "main.yml"))
        self.assertLess(tasks.index("dest: \"{{ ansible_facts['env']['HOME'] }}/.config/systemd/user/podman.socket.d/wk.conf\""),
                        tasks.index("    name: podman.socket\n    scope: user\n    enabled: true\n    state: started\n    daemon_reload: true\n"))

    def test_the_share_is_given_no_condition(self):
        self.assertNotIn("Condition", read(SLICE))


class TestLive(unittest.TestCase):
    """Each template as a real Ansible renders it with this machine's facts, and a real systemd's verdict on it."""

    @classmethod
    def setUpClass(cls):
        playbook = shutil.which("ansible-playbook", path=REAL_PATH)
        if not playbook:
            raise unittest.SkipTest("live: ansible-playbook is not installed on this machine")
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = cls.tmp.name
        tasks = "".join("    - ansible.builtin.template:\n        src: %s\n        dest: %s/%d\n        mode: '0644'\n" % (path, tmp, n)
                        for n, path in enumerate(units()))
        with open(tmp + "/play.yml", "w") as f:
            f.write("- hosts: localhost\n  connection: local\n  gather_facts: false\n  vars:\n    wk_unit_host: \"%s\"\n  tasks:\n"
                    "    - ansible.builtin.setup:\n        gather_subset: [min]\n%s" % (unit_host(), tasks))
        with open(tmp + "/vars.json", "w") as f:
            json.dump(VARIABLES, f)
        r = subprocess.run([playbook, "-i", "localhost,", "-e", "@" + tmp + "/vars.json", "-e",
                            "ansible_python_interpreter={{ ansible_playbook_python }}", tmp + "/play.yml"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=tmp,
                           env=dict(os.environ, PATH=REAL_PATH, ANSIBLE_LOCAL_TEMP=tmp + "/local", ANSIBLE_REMOTE_TEMP=tmp + "/remote"))
        if r.returncode != 0:
            cls.tmp.cleanup()
            raise AssertionError(r.stdout.decode())
        cls.rendered = {path: read("%s/%d" % (tmp, n)) for n, path in enumerate(units())}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def conditions(self):
        for path, text in self.rendered.items():
            parser = configparser.ConfigParser(interpolation=None, strict=False)
            parser.optionxform = str
            parser.read_string(text)
            yield path, parser

    def test_live_each_names_this_machine_in_its_unit_section(self):
        for path, parser in self.conditions():
            with self.subTest(os.path.basename(path)):
                self.assertEqual(parser.get("Unit", "ConditionHost"), socket.gethostname())

    def test_live_systemd_holds_the_condition_true_here_and_false_on_another_machine(self):
        analyze = shutil.which("systemd-analyze", path=REAL_PATH)
        if not analyze:
            self.skipTest("live: this machine has no systemd")
        for path, parser in self.conditions():
            with self.subTest(os.path.basename(path)):
                condition = "ConditionHost=" + parser.get("Unit", "ConditionHost")
                here = subprocess.run([analyze, "condition", condition], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                other = subprocess.run([analyze, "condition", condition + "-other"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.assertEqual((here.returncode, other.returncode), (0, 1))

    def test_live_pueueds_pid_file_goes_before_its_start_when_it_names_no_pueued(self):
        """moose, 2026-12-21: after a reboot the pid file named tailscaled, and pueued refused to start, every 5 s."""
        if not os.path.isdir("/proc/self"):
            self.skipTest("live: this machine has no /proc")
        path = next(p for p in self.rendered if p.endswith("wk-pueued.service.j2"))
        parser = next(parser for p, parser in self.conditions() if p == path)
        with tempfile.TemporaryDirectory() as tmp:
            argv = [word.replace("/h/wk/pueue", tmp) for word in shlex.split(parser.get("Service", "ExecStartPre").replace("$$", "$"))]
            pid = tmp + "/pueue.pid"

            def start(named):
                with open(pid, "w") as f:
                    f.write(str(named))
                self.assertEqual(subprocess.run(argv).returncode, 0)
                return os.path.exists(pid)

            shutil.copy(shutil.which("sleep", path=REAL_PATH), tmp + "/pueued")
            daemon = subprocess.Popen([tmp + "/pueued", "60"])
            self.addCleanup(daemon.wait)
            self.addCleanup(daemon.kill)
            self.assertEqual((start(os.getpid()), start(""), start(daemon.pid)), (False, False, True))
            os.remove(pid)
            self.assertEqual(subprocess.run(argv).returncode, 0, "no pid file is no change")


if __name__ == "__main__":
    unittest.main()

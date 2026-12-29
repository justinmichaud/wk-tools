"""A tailnet node's ssh host keys are the ones the tailnet publishes for it: known_hosts.py, ssh's KnownHostsCommand,
and the ssh config every machine on the tailnet is given."""

import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from tests import REAL_PATH, ROOT
from wk.core import known_hosts

ED = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFLchybLXsamoSfDeRKbM+lsAoOfMbDzEWhIJggV9fgr"
RSA = "ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABgQDSbJPGG4u1xEg4BczgKpeKaUs0IJ9J9SKv9dSIovicqWy"
STATUS = {
    "MagicDNSSuffix": "tail1.ts.net",
    "Self": {"HostName": "alce", "DNSName": "alce.tail1.ts.net.", "TailscaleIPs": ["100.76.0.1"], "sshHostKeys": ["ssh-ed25519 SELF"]},
    "Peer": {
        "k1": {"HostName": "moose", "DNSName": "moose.tail1.ts.net.", "TailscaleIPs": ["100.113.9.14", "fd7a:115c:a1e0::542c:90f"],
               "sshHostKeys": [RSA, ED]},
        # A node may call itself anything; its name is the one the tailnet gave it.
        "k2": {"HostName": "moose", "DNSName": "impostor.tail1.ts.net.", "TailscaleIPs": ["100.64.0.9"], "sshHostKeys": ["ssh-ed25519 EVIL"]},
        "k3": {"HostName": "tolken", "DNSName": "tolken.tail1.ts.net.", "TailscaleIPs": ["100.64.0.3"]},
        # Shared in from another tailnet: its short name is not this tailnet's.
        "k4": {"HostName": "ante", "DNSName": "ante.other.ts.net.", "TailscaleIPs": ["100.64.0.4"], "sshHostKeys": ["ssh-ed25519 OTHER"]},
        "k5": {"HostName": "bad", "DNSName": "bad.tail1.ts.net.", "TailscaleIPs": ["100.64.0.5"], "sshHostKeys": ["ssh-ed25519 A\nmoose ssh-ed25519 B"]},
    }}


class TestPinned(unittest.TestCase):
    def test_a_git_host_that_publishes_no_keys_is_answered_the_pinned_ones_on_its_port_or_bare(self):
        # Igalia's GitLab, whose keys `wk key check`'s ssh probe could not verify (2026-12-29).
        for host in ("[gitlab.igalia.com]:4429", "gitlab.igalia.com", "GitLab.Igalia.com"):
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(known_hosts.main(["kh", host]), 0)
            self.assertEqual(out.getvalue().splitlines(), ["%s %s" % (host, key) for key in known_hosts.PINNED["gitlab.igalia.com"]])
        self.assertEqual([k.split()[0] for k in known_hosts.PINNED["gitlab.igalia.com"]], ["ssh-ed25519", "ecdsa-sha2-nistp256"])


class TestLines(unittest.TestCase):
    def test_a_node_is_named_by_its_short_name_its_full_name_or_an_address_and_each_published_key_is_a_line_for_its_name(self):
        for host in ("moose", "moose.tail1.ts.net", "moose.tail1.ts.net.", "MOOSE", "100.113.9.14", "fd7a:115c:a1e0::542c:90f"):
            self.assertEqual(known_hosts.lines(STATUS, host), ["%s %s" % (host, RSA), "%s %s" % (host, ED)], host)

    def test_off_port_22_the_name_is_ssh_s_bracketed_one(self):
        self.assertEqual(known_hosts.lines(STATUS, "[moose]:2222"), ["[moose]:2222 " + RSA, "[moose]:2222 " + ED])

    def test_this_node_is_a_node_too(self):
        self.assertEqual(known_hosts.lines(STATUS, "alce"), ["alce ssh-ed25519 SELF"])

    def test_a_name_the_node_gave_itself_names_nothing(self):
        self.assertNotIn("ssh-ed25519 EVIL", " ".join(known_hosts.lines(STATUS, "moose")))
        self.assertEqual(known_hosts.lines(STATUS, "impostor"), ["impostor ssh-ed25519 EVIL"])

    def test_a_short_name_is_this_tailnets_alone(self):
        self.assertEqual(known_hosts.lines(STATUS, "ante"), [])
        self.assertEqual(known_hosts.lines(STATUS, "ante.other.ts.net"), ["ante.other.ts.net ssh-ed25519 OTHER"])

    def test_no_node_or_no_published_key_prints_nothing_and_ssh_goes_on_with_its_files(self):
        for host in ("buildbox4", "igalia.com", "[igalia.com]:6789", "tolken", "100.64.0.99", "moose.example.com"):
            self.assertEqual(known_hosts.lines(STATUS, host), [], host)

    def test_a_key_that_would_be_two_lines_is_dropped(self):
        self.assertEqual(known_hosts.lines(STATUS, "bad"), [])


class TestMain(unittest.TestCase):
    def main(self, argv, run=None, which="/usr/bin/tailscale"):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(known_hosts.shutil, "which", lambda c: which if c == "tailscale" else None), \
                mock.patch.object(known_hosts.subprocess, "run", run or (lambda *a, **k: None)), redirect_stdout(out), redirect_stderr(err):
            code = known_hosts.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_a_git_host_that_publishes_its_keys_is_answered_them_and_one_that_does_not_answer_fails_loudly(self):
        """GitHub's /meta (2026-12-08): git's ssh to a host no known_hosts saw, with nobody at a first-use prompt."""
        doc = {"ssh_keys": ["ssh-ed25519 AAAAC3Nz key", "ecdsa-sha2-nistp256 AAAAE2 key2", "bad\nline", ""]}

        class Answer:
            def __init__(self, text):
                self.text = text
            def read(self):
                return self.text
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
        asked = []
        with mock.patch.object(known_hosts.urllib.request, "urlopen", lambda req, timeout: asked.append((req.full_url, timeout)) or Answer(json.dumps(doc).encode())):
            code, out, err = self.main(["known_hosts.py", "github.com"])
        self.assertEqual((code, out, err), (0, "github.com ssh-ed25519 AAAAC3Nz key\ngithub.com ecdsa-sha2-nistp256 AAAAE2 key2\n", ""))
        self.assertEqual(asked, [("https://api.github.com/meta", known_hosts.TIMEOUT)])
        with mock.patch.object(known_hosts.urllib.request, "urlopen", lambda req, timeout: (_ for _ in ()).throw(OSError("no route"))):
            code, out, err = self.main(["known_hosts.py", "GitHub.com"])
        self.assertEqual((code, out), (1, ""))
        self.assertIn("https://api.github.com/meta did not answer, so no host keys for GitHub.com: no route", err)
        with mock.patch.object(known_hosts.urllib.request, "urlopen", lambda req, timeout: Answer(b"{}")):
            code, out, err = self.main(["known_hosts.py", "github.com"])
        self.assertEqual((code, err.strip()), (1, "known_hosts.py: https://api.github.com/meta lists no ssh_keys, so no host keys for github.com"))

    def test_it_prints_the_lines_from_tailscales_status(self):
        asked = []

        def run(argv, **how):
            asked.append(argv)
            return subprocess.CompletedProcess(argv, 0, json.dumps(STATUS).encode(), b"")
        self.assertEqual(self.main(["kh", "moose"], run), (0, "moose %s\nmoose %s\n" % (RSA, ED), ""))
        self.assertEqual(asked, [["/usr/bin/tailscale", "status", "--json"]])

    def test_a_tailscale_that_fails_or_is_absent_is_said_and_ssh_goes_on_with_its_files(self):
        def run(argv, **how):
            return subprocess.CompletedProcess(argv, 1, b"", b"failed to connect to local tailscaled\n")
        self.assertEqual(self.main(["kh", "moose"], run),
                         (1, "", "kh: `tailscale status --json` failed, so no tailnet host keys: failed to connect to local tailscaled\n"))

        def hang(argv, **how):
            raise subprocess.TimeoutExpired(argv, 5)
        self.assertEqual(self.main(["kh", "moose"], hang)[:2], (1, ""))
        self.assertEqual(self.main(["kh", "moose"], which=None), (1, "", "kh: no tailscale CLI, so no tailnet host keys\n"))

    def test_it_takes_one_name(self):
        self.assertEqual(self.main(["kh"])[0], 2)


class TestLive(unittest.TestCase):
    """Real processes on this machine: the script as ssh runs it, Ansible writing the config, and ssh reading it."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name

    def test_live_ssh_runs_it_by_its_path_and_it_finds_tailscale_on_the_path(self):
        os.makedirs(self.tmp + "/bin")
        with open(self.tmp + "/status.json", "w") as f:
            json.dump(STATUS, f)
        with open(self.tmp + "/bin/tailscale", "w") as f:
            f.write("#!/bin/sh\ntest \"$*\" = 'status --json' && exec cat %s/status.json\n" % self.tmp)
        os.chmod(self.tmp + "/bin/tailscale", 0o755)
        r = subprocess.run([ROOT + "/lib/wk/core/known_hosts.py", "moose"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           env=dict(os.environ, PATH=self.tmp + "/bin" + os.pathsep + REAL_PATH))
        self.assertEqual((r.returncode, r.stdout.decode(), r.stderr.decode()), (0, "moose %s\nmoose %s\n" % (RSA, ED), ""))

    def setup(self, groups, macs=(), **variables):
        """Ansible's wk role's ssh tasks, run on this machine with HOME a scratch directory: the config they leave."""
        ansible = shutil.which("ansible-playbook", path=REAL_PATH)
        if not ansible:
            self.skipTest("live: ansible-playbook is not installed on this machine")
        home = self.tmp + "/home"
        os.makedirs(home, exist_ok=True)
        with open(self.tmp + "/inventory.json", "w") as f:
            json.dump({"all": {"hosts": {"here": {"ansible_connection": "local"}}}, **{g: {"hosts": {"here": {}}} for g in groups},
                       **({"mac": {"hosts": {m: {} for m in macs}}} if macs else {})}, f)
        with open(self.tmp + "/play.yml", "w") as f:
            f.write("- hosts: here\n  gather_facts: true\n  gather_subset: [min]\n  tasks:\n"
                    "    - ansible.builtin.import_role:\n        name: wk\n        tasks_from: ssh\n")
        with open(self.tmp + "/vars.json", "w") as f:
            json.dump(variables, f)
        for _ in range(2):
            r = subprocess.run([ansible, "-i", self.tmp + "/inventory.json", self.tmp + "/play.yml", "-e", "@" + self.tmp + "/vars.json",
                                "-e", "ansible_python_interpreter={{ ansible_playbook_python }}"],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.tmp,
                               env=dict(os.environ, PATH=REAL_PATH, HOME=home, ANSIBLE_ROLES_PATH=ROOT + "/ansible/roles",
                                        ANSIBLE_LOCAL_TEMP=self.tmp + "/local", ANSIBLE_REMOTE_TEMP=self.tmp + "/remote"))
            self.assertEqual(r.returncode, 0, r.stdout.decode())
        self.assertRegex(r.stdout.decode(), r"changed=0 ", "a second run changes nothing")
        self.assertEqual(oct(os.stat(home + "/.ssh/config").st_mode & 0o777), "0o600")
        return home + "/.ssh/config"

    def ssh_g(self, config, host, word="knownhostscommand"):
        ssh = shutil.which("ssh", path=REAL_PATH)
        if not ssh:
            self.skipTest("live: ssh is not installed on this machine")
        r = subprocess.run([ssh, "-G", "-F", config, host], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ, PATH=REAL_PATH))
        self.assertEqual(r.returncode, 0, r.stderr.decode())
        return [line.split(None, 1)[1] for line in r.stdout.decode().splitlines() if line.startswith(word + " ")]

    def test_live_a_server_or_workstation_asks_its_checkout_for_every_host_but_a_shared_machine_and_its_gateway(self):
        config = self.setup(["linux"], wk_home="/home/u/wk", wk_gateways={"box": "gw.example:2222", "box2": "gw.example:2222"})
        with open(config) as f:
            self.assertIn("Host * !box !box2 !gw.example\n  KnownHostsCommand /home/u/wk/tools/lib/wk/core/known_hosts.py %H\n", f.read())
        for host in ("moose", "moose.tail1.ts.net", "100.113.9.14", "github.com"):
            self.assertEqual(self.ssh_g(config, host), ["/home/u/wk/tools/lib/wk/core/known_hosts.py %H"], host)
        for host in ("box", "box2", "gw.example"):
            self.assertEqual(self.ssh_g(config, host), [], host)

    def test_live_a_mac_is_reached_on_the_tailnet_port_and_still_known_by_the_tailnets_keys_and_any_other_on_22(self):
        config = self.setup(["linux"], macs=("tolken", "mac2"), wk_home="/home/u/wk", wk_gateways={}, wk_mac_ssh_port=2222)
        for host, port in (("tolken", "2222"), ("mac2", "2222"), ("moose", "22"), ("github.com", "22")):
            self.assertEqual((self.ssh_g(config, host, "port"), self.ssh_g(config, host)),
                             ([port], ["/home/u/wk/tools/lib/wk/core/known_hosts.py %H"]), host)

    def test_live_a_workstation_forwards_the_persons_agent_to_a_server_alone_and_a_server_to_none(self):
        """Zed's connections carry the agent that proves the person for the logins (DESIGN.md, Credentials)."""
        config = self.setup(["workstation"], macs=("tolken",), wk_home="/home/u/wk", wk_gateways={}, wk_mac_ssh_port=2222)
        for host, forwarded in (("tolken", ["yes"]), ("github.com", ["no"]), ("elsewhere.example", ["no"])):
            self.assertEqual(self.ssh_g(config, host, "forwardagent"), forwarded, host)
        config = self.setup(["linux"], macs=("tolken",), wk_home="/home/u/wk", wk_gateways={}, wk_mac_ssh_port=2222)
        self.assertEqual(self.ssh_g(config, "tolken", "forwardagent"), ["no"])

    def test_live_the_controller_asks_the_checkout_that_provisions(self):
        config = self.setup(["controller"], wk_home="/home/u/wk", wk_root="/home/u/wk/tools", wk_gateways={})
        self.assertEqual(self.ssh_g(config, "moose"), ["/home/u/wk/tools/lib/wk/core/known_hosts.py %H"])


class TestRoles(unittest.TestCase):
    def read(self, *path):
        with open(os.path.join(ROOT, "ansible", *path)) as f:
            return f.read()

    def test_every_machine_on_the_tailnet_is_given_it_and_a_shared_machine_is_not(self):
        self.assertIn("  ansible.builtin.import_tasks: ssh.yml\n  when: wk_gateway is not defined\n", self.read("roles", "wk", "tasks", "main.yml"))
        self.assertIn("    name: wk\n    tasks_from: ssh\n", self.read("roles", "controller", "tasks", "main.yml"))

    def test_a_shared_machines_key_is_still_taken_once_and_never_replaced(self):
        text = self.read("roles", "gateway", "templates", "gateways_ssh_config.j2")
        self.assertEqual(text.count("StrictHostKeyChecking accept-new"), 2)
        self.assertNotIn("StrictHostKeyChecking no", text)
        self.assertNotIn("UserKnownHostsFile", text)

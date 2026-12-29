"""`wk sshd <ws>`: sshd in a workspace's container for one connection, what the workstation's ssh reaches as
`wk-<ws>.<server>` (Zed's remote project, a person's own `ssh wk-x.lin`)."""

import os
import shlex
import unittest

from tests import ROOT
from tests.world import World
from wk.cmd import sshd
from wk.core.machine import Result
from wk.workspace.drivers import INSIDE

KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAbcDeF wk desk"
KEYS = sshd.KEYS % os.getpid()
WK = os.path.join(ROOT, "wk")     # this wk itself, under the wk home, which the container sees


def inside(w, on="lin", **env):
    """wk typed in the container of x on `on`, as `wk sshd` enters it: the container's own environment and the mark."""
    w.machines[on].files[INSIDE] = ""
    return dict({"WK_WORKSPACE": "x", "PATH": "/opt/rust/bin:/jhbuild/install/bin:/usr/bin", "HOME": "/home/u", "SSH_AUTH_SOCK": "/tmp/stale",
                 "PWD": "/home/u/wk/ws/x/src", "WEBKIT_CONTAINER_SDK": "1", "SHLVL": "1", "_": "/usr/bin/env"}, **env)


class TestOnTheServer(unittest.TestCase):
    def setUp(self):
        self.w = World(here="lin")
        self.w.workspace("x")

    def test_it_enters_the_container_and_types_itself_there_with_the_key(self):
        r = self.w.wk("sshd", "x", "--key", KEY)
        self.assertEqual((r.code, r.effects), (0, ["[lin] fake-exec x /home/u/wk/ws/x/src %s sshd x --key %s" % (WK, shlex.quote(KEY))]))

    def test_a_container_that_is_not_up_is_made_first_as_wk_enter_makes_it(self):
        self.w.made.clear()
        r = self.w.wk("sshd", "x", "--key", KEY)
        self.assertEqual((r.code, r.effects[0]), (0, "[lin] driver create x"))

    def test_without_a_key_nothing_could_log_in_so_it_is_refused_naming_the_shells(self):
        r = self.w.wk("sshd", "x")
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertEqual(r.err, "error: --key names the one public key let in, which the workstation's ssh config gives: a shell in the "
                                "container is `ssh wk-x.lin` from the workstation, and `wk enter x` here\n")

    def test_a_workspace_that_is_not_there_is_refused(self):
        self.assertEqual(self.w.wk("sshd", "y", "--key", KEY).code, 1)

    def test_in_the_container_it_is_sshd_on_this_connection_with_keys_made_for_it_and_gone_with_it(self):
        """As the login: no PAM, no password, the one key let in, the host key made now, errors on this connection's
        stderr; its sessions given the container's environment and the workspace's mark, not what sshd sets itself."""
        env = inside(self.w)
        r = self.w.wk("sshd", "x", "--key", KEY, env=env)
        setenv = ["-o", 'SetEnv "PATH=/opt/rust/bin:/jhbuild/install/bin:/usr/bin" "WEBKIT_CONTAINER_SDK=1" "WK_WORKSPACE=x"']
        self.assertEqual((r.code, r.effects), (0, [
            "[lin] write %s/authorized_keys" % KEYS,
            "[lin] ssh-keygen -q -t ed25519 -N '' -f %s/host_key" % KEYS,
            "[lin] " + shlex.join([sshd.SSHD, "-i", "-e", "-h", KEYS + "/host_key", "-o", "AuthorizedKeysFile=%s/authorized_keys" % KEYS,
                                   "-o", "StrictModes=no", "-o", "UsePAM=no", "-o", "PasswordAuthentication=no",
                                   "-o", "KbdInteractiveAuthentication=no", "-o", "LogLevel=ERROR"] + setenv),
            "[lin] remove " + KEYS]))
        self.assertEqual(self.w.machines["lin"].modes.get(KEYS + "/authorized_keys"), "600")
        self.assertNotIn(KEYS + "/authorized_keys", self.w.machines["lin"].files)

    def test_in_the_container_sshds_exit_code_is_its_own_and_the_keys_go_all_the_same(self):
        self.w.machines["lin"].on((sshd.SSHD,), Result(255))
        r = self.w.wk("sshd", "x", "--key", KEY, env=inside(self.w))
        self.assertEqual((r.code, r.effects[-1]), (255, "[lin] remove " + KEYS))

    def test_a_value_is_quoted_as_sshd_reads_one_and_what_no_line_could_carry_is_left_out(self):
        self.assertEqual(sshd.given({"A": 'say "hi" \\ there', "B": "two\nlines", "C-D": "1", "1E": "2", "HOME": "/x", "SSH_AUTH_SOCK": "/s", "Z": "1"}),
                         ["-o", 'SetEnv "A=say \\"hi\\" \\\\ there" "Z=1"'])
        self.assertEqual(sshd.given({"HOME": "/x"}), [])

    def test_on_a_mac_it_is_refused_a_mac_has_no_container(self):
        w = World(here="mac")
        w.workspace("x", on="mac")
        self.assertIn("error: wk sshd runs on a Linux server or a workstation (desk, lin), and this is mac, a Mac server", w.wk("sshd", "x", "--key", KEY).err)


class TestOnTheWorkstation(unittest.TestCase):
    """The ssh config's ProxyCommand: `wk sshd wk-<ws>.<server>`, with the container's name."""

    def setUp(self):
        self.w = World()
        self.w.workspace("x")
        self.w.machines["desk"].files["/home/u/.ssh/id_ed25519.pub"] = KEY + "\n"

    def test_it_types_wk_sshd_on_the_server_the_name_says_with_this_machines_key_asking_no_controller(self):
        r = self.w.wk("sshd", "wk-x.lin")
        typed = "[lin] wk sshd x --key %s" % shlex.quote(KEY)
        self.assertEqual((r.code, r.calls[0], r.effects), (0, typed, [typed, "[lin] fake-exec x /home/u/wk/ws/x/src %s sshd x --key %s" % (WK, shlex.quote(KEY))]))

    def test_the_servers_exit_code_is_its_own(self):
        self.w.machines["lin"].on(("wk", "sshd"), Result(255))
        self.assertEqual(self.w.wk("sshd", "wk-x.lin").code, 255)

    def test_a_name_that_is_no_containers_is_refused(self):
        r = self.w.wk("sshd", "x")
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertEqual(r.err, "error: a container is reached as wk-<ws>.<server>, the name the workstation's ssh config gives this command: "
                                "`ssh wk-x.<server>`, or `wk zed x`\n")

    def test_a_server_that_has_no_containers_is_refused_naming_those_that_have(self):
        for name in ("mac", "nowhere"):
            r = self.w.wk("sshd", "wk-x." + name)
            self.assertEqual((r.code, r.err), (1, "error: %s is no Linux server, and no workspace of another kind's has a container to "
                                                  "reach: the Linux servers are lin\n" % name))

    def test_without_a_key_of_its_own_it_is_refused_naming_the_setup(self):
        del self.w.machines["desk"].files["/home/u/.ssh/id_ed25519.pub"]
        r = self.w.wk("sshd", "wk-x.lin")
        self.assertEqual((r.code, r.err), (1, "error: this machine has no /home/u/.ssh/id_ed25519.pub, the key a container lets in: "
                                              "`wk machine setup desk`, typed on vault, makes it\n"))

    def test_a_dry_run_types_nothing(self):
        r = self.w.wk("sshd", "wk-x.lin", "--dry-run")
        self.assertEqual((r.code, r.effects, r.plan), (0, [], ["[lin] wk sshd x --key %s" % shlex.quote(KEY)]))

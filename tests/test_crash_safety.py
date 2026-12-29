"""Crash safety is enumerated: every command that changes state is killed after each of its effects and typed again
(tests/killpoints.py), or is said here to have no half-state to be killed in. A new command in neither dict fails."""

import importlib
import json
import unittest
from unittest import mock

import wk.cmd
from tests import test_agent_session, test_build, test_key_login, test_provision_install
from tests.credsworld import TOKEN, Http, login, world
from tests.killpoints import converges, dry_run_is_the_plan
from tests.provision import controller
from tests.test_creds_keys import GOOD
from wk.core import dispatch
from wk.creds import net

# A command that changes state -> the test that kills it after every effect and types it again.
COVERED = {
    "ai": "tests.test_crash_safety.TestKilledAndTypedAgain.test_ai",
    "build": "tests.test_build.TestBuild.test_it_converges_killed_at_any_point_and_its_dry_run_is_its_plan",
    "gc": "tests.test_provision_gc.TestGc.test_the_dry_run_is_the_plan_and_a_killed_run_converges",
    "key login": "tests.test_crash_safety.TestKilledAndTypedAgain.test_key_login",
    "key set": "tests.test_crash_safety.TestKilledAndTypedAgain.test_key_set",
    "machine install": "tests.test_crash_safety.TestKilledAndTypedAgain.test_machine_install_of_a_linux_server",
    "new": "tests.test_new.TestNew.test_killed_after_any_effect_and_typed_again_it_converges",
    "rm": "tests.test_rm.TestRm.test_killed_after_any_effect_and_typed_again_it_converges",
    "stop": "tests.test_status.TestStop.test_it_converges_killed_at_any_point_and_its_dry_run_is_its_plan",
    "sync": "tests.test_sync.TestSync.test_killed_after_any_effect_and_typed_again_it_converges",
    "test": "tests.test_runtest.TestTest.test_it_converges_killed_at_any_point_and_its_dry_run_is_its_plan",
}
# A command that is not readonly -> why killing it mid-way leaves no half-state of wk's.
EXEMPT = {
    "ab": "each step is an existing command typed on a machine, each listed here; killed, what was queued stays queued, and wk ab writes no file of its own",
    "board boot": "its one effect is on another machine: the hold, one file the board's watchdog reads; killed at any point, typing it again finds the board up and holds it, or waits for it again",
    "board flash": "its effects are on the board, each whole or nothing: killed before `wk-ab boot`, the slot is half-written and nothing boots it (the rescue is the default), and typing it again writes it from the start; killed after, the board runs the slot once or is back in the rescue, and typing it again writes it again; killed after the hold, nothing is half",
    "board run": "it types the argv on the board, as `wk --on <machine> -- <argv>` types one on a machine: wk writes nothing of its own",
    "bench": "until K3 it reads the guards and queues nothing: wk writes nothing",
    "enter": "it starts a stopped container, runs git-webkit's own setup and opens a shell: wk writes no file of its own",
    "machine check": "its one effect is ansible-playbook of check.yml, whose steps are wk's own commands, each listed here",
    "machine save": "its one effect is ansible-playbook of save.yml, which fetches files into this checkout for a person to commit",
    "machine setup": "its one effect is ansible-playbook of site.yml: converging a half-run play is Ansible's, proven by a real run",
    "run": "it runs what the workspace built: wk writes nothing",
    "samply": "it removes the workspace's last profile, then samply writes the next: killed, there is none or a cut one, which the next run removes first",
    "serve": "it answers requests until killed; each request's change is one file made or removed",
    "sshd": "it starts a stopped container and runs sshd there for one connection, under keys made for it in the container's /tmp and removed with it: killed, a key directory named for a pid that is gone may stay there, which nothing reads, and the next connection makes its own",
    "status": "its one effect is `pueue start --group` of each paused group (--start): killed between two, the next reading says which are still paused",
    "zed": "it starts Zed on the workstation: wk writes nothing",
}


def mutating():
    """{"key set": its module} for every command of lib/wk/cmd/ that is not readonly."""
    found = {" ".join(key): importlib.import_module(name) for key, name in dispatch.discover(wk.cmd).items()}
    return {name: module for name, module in found.items() if not module.COMMAND.readonly}


def unlisted(commands):
    return sorted(set(commands) - set(COVERED) - set(EXEMPT))


class TestEveryMutatingCommandIsListed(unittest.TestCase):
    def test_every_command_that_is_not_readonly_is_covered_or_exempt(self):
        self.assertEqual(unlisted(mutating()), [], "killed mid-way and typed again, does it converge? add a `converges` case and "
                                                   "name it in COVERED, or say in EXEMPT why it has no half-state")

    def test_a_new_mutating_command_with_no_case_is_named(self):
        self.assertEqual(unlisted(list(mutating()) + ["frob"]), ["frob"])

    def test_no_entry_is_stale_or_listed_twice(self):
        self.assertEqual((sorted(set(COVERED) | set(EXEMPT)), sorted(set(COVERED) & set(EXEMPT))), (sorted(mutating()), []))

    def test_every_covering_test_exists(self):
        for command, test in COVERED.items():
            module, case, method = test.rsplit(".", 2)
            self.assertTrue(callable(getattr(getattr(importlib.import_module(module), case), method, None)), "%s: no %s" % (command, test))


class TestKilledAndTypedAgain(unittest.TestCase):
    def test_key_set(self):
        with Http(GOOD).patch():
            converges(self, world, "key", "set", "github-token", stdin=TOKEN)
            dry_run_is_the_plan(self, world, "key", "set", "github-token", stdin=TOKEN)

    def test_key_login(self):
        # A kill after Claude Code's login leaves the scratch directory and the login in it: the next run removes it first.
        new = login(access="access-new", refresh="refresh-new")

        def make():
            w = world()
            vault = w.machines["vault"]
            controller(vault)
            vault.files[test_key_login.CLAUDE] = "claude"
            vault.on(("env",), lambda call: vault.files.update({test_key_login.SCRATCH + "/.credentials.json": new}))
            return w
        with Http({test_key_login.MODELS: (200, {"data": []})}).patch():
            converges(self, make, "key", "login", tty=True)

    def held(self, server):
        """The controller, holding all a Mac's install needs, where `server` holds the names x and y."""
        w = test_provision_install.mac_world()
        w.reserve("x", server)
        w.reserve("y", server)
        return w

    def test_machine_install_of_a_linux_server(self):
        # Its dry run is not its plan: under --dry-run the playbook runs in Ansible's check mode, which is a read.
        converges(self, lambda: self.held("lin"), "machine", "install", "lin", "--yes", "--force")

    def test_machine_install_of_a_mac(self):
        made, nodes = [], []

        def tailnet(method, url, headers=None, body=None, timeout=None, **how):
            # The tailnet's API, where a node retired or a key made is an effect as a request to the controller's API is.
            if method == "GET":
                return 200, json.dumps({"devices": nodes}).encode()
            if method == "DELETE":
                made[-1].journal.effect("tailscale", "DELETE /device/nOLD, the node of mac as it was")
                del nodes[:]
                return 200, b"{}"
            made[-1].journal.effect("tailscale", "POST /tailnet/-/keys for mac")
            return 200, b'{"id": "k1", "key": "%s"}' % test_provision_install.AUTH_KEY.encode()

        def make():
            made.append(self.held("mac"))
            nodes[:] = [{"name": "mac.tail1.ts.net", "nodeId": "nOLD", "connectedToControl": False}]
            return made[-1]
        with mock.patch.object(net, "request", tailnet):
            converges(self, make, "machine", "install", "mac", "--yes", "--force")
            dry_run_is_the_plan(self, make, "machine", "install", "mac", "--yes", "--force")

    def test_ai(self):
        converges(self, test_agent_session.make, "ai", "claude", "x", "--", "-p", "say OK")
        dry_run_is_the_plan(self, test_agent_session.make, "ai", "claude", "x", "--", "-p", "say OK")

    def test_build_kill(self):
        def building():
            w = test_build.held()
            w.workspace("y")
            w.wk("build", "y", "jsc-release", "--detach")
            w.wk("build", "x", "jsc-release", "--detach")
            return w
        converges(self, building, "build", "x", "--kill")
        dry_run_is_the_plan(self, building, "build", "x", "--kill")

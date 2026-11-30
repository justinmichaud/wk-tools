"""A shared machine off the tailnet (gateway=), and a workstation's logins: a person's session holds the logins in its
memory alone, nothing is written, an agent reaches the injector through its container's relay, and the API knows the
machine by its tunnel's socket (DESIGN.md, Shared machines)."""

import os
import shlex
import socket
import tempfile
import threading
import unittest
from unittest import mock

from tests.world import CONFS, World
from tests.ws import server
from wk.agent import session
from wk.api import hooks as api_hooks
from wk.core.conf import parse
from wk.core.hooks import MISSING, OK, UNKNOWN, DoctorRow
from wk.core.machine import Result
from wk.creds import hooks as creds_hooks, human, net, relay
from wk.workspace import driver
from wk.workspace.drivers import ENTER

SHARED = dict(CONFS, lin="kind=linux\ngateway=gate.example:6789\nmemory=96G\ncores=64")
SRC = "/home/u/wk/ws/x/src"
TUNNEL = "on vault, `systemctl --user status wk-tunnel-lin` says why the tunnel is down; `wk machine setup lin` there starts it again"
LOGINS = {"GITHUB_COM_TOKEN": "ghp_t", "GH_TOKEN": "ghp_t", human.BUGZILLA + "_USERNAME": "me@example.org"}


def world(**kw):
    w = World(confs=SHARED, **kw)
    w.secrets.values.update({"github-token": "ghp_t", "bugzilla-user": "me@example.org"})
    return w


class TestTheConf(unittest.TestCase):
    def test_gateway_names_a_shared_machine_off_the_tailnet(self):
        self.assertEqual(parse("b", "kind=linux\ngateway=gate.example:6789").gateway, "gate.example:6789")
        self.assertIsNone(parse("m", "kind=linux").gateway)


class TestAPersonsSession(unittest.TestCase):
    def setUp(self):
        self.w = world(here="lin")
        self.w.workspace("x")

    def test_it_asks_for_the_logins_over_the_tunnel_and_writes_nothing(self):
        r = self.w.wk("enter", "x", "--", "true")
        self.assertEqual((r.code, r.effects), (0, ["[vault] POST /logins", "[lin] fake-enter --env=%s x true" % " --env=".join(sorted(LOGINS))]))
        self.assertNotIn("/home/u/wk/secrets/credentials.sh", self.w.machines["lin"].files)
        self.assertIn("==> this session holds the logins (%s) in its memory alone" % ", ".join(sorted(LOGINS)), r.err)

    def test_the_logins_are_its_processs_environment_and_podman_takes_them_by_name(self):
        w = world(here="lin", seams={"driver": driver})
        w.workspace("x")
        m = w.machines["lin"]
        m.on(("podman", "container", "exists"), Result(0))
        m.on(("podman", "container", "inspect"), "running\n")
        seen = []
        m.on(("podman", "exec"), lambda call: seen.append(call) and None)
        r = w.wk("enter", "x", "--", "git", "push")
        names = [w for name in sorted(LOGINS) for w in ("--env", name)]
        self.assertEqual(r.effects[-1], "[lin] podman exec --interactive %s --workdir %s wk-x env SHELL=/bin/bash sh -c %s %s "
                         "/home/u/wk/secrets/env.sh -c 'git push'" % (" ".join(names), SRC, shlex.quote(ENTER), SRC))
        self.assertEqual(seen[-1].env, LOGINS)
        self.assertNotIn("ghp_t", " ".join(seen[-1].argv))

    def test_an_agents_shell_is_given_none(self):
        r = self.w.wk("enter", "x", "--", "true", env={"WK_AGENT": "claude"})
        self.assertEqual(r.effects, ["[lin] fake-enter x true"])

    def test_a_tunnel_that_is_down_is_said_and_the_shell_opens_without(self):
        self.w.machines["vault"].down = True
        r = self.w.wk("enter", "x", "--", "true")
        self.assertEqual(r.code, 0)
        self.assertEqual(r.effects[-1], "[lin] fake-enter x true")
        self.assertIn("so this shell has no GitHub or Bugzilla login", r.err)
        self.assertIn("did not answer through its tunnel to lin (the fake is down): " + TUNNEL, r.err)

    def test_the_name_is_reserved_over_the_tunnel_as_this_machine(self):
        server(self.w)
        r = self.w.wk("new", "y")
        self.assertEqual(r.effects[0], "[vault] PUT /ws/y")
        self.assertEqual(self.w.machines["vault"].files["/home/u/wk/ws/y"], "lin")


class TestAnAgent(unittest.TestCase):
    def test_its_proxy_is_the_relay_in_its_container(self):
        w = world(here="lin")
        w.workspace("x")
        m = w.machines["lin"]
        m.files[session.claude_bin("/home/u/wk")] = "claude"
        r = w.wk("ai", "claude", "x", "--", "-p", "hi")
        self.assertEqual(r.code, 0)
        self.assertIn("HTTPS_PROXY=http://127.0.0.1:3128", r.effects[-1])

    def test_it_asks_the_injector_through_the_tunnel_first(self):
        w = world(here="lin")
        w.workspace("x")
        w.machines["lin"].files[session.claude_bin("/home/u/wk")] = "claude"
        r = w.wk("ai", "claude", "x", "--", "-p", "hi")
        self.assertEqual(r.calls[0], "[vault] injector GET /")

    def test_a_tunnel_that_is_down_refuses_the_session_naming_where_to_look_and_force_crosses_it(self):
        w = world(here="lin")
        w.workspace("x")
        w.machines["lin"].files[session.claude_bin("/home/u/wk")] = "claude"
        w.machines["vault"].down = True
        r = w.wk("ai", "claude", "x", "--", "-p", "hi")
        self.assertEqual((r.code, r.effects), (4, []))
        self.assertIn("error: the injector does not answer through the controller's tunnel: nothing answers at "
                      "/home/u/wk/run/injector.sock (ConnectionRefusedError: [Errno 111] Connection refused), so claude would not "
                      "reach claude.ai\n    " + TUNNEL + "\n    the way through meanwhile: `wk ai claude x --own-login --force`, a "
                      "login at rest here until the next setup removes it\n    --force crosses this\n", r.err)
        r = w.wk("ai", "claude", "x", "--force", "--", "-p", "hi")
        self.assertEqual(r.code, 0)
        self.assertIn("HTTPS_PROXY=http://127.0.0.1:3128", r.effects[-1])

    def test_its_own_login_is_refused_saying_whose_machine_it_is_and_forced_it_starts_asking_no_tunnel(self):
        w = world(here="lin")
        w.workspace("x")
        w.machines["lin"].files[session.claude_bin("/home/u/wk")] = "claude"
        w.machines["vault"].down = True
        r = w.wk("ai", "claude", "x", "--own-login", "--", "-p", "hi")
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertIn("error: --own-login: Claude logs in on lin itself, not through the injector, and its claude.ai login stays at rest in "
                      "/home/u/wk/claude-own-login until it is removed, where no server holds a credential (DESIGN.md, Trust); lin is a "
                      "shared machine, somebody else's, whose administrators can read what rests there\n", r.err)
        r = w.wk("ai", "claude", "x", "--own-login", "--force", "--", "-p", "hi")
        self.assertEqual(r.code, 0)
        self.assertNotIn("injector", " ".join(r.calls).replace("not through the injector", ""))
        self.assertIn("CLAUDE_SECURESTORAGE_CONFIG_DIR=/home/u/wk/claude-own-login", r.effects[-1])
        self.assertNotIn("HTTPS_PROXY=http", r.effects[-1])

    def test_pi_and_a_machine_on_the_tailnet_ask_no_tunnel(self):
        w = world(here="lin")
        w.workspace("x")
        w.machines["lin"].files[session.pi_bin("/home/u/wk")] = "pi"
        w.machines["vault"].down = True
        self.assertEqual(w.wk("ai", "pi", "x", "--", "-p", "hi").code, 0)
        w = World(here="lin")
        w.workspace("x")
        w.machines["lin"].files[session.claude_bin("/home/u/wk")] = "claude"
        r = w.wk("ai", "claude", "x", "--", "-p", "hi")
        self.assertEqual(r.code, 0)
        self.assertNotIn("injector GET", " ".join(r.calls))

    def test_the_container_runs_the_relay_first(self):
        w = world(here="lin", seams={"driver": driver})
        m = server(w)
        m.files.update({"/home/u/wk/secrets/env.sh": "", "/home/u/wk/limits": "memory_mb 98304\ncores 64\n"})
        m.on(("podman", "container", "exists"), Result(1))
        r = w.wk("new", "x")
        run = [e for e in r.effects if " podman run " in e][0]
        self.assertTrue(run.endswith(" python3 -I /home/u/wk/tools/lib/wk/creds/relay.py 3128 /home/u/wk/run/injector.sock"), run)
        self.assertIn("--memory=98304m", run)


class TestTheAPI(unittest.TestCase):
    def test_a_workstation_is_given_the_logins_and_nothing_else(self):
        w = world()
        r = w.wk("logins", "--", "git-webkit", "pr")
        self.assertEqual(r.effects, ["[vault] POST /logins", "[desk] git-webkit pr"])
        self.assertNotIn("tailscale", " ".join(world(here="lin").wk("enter", "x", "--", "true").calls))

    def test_a_workstations_command_pushes_over_https_with_the_token_from_its_environment(self):
        w = world()
        seen = []
        w.machines["desk"].on(("git-webkit",), lambda call: seen.append(call) and None)
        w.wk("logins", "--", "git-webkit", "pr")
        env = seen[0].env
        self.assertEqual({k: env[k] for k in LOGINS}, LOGINS)
        pairs = {(env["GIT_CONFIG_KEY_%d" % n], env["GIT_CONFIG_VALUE_%d" % n]) for n in range(int(env["GIT_CONFIG_COUNT"]))}
        self.assertEqual(pairs, set(human.HTTPS_PUSH))

    def test_without_a_command_or_the_logins_nothing_is_run(self):
        w = world()
        self.assertEqual(w.wk("logins").code, 1)
        w.machines["vault"].down = True
        r = w.wk("logins", "--", "git-webkit", "pr")
        self.assertEqual((r.code, r.effects), (4, []))
        self.assertIn("error: so `git-webkit pr` is not run", r.err)

    def test_a_shared_machines_socket_is_its_asker_and_only_a_gateway_conf_has_one(self):
        w = world(here="mac")
        w.workspace("x", on="mac")
        r = w.wk("enter", "x", "--", "true")
        self.assertEqual(r.effects[0], "[vault] POST /logins")
        self.assertIn("[mac] tailscale ip -4 vault", r.calls)
        self.assertNotIn("api.sock", " ".join(r.calls))


class TestDoctor(unittest.TestCase):
    def test_a_shared_machine_asks_the_injector_through_the_tunnel(self):
        w = world(here="lin")
        m = w.machines["lin"]
        m.on(("ls", "-ld"), "")
        with mock.patch.object(net, "request", w._api("lin")):
            self.assertEqual(creds_hooks.doctor(w.inv("lin"), w.confs["lin"], None)[1],
                             DoctorRow("injector", OK, "it holds the claude.ai login", "wk machine setup vault --stage controller"))
            w.machines["vault"].down = True
            self.assertEqual(creds_hooks.doctor(w.inv("lin"), w.confs["lin"], None)[1],
                             DoctorRow("injector", UNKNOWN, "nothing answers at /home/u/wk/run/injector.sock (ConnectionRefusedError: "
                                       "[Errno 111] Connection refused)", TUNNEL))
            self.assertEqual(api_hooks.doctor(w.inv("lin"), w.confs["lin"], None)[0].remedy, TUNNEL)

    def test_the_controller_reports_each_tunnels_unit(self):
        w = world(here="vault")
        fix = "`systemctl --user status wk-tunnel-lin` says why; `wk machine setup lin` starts it again"
        w.machines["vault"].on(("systemctl", "--user", "is-active", "wk-tunnel-lin"), "active\n")
        with mock.patch.object(net, "request", w._api("vault")):
            self.assertEqual(api_hooks.doctor(w.inv("vault"), w.confs["vault"], None)[1:],
                             [DoctorRow("tunnel", OK, "wk-tunnel-lin: active", fix)])
            w.machines["vault"].on(("systemctl", "--user", "is-active", "wk-tunnel-lin"), Result(3, "activating\n"))
            self.assertEqual(api_hooks.doctor(w.inv("vault"), w.confs["vault"], None)[1:],
                             [DoctorRow("tunnel", MISSING, "wk-tunnel-lin: activating", fix)])
        w = World(here="vault")
        with mock.patch.object(net, "request", w._api("vault")):
            self.assertEqual([row.name for row in api_hooks.doctor(w.inv("vault"), w.confs["vault"], None)], ["api"])


class TestTheRelay(unittest.TestCase):
    def test_it_carries_bytes_both_ways_between_its_port_and_the_socket(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "injector.sock")
            upstream = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            upstream.bind(path)
            upstream.listen(1)

            def echo():
                conn, _ = upstream.accept()
                conn.sendall(b"injector: " + conn.recv(100))
                conn.close()
            threading.Thread(target=echo, daemon=True).start()
            probe = socket.socket()
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
            probe.close()
            threading.Thread(target=relay.main, args=(["relay", str(port), path],), daemon=True).start()
            for _ in range(50):
                try:
                    client = socket.create_connection(("127.0.0.1", port), timeout=5)
                    break
                except OSError:
                    threading.Event().wait(0.05)
            client.sendall(b"CONNECT")
            self.assertEqual(client.recv(100), b"injector: CONNECT")
            client.close()
            upstream.close()


class TestHTTPOverAUnixSocket(unittest.TestCase):
    def test_a_unix_url_is_asked_over_its_socket(self):
        import http.server
        from wk.api.server import UnixServer

        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "run", "api-b.sock")
            srv = UnixServer(path, lambda method, p, at: (200, {"path": p, "method": method}))
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                self.assertEqual(oct(os.stat(path).st_mode & 0o777), "0o600")
                status, body = net.request("POST", net.unix_url(path, "/logins"))
                self.assertEqual((status, body), (200, b'{"method": "POST", "path": "/logins"}\n'))
            finally:
                srv.shutdown()
                srv.server_close()
            self.assertRaises(net.NoAnswer, net.request, "GET", net.unix_url(path, "/ws"))
        del http


if __name__ == "__main__":
    unittest.main()

"""The controller's API: the record of workspace names, what `wk serve` answers whom, and its HTTP."""

import contextlib
import io
import json
import os
import shutil
import socket
import tempfile
import threading
import unittest
from unittest import mock

from tests.world import CONFS, World
from wk.api import client, hooks, names, server
from wk.core import conf
from wk.core.fakes import Fake
from wk.core.hooks import MISSING, OK, UNKNOWN, DoctorRow
from wk.core.machine import Result
from wk.creds import human, net

HOME = "/home/u/wk"


class TestNames(unittest.TestCase):
    def setUp(self):
        self.m = Fake("vault")

    def test_a_free_name_is_reserved_by_its_file_holding_the_server(self):
        self.assertEqual(names.reserve(self.m, HOME, "x", "lin"), "lin")
        self.assertEqual((self.m.files, self.m.journal.effects()), ({HOME + "/ws/x": "lin"}, ["[vault] create %s/ws/x" % HOME]))

    def test_a_held_name_answers_its_holder_and_is_left(self):
        self.m.files[HOME + "/ws/x"] = "mac"
        self.assertEqual((names.reserve(self.m, HOME, "x", "lin"), names.reserve(self.m, HOME, "x", "mac")), ("mac", "mac"))
        self.assertEqual(self.m.files, {HOME + "/ws/x": "mac"})

    def test_a_name_released_between_the_create_and_the_read_is_tried_again(self):
        tries = iter([False, True])
        self.m._create = lambda path, text: next(tries)
        self.assertEqual(names.reserve(self.m, HOME, "x", "lin"), "lin")

    def test_holders_lists_every_name_and_a_release_removes_one(self):
        self.m.files.update({HOME + "/ws/x": "lin", HOME + "/ws/y": "mac\n"})
        self.assertEqual(names.holders(self.m, HOME), {"x": "lin", "y": "mac"})
        names.release(self.m, HOME, "x")
        self.assertEqual((names.holders(self.m, HOME), names.holder(self.m, HOME, "x")), ({"y": "mac"}, None))


class TestAnswers(unittest.TestCase):
    """What `wk serve` answers; the asker is named by its address, as the world's whois names it."""

    def setUp(self):
        self.w = World(here="vault")
        self.vault = self.w.machines["vault"]

    def ask(self, method, path, who="lin"):
        return server.answer(self.w.inv("vault"), method, path, who)

    def test_a_server_reserves_a_free_name_and_again_finds_it_its_own(self):
        self.assertEqual(self.ask("PUT", "/ws/x"), (200, {"name": "x", "server": "lin"}))
        self.assertEqual(self.ask("PUT", "/ws/x"), (200, {"name": "x", "server": "lin"}))
        self.assertEqual(self.vault.files[HOME + "/ws/x"], "lin")

    def test_a_name_another_server_holds_is_409_naming_it_for_a_reservation_and_a_release(self):
        self.w.reserve("x", "mac")
        for method in ("PUT", "DELETE"):
            self.assertEqual(self.ask(method, "/ws/x"), (409, {"message": "x is mac's", "holder": "mac"}))
        self.assertEqual(self.vault.files[HOME + "/ws/x"], "mac")

    def test_a_release_by_the_holder_frees_the_name_and_an_unheld_one_is_404(self):
        self.w.reserve("x", "lin")
        self.assertEqual(self.ask("DELETE", "/ws/x"), (200, {"name": "x", "server": "lin"}))
        self.assertEqual(self.ask("DELETE", "/ws/x"), (404, {"message": "no server holds x"}))
        self.assertNotIn(HOME + "/ws/x", self.vault.files)

    def test_every_name_and_its_server_is_listed_to_any_machine_with_a_conf(self):
        self.w.reserve("x", "lin")
        self.w.reserve("y", "mac")
        for who in ("desk", "lin", "vault"):
            self.assertEqual(self.ask("GET", "/ws", who), (200, {"names": {"x": "lin", "y": "mac"}}))

    def test_a_conf_added_while_it_serves_is_read_at_the_next_request(self):
        inv = self.w.inv("vault")
        self.assertEqual(server.answer(inv, "GET", "/ws", "seat")[0], 403)
        self.w.confs = dict(self.w.confs, seat=conf.parse("seat", "kind=workstation"))
        self.assertEqual(server.answer(inv, "GET", "/ws", "seat"), (200, {"names": {}}))

    def test_a_node_with_no_conf_or_none_at_all_is_403(self):
        self.vault.on(("tailscale", "whois", "--json", "100.64.0.9"), Result(1, "", "no match for IP\n"))
        self.assertEqual(self.ask("GET", "/ws", "stranger"), (403, {"message": "stranger has no conf on the controller"}))
        self.assertEqual(self.ask("GET", "/ws", "100.64.0.9"), (403, {"message": "the tailnet names no node at 100.64.0.9"}))

    def test_only_a_server_reserves_or_releases(self):
        for method, path in (("PUT", "/ws/x"), ("DELETE", "/ws/x")):
            self.assertEqual(self.ask(method, path, "desk"), (403, {"message": "desk holds no workspace: it is a workstation"}))
        self.assertEqual(self.vault.listdir(HOME + "/ws"), [])

    def test_a_name_that_cannot_be_a_workspace_and_any_other_request_is_404(self):
        for method, path in (("PUT", "/ws/../x"), ("PUT", "/ws/X"), ("PUT", "/ws/"), ("GET", "/ws/x"), ("POST", "/ws"), ("PUT", "/other")):
            self.assertEqual(self.ask(method, path), (404, {"message": "no such request: %s %s" % (method, path)}), path)
        self.assertEqual([path for path in self.vault.files if "/.ssh/" not in path], [])

    def test_the_logins_are_the_store_holds_given_to_a_server_alone_and_no_push_key(self):
        self.w.secrets.values.update({"github-user": "me", "github-token": "ghp_t", "bugzilla-user": "me@example.org"})
        want = (200, {"env": {"GITHUB_COM_USERNAME": "me", "GITHUB_COM_TOKEN": "ghp_t", "GH_TOKEN": "ghp_t",
                              human.BUGZILLA + "_USERNAME": "me@example.org"}})
        for who in ("lin", "mac"):
            self.assertEqual(server.answer(self.w.inv("vault"), "POST", "/logins", who, body=self.w.proof(who)), want, who)
        self.assertEqual(self.ask("POST", "/logins", "desk"), (403, {"message": "desk holds no workspace: it is a workstation"}))
        self.assertEqual(self.ask("POST", "/logins", "vault"), (403, {"message": "vault holds no workspace: it is the controller"}))

    def test_there_is_no_push_key_to_ask_for_or_revoke(self):
        for path in ("/credentials", "/revoke"):
            self.assertEqual(self.ask("POST", path), (404, {"message": "no such request: POST %s" % path}))


class TestHttp(unittest.TestCase):
    def test_a_request_is_answered_as_json_with_the_askers_address(self):
        asked, log = [], io.StringIO()
        with contextlib.redirect_stderr(log), server.Server(("127.0.0.1", 0), lambda method, path, at, body: asked.append((method, path, at, body)) or (409, {"holder": "mac"})) as s:
            threading.Thread(target=s.serve_forever, daemon=True).start()
            self.addCleanup(s.shutdown)
            for method in ("GET", "PUT", "DELETE", "POST"):
                status, body = net.request(method, "http://127.0.0.1:%d/ws/x" % s.server_address[1], body=b"{}" if method == "POST" else None)
                self.assertEqual((status, json.loads(body)), (409, {"holder": "mac"}))
        self.assertEqual(asked, [(method, "/ws/x", "127.0.0.1", b"{}" if method == "POST" else b"") for method in ("GET", "PUT", "DELETE", "POST")])
        self.assertIn('"PUT /ws/x HTTP/1.1" 409', log.getvalue())


class TestIdle(unittest.TestCase):
    """The API closes a connection that says nothing."""

    def serve(self):
        s = server.Server(("127.0.0.1", 0), lambda method, path, at: (200, {"path": path}))
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        return s

    def silent(self, s):
        sock = socket.create_connection(s.server_address, 5)
        self.addCleanup(sock.close)
        sock.settimeout(10)
        return sock

    def test_a_client_that_sends_nothing_is_closed(self):
        with contextlib.redirect_stderr(io.StringIO()), mock.patch.object(server.Handler, "timeout", 0.5):
            sock = self.silent(self.serve())
            self.assertEqual(sock.recv(10), b"")


class TestServe(unittest.TestCase):
    def test_it_serves_on_the_tailnet_address_and_the_port_the_controllers_conf_names(self):
        w = World(here="vault", confs=dict(CONFS, vault="kind=controller\napi_port=0"))
        w.machines["vault"].on(("tailscale", "ip", "-4"), "127.0.0.1\nfd7a::1\n")
        served = []
        with mock.patch.object(server.Server, "serve_forever", lambda s: served.append(s.server_address[0])):
            r = w.wk("serve")
        self.assertEqual((r.code, served), (0, ["127.0.0.1"]))
        self.assertIn("==> serving the controller's API on 127.0.0.1:", r.err)

    def test_a_shared_machine_is_answered_on_a_socket_of_its_own_which_is_the_asker(self):
        w = World(here="vault", confs=dict(CONFS, vault="kind=controller\napi_port=0", lin="kind=linux\ngateway=gate.example:6789"))
        vault = w.machines["vault"]
        vault.on(("tailscale", "ip", "-4"), "127.0.0.1\n")
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home)
        path = home + "/run/api-lin.sock"
        serving, done, made, log = threading.Event(), threading.Event(), [], io.StringIO()

        def alone(inv, real=server.alone):
            made.extend(real(inv))
            return made

        def forever(s):
            serving.set()
            done.wait(10)
        with contextlib.redirect_stderr(log), mock.patch.object(server, "alone", alone), mock.patch.object(server.Server, "serve_forever", forever):
            thread = threading.Thread(target=server.serve, args=(w.inv("vault", {"WK_HOME": home}),), daemon=True)
            thread.start()
            try:
                self.assertTrue(serving.wait(10), "wk serve never served")
                self.assertEqual([oct(os.stat(p).st_mode & 0o777) for p in (path, home + "/run")], ["0o600", "0o700"])
                status, body = net.request("PUT", net.unix_url(path, "/ws/x"))
            finally:
                done.set()
                thread.join(10)
                for s in made:
                    s.shutdown()
                    s.server_close()
        self.assertEqual((status, json.loads(body), {p: t for p, t in vault.files.items() if "/.ssh/" not in p}),
                         (200, {"name": "x", "server": "lin"}, {home + "/ws/x": "lin"}))
        self.assertEqual([c.argv for c in vault.calls], [("tailscale", "ip", "-4")])
        self.assertIn("==> serving lin alone on %s\n" % path, log.getvalue())

    def test_the_port_is_wk_api_port_unless_the_conf_names_one(self):
        w = World()
        self.assertEqual((client.port(w.confs["vault"]), client.port(w.confs["vault"].__class__("v", "controller", {"api_port": "9"}))), (3129, 9))

    def test_no_tailnet_address_needs_a_person(self):
        w = World(here="vault")
        w.machines["vault"].on(("tailscale", "ip", "-4"), Result(1, "", "not running\n"))
        r = w.wk("serve")
        self.assertEqual((r.code, r.err), (4, "error: this machine has no tailnet address to serve on: `tailscale ip -4` said not running\n"
                                              "    check `tailscale status`\n"))

    def test_it_runs_on_the_controller_alone(self):
        self.assertIn("error: wk serve runs on the controller (vault)", World(here="lin").wk("serve").err)


class TestDoctor(unittest.TestCase):
    def rows(self, w, on="lin"):
        with mock.patch.object(net, "request", w._api(on)):
            return hooks.doctor(w.inv(on), w.confs[on], None)

    def test_an_api_that_answers_this_machine_is_ok(self):
        w = World(here="lin")
        w.workspace("x")
        self.assertEqual(self.rows(w), [DoctorRow("api", OK, "vault answers: 1 workspace names")])

    def test_an_api_that_does_not_answer_is_unknown_and_one_that_refuses_is_missing_naming_the_policy(self):
        w = World(here="lin")
        remedy = "wk machine setup vault --stage controller; and the tailnet's policy lets lin reach vault:3129"
        w.machines["vault"].down = True
        self.assertEqual(self.rows(w), [DoctorRow("api", UNKNOWN, "the controller, vault, did not answer (the fake is down)", remedy)])
        w.machines["vault"].down = False
        w.machines["vault"].on(("tailscale", "whois", "--json", "lin"), "")
        self.assertEqual(self.rows(w), [DoctorRow("api", MISSING, "the controller, vault, answered HTTP 403: the tailnet names no node at lin", remedy)])

    def test_a_controller_the_tailnet_gives_no_address_is_unknown(self):
        w = World(here="lin")
        w.machines["lin"].on(("tailscale", "ip", "-4"), Result(1, "", "no such peer\n"))
        row = self.rows(w)[0]
        self.assertEqual((row.name, row.status, row.detail), ("api", UNKNOWN, "the controller, vault, did not answer (`tailscale ip -4 vault` said no such peer)"))

    def test_a_workspace_has_no_row_of_its_own(self):
        w = World(here="lin")
        self.assertEqual(hooks.doctor(w.inv("lin"), w.confs["lin"], w.workspace("x")), [])


class TestTheLoginsNeedAPersonsSignature(unittest.TestCase):
    """POST /logins answers a signature by the git hosts' key over a challenge of the asker's own, once, while fresh."""

    def setUp(self):
        self.w = World(here="vault")
        self.w.secrets.values.update({"github-token": "ghp_t"})
        self.inv = self.w.inv("vault")

    def logins(self, body, who="lin"):
        return server.answer(self.inv, "POST", "/logins", who, body=body)

    def test_a_fresh_signed_challenge_is_answered_once(self):
        body = self.w.proof("lin")
        self.assertEqual(self.logins(body)[0], 200)
        self.assertEqual(self.logins(body), (403, {"message": "the challenge is none lin was given in the last 60 s, or it was answered already"}))

    def test_none_another_server_was_given_and_none_gone_stale_is_answered(self):
        self.assertEqual(self.logins(self.w.proof("mac"))[0], 403)
        body = self.w.proof("lin")
        self.w.clock.sleep(server.CHALLENGE_TTL + 1)
        self.assertEqual(self.logins(body)[0], 403)

    def test_no_signature_or_another_keys_is_refused(self):
        self.assertEqual(self.logins(b""), (403, {"message": "a request for the logins carries a challenge and its signature: `wk enter` makes them"}))
        made = server.answer(self.inv, "GET", "/challenge", "lin")[1]["challenge"]
        forged = json.dumps({"challenge": made, "signature": "signed %s by ssh-ed25519 AAAAother\n" % made}).encode()
        self.assertEqual(self.logins(forged), (403, {"message": "the signature is not the git hosts' key's: a person's logins are given to "
                                                                "the session their own ssh agent reaches"}))

    def test_a_challenge_is_a_servers_alone_and_without_the_keys_public_half_none_is_made(self):
        self.assertEqual(server.answer(self.inv, "GET", "/challenge", "desk")[0], 404)
        del self.w.machines["vault"].files["/home/u/.ssh/wk_git_ed25519.pub"]
        status, doc = server.answer(self.inv, "GET", "/challenge", "lin")
        self.assertEqual(status, 503)
        self.assertIn("`wk key set ssh-key --new`", doc["message"])

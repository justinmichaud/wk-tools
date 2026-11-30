"""`wk serve`: the controller's API, an HTTP server on its tailnet address.

    PUT /ws/<name>      reserves the name for the asker: 200; 409 naming the holder when another server holds it
    DELETE /ws/<name>   releases it when the asker holds it: 200; 404 when no server does; 409 naming the holder
    GET /ws             200 {"names": {"<name>": "<server>"}}
    POST /logins        a person's session's, which holds them in memory alone (a server's, a workstation's): the
                        logins git-webkit and gh read, 200 {"env": {"<variable>": "<value>"}}

The asker is the node `tailscale whois` names for the request's address; a node with no conf is answered 403, only a
server reserves and releases, and a server or a workstation asks for the logins. A shared
machine off the tailnet is answered on a Unix socket of its own, <wk home>/run/api-<machine>.sock, which its tunnel
forwards to (DESIGN.md, Shared machines): the socket is the asker. Every answer is a JSON object, and every refusal's says why in "message"."""

import http.server
import json
import os
import socketserver
import threading

from wk.api import client, names
from wk.core.act import die, info
from wk.core.conf import THE
from wk.core.errors import NEEDS_PERSON, Refused
from wk.creds import human
from wk.workspace.lifecycle import NAME

WHOIS_TIMEOUT = 10
# Each connection is a thread: past this many at once the next waits for one to end, then is closed.
MAX_CONNECTIONS = 64
# A client that sends nothing for this long is closed, and its thread ends.
IDLE_TIMEOUT = 30


def caller(inv, address):
    """The asker's conf, or why there is none."""
    r = inv.here.run(["tailscale", "whois", "--json", address], timeout=WHOIS_TIMEOUT)
    try:
        node = json.loads(r.out)["Node"]["Name"].split(".")[0]
    except (ValueError, KeyError, TypeError, AttributeError):
        return None, "the tailnet names no node at %s" % address
    confs = inv.fleet.load()
    if node not in confs:
        return None, "%s has no conf on the controller" % node
    return confs[node], None


def route(inv, method, path, who):
    home = inv.wk_home
    if (method, path) == ("GET", "/ws"):
        return 200, {"names": names.holders(inv.here, home)}
    if (method, path) == ("POST", "/logins") and (who.holds_workspaces or who.kind == "workstation"):
        return 200, {"env": human.logins(inv)}
    if method in ("PUT", "DELETE", "POST") and not who.holds_workspaces:
        return 403, {"message": "%s holds no workspace: it is %s" % (who.name, THE[who.kind])}
    name = path[len("/ws/"):]
    if method not in ("PUT", "DELETE") or not path.startswith("/ws/") or not NAME.fullmatch(name):
        return 404, {"message": "no such request: %s %s" % (method, path)}
    held = names.reserve(inv.here, home, name, who.name) if method == "PUT" else names.holder(inv.here, home, name)
    if held is None:
        return 404, {"message": "no server holds %s" % name}
    if held != who.name:
        return 409, {"message": "%s is %s's" % (name, held), "holder": held}
    if method == "DELETE":
        names.release(inv.here, home, name)
    return 200, {"name": name, "server": who.name}


def answer(inv, method, path, address, who=None):
    """(status, the JSON object answered) for one request from `address`, or from `who` on its own socket."""
    try:
        if who is None:
            who, why = caller(inv, address)
            if who is None:
                return 403, {"message": why}
        return route(inv, method, path, who)
    except Refused as e:
        return 502, {"message": str(e)}


def socket_path(inv, name):
    """Where the API answers the shared machine `name` alone."""
    return "%s/run/api-%s.sock" % (inv.wk_home, name)


class Handler(http.server.BaseHTTPRequestHandler):
    timeout = IDLE_TIMEOUT

    def reply(self):
        status, doc = self.server.answer(self.command, self.path, self.client_address[0])
        body = (json.dumps(doc, sort_keys=True) + "\n").encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_PUT = do_DELETE = do_POST = reply


class Bounded:
    """A thread per connection, at most `most` at once: the next waits up to `wait` seconds for one to end, and is then
    closed, so no number of askers grows the controller's threads past the bound."""
    most, wait = MAX_CONNECTIONS, IDLE_TIMEOUT

    def __init__(self, *args, **kwargs):
        self.slots = threading.BoundedSemaphore(self.most)
        super().__init__(*args, **kwargs)

    def process_request(self, request, client_address):
        if not self.slots.acquire(timeout=self.wait):
            info("closed a connection unanswered: %d are open" % self.most)
            return self.shutdown_request(request)
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


class Server(Bounded, http.server.ThreadingHTTPServer):
    def __init__(self, address, answer):
        super().__init__(address, Handler)
        self.answer = answer


class UnixServer(Bounded, socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    """The API on a Unix socket, 0600 in a 0700 directory: its one asker is the machine whose tunnel forwards to it."""
    daemon_threads = True

    def __init__(self, path, answer):
        if os.path.exists(path):
            os.unlink(path)
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        old = os.umask(0o177)
        try:
            super().__init__(path, Handler)
        finally:
            os.umask(old)
        self.answer = answer

    def get_request(self):
        conn, _ = self.socket.accept()
        return conn, ("unix", 0)


def serve(inv):
    r = inv.here.run(["tailscale", "ip", "-4"], timeout=WHOIS_TIMEOUT)
    if not r.ok or not r.out.split():
        die("this machine has no tailnet address to serve on: `tailscale ip -4` said %s\n    check `tailscale status`"
            % (r.err or r.out).strip(), NEEDS_PERSON)
    address = (r.out.split()[0], client.port(inv.fleet.controller))
    for conf in sorted(inv.fleet.load().values(), key=lambda c: c.name):
        if conf.gateway:
            path = socket_path(inv, conf.name)
            shared = UnixServer(path, lambda method, p, at, who=conf: answer(inv, method, p, at, who))
            threading.Thread(target=shared.serve_forever, daemon=True).start()
            info("serving %s alone on %s" % (conf.name, path))
    with Server(address, lambda method, path, at: answer(inv, method, path, at)) as server:
        info("serving the controller's API on %s:%d" % address)
        server.serve_forever()

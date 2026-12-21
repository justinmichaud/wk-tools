"""`wk serve`: the controller's API, an HTTP server on its tailnet address.

    PUT /ws/<name>      reserves the name for the asker: 200; 409 naming the holder when another server holds it
    DELETE /ws/<name>   releases it when the asker holds it: 200; 404 when no server does; 409 naming the holder
    GET /ws             200 {"names": {"<name>": "<server>"}}
    GET /challenge      200 {"challenge": "<hex>", "key": "<the git hosts' public key>"}: one use, for the asker alone,
                        for CHALLENGE_TTL seconds
    POST /logins        {"challenge", "signature"}: a person's session's on a server, which holds them in memory alone:
                        the logins git-webkit and gh read, 200 {"env": {"<variable>": "<value>"}}, when the signature
                        is the git hosts' key's over a challenge of the asker's, made by the person's ssh agent
                        (wk.creds.human.SIGN); 403 saying why when not

The asker is the node `tailscale whois` names for the request's address; a node with no conf is answered 403, only a
server reserves and releases or asks for the logins. A shared
machine off the tailnet is answered on a Unix socket of its own, <wk home>/run/api-<machine>.sock, which its tunnel
forwards to (DESIGN.md, Shared machines): the socket is the asker. Every answer is a JSON object, and every refusal's says why in "message"."""

import http.server
import json
import os
import secrets
import socketserver
import threading

from wk.api import client, names
from wk.core.act import die, info
from wk.core.conf import THE
from wk.core import machine
from wk.core.errors import NEEDS_PERSON, Refused
from wk.creds import human, rules
from wk.workspace.lifecycle import NAME

WHOIS_TIMEOUT = 10
# A client that sends nothing for this long is closed, and its thread ends.
IDLE_TIMEOUT = 30
# A challenge is answered within this long or never: wk enter signs it at once.
CHALLENGE_TTL = 60
# A request's body is a challenge and its signature: a few hundred bytes.
MAX_BODY = 16384
# {challenge: (the asker's name, when it was made)}, each taken by its one answer.
CHALLENGES, LOCK = {}, threading.Lock()


def public_key(inv):
    """The git hosts' key's public half, which the credentials role put beside the key in the controller's ~/.ssh, or None."""
    path = "%s/.ssh/%s.pub" % (inv.here.home, rules.SSH_KEY_FILE)
    return inv.here.read(path).strip() if inv.here.exists(path) else None


def challenge(inv, who):
    made = secrets.token_hex(32)
    with LOCK:
        for old in [c for c, (_, at) in CHALLENGES.items() if inv.clock.now() - at > CHALLENGE_TTL]:
            del CHALLENGES[old]
        CHALLENGES[made] = (who.name, inv.clock.now())
    return made


def proven(inv, who, body, key):
    """None when `body` signs a challenge made for `who` with the git hosts' key, or why not."""
    try:
        doc = json.loads(body or b"{}")
        made, signature = doc["challenge"], doc["signature"]
    except (ValueError, KeyError, TypeError):
        return "a request for the logins carries a challenge and its signature: `wk enter` makes them"
    with LOCK:
        held = CHALLENGES.pop(made, None) if isinstance(made, str) else None
    if held is None or held[0] != who.name or inv.clock.now() - held[1] > CHALLENGE_TTL:
        return "the challenge is none %s was given in the last %d s, or it was answered already" % (who.name, CHALLENGE_TTL)
    if not isinstance(signature, str) or not human.verified(inv.here, key, made, signature):
        return "the signature is not the git hosts' key's: a person's logins are given to the session their own ssh agent reaches"
    return None


def caller(inv, address):
    """The asker's conf, or why there is none."""
    r = inv.here.run(machine.tailscale(["whois", "--json", address]), timeout=WHOIS_TIMEOUT)
    try:
        node = json.loads(r.out)["Node"]["Name"].split(".")[0]
    except (ValueError, KeyError, TypeError, AttributeError):
        return None, "the tailnet names no node at %s" % address
    confs = inv.fleet.load()
    if node not in confs:
        return None, "%s has no conf on the controller" % node
    if confs[node].kind == "remote":
        return None, "%s is %s, which wk only names: it asks the controller nothing" % (node, THE[confs[node].kind])
    if confs[node].kind == "board":
        return None, "%s is %s, which runs its image and no wk: it asks the controller nothing" % (node, THE[confs[node].kind])
    return confs[node], None


def route(inv, method, path, who, body=b""):
    home = inv.wk_home
    if (method, path) == ("GET", "/ws"):
        return 200, {"names": names.holders(inv.here, home)}
    if path in ("/challenge", "/logins") and who.holds_workspaces:
        key = public_key(inv)
        if key is None:
            return 503, {"message": "the controller holds no git hosts' key to check a signature with: `wk key set ssh-key --new` "
                                    "makes one and `wk machine setup %s` puts its public half in ~/.ssh" % inv.fleet.hostname}
        if method == "GET" and path == "/challenge":
            return 200, {"challenge": challenge(inv, who), "key": key}
        if method == "POST" and path == "/logins":
            why = proven(inv, who, body, key)
            return (403, {"message": why}) if why else (200, {"env": human.logins(inv)})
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


def answer(inv, method, path, address, who=None, body=b""):
    """(status, the JSON object answered) for one request from `address`, or from `who` on its own socket."""
    try:
        if who is None:
            who, why = caller(inv, address)
            if who is None:
                return 403, {"message": why}
        return route(inv, method, path, who, body)
    except Refused as e:
        return 502, {"message": str(e)}


def socket_path(inv, name):
    """Where the API answers the shared machine `name` alone."""
    return "%s/run/api-%s.sock" % (inv.wk_home, name)


class Handler(http.server.BaseHTTPRequestHandler):
    timeout = IDLE_TIMEOUT

    def reply(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(min(length, MAX_BODY)) if length else b""
        status, doc = self.server.answer(self.command, self.path, self.client_address[0], body)
        body = (json.dumps(doc, sort_keys=True) + "\n").encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_PUT = do_DELETE = do_POST = reply


class Server(http.server.ThreadingHTTPServer):
    def __init__(self, address, answer):
        super().__init__(address, Handler)
        self.answer = answer


class UnixServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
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


def alone(inv):
    """The servers that each answer one shared machine on its own socket, every one serving in a thread."""
    servers = []
    for conf in sorted(inv.fleet.load().values(), key=lambda c: c.name):
        if conf.gateway:
            path = socket_path(inv, conf.name)
            shared = UnixServer(path, lambda method, p, at, body, who=conf: answer(inv, method, p, at, who, body))
            threading.Thread(target=shared.serve_forever, daemon=True).start()
            info("serving %s alone on %s" % (conf.name, path))
            servers.append(shared)
    return servers


def serve(inv):
    r = inv.here.run(machine.tailscale(["ip", "-4"]), timeout=WHOIS_TIMEOUT)
    if not r.ok or not r.out.split():
        die("this machine has no tailnet address to serve on: `tailscale ip -4` said %s\n    check `tailscale status`"
            % (r.err or r.out).strip(), NEEDS_PERSON)
    address = (r.out.split()[0], client.port(inv.fleet.controller))
    alone(inv)
    with Server(address, lambda method, path, at, body: answer(inv, method, path, at, body=body)) as server:
        info("serving the controller's API on %s:%d" % address)
        server.serve_forever()

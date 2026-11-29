"""The one function that speaks HTTP for wk: every credential's probe, the rotation and the controller's API go through
it, and a test replaces it, so no test reaches the network."""

import http.client
import socket
import urllib.error
import urllib.parse
import urllib.request

TIMEOUT = 20


class NoAnswer(Exception):
    """No HTTP answer came. What the far end would have said is unknown."""


class UnixConnection(http.client.HTTPConnection):
    """HTTP over a Unix socket: a machine off the tailnet reaches the controller's API through one (wk.api.client)."""

    def __init__(self, path, timeout):
        super().__init__("localhost", timeout=timeout)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


def unix_url(path, rest):
    """The URL of `rest` (a request path) on the HTTP server at the Unix socket `path`."""
    return "http+unix://%s%s" % (urllib.parse.quote(path, safe=""), rest)


def request(method, url, headers=None, body=None, timeout=TIMEOUT):
    """(status, body) of one request; NoAnswer when none came within `timeout` seconds. `body` is bytes. A URL of
    unix_url's is asked over that socket."""
    if url.startswith("http+unix://"):
        where, _, rest = url[len("http+unix://"):].partition("/")
        conn = UnixConnection(urllib.parse.unquote(where), timeout)
        try:
            conn.request(method, "/" + rest, body=body, headers=dict({"User-Agent": "wk"}, **(headers or {})))
            r = conn.getresponse()
            return r.status, r.read()
        except (OSError, http.client.HTTPException) as e:
            raise NoAnswer("%s: %s" % (type(e).__name__, e))
        finally:
            conn.close()
    req = urllib.request.Request(url, method=method, data=body, headers=dict({"User-Agent": "wk"}, **(headers or {})))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        with e:
            return e.code, e.read()
    except (OSError, http.client.HTTPException) as e:
        raise NoAnswer("%s: %s" % (type(e).__name__, e))

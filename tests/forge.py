"""A git host on this machine for the real git to clone from over HTTPS: a directory of bare repositories served as
files (git's dumb protocol), under a certificate made for the test. Everything under `private/` asks for a login, HTTP
Basic as GitLab's and GitHub's do, and takes any user name with the one token; `asked` records each request's path and
the login it came with.

    with Forge(tmp, token="t0ken") as forge:
        forge.host                  # 127.0.0.1:<port>, which a Host entry names
        forge.repository("private/n.git")       # one commit on `trunk`; returns its directory
        forge.env                   # what the test's git needs to trust the certificate"""

import base64
import functools
import http.server
import os
import ssl
import subprocess
import threading

WHO = ["-c", "user.name=t", "-c", "user.email=t@example.test"]


class Forge:
    def __init__(self, tmp, token):
        self.root, self.token, self.asked = os.path.join(tmp, "forge"), token, []
        os.makedirs(self.root)
        cert, key = os.path.join(tmp, "forge.pem"), os.path.join(tmp, "forge.key")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", cert, "-days", "1",
                        "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1"], check=True, capture_output=True)
        forge = self

        class Handler(http.server.SimpleHTTPRequestHandler):
            def do_GET(self):
                given = self.headers.get("Authorization", "")
                login = base64.b64decode(given[len("Basic "):]).decode() if given.startswith("Basic ") else None
                forge.asked.append((self.path.split("?")[0], login))
                if self.path.startswith("/private/") and (login is None or login.split(":", 1)[1] != forge.token):
                    self.send_response(401)
                    self.send_header("WWW-Authenticate", 'Basic realm="forge"')
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                super().do_GET()

            def log_message(self, *args):
                pass
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=self.root))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        self.host, self.env = "127.0.0.1:%d" % self.server.server_address[1], {"GIT_SSL_CAINFO": cert}

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()

    def repository(self, path):
        """A bare repository at `path` with one commit, and what the dumb protocol reads of it."""
        work, bare = os.path.join(self.root, "work-" + path.replace("/", "-")), os.path.join(self.root, path)
        for words in (["init", "--quiet", "--initial-branch=trunk", work], ["-C", work] + WHO + ["commit", "--quiet", "--allow-empty", "-m", "one"],
                      ["clone", "--quiet", "--bare", work, bare], ["-C", bare, "update-server-info"]):
            subprocess.run(["git"] + words, check=True, capture_output=True)
        return bare

    def commit(self, path, subject):
        """One more commit in the repository at `path`, pushed there."""
        work, bare = os.path.join(self.root, "work-" + path.replace("/", "-")), os.path.join(self.root, path)
        for words in (["-C", work] + WHO + ["commit", "--quiet", "--allow-empty", "-m", subject], ["-C", work, "push", "--quiet", bare, "trunk"],
                      ["-C", bare, "update-server-info"]):
            subprocess.run(["git"] + words, check=True, capture_output=True)

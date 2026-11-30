"""What an agent session takes from the credentials lane: the environment that points it at the injector, or, as the way
through when the injector cannot serve, the place Claude's own login is kept on the server."""

import hashlib
import unicodedata

from wk.core.vars import VARS

CA = "injector-ca.pem"
LOGIN_DIR = "claude-login"
# `wk ai claude --own-login`'s: where Claude keeps a login of its own on the server, which no server should hold.
OWN_LOGIN_DIR = "claude-own-login"
# The injector's directory under the controller's wk home (the controller role's wk_injector_dir): its CA, its login.
INJECTOR_DIR = "injector"
# On a shared machine off the tailnet, under its wk home: the controller's tunnel forwards it to the injector.
INJECTOR_SOCKET = "run/injector.sock"
# What agent_env sets, which a session with a login of its own has unset.
INJECTOR_VARS = ("HTTPS_PROXY", "https_proxy", "NODE_EXTRA_CA_CERTS")


def port(inv):
    return inv.fleet.controller.get("injector_port", VARS["wk_injector_port"])


def injector(inv):
    """The injector's "host:port" on the tailnet; on a shared machine off it, the relay's in the workspace's container."""
    return "%s:%s" % ("127.0.0.1" if inv.fleet.here.gateway else inv.fleet.controller.name, port(inv))


def agent_env(inv):
    """The environment an agent session adds: the injector as its proxy, the injector's CA added to its trust, and
    the directory holding the placeholder login."""
    at = injector(inv)
    return {"HTTPS_PROXY": "http://" + at, "https_proxy": "http://" + at, "NODE_EXTRA_CA_CERTS": "%s/%s" % (inv.wk_home, CA),
            "CLAUDE_SECURESTORAGE_CONFIG_DIR": "%s/%s" % (inv.wk_home, LOGIN_DIR)}


def own_login(home):
    return "%s/%s" % (home, OWN_LOGIN_DIR)


def keychain_item(directory):
    """The login keychain's item in which Claude Code on a Mac keeps the login of CLAUDE_SECURESTORAGE_CONFIG_DIR
    `directory` (beside a .credentials.json there, when the keychain refuses it): its own name and the first 8 hex
    digits of the directory's SHA-256, measured in Claude Code 2.1.332. The person's own item, with no suffix, is
    never one of these."""
    return "Claude Code-credentials-" + hashlib.sha256(unicodedata.normalize("NFC", directory).encode()).hexdigest()[:8]

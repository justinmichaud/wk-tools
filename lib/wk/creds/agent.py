"""What an agent session takes from the credentials lane: the environment that points it at the injector."""

from wk.core.vars import VARS
from wk.creds import human
from wk.creds.injector import PLACEHOLDER

CA = "injector-ca.pem"
LOGIN_DIR = "claude-login"
# The injector's directory under the controller's wk home (the controller role's wk_injector_dir): its CA, its login.
INJECTOR_DIR = "injector"
# On a shared machine off the tailnet, under its wk home: the controller's tunnel forwards it to the injector.
INJECTOR_SOCKET = "run/injector.sock"
# What Claude Code sources before each shell command of a session (its own CLAUDE_ENV_FILE). The commands an agent
# runs keep the injector as their proxy, for it is where git-webkit's Bugzilla login is completed (BUGZILLA_ENV), but
# not for GitHub: a session's proxy is the controller, whose uplink is not a server's, and a fetch through it ran at
# the controller's upload speed (measured, STATUS.md).
SHELL_ENV = "claude-env.sh"
SHELL_ENV_TEXT = "NO_PROXY=github.com,githubusercontent.com\nno_proxy=$NO_PROXY\nexport NO_PROXY no_proxy\n"
# A workstation's: the person's own `claude`, whose commands reach the network themselves; Bugzilla's login there is
# the person's, at rest.
SHELL_ENV_DIRECT = "unset HTTPS_PROXY https_proxy\n"
# What an agent's git-webkit reads for Bugzilla: the user the setup wrote down, and a placeholder the injector
# replaces with the password, which it alone holds. Python's requests trusts the bundle that has the injector's CA.
BUGZILLA_USER = "bugzilla-user"
CA_BUNDLE = "ca-bundle.pem"
# What agent_env sets to point a session at the injector.
INJECTOR_VARS = ("HTTPS_PROXY", "https_proxy", "NODE_EXTRA_CA_CERTS")


def port(inv):
    return int(inv.fleet.controller.get("injector_port", VARS["wk_injector_port"]))


def injector(inv):
    """The injector's "host:port" on the tailnet; on a shared machine off it, the relay's in the workspace's container."""
    return "%s:%s" % ("127.0.0.1" if inv.fleet.here.gateway else inv.fleet.controller.name, port(inv))


def bugzilla_env(m, home):
    """What an agent's session on the machine `m` adds for Bugzilla, when the setup wrote the user down there."""
    user = (m.read("%s/%s" % (home, BUGZILLA_USER)) or "").strip()
    if not user:
        return {}
    return {human.BUGZILLA + "_USERNAME": user, human.BUGZILLA + "_PASSWORD": PLACEHOLDER,
            "REQUESTS_CA_BUNDLE": "%s/%s" % (home, CA_BUNDLE)}


def agent_env(inv, home=None):
    """The environment an agent session adds: the injector as its proxy, the injector's CA added to its trust, the
    directory holding the placeholder login, and the file that takes the proxy out of the session's shell commands. `home` is the wk home of the machine the session runs on, when it is
    not this one (a workstation's, which the inventory names for its launcher)."""
    at, home = injector(inv), home or inv.wk_home
    return {"HTTPS_PROXY": "http://" + at, "https_proxy": "http://" + at, "NODE_EXTRA_CA_CERTS": "%s/%s" % (home, CA),
            "CLAUDE_SECURESTORAGE_CONFIG_DIR": "%s/%s" % (home, LOGIN_DIR), "CLAUDE_ENV_FILE": "%s/%s" % (home, SHELL_ENV)}

"""What an agent session takes from the credentials lane: the environment that points it at the injector."""

from wk.core.vars import VARS

CA = "injector-ca.pem"
LOGIN_DIR = "claude-login"
# The injector's directory under the controller's wk home (the controller role's wk_injector_dir): its CA, its login.
INJECTOR_DIR = "injector"
# On a shared machine off the tailnet, under its wk home: the controller's tunnel forwards it to the injector.
INJECTOR_SOCKET = "run/injector.sock"
# What Claude Code sources before each shell command of a session (its own CLAUDE_ENV_FILE): the commands an agent runs
# reach the network themselves, and Claude Code alone goes through the injector. A session's proxy is the controller,
# whose uplink is not a server's: a fetch through it ran at the controller's upload speed (measured, STATUS.md).
SHELL_ENV = "claude-env.sh"
SHELL_ENV_TEXT = "unset HTTPS_PROXY https_proxy\n"
# What agent_env sets to point a session at the injector.
INJECTOR_VARS = ("HTTPS_PROXY", "https_proxy", "NODE_EXTRA_CA_CERTS")


def port(inv):
    return int(inv.fleet.controller.get("injector_port", VARS["wk_injector_port"]))


def injector(inv):
    """The injector's "host:port" on the tailnet; on a shared machine off it, the relay's in the workspace's container."""
    return "%s:%s" % ("127.0.0.1" if inv.fleet.here.gateway else inv.fleet.controller.name, port(inv))


def agent_env(inv, home=None):
    """The environment an agent session adds: the injector as its proxy, the injector's CA added to its trust, the
    directory holding the placeholder login, and the file that takes the proxy out of the session's shell commands. `home` is the wk home of the machine the session runs on, when it is
    not this one (a workstation's, which the inventory names for its launcher)."""
    at, home = injector(inv), home or inv.wk_home
    return {"HTTPS_PROXY": "http://" + at, "https_proxy": "http://" + at, "NODE_EXTRA_CA_CERTS": "%s/%s" % (home, CA),
            "CLAUDE_SECURESTORAGE_CONFIG_DIR": "%s/%s" % (home, LOGIN_DIR), "CLAUDE_ENV_FILE": "%s/%s" % (home, SHELL_ENV)}

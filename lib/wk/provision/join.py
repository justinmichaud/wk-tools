"""A Mac server joins the tailnet by one line a person types in Terminal on the freshly installed Mac: sudo with no
password for the conf's user, as a Linux server's install gives (the setup's root steps are plain tasks), Homebrew
and its `tailscale` formula, the open-source tailscaled as the system's daemon, then `tailscale up --ssh` under a
one-off, pre-approved, tagged auth key the controller makes through the tailnet's API, named for the Mac's conf. The
node the erased system left is retired first, as a Linux server's install retires the one it replaces."""

import json
import shlex

from wk.core import act
from wk.core.act import barrier, die
from wk.core.errors import NEEDS_PERSON
from wk.core.vars import VARS
from wk.creds import rules

EXPIRY = 24 * 3600
SUDOERS = "%s ALL=(ALL) NOPASSWD: ALL"
# The sudoers file is checked before root puts it in place: one sudo cannot parse is the end of sudo. Its `sudo` is the
# one time the password is asked for; Homebrew's installer, unattended, refuses a sudo that would ask. The line stops
# at once in an account the conf does not name: its sudoers rule and every later ssh would name a login that is not
# there. A fresh Mac sleeps after a minute idle, and whenever its lid is shut, and leaves the tailnet before any setup
# reaches it: the line ends every sleep, as the setup declares it (quiet.yml).
LINE = ('test "$(id -un)" = %(user)s && f=$(mktemp) && echo %(sudoers)s > "$f" && visudo -cf "$f" '
        '&& sudo install -o root -g wheel -m 0440 "$f" /etc/sudoers.d/wk && rm "$f" && sudo pmset -a disablesleep 1 '
        '&& NONINTERACTIVE=1 /bin/bash -c "$(curl -fsSL %(brew)s)" && eval "$(/opt/homebrew/bin/brew shellenv)" '
        '&& brew install tailscale && sudo "$(brew --prefix)/bin/tailscaled" install-system-daemon '
        '&& sudo "$(brew --prefix)/bin/tailscale" up --ssh --auth-key=%(key)s --hostname=%(name)s')


def old_nodes(name, api_key):
    """The tailnet's nodes named exactly for the machine, which a new join would be numbered after (<name>-1): the
    erased system's, to retire. One still connected is a barrier: its system is not erased."""
    status, doc = rules.ask("GET", VARS["wk_tailnet_api"] + "/tailnet/-/devices", api_key)
    if status != 200:
        die("the tailnet's API listed no devices: it %s\n    tailnet-api-key must be allowed to read devices: `wk key check`"
            % said(status, doc), NEEDS_PERSON)
    found = [d for d in doc.get("devices") or [] if str(d.get("name", "")).split(".")[0] == name]
    if any(d.get("connectedToControl", True) for d in found):
        barrier("%s is on the tailnet now, so it is not erased, or it has joined already: erase it and type this again, or go on "
                "with `wk machine setup %s`; forced, its node is retired" % (name, name))
    return found


def retire(name, api_key, nodes):
    for node in nodes:
        status, doc = act.act("tailscale", "DELETE /device/%s, the node of %s as it was" % (node["nodeId"], name),
                              lambda: rules.ask("DELETE", "%s/device/%s" % (VARS["wk_tailnet_api"], node["nodeId"]), api_key), (200, {}))
        if status != 200:
            die("the tailnet's API retired no node of %s: it %s\n    tailnet-api-key must be allowed to delete devices, or delete "
                "%s at https://login.tailscale.com/admin/machines; then this again" % (name, said(status, doc), name), NEEDS_PERSON)


def said(status, doc):
    return "answered HTTP %s: %s" % (status, doc.get("message", "")) if status else "did not answer (%s)" % doc["message"]


def key(inv, name, api_key):
    """A new auth key that joins one machine, pre-approved and tagged as a server; None under --dry-run."""
    body = {"capabilities": {"devices": {"create": {"reusable": False, "ephemeral": False, "preauthorized": True,
                                                    "tags": VARS["wk_server_tags"]}}},
            "expirySeconds": EXPIRY, "description": "wk install %s" % name}
    status, doc = act.act("tailscale", "POST /tailnet/-/keys for %s" % name,
                          lambda: rules.ask("POST", VARS["wk_tailnet_api"] + "/tailnet/-/keys", api_key, json.dumps(body).encode(),
                                            {"Content-Type": "application/json"}), (None, {}))
    if act.flags.dry_run:
        return None
    if status != 200 or rules.tailnet_key_check(str(doc.get("key", ""))):
        die("the tailnet's API made no auth key: it %s\n    tailnet-api-key must be allowed to make keys tagged %s: `wk key check`"
            % (said(status, doc), ", ".join(VARS["wk_server_tags"])), NEEDS_PERSON)
    return doc["key"]


def line(auth_key, name, user):
    return LINE % {"user": shlex.quote(user), "sudoers": shlex.quote(SUDOERS % user), "brew": shlex.quote(VARS["wk_homebrew_install"]),
                   "key": shlex.quote(auth_key), "name": shlex.quote(name)}

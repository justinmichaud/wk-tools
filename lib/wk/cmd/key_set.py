"""Store one credential on the controller, after checking it: the file <wk home>/secrets/<name>, mode 0600.

The value is read from standard input, or asked for without echo at a terminal; it is never an argument. A value of
several lines (the claude.ai login) is piped in: `wk key set claude-login < .credentials.json`, though `wk key login`
makes, stores and delivers that one in one command. The file is replaced whole, never half-written. It is stored
unless its shape is wrong or its issuer refuses it (`--force` stores what an issuer refuses); an issuer that does not
answer is said so.

The names: github-user, github-token, bugzilla-user, bugzilla-password, litellm-key, claude-login, tailnet-auth-key,
tailnet-api-key, wifi-ssid, wifi-psk, sudo-password, ssh-key (`--new` makes one here), bmc/<machine>/user,
bmc/<machine>/password and mac/<machine>/password.
`wk key check` says what each is for. litellm-key is the one an agent session can read."""

import getpass

from wk.core.act import die, info
from wk.core.decl import CONTROLLER, Command, Opt
from wk.creds import rules

COMMAND = Command(on=CONTROLLER, takes=("name",), opts=(Opt("--new", "make a new one here (the ssh key: ssh-keygen) instead of reading one"),))


def main(args, inv):
    rule = rules.find(args.name)
    if args.new:
        if rule.make is None:
            die("%s is made by its issuer, not here: %s" % (rule.name, rule.set_by))
        value = rule.make(rules.context(inv)).strip()
    else:
        if rule.page and inv.stdin.isatty():
            info("%s makes one, its name and scopes filled in: %s" % (rule.name, rule.page))
        value = (getpass.getpass("%s (%s): " % (rule.name, rule.what)) if inv.stdin.isatty() else inv.stdin.read()).strip()
    said = rules.keep(inv, rule, value, made=args.new)
    # The claude.ai login goes to the injector, here, and to no server.
    here = inv.fleet.here.name
    delivers = ("`wk machine setup %s --stage controller` gives it to the injector; `wk key login`, typed on %s, makes a login, "
                "stores it and gives it at once" % (here, here) if rule.name == "claude-login"
                else "a person's `wk enter`, `wk new` and `wk sync` are given it from here; `wk machine setup <workstation>` copies it there as the backup"
                if rule.name == "ssh-key" else "`wk machine setup <server>` delivers it" + at_rest(inv))
    info("%s; %s" % (said, delivers))


def at_rest(inv):
    """A workstation holds a person's logins at rest in its env.sh, written by its setup: until the next one its shells
    push with the old value (measured on ante, 2026-12-16: a day of 401s after the token was replaced here)."""
    workstations = [c.name for c in inv.fleet.machines() if c.kind == "workstation"]
    if not workstations:
        return ""
    return ", and `wk machine setup %s --stage workstation` rewrites the env.sh that holds the old one until then" % " / ".join(workstations)

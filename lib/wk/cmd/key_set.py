"""Store one credential on the controller, after checking it: the file <wk home>/secrets/<name>, mode 0600.

The value is read from standard input, or asked for without echo at a terminal; it is never an argument. A value of
several lines (the claude.ai login) is piped in: `wk key set claude-login < .credentials.json`. The file is replaced
whole, never half-written. It is stored unless its shape is wrong or its issuer refuses it (`--force` stores what an
issuer refuses); an issuer that does not answer is said so.

The names: github-user, github-token, bugzilla-user, bugzilla-password, litellm-key, claude-login, tailnet-auth-key,
tailnet-api-key, wifi-ssid, wifi-psk, sudo-password and bmc/<machine>/user, bmc/<machine>/password.
`wk key check` says what each is for. litellm-key is the one an agent session can read."""

import getpass

from wk.core.act import barrier, die, info, warn
from wk.core.decl import CONTROLLER, Command
from wk.creds import rules

COMMAND = Command(on=CONTROLLER, takes=("name",))


def main(args, inv):
    rule = rules.find(args.name)
    store = inv.secrets()
    value = (getpass.getpass("%s (%s): " % (rule.name, rule.what)) if inv.stdin.isatty() else inv.stdin.read()).strip()
    why = rule.check(value)
    if why:
        die("that is not %s: %s\n    nothing is stored" % (rule.what, why))
    verdict, detail = rule.probe(value, rules.Context(store.get, inv.clock.now(), inv.fleet.here.get("litellm_url")))
    if verdict == rules.BAD:
        barrier("%s: %s\n    nothing is stored" % (rule.name, detail))
    if verdict == rules.UNKNOWN:
        warn("%s is stored unverified: %s" % (rule.name, detail))
    store.put(rule.name, value)
    # The claude.ai login goes to the injector, here, and to no server.
    delivers = ("`wk machine setup %s --stage controller` gives it to the injector" % inv.fleet.here.name if rule.name == "claude-login"
                else "`wk machine setup <server>` delivers it")
    info("stored %s%s; %s" % (rule.name, ": " + detail if verdict == rules.OK else "", delivers))

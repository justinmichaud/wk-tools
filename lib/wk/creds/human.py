"""What a person's session holds and an agent's never does (DESIGN.md, Trust): the logins git-webkit and gh read, as
its process's environment, and git configured to push to GitHub over HTTPS with them.

    logins(inv)             on the controller: {variable: value}, the API's answer to POST /logins; with AGENT_NAMES,
                            to POST /logins/agent
    ENV                     each variable and the credential it holds: what a workstation's env.sh exports
    NAMES                   those variables: what `wk ai` unsets in an agent's session
    agents(m)               the agent sessions running on a server, which can read whatever a person's session holds

Nothing of them is written on a server: `wk enter` holds them in memory alone. A workstation holds them at rest, in its
env.sh, which the workstation role writes: it works with wk out of the way (DESIGN.md, Credentials)."""

import re
import urllib.parse

from wk.webkit import PROJECT

BUGZILLA = urllib.parse.urlsplit(PROJECT["bugzilla"]).hostname.upper().replace(".", "_")
# What git-webkit (webkitcorepy.credentials: <HOST>_USERNAME and <HOST>_TOKEN or _PASSWORD) and gh read.
ENV = (("GITHUB_COM_USERNAME", "github-user"), ("GITHUB_COM_TOKEN", "github-token"), ("GH_TOKEN", "github-token"),
       (BUGZILLA + "_USERNAME", "bugzilla-user"), (BUGZILLA + "_PASSWORD", "bugzilla-password"))
NAMES = tuple(sorted({var for var, _ in ENV}))
# What an agent's session holds of them: the Bugzilla login, as git-webkit reads it, so an agent reads and files bugs
# as the person. Not GitHub's: agents neither push nor change anything there (DESIGN.md, Trust).
AGENT_NAMES = tuple(var for var in NAMES if var.startswith(BUGZILLA))
# A push to GitHub over HTTPS answered with the session's token, read from its environment when git asks, and a refusal
# when there is none (an agent's session): what every server's and workstation's env.sh configures, so
# a push and `git-webkit pr` need no key anywhere. The helper is configuration, not a secret.
# It is GitHub's one helper: the empty value first drops every helper configured before it, such as the osxkeychain of
# Xcode's git on a Mac, whose keychain may hold a person's login; and `quit=1` stops git from prompting, which under a
# terminal waits for an answer nobody gives (measured: the check's agent push on tolken).
HELPER = ('!f() { test "$1" = get || return 0; if test -n "$GITHUB_COM_TOKEN"; then '
          'printf "username=%s\\npassword=%s\\n" "${GITHUB_COM_USERNAME:-wk}" "$GITHUB_COM_TOKEN"; else echo quit=1; fi; }; f')
HTTPS_PUSH = (("credential.https://github.com.helper", ""), ("credential.https://github.com.helper", HELPER),
              ("url.https://github.com/.pushInsteadOf", "git@github.com:"), ("url.https://github.com/.pushInsteadOf", "ssh://git@github.com/"))


# An agent's own process: its program is one the agents role installed. `ps`, which Linux and macOS read alike.
AGENT = re.compile(r"\s*(\d+) (\S*/cache/agents/(claude|pi)/\S*)(.*)")


def logins(inv, names=NAMES):
    """{variable: value}: the logins git-webkit and gh read, those of `names` the controller holds."""
    store = inv.secrets()
    env = {var: store.get(name) for var, name in ENV if var in names}
    return {var: value for var, value in env.items() if value}


def agents(m):
    """One line per running agent session: its process id, the agent, and its words."""
    found = [AGENT.fullmatch(line) for line in m.run(["ps", "-A", "-o", "pid=,args="]).out.splitlines()]
    return ["%s %s%s" % (f.group(1), f.group(3), f.group(4)[:100]) for f in found if f]

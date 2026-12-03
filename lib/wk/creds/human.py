"""What a person's session holds and an agent's never does (DESIGN.md, Trust): the logins git-webkit and gh read, as
its process's environment, and git configured to push to each host wk holds a login for over HTTPS with them. All of
it is derived from the hosts' table (wk.creds.rules.HOSTS), and Bugzilla's login beside it.

    logins(inv)             on the controller: {variable: value}, the API's answer to POST /logins
    env()                   each variable and the credential it holds: what a workstation's env.sh exports
    names()                 those variables: what `wk ai` unsets in an agent's session
    https_push()            git's configuration, as (key, value) pairs: what every env.sh sets
    git()                   git with that configuration for one command, asking nobody at a terminal: a clone, a fetch
    agents(m)               the agent sessions running on a server, which can read whatever a person's session holds

Nothing of them is written on a server: `wk enter` holds them in memory alone. A workstation holds them at rest, in its
env.sh, which the workstation role writes: it works with wk out of the way (DESIGN.md, Credentials)."""

import re
import urllib.parse

from wk.creds import rules
from wk.webkit import PROJECT

BUGZILLA = urllib.parse.urlsplit(PROJECT["bugzilla"]).hostname.upper().replace(".", "_")
# What git-webkit reads Bugzilla's login from (webkitcorepy.credentials: <HOST>_USERNAME and _PASSWORD). It is no git
# host: nothing is cloned from it or pushed to it, so it is not in the hosts' table.
BUGZILLA_ENV = ((BUGZILLA + "_USERNAME", "bugzilla-user"), (BUGZILLA + "_PASSWORD", "bugzilla-password"))
# A push to a host over HTTPS answered with the session's token, read from its environment when git asks, and a refusal
# when there is none (an agent's session): what every server's and workstation's env.sh configures, so
# a push and `git-webkit pr` need no key anywhere. The helper is configuration, not a secret.
# It is the host's one helper: the empty value first drops every helper configured before it, such as the osxkeychain of
# Xcode's git on a Mac, whose keychain may hold a person's login; and `quit=1` stops git from prompting, which under a
# terminal waits for an answer nobody gives (measured: the check's agent push on tolken). git's own words for that
# refusal are the helper's text and "told us to quit", so the helper first says on stderr whose shell this is and what
# to type (a push from Zed's terminal on moose, a plain ssh shell, was read as wk broken). git asks a helper for a fetch
# as for a push, and tells it neither: what the helper says fits both.
HELPER = ('!f() { test "$1" = get || return 0; if test -n "$@TOKEN@"; then '
          'printf "username=%s\\npassword=%s\\n" "@USER@" "$@TOKEN@"; '
          'elif test -n "$WK_AGENT"; then '
          'echo "wk: this is the session of an agent ($WK_AGENT), which is given no @NAME@ login: what asks for one, a push or a fetch, is the person\'s to type" >&2; echo quit=1; '
          'else printf \'wk: this shell holds no @NAME@ login, so git is told to stop: push from `wk enter %s`, whose shell '
          'is given it\\n\' "${WK_WORKSPACE:-<ws>}" >&2; echo quit=1; fi; }; f')


def helper(host):
    """The credential helper of one host: HELPER with the host's name and the first variable of each half of its login."""
    # A host with no account's name in its entry takes any: GitLab validates none beside a token.
    said = {"TOKEN": host.token_env[0], "USER": "${%s:-wk}" % host.user_env[0] if host.user_env else "wk", "NAME": host.name}
    return re.sub("@(%s)@" % "|".join(said), lambda found: said[found.group(1)], HELPER)


def https_push():
    """git's configuration for every host: its helper alone, and a push to its ssh address sent over HTTPS."""
    return tuple(pair for host in rules.HOSTS for pair in (
        [("credential.https://%s.helper" % host.host, ""), ("credential.https://%s.helper" % host.host, helper(host))]
        + [("url.https://%s/.pushInsteadOf" % host.host, prefix) for prefix in ssh_prefixes(host)]))


def ssh_prefixes(host):
    """What a repository's ssh address on `host` starts with: both of git's forms, or with a port the one form that has one."""
    if host.ssh_port:
        return ["ssh://git@%s:%d/" % (host.host, host.ssh_port)]
    return ["git@%s:" % host.host, "ssh://git@%s/" % host.host]


def git():
    """The start of a git line that is answered a login by the hosts' helpers alone, from the environment it is run
    with, and asks nobody at a terminal: what clones and fetches a repository that is not WebKit's. The helpers are that
    one command's configuration, and what they answer with is that one process's environment: nothing is written, and a
    process given no login is refused by name where a repository asks for one."""
    return ["env", "GIT_TERMINAL_PROMPT=0", "git"] + [word for key, value in https_push() for word in ("-c", "%s=%s" % (key, value))]


def env():
    """((variable, the credential's name in the store), ...): each host's login, then Bugzilla's."""
    return tuple((var, rule.name) for host in rules.HOSTS for rule, held in ((host.user, host.user_env), (host.token, host.token_env))
                 if rule for var in held) + BUGZILLA_ENV


def names():
    return tuple(sorted({var for var, _ in env()}))


# An agent's own process: its program is one the agents role installed. `ps`, which Linux and macOS read alike.
AGENT = re.compile(r"\s*(\d+) (\S*/cache/agents/(claude|pi)/\S*)(.*)")


def logins(inv):
    """{variable: value}: the logins git-webkit and gh read, those the controller holds."""
    store = inv.secrets()
    held = {var: store.get(name) for var, name in env()}
    return {var: value for var, value in held.items() if value}


def agents(m):
    """One line per running agent session: its process id, the agent, and its words."""
    found = [AGENT.fullmatch(line) for line in m.run(["ps", "-A", "-o", "pid=,args="]).out.splitlines()]
    return ["%s %s%s" % (f.group(1), f.group(3), f.group(4)[:100]) for f in found if f]

"""What a person's session holds and an agent's never does (DESIGN.md, Trust): the logins git-webkit and gh read, as
its process's environment, and git configured to answer each host wk holds a login for with them over HTTPS. All of
it is derived from the hosts' table (wk.creds.rules.HOSTS), and Bugzilla's login beside it. An address is reached as
it is given: HTTPS with the session's login through the helper, ssh with the key the session's own ssh agent holds.

    logins(inv)             on the controller: {variable: value}, the API's answer to POST /logins
    sign(m, sock, data, key)        a person's session: the ssh agent at `sock` signs the controller's challenge
    verified(m, key, data, sig)     the controller: whether that signature is the git hosts' key's
    env()                   each variable and the credential it holds: what a workstation's env.sh exports
    names()                 those variables: what `wk ai` unsets in an agent's session
    helpers()               git's configuration, as (key, value) pairs: what every env.sh sets
    git()                   git with that configuration for one command, asking nobody at a terminal: a clone, a fetch
    agents(m)               the agent sessions running on a server, which can read whatever a person's session holds

Nothing of them is written on a server: `wk enter` holds them in memory alone. A workstation holds them at rest, in its
env.sh, which the workstation role writes: it works with wk out of the way (DESIGN.md, Credentials)."""

import re
import urllib.parse

from wk.core.machine import KNOWN_HOSTS
from wk.creds import rules
from wk.webkit import PROJECT

BUGZILLA = urllib.parse.urlsplit(PROJECT["bugzilla"]).hostname.upper().replace(".", "_")
# What git-webkit reads Bugzilla's login from (webkitcorepy.credentials: <HOST>_USERNAME and _PASSWORD). It is no git
# host: nothing is cloned from it or pushed to it, so it is not in the hosts' table.
BUGZILLA_ENV = ((BUGZILLA + "_USERNAME", "bugzilla-user"), (BUGZILLA + "_PASSWORD", "bugzilla-password"))
# A fetch of or a push to a host over HTTPS answered with the session's token, read from its environment when git asks,
# and a refusal when there is none (an agent's session): what every server's and workstation's env.sh configures, so
# a push to an HTTPS remote and `git-webkit pr` need no key anywhere. The helper is configuration, not a secret.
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


def helpers():
    """git's configuration for every host: its helper alone. No address is rewritten: an ssh remote is pushed to over
    ssh, with the key the session's agent holds, as it is fetched."""
    return tuple(pair for host in rules.HOSTS for pair in (
        [("credential.https://%s.helper" % host.host, ""), ("credential.https://%s.helper" % host.host, helper(host))]))


def ssh_prefixes(host):
    """What a repository's ssh address on `host` starts with: both of git's forms, or with a port the one form that has one."""
    if host.ssh_port:
        return ["ssh://git@%s:%d/" % (host.host, host.ssh_port)]
    return ["git@%s:" % host.host, "ssh://git@%s/" % host.host]


# git's ssh asks nobody either: a key with no agent to hold its passphrase fails with ssh's words instead of a prompt,
# and a host's key is wk's known_hosts.py's answer (GitHub's published keys; a tailnet node's), so a machine whose
# known_hosts never saw the host clones all the same.
# GIT_SSH_COMMAND is a shell line (git hands it to sh -c), so the option with a space in it is quoted, or ssh takes `%H`
# for the host (tolken, 2026-12-08: "Could not resolve hostname %H").
GIT_SSH = "ssh -o BatchMode=yes -o 'KnownHostsCommand=%s %%H'" % KNOWN_HOSTS
# The one ssh key for the git hosts travels to a person's session as WK_SSH_KEY, a login like the tokens (the store's
# `ssh-key`, asked of the controller, never an agent's: the person, 2026-12-08). A command of the session's that git may
# run over ssh runs under an ssh agent of its own that holds it, started for the command and gone with it (`ssh-agent
# <command>`), the variable unset before the command so the key's text is in no process's environment but the
# agent's memory; with no key in the environment the command runs as it is. $0 is sh's, then the command.
KEYED = ('if [ -n "${WK_SSH_KEY-}" ]; then exec ssh-agent sh -c \'printf "%s\\n" "$WK_SSH_KEY" | ssh-add -q - 2>/dev/null; unset WK_SSH_KEY; '
         'exec "$@"\' sh "$@"; fi; exec "$@"')


def keyed(argv):
    """`argv` run under the session's ssh key where the environment carries one (KEYED), as it is where not."""
    return ["sh", "-c", KEYED, "sh"] + list(argv)


def git():
    """The start of a git line that is answered a login by the hosts' helpers alone, from the environment it is run
    with, and asks nobody at a terminal: what clones and fetches a repository that is not WebKit's. The helpers are that
    one command's configuration, and what they answer with is that one process's environment: nothing is written, and a
    process given no login is refused by name where a repository asks for one. An ssh address is reached with the
    session's key (WK_SSH_KEY, KEYED: an agent of the command's own), and asks nobody either."""
    return keyed(["env", "GIT_TERMINAL_PROMPT=0", "GIT_SSH_COMMAND=" + GIT_SSH, "git"]
                 + [word for key, value in helpers() for word in ("-c", "%s=%s" % (key, value))])


SSH_KEY_ENV = (("WK_SSH_KEY", "ssh-key"),)


def env():
    """((variable, the credential's name in the store), ...): each host's login, then Bugzilla's, then the ssh key."""
    return tuple((var, rule.name) for host in rules.HOSTS for rule, held in ((host.user, host.user_env), (host.token, host.token_env))
                 if rule for var in held) + BUGZILLA_ENV + SSH_KEY_ENV


def names():
    return tuple(sorted({var for var, _ in env()}))


# An agent's own process: its program is one the agents role installed. `ps`, which Linux and macOS read alike.
AGENT = re.compile(r"\s*(\d+) (\S*/cache/agents/(claude|pi)/\S*)(.*)")


def logins(inv):
    """{variable: value}: the logins git-webkit and gh read, those the controller holds."""
    store = inv.secrets()
    held = {var: store.get(name) for var, name in env()}
    return {var: value for var, value in held.items() if value}


# Who asks for the logins is proven by the person's ssh agent (the person, 2026-12-21: an agent and its subprocesses are
# never one ordinary command from a login): the git hosts' key is in the agent of a person's shell on the workstation
# and the controller, and nowhere else; wk's line forwards that agent to a server for a command that asks (decl's
# `logins`), and an agent's session is started without one (wk.agent.session.unset). The agent signs the controller's
# one-time challenge with that key (OpenSSH's own `-Y sign`, the public half naming which key: the private one is the
# agent's alone), and the controller verifies it against the same public half. `$1` is the agent's socket, `$2` the
# challenge, `$3` the public key's line.
SIGN = ('SSH_AUTH_SOCK=$1 && export SSH_AUTH_SOCK && f=$(mktemp) && printf "%s\\n" "$3" > "$f" '
        '&& printf %s "$2" | ssh-keygen -Y sign -f "$f" -n wk-logins 2>/dev/null; r=$?; rm -f "$f"; exit $r')
# `$1` the public key's line, `$2` the signature; the challenge on stdin.
VERIFY = ('d=$(mktemp -d) && printf "wk %s\\n" "$1" > "$d/signers" && printf "%s\\n" "$2" > "$d/sig" '
          '&& ssh-keygen -Y verify -f "$d/signers" -I wk -n wk-logins -s "$d/sig" >/dev/null 2>&1; r=$?; rm -rf "$d"; exit $r')


def sign(m, sock, data, key):
    """The Result of the ssh agent at `sock` signing `data` with `key` (a public key's line): its out the signature."""
    return m.run(["sh", "-c", SIGN, "sh", sock, data, key])


def verified(m, key, data, signature):
    """Whether `signature` is `key`'s over `data`."""
    return m.run(["sh", "-c", VERIFY, "sh", key, signature], input=data).ok


def agents(m):
    """One line per running agent session: its process id, the agent, and its words."""
    found = [AGENT.fullmatch(line) for line in m.run(["ps", "-A", "-o", "pid=,args="]).out.splitlines()]
    return ["%s %s%s" % (f.group(1), f.group(3), f.group(4)[:100]) for f in found if f]

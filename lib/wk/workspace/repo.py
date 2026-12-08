"""The repository a workspace is a checkout of: how a person names one, and how it is reached.

One rule: a repository's address is used as the person gave it, for the clone, every fetch and every push alike. An
ssh address (`git@<host>:<path>`, `ssh://git@<host>/<path>`, or for a host whose ssh is on a port of its own
`ssh://git@<host>:<port>/<path>` and no other) goes over ssh with a key of the person's: the ssh agent wk's line
forwards from the workstation the command is typed on, or the server's own, and nothing of it rests on a server. An
`https://` address goes over HTTPS with the login the store holds for its host, which a person's command is given for
that one git process. Both must be on a host wk holds a login for (wk.creds.rules.HOSTS): any other host is refused.
There is no rewriting of one into the other: what the token cannot read is named by its ssh address."""

import re
import urllib.parse

from wk.core.act import die
from wk.creds import human, rules

# git's scp-like form, with its user: `host:path` alone could be a path on this machine.
SCP = re.compile(r"[A-Za-z0-9._-]+@([A-Za-z0-9.-]+):(?!/)(\S+)")
FORMS = "git@<host>:<owner>/<name>.git, ssh://git@<host>/<owner>/<name>.git or https://<host>/<owner>/<name>.git"


def origin(typed):
    """The address a person typed, as the checkout's origin; a word that names no repository on a host wk knows is refused."""
    scp, port = SCP.fullmatch(typed), None
    if scp:
        name, path = scp.groups()
    else:
        url = urllib.parse.urlsplit(typed)
        name, path = url.hostname, url.path.lstrip("/")
        try:
            port = url.port
        except ValueError:      # `ssh://git@host:owner/name`, the two forms mixed
            name = None
        if url.scheme not in ("ssh", "https") or not name or not path:
            die("%s does not name a repository: its address does, %s" % (typed, FORMS))
    host = hosted("https://%s/" % name.lower())
    if not host:
        die("%s is on %s, and wk holds a login for %s alone: a repository on another host cannot be a workspace"
            % (typed, name.lower(), " and ".join(known.name for known in rules.HOSTS)))
    # An ssh address is the one git itself would take, port and all; HTTPS has its own port.
    if over_ssh(typed) and port != host.ssh_port:
        die("%s is not the ssh address of a repository on %s, whose ssh is on %s: %s%s"
            % (typed, host.name, "port %d" % host.ssh_port if host.ssh_port else "ssh's own port", human.ssh_prefixes(host)[0], path))
    return typed


def over_ssh(address):
    """Whether `address` goes over ssh, with a key of the person's, and not over HTTPS with the store's login."""
    return not (address or "").lower().startswith("https://")


def hosted(address):
    """The Host `address` (HTTPS or ssh) is on, or None: whose login an HTTPS clone, fetch or push goes with."""
    address = (address or "").lower()
    return next((host for host in rules.HOSTS
                 if any(address.startswith(prefix) for prefix in ["https://%s/" % host.host] + human.ssh_prefixes(host))), None)


def ssh_address(address):
    """The ssh address of the repository at `address`, HTTPS or ssh: what to type for a key of the person's to reach it."""
    host = hosted(address)
    scp = SCP.fullmatch(address)
    path = scp.group(2) if scp else urllib.parse.urlsplit(address).path.lstrip("/")
    return human.ssh_prefixes(host)[0] + path


def remote(config, name):
    """The url of the remote `name` in a .git/config's text, or None."""
    found = re.search(r'^\[remote "%s"\]\n((?:[ \t].*\n?)*)' % re.escape(name), config or "", re.M)
    url = found and re.search(r"^[ \t]*url[ \t]*=[ \t]*(\S+)", found.group(1), re.M)
    return url.group(1) if url else None

"""The repository a workspace is a checkout of: how a person names one, and the address a server fetches it from.

A person names a repository by its ssh address on a host wk holds a login for (wk.creds.rules.HOSTS): any other host is
refused, since a person's session could push nothing there. The address is `git@<host>:<path>` or
`ssh://git@<host>/<path>`, or for a host whose ssh is on a port of its own `ssh://git@<host>:<port>/<path>` and no
other. A server holds no ssh key and is forwarded none (DESIGN.md, Trust), so the checkout's origin is the same host
and path over HTTPS, where a clone, a fetch and a push go with the login a person's session holds. An `https://`
address typed is refused with the ssh one to type: there is one way to name a repository."""

import re
import urllib.parse

from wk.core.act import die
from wk.creds import human, rules

# git's scp-like form, with its user: `host:path` alone could be a path on this machine.
SCP = re.compile(r"[A-Za-z0-9._-]+@([A-Za-z0-9.-]+):(?!/)(\S+)")
FORMS = "git@<host>:<owner>/<name>.git or ssh://git@<host>/<owner>/<name>.git"


def origin(typed):
    """The HTTPS address of the repository a person typed by its ssh address; any other word is refused."""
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
        if url.scheme not in ("ssh", "http", "https") or not name or not path:
            die("%s does not name a repository: its ssh address does, %s" % (typed, FORMS))
    host = hosted("https://%s/" % name.lower())
    if not host:
        die("%s is on %s, and wk holds a login for %s alone: a repository on another host cannot be a workspace"
            % (typed, name.lower(), " and ".join(known.name for known in rules.HOSTS)))
    if not scp and url.scheme != "ssh":
        die("%s is an HTTPS address, and a repository is named by its ssh one: %s%s" % (typed, human.ssh_prefixes(host)[0], path))
    # The address is ssh's, port and all, so that it is the one git itself would take; HTTPS has its own port.
    if port != host.ssh_port:
        die("%s is not the ssh address of a repository on %s, whose ssh is on %s: %s%s"
            % (typed, host.name, "port %d" % host.ssh_port if host.ssh_port else "ssh's own port", human.ssh_prefixes(host)[0], path))
    return "https://%s/%s" % (host.host, path)


def hosted(address):
    """The Host an HTTPS address is on, or None: whose login a clone of it, a fetch or a push goes with."""
    return next((host for host in rules.HOSTS if (address or "").lower().startswith("https://%s/" % host.host)), None)


def remote(config, name):
    """The url of the remote `name` in a .git/config's text, or None."""
    found = re.search(r'^\[remote "%s"\]\n((?:[ \t].*\n?)*)' % re.escape(name), config or "", re.M)
    url = found and re.search(r"^[ \t]*url[ \t]*=[ \t]*(\S+)", found.group(1), re.M)
    return url.group(1) if url else None

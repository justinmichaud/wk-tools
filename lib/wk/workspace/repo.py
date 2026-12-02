"""The repository a workspace is a checkout of: how a person names one, and the address a server fetches it from.

A person names a repository by its ssh address, `git@<host>:<owner>/<name>.git` or `ssh://git@<host>/<owner>/<name>.git`,
on a host wk holds a login for (wk.creds.rules.HOSTS: GitHub alone today): any other host is refused, since a person's
session could push nothing there. A server holds no ssh key and is forwarded none (DESIGN.md, Trust), so the
checkout's origin is the same host and path over HTTPS, fetched with no login: a public repository alone can be
cloned. A push from a person's shell goes there with the session's token, as every push does. An `https://` address
typed is refused with the ssh one to type: there is one way to name a repository."""

import re
import urllib.parse

from wk.core.act import die
from wk.creds import rules

# git's scp-like form, with its user: `host:path` alone could be a path on this machine.
SCP = re.compile(r"[A-Za-z0-9._-]+@([A-Za-z0-9.-]+):(?!/)(\S+)")
FORMS = "git@<host>:<owner>/<name>.git or ssh://git@<host>/<owner>/<name>.git"


def origin(typed):
    """The HTTPS address of the repository a person typed by its ssh address; any other word is refused."""
    scp = SCP.fullmatch(typed)
    if scp:
        host, path = scp.groups()
    else:
        url = urllib.parse.urlsplit(typed)
        host, path = url.hostname, url.path.lstrip("/")
        if url.scheme not in ("ssh", "http", "https") or not host or not path:
            die("%s does not name a repository: its ssh address does, %s" % (typed, FORMS))
    host = host.lower()
    if host not in [known.host for known in rules.HOSTS]:
        die("%s is on %s, and wk holds a login for %s alone: a repository on another host cannot be a workspace"
            % (typed, host, " and ".join(known.name for known in rules.HOSTS)))
    if not scp:
        if url.scheme != "ssh":
            die("%s is an HTTPS address, and a repository is named by its ssh one: git@%s:%s" % (typed, host, path))
        try:
            port = url.port
        except ValueError:
            port = typed
        if port:
            die("%s names a port, and the checkout is fetched over HTTPS from the same host and path, where ssh's port "
                "says nothing: name it without one, %s" % (typed, FORMS))
    return "https://%s/%s" % (host, path)


def remote(config, name):
    """The url of the remote `name` in a .git/config's text, or None."""
    found = re.search(r'^\[remote "%s"\]\n((?:[ \t].*\n?)*)' % re.escape(name), config or "", re.M)
    url = found and re.search(r"^[ \t]*url[ \t]*=[ \t]*(\S+)", found.group(1), re.M)
    return url.group(1) if url else None

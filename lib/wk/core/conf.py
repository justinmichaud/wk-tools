"""machines/<name>.conf: one machine, as `key=value` lines of one literal word each.

    kind=linux            workstation | controller | linux | mac | remote      (required)
    user=me               the login ssh uses there, when it is not this one's      (optional)
    gateway=host:port     a shared machine off the tailnet, reached by ssh through this gateway  (optional)

On the controller, `seed=<server>` names the fleet's seed: the server whose mirror a workstation's checkout is copied
from. The file is named for the machine's tailnet name, which is also its hostname. Any other lowercase key is a literal
a lane reads with `conf.get("key")`.

A remote machine is one somebody else runs: wk only names it, in a workstation's ssh config, and never provisions,
installs, checks or runs a command on it. Its file is named for the `Host` a person types, and its keys are ssh's:

    kind=remote
    user=me               ssh's User      (required)
    host=name             ssh's HostName, when it is not the file's name      (optional)
    gateway=host          ssh's ProxyJump      (optional)"""

import dataclasses
import os
import re

from wk.core.errors import Refused

KINDS = ("workstation", "controller", "linux", "mac", "remote")
THE = {"workstation": "a workstation", "controller": "the controller", "linux": "a Linux server", "mac": "a Mac server",
       "remote": "a remote machine"}
DRIVERS = {"linux": "container", "mac": "plain"}
NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
LINE = re.compile(r"([a-z][a-z0-9_]*)=(.*)")
WORD = re.compile(r"[A-Za-z0-9_.,:/@+=-]+")


class ConfError(Refused):
    pass


@dataclasses.dataclass(frozen=True)
class Conf:
    name: str
    kind: str
    values: dict = dataclasses.field(default_factory=dict)

    def get(self, key, default=None):
        return self.values.get(key, default)

    @property
    def holds_workspaces(self):
        return self.kind in DRIVERS

    @property
    def gateway(self):
        """The ssh gateway a shared machine off the tailnet is reached through, or None: one on the tailnet, or no
        server (a remote machine's gateway= is a literal of its own)."""
        return self.values.get("gateway") if self.holds_workspaces else None

    @property
    def driver(self):
        return DRIVERS[self.kind]


def parse(name, text, path="<conf>"):
    values = {}
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        at = "%s:%d:" % (path, n)
        m = LINE.fullmatch(line)
        if not m:
            raise ConfError("%s not a key=value line with a lowercase key: %s" % (at, line))
        key, value = m.groups()
        if key in values:
            raise ConfError("%s %s is set twice: delete one line" % (at, key))
        if not WORD.fullmatch(value):
            raise ConfError("%s %s is not one literal word: no spaces, quotes, $ or backticks (a default belongs in code)" % (at, key))
        values[key] = value
    kind = values.pop("kind", None)
    if kind not in KINDS:
        raise ConfError("%s: kind=%s is not a kind: set kind= to one of %s" % (path, kind, ", ".join(KINDS)))
    if kind == "remote" and "user" not in values:
        raise ConfError("%s: kind=remote needs user=, the login ssh uses there" % path)
    return Conf(name, kind, values)


def load(directory):
    """Every machine in `directory`, by name."""
    if not os.path.isdir(directory):
        raise ConfError("no machines directory at %s: create it with one <name>.conf per machine" % directory)
    confs = {}
    for entry in sorted(os.listdir(directory)):
        name, ext = os.path.splitext(entry)
        if ext != ".conf":
            continue
        path = os.path.join(directory, entry)
        if not NAME.fullmatch(name):
            raise ConfError("%s: a machine is named for its tailnet name: lowercase letters, digits and hyphens" % path)
        with open(path) as f:
            confs[name] = parse(name, f.read(), path)
    some = [c.name for c in confs.values() if c.kind == "controller"]
    if len(some) > 1:
        raise ConfError("%s: %s say kind=controller and only one machine may" % (directory, " and ".join(some)))
    return confs

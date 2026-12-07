"""machines/<name>.conf: one machine, as `key=value` lines of one literal word each.

    kind=linux            workstation | controller | linux | mac | remote | board      (required)
    user=me               the login ssh uses there, when it is not this one's      (optional)
    gateway=host:port     a shared machine off the tailnet, reached by ssh through this gateway  (optional)

On the controller, `seed=<server>` names the fleet's seed: the server whose mirror a workstation's checkout is copied
from. The file is named for the machine's tailnet name, which is also its hostname. Any other lowercase key is a literal
a lane reads with `conf.get("key")`.

A remote machine is one somebody else runs: wk only names it, in a workstation's ssh config, and never provisions,
installs, checks or runs a command on it. Its file is named for the `Host` a person types, and its keys are ssh's:

    kind=remote
    user=me               ssh's User      (required)
    lan=yes               a bench board's rescue on the same Wi-Fi as its builder: reached as <host>.local by password, its host key
                          never saved (lib/wk/core/machine.py, LAN)      (optional)
    host=rpi4-rescue      the name or address ssh reaches it by, verbatim (an old rescue announces no .local: its tailnet
                          name, which the builder resolves, or its LAN address); <name>.local without it      (optional, with lan=yes)
    password=1            its login's password (empty for a Yocto debug image's root)      (optional, with lan=yes)
    sudo=yes              its login is not root but becomes it with that password: every command runs under sudo      (optional, with lan=yes)
    host=name             ssh's HostName, when it is not the file's name      (optional)
    gateway=host          ssh's ProxyJump      (optional)

A board is a bench board (a Raspberry Pi, PLAN.md K21b): it holds no workspace, has no driver and runs no wk; its image
is its whole setup, built on its builder by `wk build <ws> <image>` and installed from its rescue by `wk board flash`. It
is on the same Wi-Fi as its builder and on no tailnet: reached as root at <name>.local by password (empty: upstream's
image is a debug image), its host key never saved. Its keys:

    kind=board
    builder=moose         the Linux server its images and builds are made on, and whose tasks reach it      (required)
                          `builder=moose,buildbox4`: a second builder, where `wk build --on <board>` typed with the
                          workspace there builds (PLAN.md K21b-9); everything else is the first's
    image=image-rpi5-64   the image preset it runs      (required)
    arch=arm64            arm64 | armhf: its userland's      (optional)
    medium=/dev/sda       the bench medium's device, as its rescue sees it: written whole by the first install, or from its
                          third partition on where the rescue runs on it (the Pi 3's one card)      (optional until then)
    rescue=rpi4-rescue    a remote conf's name: the system the board runs before its first install, the writer      (optional)
    user=root             the login ssh uses there: root unless it says otherwise (upstream's images have no other)"""

import dataclasses
import os
import re

from wk import webkit
from wk.core.errors import Refused

KINDS = ("workstation", "controller", "linux", "mac", "remote", "board")
THE = {"workstation": "a workstation", "controller": "the controller", "linux": "a Linux server", "mac": "a Mac server",
       "remote": "a remote machine", "board": "a bench board"}
BOARD = (("builder", "the Linux server its images and builds are made on"), ("image", "the image preset it runs"))
ARCHS = ("arm64", "armhf")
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
    def builders(self):
        """A board's builders, the first its default (`builder=moose,buildbox4`)."""
        return self.values["builder"].split(",") if self.kind == "board" else []

    @property
    def builder(self):
        """A board's first builder: where its images, tasks and benches are, and where a command for it is typed."""
        return self.builders[0] if self.builders else None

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
    if kind == "board":
        for key, what in BOARD:
            if key not in values:
                raise ConfError("%s: kind=board needs %s=, %s" % (path, key, what))
        if values.get("arch", ARCHS[0]) not in ARCHS:
            raise ConfError("%s: arch=%s is not a board's: set arch= to one of %s" % (path, values["arch"], ", ".join(ARCHS)))
        values.setdefault("user", "root")
    return Conf(name, kind, values)


def imaged(conf):
    """Why a board is neither set up nor installed by wk: its image is its whole setup."""
    return ("%s is a bench board, set up by its image alone: `wk build <ws> %s` on %s builds the image, and a person flashes it "
            "onto the board's medium (`wk build --help` says how)" % (conf.name, conf.get("image"), conf.builder))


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
    images = [p.name for p in webkit.PRESETS if p.system == webkit.YOCTO]
    for board in [c for c in confs.values() if c.kind == "board"]:
        if board.get("image") not in images:
            raise ConfError("%s/%s.conf: image=%s is not an image preset: set image= to one of %s"
                            % (directory, board.name, board.get("image"), ", ".join(images)))
        for name in board.builders:
            builder = confs.get(name)
            if builder is None or builder.kind != "linux":
                raise ConfError("%s/%s.conf: builder=%s is not a Linux server: set builder= to one of %s"
                                % (directory, board.name, name, ", ".join(c.name for c in confs.values() if c.kind == "linux") or "none"))
    return confs

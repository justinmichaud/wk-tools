"""What the workspace lane's tests share: a server whose mirror is made and fetched, and git scripted to leave files."""

import shlex

from tests.world import clean
from wk.core.fleet import Fleet
from wk.core.inv import Inv
from wk.core.machine import Result
from wk.creds import human
from wk.workspace import mirror

HOME = "/home/u/wk"
MIRROR = HOME + "/git/WebKit.git"
UPSTREAM = "https://github.com/WebKit/WebKit.git"
B = "webkitglib/2.52"       # the release branch the mirror holds beside main (the person, 2026-12-16: "fetch other branches")
SRC = HOME + "/ws/x/src"
CLONE = "[lin] git clone --no-tags -c fetch.writeCommitGraph=false -c gc.writeCommitGraph=false -c checkout.workers=0 -c 'remote.origin.fetch=+refs/remotes/*:refs/remotes/*' %s %s" % (MIRROR, SRC)
FETCH = ["[lin] git -C %s fetch --multiple --prune --jobs=4 origin wpe fork forkwpe" % MIRROR,
         "[lin] git -C %s symbolic-ref HEAD refs/heads/main" % MIRROR]
LOCK = "[lin] lock %s/ws/x/.making" % HOME
MAKE = [CLONE,
        "[lin] git -C %s remote set-url origin %s" % (SRC, UPSTREAM),
        "[lin] git -C %s config --replace-all remote.origin.fetch +refs/heads/main:refs/remotes/origin/main" % SRC,
        "[lin] git -C %s config --add remote.origin.fetch +refs/heads/%s:refs/remotes/origin/%s" % (SRC, B, B),
        ] + ["[lin] git -C %s %s" % (SRC, words) for name, url in mirror.REMOTES
             for words in ("remote add %s %s" % (name, url), "config remote.%s.tagOpt --no-tags" % name)] + [
        "[lin] mkdir -p %s/ws/x/build" % HOME,
        "[lin] driver create x",
        "[lin] write %s/ws/x/.ready" % HOME]
JSPI, JSPI_HTTPS = "git@github.com:justinmichaud/jspi-tests.git", "https://github.com/justinmichaud/jspi-tests.git"
# git as a clone or a fetch of a repository that is not WebKit's types it: the hosts' helpers, for that one command.
GIT = shlex.join(human.git())
ASK = "[vault] POST /logins"
OTHER = ["[lin] %s clone %s %s" % (GIT, JSPI, SRC)] + MAKE[-3:]      # the address as typed: one rule (2026-12-08)
RESERVE, RELEASE = "[vault] PUT /ws/x", "[vault] DELETE /ws/x"
WIPE = ["[lin] remove %s/ws/x/.ready" % HOME, "[lin] driver destroy x", "[lin] remove %s/ws/x" % HOME]
FETCHED = "[lin] git -C %s rev-parse --verify --quiet refs/heads/main" % MIRROR


def git(machine, fetched=True):
    """Script git on a fake server: `init --bare` and `clone` leave the file wk looks for, and the mirror has main once fetched."""
    have = {"main": fetched}

    def init(call):
        machine.files[call.argv[-1] + "/HEAD"] = "ref: refs/heads/main\n"

    def clone(call):
        machine.files[call.argv[-1] + "/.git/HEAD"] = "ref: refs/heads/main\n"
        clean(machine, call.argv[-1])
    machine.on(("git", "init"), init)
    machine.on(("git", "clone"), clone)
    machine.on(tuple(human.git()) + ("clone",), clone)
    machine.on(("git", "-C", MIRROR, "rev-parse"), lambda call: Result(0 if have["main"] else 1))
    machine.on(("git", "-C", MIRROR, "fetch"), lambda call: have.update(main=True))


def server(w, name="lin"):
    """`name` as setup leaves it: the mirror made, configured and fetched."""
    machine = w.machines[name]
    git(machine)
    machine.files[MIRROR + "/HEAD"] = "ref: refs/heads/main\n"
    machine.files[MIRROR + "/config"] = mirror.CONFIG
    return machine


def inv(w, here="desk", env=None):
    return Inv("/", env or {}, Fleet(lambda: w.confs, here, w.machines.get, w.machines[here]), w.clock, None, {}, w.seams)

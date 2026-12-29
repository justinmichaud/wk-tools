"""Open a shell in a workspace, or run one command there.

`wk enter <ws>` is a login shell in the checkout, the person's: it asks the controller for their GitHub and Bugzilla
logins and the store's ssh key, proving the person with the ssh agent wk's line forwards from where they typed it
(a signed one-time challenge: a session with no agent of theirs is given none), and holds them in its memory alone, nothing written (the logins its environment, the
key an ssh agent of its own, gone with the shell), so `git push` (to an HTTPS remote with the token; to an ssh one
with the key), `git-webkit` and `gh` work in it. An agent session running on this server could read that environment, which is said.
A shell in an agent's session (WK_AGENT) is given none. The first person's shell in a checkout of WebKit runs
`git-webkit setup --defaults --merge` there, once (merging, not rebasing); a workspace of another repository has no such setup, and its shell is
the same one, with the same logins, in which that repository's own scripts run. `wk enter <ws> -- <command>` has that
shell run the command and returns its exit code; it gets a terminal when wk has one. The interactive shell's own exit
is 0 once it opened, whatever its last command's. A container that is not running
is started first."""

from wk import webkit
from wk.api import client
from wk.core.act import die, info, warn
from wk.core.decl import SERVERS, Command
from wk.core.errors import NEEDS_PERSON
from wk.core.seams import READY
from wk.creds import human
from wk.workspace import lifecycle, repo

COMMAND = Command(on=SERVERS, takes=("ws",), tail=True, runs=True, logins=True)


def set_up(inv, ws, driver, logins=None):
    """git-webkit's setup of a checkout of WebKit, run once in a person's shell, which holds the GitHub login it verifies
    the fork with. One that fails is said, and the shell opens all the same. Another repository's checkout has none."""
    m = inv.here
    config = m.read(ws.path + "/src/.git/config")
    if inv.env.get("WK_AGENT") or not webkit.owns(repo.remote(config, "origin")) or webkit.set_up(config):
        return
    info("setting up git-webkit in %s, once: `git-webkit setup --defaults --merge`" % ws.name)
    r = m.act(driver.enter_argv(ws, webkit.SETUP_ARGV, False, inherit=logins or {}), stream=True, env=logins or None)
    if not r.ok:
        warn("git-webkit setup exited %d, so git-webkit may ask for what it lacks: `Tools/Scripts/git-webkit setup` in the "
             "checkout runs it again" % r.rc)


def main(args, inv):
    ws = lifecycle.need(inv, args.ws)
    driver, tty = inv.driver(ws.driver, inv.here), inv.terminal()
    if not tty and not args.tail:
        die("a shell needs a terminal and there is none: name a command, `wk enter %s -- <command>`" % ws.name, NEEDS_PERSON)
    running = human.agents(inv.here)
    if running:
        warn("an agent session runs on %s and can read this shell's credentials:\n    %s"
             % (inv.fleet.hostname, "\n    ".join(running)))
    # The logins are this session's environment alone: wk enter runs on the server itself, so env= is its own process's
    # environment, and wkdev-enter takes them by name, never on a command line.
    if inv.env.get("WK_AGENT"):
        info("this shell is in %s's session (WK_AGENT), so it is given no credentials" % inv.env["WK_AGENT"])
        logins = {}
    else:
        logins = client.logins(inv) or {}
    if ws.state != READY:
        driver.create(ws)
    set_up(inv, ws, driver, logins)
    r = inv.here.act(driver.enter_argv(ws, args.tail, tty, inherit=logins), stream=True, tty=tty, env=logins or None)
    # A command's exit code is returned as it is. A person's shell returns 0 once it opened: its last command's status
    # is its own business, and the rc, which runs `wk enter` for Zed's terminal, reads a non-zero as a shell that could
    # not open and keeps the person in the server's own shell (2026-12-29: `exit` after a command that failed).
    return r.rc if args.tail else 0

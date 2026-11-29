"""Run one command on the workstation with the person's logins, held by its process alone.

`wk logins -- git-webkit pr` asks the controller for the GitHub and Bugzilla logins (POST /logins) and runs the
command with them in its environment, and with git configured to push to GitHub over HTTPS with that token, so
`git push`, `git-webkit pr` and `gh` work in a checkout here. Nothing is written: when the command ends the logins are
gone from this machine (DESIGN.md, Trust)."""

from wk.api import client
from wk.core.act import die
from wk.core.decl import WORKSTATION, Command
from wk.core.errors import NEEDS_PERSON

COMMAND = Command(on=WORKSTATION, tail=True)


def main(args, inv):
    if not args.tail:
        die("name the command to give the logins: `wk logins -- git-webkit pr`")
    env = client.logins(inv, "the command")
    if env is None:
        die("so `%s` is not run: `wk logins` again asks once more" % " ".join(args.tail), NEEDS_PERSON)
    tty = inv.stdin.isatty()
    # This process's own environment: a Local machine's env= is never argv.
    return inv.here.act(list(args.tail), stream=True, tty=tty, env=env or None).rc

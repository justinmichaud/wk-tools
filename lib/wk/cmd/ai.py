"""Start an agent, claude or pi, in a workspace.

`wk ai claude <ws>` starts Claude Code in the checkout with Remote Control on, named after the workspace;
`wk ai pi <ws>` starts pi. The words after `--` go to the agent: `wk ai claude <ws> -- -r` resumes a session, and
`wk ai claude <ws> -- -p <prompt>` answers one prompt, which needs no terminal.

The agent runs as the login, in the workspace, as `wk enter` runs a command: inside the container on Linux. Claude Code
reaches claude.ai through the injector. Its session is marked WK_AGENT and every GitHub and Bugzilla login variable is
unset in it, even when it is typed in a person's shell, so the agent can neither push nor change anything on GitHub:
no server holds a person's credentials at rest, and a person's shell is given them in memory alone.

When the injector's path is broken, `wk ai claude <ws> --own-login --force` is the way through: Claude logs in on this
server itself (/login in the session) and reaches claude.ai directly, still marked WK_AGENT with no login variable.
Its claude.ai login then rests on the server, which holds none otherwise, so --own-login is a barrier; the command
says so again at exit, with how to remove the login, and `wk doctor` names it until `wk machine setup <server> --stage
credentials` removes it."""

from wk.agent import session
from wk.core.decl import SERVERS, Command, Opt

COMMAND = Command(on=SERVERS, takes=("agent", "ws"), tail=True,
                  opts=(Opt("--own-login", "Claude logs in on this server itself, not through the injector (a barrier: --force)"),))


def main(args, inv):
    return session.start(inv, args.agent, args.ws, args.tail, own=args.own_login)

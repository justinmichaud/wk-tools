"""Start an agent, claude or pi, in a workspace.

`wk ai claude <ws>` starts Claude Code in the checkout with Remote Control on, named after the workspace;
`wk ai pi <ws>` starts pi. Inside the workspace (a container's session, Zed's terminal there, `wk enter`'s shell) the
name may be left out: `wk ai claude`. The words after `--` go to the agent: `wk ai claude <ws> -- -r` resumes a session, and
`wk ai claude <ws> -- -p <prompt>` answers one prompt, which needs no terminal.

The agent runs as the login, in the workspace, as `wk enter` runs a command: inside the container on Linux. Claude Code
reaches claude.ai through the injector. Its session is marked WK_AGENT and every GitHub and Bugzilla login variable is
unset in it, even when it is typed in a person's shell, so the agent can neither push nor change anything on GitHub:
no server holds a person's credentials at rest, and a person's shell is given them in memory alone."""

from wk.agent import session
from wk.core.decl import SERVERS, Command

COMMAND = Command(on=SERVERS, takes=("agent", "ws"), tail=True, runs=True)


def main(args, inv):
    return session.start(inv, args.agent, args.ws, args.tail)

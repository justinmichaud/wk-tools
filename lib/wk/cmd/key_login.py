"""Log in to Claude again for the injector: the every-few-weeks routine, one command typed on the controller.

Claude Code's own `auth login` runs here, on the controller, in a scratch directory of its own (mode 0700): open the
URL it prints, sign in with the account kept for this purpose, and paste the code back. The login it writes is checked
and stored as `wk key set claude-login` stores one, given to the injector at once (ansible/login.yml: the controller
role's delivery alone, no whole setup), and proven by one request through the injector. The scratch directory is
removed whatever happens, so the store's is the one copy at rest, and the login never touches a server.

Claude Code is the agents role's pinned one, which `wk machine setup <controller> --stage controller` installs here;
only its login runs here, never an agent. `wk doctor` says when the login's refresh token ends, and turns missing a few
days before: that is when to type this again."""

from wk.agent import session
from wk.core import act
from wk.core.act import die, info, must
from wk.core.decl import CONTROLLER, Command
from wk.core.errors import FAILED, NEEDS_PERSON, Refused
from wk.core.vars import VARS
from wk.creds import agent, hooks, rules
from wk.provision import ansible

COMMAND = Command(on=CONTROLLER)
# Under the controller's wk home: a run killed outright leaves it, and the next removes it first.
SCRATCH = "key-login"
# Whatever would point Claude elsewhere than claude.ai, or log it in otherwise.
UNSET = agent.INJECTOR_VARS + ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN")


def login_argv(claude, scratch):
    """Claude Code's login, its configuration and its login file in `scratch` alone."""
    return (["env"] + [w for var in UNSET for w in ("-u", var)]
            + ["CLAUDE_CONFIG_DIR=" + scratch, "CLAUDE_SECURESTORAGE_CONFIG_DIR=" + scratch, "DISABLE_AUTOUPDATER=1",
               claude, "auth", "login", "--claudeai"])


def made(inv, m, claude, scratch):
    """The login Claude Code writes in `scratch`, which this removes whatever happens; None under --dry-run."""
    here = inv.fleet.here.name
    try:
        m.remove(scratch)
        must(m, ["mkdir", "-m", "700", scratch], "remove %s by hand, then `wk key login` again" % scratch)
        info("Claude Code logs in: open the URL it prints, sign in with the account kept for the injector, and paste the code back")
        r = m.act(login_argv(claude, scratch), stream=True, tty=True)
        if act.flags.dry_run:
            return None
        if not r.ok:
            die("Claude Code's login ended with exit %d, and nothing is stored\n    `wk key login` again, typed on %s" % (r.rc, here))
        text = m.read(scratch + "/.credentials.json")
        if text is None:
            die("Claude Code's login wrote no %s/.credentials.json, and nothing is stored\n    `wk key login` again, typed on %s; "
                "should it say it logged in, its version (%s) keeps its login elsewhere" % (scratch, here, VARS["wk_claude_version"]))
        return text.strip()
    finally:
        m.remove(scratch)


def main(args, inv):
    m, here = inv.here, inv.fleet.here.name
    if not inv.stdin.isatty():
        die("Claude Code's login prints a URL and asks for the code it leads to, and there is no terminal\n"
            "    type `wk key login` on %s, in a terminal" % here, NEEDS_PERSON)
    claude = session.claude_bin(inv.wk_home)
    if not m.exists(claude):
        die("Claude Code %s, which makes the login, is not installed on %s: there is no %s\n    wk machine setup %s --stage controller"
            % (VARS["wk_claude_version"], here, claude, here))
    value = made(inv, m, claude, "%s/%s" % (inv.wk_home, SCRATCH))
    if value is None:
        act.act(here, "store the login as claude-login, give it to the injector (ansible/login.yml), and ask Anthropic through the injector",
                lambda: None)
        return 0
    info(rules.keep(inv, rules.find("claude-login"), value))
    try:
        ansible.play(inv, here, None, book="login.yml")
    except Refused as e:
        die("claude-login is stored, and its delivery to the injector failed: `wk machine setup %s --stage controller` delivers "
            "it again\n%s" % (here, e))
    verdict, detail = hooks.proven(inv, m)
    if verdict == rules.OK:
        print("claude-login: ok, %s" % detail)
        return 0
    die("claude-login is stored and given to the injector, but %s\n    `wk doctor` says what the injector holds; "
        "journalctl --user -u wk-injector says what it did" % detail, NEEDS_PERSON if verdict == rules.UNKNOWN else FAILED)

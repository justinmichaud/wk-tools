"""`wk ai`: one agent session in a workspace, started as `wk enter` starts a command: the login's own shell, in the
checkout, inside the container on Linux, marked WK_AGENT and with every login variable unset, so an agent started from
a person's shell inherits none: an agent holds no credential (DESIGN.md, Trust). No server holds one at rest, so there
is nothing to take away first. The agents themselves are the playbook's agents role's to install, under
<wk_home>/cache/agents.

Claude reaches claude.ai through the injector. `--own-login` is the way through when that path is broken: Claude logs
in on the server itself, which leaves a login at rest there, so it is a barrier that --force crosses, said again at
exit with how to remove the login."""

import json
import re

from wk import creds
from wk.api import client
from wk.core.act import barrier, die, info, warn
from wk.core.errors import NEEDS_PERSON
from wk.core.vars import VARS
from wk.creds import agent as creds_agent, hooks as creds_hooks, human
from wk.workspace import lifecycle

# On a server of the owner's an agent asks permission for nothing (DESIGN.md, Trust).
MODE = ["--dangerously-skip-permissions"]
# How long the injector is given to answer through a shared machine's tunnel before the session is refused.
TUNNEL_TIMEOUT = 10


def claude_bin(home):
    return "%s/cache/agents/claude/%s/.local/share/claude/versions/%s" % (home, VARS["wk_claude_version"], VARS["wk_claude_version"])


def pi_bin(home):
    return home + "/cache/agents/pi/node_modules/.bin/pi"


def claude(inv, ws, home):
    """(the start line, what the session's environment adds)."""
    return [claude_bin(home)] + MODE + ["--remote-control", ws.name], dict(creds.agent_env(inv), DISABLE_AUTOUPDATER="1")


def pi(inv, ws, home):
    return [pi_bin(home)], {}


START = {"claude": claude, "pi": pi}
# What the playbook installs an agent from; it installs none of it.
NEEDS = {"claude": "", "pi": "install node >= %s and npm on %%s, then: " % VARS["wk_node"]}


def own_login(inv, ws, home):
    """`claude`'s start line, with Claude's own login kept in OWN_LOGIN_DIR instead of the injector's placeholder."""
    argv, _ = claude(inv, ws, home)
    return argv, {"CLAUDE_SECURESTORAGE_CONFIG_DIR": creds_agent.own_login(home), "DISABLE_AUTOUPDATER": "1"}


def own_login_rule(inv, conf, home):
    """The barrier `--own-login` is: where the login will rest, how it is removed, and the way through without it."""
    where = creds_agent.own_login(home)
    remove = "rm -rf %s" % where
    if conf.kind == "mac":
        item = creds_agent.keychain_item(where)
        where += " or the login keychain's item `%s`" % item
        remove += "; security delete-generic-password -s '%s'" % item
    shared = "; %s is a shared machine, somebody else's, whose administrators can read what rests there" % conf.name if conf.gateway else ""
    controller = inv.fleet.controller.name
    return ("--own-login: Claude logs in on %s itself, not through the injector, and its claude.ai login stays at rest in %s "
            "until it is removed, where no server holds a credential (DESIGN.md, Trust)%s\n"
            "    in the session: /login, then /remote-control if Claude says Remote Control needs a login\n"
            "    to remove it: %s, or `wk machine setup %s --stage credentials`, typed on %s\n"
            "    the way through without it: log in to Claude again for the injector, `wk key login`, typed on %s"
            % (conf.name, where, shared, remove, conf.name, controller, controller))


def start(inv, agent, name, tail, own=False):
    if agent not in START:
        die("no agent named %s: the agents are %s" % (agent, " and ".join(START)))
    if own and agent != "claude":
        die("--own-login is Claude's: %s has no claude.ai login" % agent)
    tty = inv.stdin.isatty()
    if not tty and not tail:
        die("an agent's session needs a terminal and there is none: give the agent its prompt, `wk ai %s %s -- -p <prompt>`" % (agent, name),
            NEEDS_PERSON)
    conf, m, ws = inv.fleet.here, inv.here, lifecycle.ready(inv, name)
    argv, extra = (own_login if own else START[agent])(inv, ws, inv.wk_home)
    if not m.exists(argv[0]):
        die("%s is not installed on %s: there is no %s\n    %swk machine setup %s, typed on %s"
            % (agent, conf.name, argv[0], NEEDS[agent] and NEEDS[agent] % conf.name, conf.name, inv.fleet.controller.name))
    if own:
        barrier(own_login_rule(inv, conf, inv.wk_home))
        m.act(["mkdir", "-p", "-m", "700", creds_agent.own_login(inv.wk_home)])
    elif agent == "claude" and conf.gateway:
        through_tunnel(inv, agent, name)
    if agent == "claude":
        trust(m, ws.path + "/src")
    info("starting %s in %s%s" % (agent, name, " with a login of its own" if own else ""))
    # A login of its own: whatever points a session at the injector is unset too, a person's shell's included.
    unset = [w for var in human.NAMES + (creds_agent.INJECTOR_VARS if own else ()) for w in ("-u", var)]
    env = ["env"] + unset + ["WK_AGENT=" + agent, "WK_WORKSPACE=" + ws.name] + ["%s=%s" % kv for kv in sorted(extra.items())]
    return m.act(inv.driver(ws.driver, m).enter_argv(ws, env + argv + tail, tty=tty), stream=True, tty=tty).rc


def through_tunnel(inv, agent, ws_name):
    """On a shared machine off the tailnet the agent reaches claude.ai through the controller's tunnel: one that is down
    refuses the session, naming where to look, rather than leaving an agent that cannot answer."""
    good, detail, answered = creds_hooks.through_tunnel(inv, inv.wk_home, TUNNEL_TIMEOUT)
    if not answered:
        barrier("the injector does not answer through the controller's tunnel: %s, so %s would not reach claude.ai\n    %s\n"
                "    the way through meanwhile: `wk ai %s %s --own-login --force`, a login at rest here until the next setup removes it"
                % (detail, agent, client.tunnel(inv), agent, ws_name), NEEDS_PERSON)
    elif not good:
        warn("the injector answers through the tunnel, but: %s" % detail)


def answered(text, checkout):
    """~/.claude.json with onboarding, the Remote Control dialog and trust in `checkout` answered, or None when it
    already says so. `text` is the file as it is, None when there is none."""
    doc = json.loads(text or "{}")
    before = json.dumps(doc, sort_keys=True)
    doc.update(hasCompletedOnboarding=True, remoteDialogSeen=True)
    doc.setdefault("projects", {}).setdefault(checkout, {})["hasTrustDialogAccepted"] = True
    return None if json.dumps(doc, sort_keys=True) == before else json.dumps(doc, indent=2) + "\n"


def trust(m, checkout):
    """Claude's start-up dialogs answered for `checkout`, so a session starts instead of stopping at one."""
    path = m.home + "/.claude.json"
    try:
        text = answered(m.read(path), checkout)
    except (ValueError, AttributeError, TypeError):
        die("%s is not the JSON object Claude Code keeps there, so its start-up answers cannot be recorded\n"
            "    remove it and start again" % path)
    if text:
        m.write(path, text, mode="600")


def transcripts(m, checkout):
    """Where Claude Code keeps a checkout's sessions: its path with every other character than a letter or a digit as -."""
    return "%s/.claude/projects/%s" % (m.home, re.sub(r"[^A-Za-z0-9]", "-", checkout))


def forget(m, checkout):
    """What Claude Code keeps of a checkout that is gone: its sessions, and its start-up answers in ~/.claude.json."""
    if m.exists(transcripts(m, checkout)):
        m.remove(transcripts(m, checkout))
    path = m.home + "/.claude.json"
    try:
        doc = json.loads(m.read(path) or "{}")
    except ValueError:
        return
    if isinstance(doc, dict) and checkout in (doc.get("projects") or {}):
        del doc["projects"][checkout]
        m.write(path, json.dumps(doc, indent=2) + "\n", mode="600")


def kept_workspaces(m, ws_dir):
    """The names of the workspaces under `ws_dir` whose checkouts Claude Code keeps sessions or answers of."""
    prefix, names = re.sub(r"[^A-Za-z0-9]", "-", ws_dir), set()
    for entry in m.listdir(m.home + "/.claude/projects") or []:
        if entry.startswith(prefix) and entry.endswith("-src"):
            names.add(entry[len(prefix):-len("-src")])
    try:
        doc = json.loads(m.read(m.home + "/.claude.json") or "{}")
    except ValueError:
        doc = {}
    for checkout in (doc.get("projects") or {}) if isinstance(doc, dict) else ():
        if checkout.startswith(ws_dir) and checkout.endswith("/src") and "/" not in checkout[len(ws_dir):-len("/src")]:
            names.add(checkout[len(ws_dir):-len("/src")])
    return sorted(names)

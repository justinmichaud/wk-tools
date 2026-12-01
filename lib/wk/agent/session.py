"""`wk ai`: one agent session in a workspace, started as `wk enter` starts a command: the login's own shell, in the
checkout, inside the container on Linux, marked WK_AGENT and with every login variable unset but the Bugzilla login it is
given, so an agent started from a person's shell inherits none: an agent holds no GitHub login, and the Bugzilla one
in its memory alone (DESIGN.md, Trust). No server holds one at rest, so there is nothing to take away first. The agents themselves are the playbook's agents role's to install, under
<wk_home>/cache/agents."""

import json
import re

from wk import creds
from wk.api import client
from wk.core.act import barrier, die, info, warn
from wk.core.errors import NEEDS_PERSON
from wk.core.vars import VARS
from wk.creds import hooks as creds_hooks, human
from wk.workspace import lifecycle

# On a server of the owner's an agent asks permission for nothing (DESIGN.md, Trust).
MODE = ["--dangerously-skip-permissions"]
# How long the injector is given to answer through a shared machine's tunnel before the session is refused.
TUNNEL_TIMEOUT = 10


def claude_bin(home):
    return "%s/cache/agents/claude/%s/.local/share/claude/versions/%s" % (home, VARS["wk_claude_version"], VARS["wk_claude_version"])


def pi_bin(home):
    return home + "/cache/agents/pi/node_modules/.bin/pi"


def node_bin(home):
    """The pinned node's bin directory: node, and the npm pi is installed with."""
    return "%s/cache/node-%s/bin" % (home, VARS["wk_node"])


# pi's launcher is a script `env` finds node for: the pinned node's bin goes first on the PATH the session has, which
# only the session's own shell knows.
NODE_FIRST = 'PATH="$0:$PATH" exec "$@"'


def claude_env(inv, home):
    """What Claude's environment adds on a machine whose wk home is `home`: the injector's, and the pin kept."""
    return dict(creds.agent_env(inv, home), DISABLE_AUTOUPDATER="1")


def env_line(extra, marks=(), held=()):
    """`env` with every login variable unset but those `held`, then `marks` and `extra` set: what an agent is started
    under, by `wk ai` on a server and by a workstation's `claude` launcher (the inventory's wk_claude_start)."""
    return (["env"] + [w for var in human.NAMES if var not in held for w in ("-u", var)] + list(marks)
            + ["%s=%s" % kv for kv in sorted(extra.items())])


def claude(inv, ws, home):
    """(the files the agent is, the start line, what the session's environment adds)."""
    return [claude_bin(home)], [claude_bin(home)] + MODE + ["--remote-control", ws.name], claude_env(inv, home)


def pi(inv, ws, home):
    return [node_bin(home) + "/node", pi_bin(home)], ["sh", "-c", NODE_FIRST, node_bin(home), pi_bin(home)], {}


START = {"claude": claude, "pi": pi}


def start(inv, agent, name, tail):
    if agent not in START:
        die("no agent named %s: the agents are %s" % (agent, " and ".join(START)))
    tty = inv.stdin.isatty()
    if not tty and not tail:
        die("an agent's session needs a terminal and there is none: give the agent its prompt, `wk ai %s %s -- -p <prompt>`" % (agent, name),
            NEEDS_PERSON)
    conf, m, ws = inv.fleet.here, inv.here, lifecycle.ready(inv, name)
    files, argv, extra = START[agent](inv, ws, inv.wk_home)
    for path in files:
        if not m.exists(path):
            die("%s is not installed on %s: there is no %s\n    wk machine setup %s, typed on %s"
                % (agent, conf.name, path, conf.name, inv.fleet.controller.name))
    if agent == "claude" and conf.gateway:
        through_tunnel(inv, agent)
    if agent == "claude":
        trust(m, ws.path + "/src")
    # The Bugzilla login, as git-webkit reads it, is the session's environment alone, as a person's logins are their
    # shell's: nothing is written, and podman exec takes it by name. No GitHub login: an agent's is never asked for.
    logins = client.logins(inv, "the agent's session", "/logins/agent") or {}
    info("starting %s in %s" % (agent, name))
    env = env_line(extra, ["WK_AGENT=" + agent, "WK_WORKSPACE=" + ws.name], logins)
    return m.act(inv.driver(ws.driver, m).enter_argv(ws, env + argv + tail, tty=tty, inherit=logins), stream=True, tty=tty,
                 env=logins or None).rc


def through_tunnel(inv, agent):
    """On a shared machine off the tailnet the agent reaches claude.ai through the controller's tunnel: one that is down
    refuses the session, naming where to look, rather than leaving an agent that cannot answer."""
    good, detail, answered = creds_hooks.through_tunnel(inv, inv.wk_home, TUNNEL_TIMEOUT)
    if not answered:
        barrier("the injector does not answer through the controller's tunnel: %s, so %s would not reach claude.ai\n    %s"
                % (detail, agent, client.tunnel(inv)), NEEDS_PERSON)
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

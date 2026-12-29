"""The dispatcher: the one place argv is parsed, usage is printed, global flags are read and exit codes are decided.

`--on <machine>` types the command on that machine. A bench board runs no wk (PLAN.md K21b): `--on <board>` of a
command that declares `board=True` is typed on the board's builder with `--on <board>` still in its words, so the wk there
finds itself the builder and runs the command with args.board the board's Conf; every other command, and
`wk --on <board> -- <argv>`, is refused naming the builder. A command whose object is a board (`wk board boot <board>`)
names it as its positional <board> instead, which is read as `--on <board>` would be, and travels in its words."""

import importlib
import os
import pkgutil
import socket
import sys
import types

from wk.api import client
from wk.core import act, complete, decl, seams
from wk.core.clock import Clock
from wk.core.conf import THE, load
from wk.core.errors import Refused, Usage
from wk.core.fleet import Fleet
from wk.core.inv import Inv
from wk.core.machine import Local, Ssh, terminate
from wk.tasks import GROUP

BENCH = ("mac", "linux")     # the kinds a benchmark runs on (lib/wk/bench/guards.py SERVERS), which its task owns
GLOBALS = {"--dry-run": "dry_run", "-n": "dry_run", "--yes": "yes", "-y": "yes", "--force": "force", "--quiet": "quiet"}
ON = "--on"
GLOBAL_HELP = """global flags:
  --on <machine>  type the command on that machine, through ssh; `wk --on <machine> -- <argv>` types the argv;
                  a bench board's command (`wk build`, `wk bench`, `wk doctor`) is typed on its builder, for the board
  --dry-run, -n   print each state change and make none
  --yes, -y       answer yes to the one question a destructive command asks
  --force         cross a refusal that exists because of a rule
  --quiet         print warnings and errors only
  -h, --help      this text
a command's <ws> left out inside a workspace (a container's session, `wk enter`'s shell, an agent's) is that workspace,
when nothing else is given in its place: `wk ai claude`, `wk status`, `wk build`"""
HELP = ("-h", "--help")
COMPLETE = "__complete"     # the shell's completion (wk.core.complete), which no list of the commands names


def discover(package):
    """{("key", "set"): "wk.cmd.key_set"} for every module of the package."""
    return {tuple(m.name.split("_")): "%s.%s" % (package.__name__, m.name) for m in pkgutil.iter_modules(package.__path__)}


def resolve(commands, words):
    """(the command's key, the words after it)."""
    for n in (2, 1):
        if tuple(words[:n]) in commands:
            return tuple(words[:n]), words[n:]
    verbs = sorted(key for key in commands if len(key) == 2 and key[0] == words[0])
    if not verbs:
        raise Usage("unknown command: %s" % words[0])
    if len(words) == 1 or words[1].startswith("-"):
        for key in verbs:
            if importlib.import_module(commands[key]).COMMAND.default:
                return key, words[1:]
    raise Usage("wk %s needs one of: %s" % (words[0], ", ".join(key[1] for key in verbs)))


def where(fleet, kinds):
    """The kinds, and the machines of those kinds: "a Linux server or a Mac server (lin, mac)"."""
    names = [c.name for c in fleet.machines() if c.kind in kinds]
    return "%s (%s)" % (" or ".join(THE[kind] for kind in kinds), ", ".join(names) or "machines/ has none")


def elsewhere(words):
    """(the words without `--on <machine>`, the machine or None)."""
    if ON not in words:
        return words, None
    at = words.index(ON)
    if at + 1 == len(words):
        raise Usage("%s needs a machine: %s <machine>" % (ON, ON))
    return words[:at] + words[at + 2:], words[at + 1]


def board(inv, cmd, args, on):
    """The board a command is for, when it is one a board takes (`board=True`): its positional <board> when it has one,
    else the board `--on` names; it runs on the board's builder, for the board. None otherwise, and `there` refuses a
    board."""
    if cmd.board and "board" in cmd.takes:
        conf = inv.fleet.get(args.board)
        if conf.kind != "board":
            raise Refused("%s is %s, not a bench board: the boards are %s" % (conf.name, THE[conf.kind], ", ".join(
                c.name for c in inv.fleet.machines() if c.kind == "board") or "none"))
        return conf
    conf = inv.fleet.get(on) if on is not None else None
    return conf if conf is not None and conf.kind == "board" and cmd.board else None


def builder(inv, key, board):
    """Where a command for `board` is typed: its first builder; but `wk build` typed on another of its builders (Q17: a
    second builder adds build slots) builds there, with the workspace there. A board's other commands (its benches, its
    boot, its doctor) reach the board over the tailnet, from its first builder alone."""
    here = inv.fleet.hostname
    return here if key == ("build",) and here in board.builders else board.builder


def held_elsewhere(inv, cmd):
    """A workspace's command typed where no workspace is held: it is typed on the server holding the workspace."""
    return cmd.on is not None and not inv.fleet.here.holds_workspaces and set(decl.SERVERS) <= set(cmd.on)


def spread(inv, key, cmd, args, flags, tail):
    """A command of several workspaces (`wk rm a 'ab-*'`) typed where none is held: a pattern is matched against every
    name the controller holds, and the command is typed on each server holding some of them, for those alone, one server
    after the other; each asks its own question. The first exit code that is not 0, or 0; an interrupt ends them."""
    holders = client.holders(inv)
    names = decl.matching(args.ws, list(holders))
    unheld = [name for name in names if name not in holders]
    if unheld:
        raise Refused("no server holds a workspace named %s: `wk ls` lists them" % ", ".join(unheld))
    rc = 0
    for server in dict.fromkeys(holders[name] for name in names):
        mine = types.SimpleNamespace(**dict(vars(args), ws=[name for name in names if holders[name] == server]))
        code = forward(inv, server, flags + list(key) + decl.words(cmd, mine) + tail)
        if code == 130:
            return code
        rc = rc or code
    return rc


def there(inv, cmd, args, on):
    """The machine a command typed here is typed on instead, through ssh, or None for this one: the machine --on names;
    else, for a workspace's command typed where no workspace is held, the server the controller says holds the workspace."""
    fleet = inv.fleet
    if on is None:
        ws = getattr(args, "ws", None)
        if not ws or not held_elsewhere(inv, cmd):
            return None
        on = client.holders(inv).get(ws)
        if on is None:
            raise Refused("no server holds a workspace named %s: `wk ls` lists them, and `%s <server>` says where to make one (%s)"
                          % (ws, ON, ", ".join(c.name for c in fleet.servers())))
    conf = fleet.get(on)
    if conf.kind == "remote":
        raise Refused("%s is %s, which wk only names: no wk is typed there" % (on, THE[conf.kind]))
    if conf.kind == "board":
        raise Refused("%s is %s, which runs its image and no wk: its builder, %s, reaches it" % (on, THE[conf.kind], conf.builder))
    return None if conf.name == fleet.hostname else conf.name


def carried(inv):
    """What wk's line carries of this environment to the machine a command is typed on: an agent's session (WK_AGENT),
    so a refusal of an agent's holds wherever the agent types it (`wk bench --force --on <server>`)."""
    return {"WK_AGENT": inv.env["WK_AGENT"]} if inv.env.get("WK_AGENT") else None


def forward(inv, name, argv, agent=False):
    """`wk <argv>` typed on the machine `name`, with this terminal when there is one; its exit code. A read here: the
    wk there gates its own changes, and --dry-run travels in argv. `agent`: with this process's ssh agent forwarded, for
    a command that asks for a person's logins, where this process has one (an agent's session never does)."""
    tty = inv.terminal()
    agent = agent and bool(inv.env.get("SSH_AUTH_SOCK"))
    return inv.machine(name).run(["wk"] + argv, stream=True, tty=tty, env=carried(inv), agent=agent).rc


def typed(inv, on, argv):
    """`wk --on <machine> -- <argv>`: the argv itself typed on that machine, on wk's own line (the login shell, the
    tailnet's host keys), with this terminal when there is one; its exit code. A state change: under --dry-run it is
    printed and not typed."""
    if not argv:
        raise Usage("%s <machine> -- needs a command after `--`" % ON)
    name = there(inv, None, None, on)
    if not name:
        return inv.here.act(argv, stream=True, tty=inv.terminal()).rc
    return inv.machine(name).act(argv, stream=True, tty=inv.terminal(), env=carried(inv)).rc


def help_text(key, module):
    cmd = module.COMMAND
    width = max([len(o.flag) for o in cmd.opts] or [0])
    options = ["options:"] + ["  %-*s  %s" % (width, o.flag, o.help) for o in cmd.opts] + [""] if cmd.opts else []
    more = cmd.more() + [""] if cmd.more else []
    return "\n".join([decl.usage(key, cmd), "", module.__doc__.strip(), ""] + options + more + [GLOBAL_HELP])


def main(argv, inv):
    """Run one command line; returns its exit code."""
    flags = act.Flags(stdin=inv.stdin)
    act.begin(flags)
    usage = "usage: wk <command> [<args>]    (`wk help` lists the commands)"
    if argv[:1] == [COMPLETE] and len(argv) > 1 and argv[1].isdigit():
        for word in complete.words(inv, argv[2:], int(argv[1]), GLOBALS, HELP, ON):
            print(word)
        return 0
    try:
        cut = argv.index("--") if "--" in argv else len(argv)
        head, on = elsewhere(argv[:cut])
        for word in head:
            if word in GLOBALS:
                setattr(flags, GLOBALS[word], True)
        words = [w for w in head if w not in GLOBALS and w not in HELP]
        if on is not None and not words and cut < len(argv) and not any(w in HELP for w in head):
            return typed(inv, on, argv[cut + 1:])
        key, rest = resolve(inv.commands, words or ["help"])
        module = importlib.import_module(inv.commands[key])
        cmd = module.COMMAND
        usage = decl.usage(key, cmd)
        if any(w in HELP for w in argv[:cut]):
            print(help_text(key, module))
            return 0
        args = decl.parse(cmd, rest, argv[cut + 1:] if cut < len(argv) else None, own=inv.env.get("WK_WORKSPACE"))
        flags.readonly, flags.destructive = cmd.readonly, cmd.destructive
        for_board = board(inv, cmd, args, on)
        if cmd.board:
            args.board = for_board
        if isinstance(getattr(args, "ws", None), list) and on is None and held_elsewhere(inv, cmd):
            return spread(inv, key, cmd, args, [w for w in head if w in GLOBALS], argv[cut:])
        target = there(inv, cmd, args, builder(inv, key, for_board) if for_board else on)
        if target:
            named = for_board and "board" not in cmd.takes
            return forward(inv, target, head + ([ON, for_board.name] if named else []) + argv[cut:], agent=cmd.logins)
        if cmd.on is not None and inv.fleet.here.kind not in cmd.on:
            raise Refused("wk %s runs on %s, and this is %s, %s: `--on <machine>` types it there"
                          % (" ".join(key), where(inv.fleet, cmd.on), inv.fleet.hostname, THE[inv.fleet.here.kind]))
        if cmd.runs:
            owned(inv, key, for_board)
        return module.main(args, inv) or 0
    except Usage as e:
        sys.stderr.write("error: %s\n%s\n" % (e, usage))
        return 1
    except Refused as e:
        sys.stderr.write("error: %s\n" % e)
        return e.status
    except KeyboardInterrupt:
        return 130
    finally:
        for message in flags.forced:
            act.warn("this command was forced past: %s" % message)


def owned(inv, key, board=None):
    """A benchmark's task owns the machine it runs on (PLAN.md K22; the person, 2026-12-04: the planner locks other tasks
    out): a command that would run a process beside it is refused, naming the task, and `--force` crosses it (the
    person's). A build, test or benchmark typed meanwhile is a task, queued behind it in the one group. On a machine
    whose task queue does not answer nothing runs, and nothing is refused. A bench board's benchmark is its builder's
    task in the board's group (K21b-6): it owns the board, so a command for the board (`--on <board>`) is refused, and
    one for the builder itself is not, as the builder is not what it measures."""
    if board is None and inv.fleet.here.kind not in BENCH:
        return
    group = board.name if board else GROUP
    try:
        running = [t for t in inv.tasks(inv.here).status() if t.state == seams.RUNNING and t.group == group and t.label.split(":")[1:2] == ["bench"]]
    except Refused:
        return
    if running:
        act.barrier("a benchmark owns %s: %s runs (task %d), and `wk %s` would run beside it, in its numbers; `wk status --wait` "
                    "is its end" % ((board or inv.fleet.here).name, running[0].label, running[0].id, " ".join(key)))


def hostname(name, env):
    """This machine's name: its hostname's first label. In a workspace's container the hostname is wkdev-create's,
    `wk-<workspace>.<the server's>`, so that prefix is the container's and not the machine's."""
    ours = "wk-%s." % env.get("WK_WORKSPACE")
    name = name.lower()
    return (name[len(ours):] if env.get("WK_WORKSPACE") and name.startswith(ours) else name).split(".")[0]


def entry(root):
    import wk.cmd
    import signal
    signal.signal(signal.SIGTERM, terminate)     # a task killed ends what it started (wk.core.machine.terminate)
    env = os.environ
    fleet = Fleet(lambda: load(env.get("WK_MACHINES_DIR") or os.path.join(root, "machines")),
                  hostname(socket.gethostname(), env), lambda name: Ssh.of(fleet.get(name)), Local())
    sys.exit(main(sys.argv[1:], Inv(root, env, fleet, Clock(), sys.stdin, discover(wk.cmd))))

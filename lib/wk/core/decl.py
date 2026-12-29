"""A command is a module in lib/wk/cmd/ holding a table and one function:

    \"\"\"One line saying what it does.

    The rest of the docstring is what `wk <cmd> -h` prints.\"\"\"
    from wk.core.decl import SERVERS, Command, Opt

    COMMAND = Command(on=SERVERS, takes=("ws", "preset?"), opts=(Opt("--detach", "return at once"),),
                      tail=True, destructive=False)

    def main(args, inv):        # args.ws, args.preset (None when left out), args.detach, args.tail
        ...                     # returns an exit code, or None for 0

The module's name is the command: build.py is `wk build`, and key_set.py is the verb `wk key set` (so a command's
name has no underscore). One verb of a group may say `default=True`: it runs when the group is typed bare.

on       the kinds of machine it runs on; typed on another kind it is refused, naming where it runs. None: anywhere,
         a machine with no conf too.
takes    positionals in order; a trailing `?` makes one optional, and a trailing `...` makes the last one take every
         word left, at least one, as a list. The one named `ws` is the workspace, or the workspaces (`ws...`).
opts     Opt(flag, help) is a boolean, Opt(flag, help, "name") takes a value; args.<flag without dashes>.
tail     the words after `--` belong to another program: args.tail.
readonly      it changes nothing; an `act` inside it is a Bug.
destructive   it removes, overwrites or revokes; it calls `confirm` before its first `act`, or that is a Bug.
logins   it asks the controller for a person's logins (wk enter, wk new, wk sync): typed elsewhere, it is forwarded with
         the person's ssh agent, on a connection of its own, which signs the controller's challenge (wk.api.client.logins).
board    `--on <board>` is typed on the board's builder, and args.board is the board's Conf (None without one): the
         command does there what it does for that board. Another command is refused a board. One that takes a
         positional named `board` names the board there instead of by `--on`."""

import dataclasses
import fnmatch
import types

from wk.core.errors import Refused, Usage


@dataclasses.dataclass(frozen=True)
class Opt:
    flag: str
    help: str
    value: str = ""

    @property
    def dest(self):
        return self.flag.lstrip("-").replace("-", "_")


SERVERS = ("linux", "mac")
CONTROLLER = ("controller",)
WORKSTATION = ("workstation",)


@dataclasses.dataclass(frozen=True)
class Command:
    on: tuple = None
    takes: tuple = ()
    opts: tuple = ()
    tail: bool = False
    readonly: bool = False
    destructive: bool = False
    default: bool = False
    runs: bool = False         # runs a process on the machine itself, not a task: refused while a benchmark owns the machine
    more: object = None        # a function of nothing giving lines the help ends its own part with
    board: bool = False        # takes `--on <board>`: runs on the board's builder, for that board (args.board)
    logins: bool = False       # asks for a person's logins: forwarded with the person's ssh agent


def usage(words, cmd):
    parts = ["usage: wk"] + list(words)
    parts += ["[%s%s]" % (o.flag, o.value and " <%s>" % o.value) for o in cmd.opts]
    parts += ["[<%s>]" % t[:-1] if t.endswith("?") else "<%s>..." % t[:-3] if t.endswith("...") else "<%s>" % t for t in cmd.takes]
    return " ".join(parts + (["[-- <args>]"] if cmd.tail else []))


def parse(cmd, words, tail, own=None):
    """The command's own words (wk's global flags already taken out) and the tail after `--`, None when there is no `--`.
    `own`: the workspace this session is in (WK_WORKSPACE: a container's session, `wk enter`'s shell, an agent's), which
    a `<ws>` left out is where the words given stop before it: `wk ai claude`, `wk status`, `wk enter`, `wk build` (the
    person, 2026-12-29). A word in its place is a workspace's name as ever: `wk build jsc-release` names no preset."""
    opts = {o.flag: o for o in cmd.opts}
    args = types.SimpleNamespace(**{o.dest: None if o.value else False for o in cmd.opts})
    given, words = [], list(words)
    while words:
        word = words.pop(0)
        if not word.startswith("-"):
            given.append(word)
        elif word not in opts:
            raise Usage("unknown option: %s" % word)
        elif not opts[word].value:
            setattr(args, opts[word].dest, True)
        elif not words:
            raise Usage("%s needs a value: %s <%s>" % (word, word, opts[word].value))
        else:
            setattr(args, opts[word].dest, words.pop(0))
    many = bool(cmd.takes) and cmd.takes[-1].endswith("...")
    if len(given) > len(cmd.takes) and not many:
        raise Usage("unexpected argument: %s" % given[len(cmd.takes)])
    for i, take in enumerate(cmd.takes):
        if i >= len(given) and take == "ws" and own:
            setattr(args, "ws", own)
            continue
        if i >= len(given) and not take.endswith("?"):
            raise Usage("missing <%s>%s" % (take.rstrip("?."), " (left out inside a workspace, it is that one)" if take == "ws" else ""))
        if take.endswith("..."):
            setattr(args, take[:-3], given[i:])
        else:
            setattr(args, take.rstrip("?"), given[i] if i < len(given) else None)
    if tail is not None and not cmd.tail:
        raise Usage("nothing follows `--` here")
    if cmd.tail:
        args.tail = tail or []
    return args


def words(cmd, args):
    """The command's own words that `parse` reads back as `args`: its options, then its positionals."""
    out = []
    for o in cmd.opts:
        value = getattr(args, o.dest)
        out += [o.flag, value] if o.value and value is not None else [o.flag] if value is True else []
    for take in cmd.takes:
        value = getattr(args, take.rstrip("?."))
        out += value if isinstance(value, list) else [] if value is None else [value]
    return out


def matching(words, names):
    """The names the words give, in order and each once: a word with `*`, `?` or `[` every one of `names` it matches as
    a shell's pattern does (`'ab-*'`, quoted so the shell leaves it to wk), and any other word itself."""
    out = []
    for word in words:
        found = [word]
        if any(c in word for c in "*?["):
            found = sorted(name for name in names if fnmatch.fnmatchcase(name, word))
            if not found:
                raise Refused("no workspace matches %s: `wk ls` lists them" % word)
        out += [name for name in found if name not in out]
    return out

"""The shell's completion of a wk command line: `wk __complete <n> <word>...` prints, one a line, the words the n-th
word (counted from 0, after `wk`) can be, and the shell's function (ansible/roles/wk/files/shell/rc) offers them. A
first line `:files` asks the shell for its own completion of a file's path instead, after `--` and for an option's
value no name fits.

What a word can be is read from the commands' tables (wk.core.decl): a command, a verb, an option, the workspace, a
preset or a machine. The workspaces are this server's, or off a server every name the controller holds; a word with a
pattern (`ab-*`) is every workspace it matches, which the shell puts in its place. Nothing it reads is changed, and a
reading that fails is no word at all: completion says nothing rather than an error."""

import importlib

from wk import webkit
from wk.api import client
from wk.core import decl
from wk.core.errors import Refused

FILES = ":files"
NAMED = {"ws": "workspaces", "against": "workspaces", "preset": "presets", "board": "boards", "server": "servers",
         "workstation": "workstations"}


def words(inv, typed, at, globals_, help_, on):
    """The words the word `at` of `typed` can be."""
    current, before = (typed[at] if at < len(typed) else ""), typed[:at]
    if "--" in before:
        return [FILES]
    if before and before[-1] == on:
        return names(inv, "machines", current)
    head, i = [], 0
    while i < len(before):
        if before[i] == on:
            i += 2
            continue
        if before[i] not in globals_ and before[i] not in help_:
            head.append(before[i])
        i += 1
    key = next((tuple(head[:n]) for n in (2, 1) if tuple(head[:n]) in inv.commands), None)
    if key is None and current.startswith("-"):
        return starting(list(globals_) + [on] + list(help_), current)
    if key is None:
        if not head:
            return starting(sorted({k[0] for k in inv.commands}), current)
        verbs = [k[1] for k in inv.commands if len(k) == 2 and k[0] == head[0]]
        return starting(sorted(verbs), current) if len(head) == 1 else []
    cmd = importlib.import_module(inv.commands[key]).COMMAND
    opts = {o.flag: o for o in cmd.opts}
    if current.startswith("-"):
        return starting([o.flag for o in cmd.opts] + list(globals_) + [on] + list(help_), current)
    given, rest = [], head[len(key):]
    for j, word in enumerate(rest):
        if word in opts or (j and rest[j - 1] in opts and opts[rest[j - 1]].value):
            continue
        given.append(word)
    if rest and rest[-1] in opts and opts[rest[-1]].value:
        kind = NAMED.get(opts[rest[-1]].value)
        return names(inv, kind, current) if kind else [FILES]
    if len(given) < len(cmd.takes):
        take = cmd.takes[len(given)]
    elif cmd.takes and cmd.takes[-1].endswith("..."):
        take = cmd.takes[-1]
    else:
        return []
    kind = NAMED.get(take.rstrip("?."))
    found = names(inv, kind, current) if kind else []
    return [name for name in found if name not in given] if take.endswith("...") else found


def starting(candidates, current):
    return [c for c in candidates if c.startswith(current)]


def names(inv, kind, current):
    """The names of a kind that the word may be: those it starts, or every one its pattern matches."""
    try:
        every = read(inv, kind)
    except Refused:
        return []
    if any(c in current for c in "*?["):
        try:
            return decl.matching([current], every)
        except Refused:
            return []
    return starting(sorted(every), current)


def read(inv, kind):
    fleet = inv.fleet
    if kind == "workspaces":
        if fleet.here.holds_workspaces:
            root = inv.wk_home_on(inv.here) + "/ws"
            return inv.here.listdir(root) if inv.here.exists(root) else []
        return list(client.holders(inv))
    if kind == "presets":
        return webkit.names()
    if kind == "machines":
        return [c.name for c in fleet.machines()]
    if kind == "servers":
        return [c.name for c in fleet.servers()]
    return [c.name for c in fleet.machines() if c.kind == kind[:-1]]

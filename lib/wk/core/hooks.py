"""What `wk doctor` and `wk gc` collect: any package wk.<lane> may hold a module `hooks` defining

    def doctor(inv, conf, ws): ...    # -> [DoctorRow]  ws is a Workspace, or None for the machine itself
    def gc(inv, conf): ...            # -> [GcRow]
    def pins(inv, conf): ...          # -> [str]        the names in <wk_home>/cache this lane uses; `wk gc` reclaims the rest

`conf` is the machine's wk.core.conf.Conf; its Machine is inv.machine(conf.name). A hook lets Unreachable propagate:
the command that collects turns it into that machine's one row. `collect` finds the hooks; no list of lanes exists
anywhere."""

import dataclasses
import importlib
import importlib.util
import pkgutil
from typing import Callable

OK, MISSING, UNKNOWN, WAITS = "ok", "missing", "unknown", "waits"
LISTED = {"d755": "drwxr-xr-x", "d700": "drwx------", "600": "-rw-------", "644": "-rw-r--r--"}


@dataclasses.dataclass(frozen=True)
class DoctorRow:
    """One thing a machine or workspace needs. `status` is ok | missing | unknown | waits; unknown is a reading that
    could not be taken and is never reported as ok; waits is one that only time ends (a benchmark's rest after a build,
    wk.bench.guards). `remedy` is the command that fixes a row that is not ok."""
    name: str
    status: str
    detail: str = ""
    remedy: str = ""


@dataclasses.dataclass(frozen=True)
class GcRow:
    """One thing `wk gc` can reclaim, which loses no work. `reclaim()` removes it."""
    name: str
    detail: str
    reclaim: Callable


def collect(hook, *args, package="wk"):
    """Everything `hook` yields across the lanes, in lane-name order."""
    rows = []
    for lane in sorted(m.name for m in pkgutil.iter_modules(importlib.import_module(package).__path__) if m.ispkg):
        name = "%s.%s.hooks" % (package, lane)
        if importlib.util.find_spec(name):
            rows += getattr(importlib.import_module(name), hook, lambda *a: [])(*args)
    return rows


def lacking(m, want):
    """The paths of `want`, {path: a key of LISTED}, that `ls -ld` on `m` shows absent or moded otherwise."""
    lines = m.run(["ls", "-ld"] + list(want)).out.splitlines()
    return [path for path, mode in want.items() if not any(line.startswith(LISTED[mode]) and line.endswith(" " + path) for line in lines)]

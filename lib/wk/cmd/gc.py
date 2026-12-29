"""Reclaim what loses no work.

Lists what each lane can reclaim with its size, asks once, and removes it. It reclaims on the machine it is typed on.
`--caches` adds what loses time and no work: a Mac's Xcode compilation cache, shared across workspaces, which every
setup's own `wk gc` leaves (the person, 2026-12-29: "gc should be able to clean this cache optionally")."""

from wk.core import hooks
from wk.core.act import confirm
from wk.core.decl import CONTROLLER, SERVERS, WORKSTATION, Command, Opt

COMMAND = Command(on=CONTROLLER + SERVERS + WORKSTATION,
                  opts=(Opt("--caches", "reclaim the caches too (a Mac's Xcode compilation cache), which lose time, not work"),))


def main(args, inv):
    here = inv.fleet.here
    rows = hooks.collect("gc", inv, here) + (hooks.collect("caches", inv, here) if args.caches else [])
    for row in rows:
        print("%-28s %s" % (row.name, row.detail))
    if not rows:
        print("nothing to reclaim")
        return
    confirm("reclaim the %d rows on %s?" % (len(rows), here.name))
    for row in rows:
        row.reclaim()

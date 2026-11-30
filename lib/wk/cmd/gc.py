"""Reclaim what loses no work.

Lists what each lane can reclaim with its size, asks once, and removes it. It reclaims on the machine it is typed on."""

from wk.core import hooks
from wk.core.act import confirm
from wk.core.decl import CONTROLLER, SERVERS, WORKSTATION, Command

COMMAND = Command(on=CONTROLLER + SERVERS + WORKSTATION)


def main(args, inv):
    here = inv.fleet.here
    rows = hooks.collect("gc", inv, here)
    for row in rows:
        print("%-28s %s" % (row.name, row.detail))
    if not rows:
        print("nothing to reclaim")
        return
    confirm("reclaim the %d rows on %s?" % (len(rows), here.name))
    for row in rows:
        row.reclaim()

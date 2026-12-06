"""List the machines: one line per machines/<name>.conf, with its kind. A remote machine is listed too, and a bench board
with its builder and the image it runs."""

from wk.core.decl import CONTROLLER, Command

COMMAND = Command(on=CONTROLLER, readonly=True, default=True)


def main(args, inv):
    for conf in inv.fleet.machines():
        board = "  builder %s, image %s" % (conf.get("builder"), conf.get("image")) if conf.kind == "board" else ""
        print("%-20s %s%s" % (conf.name, conf.kind, board))

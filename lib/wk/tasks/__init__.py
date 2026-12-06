GROUP = "build"     # the group of wk's builds, tests and a server's benchmarks, which pueue runs one at a time

from wk.tasks.pueue import Pueue  # noqa: E402


def tasks(inv, machine):
    return Pueue(inv, machine)

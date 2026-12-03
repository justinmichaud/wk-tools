GROUP = "build"     # the one group of wk's tasks, builds, tests and benchmarks, which pueue runs one at a time

from wk.tasks.pueue import Pueue  # noqa: E402 (it reads GROUP)


def tasks(inv, machine):
    return Pueue(inv, machine)

from wk.tasks.pueue import Pueue


def tasks(inv, machine):
    return Pueue(inv, machine)


BENCH = "bench"                     # the group of a benchmark's task (wk bench)
WAITING = ("build", "default")      # the groups of builds and tests, which start nothing while a benchmark runs

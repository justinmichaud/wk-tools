"""`wk doctor`'s benchmark rows on a server: the guards' table, read as `wk bench` reads it before it queues."""

from wk.bench import guards, suites


def doctor(inv, conf, ws):
    """None on a shared machine, where no benchmark runs (suites.get)."""
    if ws is not None or not conf.holds_workspaces or conf.gateway:
        return []
    return [row for _, row in guards.read(inv, conf)]


def pins(inv, conf):
    """What a benchmark runs that a checkout does not hold: the payloads the bench role pins, which a shared machine is not given."""
    return [suites.pinned(name) for name in suites.PAYLOADS] if conf.holds_workspaces and not conf.gateway else []

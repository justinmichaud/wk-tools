"""`wk doctor`'s benchmark rows on a server: the guards' table, read as `wk bench` reads it before it queues."""

from wk.bench import guards, suites


def doctor(inv, conf, ws):
    if ws is not None or not conf.holds_workspaces:
        return []
    return [row for _, row in guards.read(inv, conf)]


def pins(inv, conf):
    """What a benchmark runs that a checkout does not hold: JetStream 3, the bench role's."""
    return [suites.jetstream3_name()] if conf.holds_workspaces else []

"""Say, for each credential, whether the store holds it and whether its issuer accepts it.

One row per credential: its name, present or absent, and the verdict of a live probe that writes nothing: ok, bad,
or unknown when the issuer did not answer or cannot be asked. It exits 1 when a credential is bad."""

from wk.core.decl import CONTROLLER, Command
from wk.creds import rules

COMMAND = Command(on=CONTROLLER, readonly=True, default=True)


def main(args, inv):
    store = inv.secrets()
    held = store.list()
    ctx = rules.context(inv)
    bad = False
    for name in [r.name for r in rules.every()] + rules.named(held):
        rule = rules.find(name)
        if name not in held:
            print("%-28s %-8s %-8s %s: %s" % (name, "absent", "-", rule.what, rule.set_by + (", made at %s" % rule.page if rule.page else "")))
            continue
        verdict, detail = rule.probe(store.get(name), ctx)
        bad = bad or verdict == rules.BAD
        print("%-28s %-8s %-8s %s" % (name, "present", verdict, detail))
    return 1 if bad else 0

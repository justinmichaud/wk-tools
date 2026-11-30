"""Workspaces: the mirror, the checkout, the two drivers and the lifecycle. `driver` is what `inv.driver` calls."""

from wk.creds import agent
from wk.creds.agent import INJECTOR_SOCKET
from wk.workspace.drivers import Container, Plain
from wk.workspace.place import image, place


def driver(inv, kind, machine):
    conf, home = place(inv, machine)
    relay = conf.gateway and relay_argv(home, agent.port(inv))
    return {"container": lambda: Container(machine, home, image(conf), inv.env.get("WK_WORKSPACE"), relay),
            "plain": lambda: Plain(home)}[kind]()


def relay_argv(home, port):
    """A shared machine's container's first process: its own 127.0.0.1:<port> relayed to the tunnel's injector socket."""
    return ["python3", "-I", home + "/tools/lib/wk/creds/relay.py", str(port), "%s/%s" % (home, INJECTOR_SOCKET)]

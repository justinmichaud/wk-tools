"""sshd in a workspace's container, for one connection: what the workstation's ssh reaches as `wk-<ws>.<server>`.

A workspace's container is reached by ssh under its own name, `wk-<ws>.<server>`, from the workstation: `wk zed` opens
Zed's remote project there, so Zed's remote server, its language servers (the SDK's clangd, on the container's PATH)
and its terminal are the container's processes, and a person's `ssh wk-fix.moose` is a shell there. The workstation's
ssh config (the workstation role) reaches the name through the connection to the server: its ProxyCommand is
`wk sshd wk-<ws>.<server>` typed on the workstation, which types `wk sshd <ws> --key <the workstation's public key>`
on the server, this connection its stdin and stdout. There the command enters the container (made when it is not) and
runs upstream's openssh-server in it, as the login, for this connection alone: a host key made for it, which the
workstation does not check (the connection to the server is, by the tailnet's keys), and `--key` as the one key let
in. Its sessions are given the container's environment and the workspace's mark (WK_WORKSPACE), and no login: Zed's
terminal there is `wk enter`'s shell, as on the server itself (the rc), and that shell alone holds them."""

import os
import re

from wk.core.act import die, must
from wk.core.decl import Command, Opt
from wk.core.seams import READY
from wk.workspace import drivers, lifecycle

COMMAND = Command(on=("linux", "workstation"), takes=("ws",), runs=True,
                  opts=(Opt("--key", "the one public key let in, as its line: the workstation's ProxyCommand gives its own", "key"),))

SSHD = "/usr/sbin/sshd"
# The container's name from the workstation: the container's own hostname (wkdev-create's).
NAME = re.compile(r"wk-([^.]+)\.([^.]+)")
# What sshd sets for a session itself (the login's home, name and shell, the terminal, the forwarded agent's socket,
# the connection), and what is this process's own: not given to a session.
OWN = frozenset(("HOME", "USER", "LOGNAME", "MAIL", "SHELL", "TERM", "DISPLAY", "PWD", "OLDPWD", "SHLVL", "_", "HOSTNAME",
                 "SSH_AUTH_SOCK", "SSH_CLIENT", "SSH_CONNECTION", "SSH_TTY", "SSH_ORIGINAL_COMMAND"))
# Where this connection's keys rest, in the container's own /tmp, for as long as its sshd runs.
KEYS = "/tmp/wk-sshd-%d"


def given(env):
    """The `-o SetEnv` option that gives every session this process's environment: the container's own (its PATH with
    the SDK's toolchain under /jhbuild, its library, pkg-config and Python paths) and the workspace's mark, which
    wkdev-enter gave this process and sshd would not pass on (a session's environment is built new). One line, every
    variable quoted as sshd reads one: sshd keeps the first SetEnv line it is given and no later one (measured on
    10.2, whatever its manual says of several). Not what sshd sets for the session itself (OWN), nor what no line
    could carry: a name that is no variable's, or a value with a newline."""
    given = ['"%s=%s"' % (name, value.replace("\\", "\\\\").replace('"', '\\"')) for name, value in sorted(env.items())
             if name not in OWN and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) and "\n" not in value]
    return ["-o", "SetEnv " + " ".join(given)] if given else []


def argv(keys, env):
    """sshd for this connection (inetd mode, stdin and stdout), as the login: the host key and the one authorized key
    under `keys`, whose directory is nobody's to check (StrictModes refuses /tmp, writable by all; the container is
    the login's alone), no PAM (which a login's sshd cannot use) and no password, its errors on stderr (this connection's,
    read on the workstation; the container has no log) and the environment given."""
    return [SSHD, "-i", "-e", "-h", keys + "/host_key", "-o", "AuthorizedKeysFile=" + keys + "/authorized_keys", "-o", "StrictModes=no",
            "-o", "UsePAM=no", "-o", "PasswordAuthentication=no", "-o", "KbdInteractiveAuthentication=no", "-o", "LogLevel=ERROR"] + given(env)


def serve(inv, ws, key):
    """In the container: sshd on this connection, with keys made for it and gone with it."""
    m, keys = inv.here, KEYS % os.getpid()
    m.write(keys + "/authorized_keys", key + "\n", mode="600")
    try:
        must(m, ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", keys + "/host_key"],
             "the container has no ssh-keygen, which the SDK's image ships (PLAN.md N25)")
        return m.act(argv(keys, inv.env), stream=True).rc
    finally:
        m.remove(keys)


def far(inv, name):
    """On the workstation, as the ssh config's ProxyCommand: `wk sshd <ws> --key <this machine's public key>` typed on
    the server the container's name says, this connection its stdin and stdout; its exit code."""
    found = NAME.fullmatch(name)
    if not found:
        die("a container is reached as wk-<ws>.<server>, the name the workstation's ssh config gives this command: "
            "`ssh wk-%s.<server>`, or `wk zed %s`" % (name, name))
    ws, server = found.groups()
    conf = inv.fleet.confs.get(server)
    if conf is None or conf.driver != "container":
        die("%s is no Linux server, and no workspace of another kind's has a container to reach: the Linux servers are %s"
            % (server, ", ".join(c.name for c in inv.fleet.servers() if c.driver == "container") or "none in machines/"))
    path = inv.here.home + "/.ssh/id_ed25519.pub"
    key = (inv.here.read(path) or "").strip()
    if not key:
        die("this machine has no %s, the key a container lets in: `wk machine setup %s`, typed on %s, makes it"
            % (path, inv.fleet.here.name, inv.fleet.controller.name))
    return inv.machine(server).act(["wk", "sshd", ws, "--key", key], stream=True).rc


def main(args, inv):
    if inv.fleet.here.kind == "workstation":
        return far(inv, args.ws)
    if not args.key:
        die("--key names the one public key let in, which the workstation's ssh config gives: a shell in the container is `ssh "
            "wk-%s.%s` from the workstation, and `wk enter %s` here" % (args.ws, inv.fleet.here.name, args.ws))
    ws = lifecycle.need(inv, args.ws)
    m = inv.here
    if drivers.inside(m):
        return serve(inv, ws, args.key)
    driver = inv.driver(ws.driver, m)
    if ws.state != READY:
        driver.create(ws)
    # This wk itself, by its checkout's path, which the container sees: the wk home is mounted at its own.
    return m.act(driver.exec_argv(ws, [os.path.join(inv.root, "wk"), "sshd", ws.name, "--key", args.key]), stream=True).rc

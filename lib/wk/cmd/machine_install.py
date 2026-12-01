"""Install a server's operating system from nothing: a Linux server unattended through its BMC, a Mac by a person.

Linux: it runs `ansible-playbook --limit <server> ansible/install.yml` and its exit code is ansible-playbook's. The
playbook puts an autoinstall file into Ubuntu's pinned image, attaches the image to the server as its BMC's virtual USB
disk (qemu-nbd serves it on the controller, the pinned websocat carries it to the BMC's websocket), boots the server
from it once, and waits for the installed system to join the tailnet; then it retires the old system's node, gives the
new one the server's name and waits for ssh. The image is detached and removed however the run ends. The server's conf
says how: bmc=, arch=, os=, and wifi= and console= where they apply. The controller holds bmc/<server>/user,
bmc/<server>/password, tailnet-auth-key and tailnet-api-key, wifi-ssid and wifi-psk for a server with wifi=, and
sudo-password while the system being replaced asks for one. While it runs, the server's serial console is
`ssh -p 2200 <BMC login>@<bmc>`. `--dry-run` reads the credentials, asks the BMC and changes nothing.

Mac: it erases nothing. It prints the one line a person types in Terminal on the Mac once it is erased and set up with
its conf's user: sudo with no password for that user, Homebrew, Tailscale and a one-off auth key that joins it to the
tailnet under its name. Then `wk machine setup <mac>`.

A server holding workspace names is a barrier: forced, its names are released, since its disk is gone. A rehearsal
erases nothing and leaves them."""

from wk.api import names
from wk.core import act
from wk.core.act import barrier, confirm, die, info
from wk.core.decl import CONTROLLER, Command, Opt
from wk.provision import ansible, join

COMMAND = Command(on=CONTROLLER, takes=("server",), destructive=True,
                  opts=(Opt("--rehearse", "attach the image, see it from the server and detach it: nothing boots and no disk is erased"),))
NOT_INSTALLED = {"workstation": "a workstation", "controller": "the controller, which runs the install",
                 "remote": "a remote machine, which somebody else runs"}


def held(inv, name):
    """The workspace names the server holds; holding any is a barrier."""
    found = sorted(ws for ws, server in names.holders(inv.here, inv.wk_home).items() if server == name)
    if found:
        barrier("%s holds %s, and its disk is erased: remove each with `wk rm <ws>`; forced, the names are released" % (name, ", ".join(found)))
    return found


def release(inv, found):
    for ws in found:
        names.release(inv.here, inv.wk_home, ws)


def mac(inv, conf):
    name, user = conf.name, conf.get("user")
    if not user:
        die("%s's conf names no user for the line to give sudo to: set user=<the Mac's account> in machines/%s.conf" % (name, name))
    api_key, found = join.token(inv), held(inv, name)
    confirm("make a one-off key that joins %s to the tailnet once a person has erased it?" % name)
    release(inv, found)
    auth_key = join.key(inv, name, api_key)
    if auth_key:
        info("on %s, erased and set up with its conf's user, type this in Terminal; then: wk machine setup %s" % (name, name))
        print(join.line(auth_key, name, user))


def main(args, inv):
    conf = inv.fleet.get(args.server)
    name = conf.name
    if conf.kind in NOT_INSTALLED:
        die("%s is %s, and install puts an operating system on a server of yours" % (name, NOT_INSTALLED[conf.kind]))
    if conf.kind == "mac":
        if args.rehearse:
            die("a Mac is installed by a person, so there is nothing to rehearse: `wk machine install %s` prints its line" % name)
        return mac(inv, conf)
    if not conf.get("bmc"):
        die("%s has no BMC to be installed through: set bmc=<its BMC's address> in machines/%s.conf (`wk machine install -h` "
            "lists the other keys)" % (name, name))
    if args.rehearse:
        confirm("attach the install image to %s through its BMC at %s, in place of one an earlier run left? nothing boots" % (name, conf.get("bmc")))
        return ansible.play(inv, name, None, "install.yml", ["--skip-tags", "wipe"])
    found = held(inv, name)
    confirm("ERASE %s's disk and install Ubuntu on it, through its BMC at %s?" % (name, conf.get("bmc")))
    release(inv, found)
    rc = ansible.play(inv, name, None, "install.yml")
    if rc == 0 and not act.flags.dry_run:
        info("%s is installed and on the tailnet; converge it next: wk machine setup %s" % (name, name))
    return rc

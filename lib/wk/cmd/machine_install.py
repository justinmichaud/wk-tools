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

Mac: it erases nothing, and it is the whole instruction. It refuses, naming all that is missing, unless the controller
holds tailnet-api-key, mac/<mac>/password (the account's password, which the setup switches automatic login on with)
and the pinned Xcode's .xip in its cache. Asked once, it retires the tailnet's node of the Mac's name, the erased
system's, so the new one is not <mac>-1 (one still connected is a barrier: that Mac is not erased), makes a one-off
auth key good for 24 hours, and prints what a person does, in order: the erase, Setup Assistant with the conf's user,
the lock screen, then the one line typed in Terminal there, which is all of its standard output (sudo with no
password for that user, Homebrew, Tailscale, the join under its name), then `wk machine setup <mac>`, then the answer
to the Screen Recording panel the setup's task raises for pueued (the panels guard reads windows' images, and macOS asks
the consent of the task's pueued, which wk signs so that the answer outlives a pueue pin). Typed again it
makes another key. `--dry-run` reads the store and the tailnet and changes nothing.

A server holding workspace names is a barrier: forced, its names are released, since its disk is gone. A rehearsal
erases nothing and leaves them."""

from wk.api import names
from wk.core import act
from wk.core.act import barrier, confirm, die, info
from wk.core.conf import imaged
from wk.core.decl import CONTROLLER, Command, Opt
from wk.core.vars import VARS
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


STEPS = """installing %(name)s, in order (the line's key is good once, for %(hours)d hours; this again makes another):
    1. On %(name)s: Erase All Content and Settings (or a recovery reinstall).
    2. Setup Assistant: the account %(user)s, an administrator, its password the one given to `wk key set mac/%(name)s/password`;
       no Apple Account, FileVault off; Siri, analytics, Screen Time and Location Services declined.
    3. System Settings, Lock Screen: never require a password, never start the screen saver.
       System Settings, Battery, Charging: Charge Limit 80%% (it is on its charger for good; macOS has no command for it).
    4. On its charger, lid open.
    5. In Terminal there: the line below (it asks for the password once).
    6. Here, twice (the second changes nothing): wk machine setup %(name)s
    7. At %(name)s's screen: answer the panel pueued raised during the setup, Open System Settings, and switch pueued on in
       Privacy & Security, Screen & System Audio Recording (the panels guard reads windows' images). With no panel there: +,
       shift-command-G /Users/%(user)s/wk/pueue/pueued, Open, and pueued switched on.
    8. Here: wk machine check %(name)s, and again with --from <a workstation>; on %(name)s: wk doctor"""


def lacking(inv, name):
    """Refuse unless the controller holds all a Mac's install and first setup need. It returns the tailnet's API key."""
    secrets, cache = inv.secrets(), inv.wk_home + "/cache/"
    wants = (("tailnet-api-key", "the old node is retired and the join key made with it"),
             ("mac/%s/password" % name, "the account's password, which the setup switches automatic login on with"))
    missing = ["%s (%s): `wk key set %s`" % (key, why, key) for key, why in wants if not secrets.get(key)]
    if not inv.here.exists(cache + VARS["wk_xcode_xip"]):
        missing.append("%s (the setup installs Xcode from it): download it from https://developer.apple.com/download/all/ into %s"
                       % (VARS["wk_xcode_xip"], cache))
    if missing:
        die("the controller does not hold what installing %s needs:\n    %s" % (name, "\n    ".join(missing)))
    return secrets.get("tailnet-api-key")


def mac(inv, conf):
    name, user = conf.name, conf.get("user")
    if not user:
        die("%s's conf names no user for the line to give sudo to: set user=<the Mac's account> in machines/%s.conf" % (name, name))
    api_key, found = lacking(inv, name), held(inv, name)
    nodes = join.old_nodes(name, api_key)
    confirm("%smake a one-off key that joins %s to the tailnet once a person has erased it?"
            % ("retire the tailnet's node of %s as it was, and " % name if nodes else "", name))
    release(inv, found)
    join.retire(name, api_key, nodes)
    auth_key = join.key(inv, name, api_key)
    if auth_key:
        info(STEPS % {"name": name, "user": user, "hours": join.EXPIRY // 3600})
        print(join.line(auth_key, name, user))


def main(args, inv):
    conf = inv.fleet.get(args.server)
    name = conf.name
    if conf.kind == "board":
        die(imaged(conf))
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

"""Converge a server, the controller or a workstation with Ansible: ansible/site.yml, against the inventory of machines/*.conf.

It runs `ansible-playbook --limit <server>` and its exit code is ansible-playbook's. Every task is idempotent: a
second run reports changed=0, and killed anywhere and typed again, setup converges. `--stage <role>` runs one role
(wk, pueue, mirror, sdk, agents, credentials, xcode on a Mac; controller on the controller; wk, workstation on a workstation); `--dry-run` runs Ansible's check
mode with diffs. The server fetches exactly this checkout's commit, so uncommitted changes and an unpushed commit
are refused. Ansible logs the run to <wk home>/logs/site-<server>.log (ANSIBLE_LOG_PATH), anew each run; a run that
fails ends with that log's last 30 lines and its path. Nothing is installed with a package manager, and nothing
needs root: what a server must already have is asserted, and named when it is absent."""

from wk.core.act import die
from wk.core.conf import THE, imaged
from wk.core.decl import CONTROLLER, Command, Opt
from wk.provision import ansible

COMMAND = Command(on=CONTROLLER, takes=("server",), opts=(Opt("--stage", "run this role alone", "role"),))


def main(args, inv):
    conf = inv.fleet.get(args.server)
    if conf.kind == "remote":
        die("%s is %s, which somebody else runs: wk names it in a workstation's ssh config and sets nothing up there"
            % (conf.name, THE[conf.kind]))
    if conf.kind == "board":
        die(imaged(conf))
    roles = ansible.roles(inv)
    if args.stage not in [None] + roles:
        die("no stage named %s: the stages are %s" % (args.stage, ", ".join(roles)))
    ansible.given(inv)
    return ansible.play(inv, conf.name, args.stage)

"""Prove a server builds, runs and tests today's WebKit, end to end, with Ansible: ansible/check.yml.

It runs `ansible-playbook --limit <server> ansible/check.yml` and its exit code is ansible-playbook's. On the server,
as its login types it: `wk new check-<time>`, `wk build` of each check preset (jsc-release, and mac-release on a
Mac), `wk run` of a line in jsc, `wk ai claude` answering a prompt, an agent's shell refused a push and a person's
pushing as a dry run, git-webkit's setup of the checkout, `git pull` reaching GitHub's main, `wk test` of one JSC
stress test, and `wk rm` of the workspace however the run ends.
`--from <workstation>` types every step there instead, through ssh to the server, and adds the workstation's own:
`wk ls` names the workspace, `wk zed` would open it. `--dry-run` runs Ansible's check mode, which runs none of them."""

from wk.core.act import die
from wk.core.conf import THE
from wk.core.decl import CONTROLLER, Command, Opt
from wk.provision import ansible

COMMAND = Command(on=CONTROLLER, takes=("server",),
                  opts=(Opt("--from", "type every step on this workstation, through ssh, as the person there does", "workstation"),))


def main(args, inv):
    server = inv.fleet.server(args.server).name
    via = getattr(args, "from")
    if via is not None and inv.fleet.get(via).kind != "workstation":
        die("%s is %s, and a check is typed from a workstation" % (via, THE[inv.fleet.get(via).kind]))
    return ansible.play(inv, server, None, "check.yml", ["-e", "wk_check_from=" + via] if via else [])

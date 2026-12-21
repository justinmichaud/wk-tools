"""Provisioning is Ansible's (ansible/site.yml, and ansible/install.yml for a server's operating system). This is what
wk adds: the inventory, made of machines/*.conf, and the one command line that runs a playbook.

    ansible-playbook -i ansible/inventory.py [--limit <server>] [--tags <role>] [--check --diff] ansible/site.yml

ansible/inventory.py prints `wk machine inventory`, so the same line typed by hand runs the same playbook."""

import json
import os
import re
import shlex

from wk.agent import session
from wk.core import act
from wk.core.act import barrier, die, logged
from wk.core.errors import NEEDS_PERSON
from wk.core.machine import ALIVE
from wk.core.vars import VARS
from wk.creds import agent, human, injector, store
from wk import webkit
from wk.webkit import PROJECT
from wk.workspace import lifecycle

INSTALL = "sudo apt install ansible"
# Ansible dies when the login's locale is one this machine lacks, as a Mac's LANG is on Ubuntu.
LOCALE = {"LC_ALL": "C.UTF-8"}


def head(inv):
    """This checkout's commit, or "" when it has none."""
    return inv.here.run(["git", "-C", inv.root, "rev-parse", "HEAD"]).out.strip()


def websocat(home):
    """The pinned websocat in the controller's cache: install.yml runs it, the controller role fetches it."""
    return "%s/cache/websocat-%s/websocat" % (home, VARS["wk_websocat_version"])


# Every machine's Python is named, not discovered: a task delegated to another machine (the check's steps from a
# workstation) ran its async polls with the inventory host's discovered /usr/bin/python3.12, which the Debian
# workstation lacks, and the check waited for ever on a build that had ended (STATUS.md, 29 Nov).
PYTHON = "/usr/bin/python3"


def literals(conf):
    return {"wk_" + key: value for key, value in conf.values.items()}


def host(conf):
    """A conf as Ansible's variables: its kind and each of its literals, as wk_<key>; its user= is also Ansible's login,
    and the controller is this machine, reached without ssh."""
    return dict(literals(conf), wk_kind=conf.kind, **({"ansible_user": conf.get("user")} if conf.get("user") else {}),
                **({"ansible_connection": "local"} if conf.kind == "controller" else {}))


def inventory(inv):
    """What Ansible's script inventory plugin reads: a group per kind and each machine's variables. The controller's
    literals are every host's defaults; every machine's user= is every host's `wk_users`, and every shared machine's
    gateway= its `wk_gateways`, which the controller's and a workstation's ssh configs name. A remote machine is no
    host of Ansible's: it is in no group and has no variables, and `wk_remotes` holds what its conf says of ssh, for a
    workstation's ssh config. Nor is a board, which its image alone sets up. `wk_claude_start` is what a workstation's `claude` launcher starts Claude Code under,
    the line `wk ai claude` starts it under on a server, its paths under the host's own `wk_home`, which Ansible fills
    in; `wk_claude_direct` is what it starts it under when the injector at `wk_injector_url` does not answer, the same
    line with the injector's variables unset, whatever the shell it is typed in exports; `wk_claude_person` is what
    `claude-direct` starts it under: the person's own environment, logins and ssh agent kept, with no injector. `wk_logins` is each variable of a person's logins and the credential it holds, which a workstation's env.sh
    exports. `wk_checkout` is the git command lines `wk new` makes a checkout with, from a mirror under the host's
    `wk_home` into `wk_workstation_src`: a workstation's setup makes the person's own checkout with them, and then runs
    `wk_git_webkit_setup` there, what a person's first `wk enter` runs in a workspace."""
    fleet = inv.fleet
    hosts, controller = [c for c in fleet.machines() if c.kind not in ("remote", "board")], fleet.controller
    remotes = [c for c in fleet.machines() if c.kind == "remote"]
    groups = {kind: {"hosts": [c.name for c in hosts if c.kind == kind]} for kind in ("workstation", "controller", "linux", "mac")}
    shared = dict(literals(controller), wk_root=inv.root, wk_commit=head(inv), wk_project=PROJECT, wk_controller=controller.name,
                  wk_controller_home=inv.wk_home, wk_store=store.directory(inv.wk_home), wk_websocat=websocat(inv.wk_home),
                  wk_claude_placeholder=json.loads(injector.placeholder()), wk_claude_shell_env=agent.SHELL_ENV_TEXT,
                  wk_claude_start=session.env_line(session.claude_env(inv, "{{ wk_home }}")),
                  wk_claude_direct=["env"] + [w for var in sorted(agent.agent_env(inv)) for w in ("-u", var)] + session.env_line({"DISABLE_AUTOUPDATER": "1"})[1:],
                  wk_claude_person=["env"] + [w for var in sorted(agent.agent_env(inv)) for w in ("-u", var)] + ["DISABLE_AUTOUPDATER=1"],
                  wk_injector_url="http://%s:%d/" % (controller.name, agent.port(inv)), ansible_ssh_common_args=shlex.join(ALIVE),
                  ansible_python_interpreter=PYTHON,
                  wk_users={c.name: c.get("user") for c in hosts if c.kind != "workstation" and c.get("user")},
                  wk_gateways={c.name: c.gateway for c in hosts if c.gateway},
                  wk_remotes={c.name: {key: c.get(key) for key in ("user", "host", "gateway") if c.get(key)} for c in remotes},
                  wk_helpers=[list(pair) for pair in human.helpers()], wk_logins=[list(pair) for pair in human.env()],
                  wk_git_webkit_setup=webkit.SETUP_ARGV,
                  wk_checkout=lifecycle.checkout("{{ wk_home }}/git/" + PROJECT["mirror"], "{{ wk_workstation_src }}"))
    return dict(groups, all={"vars": shared}, _meta={"hostvars": {c.name: host(c) for c in hosts}})


def given(inv):
    """A machine is given a commit and nothing else: one it can fetch, with no change beside it."""
    sha = head(inv)
    if not sha:
        die("%s has no commit to give a machine: run wk from a clone of its repository" % inv.root)
    if inv.here.run(["git", "-C", inv.root, "status", "--porcelain"]).out.strip():
        barrier("this checkout has uncommitted changes, and a machine is given a commit and nothing else\n"
                "    commit or remove them: git -C %s status --short" % inv.root)
    if not inv.here.run(["git", "-C", inv.root, "branch", "--remotes", "--contains", sha]).out.strip():
        barrier("commit %s is on no remote branch, and a machine fetches its commit from %s\n    git -C %s push"
                % (sha[:12], VARS["wk_repo"], inv.root))


def roles(inv):
    """The playbook's roles. Each is tagged with its own name, which is what `--stage` names."""
    return sorted(os.listdir(os.path.join(inv.root, "ansible", "roles")))


# Ansible's own log line: "<date> <time> p=<pid> u=<user> n=ansible <LEVEL>| <what the terminal showed>" (ansible-core
# 2.20 on alce, 2026-12-03); a message's further lines are as they were.
LOGGED = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+ p=\d+ u=\S* n=\S+ ?\w*\| ?", re.M)


def log(inv, book, limit):
    """Where Ansible logs a run of `book` against `limit` (ANSIBLE_LOG_PATH): the last run's, each run starting it anew."""
    return "%s/logs/%s-%s.log" % (inv.wk_home, book.rsplit(".", 1)[0], limit or "all")


def play(inv, limit, tag, book="site.yml", more=()):
    """Run the playbook `book` against `limit` (None: every host), `tag` alone (None: every role), with `more`
    options; returns its exit code, 0. Under --dry-run it runs in Ansible's check mode, which changes nothing and
    prints what would. Ansible logs the run (log()); a run that fails ends the command with the end of that log and its
    path (PLAN.md, K6), its exit code ansible-playbook's."""
    here, files = inv.here, inv.root + "/ansible/"
    if not here.run(["ansible-playbook", "--version"], env=LOCALE).ok:
        die("this machine has no ansible-playbook, which is what provisions a server\n    %s" % INSTALL, NEEDS_PERSON)
    dry = act.flags.dry_run
    argv = (["ansible-playbook", "-i", files + "inventory.py"] + (["--limit", limit] if limit else []) + (["--tags", tag] if tag else [])
            + list(more) + (["--check", "--diff"] if dry else []) + [files + book])
    if dry:
        return here.run(argv, stream=True, env=LOCALE).rc
    path = log(inv, book, limit)
    here.write(path, "")
    rc = here.act(argv, stream=True, env=dict(LOCALE, ANSIBLE_LOG_PATH=path)).rc
    if rc:
        die(logged("ansible-playbook %s%s failed (exit %d); " % (book, " --limit " + limit if limit else "", rc),
                   LOGGED.sub("", here.read(path) or ""), path), rc)
    return rc

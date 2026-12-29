"""The lanes as one program: every real lane (the drivers, the pueue client, the agents, provisioning's front and rows)
typed over fake machines, for a Linux container server, a Mac, the controller and a workstation.
Only the machines as the playbook leaves them, the daemon behind pueue, the credentials and HTTP are
scripted."""

import os
import shlex
import unittest

from tests import ROOT, provision
from tests.credsworld import TOKEN, URL, Http, injector_says, login
from tests.pueue import LINUX, MAC, FakePueue, added
from tests.world import CONFS, World, clean
from wk import tasks, webkit, workspace
from wk.agent import session
from wk.creds import human
from wk.core.machine import Result
from wk.tasks import sizing
from wk.workspace import mirror
from wk.workspace.drivers import ENTER, GUARD, HANGUP, INSIDE, PACKAGED

HOME = "/home/u/wk"
WS = HOME + "/ws/x"
SRC, OUT = WS + "/src", WS + "/build"
MIRROR = HOME + "/git/WebKit.git"
# A checkout's config as `wk new` wires it, which the fake git writes at the clone.
WIRED = ('[remote "origin"]\n\turl = https://github.com/WebKit/WebKit.git\n[remote "fork"]\n\turl = https://github.com/justinmichaud/WebKit.git\n'
         '[remote "wpe"]\n\turl = https://github.com/WebPlatformForEmbedded/WPEWebKit.git\n'
         '[remote "forkwpe"]\n\turl = https://github.com/justinmichaud/WPEWebKit.git\n')
SECRETS = HOME + "/secrets"
PUEUE = "%s/cache/pueue-4.0.5/pueue --config %s/pueue/pueue.yml" % (HOME, HOME)
IMAGE = __import__("wk.webkit", fromlist=["PROJECT"]).PROJECT["sdk_image"]     # the pin, wherever it moves
ANSWERS = {("GET", "http://vault:3128/"): injector_says()}
PLAYBOOK = "[vault] ansible-playbook -i %s/ansible/inventory.py" % ROOT
SITE = " %s/ansible/site.yml" % ROOT
CLAUDE_ENV = {"CLAUDE_ENV_FILE": HOME + "/claude-env.sh", "CLAUDE_SECURESTORAGE_CONFIG_DIR": HOME + "/claude-login", "DISABLE_AUTOUPDATER": "1", "HTTPS_PROXY": "http://vault:3128",
              "NODE_EXTRA_CA_CERTS": HOME + "/injector-ca.pem", "https_proxy": "http://vault:3128"}
CLAUDE = session.claude_bin(HOME)
PLACEHOLDER, CA = HOME + "/claude-login/.credentials.json", HOME + "/injector-ca.pem"
DELIVERED = {SECRETS + "/env.sh": "-rw-r--r--", HOME + "/claude-env.sh": "-rw-r--r--",
             "/home/u/.pi/agent/models.json": "-rw-------"}


def inside(w, name, inner):
    """What a command run in a workspace on `name` answers: the sizing probe."""
    return (MAC if w.confs[name].kind == "mac" else LINUX) if inner == sizing.PROBE else None


def machine(w, name):
    """The server `name` as the playbook leaves it: each role's files (a path `ls -ld` is asked about holds the mode it
    prints), and each tool answering from the fake's files, as the real one answers from its disk."""
    m, kind = w.machines[name], w.confs[name].kind
    f = m.files
    provision.server(m)
    provision.provisioned(m)
    w.pueue[name] = daemon = FakePueue(m, w.clock)
    daemon.save(dict(daemon.state, groups=dict(daemon.state["groups"], build={"status": "Running", "parallel_tasks": 1})))
    f.update({HOME + "/cache/pueue-4.0.5/pueue": "", HOME + "/cache/pueue-4.0.5/pueued": "", MIRROR + "/HEAD": "ref: refs/heads/main\n",
              MIRROR + "/config": mirror.CONFIG, MIRROR + "/refs/heads/main": "5e1f\n", CLAUDE: "claude", session.pi_bin(HOME): "pi",
              session.node_bin(HOME) + "/node": "node",
              "/home/u/.claude/CLAUDE.md": "", "/home/u/.claude/settings.json": "{}", PLACEHOLDER: "-rw-------", CA: "-rw-r--r--"})
    f.update(DELIVERED)
    m.on(("id", "-un"), "u\n")
    m.on(("git", "clone"), lambda call: (f.update({call.argv[-1] + "/.git/HEAD": "ref: refs/heads/main\n", call.argv[-1] + "/.git/config": WIRED}),
                                         clean(m, call.argv[-1])) and None)
    m.on(tuple(human.git()) + ("clone",),
         lambda call: (f.update({call.argv[-1] + "/.git/HEAD": "ref: refs/heads/main\n",
                                 call.argv[-1] + "/.git/config": '[remote "origin"]\n\turl = %s\n' % call.argv[-2]}), clean(m, call.argv[-1])) and None)
    m.on(("git", "-C", MIRROR, "rev-parse"), lambda call: Result(0 if MIRROR + "/refs/heads/main" in f else 1))
    m.on(("sh", "-c", 'cd "$0" && exec "$@"'), lambda call: inside(w, name, list(call.argv[4:])))
    if kind == "mac":
        provision.mac(m)
    if kind == "linux":
        f["/etc/subuid"] = f["/etc/subgid"] = "u:165536:65536\n"
        f["/podman/image"] = IMAGE
        f[HOME + "/limits"] = "memory_mb 120320\ncores 80\n"
        m.on(("podman", "--version"), "podman version 5.4.0\n")
        m.on(("podman", "image", "exists"), lambda call: Result(0 if "/podman/image" in f else 1))
        m.on(("podman", "container", "exists"), lambda call: Result(0 if "/podman/" + call.argv[3] in f else 1))
        m.on(("podman", "container", "inspect"), lambda call: f["/podman/" + call.argv[5]])
        m.on(("podman", "rm"), lambda call: f.pop("/podman/" + call.argv[4], None) and None)
        m.on(("podman", "update"), "")
        f[SDK + "/.wkdev-sdk-root"] = ""
        m.on(("env", "WKDEV_SDK=" + SDK), lambda call: upstream(w, name, call))


def upstream(w, name, call):
    """The SDK's scripts as they act: wkdev-create makes the container, labelled with the home it was given, and
    wkdev-enter runs what follows its `--` there."""
    script = call.argv[2].rsplit("/", 1)[1]
    if script == "wkdev-create":
        w.machines[name].files["/podman/" + call.argv[call.argv.index("--name") + 1]] = call.argv[call.argv.index("--home") + 1] + "\n"
        return None
    inner = list(call.argv[call.argv.index("--") + 1:])
    return inside(w, name, inner[4:] if inner[:4] == ["sh", "-c", PACKAGED, "wk-packages"] else inner)


def world():
    """The fleet as `wk machine setup` leaves each server: the controller's checkout is clean and pushed, and it holds
    every credential."""
    w = World(confs=dict(CONFS, vault="kind=controller\nlitellm_url=%s" % URL), seams={"driver": workspace.driver, "tasks": tasks.tasks})
    w.pueue = {}
    vault = w.machines["vault"]
    provision.checkout(vault)
    provision.controller(vault)
    vault.on(("ansible-playbook", "-i"), "")
    vault.on(("ls", "-ld"), "drwx------ 2 u u 64 Nov 22 16:07 %s\n" % SECRETS)
    for name in ("lin", "mac", "box"):
        machine(w, name)
    w.secrets.values.update({"github-user": "me", "github-token": TOKEN, "bugzilla-user": "me@example.test", "bugzilla-password": "pw",
                             "litellm-key": "sk-1", "claude-login": login()})
    return w


SDK = HOME + "/cache/webkit-container-sdk-" + IMAGE.rsplit(":", 1)[1]
WKDEV_ENTER = ["env", "WKDEV_SDK=" + SDK, SDK + "/scripts/host-only/wkdev-enter", "--quiet", "--exec", "--name", "wk-x"]
FLAGS = ["--additional-flags", "--workdir %s --env WK_WORKSPACE=x" % SRC, "--"]
PKG = ["sh", "-c", PACKAGED, "wk-packages"]       # what the image lacks, checked before every command in a container
PODMAN, PLAIN = WKDEV_ENTER + ["--no-tty"] + FLAGS + PKG, ["sh", "-c", 'cd "$0" && exec "$@"', SRC]
EXEC = {"lin": PODMAN, "mac": PLAIN, "box": PLAIN}
EXEC_TTY = dict(EXEC, lin=["sh", "-c", HANGUP, "wk-x", "WK_SESSION=%d" % os.getpid()] + WKDEV_ENTER
                + [FLAGS[0], FLAGS[1] + " --env WK_SESSION=%d" % os.getpid(), FLAGS[2]] + PKG)
TASK = dict(EXEC, lin=PODMAN + ["sh", "-c", GUARD, "wk-task"])      # a task's command ends with its wkdev-enter
RUN = "\n".join([("[%s] env WKDEV_SDK={s} {s}/scripts/host-only/wkdev-create --name wk-x --home /home/u --shared-dir {h} --shell /bin/bash "
                   "--no-pull").format(s=SDK, h=HOME),
                  "[%s] podman update --memory=120320m --memory-swap=120320m --cpus=80 wk-x",
                  "[%s] " + shlex.join(WKDEV_ENTER + ["--no-tty", "--max-retries", "30"] + FLAGS + ["true"])])
MODE = ["--dangerously-skip-permissions"]
JSPI, JSPI_HTTPS = "git@github.com:justinmichaud/jspi-tests.git", "https://github.com/justinmichaud/jspi-tests.git"
RECORD = {"lin": ["sh", "-c", webkit.RECORD, OUT + "/JSCOnly/Release/wk-built", "jsc-release", webkit.configuration(webkit.resolve("jsc-release", "linux"), HOME, OUT),
                  webkit.PATCHES, webkit.patches(webkit.resolve("jsc-release", "linux"))],
          "mac": ["sh", "-c", webkit.RECORD, OUT + "/cmake-mac/Release/wk-built", "jsc-release", webkit.configuration(webkit.resolve("jsc-release", "mac"), HOME, OUT),
                  webkit.PATCHES, webkit.patches(webkit.resolve("jsc-release", "linux"))]}
BUILD = {name: RECORD[name] + argv for name, argv in (("lin", ["env", "CC=clang"]), ("mac", ["env", webkit.mac_path(HOME), "CCACHE_DIR=" + OUT + "/ccache"]))}


class EndToEnd(unittest.TestCase):
    def setUp(self):
        patch = Http(ANSWERS).patch()
        patch.start()
        self.addCleanup(patch.stop)

    def ok(self, run, code=0):
        self.assertEqual(run.code, code, run.err + run.out)
        return run

    def played(self, run, words):
        """The command was one ansible-playbook, after the questions the front asks first, and the log it starts anew."""
        log = "[vault] write /home/u/wk/logs/site-%s.log" % words.split("--limit ")[1].split()[0]
        self.assertEqual((run.effects, [line for line in run.calls if line.startswith(PLAYBOOK)]), ([log, PLAYBOOK + words + SITE], [PLAYBOOK + words + SITE]))

    def started(self, w, name):
        """`wk new x`, a detached build and its status, on the server `name`; returns the build's line."""
        made = self.ok(w.wk("new", "x", on=name))
        self.assertEqual(made.effects[:5], ["[vault] PUT /ws/x", "[%s] lock %s/.making" % (name, WS), "[%s] git -C %s fetch --multiple --prune --jobs=4 origin wpe fork forkwpe" % (name, MIRROR),
                                            "[%s] git -C %s symbolic-ref HEAD refs/heads/main" % (name, MIRROR),
                                            "[%s] git clone --no-tags -c fetch.writeCommitGraph=false -c gc.writeCommitGraph=false -c checkout.workers=0 "
                                            "-c 'remote.origin.fetch=+refs/remotes/*:refs/remotes/*' %s %s" % (name, MIRROR, SRC)])
        self.assertEqual(made.effects[14:], ["[%s] mkdir -p %s" % (name, OUT)] + (RUN.replace("%s", name).split("\n") if w.confs[name].driver == "container" else [])
                         + ["[%s] write %s/.ready" % (name, WS)])
        self.assertEqual(self.ok(w.wk("ls")).out.split(), ["x", name])
        self.assertEqual(self.ok(w.wk("ls", on=name)).out.split(), ["x", name, w.confs[name].driver, "ready", "https://github.com/WebKit/WebKit.git"])
        built = self.ok(w.wk("build", "x", "jsc-release", "--detach", on=name))
        self.assertIn("%s add --print-task-id --group build --label x:build:jsc-release " % PUEUE, built.effects[-1])
        self.assertIn("[%s] write %s/.clangd" % (name, SRC), built.effects)     # clangd reads this build's compilation database
        line = added(w, name)[0]
        self.assertEqual(line[:len(TASK[name]) + len(BUILD[name])], TASK[name] + BUILD[name])
        status = self.ok(w.wk("status", "x", on=name), 2)
        self.assertEqual(status.out, "x:build:jsc-release            running  0m00s\n")
        return line

    def agent(self, w, name):
        """`wk ai claude x`: started in the login shell `wk enter` opens, with the injector's environment."""
        run = self.ok(w.wk("ai", "claude", "x", tty=True, on=name))
        inner = ["env"] + [w for var in session.unset() for w in ("-u", var)] + ["WK_AGENT=claude", "WK_WORKSPACE=x"] + ["%s=%s" % kv for kv in sorted(CLAUDE_ENV.items())] + [CLAUDE] + MODE + ["--remote-control", "x"]
        entered = ["sh", "-c", ENTER, SRC, SECRETS + "/env.sh", "-c", shlex.join(inner)]
        start = EXEC_TTY[name] + ["env", "SHELL=/bin/bash"] + entered if name == "lin" else ["env", "WK_WORKSPACE=x"] + entered
        self.assertEqual(run.effects, ["[%s] write /home/u/.claude.json" % name, "[%s] %s" % (name, shlex.join(start))])
        return run


class TestProvisioning(EndToEnd):
    def test_setup_of_any_server_is_one_ansible_playbook_limited_to_it(self):
        w = world()
        for name in ("vault", "lin", "mac"):
            self.played(self.ok(w.wk("machine", "setup", name, on="vault")), " --limit " + name)

    def test_a_dry_run_of_setup_is_ansibles_check_mode_and_no_effect_of_wks(self):
        w = world()
        before = w.state()
        dry = self.ok(w.wk("--dry-run", "machine", "setup", "lin", on="vault"))
        self.assertEqual((dry.effects, dry.plan, w.state()), ([], [], before))
        self.assertIn(PLAYBOOK + " --limit lin --check --diff" + SITE, dry.calls)

    def test_delivering_the_credentials_is_the_credentials_stage_of_setup(self):
        self.played(self.ok(world().wk("machine", "setup", "lin", "--stage", "credentials", on="vault")), " --limit lin --tags credentials")


class TestYourServers(EndToEnd):
    def journey(self, name, removed):
        w = world()
        self.started(w, name)
        self.assertEqual(self.agent(w, name).err, "==> starting claude in x\n")
        for on in (name, "vault"):
            doctor = self.ok(w.wk("doctor", on=on))
            self.assertEqual([line for line in doctor.out.splitlines() if not line.startswith(" ")], [on])
            # The build runs, which a benchmark waits for: the one row that is not ok, and not missing.
            self.assertEqual([line for line in doctor.out.splitlines() if line.startswith(" ") and not line.startswith("  ok  ")],
                             [] if on == "vault" else ["  waits    other tasks    x:build:jsc-release running",
                                                       "           fix: wait for them: `wk status` on %s lists them" % on])
        # The fake git-webkit sets nothing up: here is the checkout as a person's first `wk enter` leaves it.
        w.machines[name].files[SRC + "/.git/config"] = WIRED + "[webkitscmpy]\n\tsetup = true\n"
        self.assertEqual(self.ok(w.wk("doctor", "x", on=name)).out, "x (workspace on %s)\n  ok       remotes\n  ok       git-webkit\n"
                         "  ok       workspace      ready\n" % name)
        self.assertIn("error: workspace x has a running task (x:build:jsc-release)", self.ok(w.wk("rm", "x", "--yes", on=name), 2).err)
        self.ok(w.wk("build", "x", "--kill", on=name))
        # The killed build stays in pueue's list for the rest guard (K11), until wk gc after the rest.
        self.assertEqual(self.ok(w.wk("rm", "x", "--yes", on=name)).effects, ["[%s] remove %s/.ready" % (name, WS)] + removed
                         + ["[%s] remove %s" % (name, WS), "[%s] write /home/u/.claude.json" % name, "[vault] DELETE /ws/x"])
        self.assertNotIn(SRC, w.machines[name].read("/home/u/.claude.json"))
        self.assertEqual(self.ok(w.wk("ls")).out, "")
        gc = self.ok(w.wk("gc", on=name))
        self.assertEqual((gc.out, gc.effects), ("nothing to reclaim\n", []))
        w.clock.sleep(15 * 60)
        self.assertEqual(self.ok(w.wk("gc", "--yes", on=name)).effects, ["[%s] %s remove 0" % (name, PUEUE)])
        w.machines[name].files[HOME + "/cache/pueue-3.4.1"] = "old"
        self.assertEqual(self.ok(w.wk("gc", "--yes", on=name)).effects, ["[%s] remove %s/cache/pueue-3.4.1" % (name, HOME)])

    def test_a_linux_server_from_provisioned_to_a_build_and_an_agent_in_its_container_and_back(self):
        self.journey("lin", ["[lin] podman rm --force --ignore wk-x"])

    def test_a_mac_server_from_provisioned_to_a_build_and_an_agent_in_its_checkout_and_back(self):
        self.journey("mac", [])

    def another(self, name, removed):
        """A workspace of another repository, from the workstation: made, listed, entered, given an agent, and removed, on
        the server's real driver; what is WebKit's refuses it or leaves it alone."""
        w = world()
        made = self.ok(w.wk("--on", name, "new", "x", JSPI))
        self.assertEqual(made.effects, ["[vault] PUT /ws/x", "[vault] POST /logins", "[%s] lock %s/.making" % (name, WS),
                                        "[%s] %s clone %s %s" % (name, shlex.join(human.git()), JSPI, SRC),
                                        "[%s] mkdir -p %s" % (name, OUT)] + (RUN.replace("%s", name).split("\n") if w.confs[name].driver == "container" else [])
                         + ["[%s] write %s/.ready" % (name, WS)])
        self.assertEqual(self.ok(w.wk("ls", on=name)).out.split(), ["x", name, w.confs[name].driver, "ready", JSPI])
        for words in (["build", "x", "jsc-release", "--detach"], ["run", "x", "--", "-e", "1"], ["test", "x"]):
            self.assertIn("is for WebKit's alone: `wk enter x -- <command>`", self.ok(w.wk(*words, on=name), 1).err)
        self.assertEqual(self.ok(w.wk("build", "x", "jsc-release"), 1).effects, [])
        self.assertEqual((added(w, name), self.ok(w.wk("status", "x", on=name)).out), ([], ""))
        entered = self.ok(w.wk("enter", "x", "--", "make", on=name))
        self.assertEqual((len(entered.effects), entered.effects[0], entered.effects[1].endswith(" -c make")), (2, "[vault] POST /logins", True), entered.effects)
        self.assertEqual(self.agent(w, name).err, "==> starting claude in x\n")
        self.assertEqual(self.ok(w.wk("doctor", "x", on=name)).out, "x (workspace on %s)\n  ok       workspace      ready\n" % name)
        self.assertEqual(self.ok(w.wk("sync", "x")).effects, ["[vault] POST /logins", "[%s] %s -C %s fetch --all --prune --jobs=4" % (name, shlex.join(human.git()), SRC)])
        host = "wk-x." + name if w.confs[name].driver == "container" else name     # the container by its own name, a Mac itself
        self.assertEqual(self.ok(w.wk("zed", "x")).effects, ["[desk] zed ssh://%s%s" % (host, SRC)])
        self.assertEqual(self.ok(w.wk("rm", "x", "--yes")).effects, ["[%s] remove %s/.ready" % (name, WS)] + removed
                         + ["[%s] remove %s" % (name, WS), "[%s] write /home/u/.claude.json" % name, "[vault] DELETE /ws/x"])
        self.assertEqual((self.ok(w.wk("ls")).out, self.ok(w.wk("gc", on=name)).out), ("", "nothing to reclaim\n"))

    def test_a_workspace_of_another_repository_on_a_linux_server_from_the_workstation_and_back(self):
        self.another("lin", ["[lin] podman rm --force --ignore wk-x"])

    def test_a_workspace_of_another_repository_on_a_mac_server_from_the_workstation_and_back(self):
        self.another("mac", [])

    def test_the_controller_holds_no_workspace_and_reports_its_secrets_the_injector_and_its_tools(self):
        w = world()
        self.assertEqual(self.ok(w.wk("new", "x", on="vault"), 1).err, 'error: no server holds a workspace named x: `wk ls` lists them, and `--on <server>` says where to make one (box, lin, mac)\n')
        self.assertEqual([line.split()[1] for line in self.ok(w.wk("doctor", on="vault")).out.splitlines()[1:]],
                         ["api", "secrets", "injector", "ssh", "host", "git", "tailscale", "ansible", "xorriso", "qemu-nbd", "websocat", "claude"])

    def test_the_workstation_lists_every_workspace_the_controller_holds_and_opens_one_in_zed(self):
        w = world()
        self.ok(w.wk("new", "x", on="mac"))
        self.assertEqual(self.ok(w.wk("ls")).out.split(), ["x", "mac"])
        self.assertIn("error: workspace x is mac's", self.ok(w.wk("new", "x", on="lin"), 1).err)
        self.assertEqual(self.ok(w.wk("zed", "x")).effects, ["[desk] zed ssh://mac%s" % SRC])

    def test_wk_typed_inside_the_container_queues_a_build_the_servers_daemon_starts(self):
        w = world()
        self.ok(w.wk("new", "x", on="lin"))
        w.machines["lin"].files[INSIDE] = ""
        run = self.ok(w.wk("build", "x", "jsc-release", "--detach", on="lin", env={"WK_WORKSPACE": "x"}))
        self.assertEqual([call.split(" 'if ")[0] for call in run.calls
                          if ("wkdev-enter" in call.split(" add ")[0] or "sh -c" in call) and " add --print-task-id " not in call],
                         ["[lin] sh -c 'cd \"$0\" && exec \"$@\"' %s sh -c" % SRC])
        self.assertEqual(added(w, "lin")[0][:len(TASK["lin"])], TASK["lin"])

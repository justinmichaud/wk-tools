"""A World: fake machines, a fake clock and a fleet, into which a test types a command.

    w = World()                              # desk (workstation), lin (linux), mac, box (mac), vault (controller)
    w.workspace("x", on="lin")               # lin now holds x: its files, and its driver's part made
    r = w.wk("build", "x", "jsc-release", on="lin")    # typed on the server `lin`
    r.code, r.out, r.err                     # exit code and the two streams
    r.calls                                  # every command and effect, in order: "[lin] git fetch"; "[vault] PUT /ws/x" is a
                                             # request to the controller's API, which the world's controller answers
    r.effects                                # the state changes among them
    r.plan                                   # what a --dry-run said it would do, in the same words as r.effects
    w.machines["lin"].files                  # final state; w.state() is all of it, for comparing two worlds
    w.wk("status", on="lin")                 # typed on a server instead
    w.clock, w.tasks("lin"), w.secrets, w.made   # the other fakes

World(here=, confs={name: conf text}, commands=[extra packages of command modules], seams={"tasks": factory})."""

import contextlib
import dataclasses
import io
import json
import urllib.parse
from unittest import mock

import wk.cmd
from tests import ROOT
from wk.api import client, server
from wk.bench import guards, run
from wk.core import act, conf, dispatch, fakes, seams
from wk.core.vars import VARS
from wk.core.fleet import Fleet
from wk.core.inv import Inv
from wk.core.machine import Result
from wk.creds import human, net, rules

CONFS = {"desk": "kind=workstation", "lin": "kind=linux", "mac": "kind=mac", "box": "kind=mac", "vault": "kind=controller"}
# The person's ssh agent where they type, which holds the git hosts' key; and the one wk's line forwards to a server.
PERSON_AGENT, FORWARDED_AGENT = "/tmp/ssh-person/agent.1", "/tmp/ssh-forwarded/agent.2"
GIT_KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIwkgit wk git"
DF = "Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/sda1 900000000 100 %d 1%% /\n"


def clean(machine, src):
    """Script git for the checkout `src`: a tree with nothing to commit and no commit of its own, until a test scripts another."""
    for words in ("status", "log"):
        machine.on(("git", "-C", src, words), "")


class Stdin(io.StringIO):
    def __init__(self, text, tty):
        super().__init__(text)
        self.tty = tty

    def isatty(self):
        return self.tty


@dataclasses.dataclass
class Run:
    code: int
    out: str
    err: str
    calls: list
    effects: list
    plan: list


class World:
    def __init__(self, here="desk", confs=CONFS, commands=(), seams=None):
        self.here, self.journal, self.clock = here, fakes.Journal(), fakes.FakeClock()
        self.confs = {name: conf.parse(name, text) for name, text in confs.items()}
        self.machines = {name: fakes.Fake(name, self.journal) for name in confs}
        self.commands = dict(dispatch.discover(wk.cmd))
        for package in commands:
            self.commands.update(dispatch.discover(package))
        self.secrets, self.made = fakes.FakeSecrets(self.journal), set()
        self._tasks = {name: fakes.FakeTasks(machine, self.clock, self.journal) for name, machine in self.machines.items()}
        self.seams = {"driver": lambda inv, kind, machine: fakes.FakeDriver(kind, machine, self.journal, self.made),
                      "tasks": lambda inv, machine: self.tasks(machine.name), "secrets": lambda inv: self.secrets}
        self.seams.update(seams or {})
        for name, machine in self.machines.items():
            machine.on(("wk",), lambda call, name=name: self._far(name, call))
            machine.on(("ps", "-A", "-o", "pid=,args="), "")      # no agent session runs
            machine.on(("df", "-Pk"), DF % (100 * 2 ** 20))        # 100 GB free wherever a build or the doctor asks
            machine.on(("tailscale", "ip", "-4"), lambda call: call.argv[-1] + "\n")     # a node's address is its name
            machine.on(("getent", "hosts"), lambda call: "%s %s.ts.net\n" % (call.argv[-1], call.argv[-1]))     # the resolver's answer, in a container
            machine.on(("tailscale", "whois", "--json"), lambda call: json.dumps({"Node": {"Name": call.argv[-1] + ".tail.ts.net."}}))
            # An ssh agent signs with the git hosts' key alone; the controller verifies what it signed.
            machine.on(("sh", "-c", human.SIGN), lambda call: Result(0, "signed %s by %s\n" % (call.argv[5], call.argv[6]))
                       if call.argv[4] in (PERSON_AGENT, FORWARDED_AGENT) and call.argv[6] == GIT_KEY else Result(255, "", "no private key found"))
            machine.on(("sh", "-c", human.VERIFY), lambda call: Result(0 if call.argv[5].strip() == "signed %s by %s" % (call.input, call.argv[4]) else 255))
        for name in [c.name for c in self.confs.values() if c.kind == "controller"]:
            self.machines[name].files["%s/.ssh/%s.pub" % (self.machines[name].home, rules.SSH_KEY_FILE)] = GIT_KEY + "\n"

    def reserve(self, name, on):
        """The controller's record says `on` holds the name."""
        for controller in [c.name for c in self.confs.values() if c.kind == "controller"]:
            self.machines[controller].files["/home/u/wk/ws/" + name] = on

    def tasks(self, name):
        return self._tasks[name]

    def workspace(self, name, on="lin", state=seams.READY, origin="https://github.com/WebKit/WebKit.git"):
        """The files of a ready workspace, or of a broken one: a checkout with no `.ready`; and its name reserved. It is
        WebKit's, set up by git-webkit, unless `origin` names another repository's address."""
        path = "/home/u/wk/ws/" + name
        self.reserve(name, on)
        self.machines[on].files[path + "/src/.git/HEAD"] = "ref: refs/heads/main\n"
        self.machines[on].files[path + "/src/.git/config"] = '[core]\n\tbare = false\n[remote "origin"]\n\turl = %s\n[webkitscmpy]\n\tsetup = true\n' % origin
        clean(self.machines[on], path + "/src")
        if state == seams.READY:
            self.machines[on].files[path + "/.ready"] = ""
            self.made.add((on, name))
        return seams.Workspace(name, on, path, self.confs[on].driver, state)

    def state(self):
        return {"files": {n: dict(m.files) for n, m in self.machines.items()},
                "tasks": {n: t.status() for n, t in self._tasks.items()},
                "secrets": dict(self.secrets.values), "made": set(self.made)}

    def inv(self, on, env=None, stdin=None, stdout=None):
        fleet = Fleet(lambda: self.confs, on, self.machines.get, self.machines.get(on))
        return Inv(ROOT, env or {}, fleet, self.clock, stdin, self.commands, self.seams, stdout=stdout or stdin)

    def _type(self, words, on, env, stdin, stdout=None):
        out, err, flags = io.StringIO(), io.StringIO(), act.flags
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.object(net, "request", self._api(on)):
                code = dispatch.main(list(words), self.inv(on, env, stdin, stdout))
        finally:
            act.begin(flags)
        return code, out.getvalue(), err.getvalue()

    def _api(self, caller):
        """net.request, with the controller's API answered by this world's controller as `wk serve` there would, for a
        request from `caller` (the fake whois names a node by its address). A request is one effect or read of the
        controller's; what serving it does there is not journalled. Any other URL goes on to the net.request before."""
        before = net.request
        controller = next((c.name for c in self.confs.values() if c.kind == "controller"), None)
        base = controller and "http://%s:%d/" % (controller, client.port(self.confs[controller]))

        def request(method, url, headers=None, body=None, timeout=net.TIMEOUT, **how):
            who = None
            if controller and self.confs[caller].gateway and url == "http://127.0.0.1:%d/" % VARS["wk_injector_port"]:
                # The injector through the tunnel's forward on a shared machine's loopback: a plain request is answered
                # with its banner.
                if self.machines[controller].down:
                    raise net.NoAnswer("ConnectionRefusedError: [Errno 111] Connection refused")
                self.journal.read(controller, "injector %s /" % method)
                from tests.credsworld import injector_says      # which imports this module
                return injector_says()
            if url.startswith("http+unix://"):
                # A shared machine's tunnel socket: there only when its conf says gateway=, and its asker is that machine.
                where, _, rest = url[len("http+unix://"):].partition("/")
                if not (controller and self.confs[caller].gateway and urllib.parse.unquote(where) == "/home/u/wk/run/api.sock"):
                    raise net.NoAnswer("FileNotFoundError: no socket at %s" % urllib.parse.unquote(where))
                path, who = "/" + rest, self.confs[caller]
            elif not base or not url.startswith(base):
                return before(method, url, headers, body, timeout, **how)
            else:
                path = url[len(base) - 1:]
            if self.machines[controller].down:
                raise net.NoAnswer("the fake is down")
            (self.journal.read if method == "GET" else self.journal.effect)(controller, "%s %s" % (method, path))
            flags, self.journal.muted = act.flags, self.journal.muted + 1
            act.begin(act.Flags())
            try:
                with contextlib.redirect_stderr(io.StringIO()):
                    status, doc = server.answer(self.inv(controller), method, path, caller, who, body or b"")
            finally:
                act.begin(flags)
                self.journal.muted -= 1
            return status, json.dumps(doc).encode()
        return request

    def proof(self, who):
        """The body of a POST /logins that `who` (a machine's name) sends from a person's session: a challenge the
        controller made for it, signed by the person's ssh agent."""
        controller = next(c.name for c in self.confs.values() if c.kind == "controller")
        made = server.answer(self.inv(controller), "GET", "/challenge", who)[1]["challenge"]
        return json.dumps({"challenge": made, "signature": "signed %s by %s\n" % (made, GIT_KEY)}).encode()

    def _far(self, name, call):
        env = dict(call.env or {}, **({"SSH_AUTH_SOCK": FORWARDED_AGENT} if call.agent else {}))
        return Result(*self._type(call.argv[1:], name, env, Stdin(call.input or "", call.tty)))

    def wk(self, *words, on=None, stdin="", tty=False, env=None, piped=False):
        """`tty`: typed on a terminal. `piped`: its output goes to a pipe or a file all the same."""
        mark = len(self.journal.entries)
        # A person types with their ssh agent; a test that names the environment names all of it.
        code, out, err = self._type(words, on or self.here, {"SSH_AUTH_SOCK": PERSON_AGENT} if env is None else env, Stdin(stdin, tty), Stdin("", tty and not piped))
        entries = self.journal.entries[mark:]
        return Run(code, out, err, [line for line, _ in entries], [line for line, changed in entries if changed],
                   [line[len("would: "):] for line in err.splitlines() if line.startswith("would: ")])


# A display's EDID whose preferred mode is CEA's 1920x1080 at 60 Hz: the header, then the first detailed timing at byte 54
# (148.5 MHz; 1920 + 280 pixels, 1080 + 45 lines).
EDID = b"\x00\xff\xff\xff\xff\xff\xff\x00" + bytes(46) + bytes([0x02, 0x3A, 0x80, 0x18, 0x71, 0x38, 0x2D, 0x40]) + bytes(66)
BUSYBOX_TOP = "  PID  PPID USER     STAT   VSZ %VSZ CPU %CPU COMMAND\n"


class Board:
    """A bench board's answers to its guards' reads (lib/wk/bench/guards.py), as a Pi 5 up on its bench image gives them,
    each from a field a test may change; the guards' fixes and restores change them as the real commands would. `top` is
    the processes' lines of top's screens (BusyBox's), `dmesg` the kernel's lines after boot, `uptime` its seconds."""

    def __init__(self, machine, target="rpi5-64bits-mesa", khz=2400000):
        self.m, g = machine, guards
        self.governor, self.floor, self.top_khz, self.hz = "performance", 1500000, khz, khz * 1000
        self.throttled, self.temp, self.chronyd, self.top, self.socket = 0, 45.0, "active", "", True
        self.uptime, self.dmesg = 600.0, ["[    1.000000] Booting Linux on physical CPU 0x0", "[    9.000000] brcmfmac: Firmware: BCM4345/6"]
        machine.files[g.VERSION] = target + " 0123456789abcdef0123456789abcdef\n"
        # The system the board runs (wk-ab.sh, K21b-21): slot a, unless a test says otherwise.
        self.slot = "a"
        machine.on(tuple(run.wk_ab("slot")), lambda call: self.slot + "\n")
        machine.files["/proc/swaps"] = "Filename\t\t\t\tType\t\tSize\t\tUsed\t\tPriority\n"
        machine.files["/proc/meminfo"] = "MemTotal:       16384000 kB\nMemFree:        15000000 kB\nMemAvailable:   15500000 kB\n"
        machine.on(("sh", "-c", g.RUNNING), lambda call: "read\n")
        machine.on(("sh", "-c", g.CPUFREQ), lambda call: "".join("/sys/devices/system/cpu/cpu%d %s %d %d\n" % (i, self.governor, self.floor, self.top_khz)
                                                                 for i in range(4)) + "frequency(0)=%d\n" % self.hz)
        machine.on(("sh", "-c", g.CPUFREQ_FIX), lambda call: self.set(floor=self.top_khz) or "performance, the floor at %d kHz\n" % self.floor)
        machine.on(("sh", "-c", g.CPUFREQ_RESTORE), lambda call: self.set(floor=1500000) or "the floor back at 1500000 kHz\n")
        machine.on(tuple(g.THROTTLED), lambda call: "throttled=%#x\n" % self.throttled)
        machine.on(tuple(g.TEMPERATURE), lambda call: "temp=%.1f'C\n" % self.temp)
        machine.on(tuple(g.CHRONYD), lambda call: Result(0 if self.chronyd == "active" else 3, self.chronyd + "\n"))
        machine.on(tuple(g.CHRONYD_FIX), lambda call: self.set(chronyd="inactive") or "synchronised, chronyd stopped\n")
        machine.on(tuple(g.CHRONYD_RESTORE), lambda call: self.set(chronyd="active") or "chronyd started\n")
        machine.on(tuple(g.PROCESSES_FIX), "killed 0\n")
        machine.on(tuple(g.BOARD_TOP), lambda call: (BUSYBOX_TOP + "  412     1 root     S     1000   0%   0   1% /usr/sbin/tailscaled\n" + self.top) * 2)
        machine.on(tuple(g.CACHE), "\n")
        machine.on(("sh", "-c", g.SCREENS), lambda call: "card1-HDMI-A-1 connected %s\ncard1-HDMI-A-2 disconnected \n%s" % (EDID.hex(), "socket\n" if self.socket else ""))
        machine.on(("sh", "-c", g.CARDS), "card0 v3d\ncard1 vc4\ndev card0 card1 renderD128 \n")
        machine.on(tuple(g.DMESG), lambda call: "%.2f 2300.00\n" % self.uptime + "".join(line + "\n" for line in self.dmesg))
        # What a leg did (guards.ACTIVITY): counts a test may raise.
        self.counts = {"pswpout": 0, "pgmajfault": 12, "allocstall_normal": 0, "allocstall_movable": 0, "psi-memory": 0, "irq-brcmfmac": 500, "irq-mmc1": 20}
        machine.on(("sh", "-c", g.ACTIVITY), lambda call: "".join("%s=%d\n" % item for item in self.counts.items()))
        machine.on(tuple(g.EEPROM), "BOOT_ORDER=0xf461 BOOT_WATCHDOG_TIMEOUT=0 \n")
        machine.on(("sh", "-c", g.FIRMWARE), "firmware Apr 30 2025 10:00:00 Copyright (c) 2012 Broadcom version abc123 (release) (clean) \n"
                   "bootloader 2025/12/08 12:00:00\nkernel 6.6.63-v8-16k, 16384 byte pages\ncmdline coherent_pool=1M root=/dev/mmcblk0p2 panic=10\n"
                   "thp always [madvise] never\n")

    def set(self, **fields):
        self.__dict__.update(fields)

    def log(self, seconds, *lines):
        """`seconds` pass on the board, and the kernel logs `lines` at their end."""
        self.uptime += seconds
        self.dmesg += ["[%12.6f] %s" % (self.uptime, line) for line in lines]


def booted_slot(call):
    """The slot a fake board was told to boot once: the partition in `systemctl reboot --reboot-argument=<n>` (run.reboot_into)."""
    return {"3": "a", "6": "b"}[call.argv[2].split("=")[1]]

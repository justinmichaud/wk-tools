"""The doctor rows that belong to no other lane: wk itself on a server, and what the controller needs."""

import base64
import json
import plistlib
import re
import shlex

from wk.core import hooks
from wk.core import machine
from wk.core.hooks import MISSING, OK, UNKNOWN, DoctorRow
from wk.agent import session
from wk.core.machine import TIMED_OUT
from wk.core.vars import VARS
from wk.provision import ansible
from wk import webkit

PYTHON = (3, 9)
OPENSSH = (8, 5)            # the first with KnownHostsCommand
KNOWN_HOSTS = "lib/wk/core/known_hosts.py"
LAYOUT = {"bin": "d755", "cache": "d755", "git": "d755", "ws": "d755", "secrets": "d700"}
DISK_FLOOR_GB = 20
CLOCK_SKEW = 30
XCODE = "/Applications/Xcode.app/Contents/Developer"
LOGIN = "/Library/Preferences/com.apple.loginwindow"
CHARGING = "/Library/Preferences/com.apple.powerd.charging.plist"
TAILSCALE_TIMEOUT = 4       # `tailscale status` hangs while its daemon is wedged


def tool(m, name, argv, remedy, timeout=30, env=None):
    """A row for a program that must answer: no answer in time is unknown, any other failure is missing."""
    r = m.run(argv, timeout=timeout, env=env)
    said = (r.out or r.err).strip().split("\n")[0]
    if r.rc == TIMED_OUT:
        return DoctorRow(name, UNKNOWN, "`%s` did not answer in %ds" % (shlex.join(machine.shown(argv)), timeout), remedy)
    return DoctorRow(name, OK if r.ok else MISSING, said, remedy)


def prerequisites(m, name):
    """What a server must already have; the playbook asserts both and installs neither. A remedy names the machine by
    its conf (`name`): the machine wk runs on is the `Local` one, whose name is "here"."""
    remedy = "install it on %s with the system's package manager" % name
    python = tool(m, "python3", ["python3", "-c", "import sys; print('%d.%d' % sys.version_info[:2])"], remedy)
    if python.status == OK and tuple(int(n) for n in python.detail.split(".")) < PYTHON:
        python = DoctorRow("python3", MISSING, "%s is older than %d.%d" % ((python.detail,) + PYTHON), remedy)
    return [python, tool(m, "git", ["git", "--version"], remedy)]


def build_tools(m, home, remedy):
    """What a Mac's jsc presets build with and Xcode does not hold: each pinned in the cache, where a build looks, and
    answering with its pinned version."""
    rows = []
    for name, program in webkit.mac_tools(home).items():
        row, version = tool(m, name, [program, "--version"], remedy), VARS["wk_%s_version" % name]
        if row.status == OK and version not in row.detail.split():
            row = DoctorRow(name, MISSING, "%s is not the pinned %s" % (row.detail, version), remedy)
        rows.append(row)
    return rows


def sudo(m, name):
    """A Mac's setup runs root's steps as plain tasks, so its user's sudo asks nothing: the join line's sudoers file."""
    r = m.run(["sudo", "-n", "true"])
    return DoctorRow("sudo", OK if r.ok else MISSING, "without a password" if r.ok else r.err.strip().split("\n")[0],
                     "the line `wk machine install %s` prints, typed on %s" % (name, name))


def macos(m, remedy):
    """macOS itself is at the pinned version, which the setup's first step on a Mac brings it to (the xcode role's
    macos.yml)."""
    row, version = tool(m, "macos", ["sw_vers", "-productVersion"], remedy), VARS["wk_macos_version"]
    if row.status == OK and row.detail != version:
        return DoctorRow("macos", MISSING, "%s is not the pinned %s" % (row.detail, version), remedy)
    return row


def xcode(m, remedy):
    """Xcode is the selected developer directory, its first launch has run, and it holds the pinned Metal toolchain,
    without which the whole port does not build: what the setup's steps leave (the xcode role's select.yml)."""
    selected = m.run(["xcode-select", "--print-path"]).out.strip()
    if selected != XCODE:
        return DoctorRow("xcode", MISSING, "the developer directory is %s, not %s" % (selected or "not selected", XCODE), remedy)
    if not m.run(["xcodebuild", "-checkFirstLaunchStatus"]).ok:
        return DoctorRow("xcode", MISSING, "its first launch has not run", remedy)
    metal = VARS["wk_metal_toolchain"]
    r = m.run(["xcodebuild", "-showComponent", "MetalToolchain", "-buildVersion", metal, "-json"])
    try:
        status = json.loads(r.out)["status"]
    except (ValueError, KeyError, TypeError):
        return DoctorRow("xcode", UNKNOWN, " ".join((r.out or r.err).split()) or "`xcodebuild -showComponent MetalToolchain` said nothing")
    if status != "installed":
        return DoctorRow("xcode", MISSING, "its Metal toolchain %s is %s" % (metal, status), remedy)
    return DoctorRow("xcode", OK, XCODE)


def spotlight(m, remedy):
    """A Mac server indexes neither volume a build reads and writes: mds_stores otherwise reads what a build writes, at
    the build's cost. The volumes are the setup's (the xcode role's quiet.yml), each asked by itself as it asks. A
    benchmark's guard (wk.bench.guards), so `wk doctor` shows it with those."""
    asked = [m.run(["mdutil", "-s", volume]) for volume in VARS["wk_spotlight_volumes"]]
    # A volume's line, then its state indented under it.
    volumes = re.findall(r"^(\S.*):\n\s+(.*\S)", "".join(r.out for r in asked), re.M)
    on = [volume for volume, state in volumes if "enabled" in state]
    if on:
        return DoctorRow("spotlight", MISSING, "indexing is on for %s" % ", ".join(on), remedy)
    if len(volumes) != len(asked) or not all(r.ok and "disabled" in state for r, (_, state) in zip(asked, volumes)):
        return DoctorRow("spotlight", UNKNOWN, " ".join(word for r in asked for word in (r.out or r.err).split())
                         or "`mdutil -s` named no volume")
    return DoctorRow("spotlight", OK, "indexing is off for %s" % ", ".join(volume for volume, _ in volumes))


def sleep(m, remedy):
    """A Mac server never sleeps: each power setting of the setup's that this model lists has its value, and sleep
    itself is disabled."""
    custom, live = m.run(["pmset", "-g", "custom"]), m.run(["pmset", "-g"])
    if not (custom.ok and live.ok):
        return DoctorRow("sleep", UNKNOWN, " ".join((custom.err + live.err).split()) or "`pmset -g` did not answer")
    wrong = ["%s %s" % (key, found) for key, value in VARS["wk_pmset"].items()
             for found in dict.fromkeys(re.findall(r"^\s*%s\s+(\S+)" % key, custom.out, re.M)) if found != str(value)]
    if not re.search(r"SleepDisabled\s+1", live.out):
        wrong.append("sleep is not disabled")
    return DoctorRow("sleep", MISSING if wrong else OK, ", ".join(wrong) or "disabled", remedy)


def updates(m, remedy):
    """Nothing updates itself behind a build or a benchmark: each preference of the setup's reads 0. A benchmark's guard
    (wk.bench.guards), so `wk doctor` shows it with those."""
    on = [key for domain, keys in VARS["wk_updates_off"].items() for key in keys
          if m.run(["defaults", "read", domain, key]).out.strip() != "0"]
    return DoctorRow("updates", MISSING if on else OK, "not off: %s" % ", ".join(on) if on else "automatic updates are off", remedy)


def login(m, name, remedy):
    """A Mac logs its user in by itself: pueued is that session's agent, and a benchmark's browser needs its window
    server. The setup switches it on with the account's password, where the controller holds it; FileVault, which
    asks for a password before the system starts, leaves the switch without effect."""
    if "FileVault is On" in m.run(["fdesetup", "status"]).out:
        return DoctorRow("automatic login", MISSING, "FileVault is on, and a Mac with it logs nobody in by itself",
                         "System Settings on %s: Privacy & Security, FileVault, Turn Off" % name)
    user, auto = (m.run(argv).out.strip() for argv in (["id", "-un"], ["defaults", "read", LOGIN, "autoLoginUser"]))
    return DoctorRow("automatic login", OK if user and auto == user else MISSING, auto or "nobody is logged in automatically",
                     "`wk key set mac/%s/password`, then %s" % (name, remedy))


def screen(m, name, remedy):
    """A Mac's session never locks its screen behind a benchmark's browser: no screen saver starts, and waking the
    screen asks no password. The setup sets both (the xcode role's screen.yml), the second with the account's password,
    where the controller holds it. sysadminctl is asked in the logged-in session, as the setup asks it: from ssh's own
    session it says "delay is immediate" whatever the session's is."""
    idle = m.run(["defaults", "-currentHost", "read", "com.apple.screensaver", "idleTime"])
    uid, user = (m.run(["id", flag]).out.strip() for flag in ("-u", "-un"))
    lock = m.run(["sudo", "-n", "launchctl", "asuser", uid, "sudo", "-n", "-u", user, "sysadminctl", "-screenLock", "status"])
    said = " ".join((lock.out + lock.err).split())
    if "screenLock" not in said:
        return DoctorRow("screen lock", UNKNOWN, said or "`sysadminctl -screenLock status` said nothing")
    wrong = [] if idle.out.strip() == "0" else ["the screen saver starts after %s s" % (idle.out.strip() or "1200")]
    if VARS["wk_screen_lock_off"] not in said:
        wrong.append(said[said.index("screenLock"):])
    return DoctorRow("screen lock", MISSING if wrong else OK, ", ".join(wrong) or "no screen saver, no password to wake it",
                     "`wk key set mac/%s/password`, then %s" % (name, remedy))


def charge(m, name):
    """A Mac with a battery is on its charger for good, and holds its charge at the pinned limit to spare the battery.
    macOS has no command that sets the limit, so it is a person's, in System Settings; powerd keeps it as the
    `manualChargeLimit` policy of its preferences, an archive Apple documents nowhere: one that cannot be read is
    unknown, never missing. A Mac with no battery has no row."""
    if "InternalBattery" not in m.run(["pmset", "-g", "batt"]).out:
        return []
    limit, fix = VARS["wk_charge_limit"], "System Settings on %s: Battery, Charging, Charge Limit %d%%" % (name, VARS["wk_charge_limit"])
    r = m.run(["sudo", "-n", "plutil", "-extract", "policies", "raw", "-o", "-", CHARGING])
    if not r.ok:
        return [DoctorRow("charge limit", MISSING, "powerd holds no charging policy: the battery is held at 100%", fix)]
    try:
        objects = plistlib.loads(base64.b64decode(r.out))["$objects"]
        limits = [o["soclimit"] for o in objects if isinstance(o, dict) and "soclimit" in o and objects[o["reason"].data] == "manualChargeLimit"]
    except Exception as e:
        return [DoctorRow("charge limit", UNKNOWN, "powerd's charging policy is not read: %s" % e, fix)]
    if limits != [limit]:
        return [DoctorRow("charge limit", MISSING, "%s, not %d%%" % (", ".join("%d%%" % l for l in limits) or "no limit is set", limit), fix)]
    return [DoctorRow("charge limit", OK, "%d%%" % limit)]


def commit(m, home, remedy):
    """tools/ is a checkout of a commit, with no change to its tree: what the controller gave it."""
    sha = m.run(["git", "-C", home + "/tools", "rev-parse", "HEAD"])
    if not sha.ok:
        return DoctorRow("wk commit", MISSING, "%s has no checkout of wk" % home, remedy)
    if m.run(["git", "-C", home + "/tools", "status", "--porcelain"]).out.strip():
        return DoctorRow("wk commit", MISSING, "%s with changes: it runs what the controller did not give it" % sha.out.strip(), remedy)
    return DoctorRow("wk commit", OK, sha.out.strip())


def path(m, home, remedy):
    found = m.run(["sh", "-c", "command -v wk"]).out.strip()
    return DoctorRow("wk on PATH", OK if found == home + "/bin/wk" else MISSING, found or "the login shell finds no wk", remedy)


def layout(m, home, remedy):
    lacking = hooks.lacking(m, {"%s/%s" % (home, name): mode for name, mode in LAYOUT.items()})
    return DoctorRow("layout", MISSING if lacking else OK, ", ".join(lacking) and "absent or wrongly moded: " + ", ".join(lacking), remedy)


def wifi(m, interface, remedy):
    """A Linux server on WiFi keeps its radio awake: iwlwifi's power saving lagged every ssh keystroke on moose (the
    wifi role)."""
    r = m.run(["/usr/sbin/iw", "dev", interface, "get", "power_save"])
    said = " ".join((r.out or r.err).split())
    if not r.ok:
        return DoctorRow("wifi", UNKNOWN, "`iw dev %s get power_save`: %s" % (interface, said or "no answer"), remedy)
    if said != "Power save: off":
        return DoctorRow("wifi", MISSING, "%s: %s" % (interface, said or "iw said nothing"), remedy)
    return DoctorRow("wifi", OK, "%s: power saving off" % interface)


def disk(m, home):
    r = m.run(["df", "-Pk", home])
    if not r.ok:
        return DoctorRow("disk", UNKNOWN, "df %s: %s" % (home, r.err.strip()))
    free = int(r.out.splitlines()[-1].split()[3]) // 2 ** 20
    return DoctorRow("disk", OK if free >= DISK_FLOOR_GB else MISSING, "%d GB free in %s, and the floor is %d" % (free, home, DISK_FLOOR_GB),
                     "wk gc")


def clock(inv, m, name):
    before = inv.clock.now()
    far = m.run(["date", "+%s"]).out.strip()
    after = inv.clock.now()
    if not far.isdigit():
        return DoctorRow("clock", UNKNOWN, "`date +%%s` on %s answered %s" % (name, far or "nothing"))
    off = max(before - int(far) - 1, int(far) - after, 0)
    return DoctorRow("clock", OK if off <= CLOCK_SKEW else MISSING, "%d s from this machine's, and the bound is %d" % (off, CLOCK_SKEW),
                     "turn on time synchronisation on %s" % name)


def host_keys(m, name, tools, remedy, upgrade):
    """ssh knows a tailnet node by the host keys the tailnet publishes for it: an OpenSSH with KnownHostsCommand, and
    the ssh config wk writes asking this checkout's known_hosts.py. Without it a reinstalled machine's new key is
    refused."""
    r = m.run(["ssh", "-V"])
    said = (r.err or r.out).strip().split("\n")[0]
    version = re.search(r"OpenSSH_(\d+)\.(\d+)", said)
    if not r.ok or not version:
        return DoctorRow("host keys", MISSING if not r.ok else UNKNOWN, said or "`ssh -V` named no OpenSSH", upgrade)
    if tuple(int(n) for n in version.groups()) < OPENSSH:
        return DoctorRow("host keys", MISSING, "%s is older than %d.%d, the first with KnownHostsCommand: no host key comes from the tailnet"
                         % ((said,) + OPENSSH), upgrade)
    want = "%s/%s %%H" % (tools, KNOWN_HOSTS)
    given = [line.split(None, 1)[1] for line in m.run(["ssh", "-G", name]).out.splitlines() if line.startswith("knownhostscommand ")]
    if given != [want]:
        return DoctorRow("host keys", MISSING, "ssh asks %s for %s's host keys, not the tailnet: a reinstalled machine's new key is refused"
                         % ("`%s`" % given[0] if given else "no KnownHostsCommand", name), remedy)
    return DoctorRow("host keys", OK, "from the tailnet: %s" % want)


def server(inv, conf):
    m, remedy = inv.machine(conf.name), "wk machine setup %s, typed on %s" % (conf.name, inv.fleet.controller.name)
    home = inv.wk_home_on(m)
    # A shared machine is off the tailnet: no tailnet node's key is asked there.
    upgrade = "install OpenSSH %d.%d or newer on %s" % (OPENSSH + (conf.name,))
    keys = [] if conf.gateway else [host_keys(m, conf.name, home + "/tools", remedy, upgrade)]
    name = conf.name
    mac = ([sudo(m, name), macos(m, remedy), xcode(m, remedy)] + build_tools(m, home, remedy)
           + [sleep(m, remedy), login(m, name, remedy), screen(m, name, remedy)] + charge(m, name) if conf.kind == "mac" else [])
    radio = [wifi(m, conf.get("wifi"), remedy)] if conf.kind == "linux" and conf.get("wifi") else []
    return (prerequisites(m, name) + mac + [commit(m, home, remedy), path(m, home, remedy), layout(m, home, remedy)] + keys + radio
            + [disk(m, home), clock(inv, m, name)])


def workstation(inv, conf):
    """A workstation: git, and the disk under its wk home (the person's checkout and Zed's state are there)."""
    m = inv.here
    return [tool(m, "git", ["git", "--version"], "sudo apt install git"), disk(m, inv.wk_home)]


def controller(inv, conf):
    m, apt = inv.here, "sudo apt install %s"
    pinned, claude = ansible.websocat(inv.wk_home), session.claude_bin(inv.wk_home)
    return [tool(m, "ssh", ["ssh", "-V"], apt % "openssh-client"),
            host_keys(m, conf.name, inv.root, "wk machine setup %s --stage controller" % conf.name, apt % "openssh-client"),
            tool(m, "git", ["git", "--version"], apt % "git"),
            tool(m, "tailscale", machine.tailscale(["status", "--peers=false"]), "install Tailscale, then `tailscale up`", TAILSCALE_TIMEOUT),
            tool(m, "ansible", ["ansible-playbook", "--version"], ansible.INSTALL, env=ansible.LOCALE),
            tool(m, "xorriso", ["xorriso", "-version"], apt % "xorriso"),
            tool(m, "qemu-nbd", ["qemu-nbd", "--version"], apt % "qemu-utils"),
            DoctorRow("websocat", OK if m.exists(pinned) else MISSING, pinned, "wk machine setup %s --stage controller" % conf.name),
            # `wk key login` runs it, and nothing else does here.
            DoctorRow("claude code", OK if m.exists(claude) else MISSING, "%s, for `wk key login`" % VARS["wk_claude_version"],
                      "wk machine setup %s --stage controller" % conf.name)]

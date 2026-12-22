"""What the provisioning tests share.

    lanes(self, "tests.provision.toy")    # hooks are collected from this package, not lib/wk, until the test ends
    checkout(w.machines["vault"])         # the controller's checkout is clean at SHA, which is on a remote branch
    controller(w.machines["vault"])       # the controller's tools answer: ssh, git, tailscale, ansible-playbook, xorriso, qemu-nbd;
                                          # its ssh config asks the tailnet for host keys
    server(w.machines["lin"])             # git, ls, the profile, df and date answer from the fake's files; ssh asks no tailnet
    provisioned(w.machines["lin"])        # the files the playbook's wk role leaves, and its ssh config
    mac(w.machines["mac"])                # what a Mac has beside: sudo asks nothing, Xcode is selected and launched, cmake,
                                          # ninja and ccache answer, Spotlight indexes nothing, it never sleeps, updates
                                          # nothing by itself and logs `u` in; its lid is open, `u`'s screen unlocked,
                                          # its pressure Nominal, up 16 min, at rest

toy/ is a lane whose rows and rubble a test sets with files on the fake machine; own/ is the provisioning lane and
the benchmark guards' rows, with one lane that pins a download."""

import base64
import plistlib
import functools
from unittest import mock

from tests import ROOT
from wk.agent import session
from wk.bench import guards
from wk.core import hooks
from wk.core.machine import Result
from wk.core.vars import VARS
from wk.provision import ansible
from wk import webkit

SHA = "5e1f" * 10
HOME = "/home/u/wk"
TOOLS = HOME + "/tools"
LAYOUT = {"bin": "drwxr-xr-x", "cache": "drwxr-xr-x", "git": "drwxr-xr-x", "ws": "drwxr-xr-x", "secrets": "drwx------"}
SSH = "OpenSSH_9.6p1 Ubuntu-3ubuntu13.5, OpenSSL 3.0.13 30 Jan 2024\n"
DF = "Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/sda1 900000000 100 %d 1%% /\n"


def lanes(case, package):
    patch = mock.patch.object(hooks, "collect", functools.partial(hooks.collect, package=package))
    patch.start()
    case.addCleanup(patch.stop)


def checkout(m, sha=SHA, status="", pushed="  origin/rewrite\n"):
    git = ("git", "-C", ROOT)
    m.on(git + ("rev-parse", "HEAD"), sha + "\n" if sha else Result(128, "", "fatal: not a git repository"))
    m.on(git + ("status", "--porcelain"), status)
    m.on(git + ("branch", "--remotes", "--contains"), pushed)


def given(tools):
    """`ssh -G`'s answer where wk's ssh config asks this checkout's known_hosts.py for a tailnet node's host keys."""
    return "user u\nhostname lin\nknownhostscommand %s/lib/wk/core/known_hosts.py %%H\n" % tools


def controller(m, home=HOME):
    m.on(("ssh", "-V"), Result(0, "", "OpenSSH_9.6\n"))
    m.on(("ssh", "-G"), given(ROOT))
    m.on(("git", "--version"), "git version 2.43.0\n")
    m.on(("tailscale", "status"), "100.64.0.1 vault\n")
    m.on(("ansible-playbook", "--version"), "ansible-playbook [core 2.19.3]\n  config file = None\n")
    m.on(("xorriso", "-version"), "xorriso 1.5.6\n")
    m.on(("qemu-nbd", "--version"), "qemu-nbd 8.2.2\n")
    m.files[ansible.websocat(home)] = ""
    m.files[session.claude_bin(home)] = ""


def server(m, home=HOME):
    f, repo, git = m.files, home + "/tools", ("git", "-C", home + "/tools")
    m.on(("true",), "")
    m.on(("python3",), "3.11\n")
    m.on(("git", "--version"), "git version 2.43.0\n")
    m.on(git + ("rev-parse", "HEAD"), lambda c: f.get(repo + "/.git/HEAD") or Result(128, "", "fatal: not a git repository"))
    m.on(git + ("status", "--porcelain"), lambda c: " M wk\n" if repo + "/edited" in f else "")
    m.on(("ls", "-ld"), lambda c: "".join("%s  2 u  u  64 Nov 22 16:07 %s\n" % (f[path], path) for path in c.argv[2:] if path in f))
    m.on(("sh", "-c", "command -v wk"), lambda c: home + "/bin/wk" if home + "/bin/wk" in f else Result(1))
    m.on(("df", "-Pk"), DF % (100 * 2 ** 20))
    m.on(("date", "+%s"), "1000\n")
    m.on(("du", "-sk"), lambda c: "%d\t%s\n" % (len(f[c.argv[2]]) * 1024, c.argv[2]))
    m.on(("ssh", "-V"), Result(0, "", SSH))
    m.on(("ssh", "-G"), "user u\nhostname lin\n")
    # The benchmark guards a Linux server reads (wk.bench.guards): 4 cores, at rest, nothing busy.
    m.on(("getconf", "_NPROCESSORS_ONLN"), "4\n")
    m.on(("cat", "/proc/loadavg"), LOADAVG % 0.2)
    m.on(tuple(guards.TOP), top(1.9))
    m.on(tuple(guards.PS), PS_LINUX)


def spotlight(m, **said):
    """`mdutil -s <volume>` answers a volume's line and its state under it; `said` is {volume: state} for those not off."""
    m.on(("mdutil", "-s"), lambda c: "%s:\n\t%s\n" % (c.argv[2], said.get(c.argv[2], "Indexing disabled. ")))


# `pmset -g custom` as a Mac with a battery prints it, a setting a line under each power source; this one has no
# lowpowermode on AC power and no powernap at all.
PMSET = ("Battery Power:\n lowpowermode         %(lowpowermode)s\n standby              1\n sleep                %(sleep)s\n"
         " displaysleep         %(displaysleep)s\n disksleep            %(disksleep)s\n"
         "AC Power:\n standby              1\n sleep                %(sleep)s (sleep prevented by powerd)\n"
         " displaysleep         %(displaysleep)s\n disksleep            0\n")
QUIET = {"lowpowermode": 0, "sleep": 0, "displaysleep": 0, "disksleep": 0}
SLEEP_DISABLED = "System-wide power settings:\n SleepDisabled\t\t%d\nCurrently in use:\n standby              1\n"


# sysadminctl's status in the logged-in session, on its standard error as macOS 27.2.1 writes it ("delay is immediate"
# and "is off", both read on tolken, 2026-12-02).
LOCK_STATUS = ("sudo", "-n", "launchctl", "asuser", "501", "sudo", "-n", "-u", "u", "sysadminctl", "-screenLock", "status")
LID = ("ioreg", "-r", "-k", "AppleClamshellState", "-d", "4")
# What tolken's ioreg printed with its lid closed, 2026-12-03, cut to the lines read.
CLAMSHELL = ('+-o IOPMrootDomain  <class IOPMrootDomain, id 0x100000281, registered, matched, active, busy 0 (73 ms), retain 166>\n'
             '  |   "AppleClamshellCausesSleep" = Yes\n  |   "AppleClamshellState" = %s\n')
# ioreg's root as `ioreg -n Root -d1 -a` prints it, cut to IOConsoleUsers: tolken's session unlocked (2026-12-03, no
# CGSSessionScreenIsLocked key), or locked (the key true, 2026-12-02).
def console(locked=None, on_console=True):
    user = {"kCGSSessionOnConsoleKey": on_console, "kCGSSessionUserNameKey": "u", "kCGSSessionUserIDKey": 501}
    if locked is not None:
        user["CGSSessionScreenIsLocked"] = locked
    return plistlib.dumps({"IOConsoleLocked": bool(locked), "IOConsoleUsers": [user]}).decode()


# What tolken printed, 2026-12-03: powermetrics' thermal sampler, the boot time, the load; top's two screens cut to a few lines.
THERMAL = "Machine model: Mac16,12\n\n**** Thermal pressure ****\n\nCurrent pressure level: %s\n\n"
# The display's reader (guards.DISPLAY) on tolken: the level and whether it is automatic.
DISPLAY = "%.4f %d\n"
BOOT = "{ sec = %d, usec = 959930 } Wed Dec  2 13:39:15 2026\n"
MAC_SCREEN = ("Processes: 633 total, 2 running, 631 sleeping, 2249 threads \nLoad Avg: 1.14, 1.41, 1.44 \n"
              "CPU usage: 0.8%% user, 0.81%% sys, 99.9%% idle \n\nPID    %%CPU COMMAND         \n"
              "90133  5.7  top             \n169    0.9  WindowServer    \n306    0.6  com.apple.Driver\n"
              "355    0.3  tailscaled      \n671    %.1f  sysmond         \n")


def mac_top(cpu):
    """A Mac's top: the first screen says 0.0 for every process but top; the last says `cpu` for sysmond."""
    return MAC_SCREEN % 0.0 + MAC_SCREEN % cpu
# Linux: /proc/loadavg, and procps' top in batch mode, two screens (moose, 2026-12-03).
LOADAVG = "%.2f 0.14 0.15 2/1713 3368127\n"
TOP_SCREEN = ("top - 08:50:01 up 3 days,  1:02,  1 user,  load average: 0.02, 0.14, 0.15\n"
              "    PID USER      PR  NI    VIRT    RES    SHR S  %%CPU  %%MEM     TIME+ COMMAND\n"
              "3368231 u         20   0   12428   5812   3036 R   5.7   0.0   0:00.08 top\n"
              "3364792 u         20   0 6128412 566952 142216 S   %.1f   0.4   0:48.22 node server\n"
              "      1 root      20   0   22676  13252   8904 S   0.0   0.0   2:05.69 systemd\n\n")


def top(cpu):
    """top's two screens: the first, which top fills before it has measured anything, says 99%; the last says `cpu`."""
    return TOP_SCREEN % 99.0 + TOP_SCREEN % cpu


# Every process's cpu time so far (guards.PS), idle: procps' and a Mac's ps.
PS_LINUX = "    PID     TIME COMMAND\n      1 00:02:05 systemd\n3364792 00:00:48 node server\n"
PS_MAC = "  PID      TIME COMM\n    1   1:02.03 /sbin/launchd\n  671   0:10.00 /usr/libexec/sysmond\n  169  12:00.00 /System/Library/WindowServer\n"


SCREEN_LOCK = "2026-12-02 23:27:46.918 sysadminctl[46824:806703] screenLock %s\n"
BATTERY = "Now drawing from 'AC Power'\n -InternalBattery-0 (id=1)\t100%; charged; 0:00 remaining present: true\n"
CHARGING = ("sudo", "-n", "plutil", "-extract", "policies", "raw", "-o", "-", "/Library/Preferences/com.apple.powerd.charging.plist")


def charging(*policies):
    """powerd's charging policies as `plutil -extract policies raw` prints them: a keyed archive, in base64. A policy
    is (its reason, its limit)."""
    objects = ["$null", {"NS.objects": []}]
    for reason, limit in policies:
        objects += [{"soclimit": limit, "drain": True, "reason": plistlib.UID(len(objects) + 1)}, reason]
    return base64.b64encode(plistlib.dumps({"$archiver": "NSKeyedArchiver", "$objects": objects, "$top": {"root": plistlib.UID(1)}},
                                           fmt=plistlib.FMT_BINARY)).decode() + "\n"


# What Xcode 27.2 says of its Metal toolchain (read on tolken, 2026-12-02, with "uninstalled").
METAL = ("xcodebuild", "-showComponent", "MetalToolchain", "-buildVersion", VARS["wk_metal_toolchain"], "-json")


def mac(m):
    spotlight(m)
    m.on(("pmset", "-g", "batt"), BATTERY)
    m.on(CHARGING, charging(("manualChargeLimit", VARS["wk_charge_limit"])))
    m.on(("pmset", "-g", "custom"), PMSET % QUIET)
    m.on(("pmset", "-g"), SLEEP_DISABLED % 1)
    m.on(("defaults", "read"), "0\n")
    m.on(("defaults", "read", "/Library/Preferences/com.apple.loginwindow", "autoLoginUser"), "u\n")
    m.on(("id", "-un"), "u\n")
    m.on(("fdesetup", "status"), "FileVault is Off.\n")
    m.on(("defaults", "-currentHost", "read", "com.apple.screensaver", "idleTime"), "0\n")
    m.on(("id", "-u"), "501\n")
    m.on(LOCK_STATUS, Result(0, "", SCREEN_LOCK % "is off"))
    m.on(LID, CLAMSHELL % "No")
    m.on(tuple(guards.ATTACHED), "0\n")
    m.on(tuple(guards.ROOT), console())
    m.on(tuple(guards.SCREEN), "1\n")
    m.on(tuple(guards.ACCESSIBILITY), "1\n")
    m.on(tuple(guards.PANELS), "read 6\n")
    m.on(tuple(guards.DISMISS), "dismissed 0\n")
    m.on(tuple(guards.HIDE), "hidden 0\n")
    m.on(tuple(guards.THERMAL), THERMAL % "Nominal")
    m.on(("tmutil", "destinationinfo"), Result(0, "", "tmutil: No destinations configured.\n"))
    m.on(tuple(guards.DISPLAY), DISPLAY % (VARS["wk_display_brightness"], 0))
    m.on(tuple(guards.REFRESH), "60.00\n")
    m.on(("/usr/bin/python3", "-I", guards.BRIGHTNESS, str(VARS["wk_display_brightness"])), "kept\n")
    m.on(("sysctl", "-n", "kern.boottime"), BOOT % 0)
    m.on(("sysctl", "-n", "vm.loadavg"), "{ 1.27 1.32 1.30 }\n")
    m.on(("getconf", "_NPROCESSORS_ONLN"), "10\n")
    m.on(tuple(guards.MAC_TOP), mac_top(4.9))
    m.on(tuple(guards.PS), PS_MAC)
    m.on(("sudo", "-n", "true"), "")
    m.on(("sw_vers", "-productVersion"), VARS["wk_macos_version"] + "\n")
    m.on(("xcode-select", "--print-path"), "/Applications/Xcode.app/Contents/Developer\n")
    m.on(("xcodebuild", "-checkFirstLaunchStatus"), "")
    m.on(METAL, '{\n  "buildVersion" : "%s",\n  "status" : "installed"\n}' % VARS["wk_metal_toolchain"])
    cmake, ninja, ccache = webkit.mac_tools(HOME).values()
    m.on((cmake, "--version"), "cmake version 4.1.6\n\nCMake suite maintained and supported by Kitware (kitware.com/cmake).\n")
    m.on((ninja, "--version"), "1.13.2\n")
    m.on((ccache, "--version"), "ccache version 4.12.3\nFeatures: file-storage http-storage redis+unix-storage redis-storage\n")


def provisioned(m, home=HOME, sha=SHA):
    """The files the playbook's wk role leaves; a directory is a file holding the mode `ls -ld` prints for it."""
    m.files.update({"%s/%s" % (home, name): mode for name, mode in LAYOUT.items()})
    m.files.update({home + "/tools/.git/HEAD": sha, home + "/bin/wk": home + "/tools/wk"})
    m.on(("ssh", "-G"), given(home + "/tools"))

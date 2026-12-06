"""The conditions a benchmark runs in, as one table (PLAN.md, Track K): `wk doctor`'s benchmark rows and what `wk bench`
reads before it queues, so the two never disagree.

A guard is a row: its name, the kinds of machine it applies to (a bench board's are read over ssh from its builder),
how it is read, and whether only time ends it. Its reading is a DoctorRow: ok, bad (MISSING; WAITS for a guard that
only time ends) or unknown, with the person's remedy; unknown is a reading that could not be taken and is never ok. A read that finds the guard does not apply to this
machine (a Mac with no lid, no battery) gives None, and there is no row.

`waits`: only time ends it (the rest after a build, the load, the uptime after a restart, another task): its bad
reading is WAITS, which `wk bench` does not refuse (its task waits for it) and `wk doctor` does not count as missing.
The cpu reads WAITS itself, before queuing, while a task of wk's runs (busiest).
`left`: for one whose end can be computed (the rest, the uptime), the seconds until it, which a benchmark's task sleeps
once; the others it reads again. `bench`: read for a benchmark alone, which names the build it measures. `browser`: not
read for a benchmark of a jsc preset (the shell's suites), which no browser's needs touch (the panels are read for every
suite: a banner's animation is WindowServer's and the cpu's, whatever runs). `fix`: wk puts it right
itself, with no person (the person, 2026-12-03: "We should lower the brightness before each bench run too"): a benchmark's
task runs it at its start and then reads the guard, and `wk bench` does not refuse it bad before queuing; `wk doctor`
reports it as it is. It returns the Result of the command it ran."""

import dataclasses
import os
import plistlib
import re
from typing import Callable

from wk import webkit
from wk.bench import slot
from wk.core import seams
from wk.core.errors import Refused, Unreachable
from wk.core.hooks import MISSING, OK, UNKNOWN, WAITS, DoctorRow
from wk.core.vars import VARS
from wk.provision import rows
from wk.tasks import GROUP

BAD = MISSING
MAC, LINUX, BOARD = ("mac",), ("linux",), ("board",)
SERVERS = MAC + LINUX
# A bench board's image says what it is in upstream's own file (cross-toolchain-helper writes it into the image: "<target>
# <hash>", the hash over the target's confs, the helper and the image extras; PLAN.md K21b-2).
VERSION = "/usr/share/cross-target-info-version"
# Each running WPEWebProcess of a bench board: its pid, its executable (readlink of /proc/<pid>/exe, which ends
# " (deleted)" once the file is gone), the inode and path of the libWPEWebKit it maps (/proc/<pid>/maps' 5th and 6th
# fields), and the inode that path names now; then `read`, so a reading cut short is told from no browser. POSIX sh and
# tools BusyBox has (procps' pgrep or BusyBox's). The old tree's check (origin/main bench/wk_board_driver.py, _VERIFY_SH).
RUNNING = r"""t=$(printf '\t')
for p in $(pgrep -x WPEWebProcess); do
    e=$(readlink /proc/$p/exe) || continue
    l=$(awk '$6 ~ /\/libWPEWebKit[^\/]*$/ { print $5 "\t" $6; exit }' /proc/$p/maps 2>/dev/null)
    printf 'process\t%s\t%s\t%s\t%s\n' "$p" "$e" "$l" "$(stat -L -c %i "${l#*"$t"}" 2>/dev/null)"
done
echo read
"""
DELETED = " (deleted)"
LID = ["ioreg", "-r", "-k", "AppleClamshellState", "-d", "4"]
ROOT = ["ioreg", "-n", "Root", "-d1", "-a"]
THERMAL = ["sudo", "-n", "powermetrics", "--samplers", "thermal", "-n", "1", "-i", "1"]
# top's second screen: each process's share of a core over the interval between the two (a Mac's top takes whole
# seconds). Not a Mac's ps, whose %cpu is the last second's or so: a burst of 0.06 s reads as 9% (STATUS.md).
TOP = ["top", "-b", "-n", "2", "-d", "0.5", "-w", "512"]
MAC_TOP = ["top", "-l", "2", "-s", "1", "-stats", "pid,cpu,command"]
BUILT = (["build"], ["test"])
# The main display's brightness and whether the ambient light sensor moves it, through DisplayServices as the xcode
# role's brightness.py sets them; a display whose brightness cannot be set prints "-".
DISPLAY = ["/usr/bin/python3", "-I", "-c", "\n".join((
    "import ctypes",
    "cg = ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')",
    "ds = ctypes.CDLL('/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices')",
    "cg.CGMainDisplayID.restype = ctypes.c_uint32",
    "ds.DisplayServicesCanChangeBrightness.restype = ds.DisplayServicesHasAmbientLightCompensation.restype = ctypes.c_bool",
    "d, level, auto = cg.CGMainDisplayID(), ctypes.c_float(), ctypes.c_bool(False)",
    "read = ds.DisplayServicesGetBrightness(d, ctypes.byref(level)) == 0 and (not ds.DisplayServicesHasAmbientLightCompensation(d)"
    " or ds.DisplayServicesAmbientLightCompensationEnabled(d, ctypes.byref(auto)) == 0)",
    "print('-' if not ds.DisplayServicesCanChangeBrightness(d) else '%.4f %d' % (level.value, auto.value) if read else '?')"))]
# Whether this process may capture the screen, as macOS's TCC answers for the process responsible for it; a preflight
# asks no consent and raises no panel.
SCREEN = ["/usr/bin/python3", "-I", "-c", "\n".join((
    "import ctypes",
    "cg = ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')",
    "cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool",
    "print(int(cg.CGPreflightScreenCaptureAccess()))"))]
SCREEN_TIMEOUT = 60
# Whether this process may use the Accessibility API, as TCC answers for the process responsible for it; a read that
# raises no panel (the setup's accessibility.py asks).
ACCESSIBILITY = ["/usr/bin/python3", "-I", "-c", "\n".join((
    "import ctypes",
    "ax = ctypes.CDLL('/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices')",
    "ax.AXIsProcessTrusted.restype = ctypes.c_bool",
    "print(int(ax.AXIsProcessTrusted()))"))]
# The setup's own programs, in wk's checkout: the one that sets the display's brightness (the xcode role's), and the one
# that dismisses Notification Center's notifications (the bench role's), run as a task for pueued's Accessibility.
ROLES = os.path.normpath(os.path.join(os.path.dirname(__file__), *[os.pardir] * 3, "ansible", "roles"))
BRIGHTNESS = os.path.join(ROLES, "xcode", "files", "brightness.py")
DISMISS = ["/usr/bin/python3", "-I", os.path.join(ROLES, "bench", "files", "dismiss.py")]
# What is drawn over the desktop that a benchmark's browser did not draw: each window on screen, through CoreGraphics'
# window list (pyobjc's Quartz and AppKit, the user's, which -I leaves out of the path), that is above the desktop and
# either of a program that is no regular application (an agent: Notification Center, UserNotificationCenter, IOUIAgent's
# accessory prompt, universalAccessAuthWarning's consent panel, SecurityAgent...), or at a level above normal windows;
# never the menu bar's or the Dock's (the Window Server's and the Dock's) or MiniBrowser's. Notification Center keeps one
# window over the whole screen whether it shows anything or not, so a window counts only where its image, alone, holds a
# pixel that is not transparent (premultiplied, so any byte that is not zero). Taking that image without Screen
# Recording raises macOS's consent panel (tolken, 2026-12-03, over ssh: then tailscaled's), so it is taken only after the
# preflight says it may, and the guard is read by a task, as `screen capture` is. A window prints `panel <owner>
# <title>` (tab-separated), one whose image is not given `unseen <owner> <title>`, a reader that may not record the
# screen `unseen` alone; the last line is `read <windows on screen>`.
PANEL_ALLOWED = ("Window Server", "Dock", "MiniBrowser")
PANELS = ["/usr/bin/python3", "-I", "-c", "\n".join((
    "import site, sys",
    "sys.path.append(site.getusersitepackages())",
    "import AppKit, Quartz as q",
    "if not q.CGPreflightScreenCaptureAccess():",
    "    sys.exit(print('unseen'))",
    "windows = q.CGWindowListCopyWindowInfo(q.kCGWindowListOptionOnScreenOnly, q.kCGNullWindowID) or []",
    "for w in windows:",
    "    owner, layer = w.get('kCGWindowOwnerName') or '?', w.get('kCGWindowLayer', 0)",
    "    app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(w.get('kCGWindowOwnerPID', 0))",
    "    regular = app is not None and app.activationPolicy() == AppKit.NSApplicationActivationPolicyRegular",
    "    if layer < 0 or owner in %r or not w.get('kCGWindowAlpha', 1) or (regular and layer == 0):" % (PANEL_ALLOWED,),
    "        continue",
    "    image = q.CGWindowListCreateImage(q.CGRectNull, q.kCGWindowListOptionIncludingWindow, w['kCGWindowNumber'], q.kCGWindowImageBoundsIgnoreFraming)",
    "    title = ' '.join((w.get('kCGWindowName') or '').split())",
    "    if image is None:",
    "        print('unseen\\t%s\\t%s' % (owner, title))",
    "    elif bytes(q.CGDataProviderCopyData(q.CGImageGetDataProvider(image))).strip(bytes(1)):",
    "        print('panel\\t%s\\t%s' % (owner, title))",
    "print('read %d' % len(windows))"))]


@dataclasses.dataclass(frozen=True)
class Context:
    """What a guard is read for: the machine, and for a benchmark the workspace and the preset it measures, and in an
    A/B the workspace it is measured against; `task`, read by a benchmark's own task."""
    inv: object
    conf: object
    m: object
    ws: object = None
    preset: object = None
    task: bool = False
    against: object = None

    @property
    def setup(self):
        return "wk machine setup %s, typed on %s" % (self.conf.name, self.inv.fleet.controller.name)


@dataclasses.dataclass(frozen=True)
class Guard:
    name: str
    kinds: tuple
    read: Callable
    waits: bool = False
    bench: bool = False
    left: Callable = None
    browser: bool = False
    fix: Callable = None


def said(r, what):
    return " ".join((r.err or r.out).split()) or "`%s` did not answer" % what


def lid(c):
    """A Mac laptop's lid is open: closed, the Mac runs in clamshell mode, which changes how a fanless case cools and
    what its display does (2026-12-02's legs, all void). Opening it is a person's. A Mac with no lid (IOPMrootDomain
    holds no AppleClamshellState) has no row."""
    r = c.m.run(LID)
    if not r.ok:
        return DoctorRow("lid", UNKNOWN, said(r, "ioreg"))
    state = re.findall(r'"AppleClamshellState" = (\w+)', r.out)
    if not state:
        return None
    if state != ["No"]:
        return DoctorRow("lid", BAD, "closed: a benchmark run is void", "open the lid of %s, at it" % c.conf.name)
    return DoctorRow("lid", OK, "open")


def session(c):
    """Someone is logged in at the Mac's screen, and it is not locked: a browser's page does not run behind the lock
    screen (Q2(b)). The console's session is IOConsoleUsers' entry on the console; it holds CGSSessionScreenIsLocked
    while locked, and no such key once unlocked (read on tolken, 2026-12-02 and 03)."""
    r = c.m.run(ROOT)
    try:
        users = plistlib.loads(r.out.encode())["IOConsoleUsers"] if r.ok else None
    except Exception as e:      # plistlib raises what its XML parser raises
        return DoctorRow("session", UNKNOWN, "`ioreg -n Root` is not read: %s" % (str(e) or type(e).__name__))
    if users is None:
        return DoctorRow("session", UNKNOWN, said(r, "ioreg"))
    console = [u for u in users if u.get("kCGSSessionOnConsoleKey")]
    if not console:
        return DoctorRow("session", BAD, "nobody is logged in at the screen",
                         "log in at the screen of %s, or restart it: it logs its user in by itself" % c.conf.name)
    user = console[0].get("kCGSSessionUserNameKey", "?")
    if console[0].get("CGSSessionScreenIsLocked"):
        return DoctorRow("session", BAD, "%s's screen is locked" % user, "unlock the screen of %s, at it" % c.conf.name)
    return DoctorRow("session", OK, "%s, unlocked" % user)


def screen_capture(c):
    """The logged-in session's pueued may record the screen: run-benchmark screenshots every successful run with
    `screencapture` into its diagnose directory (WebKit bug 292793), and macOS's TCC asks the consent of the process
    responsible for it, which for a task is pueued itself (tccd's log on tolken, 2026-12-03: AUTHREQ_ATTRIBUTION
    responsible=.../pueue-<version>/pueued; over ssh it is the ssh server, a Mac's sshd since 2026-12-04, tailscaled
    before: a read over ssh says nothing of a task's). So it is read as a task, by a one-shot task's preflight, which raises no panel. Without it the screenshot's consent panel
    sits over the browser. The setup's task asks for it where it is missing (the bench role's screen.yml), which raises
    macOS's panel; answering it is a person's, at the Mac's screen, once for each pueue pin."""
    pueued = "%s/cache/pueue-%s/pueued" % (c.inv.wk_home_on(c.m), VARS["wk_pueue_version"])
    r = c.inv.tasks(c.m).read(SCREEN, SCREEN_TIMEOUT)
    last = (r.out.splitlines() or [""])[-1].strip()
    if not r.ok or last not in ("0", "1"):
        return DoctorRow("screen capture", UNKNOWN, said(r, "a task's preflight") if not r.ok else "a task's preflight printed %r" % last)
    if last == "0":
        return DoctorRow("screen capture", BAD, "pueued may not record the screen, and run-benchmark screenshots each run",
                         "at the screen of %s, answer the panel pueued raises during `wk machine setup %s` (typed on %s): Open System "
                         "Settings, and pueued switched on in Privacy & Security, Screen & System Audio Recording; with no panel, there: +, "
                         "shift-command-G %s, Open" % (c.conf.name, c.conf.name, c.inv.fleet.controller.name, pueued))
    return DoctorRow("screen capture", OK, "pueued may record the screen")


def accessibility(c):
    """The logged-in session's pueued may use the Accessibility API: the panels guard's fix closes Notification Center's
    notifications through it (dismiss.py), and macOS's TCC asks the consent of the process responsible, pueued for a
    task, as for the screen capture. Read as a task; AXIsProcessTrusted raises no panel. The setup's task asks for it
    where it is missing (the bench role's accessibility.yml), which raises macOS's panel; answering it is a person's, at
    the Mac's screen, once for each pueue pin."""
    pueued = "%s/cache/pueue-%s/pueued" % (c.inv.wk_home_on(c.m), VARS["wk_pueue_version"])
    r = c.inv.tasks(c.m).read(ACCESSIBILITY, SCREEN_TIMEOUT)
    last = (r.out.splitlines() or [""])[-1].strip()
    if not r.ok or last not in ("0", "1"):
        return DoctorRow("accessibility", UNKNOWN, said(r, "a task's read") if not r.ok else "a task's read printed %r" % last)
    if last == "0":
        return DoctorRow("accessibility", BAD, "pueued may not use the Accessibility API, and wk dismisses notifications through it",
                         "at the screen of %s, answer the panel pueued raises during `wk machine setup %s` (typed on %s): Open System "
                         "Settings, and pueued switched on in Privacy & Security, Accessibility; with no panel, there: +, shift-command-G %s, "
                         "Open" % (c.conf.name, c.conf.name, c.inv.fleet.controller.name, pueued))
    return DoctorRow("accessibility", OK, "pueued may use the Accessibility API")


def panels(c):
    """Nothing but the browser is drawn over the desktop: a notification, an alert or a system panel (an accessory's
    prompt, a consent) covers the page, and a banner animates beside it (the person, 2026-12-03: "notifications that need
    to be dismissed to prevent benchmarking noise"). Which windows count is PANELS', by what draws them, not a list of
    cases. Read by a task, whose Screen Recording (the `screen capture` row) its images need, never over ssh: there the
    image asks the ssh server's consent (tailscaled's on tolken, 2026-12-03, which the person granted; since 2026-12-04 a
    Mac's ssh server is sshd, which nothing of wk's asks, and tailscaled's grant may be switched off). Its fix dismisses
    Notification Center's notifications (the person, 2026-12-04: "Notifications must be dismissed automatically, and we
    must stop runs when we detect them"; the stop is the task's rule, a leg under a bad reading is void); what is not
    Notification Center's, a consent panel or an alert, stays a person's, at the Mac's screen."""
    r = c.inv.tasks(c.m).read(PANELS, SCREEN_TIMEOUT)
    lines = [line.split("\t") for line in r.out.splitlines()]
    if r.ok and ["unseen"] in lines:
        return DoctorRow("panels", UNKNOWN, "the task may not record the screen, which reading a window's image needs (the screen capture row)")
    if not r.ok or not lines or not re.fullmatch(r"read \d+", lines[-1][0].strip()):
        return DoctorRow("panels", UNKNOWN, said(r, "a task's window list") if not r.ok else "a task's window list did not end")
    named = lambda found: ", ".join("%s's %r" % (owner, title) if title else owner for _, owner, title in found)
    unseen, shown = [w for w in lines if w[0] == "unseen" and len(w) == 3], [w for w in lines if w[0] == "panel" and len(w) == 3]
    if shown:
        return DoctorRow("panels", BAD, "on screen: " + named(shown),
                         "wk dismisses Notification Center's at a benchmark's start (the accessibility row); any other is yours, at the "
                         "screen of %s" % c.conf.name)
    if unseen:
        return DoctorRow("panels", UNKNOWN, "no image of the window of " + named(unseen))
    return DoctorRow("panels", OK, "no notification or panel on screen")


def panels_fix(c):
    """Notification Center's notifications dismissed by a task (pueued's Accessibility grant) through dismiss.py, which
    prints `dismissed <n>: <what>` last, or `untrusted` and fails where the grant is missing."""
    return c.inv.tasks(c.m).read(DISMISS, SCREEN_TIMEOUT)


def charger(c):
    """A Mac with a battery runs on its charger: on its battery macOS lowers its clocks. A Mac with none has no row."""
    r = c.m.run(["pmset", "-g", "batt"])
    if not r.ok:
        return DoctorRow("charger", UNKNOWN, said(r, "pmset -g batt"))
    if "InternalBattery" not in r.out:
        return None
    if "'AC Power'" not in r.out.split("\n")[0]:
        return DoctorRow("charger", BAD, "on its battery", "plug %s into its charger" % c.conf.name)
    return DoctorRow("charger", OK, "on AC power")


def low_power(c):
    """Low Power Mode is off now, whatever the source: it lowers the clocks. The setup sets it off (`pmset -a`); a Mac
    whose pmset lists no lowpowermode has no row."""
    r = c.m.run(["pmset", "-g"])
    if not r.ok:
        return DoctorRow("low power", UNKNOWN, said(r, "pmset -g"))
    found = re.findall(r"^\s*lowpowermode\s+(\d+)", r.out, re.M)
    if not found:
        return None
    if found != ["0"]:
        return DoctorRow("low power", BAD, "Low Power Mode is on", c.setup)
    return DoctorRow("low power", OK, "off")


def thermal(c):
    """The thermal pressure is Nominal: a fanless Mac throttles above it, and `pmset -g therm` never says so (Track Q).
    One sample of powermetrics, root's, at its shortest interval."""
    r = c.m.run(THERMAL)
    level = re.findall(r"Current pressure level: (\w+)", r.out)
    if not r.ok or len(level) != 1:
        return DoctorRow("thermal", UNKNOWN, said(r, "powermetrics"))
    if level != ["Nominal"]:
        return DoctorRow("thermal", BAD, "the pressure is %s" % level[0], "let %s cool until the pressure is Nominal" % c.conf.name)
    return DoctorRow("thermal", OK, "Nominal")


def display(c):
    """The built-in display is at the setup's brightness (wk_display_brightness), with automatic brightness off: a level
    the ambient light sensor moves changes what a browser benchmark draws against (MotionMark). A Mac whose main display's
    brightness cannot be set has no row."""
    r = c.m.run(DISPLAY)
    last = (r.out.splitlines() or [""])[-1].strip()
    if r.ok and last == "-":
        return None
    found = re.fullmatch(r"(\d+\.\d+) ([01])", last)
    if not r.ok or not found:
        return DoctorRow("display", UNKNOWN, said(r, "DisplayServices") if not r.ok else "DisplayServices did not read the display")
    level, auto, pin = float(found.group(1)), found.group(2) == "1", VARS["wk_display_brightness"]
    wrong = (["automatic brightness is on"] if auto else []) + (["the brightness is %.4f, not %s" % (level, pin)] if abs(level - pin) > 0.001 else [])
    if wrong:
        return DoctorRow("display", BAD, ", ".join(wrong), c.setup)
    return DoctorRow("display", OK, "brightness %s, automatic brightness off" % pin)


def display_fix(c):
    """The display set back to the pin, automatic brightness off, and both read back, by the setup's brightness.py, as the
    user: it prints `set`, `kept` or `none` last, and exits 1 naming what did not stay."""
    return c.m.run(["/usr/bin/python3", "-I", BRIGHTNESS, str(VARS["wk_display_brightness"])])


def time_machine(c):
    """Time Machine backs nothing up: a backup during a leg is its disk and its cpu (K22). A Mac with no destination has
    nothing to back up (tolken, 2026-12-04: "No destinations configured"); with one, automatic backups must be off
    (`tmutil disable`, root's: the person's to type, as the destination was theirs to add)."""
    r = c.m.run(["tmutil", "destinationinfo"])
    said = (r.out + r.err).strip()
    if "No destinations configured" in said:
        return DoctorRow("time machine", OK, "no destination")
    if not r.ok:
        return DoctorRow("time machine", UNKNOWN, " ".join(said.split()) or "`tmutil destinationinfo` did not answer")
    auto = c.m.run(["defaults", "read", "/Library/Preferences/com.apple.TimeMachine", "AutoBackup"])
    if auto.ok and auto.out.strip() == "0":
        return DoctorRow("time machine", OK, "a destination, automatic backups off")
    return DoctorRow("time machine", BAD, "a destination, and automatic backups are on", "`sudo tmutil disable` on %s" % c.conf.name)


def spotlight(c):
    return rows.spotlight(c.m, c.setup)


def updates(c):
    return rows.updates(c.m, c.setup)


def minutes(seconds):
    hours, left = divmod(int(seconds) // 60, 60)
    return "%d h %d min" % (hours, left) if hours else "%d min" % left


def booted(c):
    """(the sysctl's result, the seconds the Mac has been up or None)."""
    r = c.m.run(["sysctl", "-n", "kern.boottime"])
    boot = re.search(r"\bsec = (\d+)", r.out)
    return r, c.inv.clock.now() - int(boot.group(1)) if r.ok and boot else None


def uptime(c):
    """Up past Apple's update scan after a restart: a load of 48 in its first seconds on tolken (Track Q)."""
    r, up = booted(c)
    if up is None:
        return DoctorRow("uptime", UNKNOWN, said(r, "sysctl -n kern.boottime"))
    need = VARS["wk_bench_uptime"]
    if up < need:
        return DoctorRow("uptime", BAD, "up %s, and a benchmark waits until %s after a restart" % (minutes(up), minutes(need)),
                         "wait %s" % minutes(need - up + 59))
    return DoctorRow("uptime", OK, "up %s" % minutes(up))


def load(c):
    """The one-minute load is at rest: below a share of each core (1.3 to 2.7 on tolken's 10 at rest, Track Q)."""
    cores = c.m.run(["getconf", "_NPROCESSORS_ONLN"])
    r = c.m.run(["sysctl", "-n", "vm.loadavg"] if c.conf.kind == "mac" else ["cat", "/proc/loadavg"])
    found = re.search(r"(\d+(?:[.,]\d+)?)", r.out)
    if not (cores.ok and r.ok and found and cores.out.strip().isdigit()):
        return DoctorRow("load", UNKNOWN, said(cores if not cores.ok else r, "the load"))
    now, bound = float(found.group(1).replace(",", ".")), VARS["wk_bench_load_per_core"] * int(cores.out)
    if now >= bound:
        return DoctorRow("load", BAD, "%.2f, and at rest it is below %.1f" % (now, bound), "wait for it to fall: `top` on %s says what runs" % c.conf.name)
    return DoctorRow("load", OK, "%.2f, below %.1f" % (now, bound))


def kind(task):
    """'jsc' or 'port': what a build or test task built, by its preset's name."""
    name = task.label.split(":")[2] if task.label.count(":") >= 2 else ""
    return "jsc" if any(p.jsc_only for p in webkit.PRESETS if p.name == name) else "port"


def rested(c):
    """(the last build or test this machine's task queue lists as ended, the seconds since, the rest it needs), or None.
    The list is pueue's alone: what wk removes from it never holds a build or test still resting (resting)."""
    built = [t for t in c.inv.tasks(c.m).status() if t.ended and t.label.split(":")[1:2] in BUILT]
    if not built:
        return None
    last = max(built, key=lambda t: t.at)
    return last, c.inv.clock.now() - last.at, VARS["wk_bench_rest"][kind(last)]


def rest(c):
    """The rest since the last build or test this machine's task queue lists ended: a jsc build's heat leaves a short
    benchmark slow for 8 minutes, a whole port's for 15 (Q5, provisional until K7)."""
    found = rested(c)
    if found is None:
        return DoctorRow("rest", OK, "no build or test has ended")
    last, since, need = found
    if since < need:
        return DoctorRow("rest", BAD, "%s since %s ended, and a benchmark rests %s after a %s build" % (minutes(since), last.label, minutes(need), kind(last)),
                         "wait %s" % minutes(need - since + 59))
    return DoctorRow("rest", OK, "%s since %s ended" % (minutes(since), last.label))


def resting(inv, task):
    """A build or test that ended less than the longest rest ago: `wk rm` and `wk gc` leave it in pueue's list, where the
    rest guard reads it whatever workspace is removed (K11), and `wk gc` takes it once it is older."""
    return task.ended and task.label.split(":")[1:2] in BUILT and inv.clock.now() - task.at < max(VARS["wk_bench_rest"].values())


def rest_left(c):
    found = rested(c)
    return max(0, found[2] - found[1]) if found else 0


def uptime_left(c):
    up = booted(c)[1]
    return max(0, VARS["wk_bench_uptime"] - up) if up is not None else 0


def tasks(c):
    """No other task of wk's runs or waits on this machine: a build beside a benchmark is its heat and load. Read by a
    benchmark's task, only a task running outside wk's one group counts: pueue starts none of that group beside it."""
    busy = [t for t in c.inv.tasks(c.m).status() if not t.ended and not (c.task and (t.state != seams.RUNNING or t.group == GROUP))]
    if busy:
        return DoctorRow("other tasks", BAD, ", ".join("%s %s" % (t.label or t.id, t.state) for t in busy),
                         "wait for them: `wk status` on %s lists them" % c.conf.name)
    return DoctorRow("other tasks", OK, "none")


def busiest(c):
    """No process takes more than a share of a core over a second, but the system's own measured on tolken
    (wk_bench_cpu_excepted) and this reading's top. Read before queuing while a task of wk's runs, a busy process waits:
    a build or a test is its compilers and its tests, which end with it, and the benchmark's task, queued behind it,
    reads this guard again at its start, where a process still busy runs nothing. Which process a task started is not
    read (a process tree, per system): a busy one of no task's is then named at the task's start, not before queuing."""
    r = c.m.run(MAC_TOP if c.conf.kind == "mac" else TOP)
    if not r.ok:
        return DoctorRow("cpu", UNKNOWN, said(r, "top"))
    try:
        found = processes(r.out)
    except (ValueError, IndexError):
        return DoctorRow("cpu", UNKNOWN, "`top` is not read")
    share, excepted = VARS["wk_bench_cpu_share"], set(VARS["wk_bench_cpu_excepted"]) | {"top"}
    over = sorted(((cpu, name) for pid, cpu, name in found if cpu > share and name not in excepted and pid != os.getpid()), reverse=True)
    named = ", ".join("%s takes %.0f%% of a core" % (name, cpu) for cpu, name in over)
    running = [t.label or str(t.id) for t in c.inv.tasks(c.m).status() if t.state == seams.RUNNING] if over and not c.task else []
    if running:
        return DoctorRow("cpu", WAITS, "%s, while %s runs" % (named, ", ".join(running)), "wait for it: the task reads the cpu again at its start")
    if over:
        return DoctorRow("cpu", BAD, named, "end it on %s, or wait for it" % c.conf.name)
    return DoctorRow("cpu", OK, "no process above %d%% of a core" % share)


def processes(out):
    """[(pid, % of a core, the program's name)] of top's last screen: its last header line names the columns (procps'
    PID ... %CPU ... COMMAND; a Mac's PID %CPU COMMAND, the name cut to 16 characters)."""
    lines = out.splitlines()
    head = max(i for i, line in enumerate(lines) if line.split()[:1] == ["PID"])
    columns = lines[head].split()
    pid, cpu, command = columns.index("PID"), columns.index("%CPU"), columns.index("COMMAND")
    return [(int(words[pid]), float(words[cpu].replace(",", ".")), " ".join(words[command:]))
            for words in (line.split() for line in lines[head + 1:]) if len(words) > command]


def products(c):
    """The build the benchmark measures is there, a jsc preset's jsc or a port's products directory, and of the commit the
    workspace's checkout is at: what `wk build` recorded when it last built the preset (webkit.built). In an A/B, both
    arms' builds, and the first that is not is the reading."""
    found = [built(c, ws) for ws in (c.ws, c.against) if ws]
    bad = [row for row in found if row.status != OK]
    return bad[0] if bad else DoctorRow("products", OK, "; ".join(row.detail for row in found))


def built(c, ws):
    """A build of the preset queued or running ahead (K21a: a chain of builds and benches queued at once, which pueue runs
    in order) is waited for: the benchmark's task reads the products again at its start, where the build has ended."""
    out = ws.path + "/build"
    path = webkit.products(c.preset, out)
    path += ("/jsc" if c.conf.kind == "mac" else "/bin/jsc") if c.preset.jsc_only else ""
    rebuild = "wk build %s %s" % (ws.name, c.preset.name)
    label = "%s:build:%s" % (ws.name, c.preset.name)
    ahead = [t for t in c.inv.tasks(c.m).status() if t.label == label and not t.ended] if not c.task else []
    if ahead:
        return DoctorRow("products", WAITS, "%s is %s, and the task reads its products at its start" % (label, ahead[0].state),
                         "wait for it: `wk status %s --wait`" % ws.name)
    if not c.m.exists(path):
        return DoctorRow("products", BAD, "%s has no %s" % (ws.name, path), rebuild)
    head = c.m.run(["git", "-C", ws.path + "/src", "rev-parse", "HEAD"])
    if not head.ok:
        return DoctorRow("products", UNKNOWN, said(head, "git rev-parse HEAD"))
    record = webkit.record(c.m.read(webkit.built(c.preset, out)))
    if record is None:
        return DoctorRow("products", BAD, "%s records no commit it was built of" % path, rebuild)
    head = head.out.strip()
    if record[0] != head:
        return DoctorRow("products", BAD, "%s is of %s, and %s is at %s" % (path, record[0][:12], ws.name, head[:12]), rebuild)
    return DoctorRow("products", OK, "%s, of %s" % (path, head[:12]))


def image(c):
    """A bench board runs its bench image: upstream's version file is there and names the target of the board's image
    preset. Read over ssh from the board's builder (c.m is the board, as root); a board that does not answer is unknown,
    never absent. The reading is the whole line, hash and all, for K21b-5 and 6 to compare with the SDK's line a slot's
    wk-built holds."""
    want, boot = webkit.target(webkit.resolve(c.conf.get("image"), LINUX[0])), "wk board boot %s" % c.conf.name
    try:
        line = (c.m.read(VERSION) or "").strip()
    except Unreachable:
        return DoctorRow("image", UNKNOWN, "%s does not answer ssh" % c.conf.name, "%s; if it still does not answer, check its power" % boot)
    if not line:
        return DoctorRow("image", BAD, "%s has no %s: it is not the bench image" % (c.conf.name, VERSION), boot)
    if line.split()[0] != want:
        return DoctorRow("image", BAD, "%s, and %s runs %s's" % (line, c.conf.name, want),
                         "flash %s's image onto its medium (`wk build --help` says how), then %s" % (c.conf.get("image"), boot))
    return DoctorRow("image", OK, line)


def binary(c):
    """The browser running on a bench board is a slot's whole: for a benchmark, the slot of the preset the workspace
    built; for `wk doctor --on <board>`, the slot each process's executable is in."""
    return running(c.m, slot.path(c.ws.name, c.preset.name) if c.ws and c.preset else None)


def running(board, under=None):
    """The `binary` reading of `board` (its Machine, as root): every WPEWebProcess runs `<under>/bin/WPEWebProcess` and
    maps `<under>/lib/`'s libWPEWebKit, the file there now (the same inode: the slot's, which its deploy checked against
    its manifest); with no `under`, each process against the slot its executable is in. Bad names the other executable
    or library: the image's own, another slot's, or a slot's file replaced since the process started (a deploy moved a
    new slot over it). The file's sha256 is not read here: hashing a library of tens of MB on the board while a benchmark
    runs is noise in the leg, and the inode says the file mapped is the one the deploy checked.

    No WPEWebProcess is ok ("no browser running"): `wk doctor` between benchmarks, and a leg's reading taken after its
    browser closed. A leg's reading proves the binary only if it is taken while the browser runs, which K21b-6's legs must
    arrange (the old tree's driver read it in add_additional_results, before closing the browser); otherwise this is a
    check of each launch only where it is read during one."""
    name = board.name
    try:
        r = board.run(["sh", "-c", RUNNING])
    except Unreachable:
        return DoctorRow("binary", UNKNOWN, "%s does not answer ssh" % name, "wk board boot %s" % name)
    lines = r.out.splitlines()
    if not r.ok or lines[-1:] != ["read"]:
        return DoctorRow("binary", UNKNOWN, said(r, "the read of its WPEWebProcess"))
    found = [(line.split("\t") + [""] * 6)[1:6] for line in lines if line.startswith("process\t")]
    if not found:
        return DoctorRow("binary", OK, "no browser running")
    end = "end that browser on %s (`pkill -x WPEWebProcess` there), or `wk build <ws> wpe-release --on %s` to deploy the slot again" % (name, name)
    seen = []
    for pid, exe, inode, lib, now in found:
        top = under or (exe.split("/bin/")[0] if exe.startswith(slot.ROOT + "/") else None)
        if exe.endswith(DELETED):
            return DoctorRow("binary", BAD, "WPEWebProcess %s runs %s, removed since it started: its slot was replaced under it" % (pid, exe[:-len(DELETED)]), end)
        if top is None or exe != top + "/bin/WPEWebProcess":
            return DoctorRow("binary", BAD, "WPEWebProcess %s runs %s, %s" % (pid, exe, "not %s/bin/WPEWebProcess" % top if top else "which is no slot's"), end)
        if not lib.startswith(top + "/lib/"):
            return DoctorRow("binary", BAD, "WPEWebProcess %s maps %s, not %s/lib's" % (pid, lib or "no libWPEWebKit", top), end)
        if inode != now:
            return DoctorRow("binary", BAD, "WPEWebProcess %s maps a %s replaced since it started" % (pid, lib), end)
        seen.append("%s: %s with %s" % (pid, exe, lib))
    return DoctorRow("binary", OK, "WPEWebProcess " + "; ".join(seen))


GUARDS = (
    Guard("lid", MAC, lid),
    Guard("session", MAC, session),
    Guard("screen capture", MAC, screen_capture, browser=True),
    Guard("accessibility", MAC, accessibility),
    Guard("panels", MAC, panels, fix=panels_fix),
    Guard("charger", MAC, charger),
    Guard("low power", MAC, low_power),
    Guard("thermal", MAC, thermal),
    Guard("display", MAC, display, fix=display_fix),
    Guard("time machine", MAC, time_machine),
    Guard("spotlight", MAC, spotlight),
    Guard("updates", MAC, updates),
    Guard("uptime", MAC, uptime, waits=True, left=uptime_left),
    Guard("load", SERVERS, load, waits=True),
    Guard("rest", SERVERS, rest, waits=True, left=rest_left),
    Guard("other tasks", SERVERS, tasks, waits=True),
    Guard("cpu", SERVERS, busiest),
    Guard("products", SERVERS, products, bench=True),
    Guard("image", BOARD, image),
    Guard("binary", BOARD, binary),
)


def fix(inv, conf):
    """[(guard name, what its fix said)] of each guard of this machine that has a fix, after running it: its last line,
    or why it failed."""
    c, done = context(inv, conf, task=True), []
    for guard in GUARDS:
        if guard.fix and conf.kind in guard.kinds:
            r = guard.fix(c)
            done.append((guard.name, (r.out.strip().splitlines() or [""])[-1] if r.ok else "failed: " + said(r, guard.name)))
    return done


def context(inv, conf, ws=None, preset=None, task=False, against=None):
    return Context(inv, conf, inv.machine(conf.name), ws, preset, task, against)


def read(inv, conf, ws=None, preset=None, task=False, against=None, which=lambda guard: True):
    """[(guard, its reading)] on the machine `conf`, for a benchmark of `preset` in `ws` (against the workspace `against`
    in an A/B) when they are given, by its own task when `task`; of the guards `which` takes. A read that wk itself
    refuses (pueue not answering) is unknown; a machine that does not answer is that, for the caller."""
    c, found = context(inv, conf, ws, preset, task, against), []
    for guard in GUARDS:
        if (conf.kind not in guard.kinds or (guard.bench and preset is None) or (guard.browser and preset is not None and preset.jsc_only)
                or not which(guard)):
            continue
        try:
            row = guard.read(c)
        except Unreachable:
            raise
        except Refused as e:
            row = DoctorRow(guard.name, UNKNOWN, str(e).split("\n")[0])
        if row is not None:
            found.append((guard, dataclasses.replace(row, status=WAITS) if guard.waits and row.status == BAD else row))
    return found

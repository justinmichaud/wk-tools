"""The conditions a benchmark runs in, as one table (PLAN.md, Track K): `wk doctor`'s benchmark rows and what `wk bench`
reads before it queues, so the two never disagree.

A guard is a row: its name, the kinds of machine it applies to (a bench board's are read over ssh from its builder),
how it is read, and whether only time ends it. Its reading is a DoctorRow: ok, bad (MISSING; WAITS for a guard that
only time ends) or unknown, with the person's remedy; unknown is a reading that could not be taken and is never ok. A read that finds the guard does not apply to this
machine (a Mac with no lid, no battery) gives None, and there is no row.

`waits`: only time ends it (the rest after a build, the load, the uptime after a restart, another task): its bad
reading is WAITS, which `wk bench` does not refuse (its task waits for it) and `wk doctor` does not count as missing.
The cpu waits (busiest): a busy process before queuing or at a task's start is read again until it ends, and after a
leg every process's share of the whole leg is what counts.
`left`: for one whose end can be computed (the rest, the uptime), the seconds until it, which a benchmark's task sleeps
once; the others it reads again. `bench`: read for a benchmark alone, which names the build it measures. The panels,
and so the screen capture their images need, are read for every guarded suite, a jsc preset's too (micro on a server reads
the products alone, suites.guarded): a banner's animation is
WindowServer's and the cpu's, whatever runs. `fix`: wk puts it right itself, with no person (the person, 2026-12-03: "We should lower the brightness before each bench run too"): a benchmark's
task runs it at its start and then reads the guard, and `wk bench` does not refuse it bad before queuing; `wk doctor`
reports it as it is. It returns the Result of the command it ran. `restore`: what the task's end puts back of what its
fix changed (K22: the machine is the task's for the run alone), returning a Result as `fix` does. `each`: a guard only
time ends that is waited for before every leg, not only at the run's start (a board's temperature).

A reading that compares with the one before it (a board's throttle bits, its kernel's log) reads `c.before`: {guard name:
its detail} of the task's previous reading, None outside a task; its detail starts with what it compares.

A bench board's rows (K21b-6) are read over ssh, as root, from its builder, by the same reader; a board that does not
answer reads unknown on every row, naming `wk board boot`."""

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
from wk.tasks import GROUP, status

BAD = MISSING
MAC, LINUX, BOARD = ("mac",), ("linux",), ("board",)
SERVERS = MAC + LINUX
# A bench board's image says what it is in upstream's own file (cross-toolchain-helper writes it into the image: "<target>
# <hash>", the hash over the target's confs, the helper and the image extras; PLAN.md K21b-2).
VERSION = "/usr/share/cross-target-info-version"
# Held, the bench image stays up: without the file its watchdog reboots it (lib/wk/bench/yocto/wk-bench.bb, K21b-4).
HOLD = "/run/wk-keep-running"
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
# How many active displays are not the built-in one: CoreGraphics' active list, which leaves out a closed lid's panel
# (read over ssh on tolken, 2026-12-22, lid closed: one display, not built-in, the main one).
ATTACHED = ["/usr/bin/python3", "-I", "-c", "\n".join((
    "import ctypes",
    "cg = ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')",
    "cg.CGDisplayIsBuiltin.restype, cg.CGDisplayIsBuiltin.argtypes = ctypes.c_bool, [ctypes.c_uint32]",
    "ids, n = (ctypes.c_uint32 * 16)(), ctypes.c_uint32()",
    "if cg.CGGetActiveDisplayList(16, ids, ctypes.byref(n)) != 0: raise SystemExit('CGGetActiveDisplayList failed')",
    "print(sum(not cg.CGDisplayIsBuiltin(ids[i]) for i in range(n.value)))"))]
THERMAL = ["sudo", "-n", "powermetrics", "--samplers", "thermal", "-n", "1", "-i", "1"]
# top's second screen: each process's share of a core over the interval between the two (a Mac's top takes whole
# seconds). Not a Mac's ps, whose %cpu is the last second's or so: a burst of 0.06 s reads as 9% (STATUS.md).
TOP = ["top", "-b", "-n", "2", "-d", "0.5", "-w", "512"]
MAC_TOP = ["top", "-l", "2", "-s", "1", "-stats", "pid,cpu,command"]
# Every process's cumulative cpu time (procps', a Mac's and BusyBox's ps all take these columns; BusyBox's takes no -A).
PS = ["sh", "-c", "ps -A -o pid,time,comm 2>/dev/null || ps -o pid,time,comm"]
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
# The main display's refresh rate, as CoreGraphics reads its mode (read over ssh on tolken, 2026-12-22: 50.00, the
# attached display); a built-in panel's mode names no rate and reads 0.
REFRESH = ["/usr/bin/python3", "-I", "-c", "\n".join((
    "import ctypes",
    "cg = ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')",
    "cg.CGMainDisplayID.restype = ctypes.c_uint32",
    "cg.CGDisplayCopyDisplayMode.restype, cg.CGDisplayCopyDisplayMode.argtypes = ctypes.c_void_p, [ctypes.c_uint32]",
    "cg.CGDisplayModeGetRefreshRate.restype, cg.CGDisplayModeGetRefreshRate.argtypes = ctypes.c_double, [ctypes.c_void_p]",
    "mode = cg.CGDisplayCopyDisplayMode(cg.CGMainDisplayID())",
    "print('%.2f' % (cg.CGDisplayModeGetRefreshRate(mode) if mode else -1))"))]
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
# screen `unseen` alone; the last line is `read <windows on screen>`. A panel's line carries, fourth, what it says: the
# static texts of its owner's windows through the Accessibility API, which the task holds (the accessibility row), so
# a reading names the alert and not only its owner (tolken, 2026-12-11: an agent could not see what a panel said, and
# looking put up another, extra-tooling-issues.md 12); nothing where the task may not use that API. Before the
# preflight, as it needs no image, the ordinary window of a regular application (layer 0, not transparent, not an
# allowed owner's) prints `window <owner> <title>`: the windows row's, which the panel lines skip (tolken, 2026-12-11:
# Safari's window over MiniBrowser's hung a collection, extra-tooling-issues.md 18). The list is taken once.
PANEL_ALLOWED = ("Window Server", "Dock", "MiniBrowser")
PANELS = ["/usr/bin/python3", "-I", "-c", "\n".join((
    "import site, sys",
    "sys.path.append(site.getusersitepackages())",
    "import AppKit, Quartz as q",
    "from ApplicationServices import AXIsProcessTrusted, AXUIElementCopyAttributeValue, AXUIElementCreateApplication",
    "ALLOWED = %r" % (PANEL_ALLOWED,),
    "def regular(w):",
    "    app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(w.get('kCGWindowOwnerPID', 0))",
    "    return app is not None and app.activationPolicy() == AppKit.NSApplicationActivationPolicyRegular",
    "def title(w):",
    "    return ' '.join((w.get('kCGWindowName') or '').split())",
    "def said(pid):",
    "    found = []",
    "    def walk(e, depth):",
    "        err, role = AXUIElementCopyAttributeValue(e, 'AXRole', None)",
    "        if err == 0 and role == 'AXStaticText':",
    "            err, v = AXUIElementCopyAttributeValue(e, 'AXValue', None)",
    "            if err == 0 and v: found.append(' '.join(str(v).split()))",
    "        err, kids = AXUIElementCopyAttributeValue(e, 'AXChildren', None)",
    "        for k in (kids or []) if err == 0 and depth < 12 else []: walk(k, depth + 1)",
    "    if AXIsProcessTrusted():",
    "        err, wins = AXUIElementCopyAttributeValue(AXUIElementCreateApplication(pid), 'AXWindows', None)",
    "        for w in (wins or []) if err == 0 else []: walk(w, 0)",
    "    return ' | '.join(found)[:300]",
    "windows = q.CGWindowListCopyWindowInfo(q.kCGWindowListOptionOnScreenOnly, q.kCGNullWindowID) or []",
    "for w in windows:",
    "    owner = w.get('kCGWindowOwnerName') or '?'",
    "    if owner not in ALLOWED and w.get('kCGWindowLayer', 0) == 0 and w.get('kCGWindowAlpha', 1) and regular(w):",
    "        print('window\\t%s\\t%s' % (owner, title(w)))",
    "if not q.CGPreflightScreenCaptureAccess():",
    "    sys.exit(print('unseen'))",
    "for w in windows:",
    "    owner, layer = w.get('kCGWindowOwnerName') or '?', w.get('kCGWindowLayer', 0)",
    "    if layer < 0 or owner in ALLOWED or not w.get('kCGWindowAlpha', 1) or (regular(w) and layer == 0):",
    "        continue",
    "    image = q.CGWindowListCreateImage(q.CGRectNull, q.kCGWindowListOptionIncludingWindow, w['kCGWindowNumber'], q.kCGWindowImageBoundsIgnoreFraming)",
    "    if image is None:",
    "        print('unseen\\t%s\\t%s' % (owner, title(w)))",
    "    elif bytes(q.CGDataProviderCopyData(q.CGImageGetDataProvider(image))).strip(bytes(1)):",
    "        print('panel\\t%s\\t%s\\t%s' % (owner, title(w), said(w.get('kCGWindowOwnerPID', 0))))",
    "print('read %d' % len(windows))"))]
# The windows row's fix: every regular application that owns such a window hidden (NSRunningApplication's hide, which
# the person undoes by clicking it; never terminate: nothing is quit), the allowed owners never; prints `hidden <n>:
# <owner>, ...` last. The windows are listed as PANELS lists them, once.
HIDE = ["/usr/bin/python3", "-I", "-c", "\n".join((
    "import site, sys",
    "sys.path.append(site.getusersitepackages())",
    "import AppKit, Quartz as q",
    "ALLOWED = %r" % (PANEL_ALLOWED,),
    "hidden, seen = [], set()",
    "for w in q.CGWindowListCopyWindowInfo(q.kCGWindowListOptionOnScreenOnly, q.kCGNullWindowID) or []:",
    "    owner, pid = w.get('kCGWindowOwnerName') or '?', w.get('kCGWindowOwnerPID', 0)",
    "    if owner in ALLOWED or pid in seen or w.get('kCGWindowLayer', 0) != 0 or not w.get('kCGWindowAlpha', 1):",
    "        continue",
    "    app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)",
    "    if app is None or app.activationPolicy() != AppKit.NSApplicationActivationPolicyRegular:",
    "        continue",
    "    seen.add(pid)",
    "    if app.hide():",
    "        hidden.append(owner)",
    "print('hidden %d%s' % (len(hidden), ': ' + ', '.join(hidden) if hidden else ''))"))]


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
    before: dict = None
    legged: bool = False     # a task's reading after a leg has run (the temperature's band applies between legs alone)
    since: tuple = None      # after a leg: (when it started, the processes' cpu times then: cpu_times), for busiest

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
    fix: Callable = None
    restore: Callable = None
    each: bool = False


def said(r, what):
    return " ".join((r.err or r.out).split()) or "`%s` did not answer" % what


def lid(c):
    """A Mac laptop's lid is open, or closed with a display attached that the benchmark's browser draws on: closed with
    none, the Mac runs in clamshell mode with no screen (2026-12-02's legs, all void). The person, 2026-12-22: "tolken
    bench runs should use the attached screen instead of requiring the lid to be up so the screen doesn't get
    destroyed": its built-in panel, held lit day and night with the display never sleeping, wears. Closed, the attached
    display is the main one, whose brightness DisplayServices cannot set (the display row is then absent). A Mac with no
    lid (IOPMrootDomain holds no AppleClamshellState) has no row."""
    r = c.m.run(LID)
    if not r.ok:
        return DoctorRow("lid", UNKNOWN, said(r, "ioreg"))
    state = re.findall(r'"AppleClamshellState" = (\w+)', r.out)
    if not state:
        return None
    if state == ["No"]:
        return DoctorRow("lid", OK, "open")
    shown = c.m.run(ATTACHED)
    if not shown.ok or not shown.out.strip().isdigit():
        return DoctorRow("lid", UNKNOWN, "closed, and " + (said(shown, "CoreGraphics") if not shown.ok else "CoreGraphics did not list the displays"))
    if int(shown.out) == 0:
        return DoctorRow("lid", BAD, "closed, with no display attached: a benchmark run is void",
                         "attach a display to %s, or open its lid, at it" % c.conf.name)
    return DoctorRow("lid", OK, "closed, drawing on the attached display")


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


def signed(c):
    """The pueued a Mac's launchd agent runs: a copy of the pin's at one path for every pin, signed by wk's own identity,
    so macOS's consents to it outlive a pin (the pueue role's sign.yml, K22)."""
    return "%s/pueue/pueued" % c.inv.wk_home_on(c.m)


def screen_capture(c):
    """The logged-in session's pueued may record the screen: the panels guard reads each window's image through it
    (PANELS), and macOS's TCC asks the consent of the process responsible for it, which for a task is pueued itself
    (tccd's log on tolken, 2026-12-03: AUTHREQ_ATTRIBUTION responsible=.../pueued; over ssh it is the ssh server, a
    Mac's sshd since 2026-12-04, tailscaled before: a read over ssh says nothing of a task's). So it is read as a task,
    by a one-shot task's preflight, which raises no panel. run-benchmark's screenshots, which wanted it too, are skipped
    by wk's harness (harness.py, K22). The setup's task asks for it where it is missing (the bench role's screen.yml),
    which raises macOS's panel; answering it is a person's, at the Mac's screen, once for the signed pueued."""
    pueued = signed(c)
    r = c.inv.tasks(c.m).read(SCREEN, SCREEN_TIMEOUT)
    last = (r.out.splitlines() or [""])[-1].strip()
    if not r.ok or last not in ("0", "1"):
        return DoctorRow("screen capture", UNKNOWN, said(r, "a task's preflight") if not r.ok else "a task's preflight printed %r" % last)
    if last == "0":
        return DoctorRow("screen capture", BAD, "pueued may not record the screen, and the panels guard reads windows' images",
                         "at the screen of %s, answer the panel pueued raises during `wk machine setup %s` (typed on %s): Open System "
                         "Settings, and pueued switched on in Privacy & Security, Screen & System Audio Recording; with no panel, there: +, "
                         "shift-command-G %s, Open" % (c.conf.name, c.conf.name, c.inv.fleet.controller.name, pueued))
    return DoctorRow("screen capture", OK, "pueued may record the screen")


def accessibility(c):
    """The logged-in session's pueued may use the Accessibility API: the panels guard's fix closes Notification Center's
    notifications through it (dismiss.py), and macOS's TCC asks the consent of the process responsible, pueued for a
    task, as for the screen capture. Read as a task; AXIsProcessTrusted raises no panel. The setup's task asks for it
    where it is missing (the bench role's accessibility.yml), which raises macOS's panel; answering it is a person's, at
    the Mac's screen, once for the signed pueued."""
    pueued = signed(c)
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
    named = lambda found: ", ".join(("%s's %r" % (w[1], w[2]) if w[2] else w[1]) + (" saying %r" % w[3] if len(w) > 3 and w[3] else "") for w in found)
    unseen, shown = [w for w in lines if w[0] == "unseen" and len(w) == 3], [w for w in lines if w[0] == "panel" and len(w) in (3, 4)]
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


def windows(c):
    """No other application's ordinary window is on screen: the panels row's invariant, "nothing but the browser is drawn
    over the desktop", which a regular application's window breaks as a panel does, and which PANELS' panel lines skip
    on purpose (the panels row is notifications, alerts and consents, its fix dismissing Notification Center's). On
    tolken, 2026-12-11, a PGO collection of Speedometer 3 in MiniBrowser hung twice: Safari, started by `open` one second
    after an agent on that Mac published an Artifact page, put its window over MiniBrowser's; macOS reported MiniBrowser
    occluded ("window occluded 1" in its log), WebKit stopped requestAnimationFrame, and SP3 waited in its first suite
    until the harness's timeout (extra-tooling-issues.md 18). Read by the same task's script as the panels, whose
    `window` lines come before the Screen Recording preflight: a reader that may not record the screen (`unseen` alone)
    still gives this row. Its fix hides each such application (never quits it); a leg read bad after it is void, as
    under a panel."""
    r = c.inv.tasks(c.m).read(PANELS, SCREEN_TIMEOUT)
    lines = [line.split("\t") for line in r.out.splitlines()]
    last = lines[-1][0].strip() if lines else ""
    if not r.ok or not (last == "unseen" or re.fullmatch(r"read \d+", last)):
        return DoctorRow("windows", UNKNOWN, said(r, "a task's window list") if not r.ok else "a task's window list did not end")
    found = [w for w in lines if w[0] == "window" and len(w) == 3]
    if found:
        return DoctorRow("windows", BAD, "on screen: " + ", ".join("%s's %r" % (w[1], w[2]) if w[2] else w[1] for w in found),
                         "wk hides them at a benchmark's start (nothing is quit); otherwise the window is yours, at the screen of %s"
                         % c.conf.name)
    return DoctorRow("windows", OK, "no other application's window on screen")


def windows_fix(c):
    """Every regular application with an ordinary window on screen hidden by a task through HIDE (reversible: the person
    unhides it; nothing is quit), which prints `hidden <n>: <owner>, ...` last."""
    return c.inv.tasks(c.m).read(HIDE, SCREEN_TIMEOUT)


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
    One sample of powermetrics, root's, at its shortest interval. Read before queuing while a task of wk's runs, a pressure
    above Nominal waits, as a busy process does (busiest): the task is the heat (tolken, 2026-12-06 17:50: Heavy while
    a PGO build's gen compiled refused `wk ab`'s first bench), and the benchmark's task, queued behind it, sleeps out the
    rest at its start (run.start) and then reads this guard again, where a pressure still above Nominal runs nothing."""
    r = c.m.run(THERMAL)
    level = re.findall(r"Current pressure level: (\w+)", r.out)
    if not r.ok or len(level) != 1:
        return DoctorRow("thermal", UNKNOWN, said(r, "powermetrics"))
    if level != ["Nominal"]:
        running = [t.label or str(t.id) for t in c.inv.tasks(c.m).status() if t.state == seams.RUNNING] if not c.task else []
        if running:
            return DoctorRow("thermal", WAITS, "the pressure is %s, while %s runs" % (level[0], ", ".join(running)),
                             "wait for it: the task rests and reads it again at its start")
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


def refresh(c):
    """The main display refreshes at wk_display_refresh, 60 Hz: a page's requestAnimationFrame runs at the display's rate,
    and MotionMark's plan is 60 fps (the person, 2026-12-22, of tolken's attached display at 1280x720 50 Hz: "Do 60hz").
    Setting it is a person's, in System Settings: on tolken, CoreGraphics' CGDisplaySetDisplayMode and
    CGConfigureDisplayWithDisplayMode returned success from ssh's session, the logged-in one and pueued's, and the display
    stayed at 50 Hz (a resolution change too), so wk has no fix. A display whose mode names no rate (a built-in panel,
    which reads 0) has no row."""
    r = c.m.run(REFRESH)
    last = (r.out.splitlines() or [""])[-1].strip()
    if not r.ok or not re.fullmatch(r"-?\d+\.\d+", last) or float(last) < 0:
        return DoctorRow("refresh", UNKNOWN, said(r, "CoreGraphics") if not r.ok else "CoreGraphics did not read the main display's mode")
    rate, pin = float(last), VARS["wk_display_refresh"]
    if rate == 0:
        return None
    if abs(rate - pin) >= 0.5:
        return DoctorRow("refresh", BAD, "the main display refreshes at %g Hz, not %d" % (rate, pin),
                         "at the screen of %s: System Settings, Displays, Refresh rate %d Hertz" % (c.conf.name, pin))
    return DoctorRow("refresh", OK, "%g Hz" % rate)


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


seconds = status.seconds


def cpu_times(m):
    """{pid: (the program's name, its cpu seconds so far)} of every process on `m` (PS), or None where ps is not read."""
    r = m.run(PS)
    return status.cpu_times(r.out) if r.ok else None


def busiest(c):
    """No process takes more than a share of a core, but the system's own measured on tolken (wk_bench_cpu_excepted)
    and this reading's top. Before a task and at its start, over top's second: a busy process waits (a build or a test
    is its compilers and its tests, which end with it; a daemon's spike of a second ends by itself: tolken, 2026-12-11,
    launchd at 30% refused a collection on an idle Mac, extra-tooling-issues.md 15), the task reading it again every
    wk_bench_poll, and one still busy when the wait runs out runs nothing. After a leg, over the whole leg (`c.since`):
    a process's cpu time at the leg's end less that at its start, over the leg's length, so a daemon's second at the
    leg's end (sandboxd at 91% as the browser exited, 2026-12-11, extra-tooling-issues.md 14) is nothing, and an agent's
    process at 11% throughout is what it is. A process that began or ended during the leg is not counted."""
    if c.since:
        return over_the_leg(c)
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


def over_the_leg(c):
    start, before = c.since
    now = cpu_times(c.m) if before is not None else None
    if now is None:
        return DoctorRow("cpu", UNKNOWN, "`ps` is not read, so no process's share of the leg is known")
    elapsed = max(c.inv.clock.now() - start, 1.0)
    share, excepted = VARS["wk_bench_cpu_share"], set(VARS["wk_bench_cpu_excepted"])
    over = sorted(((100 * (used - before[pid][1]) / elapsed, name) for pid, (name, used) in now.items()
                   if pid in before and before[pid][0] == name and name not in excepted and pid != os.getpid()), reverse=True)
    over = [(cpu, name) for cpu, name in over if cpu > share]
    if over:
        return DoctorRow("cpu", BAD, ", ".join("%s took %.0f%% of a core over the leg" % (name, cpu) for cpu, name in over), "end it on %s" % c.conf.name)
    return DoctorRow("cpu", OK, "no process above %d%% of a core over the leg (%d s)" % (share, elapsed))


def processes(out):
    """[(pid, % of a core, the program's name)] of top's last screen: its last header line names the columns (procps'
    PID ... %CPU ... COMMAND; a Mac's PID %CPU COMMAND, the name cut to 16 characters; BusyBox's PID ... %CPU COMMAND, the
    share printed with its %)."""
    lines = out.splitlines()
    head = max(i for i, line in enumerate(lines) if line.split()[:1] == ["PID"])
    columns = lines[head].split()
    pid, cpu, command = columns.index("PID"), columns.index("%CPU"), columns.index("COMMAND")
    return [(int(words[pid]), float(words[cpu].rstrip("%").replace(",", ".")), " ".join(words[command:]))
            for words in (line.split() for line in lines[head + 1:]) if len(words) > command]


def products(c):
    """The build the benchmark measures is there, a jsc preset's jsc or a port's products directory, and of the commit the
    workspace's checkout is at: what `wk build` recorded when it last built the preset (webkit.built). In an A/B, both
    arms' builds, and the first that is not is the reading."""
    found = [built(c, ws) for ws in (c.ws, c.against) if ws]
    bad = [row for row in found if row.status != OK]
    return bad[0] if bad else DoctorRow("products", OK, "; ".join(row.detail for row in found))


def ahead(inv, m, ws, preset, flashes=True):
    """The tasks on `m` of a build of `preset` in `ws` that have not ended: `<ws>:build:<preset>`, or a PGO build's three,
    `:gen`, `:collect` and `:use` (lib/wk/bench/pgo.py); and, with `flashes`, the workspace's flashes of its image to a
    board (`<ws>:flash:<board>`, K21b-23). A benchmark is queued `--after` them all (wk.cmd.bench); a flash after the
    builds alone (wk.cmd.board_flash: one board's flash owes nothing to another's, which its own group serializes;
    the Pi 4's write waited on the Pi 5's install, 2026-12-08)."""
    return [t for t in inv.tasks(m).status() if not t.ended
            and (t.label.split(":")[:3] == [ws.name, "build", preset.name] or (flashes and t.label.split(":")[:2] == [ws.name, "flash"]))]


def built(c, ws):
    """A build of the preset queued or running ahead (K21a: a chain of builds and benches queued at once) is waited for:
    the benchmark's task is queued after it (pueue's --after, wk.cmd.bench), and reads the products at its start."""
    out = ws.path + "/build"
    path = webkit.products(c.preset, out)
    path += ("/jsc" if c.conf.kind == "mac" else "/bin/jsc") if c.preset.jsc_only else ""
    rebuild = "wk build %s %s" % (ws.name, c.preset.name)
    found = ahead(c.inv, c.m, ws, c.preset) if not c.task else []
    if found:
        return DoctorRow("products", WAITS, "%s is %s, and the task is queued after it" % (found[0].label, found[0].state),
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
    # wk's patches are part of what was built (webkit.PATCHES): a build with others, or other versions of them, is not this one.
    if not webkit.same_patches(record[2], c.preset):
        return DoctorRow("products", BAD, "%s was built with wk's patches as they were (%s), not as they are" % (path, record[2] or "none"), rebuild)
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
    # A board's medium is its bench image whole, so no reboot changes what it runs: an image change is a reflash.
    flash = "flash %s's image onto its medium (`wk build --help` says how), then %s" % (c.conf.get("image"), boot)
    if not line:
        return DoctorRow("image", BAD, "%s has no %s: it is not the bench image" % (c.conf.name, VERSION), flash)
    if line.split()[0] != want:
        return DoctorRow("image", BAD, "%s, and %s runs %s's" % (line, c.conf.name, want), flash)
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


# A bench board's guards (PLAN.md K21b-6; AB-STATUS.md K21b, "Noise on a board"). Each reading is one ssh command of POSIX
# sh and tools BusyBox has, as the slot's (slot.py), and the Raspberry Pi's vcgencmd. Nothing is read during a leg.
# The cpufreq policy of each core: its governor, its floor and its maximum (kHz); then the clock the firmware runs the
# cores at, which is the real one: scaling_cur_freq is what Linux asked for, and the two have differed on a Pi 4.
CPUFREQ = r"""for c in /sys/devices/system/cpu/cpu[0-9]*/cpufreq; do
    echo "${c%/cpufreq} $(cat $c/scaling_governor) $(cat $c/scaling_min_freq) $(cat $c/cpuinfo_max_freq)"
done
vcgencmd measure_clock arm
"""
# The governor performance and the floor raised to the maximum, read back; the image boots at performance already
# (bench.conf's cpufreq.default_governor), so the floor is what a run changes.
CPUFREQ_FIX = r"""for c in /sys/devices/system/cpu/cpu[0-9]*/cpufreq; do
    echo performance > $c/scaling_governor && cat $c/cpuinfo_max_freq > $c/scaling_min_freq || exit
done
echo "performance, the floor at $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_min_freq) kHz"
"""
CPUFREQ_RESTORE = r"""for c in /sys/devices/system/cpu/cpu[0-9]*/cpufreq; do
    cat $c/cpuinfo_min_freq > $c/scaling_min_freq || exit
done
echo "the floor back at $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_min_freq) kHz"
"""
# The real clock may read a little off the policy's maximum (a Pi 4 at 1500 MHz reads 1500398464 Hz): within 1% is
# pinned. A first guess: the first live reading of each board says.
PINNED = 0.99
THROTTLED = ["vcgencmd", "get_throttled"]
# get_throttled's bits (the firmware's documentation): 0 to 3 what holds now (under-voltage, the arm clock capped,
# throttled, the soft temperature limit), 16 to 19 the same "has occurred since boot", which stay set.
NOW, SINCE = ("under-voltage", "the clock capped", "throttling", "the soft temperature limit"), 16
TEMPERATURE = ["vcgencmd", "measure_temp"]
# Every model throttles from 80 °C (85 with temp_limit's default; the Pi 3B+'s 60 °C soft limit is why bench.conf pins
# it at 1200 MHz).
HOT = 80.0
# A leg starts within this of wk_leg_temp (55 °C: above idle, under the Pi 5's 60 °C fan step), between legs.
BAND = 2.0
# What a leg did to the board, read before and after it and printed as deltas, never a void (a memory regression would
# void its own evidence): the kernel's swap-outs, major faults and allocation stalls, the memory pressure's total stall
# time (PSI, microseconds), and the interrupts of the Wi-Fi (brcmfmac, SDIO), the SD card (mmc) and the USB host (xhci,
# the Pi 4's SSD), summed over the cores. One line a count, `name=value`.
ACTIVITY = r"""awk '/^(pswpout|pgmajfault|allocstall_normal|allocstall_movable) / { print $1 "=" $2 }' /proc/vmstat
sed -n 's/^some .*total=\([0-9]*\).*/psi-memory=\1/p' /proc/pressure/memory 2>/dev/null
awk '/brcmfmac|mmc|xhci/ { n = 0; for (i = 2; i <= NF && $i ~ /^[0-9]+$/; i++) n += $i; print "irq-" $NF "=" n }' /proc/interrupts
"""
CHRONYD = ["systemctl", "is-active", "chronyd"]
# NTP slews CLOCK_MONOTONIC, which performance.now() and JSC's MonotonicTime read (chrony's maxslewrate is 83333 ppm): the
# clock is synchronised first (up to 60 tries, 0.1 s) where chronyc is there to wait with (a board's image may not have it,
# or have it outside a login's PATH: the Pi 5's run of 2026-12-15 died on "chronyc: command not found"), then chronyd stops
# for the run and starts at its end. A sync that never comes still fails the fix.
CHRONYD_FIX = ["sh", "-c", "PATH=$PATH:/usr/sbin:/sbin; if command -v chronyc >/dev/null; then chronyc waitsync 60 0.1; fi "
               "&& systemctl stop chronyd && echo synchronised, chronyd stopped"]
CHRONYD_RESTORE = ["sh", "-c", "systemctl start chronyd && echo chronyd started"]
# What else may run on a bench board is nothing: every process of another login (a terminal's: whatever holds a pts; a
# task's ssh holds none), and any browser left (cog, the image's own; MiniBrowser and the WPE processes; netdata), the
# old tree's clear.sh. Killed, then counted.
PROCESSES_FIX = ["sh", "-c", r"""n=0
for p in $(pgrep -x cog; pgrep -x MiniBrowser; pgrep '^WPE'; pgrep -x netdata; for t in /dev/pts/[0-9]*; do fuser "$t" 2>/dev/null; done); do
    kill -9 $p 2>/dev/null && n=$((n+1))
done
echo "killed $n"
"""]
# procps' and BusyBox's top both take these, and both name their columns PID ... %CPU ... COMMAND.
BOARD_TOP = ["top", "-b", "-n", "2", "-d", "1"]
CACHE = ["sh", "-c", 'printf "%s\\n" "${XDG_CACHE_HOME-}"']
# Each connector of the DRM cards: its status and its EDID in hex; then whether weston's socket is there, which a leg's
# MiniBrowser draws on (slot.WESTON).
SCREENS = r"""for d in /sys/class/drm/card*-*; do
    echo "${d##*/} $(cat $d/status) $(od -An -v -tx1 $d/edid 2>/dev/null | tr -d ' \n')"
done
test -S "$0/$1" && echo socket
"""
SCREEN_MODE = (1920, 1080, 60)
# The kernel's driver bound to each DRM card, and /dev/dri.
CARDS = r"""for c in /sys/class/drm/card[0-9]*; do
    case ${c##*/} in *-*) continue ;; esac
    echo "${c##*/} $(basename "$(readlink $c/device/driver)")"
done
echo "dev $(ls /dev/dri | tr '\n' ' ')"
"""
# The Pi's GPU drivers: v3d renders on the Pi 4 and 5, vc4 displays (and renders on the Pi 3, whose v3d is vc4's).
GPU = ("v3d", "vc4")
# Below this a leg's end leaves no room for the next leg's payload in the page cache (Speedometer 3 is 119 MB), whose
# loads would then read the medium, and the OOM killer is near on the Pi 3's 931 MB: so it is a void, and above it a
# reading. A first number, as K18 says of every board number, for the first A/A to correct.
MEMORY_FLOOR_MB = 100
DMESG = ["sh", "-c", "cat /proc/uptime && dmesg"]
# What a result must name and two arms must share (K21b-17): the firmware's version, the bootloader's (the Pi 4 and 5;
# the Pi 3 has none), the kernel and its page size, the kernel's command line (THP's state read back too).
FIRMWARE = r"""echo "firmware $(vcgencmd version | tr '\n' ' ')"
echo "bootloader $(vcgencmd bootloader_version 2>/dev/null | head -n 1)"
echo "kernel $(uname -r), $(getconf PAGESIZE) byte pages"
echo "cmdline $(cat /proc/cmdline)"
echo "thp $(cat /sys/kernel/mm/transparent_hugepage/enabled)"
"""
# The kernel's lines that void a leg they appear in (Krun's rule, a line is a reading first: these are the ones the old
# lab saw spoil a board's leg: under-voltage and throttling, the OOM killer, a USB reset of the SSD, brcmfmac's Wi-Fi
# driver reassociating). A guess to be corrected by the measured list K22 asks for.
VOIDING = re.compile(r"Under-voltage|throttl|\boom|Out of memory|usb .* reset|brcmfmac", re.I)


def first(c, name, pattern):
    """What the task's previous reading of the guard `name` began with, by `pattern`'s group 1, or None."""
    found = re.match(pattern, (c.before or {}).get(name) or "")
    return found.group(1) if found else None


def governor(c):
    """The governor performance and the real clock pinned at the maximum; in a benchmark's task, the floor raised to the
    maximum too (its fix), which its end puts back."""
    r = c.m.run(["sh", "-c", CPUFREQ])
    lines = r.out.splitlines()
    cores = [line.split() for line in lines[:-1]]
    clock = re.fullmatch(r"frequency\(\d+\)=(\d+)", lines[-1].strip()) if lines else None
    if not r.ok or not clock or not cores or any(len(words) != 4 or not words[2].isdigit() or not words[3].isdigit() for words in cores):
        return DoctorRow("governor", UNKNOWN, said(r, "the cpufreq read"))
    hz, top = int(clock.group(1)), max(int(words[3]) for words in cores)
    wrong = sorted({"%s's governor is %s" % (words[0].rsplit("/", 1)[-1], words[1]) for words in cores if words[1] != "performance"})
    if c.task:
        wrong += ["%s's floor is %s kHz, not %s" % (words[0].rsplit("/", 1)[-1], words[2], words[3]) for words in cores if words[2] != words[3]]
    if hz < PINNED * top * 1000:
        wrong.append("the cores run at %d MHz, not %d" % (hz // 1000000, top // 1000))
    if wrong:
        return DoctorRow("governor", BAD, "; ".join(wrong), "a benchmark's task sets the governor and the floor at its start: "
                         "a clock that does not follow is the firmware's (`vcgencmd get_throttled` on %s)" % c.conf.name)
    return DoctorRow("governor", OK, "performance, the cores at %d MHz" % (hz // 1000000))


def governor_fix(c):
    return c.m.run(["sh", "-c", CPUFREQ_FIX])


def governor_restore(c):
    return c.m.run(["sh", "-c", CPUFREQ_RESTORE])


def bits(value, at):
    return [name for i, name in enumerate(NOW) if value >> (at + i) & 1]


def throttled(c):
    """Nothing caps the cores now, and in a benchmark's task the firmware's "has occurred" bits are those of the reading
    before (a cap, an under-voltage or a soft limit inside a leg shows there without polling during it); the first
    reading records them."""
    r = c.m.run(THROTTLED)
    found = re.fullmatch(r"throttled=(0x[0-9a-fA-F]+)", r.out.strip())
    if not r.ok or not found:
        return DoctorRow("throttled", UNKNOWN, said(r, "vcgencmd get_throttled"))
    value, before = int(found.group(1), 16), first(c, "throttled", r"(0x[0-9a-f]+)")
    since = ", since boot: " + ", ".join(bits(value, SINCE)) if bits(value, SINCE) else ""
    now = bits(value, 0)
    if now:
        return DoctorRow("throttled", BAD, "%#x: now %s" % (value, ", ".join(now)), "power and cool %s: the firmware's own documentation "
                         "names a 5 V 5 A supply for the Pi 5, 3 A for the Pi 4" % c.conf.name)
    if before is not None and value >> SINCE & 0xF != int(before, 16) >> SINCE & 0xF:
        return DoctorRow("throttled", BAD, "%#x: during the leg, %s" % (value, ", ".join(sorted(set(bits(value, SINCE)) - set(bits(int(before, 16), SINCE))))),
                         "power and cool %s" % c.conf.name)
    return DoctorRow("throttled", OK, "%#x%s" % (value, since))


def temperature(c):
    """Below 80 °C, where every model throttles; and between a task's legs, not above BAND over wk_leg_temp, waited for as
    the rest is (Krun's rule; K21b-16): the firmware lowers SDRAM refresh when the SoC is cool, so memory bandwidth depends
    on temperature with no throttle bit set, and a leg that starts in the same state as the last measures the same board.
    At the task's start the ceiling alone (`legged` is false): the warm-up leg brings a cold board toward the band. A
    board under it is not waited for: idle, it only cools, so the wait could not end but by wk_bench_wait (moose,
    2026-12-18 02:3x: the Pi 5 with its cooler idled at 46 °C and ended a Speedometer leg at 49.9, and every leg would
    have waited its two hours); the leg before warmed it as much as a leg does, which is the state the next starts in."""
    r = c.m.run(TEMPERATURE)
    found = re.fullmatch(r"temp=(\d+(?:\.\d+)?)'C", r.out.strip())
    if not r.ok or not found:
        return DoctorRow("temperature", UNKNOWN, said(r, "vcgencmd measure_temp"))
    degrees = float(found.group(1))
    if degrees >= HOT:
        return DoctorRow("temperature", BAD, "%.1f °C, and a leg starts below %.0f" % (degrees, HOT), "let %s cool" % c.conf.name)
    target = VARS["wk_leg_temp"]
    if c.legged and degrees - target > BAND:
        return DoctorRow("temperature", BAD, "%.1f °C, and a leg starts within %.0f of %.0f" % (degrees, BAND, target), "the task waits for it")
    if c.legged and target - degrees > BAND:
        return DoctorRow("temperature", OK, "%.1f °C, under %.0f: as warm as the leg before left it" % (degrees, target))
    return DoctorRow("temperature", OK, "%.1f °C" % degrees)


def clock(c):
    """In a benchmark's task chronyd is stopped (its fix waits for the sync first); outside one it runs, as the end of the
    task leaves it."""
    r = c.m.run(CHRONYD)
    state = r.out.strip()
    if state not in ("active", "inactive", "failed"):
        return DoctorRow("clock", UNKNOWN, said(r, "systemctl is-active chronyd"))
    if c.task and state == "active":
        return DoctorRow("clock", BAD, "chronyd runs, and NTP slews the clock a leg measures with", "a benchmark's task stops it at its start")
    if not c.task and state != "active":
        return DoctorRow("clock", BAD, "chronyd is %s, and nothing keeps the clock" % state, "`systemctl start chronyd` on %s" % c.conf.name)
    return DoctorRow("clock", OK, "chronyd stopped for the run" if c.task else "chronyd runs; a benchmark's task stops it, synchronised, for its run")


def clock_fix(c):
    return c.m.run(CHRONYD_FIX)


def clock_restore(c):
    return c.m.run(CHRONYD_RESTORE)


def swap(c):
    """No swap: a leg that swaps measures the medium. The Pi 3's zram is the exception, as its image's (bench.conf)."""
    text = c.m.read("/proc/swaps")
    if text is None:
        return DoctorRow("swap", UNKNOWN, "%s has no /proc/swaps" % c.conf.name)
    on = [line.split()[0] for line in text.splitlines()[1:] if line.strip()]
    pi3 = (webkit.target(webkit.resolve(c.conf.get("image"), LINUX[0])) or "").startswith("rpi3")
    wrong = [name for name in on if not (pi3 and name.startswith("/dev/zram"))]
    if wrong:
        return DoctorRow("swap", BAD, "swap on: " + ", ".join(wrong), "`swapoff %s` on %s; its image has none" % (" ".join(wrong), c.conf.name))
    return DoctorRow("swap", OK, "zram alone: " + ", ".join(on) if on else "none")


def quiet(c):
    """No process takes more than a share of a core over a second but the reading's own top and the tailnet's (the cpu
    guard's rule); its fix killed the foreign ones at the start."""
    r = c.m.run(BOARD_TOP)
    if not r.ok:
        return DoctorRow("processes", UNKNOWN, said(r, "top"))
    try:
        found = processes(r.out)
    except (ValueError, IndexError):
        return DoctorRow("processes", UNKNOWN, "`top` is not read")
    share, excepted = VARS["wk_bench_cpu_share"], set(VARS["wk_bench_cpu_excepted"]) | {"top"}
    # BusyBox's top names a process by its whole command line, procps' by its name.
    over = sorted(((cpu, name) for _, cpu, name in found if cpu > share and name.split()[0].rsplit("/", 1)[-1] not in excepted), reverse=True)
    if over:
        return DoctorRow("processes", BAD, ", ".join("%s takes %.0f%% of a core" % (name, cpu) for cpu, name in over),
                         "a benchmark's task kills other logins' processes and any browser at its start; end the rest on %s" % c.conf.name)
    return DoctorRow("processes", OK, "no process above %d%% of a core" % share)


def processes_fix(c):
    return c.m.run(PROCESSES_FIX)


def cache(c):
    """The browser starts on an empty cache each launch (a warm one never started the benchmark on the Pi 3 and failed 4 of
    6 Pi 5 sp3 legs): run-benchmark's linux driver gives every iteration a HOME of its own (LinuxBrowserDriver.prepare_env,
    at 13718b2e4da9), under which the cache is, unless XDG_CACHE_HOME names another place for every launch."""
    r = c.m.run(CACHE)
    if not r.ok:
        return DoctorRow("cache", UNKNOWN, said(r, "the read of XDG_CACHE_HOME"))
    if r.out.strip():
        return DoctorRow("cache", BAD, "XDG_CACHE_HOME is %s for every launch" % r.out.strip(), "unset it in root's profile on %s" % c.conf.name)
    return DoctorRow("cache", OK, "each launch's, under the HOME run-benchmark gives it")


def mode(edid):
    """The preferred mode an EDID names, its first detailed timing (bytes 54 to 71: the pixel clock in 10 kHz, then the
    active and blanking pixels and lines, their high bits shared): (width, height, Hz), or None."""
    if len(edid) < 72 or edid[:8] != b"\x00\xff\xff\xff\xff\xff\xff\x00" or not edid[54] | edid[55]:
        return None
    d = edid[54:72]
    width, hblank = d[2] | (d[4] & 0xF0) << 4, d[3] | (d[4] & 0x0F) << 8
    height, vblank = d[5] | (d[7] & 0xF0) << 4, d[6] | (d[7] & 0x0F) << 8
    return width, height, (d[0] | d[1] << 8) * 10000 / ((width + hblank) * (height + vblank))


def screen(c):
    """A connected display whose preferred mode (the one weston takes) is 1920x1080 at 60 Hz, as every board's plug's EDID
    is, and weston's socket there: what a browser leg draws on."""
    r = c.m.run(["sh", "-c", SCREENS, slot.WESTON["XDG_RUNTIME_DIR"], slot.WESTON["WAYLAND_DISPLAY"]])
    if not r.ok:
        return DoctorRow("display", UNKNOWN, said(r, "the DRM connectors' read"))
    lines = r.out.splitlines()
    connected = [line.split() for line in lines if line.split()[1:2] == ["connected"]]
    if not connected:
        return DoctorRow("display", BAD, "no display is connected", "plug %s's display in, then `wk board boot %s`" % (c.conf.name, c.conf.name))
    name, found = connected[0][0], mode(bytes.fromhex(connected[0][2]) if len(connected[0]) > 2 else b"")
    if found is None:
        return DoctorRow("display", UNKNOWN, "%s gives no EDID mode" % name)
    width, height, hz = found
    if (width, height, round(hz)) != SCREEN_MODE:
        return DoctorRow("display", BAD, "%s is %dx%d at %.2f Hz, not %dx%d at %d" % ((name, width, height, hz) + SCREEN_MODE),
                         "plug a %dx%d %d Hz display into %s" % (SCREEN_MODE + (c.conf.name,)))
    if "socket" not in lines:
        return DoctorRow("display", BAD, "%s, and weston has no socket at %s/%s" % (name, slot.WESTON["XDG_RUNTIME_DIR"], slot.WESTON["WAYLAND_DISPLAY"]),
                         "`systemctl restart weston` on %s" % c.conf.name)
    return DoctorRow("display", OK, "%s, %dx%d at %.2f Hz, weston's socket" % (name, width, height, hz))


def gpu(c):
    """The Pi's GPU drivers are bound and /dev/dri/card0 is there. Which driver a browser maps (v3d_dri or vc4_dri, not
    pixman or swrast) is readable only while it runs (/proc/<pid>/maps), which nothing reads during a leg."""
    r = c.m.run(["sh", "-c", CARDS])
    lines = [line.split() for line in r.out.splitlines()]
    dev = [words[1:] for words in lines if words[:1] == ["dev"]]
    if not r.ok or not dev:
        return DoctorRow("gpu", UNKNOWN, said(r, "the DRM cards' read"))
    drivers = sorted({words[1] for words in lines if len(words) == 2 and words[0] != "dev"})
    if "card0" not in dev[0] or not set(drivers) & set(GPU):
        return DoctorRow("gpu", BAD, "the DRM cards' drivers are %s, /dev/dri holds %s" % (", ".join(drivers) or "none", " ".join(dev[0]) or "nothing"),
                         "the image's kernel binds %s: reflash %s (`wk build --help` says how)" % (" or ".join(GPU), c.conf.name))
    return DoctorRow("gpu", OK, "%s; /dev/dri/card0" % ", ".join(drivers))


def firmware(c):
    """The firmware, the bootloader, the kernel and its page size, the command line, THP: a reading, kept with every run,
    never a void; a result names them, and two arms share them by construction (one image)."""
    r = c.m.run(["sh", "-c", FIRMWARE])
    lines = [" ".join(line.split()) for line in r.out.splitlines() if line.strip()]
    if not r.ok or not any(line.startswith("firmware ") for line in lines):
        return DoctorRow("firmware", UNKNOWN, said(r, "vcgencmd version"))
    return DoctorRow("firmware", OK, "; ".join(lines))


# The EEPROM's settings a result must name and the first install sets once (PLAN.md K21b-24, Q36): the boot order (the
# bench medium first), the bootloader's watchdog and its restarts; the Pi 3 has no EEPROM (its bootcode.bin reads none).
EEPROM = ["sh", "-c", "vcgencmd bootloader_config 2>/dev/null | grep -E '^(BOOT_ORDER|BOOT_WATCHDOG_TIMEOUT|MAX_RESTARTS)=' | tr '\\n' ' '; echo"]


def eeprom(c):
    """The EEPROM's boot order, watchdog and restarts, a reading; "no EEPROM" on a board whose firmware has none."""
    r = c.m.run(EEPROM)
    if not r.ok:
        return DoctorRow("eeprom", UNKNOWN, said(r, "vcgencmd bootloader_config"))
    text = " ".join(r.out.split())
    return DoctorRow("eeprom", OK, text or "no EEPROM (bootcode.bin boots this model)")


def activity(c):
    """What a leg did to the board (ACTIVITY), as deltas from the task's previous reading: a reading, never a void."""
    r = c.m.run(["sh", "-c", ACTIVITY])
    now = dict((m.group(1), int(m.group(2))) for m in re.finditer(r"^(\S+)=(\d+)$", r.out, re.M))
    if not r.ok or not now:
        return DoctorRow("activity", UNKNOWN, said(r, "the read of /proc/vmstat, /proc/pressure/memory and /proc/interrupts"))
    if "allocstall_normal" in now or "allocstall_movable" in now:
        now["allocstall"] = now.pop("allocstall_normal", 0) + now.pop("allocstall_movable", 0)
    before = dict((m.group(1), int(m.group(2))) for m in re.finditer(r"(\S+)=(\d+)", (c.before or {}).get("activity") or ""))
    return DoctorRow("activity", OK, " ".join("%s=%d%s" % (k, v, "(+%d)" % (v - before[k]) if k in before else "") for k, v in sorted(now.items())))


def memory(c):
    """MemAvailable at a leg's end, a reading; a void below MEMORY_FLOOR_MB."""
    found = re.search(r"^MemAvailable:\s+(\d+) kB", c.m.read("/proc/meminfo") or "", re.M)
    if not found:
        return DoctorRow("memory", UNKNOWN, "%s's /proc/meminfo has no MemAvailable" % c.conf.name)
    mb = int(found.group(1)) // 1024
    if mb < MEMORY_FLOOR_MB:
        return DoctorRow("memory", BAD, "%d MB available, below %d" % (mb, MEMORY_FLOOR_MB), "`top` on %s says what holds it" % c.conf.name)
    return DoctorRow("memory", OK, "%d MB available" % mb)


def stamp(line):
    """A kernel line's seconds since boot; 0 for a line that has none (a continuation)."""
    found = re.match(r"\[\s*(\d+(?:\.\d+)?)\]", line)
    return float(found.group(1)) if found else 0


def dmesg(c):
    """The kernel's lines since the task's previous reading (the leg's start), kept in guards.json: a reading first; a void
    on a line VOIDING matches. Its stamps are seconds since boot, as /proc/uptime's first field (BusyBox's dmesg has no
    -T, and the wall clock it would translate to is the one chronyd no longer keeps)."""
    r = c.m.run(DMESG)
    lines = r.out.splitlines()
    up = re.match(r"(\d+(?:\.\d+)?) ", lines[0] if lines else "")
    if not r.ok or not up:
        return DoctorRow("dmesg", UNKNOWN, said(r, "dmesg"))
    since = first(c, "dmesg", r"at (\d+(?:\.\d+)?) s")
    if since is None:
        return DoctorRow("dmesg", OK, "at %s s: %d lines since boot" % (up.group(1), len(lines) - 1))
    new = [line for line in lines[1:] if stamp(line) > float(since)]
    voiding = [line for line in new if VOIDING.search(line)]
    detail = "at %s s: %d lines since %s s%s" % (up.group(1), len(new), since, "".join(" | " + line for line in new))
    if voiding:
        return DoctorRow("dmesg", BAD, detail, "the leg's lines are in guards.json; %d void it" % len(voiding))
    return DoctorRow("dmesg", OK, detail)


def slotted(c):
    """Each arm's slot on the board is the build the workspace holds on the builder: the products guard of the builder
    (the cross build there and of the checkout's commit, a build queued ahead waited for), then the slot's wk-built, which
    its deploy copied beside the manifest it checked, the builder's wk-built to the byte."""
    here = dataclasses.replace(c, m=c.inv.here, conf=c.inv.fleet.here)
    found = []
    for ws in (c.ws, c.against):
        if ws is None:
            continue
        row = built(here, ws)
        if row.status != OK:
            return dataclasses.replace(row, remedy="%s --on %s" % (row.remedy, c.conf.name)) if row.remedy and row.remedy.startswith("wk build ") else row
        at = slot.path(ws.name, c.preset.name)
        mine, theirs = c.inv.here.read(webkit.built(c.preset, ws.path + "/build")), c.m.read(at + "/" + webkit.BUILT)
        if theirs != mine:
            return DoctorRow("products", BAD, "%s on %s is %s, not %s's build" % (at, c.conf.name, "another build" if theirs else "no slot", ws.name),
                             "wk build %s %s --on %s" % (ws.name, c.preset.name, c.conf.name))
        found.append("%s, of %s" % (at, (webkit.record(theirs) or ("?",))[0][:12]))
    return DoctorRow("products", OK, "; ".join(found))


GUARDS = (
    Guard("lid", MAC, lid),
    Guard("session", MAC, session),
    Guard("screen capture", MAC, screen_capture),
    Guard("accessibility", MAC, accessibility),
    Guard("panels", MAC, panels, fix=panels_fix),
    Guard("windows", MAC, windows, fix=windows_fix),
    Guard("charger", MAC, charger),
    Guard("low power", MAC, low_power),
    Guard("thermal", MAC, thermal),
    Guard("display", MAC, display, fix=display_fix),
    Guard("refresh", MAC, refresh),
    Guard("time machine", MAC, time_machine),
    Guard("spotlight", MAC, spotlight),
    Guard("updates", MAC, updates),
    Guard("uptime", MAC, uptime, waits=True, left=uptime_left),
    Guard("load", SERVERS, load, waits=True),
    Guard("rest", SERVERS, rest, waits=True, left=rest_left),
    Guard("other tasks", SERVERS, tasks, waits=True),
    Guard("cpu", SERVERS, busiest, waits=True),
    Guard("products", SERVERS, products, bench=True),
    Guard("image", BOARD, image),
    Guard("firmware", BOARD, firmware),
    Guard("eeprom", BOARD, eeprom),
    Guard("products", BOARD, slotted, bench=True),
    Guard("binary", BOARD, binary),
    Guard("governor", BOARD, governor, fix=governor_fix, restore=governor_restore),
    Guard("throttled", BOARD, throttled),
    Guard("temperature", BOARD, temperature, waits=True, each=True),
    Guard("clock", BOARD, clock, fix=clock_fix, restore=clock_restore),
    Guard("swap", BOARD, swap),
    Guard("processes", BOARD, quiet, fix=processes_fix),
    Guard("cache", BOARD, cache),
    Guard("display", BOARD, screen),
    Guard("gpu", BOARD, gpu),
    Guard("memory", BOARD, memory),
    Guard("activity", BOARD, activity),
    Guard("dmesg", BOARD, dmesg),
)


def fix(inv, conf, what="fix"):
    """[(guard name, what its fix said)] of each guard of this machine that has a fix, after running it: its last line,
    or why it failed; with `what` "restore", of each that has a restore. A board that does not answer fails each."""
    c, done = context(inv, conf, task=True), []
    for guard in GUARDS:
        if getattr(guard, what) and conf.kind in guard.kinds:
            try:
                r = getattr(guard, what)(c)
            except Unreachable:
                done.append((guard.name, "failed: %s does not answer ssh" % conf.name))
                continue
            done.append((guard.name, (r.out.strip().splitlines() or [""])[-1] if r.ok else "failed: " + said(r, guard.name)))
    return done


def context(inv, conf, ws=None, preset=None, task=False, against=None, before=None, legged=False, since=None):
    return Context(inv, conf, inv.machine(conf.name), ws, preset, task, against, before, legged, since)


def read(inv, conf, ws=None, preset=None, task=False, against=None, which=lambda guard: True, before=None, legged=False, since=None):
    """[(guard, its reading)] on the machine `conf`, for a benchmark of `preset` in `ws` (against the workspace `against`
    in an A/B) when they are given, by its own task when `task`; of the guards `which` takes. A read that wk itself
    refuses (pueue not answering) is unknown; a server that does not answer is that, for the caller. `before`: the task's
    previous reading, {guard name: its detail}; `since`: after a leg, (when it started, cpu_times then)."""
    c, found = context(inv, conf, ws, preset, task, against, before, legged, since), []
    for guard in GUARDS:
        if conf.kind not in guard.kinds or (guard.bench and preset is None) or not which(guard):
            continue
        try:
            row = guard.read(c)
        except Unreachable:
            if conf.kind not in BOARD:
                raise
            row = DoctorRow(guard.name, UNKNOWN, "%s does not answer ssh" % conf.name, "wk board boot %s" % conf.name)
        except Refused as e:
            row = DoctorRow(guard.name, UNKNOWN, str(e).split("\n")[0])
        if row is not None:
            # A guard only time ends waits, but the cpu over a leg (busiest with `since`) is the leg's reading, and bad is bad.
            waits = guard.waits and row.status == BAD and not (c.since and guard.read is busiest)
            found.append((guard, dataclasses.replace(row, status=WAITS) if waits else row))
    return found

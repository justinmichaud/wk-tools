"""The benchmark guards (wk.bench.guards) as `wk doctor` shows them on a server: each read on the fake machine, ok, bad,
unknown or waiting, with the person's remedy."""

import os
import subprocess
import sys
import sysconfig
import tempfile
import unittest

from tests.provision import BOOT, CLAMSHELL, DISPLAY, LID, MAC_SCREEN, SLEEP_DISABLED, THERMAL, console, lanes, mac, mac_top, provisioned, server, top
from tests.test_provision_doctor import MAC_SETUP, SMALL, rows
from tests.world import World
from wk.bench import guards
from wk.core.errors import Refused
from wk.core.machine import Result
from wk.core.vars import VARS


class Guards(unittest.TestCase):
    here = "mac"

    def setUp(self):
        lanes(self, "tests.provision.own")
        self.w = World(confs=SMALL, here=self.here)
        self.m = self.w.machines[self.here]
        server(self.m)
        provisioned(self.m)
        if self.here == "mac":
            mac(self.m)
        self.m.on(("date", "+%s"), lambda call: "%d\n" % self.w.clock.now())     # the clock row, as the fake clock moves

    def rows(self):
        r = self.w.wk("doctor")
        self.assertEqual(r.effects, [])
        return r.code, rows(r.out)

    def row(self, name):
        return self.rows()[1].get(name)


# CoreGraphics and AppKit as guards.PANELS calls them through pyobjc, for its run by this machine's python3: the windows
# on screen are WINDOWS, a window's image is the bytes IMAGES holds for it (None: no image), and the regular
# applications are REGULAR's pids.
FAKE_QUARTZ = """
kCGWindowListOptionOnScreenOnly, kCGNullWindowID, CGRectNull, kCGWindowListOptionIncludingWindow, kCGWindowImageBoundsIgnoreFraming = 1, 0, None, 8, 1
from windows import WINDOWS, IMAGES, GRANTED


def CGPreflightScreenCaptureAccess():
    return GRANTED


def CGWindowListCopyWindowInfo(option, relative):
    return WINDOWS


def CGWindowListCreateImage(rect, option, number, how):
    return IMAGES[number]


def CGImageGetDataProvider(image):
    return image


def CGDataProviderCopyData(data):
    return data
"""
# ApplicationServices as the script reads a panel's text: trusted only where the test says, the static texts SAID holds
# for an owner's pid, each under a window with a group between.
FAKE_AX = """
from windows import SAID, TRUSTED


def AXIsProcessTrusted():
    return TRUSTED


def AXUIElementCreateApplication(pid):
    return ("app", pid)


def AXUIElementCopyAttributeValue(element, attribute, _):
    kind, pid = element[0], element[1]
    if kind == "app" and attribute == "AXWindows":
        return 0, [("window", pid)]
    if kind == "window" and attribute == "AXChildren":
        return 0, [("group", pid)]
    if kind == "group" and attribute == "AXChildren":
        return 0, [("text", pid, t) for t in SAID.get(pid, [])]
    if kind == "text" and attribute == "AXRole":
        return 0, "AXStaticText"
    if kind == "text" and attribute == "AXValue":
        return 0, element[2]
    if attribute == "AXRole":
        return 0, "AX" + kind.capitalize()
    return -25204, None
"""

FAKE_APPKIT = """
from windows import REGULAR
NSApplicationActivationPolicyRegular = 0


class NSRunningApplication:
    def __init__(self, pid):
        self.pid = pid

    @staticmethod
    def runningApplicationWithProcessIdentifier_(pid):
        return NSRunningApplication(pid)

    def activationPolicy(self):
        return 0 if self.pid in REGULAR else 1

    def hide(self):
        return True
"""


def window(number, owner, layer, pid, name=None, alpha=1.0):
    return {"kCGWindowNumber": number, "kCGWindowOwnerName": owner, "kCGWindowLayer": layer, "kCGWindowOwnerPID": pid,
            "kCGWindowName": name, "kCGWindowAlpha": alpha}


class TestWhichWindowsAreAPanel(unittest.TestCase):
    """guards.PANELS run by this machine's python3 (as -I leaves it, with the user's site-packages of a HOME of the
    test's, where pyobjc is on a Mac) against a window server of the test's."""

    def read(self, windows, images, regular=(), granted=True, trusted=False, said=None, script=guards.PANELS):
        with tempfile.TemporaryDirectory() as home:
            site = sysconfig.get_path("purelib", "posix_user", vars={"userbase": home + "/.local"})
            os.makedirs(site)
            for name, text in (("Quartz", FAKE_QUARTZ), ("AppKit", FAKE_APPKIT), ("ApplicationServices", FAKE_AX),
                               ("windows", "WINDOWS, IMAGES, REGULAR, GRANTED, TRUSTED, SAID = %r, %r, %r, %r, %r, %r\n"
                                % (windows, images, regular, granted, trusted, said or {}))):
                with open("%s/%s.py" % (site, name), "w") as f:
                    f.write(text)
            r = subprocess.run([sys.executable] + script[1:], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=home,
                               env=dict(os.environ, HOME=home))
        return r.stdout.decode()

    def test_an_agents_window_or_one_above_normal_counts_where_its_image_shows_anything_and_the_browser_and_desktop_never(self):
        clear, drawn = bytes(16), bytes(12) + b"\xff\x10\x10\x10"
        windows = [window(1, "Window Server", 24, 169, "Menubar"), window(2, "Notification Center", 23, 437, "Notification Center"),
                   window(3, "Dock", 20, 29780, "Dock"), window(4, "universalAccessAuthWarn", 0, 22295, "Screen Recording"),
                   window(5, "MiniBrowser", 0, 500, "Speedometer"), window(6, "Finder", 0, 600), window(7, "Notification Center", -2147483601, 437, "Forecast"),
                   window(8, "Helper", 3, 700, "a\tfloating\nthing"), window(9, "SecurityAgent", 0, 800), window(10, "IOUIAgent", 0, 900, alpha=0.0),
                   window(11, "Safari", 0, 1100, "Apple"), window(12, "Safari", 0, 1100, "Ghost", alpha=0.0)]
        images = {1: drawn, 2: drawn, 3: drawn, 4: drawn, 5: drawn, 6: drawn, 7: drawn, 8: drawn, 9: None, 10: drawn, 11: drawn, 12: drawn}
        # A regular application's ordinary window is no panel but the windows row's, printed first and without an image
        # (tolken, 2026-12-11: Safari's over MiniBrowser's, extra-tooling-issues.md 18).
        self.assertEqual(self.read(windows, images, regular=(500, 600, 700, 1100)),
                         "window\tFinder\t\nwindow\tSafari\tApple\n"
                         "panel\tNotification Center\tNotification Center\t\npanel\tuniversalAccessAuthWarn\tScreen Recording\t\n"
                         "panel\tHelper\ta floating thing\t\nunseen\tSecurityAgent\t\nread 12\n")
        # With the Accessibility grant, what a panel says is read from its owner's windows (tolken, 2026-12-11: an agent could
        # not see what a panel said, and looking put up another).
        self.assertEqual(self.read(windows[3:4], images, trusted=True, said={22295: ["\"wk\" would like to record this computer's screen.", "Allow  Deny"]}),
                         "panel\tuniversalAccessAuthWarn\tScreen Recording\t\"wk\" would like to record this computer's screen. | Allow Deny\nread 1\n")
        # Notification Center's window over the whole screen, showing nothing.
        self.assertEqual(self.read(windows[:3], {**images, 2: clear}), "read 3\n")

    def test_a_reader_that_may_not_record_the_screen_takes_no_image_which_would_raise_macos_consent_panel(self):
        self.assertEqual(self.read([window(2, "Notification Center", 23, 437)], {}, granted=False), "unseen\n")
        # The window lines need no image, and come before the preflight.
        self.assertEqual(self.read([window(2, "Notification Center", 23, 437), window(11, "Safari", 0, 1100, "Apple")], {}, regular=(1100,), granted=False),
                         "window\tSafari\tApple\nunseen\n")

    def test_the_windows_fix_hides_each_regular_application_with_an_ordinary_window_once_and_never_the_browser(self):
        windows = [window(1, "Window Server", 24, 169, "Menubar"), window(2, "Notification Center", 23, 437, "Notification Center"),
                   window(5, "MiniBrowser", 0, 500, "Speedometer"), window(6, "Finder", 0, 600), window(8, "Helper", 3, 700, "floating"),
                   window(10, "IOUIAgent", 0, 900, alpha=0.0), window(11, "Safari", 0, 1100, "Apple"), window(12, "Safari", 0, 1100, "Start Page")]
        self.assertEqual(self.read(windows, {}, regular=(500, 600, 700, 900, 1100), script=guards.HIDE), "hidden 2: Finder, Safari\n")
        self.assertEqual(self.read(windows[:3], {}, regular=(500,), script=guards.HIDE), "hidden 0\n")


class TestTheMacsGuards(Guards):
    def test_a_closed_lid_is_missing_and_opening_it_is_a_persons_and_a_mac_with_no_lid_has_no_row(self):
        self.m.on(LID, CLAMSHELL % "Yes")
        r = self.w.wk("doctor")
        self.assertEqual(r.code, 1)
        self.assertIn("  MISSING  lid            closed, with no display attached: a benchmark run is void\n           fix: attach a display to mac, or open its lid, at it\n", r.out)
        self.assertEqual(r.effects, [])
        self.m.on(LID, Result(127, "", "sh: ioreg: command not found\n"))
        self.assertEqual(self.row("lid")[:2], ("unknown", "sh: ioreg: command not found"))
        self.m.on(LID, "")
        self.assertIsNone(self.row("lid"))

    def test_a_closed_lid_with_a_display_attached_is_ok_the_benchmark_draws_there(self):
        self.m.on(LID, CLAMSHELL % "Yes")
        self.m.on(tuple(guards.ATTACHED), "1\n")
        self.assertEqual(self.row("lid")[:2], ("ok", "closed, drawing on the attached display"))
        self.m.on(tuple(guards.ATTACHED), Result(1, "", "CGGetActiveDisplayList failed\n"))
        self.assertEqual(self.row("lid")[:2], ("unknown", "closed, and CGGetActiveDisplayList failed"))
        # Open, the displays are not read.
        self.m.on(LID, CLAMSHELL % "No")
        self.m.calls.clear()
        self.assertEqual(self.row("lid")[:2], ("ok", "open"))
        self.assertNotIn(tuple(guards.ATTACHED), [tuple(c.argv) for c in self.m.calls])

    def test_a_main_display_off_60_hz_is_missing_and_setting_it_is_a_persons_and_a_panel_with_no_rate_has_no_row(self):
        self.assertEqual(self.row("refresh")[:2], ("ok", "60 Hz"))
        self.m.on(tuple(guards.REFRESH), "50.00\n")
        self.assertEqual(self.row("refresh"), ("missing", "the main display refreshes at 50 Hz, not 60",
                                               "at the screen of mac: System Settings, Displays, Refresh rate 60 Hertz"))
        self.m.on(tuple(guards.REFRESH), "0.00\n")
        self.assertIsNone(self.row("refresh"))
        self.m.on(tuple(guards.REFRESH), Result(1, "", "Traceback\n"))
        self.assertEqual(self.row("refresh")[:2], ("unknown", "Traceback"))

    def test_a_remedy_names_the_machine_by_its_conf_not_as_the_machine_wk_runs_on_calls_itself(self):
        self.m.on(LID, CLAMSHELL % "Yes")
        self.m.name = "here"        # as wk.core.machine.Local names it
        self.w.seams["tasks"] = lambda inv, machine: self.w.tasks("mac")
        found = dict((row.name, row) for _, row in guards.read(self.w.inv("mac"), self.w.confs["mac"]))
        self.assertEqual(found["lid"].remedy, "attach a display to mac, or open its lid, at it")

    def test_a_locked_screen_or_nobody_at_it_is_missing_and_unlocking_it_is_a_persons(self):
        self.m.on(tuple(guards.ROOT), console(locked=True))
        self.assertEqual(self.rows(), (1, dict(self.rows()[1], session=("missing", "u's screen is locked", "unlock the screen of mac, at it"))))
        self.m.on(tuple(guards.ROOT), console(locked=False))
        self.assertEqual(self.row("session")[:2], ("ok", "u, unlocked"))
        self.m.on(tuple(guards.ROOT), console(on_console=False))
        self.assertEqual(self.row("session"), ("missing", "nobody is logged in at the screen",
                                               "log in at the screen of mac, or restart it: it logs its user in by itself"))
        self.m.on(tuple(guards.ROOT), "<?xml version=")
        self.assertEqual(self.row("session")[0], "unknown")

    def test_a_notification_or_panel_on_screen_is_missing_named_by_its_owner_and_title_and_read_by_a_task(self):
        self.assertEqual(self.row("panels")[:2], ("ok", "no notification or panel on screen"))
        self.assertIn(tuple(guards.PANELS), self.w.tasks("mac").reads)
        self.assertNotIn(tuple(guards.PANELS), [c.argv for c in self.m.calls if c.argv not in self.w.tasks("mac").reads])
        # What tolken showed on 2026-12-03 at 18:50: Notification Center's banners and tailscaled's consent panel.
        self.m.on(tuple(guards.PANELS), "panel\tNotification Center\tNotification Center\npanel\tuniversalAccessAuthWarn\tScreen Recording\nread 13\n")
        self.assertEqual(self.rows(), (1, dict(self.rows()[1], panels=(
            "missing", "on screen: Notification Center's 'Notification Center', universalAccessAuthWarn's 'Screen Recording'",
            "wk dismisses Notification Center's at a benchmark's start (the accessibility row); any other is yours, at the screen of mac"))))
        self.m.on(tuple(guards.PANELS), "panel\tIOUIAgent\t\tAllow accessory to connect? | Allow Don't Allow\nread 7\n")
        self.assertEqual(self.row("panels")[:2], ("missing", "on screen: IOUIAgent saying \"Allow accessory to connect? | Allow Don't Allow\""))
        self.m.on(tuple(guards.PANELS), "panel\tIOUIAgent\t\nread 7\n")
        self.assertEqual(self.row("panels")[1], "on screen: IOUIAgent")
        self.m.on(tuple(guards.PANELS), "unseen\tSecurityAgent\t\nread 7\n")
        self.assertEqual(self.row("panels")[:2], ("unknown", "no image of the window of SecurityAgent"))
        self.m.on(tuple(guards.PANELS), "unseen\n")
        self.assertEqual(self.row("panels")[:2], ("unknown", "the task may not record the screen, which reading a window's image needs (the screen capture row)"))
        self.m.on(tuple(guards.PANELS), "Traceback\n")
        self.assertEqual(self.row("panels")[:2], ("unknown", "a task's window list did not end"))
        self.m.on(tuple(guards.PANELS), Result(124, "", "the task did not end in 60 s"))
        self.assertEqual(self.row("panels")[:2], ("unknown", "the task did not end in 60 s"))

    def test_screen_recording_is_read_by_a_tasks_preflight_and_missing_names_the_signed_pueued_where_system_settings_grants_it(self):
        self.assertEqual(self.row("screen capture")[:2], ("ok", "pueued may record the screen"))
        self.assertEqual(self.w.tasks("mac").reads, [tuple(guards.SCREEN), tuple(guards.ACCESSIBILITY), tuple(guards.PANELS), tuple(guards.PANELS)])
        self.assertNotIn(tuple(guards.SCREEN), [c.argv for c in self.m.calls if c.argv not in self.w.tasks("mac").reads])
        self.m.on(tuple(guards.SCREEN), "0\n")
        self.assertEqual(self.rows(), (1, dict(self.rows()[1], **{"screen capture": (
            "missing", "pueued may not record the screen, and the panels guard reads windows' images",
            "at the screen of mac, answer the panel pueued raises during `wk machine setup mac` (typed on vault): Open System Settings, "
            "and pueued switched on in Privacy & Security, Screen & System Audio Recording; with no panel, there: +, shift-command-G "
            "/home/u/wk/pueue/pueued, Open")})))
        self.m.on(tuple(guards.SCREEN), Result(124, "", "the task did not end in 60 s"))
        self.assertEqual(self.row("screen capture")[:2], ("unknown", "the task did not end in 60 s"))
        self.m.on(tuple(guards.SCREEN), "Traceback\n")
        self.assertEqual(self.row("screen capture")[:2], ("unknown", "a task's preflight printed 'Traceback'"))

    def test_accessibility_is_read_by_a_task_and_missing_names_the_signed_pueued_where_system_settings_grants_it(self):
        self.assertEqual(self.row("accessibility")[:2], ("ok", "pueued may use the Accessibility API"))
        self.assertIn(tuple(guards.ACCESSIBILITY), self.w.tasks("mac").reads)
        self.assertNotIn(tuple(guards.ACCESSIBILITY), [c.argv for c in self.m.calls if c.argv not in self.w.tasks("mac").reads])
        self.m.on(tuple(guards.ACCESSIBILITY), "0\n")
        self.assertEqual(self.rows(), (1, dict(self.rows()[1], accessibility=(
            "missing", "pueued may not use the Accessibility API, and wk dismisses notifications through it",
            "at the screen of mac, answer the panel pueued raises during `wk machine setup mac` (typed on vault): Open System Settings, "
            "and pueued switched on in Privacy & Security, Accessibility; with no panel, there: +, shift-command-G "
            "/home/u/wk/pueue/pueued, Open"))))
        self.m.on(tuple(guards.ACCESSIBILITY), Result(124, "", "the task did not end in 60 s"))
        self.assertEqual(self.row("accessibility")[:2], ("unknown", "the task did not end in 60 s"))
        self.m.on(tuple(guards.ACCESSIBILITY), "Traceback\n")
        self.assertEqual(self.row("accessibility")[:2], ("unknown", "a task's read printed 'Traceback'"))

    def test_another_applications_window_on_screen_is_missing_read_without_screen_recording_and_its_fix_hides_the_application(self):
        self.assertEqual(self.row("windows")[:2], ("ok", "no other application's window on screen"))
        self.assertIn(tuple(guards.PANELS), self.w.tasks("mac").reads)
        # tolken, 2026-12-11: Safari's window, opened by `open` a second after an agent published an Artifact page, over
        # MiniBrowser's, which the panel lines skip on purpose (extra-tooling-issues.md 18).
        self.m.on(tuple(guards.PANELS), "window\tSafari\tApple\nwindow\tFinder\t\nread 9\n")
        self.assertEqual(self.rows(), (1, dict(self.rows()[1], windows=(
            "missing", "on screen: Safari's 'Apple', Finder",
            "wk hides them at a benchmark's start (nothing is quit); otherwise the window is yours, at the screen of mac"))))
        self.assertEqual(self.row("panels")[:2], ("ok", "no notification or panel on screen"))
        self.m.on(tuple(guards.PANELS), "window\tSafari\tApple\npanel\tIOUIAgent\t\nread 7\n")
        self.assertEqual((self.row("windows")[1], self.row("panels")[1]), ("on screen: Safari's 'Apple'", "on screen: IOUIAgent"))
        # Without Screen Recording the window lines come before the preflight's `unseen`: this row is read, the panels are not.
        self.m.on(tuple(guards.PANELS), "window\tSafari\tApple\nunseen\n")
        self.assertEqual((self.row("windows")[:2], self.row("panels")[0]), (("missing", "on screen: Safari's 'Apple'"), "unknown"))
        self.m.on(tuple(guards.PANELS), "unseen\n")
        self.assertEqual(self.row("windows")[:2], ("ok", "no other application's window on screen"))
        self.m.on(tuple(guards.PANELS), "Traceback\n")
        self.assertEqual(self.row("windows")[:2], ("unknown", "a task's window list did not end"))
        self.m.on(tuple(guards.PANELS), Result(124, "", "the task did not end in 60 s"))
        self.assertEqual(self.row("windows")[:2], ("unknown", "the task did not end in 60 s"))
        # Its fix, a task of HIDE after the panels' and before the display's; a failed one is said.
        self.m.on(tuple(guards.HIDE), "hidden 1: Safari\n")
        done = guards.fix(self.w.inv("mac"), self.w.confs["mac"])
        self.assertEqual(done, [("panels", "dismissed 0"), ("windows", "hidden 1: Safari"), ("display", "kept")])
        self.assertIn(tuple(guards.HIDE), self.w.tasks("mac").reads)
        self.assertNotIn(tuple(guards.HIDE), [c.argv for c in self.m.calls if c.argv not in self.w.tasks("mac").reads])
        self.m.on(tuple(guards.HIDE), Result(1, "", "Traceback\nModuleNotFoundError: No module named 'AppKit'\n"))
        self.assertEqual(dict(guards.fix(self.w.inv("mac"), self.w.confs["mac"]))["windows"], "failed: Traceback ModuleNotFoundError: No module named 'AppKit'")

    def test_the_panels_fix_dismisses_notification_centers_notifications_by_a_task_and_fails_without_the_grant(self):
        self.assertTrue(os.path.isfile(guards.DISMISS[-1]), guards.DISMISS[-1])
        self.m.on(tuple(guards.DISMISS), "closed\tTips, See what's new in macOS 27 (Close)\ndismissed 1: Tips, See what's new in macOS 27 (Close)\n")
        done = dict(guards.fix(self.w.inv("mac"), self.w.confs["mac"]))
        self.assertEqual(done["panels"], "dismissed 1: Tips, See what's new in macOS 27 (Close)")
        self.assertIn(tuple(guards.DISMISS), self.w.tasks("mac").reads)
        self.assertNotIn(tuple(guards.DISMISS), [c.argv for c in self.m.calls if c.argv not in self.w.tasks("mac").reads])
        self.m.on(tuple(guards.DISMISS), Result(1, "untrusted\n"))
        self.assertEqual(dict(guards.fix(self.w.inv("mac"), self.w.confs["mac"]))["panels"], "failed: untrusted")

    def test_time_machine_with_a_destination_must_have_automatic_backups_off(self):
        self.assertEqual(self.row("time machine")[:2], ("ok", "no destination"))
        self.m.on(("tmutil", "destinationinfo"), "==================================================\nName          : backup\nKind          : Local\n")
        self.m.on(("defaults", "read", "/Library/Preferences/com.apple.TimeMachine", "AutoBackup"), "1\n")
        self.assertEqual(self.row("time machine"), ("missing", "a destination, and automatic backups are on", "`sudo tmutil disable` on mac"))
        self.m.on(("defaults", "read", "/Library/Preferences/com.apple.TimeMachine", "AutoBackup"), "0\n")
        self.assertEqual(self.row("time machine")[:2], ("ok", "a destination, automatic backups off"))
        self.m.on(("tmutil", "destinationinfo"), Result(1, "", "tmutil: not permitted\n"))
        self.assertEqual(self.row("time machine")[:2], ("unknown", "tmutil: not permitted"))

    def test_on_its_battery_or_in_low_power_mode_is_missing_and_a_mac_with_neither_has_no_row(self):
        self.m.on(("pmset", "-g", "batt"), "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t79%; discharging; present: true\n")
        self.assertEqual(self.row("charger"), ("missing", "on its battery", "plug mac into its charger"))
        self.m.on(("pmset", "-g", "batt"), "Now drawing from 'AC Power'\n")
        self.assertIsNone(self.row("charger"))
        self.assertIsNone(self.row("low power"))
        self.m.on(("pmset", "-g"), SLEEP_DISABLED % 1 + " lowpowermode         1\n")
        self.assertEqual(self.row("low power"), ("missing", "Low Power Mode is on", MAC_SETUP))
        self.m.on(("pmset", "-g"), SLEEP_DISABLED % 1 + " lowpowermode         0\n")
        self.assertEqual(self.row("low power")[:2], ("ok", "off"))

    def test_a_pressure_above_nominal_is_missing_and_one_powermetrics_does_not_say_is_unknown(self):
        self.m.on(tuple(guards.THERMAL), THERMAL % "Moderate")
        self.assertEqual(self.rows(), (1, dict(self.rows()[1], thermal=("missing", "the pressure is Moderate", "let mac cool until the pressure is Nominal"))))
        self.m.on(tuple(guards.THERMAL), Result(1, "", "sudo: a password is required\n"))
        self.assertEqual(self.row("thermal")[:2], ("unknown", "sudo: a password is required"))
        self.assertEqual([c.argv for c in self.m.calls if "powermetrics" in c.argv][-1],
                         ("sudo", "-n", "powermetrics", "--samplers", "thermal", "-n", "1", "-i", "1"))

    def test_a_display_off_the_setups_brightness_or_adjusting_itself_is_missing_and_one_with_no_brightness_has_no_row(self):
        pin = VARS["wk_display_brightness"]
        self.assertEqual(self.row("display")[:2], ("ok", "brightness %s, automatic brightness off" % pin))
        self.m.on(tuple(guards.DISPLAY), DISPLAY % (0.4063, 1))
        self.assertEqual(self.rows(), (1, dict(self.rows()[1], display=(
            "missing", "automatic brightness is on, the brightness is 0.4063, not %s" % pin, MAC_SETUP))))
        self.m.on(tuple(guards.DISPLAY), DISPLAY % (pin, 1))
        self.assertEqual(self.row("display")[:2], ("missing", "automatic brightness is on"))
        # The pin is 0.0, the backlight off (2026-12-06): it reads ok above, and the panel's floor, lit, is off it.
        self.m.on(tuple(guards.DISPLAY), DISPLAY % (0.0625, 0))
        self.assertEqual(self.row("display")[:2], ("missing", "the brightness is 0.0625, not %s" % pin))
        self.m.on(tuple(guards.DISPLAY), "-\n")
        self.assertIsNone(self.row("display"))
        self.m.on(tuple(guards.DISPLAY), "?\n")
        self.assertEqual(self.row("display")[:2], ("unknown", "DisplayServices did not read the display"))
        self.m.on(tuple(guards.DISPLAY), Result(127, "", "sh: /usr/bin/python3: No such file or directory\n"))
        self.assertEqual(self.row("display")[:2], ("unknown", "sh: /usr/bin/python3: No such file or directory"))

    def test_a_process_above_a_share_of_a_core_over_tops_second_is_missing_but_the_systems_measured_ones_and_tops_own(self):
        self.m.on(tuple(guards.MAC_TOP), mac_top(45.0))
        # A busy process waits (tolken, 2026-12-11: launchd's spike of a second refused a collection): the task reads it again.
        self.assertEqual(self.rows(), (0, dict(self.rows()[1], cpu=("waits", "sysmond takes 45% of a core", "end it on mac, or wait for it"))))
        # The first screen is top's before it has measured: only the last counts.
        self.m.on(tuple(guards.MAC_TOP), MAC_SCREEN % 45.0 + MAC_SCREEN % 4.9)
        self.assertEqual(self.row("cpu")[:2], ("ok", "no process above 10% of a core"))
        self.m.on(tuple(guards.MAC_TOP), "PID    %CPU COMMAND\n169    60.0 WindowServer\n90133  80.0 top\n")
        self.assertEqual(self.row("cpu")[:2], ("ok", "no process above 10% of a core"))
        self.m.on(tuple(guards.MAC_TOP), Result(1, "", "top: no\n"))
        self.assertEqual(self.row("cpu")[:2], ("unknown", "top: no"))
        self.m.on(tuple(guards.MAC_TOP), "PID    %CPU COMMAND\n169    x  WindowServer\n")
        self.assertEqual(self.row("cpu")[:2], ("unknown", "`top` is not read"))

    def test_a_busy_process_while_a_task_of_wks_runs_waits_and_a_benchmarks_own_task_reads_it_bad(self):
        self.m.on(tuple(guards.MAC_TOP), mac_top(88.0))
        tasks = self.w.tasks(self.here)
        tasks.add(["true"], "y:build:mac-release", group="build")
        code, found = self.rows()
        self.assertEqual((code, found["cpu"]), (0, ("waits", "sysmond takes 88% of a core, while y:build:mac-release runs",
                                                    "wait for it: the task reads the cpu again at its start")))
        # At the benchmark's start, the build it queued behind has ended: what is still busy is no task's, and is waited for
        # (the task reads it again every wk_bench_poll, and one still busy when the wait runs out runs nothing).
        readings = dict((row.name, row.status) for _, row in guards.read(self.w.inv("mac"), self.w.confs["mac"], task=True))
        self.assertEqual(readings["cpu"], "waits")
        tasks.finish(0)
        self.assertEqual(self.row("cpu")[:2], ("waits", "sysmond takes 88% of a core"))

    def test_after_a_leg_the_cpu_is_each_processs_share_of_the_whole_leg(self):
        # tolken, 2026-12-11 (extra-tooling-issues.md 14, 19): sandboxd at 91% for the second the browser exited voided a
        # leg, launchd at 12% another; an agent's process at 11% throughout is what should.
        inv, conf = self.w.inv("mac"), self.w.confs["mac"]
        before = guards.cpu_times(self.m)
        self.assertEqual(before, {1: ("launchd", 62.03), 671: ("sysmond", 10.0), 169: ("WindowServer", 720.0)})
        start = self.w.clock.now()
        self.w.clock.sleep(200)
        # Over 200 s: sysmond 5 s (2%), an agent's node 30 s of the 200 (15%), sandboxd new since the start (not counted),
        # WindowServer 100 s (excepted), and top's own second is not read at all.
        self.m.on(tuple(guards.PS), "  PID      TIME COMM\n    1   1:02.03 /sbin/launchd\n  671   0:15.00 /usr/libexec/sysmond\n"
                                    "  169  13:40.00 /System/Library/WindowServer\n  900   0:01.90 /usr/libexec/sandboxd\n")
        self.m.on(tuple(guards.MAC_TOP), mac_top(91.0))
        row = dict((r.name, r) for _, r in guards.read(inv, conf, task=True, since=(start, before)))["cpu"]
        self.assertEqual((row.status, row.detail), ("ok", "no process above 10% of a core over the leg (200 s)"))
        agent = dict(before)
        agent[4242] = ("node", 100.0)
        self.m.on(tuple(guards.PS), "  PID      TIME COMM\n    1   1:02.03 /sbin/launchd\n  671   0:15.00 /usr/libexec/sysmond\n"
                                    "  169  13:40.00 /System/Library/WindowServer\n 4242   2:10.00 /opt/homebrew/bin/node\n")
        row = dict((r.name, r) for _, r in guards.read(inv, conf, task=True, since=(start, agent)))["cpu"]
        self.assertEqual((row.status, row.detail, row.remedy), ("missing", "node took 15% of a core over the leg", "end it on mac"))
        self.m.on(tuple(guards.PS), Result(1, "", "ps: no\n"))
        row = dict((r.name, r) for _, r in guards.read(inv, conf, task=True, since=(start, agent)))["cpu"]
        self.assertEqual(row.status, "unknown")
        self.assertEqual(guards.seconds("1-02:03:04"), 93784.0)

    def test_a_pressure_above_nominal_while_a_task_of_wks_runs_waits_and_a_benchmarks_own_task_reads_it_bad(self):
        # tolken, 2026-12-06 17:50: Heavy while a PGO build compiled refused `wk ab`'s first bench before it queued.
        self.m.on(tuple(guards.THERMAL), THERMAL % "Heavy")
        tasks = self.w.tasks(self.here)
        tasks.add(["true"], "y:build:mac-release-pgo:gen", group="build")
        code, found = self.rows()
        self.assertEqual((code, found["thermal"]), (0, ("waits", "the pressure is Heavy, while y:build:mac-release-pgo:gen runs",
                                                        "wait for it: the task rests and reads it again at its start")))
        # At the benchmark's start (after the rest, run.start): still Heavy runs nothing.
        readings = dict((row.name, row.status) for _, row in guards.read(self.w.inv("mac"), self.w.confs["mac"], task=True))
        self.assertEqual(readings["thermal"], "missing")
        tasks.finish(0)
        self.assertEqual(self.row("thermal")[:2], ("missing", "the pressure is Heavy"))

    def test_a_mac_up_less_than_the_update_scan_waits_and_doctor_does_not_count_it_missing(self):
        self.w.clock.sleep(10000)
        self.m.on(("sysctl", "-n", "kern.boottime"), BOOT % 10800)
        code, found = self.rows()
        self.assertEqual((code, found["uptime"]), (0, ("waits", "up 3 min, and a benchmark waits until 15 min after a restart", "wait 12 min")))
        self.m.on(("sysctl", "-n", "kern.boottime"), BOOT % 0)
        self.assertEqual(self.row("uptime")[:2], ("ok", "up 3 h 3 min"))
        self.m.on(("sysctl", "-n", "kern.boottime"), "")
        self.assertEqual(self.rows()[0], 4)
        self.assertEqual(self.row("uptime")[:2], ("unknown", "`sysctl -n kern.boottime` did not answer"))

    def test_a_load_above_its_rest_waits(self):
        self.m.on(("sysctl", "-n", "vm.loadavg"), "{ 7.50 3.10 2.00 }\n")
        self.assertEqual(self.row("load"), ("waits", "7.50, and at rest it is below 4.0", "wait for it to fall: `top` on mac says what runs"))


class TestTheTasksGuards(Guards):
    def ended(self, label, ago):
        tasks = self.w.tasks(self.here)
        id = tasks.add(["true"], label, group="build")
        tasks.finish(id)
        self.w.clock.sleep(ago)

    def test_a_benchmark_rests_8_minutes_after_a_jsc_build_and_15_after_a_whole_ports(self):
        self.ended("x:build:jsc-release", 3 * 60 + 1)
        self.assertEqual(self.rows(), (0, dict(self.rows()[1], rest=(
            "waits", "3 min since x:build:jsc-release ended, and a benchmark rests 8 min after a jsc build", "wait 5 min"))))
        self.w.clock.sleep(5 * 60)
        self.assertEqual(self.row("rest")[:2], ("ok", "8 min since x:build:jsc-release ended"))
        self.ended("y:test:mac-release", 9 * 60)
        self.assertEqual(self.row("rest")[:2], ("waits", "9 min since y:test:mac-release ended, and a benchmark rests 15 min after a port build"))

    def test_another_task_running_or_queued_waits(self):
        self.w.tasks(self.here).add(["true"], "x:build:jsc-release", group="build")
        self.assertEqual(self.rows(), (0, dict(self.rows()[1], **{"other tasks": (
            "waits", "x:build:jsc-release running", "wait for them: `wk status` on mac lists them")})))

    def test_a_queue_that_does_not_answer_is_unknown(self):
        class Down:
            def read(self, argv, timeout):
                return self.status()

            def status(self):
                raise Refused("pueue does not answer on mac: no socket\n    `wk machine setup mac` installs and starts it")
        self.w.seams["tasks"] = lambda inv, machine: Down()
        code, found = self.rows()
        self.assertEqual((code, found["rest"][:2], found["other tasks"][:2]),
                         (4, ("unknown", "pueue does not answer on mac: no socket"), ("unknown", "pueue does not answer on mac: no socket")))


class TestTheLinuxGuards(Guards):
    here = "lin"

    def test_a_linux_server_reads_the_load_the_tasks_and_tops_last_screen_and_nothing_of_a_macs(self):
        code, found = self.rows()
        self.assertEqual(code, 0)
        self.assertEqual([name for name in found if name in [g.name for g in guards.GUARDS if "linux" in g.kinds]], ["load", "rest", "other tasks", "cpu"])
        self.m.on(tuple(guards.TOP), top(30.0))
        self.assertEqual(self.row("cpu"), ("waits", "node server takes 30% of a core", "end it on lin, or wait for it"))
        self.m.on(("cat", "/proc/loadavg"), "1,70 0,14 0,15 2/1713 3368127\n")
        self.assertEqual(self.row("load")[:2], ("waits", "1.70, and at rest it is below 1.6"))

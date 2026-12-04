"""Dismiss what Notification Center shows, as a one-shot task of pueued's (its Accessibility grant, `wk doctor`'s
`accessibility` row): the first element under Notification Center's windows that offers an action described "Close"
or "Clear All" (a notification, or a group of them) is performed, and again until none is left. Nothing of another
process is touched: a consent panel (universalAccessAuthWarn, SecurityAgent) or an alert is not Notification Center's,
and stays for a person (the `panels` row names it). Prints `closed <what>` per action and `dismissed <n>: <what>`
last; `untrusted`, exit 1, where the task may not use the Accessibility API. The descriptions are macOS's, in the
session's language: an English session's."""

import site
import sys
import time

sys.path.append(site.getusersitepackages())
import AppKit
from ApplicationServices import (AXIsProcessTrusted, AXUIElementCopyActionDescription, AXUIElementCopyActionNames,
                                 AXUIElementCopyAttributeValue, AXUIElementCreateApplication, AXUIElementPerformAction)

CLOSES = ("Close", "Clear All")
ROUNDS = 40
NOTIFICATION_CENTER = "com.apple.notificationcenterui"


def value(element, attribute):
    err, found = AXUIElementCopyAttributeValue(element, attribute, None)
    return found if err == 0 else None


def closer(element):
    """(the action of `element` that closes it, its description), or None."""
    err, names = AXUIElementCopyActionNames(element, None)
    for name in (names or []) if err == 0 else []:
        err, said = AXUIElementCopyActionDescription(element, name, None)
        if err == 0 and said in CLOSES:
            return name, said
    return None


def close_first(element):
    """Performs the first closing action found under `element`, depth first; what it closed, or None."""
    found = closer(element)
    if found:
        label = " ".join(str(value(element, "AXDescription") or value(element, "AXTitle") or value(element, "AXSubrole") or "?").split())
        return "%s (%s)" % (label, found[1]) if AXUIElementPerformAction(element, found[0]) == 0 else None
    for child in value(element, "AXChildren") or []:
        closed = close_first(child)
        if closed:
            return closed
    return None


if not AXIsProcessTrusted():
    print("untrusted")
    sys.exit(1)
closed = []
apps = AppKit.NSRunningApplication.runningApplicationsWithBundleIdentifier_(NOTIFICATION_CENTER)
if apps:
    app = AXUIElementCreateApplication(apps[0].processIdentifier())
    for _ in range(ROUNDS):
        done = None
        for window in value(app, "AXWindows") or []:
            done = close_first(window)
            if done:
                break
        if not done:
            break
        closed.append(done)
        print("closed\t" + done)
        time.sleep(0.5)     # the banner's animation out, before the tree is read again
print("dismissed %d%s" % (len(closed), ": " + ", ".join(closed) if closed else ""))

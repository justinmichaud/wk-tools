"""Whether the process responsible for this one, pueued for a task of its, may record the screen; where it may not,
macOS is asked once for its consent, which raises the panel a person answers at the Mac's screen ("Open System
Settings", then pueued switched on), and the answer is waited for, up to the seconds in argv[1] (the setup is where
the panel is got out of the way: the person, 2026-12-05: "Setup should get these dialogs out of the way, benchmarking
should be completely automated"). CGRequestScreenCaptureAccess returns at once, before anyone answers; the preflight
raises nothing, so it is what is polled. Prints `granted` last where it may, `asked` then `granted` where it was
answered in time, `asked` then `unanswered` (exit 1) otherwise."""

import ctypes
import subprocess
import sys
import time

# The display lit while the panel is up, so that a person sees it (tolken, 2026-12-06: the panel was raised twice on a
# screen held at wk_display_brightness, and nobody saw it), and set back to the level in argv[3] after the answer or the
# wait; both by the xcode role's brightness.py, whose path is argv[2]. What it prints is not this script's to say; a
# display it cannot set says so on stderr, and the asking goes on.
LIT = "0.7"


def display(level):
    subprocess.run([sys.executable, "-I", sys.argv[2], level], stdout=subprocess.DEVNULL)


cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
cg.CGPreflightScreenCaptureAccess.restype = cg.CGRequestScreenCaptureAccess.restype = ctypes.c_bool
if cg.CGPreflightScreenCaptureAccess():
    print("granted")
    sys.exit(0)
display(LIT)
cg.CGRequestScreenCaptureAccess()
print("asked", flush=True)
until = time.monotonic() + float(sys.argv[1])
while not cg.CGPreflightScreenCaptureAccess() and time.monotonic() < until:
    time.sleep(2)
said = "granted" if cg.CGPreflightScreenCaptureAccess() else "unanswered"
display(sys.argv[3])
print(said)
sys.exit(0 if said == "granted" else 1)

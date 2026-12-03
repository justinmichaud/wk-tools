"""The brightness of a Mac's built-in display, the one given, and automatic brightness off: set where it differs, and
read back.

    brightness.py <level>

The xcode role runs it with the user's python3 (screen.yml). It calls DisplayServices, a private framework of macOS,
with ctypes: on tolken (macOS 27.2.1) it reads and sets from ssh's own session, a new process reads back what the last
one set, and corebrightnessd writes both to its DisplayPreferences (`AutoBrightnessEnable`, `BrightnessLevelNits`).
Automatic brightness is turned off first, or the ambient light sensor moves the level again. It prints `set` when it
changed either, `kept` when both were as asked, and `none` where the main display's brightness cannot be set (a Mac
with no built-in display); it exits 1 naming what did not stay."""

import ctypes
import sys

CORE_GRAPHICS = "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
DISPLAY_SERVICES = "/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices"
# A set level reads back as the float it became, not the double it was given.
NEAR = 0.001


def main(argv):
    level = float(argv[1])
    cg, ds = ctypes.CDLL(CORE_GRAPHICS), ctypes.CDLL(DISPLAY_SERVICES)
    cg.CGMainDisplayID.restype = ctypes.c_uint32
    for name in ("DisplayServicesCanChangeBrightness", "DisplayServicesHasAmbientLightCompensation"):
        getattr(ds, name).restype = ctypes.c_bool
    ds.DisplayServicesSetBrightness.argtypes = [ctypes.c_uint32, ctypes.c_float]
    ds.DisplayServicesEnableAmbientLightCompensation.argtypes = [ctypes.c_uint32, ctypes.c_bool]
    display = cg.CGMainDisplayID()
    if not ds.DisplayServicesCanChangeBrightness(display):
        print("none")
        return 0
    sensor = ds.DisplayServicesHasAmbientLightCompensation(display)

    def read():
        """(the level, whether automatic brightness is on), or exits naming the call that failed."""
        now, auto = ctypes.c_float(), ctypes.c_bool(False)
        if ds.DisplayServicesGetBrightness(display, ctypes.byref(now)) != 0:
            sys.exit("the brightness of display %d is not read" % display)
        if sensor and ds.DisplayServicesAmbientLightCompensationEnabled(display, ctypes.byref(auto)) != 0:
            sys.exit("whether display %d adjusts its brightness by itself is not read" % display)
        return now.value, auto.value

    was, auto = read()
    if auto:
        ds.DisplayServicesEnableAmbientLightCompensation(display, False)
    if abs(was - level) > NEAR:
        ds.DisplayServicesSetBrightness(display, level)
    now, still = read()
    if still:
        print("automatic brightness of display %d was turned off, and is still on" % display, file=sys.stderr)
        return 1
    if abs(now - level) > NEAR:
        print("display %d was set to %s, and reads %.4f" % (display, level, now), file=sys.stderr)
        return 1
    print("set" if auto or abs(was - level) > NEAR else "kept")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

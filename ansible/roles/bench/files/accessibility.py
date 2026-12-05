"""Whether the process responsible for this one, pueued for a task of its, may use the Accessibility API (dismiss.py
closes Notification Center's notifications through it); where it may not, macOS is asked once for its consent, which
raises the panel a person answers at the Mac's screen ("Open System Settings", then pueued switched on under
Accessibility), and the answer is waited for, up to the seconds in argv[1] (the setup is where the panel is got out
of the way: the person, 2026-12-05: "Setup should get these dialogs out of the way, benchmarking should be completely
automated"). AXIsProcessTrustedWithOptions returns at once, before anyone answers; AXIsProcessTrusted raises nothing,
so it is what is polled. Prints `granted` last where it may, `asked` then `granted` where it was answered in time,
`asked` then `unanswered` (exit 1) otherwise."""

import ctypes
import sys
import time

cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
ax = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
ax.AXIsProcessTrusted.restype = ax.AXIsProcessTrustedWithOptions.restype = ctypes.c_bool
ax.AXIsProcessTrustedWithOptions.argtypes = [ctypes.c_void_p]
if ax.AXIsProcessTrusted():
    print("granted")
    sys.exit(0)
# {kAXTrustedCheckOptionPrompt: true}, a CFDictionary of CoreFoundation's own callbacks.
keys = (ctypes.c_void_p * 1)(ctypes.c_void_p.in_dll(ax, "kAXTrustedCheckOptionPrompt").value)
values = (ctypes.c_void_p * 1)(ctypes.c_void_p.in_dll(cf, "kCFBooleanTrue").value)
cf.CFDictionaryCreate.restype = ctypes.c_void_p
cf.CFDictionaryCreate.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
options = cf.CFDictionaryCreate(None, ctypes.cast(keys, ctypes.c_void_p), ctypes.cast(values, ctypes.c_void_p), 1,
                                ctypes.addressof(ctypes.c_char.in_dll(cf, "kCFTypeDictionaryKeyCallBacks")),
                                ctypes.addressof(ctypes.c_char.in_dll(cf, "kCFTypeDictionaryValueCallBacks")))
ax.AXIsProcessTrustedWithOptions(options)
print("asked", flush=True)
until = time.monotonic() + float(sys.argv[1]) if len(sys.argv) > 1 else time.monotonic()
while True:
    if ax.AXIsProcessTrusted():
        print("granted")
        sys.exit(0)
    if time.monotonic() >= until:
        print("unanswered")
        sys.exit(1)
    time.sleep(2)

"""Whether the process responsible for this one, pueued for a task of its, may use the Accessibility API (dismiss.py
closes Notification Center's notifications through it); where it may not, macOS is asked once for its consent, which
raises the panel a person answers at the Mac's screen ("Open System Settings", then pueued switched on under
Accessibility). AXIsProcessTrustedWithOptions returns at once, before anyone answers. It prints `granted` or `asked`,
last."""

import ctypes

cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
ax = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
ax.AXIsProcessTrusted.restype = ax.AXIsProcessTrustedWithOptions.restype = ctypes.c_bool
ax.AXIsProcessTrustedWithOptions.argtypes = [ctypes.c_void_p]
if ax.AXIsProcessTrusted():
    print("granted")
else:
    # {kAXTrustedCheckOptionPrompt: true}, a CFDictionary of CoreFoundation's own callbacks.
    keys = (ctypes.c_void_p * 1)(ctypes.c_void_p.in_dll(ax, "kAXTrustedCheckOptionPrompt").value)
    values = (ctypes.c_void_p * 1)(ctypes.c_void_p.in_dll(cf, "kCFBooleanTrue").value)
    cf.CFDictionaryCreate.restype = ctypes.c_void_p
    cf.CFDictionaryCreate.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
    options = cf.CFDictionaryCreate(None, ctypes.cast(keys, ctypes.c_void_p), ctypes.cast(values, ctypes.c_void_p), 1,
                                    ctypes.addressof(ctypes.c_char.in_dll(cf, "kCFTypeDictionaryKeyCallBacks")),
                                    ctypes.addressof(ctypes.c_char.in_dll(cf, "kCFTypeDictionaryValueCallBacks")))
    ax.AXIsProcessTrustedWithOptions(options)
    print("asked")

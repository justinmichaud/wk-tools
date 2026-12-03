"""Whether the process responsible for this one, pueued for a task of its, may record the screen; where it may not,
macOS is asked once for its consent, which raises the panel a person answers at the Mac's screen ("Open System
Settings", then pueued switched on). CGRequestScreenCaptureAccess returns at once, before anyone answers. It prints
`granted` or `asked`, last."""

import ctypes

cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
cg.CGPreflightScreenCaptureAccess.restype = cg.CGRequestScreenCaptureAccess.restype = ctypes.c_bool
if cg.CGPreflightScreenCaptureAccess():
    print("granted")
else:
    cg.CGRequestScreenCaptureAccess()
    print("asked")

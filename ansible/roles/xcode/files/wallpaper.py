"""The desktop's picture on a Mac, the one given, on every screen: set where another is shown, and read back.

    wallpaper.py <picture>

The xcode role runs it with the user's python3 and the pyobjc it was given (screen.yml): AppKit's NSWorkspace sets the
picture as System Settings does. It prints `set` when it set one and `kept` when every screen showed it already, and
exits 1 naming what it could not do."""

import sys

from AppKit import NSScreen, NSWorkspace
from Foundation import NSURL


def main(argv):
    picture = argv[1]
    workspace, screens = NSWorkspace.sharedWorkspace(), NSScreen.screens()
    if not screens:
        print("no screen to show %s on" % picture, file=sys.stderr)
        return 1

    def shown(screen):
        url = workspace.desktopImageURLForScreen_(screen)
        return url.path() if url is not None else None

    others = [screen for screen in screens if shown(screen) != picture]
    for screen in others:
        done, error = workspace.setDesktopImageURL_forScreen_options_error_(NSURL.fileURLWithPath_(picture), screen, {}, None)
        if not done:
            print("%s was not set: %s" % (picture, error), file=sys.stderr)
            return 1
    still = [shown(screen) for screen in screens if shown(screen) != picture]
    if still:
        print("%s was set, and a screen still shows %s" % (picture, ", ".join(str(path) for path in still)), file=sys.stderr)
        return 1
    print("set" if others else "kept")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

"""The clock guard's fix (PLAN.md K22): the board's chronyd is stopped for a run, synchronised first where chronyc is there
to wait with. The fix's own script runs here, against stubs of chronyc and systemctl."""

import os
import subprocess
import tempfile
import unittest

from wk.bench import guards


class ClockFix(unittest.TestCase):
    def run_fix(self, chronyc=None):
        with tempfile.TemporaryDirectory() as bin:
            log = os.path.join(bin, "log")
            stubs = {"systemctl": 'echo "systemctl $*" >> %s' % log}
            if chronyc is not None:
                stubs["chronyc"] = 'echo "chronyc $*" >> %s; exit %d' % (log, chronyc)
            for name, body in stubs.items():
                path = os.path.join(bin, name)
                with open(path, "w") as f:
                    f.write("#!/bin/sh\n" + body + "\n")
                os.chmod(path, 0o755)
            # The stubs alone on the PATH, sh named by its path, so a host's own chronyc (alce has one in /usr/bin) is not
            # found; the fix adds /usr/sbin and /sbin, which a host may hold it in too (skipped there).
            argv = ["/bin/sh"] + guards.CHRONYD_FIX[1:]
            r = subprocess.run(argv, env={"PATH": bin}, capture_output=True, text=True)
            seen = ""
            if os.path.exists(log):
                with open(log) as f:
                    seen = f.read()
            return r, seen

    def test_waits_for_the_sync_then_stops_chronyd(self):
        r, log = self.run_fix(chronyc=0)
        self.assertEqual((r.returncode, r.stdout), (0, "synchronised, chronyd stopped\n"))
        self.assertEqual(log, "chronyc waitsync 60 0.1\nsystemctl stop chronyd\n")

    def test_a_sync_that_never_comes_fails_the_fix_and_leaves_chronyd(self):
        r, log = self.run_fix(chronyc=1)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(log, "chronyc waitsync 60 0.1\n")

    @unittest.skipIf(any(os.path.exists(d + "/chronyc") for d in ("/usr/sbin", "/sbin")), "this host's chronyc is on the fix's own PATH")
    def test_without_chronyc_chronyd_is_stopped_all_the_same(self):
        r, log = self.run_fix(chronyc=None)
        self.assertEqual((r.returncode, r.stdout), (0, "synchronised, chronyd stopped\n"))
        self.assertEqual(log, "systemctl stop chronyd\n")


if __name__ == "__main__":
    unittest.main()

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
            # sh and its builtins only: a PATH of the stubs and the system's sh, with no chronyc of the host's.
            env = {"PATH": bin + ":/bin:/usr/bin"}
            r = subprocess.run(guards.CHRONYD_FIX, env=env, capture_output=True, text=True)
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

    def test_without_chronyc_chronyd_is_stopped_all_the_same(self):
        r, log = self.run_fix(chronyc=None)
        self.assertEqual((r.returncode, r.stdout), (0, "synchronised, chronyd stopped\n"))
        self.assertEqual(log, "systemctl stop chronyd\n")


if __name__ == "__main__":
    unittest.main()

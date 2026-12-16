"""A board leg's shell (suites.LEG) run by a real sh, with a stub of perf that records what it was asked to run: the leg's
directory and the browser's tmpfs made anew, the leg's argv alone handed to perf, from the leg's directory."""

import os
import subprocess
import tempfile
import unittest

from wk.bench import suites


class TheLegScript(unittest.TestCase):
    def test_perf_runs_the_legs_argv_alone_from_the_legs_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            bin, at, browser = tmp + "/bin", tmp + "/leg", tmp + "/run/wk/tmp"
            os.makedirs(bin)
            os.makedirs(at)
            with open(at + "/stale", "w") as f:
                f.write("an earlier leg's")
            with open(bin + "/perf", "w") as f:
                f.write('#!/bin/sh\nprintf "%s\\n" "$PWD" "$@" > ' + tmp + '/argv\n')
            os.chmod(bin + "/perf", 0o755)
            r = subprocess.run(["/bin/sh", "-c", suites.LEG, at, browser, "python3", "run-benchmark", "--plan", "speedometer3"],
                               env={"PATH": bin + ":/bin:/usr/bin"}, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(tmp + "/argv") as f:
                self.assertEqual(f.read().splitlines(), [at, "stat", "-x,", "-e", "cycles,task-clock", "-o", at + "/perf.txt", "--",
                                                         "python3", "run-benchmark", "--plan", "speedometer3"])
            self.assertEqual(os.listdir(at), [], "made anew")
            self.assertTrue(os.path.isdir(browser))


if __name__ == "__main__":
    unittest.main()

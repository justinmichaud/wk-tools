"""Upstream's run-benchmark as wk runs it, for a PGO collection (`Tools/Scripts/collect-pgo-profiles
--run-benchmark-harness`, lib/wk/bench/pgo.py) and for each leg of `wk bench`'s browser suites alike
(lib/wk/bench/suites.py), with two changes to the osx minibrowser driver, made from outside the tree:

- it names its profile directories as the safari driver does. run-benchmark's `--generate-pgo-profiles` clears
  `pgo_profile_output_directories` before a run and copies them into the diagnose directory after it, and only
  OSXSafariDriver names them (`/private/tmp/WebKitPGO`, the path the instrumented frameworks compile in), so a
  collection in MiniBrowser raises NotImplementedError at its first leg (webkitpy/benchmark_runner/browser_driver at
  4109168d6af9; the previous tree's build/pgo-run-benchmark.py did the same, with "TODO: upstream the property onto
  OSXMiniDriver", N21).
- it takes no screenshot. Both runners (webserver_benchmark_runner.py, webdriver_benchmark_runner.py at 13718b2e4da9)
  call the driver's `_save_screenshot_to_path` after each successful iteration, and `diagnose_test_failure` after a
  failed one; OSXBrowserDriver's runs `screencapture`, which wants the Screen Recording consent of the task's pueued and
  raises its panel over the browser where there is none (STATUS.md, 2026-12-03). The driver is given BrowserDriver's
  own, which does nothing (K22, 2026-12-06). The diagnose directory stays: the runners list it after each iteration
  (with none they crash there, WebKit bug 292793), and it keeps the http server's log and a collection's profiles.

The checkout is the working directory, as a build step's is. Nothing else differs from run-benchmark."""

import os
import sys

SCRIPTS = os.path.join(os.getcwd(), "Tools", "Scripts")
if not os.path.isfile(os.path.join(SCRIPTS, "run-benchmark")):
    sys.exit("harness: not run from a WebKit checkout, there is no Tools/Scripts/run-benchmark under " + os.getcwd())
sys.path.insert(0, SCRIPTS)

from webkitpy.benchmark_runner.browser_driver.browser_driver import BrowserDriver  # noqa: E402
from webkitpy.benchmark_runner.browser_driver.browser_driver_factory import BrowserDriverFactory  # noqa: E402
from webkitpy.benchmark_runner.run_benchmark import format_logger, main  # noqa: E402

WHERE, SCREENSHOT = "pgo_profile_output_directories", "_save_screenshot_to_path"
DRIVERS = BrowserDriverFactory.browser_drivers.get("osx", {})
MINIBROWSER, SAFARI = DRIVERS.get("minibrowser"), DRIVERS.get("safari")
if MINIBROWSER is None or SAFARI is None:
    sys.exit("harness: this checkout registers no osx minibrowser or safari driver")
if not hasattr(BrowserDriver, SCREENSHOT):
    sys.exit("harness: this checkout's BrowserDriver has no %s, which the harness replaces to take no screenshot" % SCREENSHOT)
if WHERE in vars(MINIBROWSER):
    print("harness: %s names its own profile directories; the harness need not (N21)" % MINIBROWSER.__name__, file=sys.stderr)
else:
    setattr(MINIBROWSER, WHERE, vars(SAFARI)[WHERE])
setattr(MINIBROWSER, SCREENSHOT, vars(BrowserDriver)[SCREENSHOT])

if __name__ == "__main__":
    format_logger(__import__("logging").getLogger())
    sys.exit(main())
